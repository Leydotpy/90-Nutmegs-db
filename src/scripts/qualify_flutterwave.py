# /// script
# requires-python = ">=3.14.8,<3.15"
# dependencies = [
#   "flutterwave-sdk @ git+https://github.com/Leydotpy/flutterwave_sdk.git@be862f8fb70875f999d7868cbd7b20fa14535e65",
#   "httpx==0.29.0", "simplejson==3.20.2", "cryptography==50.0.2",
#   "anyio==4.17.0", "certifi==2026.11.20", "cffi==2.1.1", "h11==0.16.0",
#   "httpcore==1.0.9", "idna==3.20", "pycparser==3.12",
# ]
# ///
"""DJ-13 SDK evaluation only. No Django, write requests, real credentials or I/O by default."""

import argparse
import base64
import hmac
import logging
import os
import re
import secrets
import unittest
from dataclasses import dataclass
from decimal import Decimal

import httpx
from flutterwave_sdk import FlutterwaveClient, RequestOptions, Webhook
from flutterwave_sdk.webhook import WebhookSignatureError

HOST = "developersandbox-api.flutterwave.com"


@dataclass(frozen=True, repr=False)
class Expected:
    charge: str
    reference: str
    merchant: str
    customer: str
    kobo: int


def compare_charge(http, token, expected):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", expected.charge) or not 0 < expected.kobo < 2**63:
        return False
    with FlutterwaveClient(
        http_client=http, access_token=token, environment="sandbox", max_network_retries=0
    ) as client:
        result = client.v4.verification.verify_charge(
            expected.charge,
            expected_reference=expected.reference,
            expected_currency="NGN",
            expected_amount=Decimal(expected.kobo).scaleb(-2),
        )
    data = result.charge
    # These are qualification hypotheses. Fail closed on missing account evidence or
    # lossy JSON float conversion even when the SDK verification helper returns true.
    return (
        result.response.http_status == 200
        and result.response.status == "success"
        and result.is_trusted_success
        and type(data.get("amount")) in (str, int)
        and data.get("id") == expected.charge
        and data.get("merchant_id") == expected.merchant
        and data.get("customer_id") == expected.customer
        and bool(expected.reference and expected.customer and expected.merchant)
    )


def guard(request):
    if (
        request.method != "GET"
        or request.url.scheme != "https"
        or request.url.host != HOST
        or request.url.port is not None
    ):
        raise ValueError


def sandbox():
    logging.disable(logging.CRITICAL)
    try:
        expected = Expected(
            os.environ["DJ13_CHARGE"],
            os.environ["DJ13_REFERENCE"],
            os.environ["DJ13_MERCHANT"],
            os.environ["DJ13_CUSTOMER"],
            int(os.environ["DJ13_KOBO"]),
        )
        with httpx.Client(
            timeout=3.0, trust_env=False, follow_redirects=False, event_hooks={"request": [guard]}
        ) as http:
            matched = compare_charge(http, os.environ["DJ13_SANDBOX_ACCESS_TOKEN"], expected)
    except Exception:
        matched = False
    if not matched:
        raise SystemExit("Sandbox charge comparison unavailable or mismatched.")
    print("Sandbox NGN charge comparison passed. Full lifecycle qualification remains separate.")


class SDKTests(unittest.TestCase):
    def test_signed_bytes_only(self):
        key = secrets.token_hex()
        body = b'{"fixture": true}'
        signature = base64.b64encode(hmac.digest(key.encode(), body, "sha256")).decode()
        headers = {"flutterwave-signature": signature}
        self.assertTrue(
            Webhook.construct_event(payload=body, headers=headers, secret_hash=key)["fixture"]
        )
        for payload, supplied in ((body + b" ", headers), (body, {"verif-hash": key})):
            with self.assertRaises(WebhookSignatureError):
                Webhook.construct_event(payload=payload, headers=supplied, secret_hash=key)

    def test_read_only_sandbox_origin(self):
        origin = "https://" + HOST
        guard(httpx.Request("GET", origin + "/charges/fixture"))
        for method, target in (
            ("POST", origin),
            ("GET", "http://" + HOST),
            ("GET", origin + ".example.test"),
            ("GET", origin + ":8443"),
        ):
            with self.assertRaises(ValueError):
                guard(httpx.Request(method, target))

    def test_idempotency_header(self):
        key = secrets.token_hex(16)
        self.assertEqual(RequestOptions(idempotency_key=key).to_headers()["X-Idempotency-Key"], key)

    def test_mock_charge_readback(self):
        expected = Expected("charge", "reference", "shop", "alias", 12500)

        def match(http_status=200, outcome="success", **changes):
            def respond(request):
                self.assertEqual(request.method, "GET")
                self.assertEqual(str(request.url), f"https://{HOST}/charges/charge")
                data = dict(
                    id="charge",
                    merchant_id="shop",
                    customer_id="alias",
                    reference="reference",
                    status="succeeded",
                    currency="NGN",
                    amount="125.00",
                )
                data.update(changes)
                return httpx.Response(http_status, json={"status": outcome, "data": data})

            with httpx.Client(transport=httpx.MockTransport(respond)) as http:
                return compare_charge(http, secrets.token_urlsafe(), expected)

        self.assertTrue(match())
        for change in (
            {"http_status": 302},
            {"outcome": "error"},
            {"amount": 125.0},
            {"amount": "125.01"},
            {"currency": "USD"},
            {"id": "other"},
            {"customer_id": "other"},
            {"merchant_id": None},
            {"status": "pending"},
            {"reference": "other"},
        ):
            self.assertFalse(match(**change))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sandbox", action="store_true")
    if parser.parse_args().sandbox:
        sandbox()
    else:
        unittest.main()

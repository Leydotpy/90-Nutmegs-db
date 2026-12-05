"""Confidential client backchannel. The local TLS transport has one trusted issuer."""

import json
from base64 import b64encode
from urllib.parse import urlencode, urlsplit

import urllib3
from urllib3.util import Timeout

from tests.oidc_rp import RelyingParty


class IssuerUnavailable(Exception):
    pass


class Issuer:
    def __init__(self, origin, ca):
        self.origin = origin
        address = urlsplit(origin)
        self.pool = urllib3.HTTPSConnectionPool(
            "127.0.0.1",
            address.port,
            server_hostname=address.hostname,
            assert_hostname=address.hostname,
            ca_certs=str(ca),
            cert_reqs="CERT_REQUIRED",
            timeout=Timeout(connect=3, read=5),
            retries=False,
        )
        discovery = self.request("GET", "/.well-known/openid-configuration").json()
        if discovery["issuer"] != origin:
            raise ValueError("Unexpected issuer")
        self.endpoints = {}
        for field in (
            "authorization_endpoint",
            "token_endpoint",
            "revocation_endpoint",
            "userinfo_endpoint",
            "jwks_uri",
            "end_session_endpoint",
        ):
            uri = discovery[field]
            path = urlsplit(uri).path
            if uri != origin + path or not path.startswith("/") or path.startswith("//"):
                raise ValueError("Unexpected endpoint origin")
            self.endpoints[field] = path

    def request(self, method, path, *, headers=None, body=None):
        try:
            return self.pool.request(
                method,
                path,
                headers={**(headers or {}), "Host": urlsplit(self.origin).netloc},
                body=body,
                redirect=False,
                retries=False,
            )
        except urllib3.exceptions.HTTPError as exc:
            raise IssuerUnavailable from exc


class ConfidentialClient(RelyingParty):
    def __init__(self, product, origin, issuer):
        super().__init__(product)
        self.origin = origin
        self.issuer = issuer
        self.callback = origin + "/auth/callback"
        self.logout = origin + "/signed-out"
        self.scopes = "openid" if product == "admin" else "openid qualification.read"
        self.cookie = "__Host-nutmegs-" + product
        self.landing = {"web": "/library", "studio": "/studio", "admin": "/admin"}[product]
        self.resource = issuer.origin + f"/proof/{product}/"

    def post(self, endpoint, data):
        basic = b64encode(f"{self.id}:{self.secret}".encode()).decode()
        return self.issuer.request(
            "POST",
            endpoint,
            headers={
                "Authorization": "Basic " + basic,
                "Content-Type": "application/x-www-form-urlencoded",
            },
            body=urlencode(data),
        )

    def bearer(self, path, token, data=None):
        return self.issuer.request(
            "GET" if data is None else "POST",
            path,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
            },
            body=None if data is None else json.dumps(data),
        )

    def revoke(self, refresh):
        response = self.post(
            self.issuer.endpoints["revocation_endpoint"],
            {"token": refresh, "token_type_hint": "refresh_token"},
        )
        if response.status != 200:
            raise IssuerUnavailable

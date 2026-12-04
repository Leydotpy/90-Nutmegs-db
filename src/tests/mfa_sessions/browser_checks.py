"""Browser-generated WebAuthn credentials verified by the installed allauth/FIDO2 server."""

import asyncio
import os
import shutil

from django.conf import settings
from playwright.async_api import Error, async_playwright

from tests.oidc_rp import peer

from .checks import KEYS, AccountFixture

CREATE = """async options => (await navigator.credentials.create({
    publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(options.publicKey)
})).toJSON()"""
GET = """async options => (await navigator.credentials.get({
    publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(options.publicKey)
})).toJSON()"""


class PasskeyChecks(AccountFixture):
    def test_registration_challenge_exact_origin_rp_uv_and_passwordless_login(self):
        self.reauthenticate()
        key_options = self.call(KEYS, {"passwordless": 1}, method="get").json()["data"][
            "creation_options"
        ]
        self.assertEqual(key_options["publicKey"]["rp"]["id"], "issuer.example.test")
        self.assertEqual(
            key_options["publicKey"]["authenticatorSelection"]["userVerification"], "required"
        )

        with asyncio.Runner() as runner:
            run = runner.run
            playwright = run(async_playwright().start())
            try:
                binary = (
                    os.getenv("CHROMIUM_BINARY")
                    or shutil.which("google-chrome")
                    or shutil.which("chromium")
                )
                browser = run(playwright.chromium.launch(executable_path=binary, headless=True))
                page = run(browser.new_page())
                # Only a blank document is served at the test origin. Chromium performs
                # each credential ceremony; the Django client delivers it to the real RP.
                run(
                    page.route(
                        "**/*",
                        lambda route: route.fulfill(
                            content_type="text/html", body="<title>90nutmegs qualification</title>"
                        ),
                    )
                )
                run(page.goto(settings.AUTH_ISSUER))
                cdp = run(page.context.new_cdp_session(page))
                run(cdp.send("WebAuthn.enable"))
                run(
                    cdp.send(
                        "WebAuthn.addVirtualAuthenticator",
                        {
                            "options": {
                                "protocol": "ctap2",
                                "transport": "internal",
                                "hasResidentKey": True,
                                "hasUserVerification": True,
                                "isUserVerified": True,
                                "automaticPresenceSimulation": True,
                            }
                        },
                    )
                )
                stale = run(page.evaluate(CREATE, key_options))
                self.assertEqual(
                    self.call(KEYS, {"passwordless": 1}, method="get").status_code, 200
                )
                rejected = self.call(KEYS, {"credential": stale, "name": "Expired ceremony"})
                self.assertEqual(rejected.status_code, 400)
                # Begin a new registration after the failed challenge.
                options = self.call(KEYS, {"passwordless": 1}, method="get").json()["data"][
                    "creation_options"
                ]
                registered = run(page.evaluate(CREATE, options))
                response = self.call(
                    KEYS, {"credential": registered, "name": "Qualification device"}
                )
                self.assertEqual(response.status_code, 200)
                key_id = response.json()["data"]["id"]
                client = peer(csrf=True)
                route = "auth/webauthn/login"
                options = self.call(route, method="get", client=client).json()["data"][
                    "request_options"
                ]
                self.assertEqual(options["publicKey"]["rpId"], "issuer.example.test")
                self.assertEqual(options["publicKey"]["userVerification"], "required")
                run(page.goto("https://studio.example.test"))
                with self.assertRaises(Error) as rejected_rp:
                    run(page.evaluate(GET, options))
                self.assertIn("SecurityError", str(rejected_rp.exception))
                run(page.goto("https://alternate.issuer.example.test"))
                from_other_origin = run(page.evaluate(GET, options))
                refused = self.call(route, {"credential": from_other_origin}, client=client)
                self.assertEqual(refused.status_code, 400)
                self.assertEqual(refused.json()["errors"][0]["code"], "invalid_credential_origin")
                run(page.goto(settings.AUTH_ISSUER))
                options = self.call(route, method="get", client=client).json()["data"][
                    "request_options"
                ]
                assertion = run(page.evaluate(GET, options))
                reply = self.call(route, {"credential": assertion}, client=client)
                self.assertEqual(reply.status_code, 200)
                self.assertEqual(str(client.session["_auth_user_id"]), str(self.user.pk))
                self.browser = client
                _, tokens = self.issue()
                self.assertEqual(self.resource(self.web, tokens["access_token"]).status_code, 200)
                # A passwordless account keeps its final usable authenticator.
                self.user.set_unusable_password()
                self.user.save(update_fields=["password"])
                client = peer(csrf=True)
                options = self.call(route, method="get", client=client).json()["data"][
                    "request_options"
                ]
                assertion = run(page.evaluate(GET, options))
                self.assertEqual(
                    self.call(route, {"credential": assertion}, client=client).status_code, 200
                )
                reauth = "auth/webauthn/reauthenticate"
                options = self.call(reauth, method="get", client=client).json()["data"][
                    "request_options"
                ]
                assertion = run(page.evaluate(GET, options))
                self.assertEqual(
                    self.call(reauth, {"credential": assertion}, client=client).status_code, 200
                )
                refused = self.call(
                    KEYS, {"authenticators": [key_id]}, method="delete", client=client
                )
                self.assertEqual(refused.status_code, 409)
                html = client.post(
                    f"/accounts/2fa/webauthn/keys/{key_id}/remove/",
                    secure=True,
                    headers={
                        "Origin": settings.AUTH_ISSUER,
                        "X-CSRFToken": client.cookies[settings.CSRF_COOKIE_NAME].value,
                    },
                )
                self.assertEqual(html.status_code, 409)
                self.assertEqual(html.json()["errors"][0]["code"], "last_recovery_path")
                run(browser.close())
            finally:
                run(playwright.stop())

import asyncio
import os
import shutil

from django.conf import settings
from playwright.async_api import async_playwright

from tests.mfa_sessions.browser_checks import CREATE, GET
from tests.mfa_sessions.checks import KEYS
from tests.oidc_toolkit.fixtures import Transaction

from .checks import STAFF, StaffFixture


class StaffPasskey(StaffFixture):
    def test_reviewed_user_verified_passkey_authorizes_staff_but_another_totp_does_not(self):
        first, second = self.managers()
        auditor = self.member()
        self.reauthenticate()
        options = self.call(KEYS, {"passwordless": 1}, method="get").json()["data"][
            "creation_options"
        ]
        with asyncio.Runner() as runner:
            run = runner.run
            playwright = run(async_playwright().start())
            try:
                browser = run(
                    playwright.chromium.launch(
                        executable_path=os.getenv("CHROMIUM_BINARY")
                        or shutil.which("google-chrome")
                        or shutil.which("chromium"),
                        args=[
                            "--no-proxy-server",
                            "--host-resolver-rules=MAP *.example.test 127.0.0.1",
                            "--ignore-certificate-errors-spki-list=" + self.tls.spki,
                        ],
                    )
                )
                page = run(browser.new_page())
                run(page.goto(settings.AUTH_ISSUER + "/health/live/"))
                device = run(page.context.new_cdp_session(page))
                run(device.send("WebAuthn.enable"))
                run(
                    device.send(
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
                credential = run(page.evaluate(CREATE, options))
                created = self.call(
                    KEYS, {"credential": credential, "name": "Staff qualification key"}
                )
                self.assertEqual(created.status_code, 200)
                auditor.factor = created.json()["data"]["id"]
                self.appoint(first, second, auditor)
                self.step(auditor)
                params = {**Transaction(self.admin).parameters(), "scope": "openid staff.read"}
                self.assertEqual(
                    auditor.browser.get(
                        self.endpoint("authorization_endpoint"), params, secure=True
                    ).status_code,
                    403,
                )
                route = "auth/webauthn/reauthenticate"
                opts = self.call(route, method="get", client=auditor.browser).json()["data"][
                    "request_options"
                ]
                self.assertEqual(opts["publicKey"]["userVerification"], "required")
                assertion = run(page.evaluate(GET, opts))
                self.assertEqual(
                    self.call(route, {"credential": assertion}, client=auditor.browser).status_code,
                    200,
                )
                auditor.tokens = self.tokens_for(auditor, "openid staff.read")
                self.assertEqual(self.send(auditor, path=STAFF + "?view=audit").status, 200)
                run(browser.close())
            finally:
                run(playwright.stop())

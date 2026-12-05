import json
import os
import shutil
from contextlib import contextmanager
from time import sleep, time
from urllib.parse import parse_qs, urljoin, urlsplit

from allauth.mfa.totp.internal.auth import format_hotp_value, hotp_value
from django.conf import settings
from playwright.sync_api import sync_playwright

from domains.identity.models import User

from .checks import Harness
from .server import HOSTS

CENTRAL = """async ({path, data}) => {
  const csrf = document.querySelector('input[name="csrfmiddlewaretoken"]').value;
  const response = await fetch("/_allauth/browser/v1/" + path, {
    method: data ? "POST" : "GET", headers: {"Content-Type":"application/json", "X-CSRFToken":csrf},
    body: data ? JSON.stringify(data) : undefined
  });
  return [response.status, await response.json()];
}"""


class BrowserChecks(Harness):
    @contextmanager
    def page(self):
        with sync_playwright() as playwright:
            binary = (
                os.getenv("CHROMIUM_BINARY")
                or shutil.which("google-chrome")
                or shutil.which("chromium")
            )
            browser = playwright.chromium.launch(
                executable_path=binary,
                args=[
                    "--no-proxy-server",
                    "--host-resolver-rules=MAP *.example.test 127.0.0.1",
                    "--ignore-certificate-errors-spki-list=" + self.tls.spki,
                ],
            )
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(10000)
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if urlsplit(route.request.url).hostname in HOSTS
                    else route.abort()
                ),
            )
            try:
                yield page
            finally:
                browser.close()

    def test_one_browser_three_host_only_sessions_and_real_issuer(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        with self.page() as page:
            context = page.context
            browser_urls = []
            login_posts = []

            def observe(request):
                browser_urls.append(request.url)
                if (
                    request.method == "POST"
                    and urlsplit(request.url).path == "/_allauth/browser/v1/auth/login"
                ):
                    login_posts.append(request.method)

            page.on("request", observe)

            def start(rp):
                page.goto(rp.origin + "/")
                page.get_by_role("button", name="Sign in").click()

            def consent(rp):
                page.locator('input[name="allow"]').click()
                page.wait_for_url(rp.origin + rp.landing)
                data = json.loads(page.locator("body").inner_text())
                self.assertEqual(set(data), {"authenticated", "csrf", "sub"})
                self.assertEqual(data["sub"], str(self.user.pk))
                self.assertEqual(
                    page.evaluate("[document.cookie, localStorage.length, sessionStorage.length]"),
                    ["", 0, 0],
                )

            start(self.web)
            page.wait_for_url("**/accounts/login/**")
            resume = urljoin(settings.AUTH_ISSUER, parse_qs(urlsplit(page.url).query)["next"][0])
            self.assertEqual(resume.split("?")[0], settings.AUTH_ISSUER + "/authorize/")
            status, _ = page.evaluate(
                CENTRAL,
                {
                    "path": "auth/login",
                    "data": {
                        "email": self.user.email,
                        "password": self.password,
                    },
                },
            )
            self.assertEqual(status, 200)
            page.goto(resume)
            consent(self.web)
            start(self.studio)
            consent(self.studio)
            # The central account UI performs enrolment and explicit reauthentication on its own origin.
            page.goto(settings.AUTH_ISSUER + "/accounts/email/")

            def central(path, data=None):
                return page.evaluate(CENTRAL, {"path": path, "data": data})

            self.assertEqual(central("auth/reauthenticate", {"password": self.password})[0], 200)
            status, options = central("account/authenticators/totp")
            self.assertEqual(status, 404)
            secret = options["meta"]["secret"]
            step = int(time()) // 30

            def totp(counter):
                return {"code": format_hotp_value(hotp_value(secret, counter))}

            self.assertEqual(central("account/authenticators/totp", totp(step))[0], 200)
            sleep(max(0, (step + 1) * 30 - time()) + 0.1)
            self.assertEqual(central("auth/2fa/reauthenticate", totp(int(time()) // 30))[0], 200)
            start(self.admin)
            consent(self.admin)
            for rp in (self.web, self.studio, self.admin):
                visible = {c["name"]: c for c in context.cookies(rp.origin)}
                self.assertEqual(set(visible), {rp.cookie})
                cookie = visible[rp.cookie]
                self.assertEqual(cookie["domain"], urlsplit(rp.origin).hostname)
                self.assertEqual(
                    (cookie["secure"], cookie["httpOnly"], cookie["sameSite"], cookie["path"]),
                    (True, True, "Lax", "/"),
                )
                session = self.apps[rp.origin].vault[cookie["value"]]
                for value in (session.access, session.refresh, rp.secret):
                    self.assertTrue(
                        value not in "".join(browser_urls) and cookie["value"] != value,
                        "Confidential credential crossed the browser boundary",
                    )
            paths = {urlsplit(url).path for url in browser_urls}
            self.assertFalse(
                paths.intersection({"/token/", "/revoke/", "/userinfo/", "/.well-known/jwks.json"})
            )
            self.assertEqual(login_posts, ["POST"])
        self.assertEqual(User.objects.filter(email=self.user.email).count(), 1)

    def test_native_login_form_preserves_issuer_origin_and_returns_to_the_rp(self):
        with self.page() as page:
            page.goto(self.web.origin + "/")
            page.get_by_role("button", name="Sign in").click()
            page.locator('input[name="login"]').fill(self.user.email)
            page.locator('input[name="password"]').fill(self.password)
            with page.expect_request(
                lambda r: r.method == "POST" and urlsplit(r.url).path == "/accounts/login/"
            ) as sent:
                page.locator('form[action*="/accounts/login/"] button[type=submit]').click()
            self.assertEqual(sent.value.all_headers().get("origin"), settings.AUTH_ISSUER)
            page.locator('input[name="allow"]').click()
            page.wait_for_url(self.web.origin + self.web.landing)
            self.assertEqual(
                json.loads(page.locator("body").inner_text())["sub"], str(self.user.pk)
            )

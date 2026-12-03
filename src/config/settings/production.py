from urllib.parse import urlsplit

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator

from config import environment as env
from config.social import registrations
from integrations.wiring import check_required_adapters

from .base import *  # noqa: F403

SECRET_KEY = env.secret("SECRET_KEY")
if SECRET_KEY.startswith("django-insecure-") or len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5:
    raise env.invalid("SECRET_KEY", "requires a strong deployment key")
ALLOWED_HOSTS = [env.host("ALLOWED_HOSTS", item) for item in env.items("ALLOWED_HOSTS")]
if not ALLOWED_HOSTS:
    raise env.invalid("ALLOWED_HOSTS", "requires named hosts")
DATABASES = env.database(secure=True)
CACHES = env.cache_config(secure=True)
AUTH_ISSUER = env.origin("AUTH_ISSUER", env.value("AUTH_ISSUER"))
if env.host("AUTH_ISSUER", urlsplit(AUTH_ISSUER).hostname or "") not in ALLOWED_HOSTS:
    raise env.invalid("AUTH_ISSUER", "must use an allowed host")
IDP_OIDC_PRIVATE_KEY = env.secret("OIDC_SIGNING_KEY")
try:
    signing_key = load_pem_private_key(IDP_OIDC_PRIVATE_KEY.encode(), password=None)
except ValueError, TypeError, UnsupportedAlgorithm:
    raise env.invalid("OIDC_SIGNING_KEY", "requires a valid RSA private key") from None
if not isinstance(signing_key, RSAPrivateKey) or signing_key.key_size < 2048:
    raise env.invalid("OIDC_SIGNING_KEY", "requires at least 2048-bit RSA")
del signing_key
EMAIL_BACKEND = "domains.identity.mail.AccountSMTPBackend"
EMAIL_HOST = env.host("EMAIL_HOST", env.value("EMAIL_HOST")).strip("[]")
EMAIL_PORT = env.integer("EMAIL_PORT", 587, 1, 65535)
EMAIL_USE_TLS = True
EMAIL_HOST_USER = env.value("EMAIL_USER")
EMAIL_HOST_PASSWORD = env.secret("EMAIL_PASSWORD")
DEFAULT_FROM_EMAIL = env.value("EMAIL_FROM")
try:
    EmailValidator()(DEFAULT_FROM_EMAIL)
except ValidationError:
    raise env.invalid("EMAIL_FROM", "requires a valid sender address") from None
TRUSTED_PROXY_NETWORKS = env.proxy_networks()
CSRF_TRUSTED_ORIGINS = [env.origin("CSRF_ORIGINS", item) for item in env.items("CSRF_ORIGINS")]
CORS_ALLOWED_ORIGINS = [env.origin("CORS_ORIGINS", item) for item in env.items("CORS_ORIGINS")]
SESSION_COOKIE_NAME = "__Host-nutmegs-session"
CSRF_COOKIE_NAME = "__Host-nutmegs-csrf"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = bool(env.integer("HSTS_SUBDOMAINS", 0, 0, 1))
SECURE_HSTS_PRELOAD = bool(env.integer("HSTS_PRELOAD", 0, 0, 1))
if SECURE_HSTS_PRELOAD and not SECURE_HSTS_INCLUDE_SUBDOMAINS:
    raise env.invalid("HSTS_PRELOAD", "also requires HSTS coverage of subdomains")
SECURE_REDIRECT_EXEMPT = [r"^health/(live|ready)/$"]
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"

ENFORCE_DB_ROLE = True

check_required_adapters()

SOCIAL_REGISTRATIONS = registrations()

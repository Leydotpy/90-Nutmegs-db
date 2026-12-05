"""One disposable TLS listener, four exact origins. All requests traverse Django WSGI."""

import base64
import hashlib
import ssl
from datetime import UTC, datetime, timedelta
from threading import Thread

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from django.core.handlers.wsgi import WSGIHandler
from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler

HOSTS = ["issuer.example.test", "web.example.test", "studio.example.test", "admin.example.test"]


class RequestHandler(WSGIRequestHandler):
    def get_environ(self):
        return {**super().get_environ(), "HTTPS": "on"}

    def log_message(self, *args):
        # Authorization responses contain single-use codes. Keep request targets out of logs.
        pass


class LocalTLS:
    def __init__(self, directory):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOSTS[0])])
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in HOSTS]), False)
            .sign(key, hashes.SHA256())
        )
        self.cert = directory / "local.pem"
        self.cert.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        private = directory / "local.key"
        private.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        self.spki = base64.b64encode(
            hashlib.sha256(
                key.public_key().public_bytes(
                    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
                )
            ).digest()
        ).decode()
        self.httpd = ThreadedWSGIServer(("127.0.0.1", 0), RequestHandler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.cert, private)
        self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
        self.thread = Thread(target=self.httpd.serve_forever, daemon=True)

    def origin(self, hostname):
        return f"https://{hostname}:{self.httpd.server_port}"

    def start(self):
        self.httpd.set_app(WSGIHandler())
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()

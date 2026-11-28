"""Create a private, disposable TLS test environment for the image smoke test."""

import os
import secrets
import subprocess
import sys
from pathlib import Path


def create(directory: Path) -> None:
    def openssl(*args: str):
        subprocess.run(["openssl", *args], cwd=directory, check=True, capture_output=True)

    def write(name: str, value: str):
        (directory / name).write_text(value)

    openssl(
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-days",
        "2",
        "-subj",
        "/CN=Greenfield test CA",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-keyout",
        "ca.key",
        "-out",
        "ca.crt",
    )
    openssl(
        "req",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-subj",
        "/CN=db",
        "-keyout",
        "server.key",
        "-out",
        "server.csr",
    )
    write(
        "server.ext",
        "subjectAltName=DNS:db,DNS:cache,DNS:broker,IP:127.0.0.1\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n",
    )
    openssl(
        "x509",
        "-req",
        "-in",
        "server.csr",
        "-CA",
        "ca.crt",
        "-CAkey",
        "ca.key",
        "-CAcreateserial",
        "-days",
        "2",
        "-extfile",
        "server.ext",
        "-out",
        "server.crt",
    )
    openssl("genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", "oidc.pem")
    # mkdtemp's parent is private. Only individual synthetic fixtures are
    # mounted into containers; the CA private key is never mounted.
    for name in ("server.key", "server.crt", "ca.crt", "oidc.pem"):
        (directory / name).chmod(0o444)
    db_web, db_migrate, cache, broker = [secrets.token_hex(24) for _ in range(4)]
    root_pw = secrets.token_hex(24)
    write("postgres.env", f"POSTGRES_DB=smoke\nPOSTGRES_PASSWORD={root_pw}\n")
    write(
        "roles.sql",
        f"""
        CREATE ROLE smoke_web LOGIN PASSWORD '{db_web}';
        CREATE ROLE smoke_migrate LOGIN PASSWORD '{db_migrate}';
        REVOKE CREATE ON SCHEMA public FROM PUBLIC;
        ALTER SCHEMA public OWNER TO smoke_migrate;
        GRANT USAGE ON SCHEMA public TO smoke_web;
        ALTER DEFAULT PRIVILEGES FOR ROLE smoke_migrate IN SCHEMA public
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO smoke_web;
        ALTER DEFAULT PRIVILEGES FOR ROLE smoke_migrate IN SCHEMA public
            GRANT USAGE, SELECT ON SEQUENCES TO smoke_web;
    """,
    )
    db = "GREENFIELD_DB_NAME=smoke\nGREENFIELD_DB_HOST=db\nGREENFIELD_DB_PORT=5432\nGREENFIELD_CA_FILE=/run/ca.crt\n"
    write(
        "migrate.env",
        db + f"GREENFIELD_DB_USER=smoke_migrate\nGREENFIELD_DB_PASSWORD={db_migrate}\n",
    )
    write(
        "web.env",
        db
        + f"""GREENFIELD_DB_USER=smoke_web
GREENFIELD_DB_PASSWORD={db_web}
GREENFIELD_SECRET_KEY={secrets.token_urlsafe(64)}
GREENFIELD_ALLOWED_HOSTS=auth.example.org
GREENFIELD_AUTH_ISSUER=https://auth.example.org
GREENFIELD_OIDC_SIGNING_KEY_FILE=/run/oidc.pem
GREENFIELD_EMAIL_HOST=smtp.example.org
GREENFIELD_EMAIL_USER=fixture
GREENFIELD_EMAIL_PASSWORD={secrets.token_hex(20)}
GREENFIELD_EMAIL_FROM=accounts@example.org
GREENFIELD_CACHE_URL=rediss://:{cache}@cache:6379/0
GREENFIELD_WEB_WORKERS=1
GREENFIELD_WEB_THREADS=2
""",
    )
    write(
        "jobs.env",
        f"GREENFIELD_BROKER_URL=rediss://:{broker}@broker:6379/0\nGREENFIELD_CA_FILE=/run/ca.crt\nGREENFIELD_HEARTBEAT_SECONDS=3\n",
    )
    for name, password in (("cache", cache), ("broker", broker)):
        write(
            f"{name}.conf",
            f"""port 0
tls-port 6379
tls-cert-file /run/server.crt
tls-key-file /run/server.key
tls-ca-cert-file /run/ca.crt
tls-auth-clients no
requirepass {password}
save ""
appendonly no
maxmemory 48mb
maxmemory-policy noeviction
maxclients 96
""",
        )
        (directory / f"{name}.conf").chmod(0o444)


if __name__ == "__main__":
    os.umask(0o077)
    create(Path(sys.argv[1]))

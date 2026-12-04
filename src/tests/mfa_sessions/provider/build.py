"""Build the ADR 0009 qualification wheel from the exact wheel in the application lock."""

import hashlib
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[2]
UPSTREAM = "65.23.1"
LOCAL = "nutmegs.1"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(destination: Path) -> Path:
    lock = tomllib.loads((SRC / "uv.lock").read_text())
    package = next(p for p in lock["package"] if p["name"] == "django-allauth")
    if package["version"] != UPSTREAM:
        raise ValueError(
            "Review the provider patch and its acceptance tests for the new allauth release"
        )
    (source,) = package["wheels"]
    name = f"django_allauth-{UPSTREAM}"
    wheel_cli = [sys.executable, "-m", "wheel"]
    with TemporaryDirectory(dir=destination) as tmp:
        work = Path(tmp)
        upstream = work / f"{name}-py3-none-any.whl"
        with urlopen(source["url"], timeout=30) as response, upstream.open("wb") as target:
            shutil.copyfileobj(response, target)
        if "sha256:" + digest(upstream) != source["hash"]:
            raise ValueError("Upstream wheel differs from uv.lock")
        subprocess.run([*wheel_cli, "unpack", upstream, "-d", work], check=True)
        tree = work / name
        subprocess.run(["git", "apply", str(HERE / "interfaces.patch")], cwd=tree, check=True)
        shutil.copyfile(HERE / "recovery.py", tree / "allauth/mfa/recovery_codes/internal/auth.py")
        subprocess.run(
            [*wheel_cli, "pack", tree, "--local-version", LOCAL, "-d", work],
            env={**os.environ, "SOURCE_DATE_EPOCH": "315532800"},
            check=True,
        )
        filename = f"{name}+{LOCAL}-py3-none-any.whl"
        result = work / "normalized.whl"
        # Normalize zip metadata and use stored entries so Linux permissions, the
        # checkout time and the system zlib version cannot change the package hash.
        with ZipFile(work / filename) as packed, ZipFile(result, "w") as output:
            for entry in sorted(packed.namelist()):
                info = ZipInfo(entry)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                output.writestr(info, packed.read(entry))
        actual = digest(result)
        if actual != (HERE / "wheel.sha256").read_text().strip():
            raise ValueError(f"Qualification wheel differs from the pin (built SHA-256 {actual})")
        return result.replace(destination / filename)


if __name__ == "__main__":
    print(build(Path(sys.argv[1]).resolve()))

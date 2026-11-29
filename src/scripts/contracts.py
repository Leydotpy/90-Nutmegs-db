"""Regenerate the v1 bindings and verify the retained wire/JSON/RPC contract."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import grpc_tools
from google.protobuf import descriptor_pb2 as pb
from google.protobuf import text_format
from grpc_tools import protoc

SRC = Path(__file__).resolve().parents[1]
CONTRACTS = SRC.parent / "contracts"
SCHEMA = Path("nutmegs/contracts/v1/services.proto")
BASELINE = CONTRACTS / "baselines/v1.textproto"


def preserves(old: pb.FileDescriptorProto, new: pb.FileDescriptorProto) -> None:
    """v1 permits additions. Existing declarations, names and reservations are frozen."""

    def require(ok: bool, name: str) -> None:
        if not ok:
            raise ValueError(f"Incompatible v1 declaration: {name}")

    def enums(previous, current, owner):
        for e in previous:
            target = next((item for item in current if item.name == e.name), None)
            label = f"{owner}.{e.name}"
            require(target is not None and target.options == e.options, label)
            for value in e.value:
                require(value in target.value, f"{label}.{value.name}")
                first = next(item.name for item in e.value if item.number == value.number)
                require(
                    next(item.name for item in target.value if item.number == value.number)
                    == first,
                    label,
                )
            require(all(r in target.reserved_range for r in e.reserved_range), label)
            require(set(e.reserved_name) <= set(target.reserved_name), label)

    def messages(previous, current, owner):
        for message in previous:
            target = next((item for item in current if item.name == message.name), None)
            label = f"{owner}.{message.name}"
            require(target is not None and target.options == message.options, label)
            for field in message.field:
                require(field in target.field, f"{label}.{field.name}")
                if field.HasField("oneof_index"):
                    require(
                        message.oneof_decl[field.oneof_index]
                        == target.oneof_decl[field.oneof_index],
                        label,
                    )
            require(all(o in target.oneof_decl for o in message.oneof_decl), label)
            require(all(r in target.reserved_range for r in message.reserved_range), label)
            require(set(message.reserved_name) <= set(target.reserved_name), label)
            messages(message.nested_type, target.nested_type, label)
            enums(message.enum_type, target.enum_type, label)

    require((old.name, old.package, old.syntax) == (new.name, new.package, new.syntax), old.name)
    messages(old.message_type, new.message_type, old.package)
    enums(old.enum_type, new.enum_type, old.package)
    for service in old.service:
        target = next((s for s in new.service if s.name == service.name), None)
        require(target is not None, service.name)
        for method in service.method:
            require(method in target.method, f"{service.name}.{method.name}")


def compile_schema(root: Path, output: Path, *, bindings: bool) -> pb.FileDescriptorProto:
    descriptor = output / "schema.pb"
    options = [f"--python_out={output}", f"--pyi_out={output}"] if bindings else []
    result = protoc.main(
        [
            "protoc",
            f"-I{root}",
            f"-I{Path(grpc_tools.__file__).parent / '_proto'}",
            f"--descriptor_set_out={descriptor}",
            *options,
            str(SCHEMA),
        ]
    )
    if result:
        raise SystemExit(result)
    return pb.FileDescriptorSet.FromString(descriptor.read_bytes()).file[0]


def preserves_registry(old: dict, new: dict) -> None:
    for key in ("package", "schema_version"):
        if old[key] != new[key]:
            raise ValueError(f"Incompatible registry {key}")
    for key in ("events", "operations", "control_readers"):
        for name, original in old[key].items():
            current = new[key].get(name)
            if key == "operations" and current is not None:
                if (
                    original["owner"] == current["owner"]
                    and original["number"] == current["number"]
                    and set(original["profile_versions"]) <= set(current["profile_versions"])
                ):
                    continue
            if current != original:
                raise ValueError(f"Incompatible registry declaration: {name}")


def check_previous_revision(
    revision: str, current: pb.FileDescriptorProto, registry: dict, temp: Path
) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
        raise ValueError("Expected an immutable base commit")
    root = SRC.parent
    files = (
        subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", "-z", revision, "--", "contracts/proto"],
            cwd=root,
        )
        .decode()
        .split("\0")
    )
    previous = temp / "previous"
    for name in filter(None, files):
        if name.endswith(".proto"):
            path = previous / Path(name).relative_to("contracts/proto")
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(
                subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=root)
            )
    if (previous / SCHEMA).is_file():
        preserves(compile_schema(previous, previous, bindings=False), current)
        published = subprocess.check_output(
            ["git", "show", f"{revision}:contracts/v1/registry.json"], cwd=root
        )
        preserves_registry(json.loads(published), registry)
        print(f"Compatible with the v1 schema and registry at {revision}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="refresh generated Python and stubs")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        output = Path(temp)
        current = compile_schema(CONTRACTS / "proto", output, bindings=True)
        previous = text_format.Parse(BASELINE.read_text(), pb.FileDescriptorProto())
        preserves(previous, current)
        for suffix in (".py", ".pyi"):
            relative = SCHEMA.with_name(SCHEMA.stem + "_pb2" + suffix)
            source, destination = output / relative, SRC / relative
            if args.write:
                shutil.copyfile(source, destination)
            elif not destination.is_file() or source.read_bytes() != destination.read_bytes():
                sys.exit(
                    f"Stale generated file {relative}. Run python scripts/contracts.py --write."
                )
        # Direct invocation adds scripts/ to sys.path. Load the project's verified bindings.
        sys.path.insert(0, str(SRC))
        from integrations.registry import published_registry

        registry = published_registry()
        manifest = CONTRACTS / "v1/registry.json"
        content = json.dumps(registry, indent=2, sort_keys=True) + "\n"
        if args.write:
            manifest.write_text(content)
        elif manifest.read_text() != content:
            sys.exit("Stale v1 registry. Run python scripts/contracts.py --write.")
        if revision := os.environ.get("CONTRACT_BASE_REV"):
            check_previous_revision(revision, current, registry, output)
    print("v1 descriptor compatibility and generated bindings passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

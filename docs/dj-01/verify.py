"""Validate the ownership matrix, domain edges, ER diagrams and review links."""

import json
import re
from graphlib import TopologicalSorter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent


def check_model(source: str) -> tuple[int, int, int]:
    """Each concept has one writer. A child entity may reference only declared owners."""
    matrix = source.split("## Canonical ownership matrix", 1)[1].split("\n## ", 1)[0]
    owners: dict[str, str] = {}
    dependencies: dict[str, set[str]] = {}
    for line in matrix.splitlines():
        if not line.startswith("| ") or line.startswith("| Context |"):
            continue
        context, concepts, peer_cell, responsibility = [
            cell.strip() for cell in line.strip("|").split("|")
        ]
        if context in dependencies or not responsibility:
            raise ValueError(f"Repeated context or missing responsibility: {context}")
        dependencies[context] = set() if peer_cell == "—" else set(peer_cell.split(", "))
        for concept in concepts.split(", "):
            if not concept.isidentifier() or concept in owners:
                raise ValueError(f"Invalid or multiply owned concept: {concept}")
            owners[concept] = context

    if not owners:
        raise ValueError("Empty ownership matrix")
    for context, peers in dependencies.items():
        if unknown := peers.difference(dependencies):
            raise ValueError(f"Unknown dependencies of {context}: {sorted(unknown)}")
    leaves = {"audit", "events", "migration"}
    if not leaves.issubset(dependencies) or any(dependencies[leaf] for leaf in leaves):
        raise ValueError("Audit, events and the offline migration ledger must be leaves")
    allowed_calls = {
        context: peers if context in leaves else peers | {"audit", "events"}
        for context, peers in dependencies.items()
    }
    tuple(TopologicalSorter(allowed_calls).static_order())

    relationships = 0
    diagrams = re.findall(r"^```mermaid\nerDiagram\n(.*?)^```", source, re.MULTILINE | re.DOTALL)
    if not diagrams:
        raise ValueError("Missing ER diagrams")
    for diagram in diagrams:
        for line in diagram.strip().splitlines():
            match = re.fullmatch(r"\s*(\w+)\s+[|o}{]+--[|o}{]+\s+(\w+)\s*:\s*\w+\s*", line)
            if not match:
                raise ValueError(f"Unrecognized relationship: {line}")
            parent, child = match.groups()
            if parent not in owners or child not in owners:
                raise ValueError(f"Missing owner for a relationship: {line}")
            caller, upstream = owners[child], owners[parent]
            if caller != upstream and upstream not in dependencies[caller]:
                raise ValueError(f"{child} → {parent} needs the edge {caller} → {upstream}")
            relationships += 1
    return len(dependencies), len(owners), relationships


def check_documents() -> int:
    documents = [
        DOCS / "ARCHITECTURE.md",
        *sorted((DOCS / "adr").glob("000[1-5]-*.md")),
        HERE / "DOMAIN_MODEL.md",
        HERE / "REVIEW_PACKET.md",
    ]
    for file in documents:
        source = file.read_text()
        for target in re.findall(r"\[[^\]]+\]\(([^) ]+)\)", source):
            if (
                not target.startswith(("https://", "#"))
                and not (file.parent / target.split("#")[0]).is_file()
            ):
                raise ValueError(f"Broken local link in {file.name}: {target}")
        for example in re.findall(r"^```json\n(.*?)^```", source, re.MULTILINE | re.DOTALL):
            json.loads(example)
    return len(documents)


if __name__ == "__main__":
    contexts, concepts, relations = check_model((HERE / "DOMAIN_MODEL.md").read_text())
    print(
        f"{contexts} acyclic contexts, {concepts} singly owned concepts, "
        f"{relations} ER relationships"
    )
    print(f"Checked links and JSON examples in {check_documents()} design documents")

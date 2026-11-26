"""Check the DJ-00 audit against the pinned sources using only the standard library."""

import argparse
import csv
import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parent
REPO = EVIDENCE.parents[1]
BASE = "9c7c94e595c127f035e5a5a5043f5e22df627bf6"
MASTER = "docs/specifications/SANFOOTBALL_MASTER_SPECIFICATION.md"
STATES = {"compatibility", "new-build", "retired", "external"}


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def read_csv(name):
    with (EVIDENCE / name).open() as source:
        return list(csv.DictReader(source))


def read_json(name):
    return json.loads((EVIDENCE / name).read_text())


def pinned(name):
    return subprocess.check_output(["git", "show", f"{BASE}:{name}"], cwd=REPO)


def verify_requirements():
    master = pinned(MASTER)
    digest = hashlib.sha256(master).hexdigest()
    require(
        digest == "e4cf7f962f62c9f9e97bf60440019b9cf3c0302e46e2c3c433541c561fd39eeb",
        "unexpected specification digest",
    )
    require(master == (REPO / MASTER).read_bytes(), "edited historical source")
    lines = master.decode().splitlines()
    sections = read_csv("master-sections.csv")
    indexed = set()
    headings = {}
    cursor = 1
    for row in sections:
        start, end = int(row["first_line"]), int(row["last_line"])
        require(start == cursor and end >= start, "overlap or gap at heading")
        require(lines[start - 1].lstrip("# ").strip() == row["section"], "heading text differs")
        require(row["primary_disposition"] in STATES and row["dj_review_owner"], "missing decision")
        headings[start] = end
        indexed.add(start)
        cursor = end + 1
    require(cursor == len(lines) + 1, "incomplete master section index")
    clauses = read_csv("master-clauses.csv")
    for row in clauses:
        start, end, head = int(row["start"]), int(row["end"]), int(row["heading_line"])
        require(head < start <= end <= headings[head], "clause outside section")
        require(
            row["disposition"] in STATES and row["reason"] and row["dj_review_owner"],
            "unclassified clause",
        )
        span = set(range(start, end + 1))
        require(not indexed.intersection(span), "duplicate clause")
        indexed.update(span)
        normalized = " ".join(line.strip() for line in lines[start - 1 : end])
        require(normalized.startswith(row["source_anchor"]), f"wrong source anchor at {start}")
    missing = [
        i
        for i, line in enumerate(lines, 1)
        if i not in indexed
        and line.strip()
        and not line.strip().startswith("```")
        and not re.fullmatch(r"[| :–-]+", line)
    ]
    require(not missing, f"master lines outside register: {missing[:5]}")
    sf = read_csv("sf-requirements.csv")
    expected = {}
    for f in sorted((REPO / "agents").glob("SF-*.md")):
        name = f.relative_to(REPO).as_posix()
        section = ""
        for i, line in enumerate(pinned(name).decode().splitlines(), 1):
            if line.startswith("## "):
                section = line[3:].strip()
            if section in {
                "Scope owned by this concern",
                "Explicit non-goals / boundaries",
                "Concern-specific acceptance gate",
            } and line.startswith("- "):
                expected[f"{name}:{i}"] = line[2:].removeprefix("[ ] ")
    require(len(sf) == len(expected), "SF requirement count differs from sources")
    require({r["sf"] for r in sf} == {f"SF-{i:02}" for i in range(46)}, "missing SF concern")
    for row in sf:
        require(expected.pop(row["source_at_checkpoint"]) == row["requirement"], "wrong SF clause")
        require(
            row["disposition"] in STATES
            and row["dj_owner"]
            and row["master_reference"]
            and row["reason"],
            "incomplete SF disposition",
        )
    print(
        f"46 SF concerns, {len(sf)} scoped bullets, {len(sections)} master sections, "
        f"{len(clauses)} source units, {len(lines)} master lines verified"
    )


def verify_inventory():
    registry = read_json("inventory.json")
    routes = read_json("routes.json")
    require(len(routes) == 174 and all(r["review_owner"] for r in routes), "resolver capture")
    legacy = json.loads(pinned("app/conf/fixtures/api_structure_sf04.json"))
    require(
        [(r["route"], r["name"], r["methods"]) for r in routes]
        == [(r["route"], r["name"], r["methods"]) for r in legacy["routes"]],
        "historical resolver parity failed",
    )
    require(
        sorted([m["label"], m["table"]] for m in registry["models"]) == legacy["models"],
        "model and table parity failed",
    )
    local = {label for label, module in registry["apps"] if module.startswith("apps.")}
    require(len(local) == 28 and len(registry["apps"]) == 47, "app count")
    require(
        len(registry["migrations"]) == 110
        and sum(app in local for app, _ in registry["migrations"]) == 50,
        "migration inventory",
    )
    require(
        len(registry["task_definitions"]) == 9
        and len(registry["decorated_receivers"]) == 16
        and len(registry["integration_import_sites"]) == 32,
        "static inventory",
    )
    cases = read_json("fixtures/http.json")
    require(
        [c["status"] for c in cases] == [200, 200, 200, 200, 403, 200, 200, 200], "HTTP statuses"
    )
    require(
        cases[2]["response"]["type"] == "full"
        and cases[3]["response"]["type"] == "preview"
        and "url" not in cases[4]["response"]
        and cases[-1]["response"]["count"] == 0,
        "access or isolation examples",
    )
    data = read_json("fixtures/data.json")
    public, paid = data["episodes"]
    require(public["podcast_id"] == paid["podcast_id"] == data["podcast"]["id"], "show crosswalk")
    require(
        public["required_plan_id"] is None and paid["required_plan_id"] == data["plans"][0]["id"],
        "plan crosswalk",
    )
    require(
        data["progress"]
        == [
            {
                "user_id": data["users"][0]["legacy_pk"],
                "episode_id": public["id"],
                "is_completed": False,
                "current_timestamp": 1200,
            }
        ],
        "progress crosswalk",
    )
    print("Resolver, model/table inventory and synthetic fixture relationships verified")


def verify_pack(pack):
    require(
        hashlib.sha256(pack.read_bytes()).hexdigest()
        == "94fc950eb8969672e4e66a5d49de0973455e1d1c94d9558d1bdedee4c9fd4fae",
        "wrong pack",
    )
    with zipfile.ZipFile(pack) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            _, name = info.filename.split("/", 1)
            if name == "IMPLEMENTATION_TRACKER.md":
                continue
            destination = REPO / ("GREENFIELD_README.md" if name == "README.md" else name)
            require(destination.read_bytes() == archive.read(info), f"pack mismatch: {name}")
    print("Supplied pack and installed control documents verified (tracker is mutable)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, help="also compare installed controls to the v1.1 ZIP")
    args = parser.parse_args()
    verify_requirements()
    verify_inventory()
    if args.pack:
        verify_pack(args.pack)

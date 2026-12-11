#!/usr/bin/env python3
"""Check catalog/services.json (catalog/v1, DRAFT). Standard library only.

Offline checks: the shape catalog/services.schema.json describes (required fields, patterns),
names unique across services and plugins, ref == "v" + version, the image tag equals the
version, the install script is that release's, and the default port is in PORTS.md with its
variable. With --remote, also resolve each ref with `git ls-remote` and require the pinned
commit to be the tag's peeled commit.

Exit 0 when every check passes, 1 otherwise (one line per problem).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ["name", "kind", "title", "description", "repo", "ref", "commit", "version", "image",
            "install", "port", "health", "contracts", "off_switch"]
SEMVER = r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?"
CONTRACT = re.compile(r"^[a-z0-9-]+/v[0-9]+$")


def check(services_doc: dict, plugin_names: set[str], ports_md: str) -> list[str]:
    bad: list[str] = []
    if services_doc.get("contract") != "catalog/v1":
        bad.append("services.json: contract is not catalog/v1")
    seen: set[str] = set()
    for e in services_doc.get("services", []):
        name = e.get("name", "?")
        missing = [k for k in REQUIRED if k not in e]
        if missing:
            bad.append(f"{name}: missing {', '.join(missing)}")
            continue
        extra = set(e) - set(REQUIRED) - {"optional_links"}
        if extra:
            bad.append(f"{name}: unknown fields {', '.join(sorted(extra))}")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            bad.append(f"{name}: name is not an install name")
        if name in seen or name in plugin_names:
            bad.append(f"{name}: name already used in the catalog")
        seen.add(name)
        if e["kind"] != "service":
            bad.append(f"{name}: kind is not service")
        if not re.fullmatch(r"BulletproofSoftwareAI/[A-Za-z0-9._-]+", e["repo"]):
            bad.append(f"{name}: repo is not a BulletproofSoftwareAI repository")
        if not re.fullmatch(SEMVER, e["version"]) or e["ref"] != f"v{e['version']}":
            bad.append(f"{name}: ref {e['ref']!r} is not v<version> for version {e['version']!r}")
        if not re.fullmatch(r"[0-9a-f]{40}", e["commit"]):
            bad.append(f"{name}: commit is not 40 hex characters")
        img = e["image"]
        if not str(img.get("ref", "")).endswith(f":{e['version']}") or not str(img.get("ref", "")).startswith("ghcr.io/bulletproofsoftwareai/"):
            bad.append(f"{name}: image ref is not ghcr.io/bulletproofsoftwareai/<image>:{e['version']}")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", str(img.get("digest", ""))):
            bad.append(f"{name}: image digest is not sha256:<64 hex>")
        cos = img.get("cosign") or {}
        if not str(cos.get("certificate_identity_regexp", "")).startswith(f"^https://github.com/{e['repo']}/"):
            bad.append(f"{name}: cosign identity is not the tool's own repository")
        if cos.get("certificate_oidc_issuer") != "https://token.actions.githubusercontent.com":
            bad.append(f"{name}: cosign issuer is not GitHub Actions")
        inst = e["install"]
        if inst.get("script") != f"https://github.com/{e['repo']}/releases/download/{e['ref']}/install.sh":
            bad.append(f"{name}: install script is not {e['ref']}'s install.sh")
        if not re.fullmatch(r"[0-9a-f]{64}", str(inst.get("sha256", ""))):
            bad.append(f"{name}: install sha256 is not 64 hex characters")
        port = e["port"]
        row = re.search(rf"^\|\s*{port.get('default')}\s*\|[^\n]*`{re.escape(str(port.get('env')))}`", ports_md, re.M)
        if not row:
            bad.append(f"{name}: port {port.get('default')} ({port.get('env')}) is not in PORTS.md")
        if e["health"] != {"path": e["health"].get("path"), "contract": "health/v1"} or not str(e["health"].get("path", "")).startswith("/"):
            bad.append(f"{name}: health is not a health/v1 path")
        for side in ("provides", "consumes"):
            ids = e["contracts"].get(side, [])
            if any(not CONTRACT.match(str(c)) for c in ids) or len(set(ids)) != len(ids):
                bad.append(f"{name}: contracts.{side} must be unique <name>/v<major> ids")
        if "health/v1" not in e["contracts"].get("provides", []):
            bad.append(f"{name}: a service must provide health/v1")
    return bad


def remote_commit(repo: str, ref: str) -> str | None:
    out = subprocess.run(["git", "ls-remote", f"https://github.com/{repo}.git", f"refs/tags/{ref}", f"refs/tags/{ref}^{{}}"],
                         capture_output=True, text=True, timeout=60, check=True).stdout
    refs = dict(reversed(line.split("\t")) for line in out.splitlines() if "\t" in line)
    return refs.get(f"refs/tags/{ref}^{{}}") or refs.get(f"refs/tags/{ref}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--remote", action="store_true", help="also resolve each tag with git ls-remote")
    args = ap.parse_args()
    doc = json.loads((ROOT / "catalog/services.json").read_text())
    plugins = {p["name"] for p in json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]}
    bad = check(doc, plugins, (ROOT / "PORTS.md").read_text())
    if args.remote:
        for e in doc.get("services", []):
            got = remote_commit(e["repo"], e["ref"])
            if got != e.get("commit"):
                bad.append(f"{e['name']}: {e['ref']} resolves to {got}, not the pinned {e.get('commit')}")
    for line in bad:
        print(line)
    print(f"{len(doc.get('services', []))} service entries: " + ("ok" if not bad else f"{len(bad)} problems"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

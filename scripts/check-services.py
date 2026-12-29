#!/usr/bin/env python3
"""Check catalog/services.json (catalog/v1). Standard library only.

Offline checks: the shape catalog/services.schema.json describes (required fields, patterns),
names unique across services and plugins, ref == "v" + version, every image tag equals the
version, the signer names the tool's own repository, the install script (when there is one) is
that release's, every port is in PORTS.md with its variable, health/v1 is claimed in
`health.contract` exactly when `contracts.provides` lists it, and every `optional_links` tool is
another service or a plugin in the catalog, each named once. With --remote (run only when the
offline checks pass), also check every pin against what is published: the pinned commit is the
tag's peeled commit (`git ls-remote`), the pinned sha256 is that of the release's install.sh, and
each pinned digest is what ghcr.io serves for the image tag (read anonymously, so the package must
be public). With --verify-signatures (needs `cosign` on PATH and network access to Sigstore), also
run `cosign verify` on every pinned digest with the entry's signer and the tag in `ref`.

Exit 0 when every check passes, 1 otherwise (one line per problem).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ["name", "kind", "title", "description", "repo", "ref", "commit", "version", "images",
            "signer", "ports", "contracts"]
OPTIONAL = {"install", "health", "optional_links", "off_switch"}
SEMVER = r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?"
CONTRACT = re.compile(r"^[a-z0-9-]+/v[0-9]+$")
ISSUER = "https://token.actions.githubusercontent.com"
# The organisation's shared release workflow signs every image it publishes with this identity, so
# the identity alone does not say which repository's release made the image. An entry that uses it
# is safe only because github_workflow_repository (checked by cosign as the certificate's source
# repository) must be the tool's own repo.
SHARED_IDENTITY = r"^https://github\.com/BulletproofSoftwareAI/\.github/\.github/workflows/tool-release\.yml@"
# A multi-arch image tag resolves to an index; accept every manifest shape ghcr.io serves.
MANIFEST_TYPES = ("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
                  "application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json")


def _own_identity(identity: str, repo: str) -> bool:
    """True when ``identity`` is the shared release workflow or a workflow of ``repo`` itself."""
    if identity == SHARED_IDENTITY:
        return True
    return any(identity.startswith(f"^https://github{dot}com/{repo}/") for dot in (".", "\\."))


def check(services_doc: dict, plugin_names: set[str], ports_md: str) -> list[str]:
    bad: list[str] = []
    if services_doc.get("contract") != "catalog/v1":
        bad.append("services.json: contract is not catalog/v1")
    seen: set[str] = set()
    links: list[tuple[str, list]] = []
    for e in services_doc.get("services", []):
        name = e.get("name", "?")
        missing = [k for k in REQUIRED if k not in e]
        if missing:
            bad.append(f"{name}: missing {', '.join(missing)}")
            continue
        extra = set(e) - set(REQUIRED) - OPTIONAL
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
        images = e["images"] if isinstance(e["images"], list) else []
        if not images:
            bad.append(f"{name}: images must list at least one image")
        refs = [str(i.get("ref", "")) for i in images]
        if len(set(refs)) != len(refs):
            bad.append(f"{name}: an image is listed twice")
        for img in images:
            ref = str(img.get("ref", ""))
            if not re.fullmatch(rf"ghcr\.io/bulletproofsoftwareai/[a-z0-9._-]+:{re.escape(e['version'])}", ref):
                bad.append(f"{name}: image ref {ref!r} is not ghcr.io/bulletproofsoftwareai/<image>:{e['version']}")
            if not re.fullmatch(r"sha256:[0-9a-f]{64}", str(img.get("digest", ""))):
                bad.append(f"{name}: image digest of {ref!r} is not sha256:<64 hex>")
        sig = e["signer"] if isinstance(e["signer"], dict) else {}
        if not _own_identity(str(sig.get("certificate_identity_regexp", "")), e["repo"]):
            bad.append(f"{name}: signer identity is neither the shared release workflow nor the tool's own repository")
        if sig.get("certificate_oidc_issuer") != ISSUER:
            bad.append(f"{name}: signer issuer is not GitHub Actions")
        if sig.get("github_workflow_repository") != e["repo"]:
            bad.append(f"{name}: signer github_workflow_repository is not {e['repo']}")
        if "install" in e:
            inst = e["install"]
            if inst.get("script") != f"https://github.com/{e['repo']}/releases/download/{e['ref']}/install.sh":
                bad.append(f"{name}: install script is not {e['ref']}'s install.sh")
            if not re.fullmatch(r"[0-9a-f]{64}", str(inst.get("sha256", ""))):
                bad.append(f"{name}: install sha256 is not 64 hex characters")
            if not str(inst.get("command", "")).strip():
                bad.append(f"{name}: install command is empty")
            if not str(e.get("off_switch", "")).strip():
                bad.append(f"{name}: an entry with an install must name its off_switch")
        defaults = []
        for port in e["ports"] if isinstance(e["ports"], list) else []:
            defaults.append(port.get("default"))
            if type(port.get("default")) is not int or not 1024 <= port["default"] <= 65535:
                bad.append(f"{name}: port {port.get('default')!r} is not a whole number from 1024 to 65535")
                continue
            row = re.search(rf"^\|\s*{port.get('default')}\s*\|\s*{re.escape(e['repo'].split('/')[1])}\s*\|[^\n]*`{re.escape(str(port.get('env')))}`",
                            ports_md, re.M)
            if not row:
                bad.append(f"{name}: port {port.get('default')} ({port.get('env')}) is not in PORTS.md for {e['repo'].split('/')[1]}")
        health = e.get("health")
        if health is not None:
            if not str(health.get("path", "")).startswith("/"):
                bad.append(f"{name}: health path does not start with /")
            if health.get("port") not in defaults:
                bad.append(f"{name}: health port {health.get('port')} is not one of the entry's ports")
            if set(health) - {"path", "port", "contract"} or health.get("contract", "health/v1") != "health/v1":
                bad.append(f"{name}: health is not {{path, port[, contract: health/v1]}}")
        for side in ("provides", "consumes"):
            ids = e["contracts"].get(side, [])
            if any(not CONTRACT.match(str(c)) for c in ids) or len(set(ids)) != len(ids):
                bad.append(f"{name}: contracts.{side} must be unique <name>/v<major> ids")
        claims = (health or {}).get("contract") == "health/v1"
        if claims != ("health/v1" in e["contracts"].get("provides", [])):
            bad.append(f"{name}: health.contract and contracts.provides disagree about health/v1")
        links.append((name, e.get("optional_links") or []))
    # A link names another tool by its install name, so it is checked once every name is known.
    for name, entry_links in links:
        tools = [str(link.get("tool", "")) if isinstance(link, dict) else "" for link in entry_links]
        for tool in tools:
            if tool == name:
                bad.append(f"{name}: optional_links names the entry itself")
            elif tool not in seen and tool not in plugin_names:
                bad.append(f"{name}: optional_links names {tool!r}, which is not a service or plugin in the catalog")
        if len(set(tools)) != len(tools):
            bad.append(f"{name}: optional_links names a tool more than once")
    return bad


def remote_commit(repo: str, ref: str) -> str | None:
    out = subprocess.run(["git", "ls-remote", f"https://github.com/{repo}.git", f"refs/tags/{ref}", f"refs/tags/{ref}^{{}}"],
                         capture_output=True, text=True, timeout=60, check=True).stdout
    refs = dict(reversed(line.split("\t")) for line in out.splitlines() if "\t" in line)
    return refs.get(f"refs/tags/{ref}^{{}}") or refs.get(f"refs/tags/{ref}")


def remote_sha256(url: str) -> str:
    """sha256 of the file a release asset URL serves (following GitHub's redirect)."""
    with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 - https URL pinned by check()
        return hashlib.sha256(resp.read()).hexdigest()


def remote_image_digest(image_ref: str) -> str | None:
    """The digest ghcr.io serves for ``ghcr.io/<name>:<tag>``, read anonymously (public packages)."""
    name, tag = image_ref.removeprefix("ghcr.io/").rsplit(":", 1)
    scope = urllib.parse.quote(f"repository:{name}:pull", safe="")
    with urllib.request.urlopen(f"https://ghcr.io/token?scope={scope}", timeout=60) as resp:  # noqa: S310
        token = json.load(resp)["token"]
    req = urllib.request.Request(f"https://ghcr.io/v2/{name}/manifests/{tag}", method="HEAD", headers={
        "Authorization": f"Bearer {token}", "Accept": ", ".join(MANIFEST_TYPES)})
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
        return resp.headers.get("Docker-Content-Digest")


def check_remote(e: dict) -> list[str]:
    bad: list[str] = []
    name = e.get("name", "?")
    got = remote_commit(e["repo"], e["ref"])
    if got != e.get("commit"):
        bad.append(f"{name}: {e['ref']} resolves to {got}, not the pinned {e.get('commit')}")
    if "install" in e:
        sha = remote_sha256(e["install"]["script"])
        if sha != e["install"].get("sha256"):
            bad.append(f"{name}: the released install.sh has sha256 {sha}, not the pinned {e['install'].get('sha256')}")
    for img in e["images"]:
        digest = remote_image_digest(img["ref"])
        if digest != img.get("digest"):
            bad.append(f"{name}: {img['ref']} serves {digest}, not the pinned {img.get('digest')}")
    return bad


def cosign_verify(image: str, signer: dict, ref: str) -> tuple[bool, str]:
    """Run ``cosign verify`` on ``image`` (``ref@digest``) for the entry's signer and release tag ``ref``. (ok, last line).

    The signer is the same for every release of a tool; only the certificate's workflow ref says which one the image is of."""
    proc = subprocess.run(["cosign", "verify", image,
                           "--certificate-identity-regexp", signer["certificate_identity_regexp"],
                           "--certificate-oidc-issuer", signer["certificate_oidc_issuer"],
                           "--certificate-github-workflow-repository", signer["github_workflow_repository"],
                           "--certificate-github-workflow-ref", f"refs/tags/{ref}"],
                          capture_output=True, text=True, timeout=180)
    lines = (proc.stderr or proc.stdout).strip().splitlines()
    return proc.returncode == 0, (lines[-1] if lines else "")


def check_signatures(e: dict) -> list[str]:
    bad: list[str] = []
    for img in e["images"]:
        pinned = f"{img['ref'].rsplit(':', 1)[0]}@{img['digest']}"
        ok, why = cosign_verify(pinned, e["signer"], e["ref"])
        if not ok:
            bad.append(f"{e.get('name', '?')}: cosign verify failed for {pinned}: {why}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--remote", action="store_true",
                    help="also check the pins against GitHub and ghcr.io (tag commit, install.sh sha256, image digest)")
    ap.add_argument("--verify-signatures", action="store_true",
                    help="also run cosign verify on every pinned digest with the entry's signer (needs cosign)")
    args = ap.parse_args()
    doc = json.loads((ROOT / "catalog/services.json").read_text())
    plugins = {p["name"] for p in json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]}
    bad = check(doc, plugins, (ROOT / "PORTS.md").read_text())
    if args.remote and not bad:
        for e in doc.get("services", []):
            bad.extend(check_remote(e))
    if args.verify_signatures and not bad:
        for e in doc.get("services", []):
            bad.extend(check_signatures(e))
    for line in bad:
        print(line)
    print(f"{len(doc.get('services', []))} service entries: " + ("ok" if not bad else f"{len(bad)} problems"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

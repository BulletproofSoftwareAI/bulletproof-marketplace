#!/usr/bin/env python3
"""Pre-publish check for the marketplace catalog.

For every `github` entry it checks, against a local checkout of that repo:
  1. the entry's `repo` is `owner/name` and a local checkout exists,
  2. the entry's `ref` tag exists and follows the `<plugin-name>--v<version>` convention
     (Claude Code resolves plugin dependencies through these tags),
  3. `.claude-plugin/plugin.json` at that tag is valid JSON with the same `name` and `version`,
  4. the tag is reachable from the main branch (`--main-branch`, default `main`; a local
     branch or `origin/<branch>`), because releases are tagged on the merged main commit,
  5. the marketplace entry itself does not also declare `version` (plugin.json wins silently),
  6. every `dependencies[]` entry in that plugin.json resolves inside this catalog: the plugin
     is listed here, and the version this catalog pins satisfies the declared range
     (`^`, `~`, `>=`/`>`/`<=`/`<`/`=`, `x` wildcards, space-separated AND, `||`). A dependency
     on another marketplace (`name@other` or `"marketplace": "other"`) is reported, not checked,
  7. no plugin name appears in more than one entry (every entry with a repeated name fails),
  8. the entry's `sha` is the full commit SHA its `ref` tag points at. Claude Code checks out
     `sha` when an entry has both, so a tag that is moved later cannot change what users install;
     an entry without `sha` (tag only) fails.

One broken entry never stops the run: every entry is checked and reported.

    python3 scripts/check-release.py --repos-root ~/src/bulletproof
    python3 scripts/check-release.py --repos-root /tmp/clones --main-branch release/next

Exit 0 when every entry passes; 1 otherwise. Run `claude plugin validate .` as well.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAG_RE = re.compile(r"^(?P<name>[a-z0-9][a-z0-9-]*)--v(?P<version>\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


def git(repo: Path, *args: str):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def git_show(repo: Path, ref: str, path: str):
    r = git(repo, "show", f"refs/tags/{ref}:{path}")
    return r.stdout if r.returncode == 0 else None


# ---------------------------------------------------------------------------
# Semver ranges (the subset plugin manifests use)
# ---------------------------------------------------------------------------
def parse_version(v: str):
    m = VERSION_RE.match(v.strip())
    if not m:
        raise ValueError(f"not a semver version: {v!r}")
    pre = tuple(int(p) if p.isdigit() else p for p in m.group(4).split(".")) if m.group(4) else None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))), pre


def _key(v):
    core, pre = v
    # A release sorts after its prereleases; numeric identifiers sort before alphanumeric ones.
    return core, (1,) if pre is None else (0,) + tuple((0, p) if isinstance(p, int) else (1, p) for p in pre)


def _partial(s: str):
    """'1.2' -> ([1, 2], None); wildcards stop the list. Returns (parts, prerelease-or-None)."""
    s = s.strip().lstrip("v")
    pre = None
    if "-" in s:
        s, pre = s.split("-", 1)
    s = s.split("+", 1)[0]
    parts = []
    for p in s.split(".") if s else []:
        if p in ("x", "X", "*"):
            break
        if not p.isdigit():
            raise ValueError(f"bad version component {p!r}")
        parts.append(int(p))
    if len(parts) > 3:
        raise ValueError(f"too many version components in {s!r}")
    return parts, pre


def _lo(parts, pre=None):
    full = (parts + [0, 0, 0])[:3]
    return (tuple(full), tuple(pre.split(".")) if pre and len(parts) == 3 else None)


def _comparators(token: str):
    """Expand one range token into [(op, version)] with op in >=, >, <, <=."""
    m = re.match(r"^(\^|~>?|>=|<=|>|<|=)?\s*(.+)$", token)
    op, rest = m.group(1) or "", m.group(2)
    parts, pre = _partial(rest)
    n = len(parts)
    if op in ("", "="):
        if n == 3:
            v = _lo(parts, pre)
            return [(">=", v), ("<=", v)]
        if n == 0:
            return [(">=", ((0, 0, 0), None))]
        hi = parts[:-1] + [parts[-1] + 1]
        return [(">=", _lo(parts)), ("<", _lo(hi, "0"))]
    if op in (">", ">=", "<", "<="):
        if n == 3:
            return [(op, _lo(parts, pre))]
        if op == ">=":
            return [(">=", _lo(parts))]
        if op == "<":
            return [("<", _lo(parts, "0"))]
        hi = parts[:-1] + [parts[-1] + 1] if n else [0]
        if op == ">":
            return [(">=", _lo(hi))]
        return [("<", _lo(hi, "0"))]  # <=1.2 means <1.3.0-0
    if op.startswith("~"):
        lo = _lo(parts, pre)
        if n >= 2:
            hi = [parts[0], parts[1] + 1]
        elif n == 1:
            hi = [parts[0] + 1]
        else:
            return [(">=", ((0, 0, 0), None))]
        return [(">=", lo), ("<", _lo(hi, "0"))]
    # caret: do not change the left-most non-zero component
    lo = _lo(parts, pre)
    full = (parts + [0, 0, 0])[:3]
    if n == 0:
        return [(">=", ((0, 0, 0), None))]
    if full[0] > 0 or n == 1:
        hi = [full[0] + 1]
    elif full[1] > 0 or n == 2:
        hi = [0, full[1] + 1]
    else:
        hi = [0, 0, full[2] + 1]
    return [(">=", lo), ("<", _lo(hi, "0"))]


def _pre_tuple(pre):
    if pre is None:
        return None
    return tuple(int(p) if isinstance(p, str) and p.isdigit() else p for p in pre)


def satisfies(version: str, rng: str) -> bool:
    """True when version satisfies the npm-style range. Raises ValueError on syntax it cannot read."""
    v = parse_version(version)
    rng = (rng or "").strip()
    if rng in ("", "*", "x", "X", "latest"):
        return v[1] is None
    for alt in rng.split("||"):
        alt = re.sub(r"(\^|~>?|>=|<=|>|<|=)\s+", r"\1", alt.strip())
        hy = re.match(r"^(\S+)\s+-\s+(\S+)$", alt)
        if hy:
            toks = [">=" + hy.group(1), "<=" + hy.group(2)]
        else:
            toks = alt.split()
        if not toks:
            continue
        comps = []
        for t in toks:
            comps += _comparators(t)
        ok = True
        for op, (core, pre) in comps:
            b = _key((core, _pre_tuple(pre)))
            a = _key(v)
            ok = ok and {">=": a >= b, ">": a > b, "<": a < b, "<=": a <= b}[op]
        # A prerelease only satisfies a range that names a prerelease of the same core.
        if ok and v[1] is not None:
            ok = any(pre is not None and core == v[0] for _op, (core, pre) in comps
                     if not (pre == ("0",)))
        if ok:
            return True
    return False


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def dep_spec(dep, own_marketplace: str):
    """(name, marketplace-or-None, range-or-None) from a dependencies[] item, or raise ValueError."""
    if isinstance(dep, str):
        name, _, mkt = dep.partition("@")
        rng = None
    elif isinstance(dep, dict):
        name, mkt, rng = dep.get("name"), dep.get("marketplace"), dep.get("version")
    else:
        raise ValueError(f"dependency {dep!r} is neither a string nor an object")
    if not isinstance(name, str) or not name:
        raise ValueError(f"dependency {dep!r} has no name")
    if rng is not None and not isinstance(rng, str):
        raise ValueError(f"dependency {name!r} version {rng!r} is not a string")
    return name, (mkt or None) if mkt != own_marketplace else None, rng


def check_entry(entry, repos_root: Path, main_branch: str):
    """Returns (problems, manifest-or-None)."""
    problems = []
    if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
        return [f"entry {entry!r} has no name"], None
    name, s = entry["name"], entry.get("source")
    if "version" in entry:
        problems.append("entry declares version; keep it only in plugin.json")
    if not isinstance(s, dict) or s.get("source") != "github":
        problems.append("not a github source")
        return problems, None
    repo_name = s.get("repo")
    if not isinstance(repo_name, str) or not REPO_RE.match(repo_name):
        problems.append(f"repo {repo_name!r} is not owner/name")
        return problems, None
    repo = repos_root / repo_name.split("/", 1)[1]
    if not (repo / ".git").exists():
        problems.append(f"no local checkout at {repo}")
        return problems, None
    ref = s.get("ref")
    m = TAG_RE.match(ref) if isinstance(ref, str) else None
    if not m:
        problems.append(f"ref {ref!r} is not <plugin>--v<semver>")
    elif m["name"] != name:
        problems.append(f"tag names plugin {m['name']!r}, entry is {name!r}")
    if not isinstance(ref, str) or not ref:
        return problems, None
    tag = git(repo, "rev-parse", "-q", "--verify", f"refs/tags/{ref}^{{commit}}")
    if tag.returncode != 0:
        problems.append(f"tag {ref} not found in {repo}")
        return problems, None
    tag_commit, sha = tag.stdout.strip(), s.get("sha")
    if not isinstance(sha, str) or not SHA_RE.match(sha):
        problems.append(f"sha {sha!r} is not a full 40-character lowercase commit SHA "
                        f"(tag {ref} is commit {tag_commit})")
    elif sha != tag_commit:
        problems.append(f"sha {sha} is not the commit of tag {ref} ({tag_commit})")
    raw = git_show(repo, ref, ".claude-plugin/plugin.json")
    pj = None
    if raw is None:
        problems.append(f"no .claude-plugin/plugin.json at tag {ref}")
    else:
        try:
            pj = json.loads(raw)
            if not isinstance(pj, dict):
                raise ValueError("top level is not an object")
        except ValueError as e:
            problems.append(f"plugin.json at {ref} is not valid JSON: {e}")
            pj = None
    if pj is not None:
        if pj.get("name") != name:
            problems.append(f"plugin.json name {pj.get('name')!r} != entry {name!r}")
        if m and pj.get("version") != m["version"]:
            problems.append(f"plugin.json version {pj.get('version')!r} != tag {m['version']!r}")
    main_ref = None
    for cand in (f"refs/heads/{main_branch}", f"refs/remotes/origin/{main_branch}"):
        if git(repo, "rev-parse", "-q", "--verify", cand).returncode == 0:
            main_ref = cand
            break
    if main_ref is None:
        problems.append(f"no {main_branch!r} branch in {repo} (local or origin/) to check the tag against")
    elif git(repo, "merge-base", "--is-ancestor", f"refs/tags/{ref}^{{commit}}", main_ref).returncode != 0:
        problems.append(f"tag {ref} is not reachable from {main_ref} (tag the merged {main_branch} commit)")
    return problems, pj


def check_dependencies(name, pj, pinned, own_marketplace):
    problems, notes = [], []
    deps = pj.get("dependencies", [])
    if deps in (None, []):
        return problems, notes
    if not isinstance(deps, list):
        return [f"dependencies is not a list: {deps!r}"], notes
    for dep in deps:
        try:
            dname, other_mkt, rng = dep_spec(dep, own_marketplace)
        except ValueError as e:
            problems.append(str(e))
            continue
        if other_mkt:
            notes.append(f"dependency {dname}@{other_mkt} is in another marketplace; not checked here")
            continue
        if dname not in pinned:
            problems.append(f"dependency {dname!r} is not in this catalog")
            continue
        have = pinned[dname]
        if have is None:
            problems.append(f"dependency {dname!r}: its catalog entry has no readable version")
            continue
        if rng is None:
            continue
        try:
            if not satisfies(have, rng):
                problems.append(f"dependency {dname} {rng!r} is not satisfied by the catalog's {dname} {have}")
        except ValueError as e:
            problems.append(f"dependency {dname} range {rng!r} cannot be read: {e}")
    return problems, notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repos-root", required=True, type=Path,
                    help="directory holding a checkout of each plugin repo, named like the repo")
    ap.add_argument("--catalog", type=Path, default=ROOT / ".claude-plugin" / "marketplace.json",
                    help="marketplace.json to check (default: this repo's)")
    ap.add_argument("--main-branch", default="main",
                    help="branch every release tag must be reachable from (default: main)")
    args = ap.parse_args(argv)
    try:
        catalog = json.loads(args.catalog.read_text())
        entries = catalog["plugins"]
        if not isinstance(entries, list):
            raise ValueError("plugins is not a list")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"FAIL catalog {args.catalog}: {e}")
        return 1
    own = catalog.get("name") if isinstance(catalog, dict) else None
    counts = {}
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            counts[entry["name"]] = counts.get(entry["name"], 0) + 1
    repos_root = args.repos_root.expanduser()
    results = []
    for entry in entries:
        try:
            problems, pj = check_entry(entry, repos_root, args.main_branch)
        except Exception as e:  # noqa: BLE001 - report and keep checking the other entries
            problems, pj = [f"unexpected error: {type(e).__name__}: {e}"], None
        n = counts.get(entry.get("name"), 0) if isinstance(entry, dict) else 0
        if n > 1:
            problems = [f"duplicate plugin name {entry['name']!r}: {n} entries in the catalog; "
                        "keep exactly one (claude plugin validate rejects duplicates)"] + problems
        results.append((entry, problems, pj))
    pinned = {}
    for entry, _problems, pj in results:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            v = pj.get("version") if isinstance(pj, dict) else None
            pinned[entry["name"]] = v if isinstance(v, str) else None
    failures = 0
    for entry, problems, pj in results:
        name = entry.get("name") if isinstance(entry, dict) else repr(entry)
        notes = []
        if isinstance(pj, dict):
            try:
                dp, notes = check_dependencies(name, pj, pinned, own)
                problems = problems + dp
            except Exception as e:  # noqa: BLE001
                problems = problems + [f"unexpected error checking dependencies: {type(e).__name__}: {e}"]
        status = "ok" if not problems else "FAIL"
        print(f"{status:4} {name}" + "".join(f"\n       - {p}" for p in problems)
              + "".join(f"\n       note: {n}" for n in notes))
        failures += bool(problems)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

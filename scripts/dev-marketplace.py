#!/usr/bin/env python3
"""Generate a local "bulletproof-dev" marketplace that installs every plugin from a local
checkout at a given branch, the same way users install from GitHub (git clone at a ref).

    python3 scripts/dev-marketplace.py --repos-root ~/src/bulletproof --ref main --out /tmp/bp-dev
    claude plugin marketplace add /tmp/bp-dev
    claude plugin install context-guard@bulletproof-dev

Each `github` source in .claude-plugin/marketplace.json becomes a `url` source pointing at
file://<repos-root>/<repo-name>, pinned to --ref; each `git-subdir` source (a plugin in a
sub-directory of a product repo) keeps its `path` and points its `url` there the same way.
Nothing is fetched from the network.
The one --ref is used for every entry, so it must exist in every repo (a branch they all
have); a repo that lacks it is named and the script exits 1 without writing a catalog.
A `<plugin>--v<version>` release tag exists in one repo only, so it is not a valid --ref
here unless every checkout carries a tag of that exact name.

Dependencies: Claude Code resolves a plugin's `dependencies[]` through `<plugin>--v<version>`
git tags in the dependency's repo, not through --ref. With `--ref <branch>` on checkouts that
have no such tags, installing a plugin that has dependencies fails, for example
`claude plugin install conductor-dev@bulletproof-dev` ->
`Dependency "conductor-kernel@bulletproof-dev" has no git tag satisfying >=0.2.0 <0.3.0-0`.
Either install the dependency first (`claude plugin install conductor-kernel@bulletproof-dev`,
then conductor-dev), or tag throwaway clones `<plugin>--v<version>` and point --repos-root at
those. Never tag the real repos for a test. The script prints a note when this applies.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GITHUB_URL_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/(?P<name>[A-Za-z0-9_.-]+?)(?:\.git)?$")


def local_source(s):
    """(repo directory name, sub-directory or "") of a github / git-subdir source, else None."""
    if not isinstance(s, dict):
        return None
    if s.get("source") == "github":
        return s["repo"].split("/", 1)[1], ""
    if s.get("source") == "git-subdir":
        m = GITHUB_URL_RE.match(s.get("url", ""))
        if m and isinstance(s.get("path"), str):
            return m["name"], s["path"].strip("/")
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repos-root", required=True, type=Path, help="directory holding the bulletproof-* checkouts")
    ap.add_argument("--ref", default="main",
                    help="branch (or tag) to install from, applied to every entry, so it must exist in every "
                         "repo; exit 1 names the repos that lack it (default: main)")
    ap.add_argument("--out", required=True, type=Path, help="directory to write the dev marketplace into")
    args = ap.parse_args()

    src = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    repos_root = args.repos_root.expanduser().resolve()
    missing = []
    no_ref = []
    untagged = []
    for entry in src["plugins"]:
        s = entry["source"]
        local = local_source(s)
        if local is None:
            continue
        repo_dir, subdir = repos_root / local[0], local[1]
        if not (repo_dir / ".git").exists():
            missing.append(str(repo_dir))
        elif not _ref_exists(repo_dir, args.ref):
            no_ref.append(str(repo_dir))
        elif _dependencies_need_tags(repo_dir, args.ref, subdir):
            untagged.append(entry["name"])
        if subdir:
            entry["source"] = {"source": "git-subdir", "url": repo_dir.as_uri(), "path": subdir, "ref": args.ref}
        else:
            entry["source"] = {"source": "url", "url": repo_dir.as_uri(), "ref": args.ref}
    if missing:
        print("missing local checkouts:\n  " + "\n  ".join(missing), file=sys.stderr)
    if no_ref:
        print(f"ref {args.ref!r} does not exist in:\n  " + "\n  ".join(no_ref) + "\n"
              "--ref is applied to every entry, so it must exist in every repo. A release tag "
              "(<plugin>--v<version>) exists in one repo only: use a branch every repo has, or tagged "
              "throwaway clones (see --help).", file=sys.stderr)
    if missing or no_ref:
        return 1

    src["name"] = "bulletproof-dev"
    src["description"] = f"Local development copy of the bulletproof marketplace ({args.ref})"
    out = args.out.expanduser()
    (out / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (out / ".claude-plugin" / "marketplace.json").write_text(json.dumps(src, indent=2) + "\n")
    print(f"wrote {out / '.claude-plugin' / 'marketplace.json'} ({len(src['plugins'])} plugins @ {args.ref})")
    if untagged:
        verb = "declares" if len(untagged) == 1 else "declare"
        print(f"note: {', '.join(untagged)} {verb} dependencies, which Claude Code resolves through "
              f"<plugin>--v<version> tags, and {args.ref!r} is not a tag. Install the dependencies first, "
              "or tag throwaway clones (see --help).")
    return 0


def _ref_exists(repo_dir: Path, ref: str) -> bool:
    """True when ref names a commit in the repo (branch, tag or sha)."""
    return subprocess.run(["git", "-C", str(repo_dir), "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"],
                          capture_output=True, text=True).returncode == 0


def _dependencies_need_tags(repo_dir: Path, ref: str, subdir: str = "") -> bool:
    """True when the plugin at ref declares dependencies and ref is not a tag."""
    manifest = f"{subdir}/.claude-plugin/plugin.json" if subdir else ".claude-plugin/plugin.json"
    show = subprocess.run(["git", "-C", str(repo_dir), "show", f"{ref}:{manifest}"],
                          capture_output=True, text=True)
    if show.returncode != 0:
        return False
    try:
        deps = json.loads(show.stdout).get("dependencies")
    except (ValueError, AttributeError):
        return False
    if not deps:
        return False
    is_tag = subprocess.run(["git", "-C", str(repo_dir), "rev-parse", "-q", "--verify", f"refs/tags/{ref}"],
                            capture_output=True, text=True).returncode == 0
    return not is_tag


if __name__ == "__main__":
    sys.exit(main())

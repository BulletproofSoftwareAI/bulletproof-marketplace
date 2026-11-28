"""Tests for scripts/dev-marketplace.py, run with `python3 -m unittest discover -s tests`.

Each test builds one throwaway git repo per catalog entry in a temp dir (named like the real
repos, so the real catalog is used unchanged), runs the script and checks the generated catalog.
The point: a `--ref` that is missing in some repos must fail and name them, never write a
catalog whose entries point at a ref that does not exist.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "dev-marketplace.py"
CATALOG = json.loads((HERE.parent / ".claude-plugin" / "marketplace.json").read_text())


def repo_and_subdir(entry):
    """Local repo name and plugin sub-directory of a github or git-subdir catalog entry."""
    s = entry["source"]
    if s["source"] == "git-subdir":
        return s["url"].rsplit("/", 1)[1].removesuffix(".git"), s["path"].strip("/")
    return s["repo"].split("/", 1)[1], ""

GIT_ID = ["-c", "user.name=fixture", "-c", "user.email=fixture@example.com", "-c", "commit.gpgsign=false",
          "-c", "tag.gpgsign=false", "-c", "init.defaultBranch=main"]


def git(repo, *args):
    r = subprocess.run(["git", *GIT_ID, "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {args}: {r.stderr}")
    return r.stdout


class DevMarketplaceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.root = tmp / "repos"
        self.out = tmp / "out"
        self.repos = {}
        for entry in CATALOG["plugins"]:
            name, subdir = repo_and_subdir(entry)
            repo = self.root / name
            repo.mkdir(parents=True)
            git(repo, "init", "-q")
            manifest_dir = repo / subdir / ".claude-plugin" if subdir else repo / ".claude-plugin"
            manifest_dir.mkdir(parents=True)
            (manifest_dir / "plugin.json").write_text(
                json.dumps({"name": entry["name"], "version": "0.0.1"}) + "\n")
            git(repo, "add", str(manifest_dir.relative_to(repo) / "plugin.json"))
            git(repo, "commit", "-qm", "init")
            self.repos[entry["name"]] = repo

    def tearDown(self):
        self._tmp.cleanup()

    def run_script(self, ref):
        return subprocess.run([sys.executable, str(SCRIPT), "--repos-root", str(self.root), "--ref", ref,
                               "--out", str(self.out)], capture_output=True, text=True, timeout=60)

    def written(self):
        return self.out / ".claude-plugin" / "marketplace.json"

    def test_branch_present_everywhere_writes_catalog(self):
        p = self.run_script("main")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        data = json.loads(self.written().read_text())
        self.assertEqual(data["name"], "bulletproof-dev")
        self.assertEqual({e["source"]["ref"] for e in data["plugins"]}, {"main"})
        for entry, src in zip(data["plugins"], CATALOG["plugins"]):
            name, subdir = repo_and_subdir(src)
            with self.subTest(plugin=entry["name"]):
                self.assertEqual(entry["source"]["url"], (self.root / name).resolve().as_uri())
                if subdir:
                    # A plugin in a sub-directory keeps its path, so the dev install finds plugin.json.
                    self.assertEqual(entry["source"]["source"], "git-subdir")
                    self.assertEqual(entry["source"]["path"], subdir)
                else:
                    self.assertEqual(entry["source"]["source"], "url")

    def test_ref_missing_in_some_repos_fails_and_names_them(self):
        # A per-plugin release tag exists in exactly one repo: every other entry would point at nothing.
        first = CATALOG["plugins"][0]["name"]
        git(self.repos[first], "tag", f"{first}--v0.0.1")
        p = self.run_script(f"{first}--v0.0.1")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("does not exist", p.stderr)
        for entry in CATALOG["plugins"][1:]:
            self.assertIn(repo_and_subdir(entry)[0], p.stderr)
        self.assertNotIn(repo_and_subdir(CATALOG["plugins"][0])[0] + "\n", p.stderr)
        self.assertFalse(self.written().exists(), "a catalog was written for a ref that is missing")

    def test_ref_missing_everywhere_fails(self):
        p = self.run_script("no-such-branch")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("does not exist", p.stderr)
        self.assertFalse(self.written().exists())


if __name__ == "__main__":
    unittest.main()

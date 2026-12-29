"""Tests for scripts/check-release.py, run with `python3 -m unittest discover -s tests`.

Each test builds throwaway git repos in a temp dir: one repo per plugin with a `main`
branch and a `<plugin>--v<version>` tag, plus a catalog that pins those tags. The positive
control must pass; each negative case changes one thing and must fail with the right message,
without stopping the check of the other entries.
"""
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("check_release", HERE.parent / "scripts" / "check-release.py")
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)

GIT_ID = ["-c", "user.name=fixture", "-c", "user.email=fixture@example.com", "-c", "commit.gpgsign=false",
          "-c", "tag.gpgsign=false", "-c", "init.defaultBranch=main"]

PLUGINS = {
    "kernel": {"repo": "bp-kernel", "version": "0.2.1"},
    "dev": {"repo": "bp-dev", "version": "1.2.1", "dependencies": [{"name": "kernel", "version": "^0.2.0"}]},
    "guard": {"repo": "bp-guard", "version": "3.8.0"},
}


def git(repo, *args):
    r = subprocess.run(["git", *GIT_ID, "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {args}: {r.stderr}")
    return r.stdout


def write_manifest(repo, manifest):
    (repo / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (repo / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest, indent=2) + "\n")


class Fixture:
    def __init__(self, tmp: Path):
        self.root = tmp / "repos"
        self.catalog_path = tmp / "marketplace.json"
        self.catalog = {"name": "bp", "owner": {"name": "fixture"}, "plugins": []}
        for name, spec_ in PLUGINS.items():
            repo = self.root / spec_["repo"]
            repo.mkdir(parents=True)
            git(repo, "init", "-q")
            manifest = {"name": name, "version": spec_["version"]}
            if "dependencies" in spec_:
                manifest["dependencies"] = spec_["dependencies"]
            write_manifest(repo, manifest)
            git(repo, "add", ".claude-plugin/plugin.json")
            git(repo, "commit", "-qm", "release")
            git(repo, "tag", f"{name}--v{spec_['version']}")
            self.catalog["plugins"].append({"name": name, "source": {
                "source": "github", "repo": f"example/{spec_['repo']}", "ref": f"{name}--v{spec_['version']}",
                "sha": self.tag_commit(name)}})
        self.save()

    def tag_commit(self, name):
        """The commit the plugin's release tag points at now."""
        return git(self.root / PLUGINS[name]["repo"], "rev-parse",
                   f"refs/tags/{name}--v{PLUGINS[name]['version']}^{{commit}}").strip()

    def repo(self, name):
        return self.root / PLUGINS[name]["repo"]

    def retag(self, name, manifest_edit=None, raw=None, move_sha=True):
        """Commit a change on main and move the plugin's release tag onto it. The catalog
        entry's sha follows the tag unless move_sha is False."""
        repo = self.repo(name)
        pj = repo / ".claude-plugin" / "plugin.json"
        if raw is not None:
            pj.write_text(raw)
        else:
            d = json.loads(pj.read_text())
            manifest_edit(d)
            pj.write_text(json.dumps(d, indent=2) + "\n")
        git(repo, "commit", "-qam", "change")
        git(repo, "tag", "-f", f"{name}--v{PLUGINS[name]['version']}")
        if move_sha:
            self.entry(name)["source"]["sha"] = self.tag_commit(name)
            self.save()

    def entry(self, name):
        return next(e for e in self.catalog["plugins"] if e["name"] == name)

    def save(self):
        self.catalog_path.write_text(json.dumps(self.catalog, indent=2) + "\n")

    def run(self, *extra):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cr.main(["--repos-root", str(self.root), "--catalog", str(self.catalog_path), *extra])
        return rc, buf.getvalue()


class CheckReleaseTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.f = Fixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def assertFails(self, needle, entry=None):
        rc, out = self.f.run()
        self.assertEqual(rc, 1, out)
        self.assertIn(needle, out)
        # Every entry is still reported: one bad entry never stops the run.
        for name in PLUGINS:
            self.assertRegex(out, rf"(?m)^(ok  |FAIL) {name}$")
        if entry:
            self.assertRegex(out, rf"(?m)^FAIL {entry}$")
        return out

    def test_positive_control(self):
        rc, out = self.f.run()
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("ok   "), 3, out)

    # --- the verifier's N8-N11 --------------------------------------------
    def test_n8_dependency_range_not_satisfied(self):
        self.f.retag("dev", lambda d: d["dependencies"][0].update(version="^0.3.0"))
        out = self.assertFails("dependency kernel '^0.3.0' is not satisfied by the catalog's kernel 0.2.1", "dev")
        self.assertRegex(out, r"(?m)^ok   kernel$")

    def test_n9_dependency_not_in_catalog(self):
        self.f.retag("dev", lambda d: d["dependencies"].append({"name": "no-such-plugin", "version": "^1.0.0"}))
        self.assertFails("dependency 'no-such-plugin' is not in this catalog", "dev")

    def test_n9b_bare_string_dependency_not_in_catalog(self):
        self.f.retag("dev", lambda d: d.update(dependencies=["ghost"]))
        self.assertFails("dependency 'ghost' is not in this catalog", "dev")

    def test_n10_invalid_plugin_json_does_not_stop_the_run(self):
        self.f.retag("kernel", raw="{bad\n")
        out = self.assertFails("plugin.json at kernel--v0.2.1 is not valid JSON", "kernel")
        # guard comes after kernel in the catalog and is still checked; dev's dependency on the
        # unreadable kernel is reported rather than crashing.
        self.assertRegex(out, r"(?m)^ok   guard$")
        self.assertIn("dependency 'kernel': its catalog entry has no readable version", out)

    def test_n11_tag_not_reachable_from_main(self):
        repo = self.f.repo("guard")
        git(repo, "checkout", "-qb", "side")
        (repo / "README.md").write_text("side\n")
        git(repo, "add", "README.md")
        git(repo, "commit", "-qm", "side")
        git(repo, "tag", "-f", "guard--v3.8.0")
        git(repo, "checkout", "-q", "main")
        self.assertFails("tag guard--v3.8.0 is not reachable from refs/heads/main", "guard")

    def test_n11_main_branch_override(self):
        repo = self.f.repo("guard")
        git(repo, "branch", "-m", "main", "release")
        rc, out = self.f.run()
        self.assertEqual(rc, 1)
        self.assertIn("no 'main' branch", out)
        rc, out = self.f.run("--main-branch", "release")
        self.assertIn("ok   guard", out)

    def test_origin_main_counts(self):
        repo = self.f.repo("guard")
        git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(repo, "branch", "-m", "main", "work")
        rc, out = self.f.run()
        self.assertEqual(rc, 0, out)

    # --- malformed entries ---------------------------------------------------
    def test_malformed_repo_no_slash(self):
        self.f.entry("guard")["source"]["repo"] = "not a repo"
        self.f.save()
        self.assertFails("repo 'not a repo' is not owner/name", "guard")

    def test_malformed_repo_not_a_string(self):
        self.f.entry("guard")["source"]["repo"] = 42
        self.f.save()
        self.assertFails("repo 42 is not owner/name", "guard")

    def test_missing_checkout(self):
        self.f.entry("guard")["source"]["repo"] = "example/bp-nowhere"
        self.f.save()
        self.assertFails("no local checkout at", "guard")

    def test_plugin_json_not_an_object(self):
        self.f.retag("guard", raw="[1, 2]\n")
        self.assertFails("plugin.json at guard--v3.8.0 is not valid JSON: top level is not an object", "guard")

    def test_dependencies_not_a_list(self):
        self.f.retag("dev", lambda d: d.update(dependencies={"kernel": "^0.2.0"}))
        self.assertFails("dependencies is not a list", "dev")

    def test_unreadable_range(self):
        self.f.retag("dev", lambda d: d["dependencies"][0].update(version="^abc"))
        self.assertFails("dependency kernel range '^abc' cannot be read", "dev")

    def test_other_marketplace_dependency_is_noted_not_failed(self):
        self.f.retag("dev", lambda d: d["dependencies"].append("helper@elsewhere"))
        rc, out = self.f.run()
        self.assertEqual(rc, 0, out)
        self.assertIn("dependency helper@elsewhere is in another marketplace; not checked here", out)

    def test_own_marketplace_qualified_dependency_is_checked(self):
        self.f.retag("dev", lambda d: d.update(dependencies=[{"name": "kernel", "marketplace": "bp",
                                                                "version": "^0.3.0"}]))
        self.assertFails("is not satisfied by the catalog's kernel 0.2.1", "dev")

    def test_duplicate_plugin_name_fails(self):
        dup = json.loads(json.dumps(self.f.entry("guard")))
        self.f.catalog["plugins"].append(dup)
        self.f.save()
        out = self.assertFails("duplicate plugin name 'guard': 2 entries in the catalog; keep exactly one", "guard")
        self.assertEqual(len([l for l in out.splitlines() if l == "FAIL guard"]), 2, out)
        self.assertRegex(out, r"(?m)^ok   kernel$")
        self.assertRegex(out, r"(?m)^ok   dev$")

    def test_catalog_unreadable(self):
        self.f.catalog_path.write_text("{nope")
        rc, out = self.f.run()
        self.assertEqual(rc, 1)
        self.assertIn("FAIL catalog", out)

    # --- the checks that already existed (N1-N7, N12) ------------------------
    def test_version_mismatch_at_tag(self):
        self.f.retag("guard", lambda d: d.update(version="3.8.1"))
        self.assertFails("plugin.json version '3.8.1' != tag '3.8.0'", "guard")

    def test_nonexistent_tag(self):
        self.f.entry("kernel")["source"]["ref"] = "kernel--v9.9.9"
        self.f.save()
        self.assertFails("tag kernel--v9.9.9 not found", "kernel")

    def test_branch_as_ref(self):
        self.f.entry("kernel")["source"]["ref"] = "main"
        self.f.save()
        self.assertFails("ref 'main' is not <plugin>--v<semver>", "kernel")

    def test_tag_names_other_plugin(self):
        git(self.f.repo("guard"), "tag", "other--v3.8.0")
        self.f.entry("guard")["source"]["ref"] = "other--v3.8.0"
        self.f.save()
        self.assertFails("tag names plugin 'other', entry is 'guard'", "guard")

    def test_entry_declares_version(self):
        self.f.entry("guard")["version"] = "3.8.0"
        self.f.save()
        self.assertFails("entry declares version", "guard")

    def test_name_differs(self):
        self.f.retag("guard", lambda d: d.update(name="guardian"))
        self.assertFails("plugin.json name 'guardian' != entry 'guard'", "guard")

    def test_wrong_repo(self):
        self.f.entry("dev")["source"]["repo"] = "example/bp-kernel"
        self.f.save()
        self.assertFails("tag dev--v1.2.1 not found", "dev")

    def test_missing_ref(self):
        del self.f.entry("guard")["source"]["ref"]
        self.f.save()
        self.assertFails("ref None is not <plugin>--v<semver>", "guard")

    # --- the commit pin: Claude Code installs `sha` when an entry has both ref and sha ----
    def test_sha_missing(self):
        del self.f.entry("guard")["source"]["sha"]
        self.f.save()
        out = self.assertFails("sha None is not a full 40-character lowercase commit SHA", "guard")
        self.assertIn(self.f.tag_commit("guard"), out)  # the message names the commit to pin
        self.assertRegex(out, r"(?m)^ok   kernel$")

    def test_sha_malformed(self):
        good = self.f.tag_commit("guard")
        for bad in (good[:12], good.upper(), good + "0", "g" * 40, 42, ""):
            with self.subTest(sha=bad):
                self.f.entry("guard")["source"]["sha"] = bad
                self.f.save()
                self.assertFails(f"sha {bad!r} is not a full 40-character lowercase commit SHA", "guard")

    def test_sha_is_not_the_tag_commit_after_the_tag_moved(self):
        old = self.f.tag_commit("guard")
        self.f.retag("guard", lambda d: d.update(description="moved"), move_sha=False)
        new = self.f.tag_commit("guard")
        self.assertNotEqual(old, new)
        out = self.assertFails(f"sha {old} is not the commit of tag guard--v3.8.0 ({new})", "guard")
        self.assertRegex(out, r"(?m)^ok   kernel$")

    def test_sha_of_another_commit(self):
        self.f.entry("guard")["source"]["sha"] = self.f.tag_commit("kernel")
        self.f.save()
        self.assertFails("is not the commit of tag guard--v3.8.0", "guard")

    def test_sha_of_an_annotated_tag_is_the_commit_not_the_tag_object(self):
        repo = self.f.repo("guard")
        git(repo, "tag", "-f", "-a", "-m", "release", "guard--v3.8.0")
        tag_object = git(repo, "rev-parse", "refs/tags/guard--v3.8.0").strip()
        commit = self.f.tag_commit("guard")
        self.assertNotEqual(tag_object, commit)
        rc, out = self.f.run()
        self.assertEqual(rc, 0, out)  # the entry already pins the commit
        self.f.entry("guard")["source"]["sha"] = tag_object
        self.f.save()
        self.assertFails(f"sha {tag_object} is not the commit of tag guard--v3.8.0 ({commit})", "guard")


class ShippedCatalogTest(unittest.TestCase):
    """What can be checked from this repository's catalog alone (no plugin checkouts)."""

    def test_every_entry_pins_a_commit_beside_its_tag(self):
        catalog = json.loads((HERE.parent / ".claude-plugin" / "marketplace.json").read_text())
        self.assertTrue(catalog["plugins"])
        for entry in catalog["plugins"]:
            with self.subTest(plugin=entry["name"]):
                source = entry["source"]
                if source.get("source") == "git-subdir":
                    # A plugin inside a product repo may pin that repo's own v<version> tag.
                    self.assertTrue(cr.TAG_RE.match(source.get("ref", ""))
                                    or cr.REPO_TAG_RE.match(source.get("ref", "")), source)
                    cr.source_repo(source)  # raises on a bad url or path
                else:
                    self.assertRegex(source.get("ref", ""), cr.TAG_RE)
                self.assertRegex(source.get("sha", ""), cr.SHA_RE)


class GitSubdirTest(unittest.TestCase):
    """A plugin that lives in a sub-directory of a product repo, pinned to the product's v<version> tag."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.root = tmp / "repos"
        self.catalog_path = tmp / "marketplace.json"
        self.repo = self.root / "bp-product"
        self.repo.mkdir(parents=True)
        git(self.repo, "init", "-q")
        write_manifest(self.repo / "plugin", {"name": "product", "version": "0.1.0-dev.2"})
        git(self.repo, "add", "plugin/.claude-plugin/plugin.json")
        git(self.repo, "commit", "-qm", "release")
        git(self.repo, "tag", "v0.1.0.dev2")
        self.source = {"source": "git-subdir", "url": "https://github.com/example/bp-product.git",
                       "path": "plugin", "ref": "v0.1.0.dev2",
                       "sha": git(self.repo, "rev-parse", "HEAD").strip()}

    def tearDown(self):
        self._tmp.cleanup()

    def run_with(self, **changes):
        source = dict(self.source, **changes)
        self.catalog_path.write_text(json.dumps({"name": "bp", "owner": {"name": "fixture"}, "plugins": [
            {"name": "product", "source": source}]}))
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cr.main(["--repos-root", str(self.root), "--catalog", str(self.catalog_path)])
        return rc, buf.getvalue()

    def test_positive_control_with_note(self):
        rc, out = self.run_with()
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"(?m)^ok   product$")
        self.assertIn("other plugins cannot declare a dependency on this one", out)

    def test_plugin_tag_convention_also_accepted(self):
        git(self.repo, "tag", "product--v0.1.0-dev.2")
        rc, out = self.run_with(ref="product--v0.1.0-dev.2")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("note:", out)

    def test_version_of_repo_tag_differs(self):
        git(self.repo, "tag", "v0.1.0.dev3")
        rc, out = self.run_with(ref="v0.1.0.dev3")
        self.assertEqual(rc, 1, out)
        self.assertIn("plugin.json version '0.1.0-dev.2' is not the version of tag v0.1.0.dev3", out)

    def test_manifest_not_under_path(self):
        rc, out = self.run_with(path="elsewhere")
        self.assertEqual(rc, 1, out)
        self.assertIn("no elsewhere/.claude-plugin/plugin.json at tag v0.1.0.dev2", out)

    def test_bad_url_and_path(self):
        for change, needle in (({"url": "https://example.com/x.git"}, "is not https://github.com/"),
                               ({"path": "../escape"}, "is not a relative directory inside the repo"),
                               ({"path": "/abs"}, "is not a relative directory inside the repo"),
                               ({"path": ""}, "is not a relative directory inside the repo"),
                               ({"ref": "main"}, "ref 'main' is not <plugin>--v<semver>")):
            with self.subTest(change=change):
                rc, out = self.run_with(**change)
                self.assertEqual(rc, 1, out)
                self.assertIn(needle, out)

    def test_same_version(self):
        self.assertTrue(cr.same_version("0.1.0-dev.14", "0.1.0.dev14"))
        self.assertTrue(cr.same_version("1.2.3", "1.2.3"))
        self.assertFalse(cr.same_version("1.10.0", "11.0.0"))
        self.assertFalse(cr.same_version("0.1.0-dev.14", "0.1.0.dev13"))


class SemverTest(unittest.TestCase):
    CASES = [
        ("0.2.1", "^0.2.0", True), ("0.3.0", "^0.2.0", False), ("0.2.1", "^0.3.0", False),
        ("1.4.0", "^1.2.0", True), ("2.0.0", "^1.2.0", False), ("0.0.3", "^0.0.3", True),
        ("0.0.4", "^0.0.3", False), ("1.2.9", "~1.2.0", True), ("1.3.0", "~1.2.0", False),
        ("0.2.1", ">=0.2.0 <0.3.0", True), ("0.3.0", ">=0.2.0 <0.3.0", False),
        ("1.0.0", "1.0.0", True), ("1.0.1", "=1.0.0", False), ("1.5.0", "1.x", True),
        ("2.0.0", "1.x", False), ("3.0.0", "^1.0.0 || ^3.0.0", True), ("1.0.0-rc.1", "^1.0.0", False),
        ("1.0.0-rc.2", ">=1.0.0-rc.1", True), ("5.0.0", "*", True), ("1.2.0", "1.0.0 - 1.2.0", True),
        ("1.2.1", "1.0.0 - 1.2.0", False), ("1.2.5", "<=1.2", True), ("1.3.0", "<=1.2", False),
        ("1.3.0", ">1.2", True), ("1.2.5", ">1.2", False), ("0.2.1", ">= 0.2.0", True),
        # A bound the check adds itself admits no prerelease; a -0 that the range names is one like any other.
        ("1.3.0-alpha.1", "<=1.2 >=1.3.0-alpha.0", False), ("0.7.0-rc.1", "^0.6.0 >=0.7.0-rc.1", False),
        ("1.3.0-alpha.1", "<1.3 >=1.3.0-alpha.0", False), ("0.6.0-0", ">=0.6.0-0", True), ("0.6.0-0", "=0.6.0-0", True),
        ("0.6.0-rc.1", "^0.6.0-0", True), ("0.7.0-0", "^0.6.0", False),
        # Build metadata, with a "-" in it or not, is no part of the version that counts.
        ("0.6.0-rc.1", ">=0.6.0+build-0", False), ("0.6.0", "=0.6.0+build-0", True), ("0.6.0-rc.1", "=0.6.0-rc.1+b-0", True),
    ]

    def test_ranges(self):
        for version, rng, want in self.CASES:
            with self.subTest(version=version, range=rng):
                self.assertIs(cr.satisfies(version, rng), want)

    def test_unreadable(self):
        for rng in ("^abc", ">>1", "1.2.3.4"):
            with self.subTest(range=rng):
                with self.assertRaises(ValueError):
                    cr.satisfies("1.0.0", rng)


class ReleaseNotesTest(unittest.TestCase):
    def test_the_comment_names_who_needs_no_entry(self):
        text = (HERE.parent / ".github/workflows/release-notes.yml").read_text()
        self.assertIn("user.login != 'dependabot[bot]'", text)
        self.assertIn("Dependabot", "".join(line for line in text.splitlines() if line.startswith("#")))


if __name__ == "__main__":
    unittest.main()

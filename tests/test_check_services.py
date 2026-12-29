"""catalog/v1 service entries: scripts/check-services.py. Hermetic, no network."""

import copy
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_services", ROOT / "scripts" / "check-services.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

DOC = json.loads((ROOT / "catalog/services.json").read_text())
PLUGINS = {p["name"] for p in json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]}
PORTS = (ROOT / "PORTS.md").read_text()



def entry_port(name):
    return next(e for e in DOC["services"] if e["name"] == name)["ports"][0]["default"]


def first_image(name):
    """The ref of the entry's first image, from the catalog, so that a release does not change this test."""
    return next(e for e in DOC["services"] if e["name"] == name)["images"][0]["ref"]


# Every rule, each with an entry it must refuse. The entry changed is the one named (agentxdr has
# an install and serves health/v1; event-router uses the shared release workflow's signer).
BAD = [
    ("agentxdr", {"ref": "v9.9.9"}, "is not v<version>"),
    ("agentxdr", {"commit": "main"}, "commit is not 40 hex"),
    ("agentxdr", {"images__0__digest": "latest"}, "digest of"),
    ("agentxdr", {"images__0__ref": "ghcr.io/bulletproofsoftwareai/bulletproof-agentxdr:latest"}, "image ref"),
    ("agentxdr", {"images": []}, "at least one image"),
    ("memory", {"images__1__ref": first_image("memory")}, "listed twice"),
    ("agentxdr", {"signer__certificate_identity_regexp": "^https://github.com/evil/repo/"}, "signer identity"),
    ("agentxdr", {"signer__certificate_identity_regexp": "^https://github.com/BulletproofSoftwareAI/bulletproof-memory/"}, "signer identity"),
    ("event-router", {"signer__github_workflow_repository": "BulletproofSoftwareAI/bulletproof-memory"}, "github_workflow_repository"),
    ("event-router", {"signer__github_workflow_repository": None}, "github_workflow_repository"),
    ("agentxdr", {"signer__certificate_oidc_issuer": "https://accounts.google.com"}, "issuer"),
    ("agentxdr", {"install__script": "https://example.com/install.sh"}, "install script is not"),
    ("agentxdr", {"install__sha256": "abc"}, "install sha256"),
    ("agentxdr", {"off_switch": None}, "must name its off_switch"),
    ("agentxdr", {"ports__0__default": 8999}, "is not in PORTS.md"),
    ("agentxdr", {"ports__0__default": ".*"}, "is not a whole number from 1024 to 65535"),
    ("agentxdr", {"ports__0__default": str(entry_port("agentxdr"))}, "is not a whole number from 1024 to 65535"),
    ("agentxdr", {"ports__0__default": 80}, "is not a whole number from 1024 to 65535"),
    ("agentxdr", {"ports__0__env": "OTHER_PORT"}, "is not in PORTS.md"),
    ("event-router", {"ports__0__default": 8086}, "is not in PORTS.md"),
    ("agentxdr", {"health__port": 9999}, "health port"),
    ("agentxdr", {"health__path": "health"}, "health path"),
    ("agentxdr", {"contracts__provides": ["events/v1"]}, "disagree about health/v1"),
    ("memory", {"contracts__provides": ["memory-mcp/v1", "health/v1"]}, "disagree about health/v1"),
    ("event-router", {"contracts__consumes": ["events"]}, "must be unique"),
    ("agentxdr", {"name": "governance"}, "already used"),
    ("agentxdr", {"name": "event-router"}, "already used"),
    ("agentxdr", {"signer": None}, "missing signer"),
    ("agentxdr", {"surprise": 1}, "unknown fields"),
    ("agentxdr", {"optional_links__0__tool": "no-such-tool"}, "is not a service or plugin in the catalog"),
    ("authz-broker", {"optional_links__0__tool": "authz-broker"}, "names the entry itself"),
    ("agentxdr", {"optional_links__1__tool": "authz-broker"}, "names a tool more than once"),
]


def entry_named(doc, name):
    return next(e for e in doc["services"] if e["name"] == name)


def with_entry(name, changes):
    doc = copy.deepcopy(DOC)
    entry = entry_named(doc, name)
    for path, value in changes.items():
        target = entry
        *parents, leaf = path.split("__")
        for p in parents:
            target = target[int(p)] if isinstance(target, list) else target[p]
        if isinstance(target, list):
            target[int(leaf)] = value
        elif value is None:
            del target[leaf]
        else:
            target[leaf] = value
    return doc


class CheckServicesTest(unittest.TestCase):
    def test_the_catalog_as_committed_passes(self):
        self.assertEqual(cs.check(DOC, PLUGINS, PORTS), [])

    def test_services_stay_out_of_the_plugin_file(self):
        self.assertFalse({s["name"] for s in DOC["services"]} & PLUGINS)

    def test_each_rule_refuses_a_bad_entry(self):
        for name, changes, problem in BAD:
            with self.subTest(entry=name, changes=changes):
                bad = cs.check(with_entry(name, changes), PLUGINS, PORTS)
                self.assertTrue(any(problem in line for line in bad), bad)

    def test_an_entry_without_install_or_health_is_allowed(self):
        """A tool that ships no install.sh and no health/v1 is listed by its signed images alone."""
        doc = with_entry("agentxdr", {"install": None, "off_switch": None, "health": None,
                                      "contracts__provides": []})
        self.assertEqual(cs.check(doc, PLUGINS, PORTS), [])

    def test_an_optional_link_may_name_a_plugin(self):
        """Install names are unique across services and plugins, so a link may name either."""
        plugin = sorted(PLUGINS)[0]
        self.assertEqual(cs.check(with_entry("agentxdr", {"optional_links__1__tool": plugin}), PLUGINS, PORTS), [])

    def test_every_optional_link_in_the_catalog_names_a_catalog_tool(self):
        names = {e["name"] for e in DOC["services"]} | PLUGINS
        for e in DOC["services"]:
            for link in e.get("optional_links", []):
                with self.subTest(entry=e["name"], tool=link["tool"]):
                    self.assertIn(link["tool"], names)

    def test_the_shared_identity_is_only_accepted_with_the_repository_pinned(self):
        entry = entry_named(DOC, "event-router")
        self.assertEqual(entry["signer"]["certificate_identity_regexp"], cs.SHARED_IDENTITY)
        self.assertEqual(entry["signer"]["github_workflow_repository"], entry["repo"])

    def test_every_service_entry_validates_against_the_json_schema_shape(self):
        """The checker's field lists agree with services.schema.json (no jsonschema dependency)."""
        schema = json.loads((ROOT / "catalog/services.schema.json").read_text())["$defs"]["service"]
        self.assertEqual(set(schema["required"]), set(cs.REQUIRED))
        self.assertEqual(set(schema["properties"]) - set(schema["required"]), cs.OPTIONAL)


class RemotePinsTest(unittest.TestCase):
    """--remote compares every pin with what is published; the network calls are stubbed here."""

    def setUp(self):
        self.entry = entry_named(DOC, "agentxdr")
        self.published = {"commit": self.entry["commit"], "sha": self.entry["install"]["sha256"],
                          "digest": self.entry["images"][0]["digest"]}
        self.saved = (cs.remote_commit, cs.remote_sha256, cs.remote_image_digest, cs.cosign_verify)
        cs.remote_commit = lambda repo, ref: self.published["commit"]
        cs.remote_sha256 = lambda url: self.published["sha"]
        cs.remote_image_digest = lambda ref: self.published["digest"]

    def tearDown(self):
        cs.remote_commit, cs.remote_sha256, cs.remote_image_digest, cs.cosign_verify = self.saved

    def test_pins_that_match_what_is_published_pass(self):
        self.assertEqual(cs.check_remote(self.entry), [])

    def test_each_pin_that_differs_from_what_is_published_fails(self):
        for key, problem in (("commit", "resolves to"), ("sha", "install.sh has sha256"), ("digest", "serves")):
            with self.subTest(pin=key):
                good = self.published[key]
                self.published[key] = "0" * len(good)
                try:
                    bad = cs.check_remote(self.entry)
                finally:
                    self.published[key] = good
                self.assertEqual(len(bad), 1, bad)
                self.assertIn(problem, bad[0])

    def test_every_image_of_a_multi_image_entry_is_compared(self):
        memory = entry_named(DOC, "memory")
        served = {i["ref"]: i["digest"] for i in memory["images"]}
        served[memory["images"][1]["ref"]] = "sha256:" + "0" * 64
        cs.remote_image_digest = lambda ref: served[ref]
        cs.remote_commit = lambda repo, ref: memory["commit"]
        bad = cs.check_remote(memory)
        self.assertEqual(len(bad), 1, bad)
        self.assertIn(memory["images"][1]["ref"], bad[0])

    def test_an_entry_without_install_fetches_no_install_script(self):
        def no_fetch(url):
            raise AssertionError(f"fetched {url}")
        cs.remote_sha256 = no_fetch
        router = entry_named(DOC, "event-router")
        cs.remote_commit = lambda repo, ref: router["commit"]
        cs.remote_image_digest = lambda ref: router["images"][0]["digest"]
        self.assertEqual(cs.check_remote(router), [])

    def test_signature_check_passes_the_pinned_digest_and_the_entry_signer_to_cosign(self):
        calls = []
        cs.cosign_verify = lambda image, signer, ref: (calls.append((image, signer, ref)) or (True, ""))
        memory = entry_named(DOC, "memory")
        self.assertEqual(cs.check_signatures(memory), [])
        self.assertEqual([c[0] for c in calls],
                         [f"{i['ref'].rsplit(':', 1)[0]}@{i['digest']}" for i in memory["images"]])
        self.assertTrue(all(c[1] is memory["signer"] and c[2] == memory["ref"] for c in calls))

    def test_a_signature_made_for_another_release_does_not_verify(self):
        """The signer is the same for every release of a tool, so cosign must also be asked for the release's tag."""
        router = entry_named(DOC, "event-router")
        signed_for = {}

        def cosign(cmd, **_kwargs):  # refuses like cosign does, by the options it is given
            asked = dict(zip(cmd[3::2], cmd[4::2]))
            ok = asked.get("--certificate-github-workflow-ref", signed_for["ref"]) == signed_for["ref"]
            return subprocess.CompletedProcess(cmd, 0 if ok else 1, "", "" if ok else "expected GithubWorkflowRef")
        with mock.patch.object(cs.subprocess, "run", cosign):
            signed_for["ref"] = f"refs/tags/{router['ref']}"
            self.assertEqual(cs.check_signatures(router), [])
            signed_for["ref"] = "refs/tags/v0.0.1"
            bad = cs.check_signatures(router)
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("GithubWorkflowRef", bad[0])

    def test_a_signature_that_does_not_verify_fails(self):
        cs.cosign_verify = lambda image, signer, ref: (False, "no matching signatures")
        bad = cs.check_signatures(entry_named(DOC, "agentxdr"))
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("no matching signatures", bad[0])


if __name__ == "__main__":
    unittest.main()

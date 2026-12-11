"""catalog/v1 service entries (DRAFT): scripts/check-services.py. Hermetic, no network."""

import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_services", ROOT / "scripts" / "check-services.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

DOC = json.loads((ROOT / "catalog/services.json").read_text())
PLUGINS = {p["name"] for p in json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]}
PORTS = (ROOT / "PORTS.md").read_text()

BAD = [
    ({"ref": "v9.9.9"}, "is not v<version>"),
    ({"commit": "main"}, "commit is not 40 hex"),
    ({"image__digest": "latest"}, "digest is not sha256"),
    ({"image__ref": "ghcr.io/bulletproofsoftwareai/bulletproof-agentxdr:latest"}, "image ref is not"),
    ({"image__cosign__certificate_identity_regexp": "^https://github.com/evil/repo/"}, "cosign identity"),
    ({"install__script": "https://example.com/install.sh"}, "install script is not"),
    ({"port__default": 8999}, "is not in PORTS.md"),
    ({"contracts__provides": ["events/v1"]}, "must provide health/v1"),
    ({"name": "governance"}, "already used"),
    ({"off_switch": None}, "missing off_switch"),
    ({"surprise": 1}, "unknown fields"),
]


def with_entry(changes):
    doc = copy.deepcopy(DOC)
    entry = doc["services"][0]
    for path, value in changes.items():
        target = entry
        *parents, leaf = path.split("__")
        for p in parents:
            target = target[p]
        if value is None:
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
        for changes, problem in BAD:
            with self.subTest(changes=changes):
                bad = cs.check(with_entry(changes), PLUGINS, PORTS)
                self.assertTrue(any(problem in line for line in bad), bad)


class RemotePinsTest(unittest.TestCase):
    """--remote compares every pin with what is published; the network calls are stubbed here."""

    def setUp(self):
        self.entry = DOC["services"][0]
        self.published = {"commit": self.entry["commit"], "sha": self.entry["install"]["sha256"],
                          "digest": self.entry["image"]["digest"]}
        self.saved = (cs.remote_commit, cs.remote_sha256, cs.remote_image_digest)
        cs.remote_commit = lambda repo, ref: self.published["commit"]
        cs.remote_sha256 = lambda url: self.published["sha"]
        cs.remote_image_digest = lambda ref: self.published["digest"]

    def tearDown(self):
        cs.remote_commit, cs.remote_sha256, cs.remote_image_digest = self.saved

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


if __name__ == "__main__":
    unittest.main()

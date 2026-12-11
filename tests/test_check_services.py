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


if __name__ == "__main__":
    unittest.main()

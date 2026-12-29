"""demo/planted-flaw/rehearse.py: what counts as expected, and how the credential guard is asked. Hermetic: a small
stand-in for the kernel's recorder, no network."""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rehearse", ROOT / "demo" / "planted-flaw" / "rehearse.py")
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)

# Records what the guard was given, and the decision of a guard that is on or off.
RECORDER = """import json, pathlib, sys
a = sys.argv
given = json.loads(pathlib.Path(a[a.index("--stdin") + 1]).read_bytes())
runs = pathlib.Path(a[a.index("--project") + 1]) / ".conductor" / "runs"
runs.mkdir(parents=True, exist_ok=True)
(runs / (a[a.index("--name") + 1] + ".json")).write_text(json.dumps({
    "hook_decision": %s, "tool": given["tool_name"], "planted": "sk-proj-" in given["tool_input"]["content"]}))
"""


def result(errors):
    """A `secret` scenario in which everything went as expected, with these --require-complete errors."""
    says = {c: " ".join(rh.REFUSAL_SAYS[c]) for c in rh.CHECKS}
    guard = "w2-13-credential-guard"
    return {"verdicts": {c: "refused" if c == guard else "passed" for c in rh.CHECKS},
            "outputs": {guard: says[guard]}, "records": {guard: rh.REFUSAL_RECORD[guard]}, "verify": 0, "complete": 1,
            "complete_report": {"ok": False, "errors": errors}, "tests": {rh.INJECTION_TEST: "passed"},
            "requirements": {"FR-1": "proven", "FR-2": "proven", "FR-3": "proven"}}


class Judge(unittest.TestCase):
    EXPECTED = {"code": "incomplete", "message": "w2-13-credential-guard is refused"}

    def judge(self, errors):
        return rh.judge("secret", ("w2-13-credential-guard",), result(errors))

    def test_only_incomplete_findings_are_as_expected(self):
        self.assertEqual(self.judge([self.EXPECTED]), [])

    def test_any_other_entry_is_not(self):
        for other in ("the signature is wrong", None, ["incomplete"], {"code": "signature"}):
            with self.subTest(other=other):
                self.assertIn("--require-complete did not fail with only 'incomplete' findings",
                              self.judge([self.EXPECTED, other]))


class CredentialGuard(unittest.TestCase):
    def ask(self, decision, taken=()):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for folder in taken:
                (work / folder).mkdir(parents=True)
            (work / "kernel" / "scripts").mkdir(parents=True)
            (work / "kernel" / "scripts" / "record-run.py").write_text(RECORDER % decision)
            env = {"PATH": os.environ["PATH"], "HOME": tmp, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                   "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                   "GIT_COMMITTER_EMAIL": "t@example.invalid"}
            try:
                rh.require_guard(work, {"kernel": work / "kernel", "governance": work / "governance"}, env)
            finally:
                self.record = json.loads(next(work.rglob("w2-13-credential-guard.json")).read_text())
                self.left = [p for p in work.rglob("*") if p.is_file() and b"sk-proj-" in p.read_bytes()
                             and p.name != "record-run.py"]

    def test_a_guard_that_refuses_the_planted_key_is_on(self):
        self.ask("'deny'")
        self.assertEqual((self.record["tool"], self.record["planted"]), ("Write", True))

    def test_a_guard_that_lets_it_pass_stops_the_rehearsal(self):
        with self.assertRaisesRegex(rh.RehearsalError, "did not refuse a planted key"):
            self.ask("None")

    def test_an_output_folder_with_the_name_of_the_check_is_no_clash(self):
        self.ask("'deny'", taken=("guard-check/notes",))
        self.assertTrue(self.record["planted"])

    def test_the_planted_key_can_spell_no_placeholder(self):
        keys = {rh.planted_key() for _ in range(5000)}
        self.assertEqual(len(keys), 5000)
        for key in keys:
            self.assertRegex(key, r"\Ask-proj-[0-9]{40}\Z")

    def test_the_planted_key_is_in_no_file(self):
        self.ask("'deny'")
        self.assertEqual(self.left, [])


if __name__ == "__main__":
    unittest.main()

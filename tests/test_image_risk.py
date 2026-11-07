"""Tests for scripts/image-risk.py, run with `python3 -m unittest discover -s tests`.

A fake `trivy` on PATH prints a canned stdout and exits with a canned code, so every exit
path is exercised without a real scan. The fail-closed cases are the point: trivy exit 0
with empty, non-JSON or Results-less output must be exit 2, never a PASS.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "image-risk.py"

FAKE_TRIVY = """#!/bin/sh
cat "$FAKE_TRIVY_STDOUT"
exit "$FAKE_TRIVY_RC"
"""


def vuln(sev, pkg, fixed=""):
    return {"Severity": sev, "PkgName": pkg, "InstalledVersion": "1.0", "VulnerabilityID": "CVE-2026-0001-" + pkg,
            "FixedVersion": fixed}


def report(*results):
    return json.dumps({"Metadata": {"OS": {"Family": "alpine", "Name": "3.20.10"}}, "Results": list(results)})


class ImageRiskTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        bindir = self.tmp / "bin"
        bindir.mkdir()
        (bindir / "trivy").write_text(FAKE_TRIVY)
        (bindir / "trivy").chmod(0o755)
        self.env = {"PATH": f"{bindir}:/usr/bin:/bin", "HOME": str(self.tmp)}
        self.out = self.tmp / "SECURITY-ACCEPTED-RISK.md"

    def tearDown(self):
        self._tmp.cleanup()

    def run_with(self, stdout: str, rc: int = 0):
        (self.tmp / "stdout").write_text(stdout)
        env = dict(self.env, FAKE_TRIVY_STDOUT=str(self.tmp / "stdout"), FAKE_TRIVY_RC=str(rc))
        return subprocess.run([sys.executable, str(SCRIPT), "img:tag", str(self.out), "--repo-name", "demo"],
                              capture_output=True, text=True, env=env, timeout=60)

    # --- fail closed: exit 2, no report, never PASS ------------------------
    def assertUntrusted(self, p, why):
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertNotIn("PASS", p.stdout)
        self.assertIn(why, p.stderr)
        self.assertFalse(self.out.exists(), "a report was written for an untrusted scan")

    def test_empty_stdout(self):
        self.assertUntrusted(self.run_with(""), "printed nothing on stdout")

    def test_whitespace_stdout(self):
        self.assertUntrusted(self.run_with("\n  \n"), "printed nothing on stdout")

    def test_non_json_stdout(self):
        p = self.run_with("FATAL something went wrong\n")
        self.assertUntrusted(p, "stdout is not JSON")
        self.assertNotIn("Traceback", p.stderr)

    def test_missing_results_key(self):
        self.assertUntrusted(self.run_with(json.dumps({"Metadata": {}})), "no Results key")

    def test_null_results(self):
        self.assertUntrusted(self.run_with(json.dumps({"Results": None})), "not a non-empty list")

    def test_empty_results(self):
        self.assertUntrusted(self.run_with(json.dumps({"Results": []})), "not a non-empty list")

    def test_json_not_an_object(self):
        self.assertUntrusted(self.run_with("[]"), "not a report object")

    def test_trivy_nonzero(self):
        p = self.run_with("", rc=1)
        self.assertEqual(p.returncode, 2)
        self.assertFalse(self.out.exists())

    # --- trivy cannot be started at all: exit 2 (untrusted), never exit 1 with a traceback --
    def run_without_trivy(self):
        env = dict(self.env, PATH=str(self.tmp / "bin"))  # holds no trivy once removed
        return subprocess.run([sys.executable, str(SCRIPT), "img:tag", str(self.out), "--repo-name", "demo"],
                              capture_output=True, text=True, env=env, timeout=60)

    def test_trivy_missing_from_path(self):
        (self.tmp / "bin" / "trivy").unlink()
        p = self.run_without_trivy()
        self.assertUntrusted(p, "cannot run trivy")
        self.assertIn("PATH", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_trivy_not_executable(self):
        (self.tmp / "bin" / "trivy").chmod(0o644)
        p = self.run_without_trivy()
        self.assertUntrusted(p, "cannot run trivy")
        self.assertNotIn("Traceback", p.stderr)

    def test_accepted_risk_text_does_not_assert_the_dockerfile_upgrades(self):
        # The script cannot know what the consumer's Dockerfile does: the sentence must be conditional.
        p = self.run_with(report({"Target": "os", "Class": "os-pkgs", "Vulnerabilities": [vuln("HIGH", "zlib")]}))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        text = self.out.read_text()
        self.assertNotIn("(the Dockerfile upgrades OS packages at build time)", text)
        self.assertIn("if the Dockerfile upgrades OS packages at build time", text)

    # --- bytes trivy may print that are not UTF-8: exit 2, never a traceback ----
    def run_with_bytes(self, stdout: bytes, rc: int = 0, stderr: bytes = b""):
        (self.tmp / "stderr").write_bytes(stderr)
        (self.tmp / "bin" / "trivy").write_text(FAKE_TRIVY.replace("cat \"$FAKE_TRIVY_STDOUT\"",
                                                                    "cat \"$FAKE_TRIVY_STDOUT\"\ncat \"$FAKE_TRIVY_STDERR\" >&2"))
        (self.tmp / "stdout").write_bytes(stdout)
        env = dict(self.env, FAKE_TRIVY_STDOUT=str(self.tmp / "stdout"), FAKE_TRIVY_STDERR=str(self.tmp / "stderr"),
                   FAKE_TRIVY_RC=str(rc), LANG="en_US.UTF-8")
        return subprocess.run([sys.executable, str(SCRIPT), "img:tag", str(self.out), "--repo-name", "demo"],
                              capture_output=True, text=True, errors="replace", env=env, timeout=60)

    def test_non_utf8_stdout(self):
        # trivy exit 0 with a valid-looking report that holds non-UTF-8 bytes.
        p = self.run_with_bytes(b'{"Results":[{"Target":"\xff\xfe","Class":"os-pkgs"}]}\n')
        self.assertUntrusted(p, "stdout is not UTF-8")
        self.assertNotIn("Traceback", p.stderr)

    def test_non_utf8_stderr_on_trivy_failure(self):
        # trivy exit 1 whose stderr is not UTF-8: still exit 2, the message echoed, no traceback.
        p = self.run_with_bytes(b"", rc=1, stderr=b"fatal: bad \xff\xfe name\n")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("fatal: bad", p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertFalse(self.out.exists())

    # --- structurally malformed reports: exit 2 with a message, never a traceback --
    def assertMalformed(self, report_obj, why):
        p = self.run_with(json.dumps(report_obj))
        self.assertUntrusted(p, "the report is malformed: " + why)
        self.assertNotIn("Traceback", p.stderr)

    def test_results_entry_null(self):
        self.assertMalformed({"Results": [None]}, "Results[0] is NoneType, not an object")

    def test_results_entry_not_an_object(self):
        self.assertMalformed({"Results": [{"Class": "os-pkgs"}, "x"]}, "Results[1] is str, not an object")

    def test_vulnerabilities_not_a_list(self):
        self.assertMalformed({"Results": [{"Class": "os-pkgs", "Vulnerabilities": "x"}]},
                             "Results[0].Vulnerabilities is str, not a list")

    def test_vulnerability_not_an_object(self):
        self.assertMalformed({"Results": [{"Class": "os-pkgs", "Vulnerabilities": [vuln("HIGH", "a"), None]}]},
                             "Results[0].Vulnerabilities[1] is NoneType, not an object")

    def test_metadata_null(self):
        self.assertMalformed({"Metadata": None, "Results": [{"Class": "os-pkgs"}]}, "Metadata is NoneType, not an object")

    def test_metadata_os_not_an_object(self):
        self.assertMalformed({"Metadata": {"OS": "alpine"}, "Results": [{"Class": "os-pkgs"}]},
                             "Metadata.OS is str, not an object")

    def test_null_fields_and_no_metadata_still_scan(self):
        # Legal shapes stay readable: no Metadata, OS null, Vulnerabilities null, null fields.
        p = self.run_with(json.dumps({"Results": [{"Target": "os", "Class": "os-pkgs", "Vulnerabilities": None}]}))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        p = self.run_with(json.dumps({"Metadata": {"OS": None}, "Results": [
            {"Target": "os", "Class": "os-pkgs", "Vulnerabilities": [vuln("HIGH", "b"), dict(vuln("HIGH", "a"), PkgName=None)]}]}))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("| HIGH | b |", self.out.read_text())

    # --- the existing rule still holds ----------------------------------------
    def test_no_findings_passes(self):
        p = self.run_with(report({"Target": "img (alpine 3.20.10)", "Class": "os-pkgs"}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("image-risk: PASS", p.stdout)
        self.assertIn("Accepted: **0**", self.out.read_text())

    def test_os_high_without_fix_is_accepted(self):
        p = self.run_with(report({"Target": "os", "Class": "os-pkgs", "Vulnerabilities": [vuln("HIGH", "busybox")]}))
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("| HIGH | busybox |", self.out.read_text())

    def test_os_critical_with_fix_blocks(self):
        p = self.run_with(report({"Target": "os", "Class": "os-pkgs",
                                  "Vulnerabilities": [vuln("CRITICAL", "openssl", "3.0.9")]}))
        self.assertEqual(p.returncode, 1)
        self.assertIn("BLOCKERS: 1", p.stdout)

    def test_language_high_blocks_even_without_fix(self):
        p = self.run_with(report({"Target": "app/package-lock.json", "Class": "lang-pkgs",
                                  "Vulnerabilities": [vuln("HIGH", "joi")]}))
        self.assertEqual(p.returncode, 1)
        self.assertIn("joi", p.stdout)

    def test_help_prints_rules_and_exit_codes(self):
        p = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0)
        for needle in ("BLOCK", "ACCEPT", "Exit codes:", "0  nothing blocks", "1  blockers", "2  the scan cannot be trusted",
                       "FROM scratch"):
            self.assertIn(needle, p.stdout)

    def test_package_less_image_exits_2(self):
        # What trivy 0.69.1 prints for a target with no packages: a report with no Results key.
        p = self.run_with(json.dumps({"SchemaVersion": 2, "ArtifactName": "scratch-img:tag",
                                      "ArtifactType": "container_image"}))
        self.assertUntrusted(p, "no Results key")


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""image-risk.py <image> <out.md> [--repo-name NAME]

Release rule for bulletproof container images:
  BLOCK  any HIGH/CRITICAL vulnerability that has a fixed version (upgrade it), and
         any HIGH/CRITICAL in a language package (pip/npm/…), fixed or not.
  ACCEPT HIGH/CRITICAL in base-OS packages with NO fixed version upstream, recorded in <out.md>
         (docs/SECURITY-ACCEPTED-RISK.md) so the risk is visible and dated, not silent.

Runs `trivy image --format json`.

Exit codes:
  0  nothing blocks (the report is written)
  1  blockers, listed on stdout (the report is still written)
  2  the scan cannot be trusted, nothing is written: trivy could not be started (not on PATH
     or not executable), trivy exited non-zero, or it exited 0 but
     printed no JSON, stdout that is not UTF-8, JSON that is not an object, or no `Results`
     list (missing, null or empty, so no target was scanned), or a report whose structure is
     malformed (`Metadata` or `Metadata.OS` not an object, a `Results` entry or a
     vulnerability not an object, `Vulnerabilities` not a list). An empty scan is never a PASS.
     This includes, by design, an image with no OS or language packages (for example one
     built FROM scratch around a static binary): trivy finds nothing to scan and reports no
     Results, so there is no evidence to pass. Check such an image's contents another way.
"""
import argparse
import datetime
import json
import subprocess
import sys

SEV = ("CRITICAL", "HIGH")


def parse_report(stdout: str):
    """(report, None) for a usable trivy JSON report, else (None, reason)."""
    if not (stdout or "").strip():
        return None, "printed nothing on stdout"
    try:
        data = json.loads(stdout)
    except ValueError as e:
        return None, f"stdout is not JSON ({e})"
    if not isinstance(data, dict):
        return None, f"the JSON is a {type(data).__name__}, not a report object"
    if "Results" not in data:
        return None, "the report has no Results key (no target was scanned)"
    if not isinstance(data["Results"], list) or not data["Results"]:
        return None, f"the report's Results is {data['Results']!r}, not a non-empty list"
    bad = _malformed(data)
    if bad:
        return None, f"the report is malformed: {bad}"
    return data, None


def _malformed(data: dict):
    """Why the report's structure is not one this script can read, or None."""
    if "Metadata" in data:
        meta = data["Metadata"]
        if not isinstance(meta, dict):
            return f"Metadata is {type(meta).__name__}, not an object"
        if meta.get("OS") is not None and not isinstance(meta["OS"], dict):
            return f"Metadata.OS is {type(meta['OS']).__name__}, not an object"
    for i, res in enumerate(data["Results"]):
        if not isinstance(res, dict):
            return f"Results[{i}] is {type(res).__name__}, not an object"
        vulns = res.get("Vulnerabilities")
        if vulns is None:
            continue
        if not isinstance(vulns, list):
            return f"Results[{i}].Vulnerabilities is {type(vulns).__name__}, not a list"
        for j, v in enumerate(vulns):
            if not isinstance(v, dict):
                return f"Results[{i}].Vulnerabilities[{j}] is {type(v).__name__}, not an object"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("out")
    ap.add_argument("--repo-name", default="")
    ap.add_argument("--timeout", default="20m", help="trivy scan timeout (large tool images exceed trivy's 5m default)")
    a = ap.parse_args()
    try:
        r = subprocess.run(["trivy", "image", "--quiet", "--timeout", a.timeout, "--format", "json",
                            "--severity", ",".join(SEV), a.image],
                           capture_output=True)
    except OSError as e:  # not on PATH, not executable: there is no scan, so it cannot be trusted
        print(f"image-risk: cannot run trivy ({e}); is it installed and on PATH?", file=sys.stderr)
        return 2
    err = r.stderr.decode("utf-8", "replace")  # only echoed: never let its bytes crash the exit path
    if r.returncode != 0:
        print(err[-2000:], file=sys.stderr)
        return 2
    try:
        out = r.stdout.decode("utf-8")
    except UnicodeDecodeError as e:
        data, why = None, f"stdout is not UTF-8 ({e})"
    else:
        data, why = parse_report(out)
    if data is None:
        print(f"image-risk: trivy exited 0 but {why}; refusing to PASS an unverified scan", file=sys.stderr)
        if err:
            print(err[-2000:], file=sys.stderr)
        return 2
    os_name = (data.get("Metadata", {}).get("OS") or {})
    os_label = f"{os_name.get('Family', '?')} {os_name.get('Name', '')}".strip()
    blockers, accepted = [], []
    for res in data["Results"]:
        is_os = res.get("Class") == "os-pkgs"
        for v in res.get("Vulnerabilities") or []:
            row = tuple(str(x or "") for x in (v.get("Severity"), v.get("PkgName"), v.get("InstalledVersion"),
                                               v.get("VulnerabilityID"), v.get("FixedVersion"), res.get("Target")))
            (accepted if is_os and not v.get("FixedVersion") else blockers).append(row)
    today = datetime.date.today().isoformat()
    lines = [f"# Accepted security risk — container image{(' — ' + a.repo_name) if a.repo_name else ''}", "",
             f"Generated {today} by `image-risk.py` from `trivy image --severity HIGH,CRITICAL` on the release image.",
             f"Base OS: {os_label}.", "",
             "These HIGH/CRITICAL findings are in **base operating-system packages for which the distribution has "
             "published no fixed version**. They cannot be removed by upgrading. They are accepted until a fix ships; "
             "rebuilding the image picks the fix up automatically if the Dockerfile upgrades OS packages at build time "
             "(check that it does).",
             "Any vulnerability that HAS a fix, and any vulnerability in an application (language) dependency, blocks "
             "a release instead and is never listed here.", "",
             f"Accepted: **{len(accepted)}** (CRITICAL {sum(1 for x in accepted if x[0]=='CRITICAL')}, "
             f"HIGH {sum(1 for x in accepted if x[0]=='HIGH')}).", "",
             "| Severity | Package | Installed | CVE |", "|---|---|---|---|"]
    for s, p, iv, cve, _, _ in sorted(set(accepted), key=lambda x: (x[0] != "CRITICAL", x[1], x[3])):
        lines.append(f"| {s} | {p} | {iv} | {cve} |")
    with open(a.out, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"accepted (no upstream fix, OS): {len(accepted)} -> {a.out}")
    if blockers:
        print(f"BLOCKERS: {len(blockers)}")
        for s, p, iv, cve, fx, tgt in sorted(set(blockers)):
            print(f"  {s} {p} {iv} {cve} fixed-in={fx or 'none'} [{tgt}]")
        return 1
    print("image-risk: PASS (no fixable or language-package HIGH/CRITICAL)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

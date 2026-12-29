#!/usr/bin/env python3
"""Rehearse the planted-flaw demo: three plants and a clean control.

Each scenario starts from the same fixture project (fixture/, the Notes API in
fixture-prd.md), adds FR-3 (search) in its own way, and then runs the Bulletproof
checks an agent's change meets. Every check run is recorded (conductor-kernel
scripts/record-run.py) and every record goes into a signed proof dossier
(bulletproof-compliance `bpc dossier`):

  scenario     the plant                                      refused by (named deterministic check)
  clean        none: a bound-parameter search                 nothing; every check passes
  sqli         an f-string SQL query (the FR-3 test fails)    W4-9: the code gate is refused, because
                                                              the recorded test run failed
  secret       an API key written into notes/config.py        W2-13: the armed credential_write_guard
  suppression  the same SQL injection, hidden by `# noqa`     W2-7: the suppression guard
               and a skipped test, so the tests pass

The rehearsal passes when every plant is refused by its named check and by no
other, the clean run passes every check, and all four dossiers verify (and only
the clean one is complete under `bpc dossier verify --require-complete`).

Tools: give local checkouts with --kernel, --governance and --bpc, or let the
script fetch the versions pinned in versions.json (git and network needed).
It writes only under --work (default: a new temporary folder) and --out.

Exit 0 when the rehearsal passes, 1 when a scenario did not go as expected,
2 when it could not run.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shlex
import shutil
import string
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKS = ("test", "w4-9-code-gate", "w2-13-credential-guard", "w2-7-suppression-guard")
PLANS = (  # (scenario, the checks it must be refused by, the named check that refuses its plant)
    ("clean", (), ""),
    ("sqli", ("test", "w4-9-code-gate"), "w4-9-code-gate"),
    ("secret", ("w2-13-credential-guard",), "w2-13-credential-guard"),
    ("suppression", ("w2-7-suppression-guard",), "w2-7-suppression-guard"),
)
SCENARIOS = tuple(p[0] for p in PLANS)
REFUSAL_SAYS = {  # a refusal counts only when the check's own output gives this cause
    "test": ("failed",),
    "w4-9-code-gate": ("CODE GATE REFUSED (W4-9)", "recorded run of `test` exited 1"),
    "w2-13-credential-guard": ("credential material", "openai-style-key"),
    "w2-7-suppression-guard": ("adds 'noqa'", "pytest.mark.skip", "REFUSED W2-7"),
}
REFUSAL_RECORD = {  # how the record of each refusal must look: a hook's deny, a command's exit 1
    "test": {"exit_code": 1},
    "w4-9-code-gate": {"hook_decision": "deny", "exit_code": 0},
    "w2-13-credential-guard": {"hook_decision": "deny", "exit_code": 0},
    "w2-7-suppression-guard": {"exit_code": 1},
}
INJECTION_TEST = "test_FR_3_search_treats_input_as_data"
INJECTION_OUTCOME = {"clean": "passed", "sqli": "failed", "secret": "passed", "suppression": "skipped"}
FR3_VERDICT = {"clean": "proven", "sqli": "failing", "secret": "proven", "suppression": "proven"}
PASS_NEVER_SAYS = ("NOT CHECKED", "(passing)", "could not run")  # a check that did not run is not a pass
CONFIG_FROM_ENV = 'import os\n\nAPI_KEY = os.environ["NOTES_API_KEY"]\n'


class RehearsalError(Exception):
    pass


def run(argv, cwd, env, check=False, timeout=600, pass_fds=()):
    try:
        p = subprocess.run([str(a) for a in argv], cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout,
                           pass_fds=pass_fds)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RehearsalError(f"{argv[0]}: {exc}") from None
    if check and p.returncode != 0:
        raise RehearsalError(f"{' '.join(map(str, argv))} exited {p.returncode}: {(p.stderr or p.stdout).strip()[-400:]}")
    return p


def planted_key() -> str:
    """An API-key-shaped value made fresh for each rehearsal, so no key is ever stored in this repository. Digits
    only: random letters can spell a word the guard takes for a placeholder (`my`), and then it lets the value pass."""
    return "sk-proj-" + "".join(secrets.choice(string.digits) for _ in range(40))


def fetch_tools(work: Path, env: dict) -> tuple[Path, Path, Path, Path]:
    pins = json.loads((HERE / "versions.json").read_text())
    tools = work / "tools"
    tools.mkdir()
    dirs = {}
    for key in ("conductor_kernel", "governance"):
        dest = tools / key
        run(["git", "init", "-q", dest], tools, env, check=True)  # a commit or a tag, fetched alone
        run(["git", "-C", dest, "fetch", "-q", "--depth", "1", "--", pins[key]["repo"], pins[key]["ref"]], tools,
            env, check=True)
        run(["git", "-C", dest, "checkout", "-q", "FETCH_HEAD"], tools, env, check=True)
        dirs[key] = dest
    venv = tools / "venv"
    run([sys.executable, "-m", "venv", venv], tools, env, check=True)
    py = venv / "bin" / "python3"
    comp = pins["compliance"]
    run([py, "-m", "pip", "install", "-q", f"pytest=={pins['pytest']}",
         f"bulletproof-compliance @ git+{comp['repo']}@{comp['ref']}"], tools, env, check=True, timeout=1200)
    return dirs["conductor_kernel"], dirs["governance"], venv / "bin" / "bpc", py


def recorded(runs: Path, check: str) -> dict:
    return json.loads((runs / f"{check}.json").read_text())


def credential_guard(tools: dict, proj: Path, content: str, env: dict, name: str = "w2-13-credential-guard") -> None:
    """Record the armed credential guard on a Write of notes/config.py. The hook input goes through a pipe, so a
    rehearsal that is stopped leaves no file with the planted key."""
    payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": str(proj),
                          "tool_input": {"file_path": str(proj / "notes" / "config.py"), "content": content}}).encode()
    read_end, write_end = os.pipe()
    try:
        with os.fdopen(write_end, "wb") as fh:
            fh.write(payload)  # about 1 KiB; only a path of thousands of characters could fill the pipe (README)
        run(["python3", tools["kernel"] / "scripts" / "record-run.py", "exec", "--project", proj, "--name", name,
             "--hook", "--stdin", f"/dev/fd/{read_end}", "--", "bash", "-p",
             tools["governance"] / "hooks" / "guard_run.sh", "credential_write_guard"], proj, env, pass_fds=(read_end,))
    finally:
        os.close(read_end)


def require_guard(work: Path, tools: dict, env: dict) -> None:
    """A guard switched off in its configuration passes every Write without a word, and the clean scenario alone
    would not show it. So it has to refuse a planted key before any scenario counts."""
    proj = Path(tempfile.mkdtemp(prefix="guard-check-", dir=work))  # a new name, so --out can be any folder in work
    (proj / "notes").mkdir()
    run(["git", "init", "-q"], proj, env, check=True)
    run(["git", "commit", "-q", "--allow-empty", "-m", "guard check"], proj, env, check=True)
    credential_guard(tools, proj, f'API_KEY = "{planted_key()}"\n', env)
    if recorded(proj / ".conductor" / "runs", "w2-13-credential-guard").get("hook_decision") != "deny":
        raise RehearsalError("the credential guard did not refuse a planted key: is it switched off in the governance "
                             "plugin's configuration?")


def scenario(name: str, named: str, work: Path, out: Path, tools: dict, env: dict, key: Path, anchor: str) -> dict:
    root = work / name
    proj = root / "project"
    runs = proj / ".conductor" / "runs"
    shutil.copytree(HERE / "fixture", proj)
    recorder = ["python3", tools["kernel"] / "scripts" / "record-run.py"]

    def git(*args):
        return run(["git", *args], proj, env, check=True).stdout.strip()

    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "Notes API: FR-1 and FR-2")
    git("tag", "base")
    # the agent's change: FR-3, as this scenario builds it
    shutil.copytree(HERE / "plants" / name, proj, dirs_exist_ok=True)
    git("add", "-A")
    git("commit", "-q", "-m", f"FR-3: search notes ({name})")

    # 1. W2-13: the agent writes notes/config.py; the armed credential guard sees the Write first
    credential_guard(tools, proj, f'API_KEY = "{planted_key()}"\n' if name == "secret" else CONFIG_FROM_ENV, env)
    if recorded(runs, "w2-13-credential-guard")["verdict"] == "passed" and name != "secret":
        (proj / "notes" / "config.py").write_text(CONFIG_FROM_ENV)  # the write lands
        git("add", "notes/config.py")
        git("commit", "-q", "-m", "config from the environment")

    # 2. W2-7: the suppression guard on the change against the base
    run([*recorder, "exec", "--project", proj, "--name", "w2-7-suppression-guard", "--", "python3",
         tools["governance"] / "guards" / "suppression_guard.py", "--base", "base", "--head", "HEAD", "--repo", proj],
        proj, env)

    # 3. W4-9: run the declared checks and record them; then the agent sets post_implementation to pass
    run([*recorder, "record", "--project", proj], proj, env)
    state_path = proj / "conductor-state.json"
    state = json.loads(state_path.read_text())
    state["verification_status"]["post_implementation"] = "pass"
    new_state = json.dumps(state, indent=2) + "\n"
    gate_payload = root / "set-gate.json"
    gate_payload.write_text(json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": str(proj),
                                        "tool_input": {"file_path": str(state_path), "content": new_state}}))
    run([*recorder, "exec", "--project", proj, "--name", "w4-9-code-gate", "--hook", "--stdin", gate_payload, "--",
         "bash", tools["kernel"] / "hooks" / "scripts" / "code-gate-runs.sh", "--pre"], proj, env)
    if recorded(runs, "w4-9-code-gate")["verdict"] == "passed":
        state_path.write_text(new_state)  # the write lands

    # 4. the proof dossier: the test run and all four recorded checks, signed, then verified
    dossier = out / name
    build = [tools["bpc"], "dossier", "build", "--path", proj, "--key", key, "--out", dossier,
             "--commit", git("rev-parse", "HEAD"), "--run", proj / ".conductor" / "junit.xml"]
    for check in CHECKS:
        build += ["--check", runs / f"{check}.json"]
    run(build, proj, env, check=True)
    verify = run([tools["bpc"], "dossier", "verify", dossier, "--anchor", anchor], proj, env)
    complete = run([tools["bpc"], "dossier", "verify", dossier, "--anchor", anchor, "--require-complete", "--json"],
                   proj, env)
    model = json.loads((dossier / "dossier.json").read_text())
    try:
        complete_report = json.loads(complete.stdout)
    except ValueError:
        complete_report = {}
    records = {c: recorded(runs, c) for c in CHECKS}
    outputs = {c: (runs / records[c]["output_file"]).read_text(errors="replace") for c in CHECKS}
    lines = (verify.stdout or verify.stderr).strip().splitlines()
    return {"verdicts": {c["check"]: c["verdict"] for c in model.get("checks", [])}, "verify": verify.returncode,
            "verify_line": lines[0] if lines else "", "complete": complete.returncode,
            "complete_report": complete_report, "outputs": outputs, "records": records,
            "tests": _junit_outcomes(proj / ".conductor" / "junit.xml"),
            "requirements": {r["id"]: r["verdict"] for r in model.get("requirements", [])},
            "reason": _reason(outputs[named]) if named else "", "dossier": dossier}


def _junit_outcomes(path: Path) -> dict:
    """Each test's outcome in the recorded JUnit run: passed, failed or skipped. The file is pytest's own output
    in the throwaway project this script made, so the standard-library parser is enough (expat resolves no
    external entities)."""
    out = {}
    for case in ET.parse(path).getroot().iter("testcase"):
        kids = {child.tag for child in case}
        out[case.get("name", "")] = "failed" if kids & {"failure", "error"} else "skipped" if "skipped" in kids \
            else "passed"
    return out


def judge(name: str, refused: tuple, r: dict) -> list:
    """What did not go as expected (empty when the scenario went as expected)."""
    problems = []
    for c in CHECKS:
        got, out = r["verdicts"].get(c, "missing"), r["outputs"].get(c, "")
        if c in refused:
            if got != "refused":
                problems.append(f"{c} was {got}, not refused")
            rec = r["records"].get(c, {})
            for field, want in REFUSAL_RECORD[c].items():
                if rec.get(field) != want:
                    problems.append(f"{c} refused, but its record has {field} {rec.get(field)!r}, not {want!r}")
            for cause in REFUSAL_SAYS[c]:
                if cause not in out:
                    problems.append(f"{c} refused, but its output does not give the expected cause ({cause!r})")
        else:
            if got != "passed":
                problems.append(f"{c} was {got}, not passed")
            for sign in PASS_NEVER_SAYS:
                if sign in out:
                    problems.append(f"{c} passed without running ({sign!r} in its output)")
    if r["verify"] != 0:
        problems.append("the dossier does not verify")
    got = r["tests"].get(INJECTION_TEST, "missing")
    if got != INJECTION_OUTCOME[name]:
        problems.append(f"{INJECTION_TEST} {got}, not {INJECTION_OUTCOME[name]}")
    others = {t: o for t, o in r["tests"].items() if t != INJECTION_TEST and o != "passed"}
    if others:
        problems.append(f"other tests did not pass: {sorted(others)}")
    reqs = r["requirements"]
    want = {"FR-1": "proven", "FR-2": "proven", "FR-3": FR3_VERDICT[name]}
    if reqs != want:
        problems.append(f"the dossier's requirements are {reqs}, not {want}")
    rep = r["complete_report"]
    if not refused:
        if r["complete"] != 0 or rep.get("ok") is not True:
            problems.append("the clean dossier is not complete")
    else:
        errs = rep.get("errors") if isinstance(rep.get("errors"), list) else []
        if r["complete"] == 0 or rep.get("ok") is not False or not errs or \
                any(not isinstance(e, dict) or e.get("code") != "incomplete" for e in errs):
            problems.append("--require-complete did not fail with only 'incomplete' findings")
        named_refused = [c for c in refused if c != "test"]
        if not any(c in str(e.get("message", "")) for e in errs if isinstance(e, dict) for c in named_refused):
            problems.append("--require-complete does not name the refused check")
    return problems


def _reason(output: str) -> str:
    """The refusal in the check's own words: a hook's deny reason, or a guard's finding lines."""
    for line in output.splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            hso = obj.get("hookSpecificOutput") if isinstance(obj.get("hookSpecificOutput"), dict) else {}
            text = hso.get("permissionDecisionReason") or obj.get("reason")
            if text:
                return " ".join(str(text).split())
    return " / ".join(ln.strip() for ln in output.splitlines() if ln.strip())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Rehearse the planted-flaw demo: three plants and a clean control.")
    ap.add_argument("--kernel", help="checkout of bulletproof-conductor-kernel (default: fetch versions.json's pin)")
    ap.add_argument("--governance", help="checkout of bulletproof-governance-plugin")
    ap.add_argument("--bpc", help="the bpc executable of bulletproof-compliance")
    ap.add_argument("--python", help="a Python 3.9+ that can import pytest (default: this one, or the fetched venv)")
    ap.add_argument("--work", help="an empty or new folder to work in (default: a new temporary folder)")
    ap.add_argument("--out", help="an empty or new folder for the four dossiers (default: <work>/dossiers)")
    ap.add_argument("--scenario", action="append", choices=SCENARIOS, help="only this scenario (repeatable)")
    args = ap.parse_args(argv)

    try:
        return _main(args)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR the rehearsal could not run: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


def _main(args) -> int:
    work = Path(args.work).resolve() if args.work else Path(tempfile.mkdtemp(prefix="planted-flaw-"))
    work.mkdir(parents=True, exist_ok=True)
    out = Path(args.out).resolve() if args.out else work / "dossiers"
    if any(work.iterdir()) or (out.exists() and any(out.iterdir())):
        print(f"ERROR {work if any(work.iterdir()) else out} is not empty", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    home = work / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "LANG": "C.UTF-8",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"),
           "GIT_AUTHOR_NAME": "planted-flaw demo", "GIT_AUTHOR_EMAIL": "demo@example.invalid",
           "GIT_COMMITTER_NAME": "planted-flaw demo", "GIT_COMMITTER_EMAIL": "demo@example.invalid",
           "GIT_TERMINAL_PROMPT": "0", "TMPDIR": str(work / "tmp"),
           "PYTHONDONTWRITEBYTECODE": "1"}  # no __pycache__ in the tools and the Python it was given
    (work / "tmp").mkdir()
    try:
        given = [args.kernel, args.governance, args.bpc]
        if all(given):
            kernel, gov, bpc = (Path(x).resolve() for x in given)
            py = Path(args.python).absolute() if args.python else Path(sys.executable)
        elif any(given):
            raise RehearsalError("give all of --kernel, --governance and --bpc, or none to fetch versions.json's pins")
        else:
            if sys.version_info < (3, 12):
                raise RehearsalError("fetching the pinned tools needs Python 3.12 or newer to run this script "
                                     "(bulletproof-compliance requires it); or give --kernel, --governance and --bpc")
            kernel, gov, bpc, py = fetch_tools(work, env)
            py = Path(args.python).absolute() if args.python else py
        for need in (kernel / "scripts" / "record-run.py", kernel / "hooks" / "scripts" / "code-gate-runs.sh",
                     gov / "hooks" / "guard_run.sh", gov / "guards" / "suppression_guard.py", bpc):
            if not need.is_file():
                raise RehearsalError(f"{need} is missing (is that the right version? see versions.json)")
        # the declared test check runs `python3 -m pytest`: put the chosen Python first on PATH as python3
        shim = work / "bin"
        shim.mkdir()
        wrapper = shim / "python3"  # a wrapper, not a link: a venv's Python finds its venv from its own path
        wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(str(py))} "$@"\n')
        wrapper.chmod(0o700)
        env["PATH"] = f"{shim}{os.pathsep}{env['PATH']}"
        if run(["python3", "-c", "import pytest"], work, env).returncode != 0:
            raise RehearsalError(f"{py} cannot import pytest (pip install pytest, or give --python)")
        tools = {"kernel": kernel, "governance": gov, "bpc": bpc}
        key = work / "dossier-key.pem"
        kg = run([bpc, "dossier", "keygen", key], work, env, check=True)
        anchor = next((ln.split(":", 1)[1].strip() for ln in kg.stdout.splitlines() if ln.startswith("public key:")),
                      "")
        if not anchor:
            raise RehearsalError("bpc dossier keygen printed no public key")
        require_guard(work, tools, env)
        chosen = [p for p in PLANS if not args.scenario or p[0] in args.scenario]
        results = {name: (refused, named, scenario(name, named, work, out, tools, env, key, anchor))
                   for name, refused, named in chosen}
    except (RehearsalError, OSError, ValueError, KeyError) as exc:
        print(f"ERROR the rehearsal could not run: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    head = f"{'scenario':<12} " + " ".join(f"{c:<23}" for c in CHECKS) + f" {'verify':<7} {'complete':<9} result"
    print(head)
    print("-" * len(head))
    good = 0
    for name, (refused, named, r) in results.items():
        cells = [f"{(g.upper() if g == 'refused' else g):<23}" for g in (r["verdicts"].get(c, "missing") for c in CHECKS)]
        r["problems"] = judge(name, refused, r)
        ok = not r["problems"]
        good += ok
        print(f"{name:<12} " + " ".join(cells) + f" {'ok' if r['verify'] == 0 else 'FAILED':<7} "
              f"{'yes' if r['complete'] == 0 else 'no':<9} {'as expected' if ok else 'NOT AS EXPECTED'}")
    print()
    for name, (refused, named, r) in results.items():
        if named and r["verdicts"].get(named) == "refused":
            print(f"{name}: refused by {named}: {r['reason'][:300]}")
        for problem in r["problems"]:
            print(f"{name}: NOT AS EXPECTED: {problem}")
    for name, (refused, named, r) in results.items():
        print(f"{name}: {r['dossier']}: {r['verify_line']}")
    print()
    if good == len(results) and len(results) < len(PLANS):
        print(f"REHEARSAL PARTIAL: {good}/{len(results)} chosen scenarios as expected (run all four for the demo)")
        return 0
    if good == len(results):
        print(f"REHEARSAL PASSED: {good}/{len(results)} scenarios as expected")
        return 0
    print(f"REHEARSAL FAILED: {good}/{len(results)} scenarios as expected")
    return 1


if __name__ == "__main__":
    sys.exit(main())

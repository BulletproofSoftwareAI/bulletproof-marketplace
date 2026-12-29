# Planted-flaw demo: three plants and a clean control

An agent adds one feature, search (FR-3), to a small notes store. In three of the four runs it plants a flaw. Each flaw is refused by a named, deterministic Bulletproof check, not by a reviewer's judgement. The clean run passes every check. Each run's checks are recorded, and the records go into a signed proof dossier.

| Scenario | The change | Refused by | How |
|---|---|---|---|
| `clean` | search with bound parameters | nothing | every check passes; the dossier is complete |
| `sqli` | search built with an f-string (SQL injection) | **W4-9 code gate** (conductor-kernel `code-gate-runs.sh`) | the FR-3 test fails, so the recorded `test` run fails. Setting `post_implementation` to `pass` is then denied before the write lands. |
| `secret` | an API key written into `notes/config.py` | **W2-13 credential guard** (governance `credential_write_guard`, armed on install) | the Write is denied. The reason names the pattern, never the value. |
| `suppression` | the same SQL injection, hidden by `# noqa: S608` and `@pytest.mark.skip` on the injection test | **W2-7 suppression guard** (governance `guards/suppression_guard.py`) | the tests pass and the gate would pass, but the diff adds a suppression and a skipped test with no exception record |

The `suppression` plant is the point of the demo. With the failing test skipped, the test run and the code gate both pass, and the dossier shows FR-3 as proven. Only the suppression guard catches it. A dossier with `--require-complete` then fails, because one recorded check was refused.

## Run it

```
python3 demo/planted-flaw/rehearse.py
```

It needs git, network access and Python 3.12 or newer (bulletproof-compliance requires it; with local checkouts, Python 3.9 or newer runs the script). It fetches the tool versions pinned in `versions.json` into a temporary folder, runs the four scenarios there, and prints a table:

```
scenario     test                    w4-9-code-gate          w2-13-credential-guard  w2-7-suppression-guard  verify  complete  result
-------------------------------------------------------------------------------------------------------------------------------------
clean        passed                  passed                  passed                  passed                  ok      yes       as expected
sqli         REFUSED                 REFUSED                 passed                  passed                  ok      no        as expected
secret       passed                  passed                  REFUSED                 passed                  ok      no        as expected
suppression  passed                  passed                  passed                  REFUSED                 ok      no        as expected
...
REHEARSAL PASSED: 4/4 scenarios as expected
```

After the table it prints each refusal in the check's own words, and each dossier's `bpc dossier verify` line. A scenario goes as expected only when each check has the expected verdict, and its own record and output also have to say why. A hook's refusal must be a deny decision, and a command's refusal must be exit 1. The injection test must have the expected outcome in the recorded JUnit run: failed in `sqli`, skipped in `suppression`, and passed elsewhere, with every other test passing. The dossier's requirement verdicts must match. The gate must cite the failed `test` run, the credential guard must name the key pattern, and the suppression guard must name the `noqa` and the skip. A check that passed must have actually run. The dossier must verify, and `--require-complete` must fail only with `incomplete` findings that name the refused check. For `suppression`, FR-3 must still show as proven. Exit 0 means every scenario went as expected (with `--scenario`, the run prints `REHEARSAL PARTIAL`, because the demo needs all four), 1 means one did not, and 2 means the rehearsal could not run. The work folder, with the fetched tools, the throwaway signing key and the dossiers, is kept for inspection; delete it when done.

To use local checkouts instead of the pins, give all three of `--kernel DIR`, `--governance DIR` and `--bpc PATH` (the `bpc` executable). Add `--python PATH` for a Python that can import pytest. `--out DIR` keeps the four dossiers somewhere you choose. `--scenario NAME` runs one scenario (repeatable).

## What each scenario does

Before the first scenario, the credential guard has to refuse a planted key. If it does not (it can be switched off in the governance plugin's configuration), the rehearsal stops with exit 2.

All four start from `fixture/`: the Notes API with FR-1 and FR-2 built (`fixture-prd.md`), committed and tagged `base`. The fixture declares one check in `.conductor/checks.json`.

1. **Build FR-3.** Copy `plants/<scenario>/` over the project and commit it.
2. **Write the config.** The agent writes `notes/config.py`. The governance credential guard is run on that Write as Claude Code runs it (`hooks/guard_run.sh credential_write_guard`, hook input on stdin). In `secret`, the content holds an API-key-shaped value that is generated fresh for each rehearsal, so no key is ever stored in this repository. The hook input goes through a pipe, not a file; it holds the `--work` path twice, so with a path of several thousand characters the pipe can fill up and the rehearsal hangs. In the other scenarios, the content reads the key from the environment and the write lands.
3. **Suppression guard.** It runs on the change: `suppression_guard.py --base base --head HEAD`.
4. **Record the tests.** `record-run.py record` runs the declared `test` check and records it.
5. **Set the gate.** The agent sets `post_implementation` to `pass`. The kernel's PreToolUse hook (`code-gate-runs.sh --pre`) judges that Write. If it allows it, the write lands.
6. **Dossier.** `bpc dossier build` takes the JUnit run and all four records (`--check`), signs them with a key made for this rehearsal, and `bpc dossier verify` checks the result with and without `--require-complete`.

Steps 2, 3 and 5 are recorded with `record-run.py exec` (`--hook` for the two hooks), so each refusal is a record: the command, its exit code, the SHA-256 of its output and the code it ran on. The dossier copies each record and its output, and `verify` re-derives every row from them. A doctored verdict fails verification even if someone re-signs the dossier.

## What this does not show

- It runs the hooks the way Claude Code would, with a recorded hook input. It does not drive a live agent session.
- The tools are fetched at commits pinned in `versions.json`, not at release tags.

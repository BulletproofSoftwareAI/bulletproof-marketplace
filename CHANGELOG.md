# Changelog

## Unreleased — 2026-10-29

- Initial catalog: conductor-kernel, conductor-dev, context-guard, governance, bulletproof-orchestrator, each pinned to a `<plugin>--v<version>` tag.
- Added validation-gate (first pinned to `validation-gate--v0.2.1`; superseded by the 0.3.0 pin below, so the catalog never shipped 0.2.1).
- validation-gate pinned to 0.3.0 (`validation-gate--v0.3.0`): selectable judge backend (`VALIDATION_GATE_JUDGE`: auto | ollama | claude-cli | anthropic | openai-compatible); metered APIs only on explicit opt-in. Existing Ollama users change nothing.
- conductor-kernel pinned to 0.2.1 and conductor-dev to 1.2.1 (opt-in agy review without permission bypass; CI layout fix; dependency resolves within this marketplace).
- `scripts/check-release.py` (tag/version consistency) and `scripts/dev-marketplace.py` (local install testing).
- governance pinned to 0.3.0 (`governance--v0.3.0`): the audit trail, hook logs and editable policy files move
  out of the versioned plugin directory into `${CLAUDE_PLUGIN_DATA}`, with a one-time automatic copy from 0.2.0,
  so a governance update no longer starts an empty audit trail. `hooks.json` loses the `_history`/`_staged_out`
  keys Claude Code reported as errors on every start.
- `check-release.py` now resolves each plugin's `dependencies[]` against the versions this catalog pins (a
  missing plugin or an unsatisfied range fails), reports an invalid `plugin.json` at a tag or a malformed
  `repo` as a failure and keeps checking the other entries, and requires each tag to be reachable from `main`
  (`--main-branch` to override). Tests: `python3 -m unittest discover -s tests`.
- `image-risk.py` fails closed: trivy exit 0 with empty output, non-JSON output, or no `Results` list is exit 2,
  never PASS. `--help` prints the rules and exit codes.
- governance pinned to 0.3.1 (`governance--v0.3.1`): a repeat `--migrate-from` no longer overwrites an archived
  audit db; new tests pin the migration lock and the leave-sources-byte-identical rule; the README warns that
  `claude plugin uninstall` deletes the audit trail unless `--keep-data` is passed.
- README: `claude plugin uninstall` deletes `plugins/data/<plugin>-bulletproof/` without a message (for
  governance, the audit trail); keep it with `--keep-data` or, for governance, `GOVERNANCE_DATA_DIR`.
- `image-risk.py --help` and README: an image with no packages (for example `FROM scratch`) exits 2 by design.
- README and `dev-marketplace.py --help`: dependencies resolve through `<plugin>--v<version>` tags, so a
  `--ref <branch>` test install of conductor-dev needs conductor-kernel installed first (or tagged clones).
- governance pinned to 0.3.2 (`governance--v0.3.2`): `migrated/` archives are owner-only (0700/0600), and two
  old installs in same-named directories are archived apart (`governance/`, `governance-2/`) instead of in one
  folder; new tests pin repeat-safe `--migrate-from` for live files, the 0700 data dir, INSERT OR IGNORE merges
  and skipped symlinked sibling versions.
- `check-release.py` fails every entry whose plugin name appears more than once in the catalog.
- `image-risk.py`: a structurally malformed report (`Metadata` or `Metadata.OS` not an object, a `Results`
  entry or a vulnerability not an object, `Vulnerabilities` not a list) exits 2 with a message instead of a
  traceback and exit 1.
- governance pinned to 0.3.3 (`governance--v0.3.3`): a relative `--migrate-from` path can no longer mix two
  old installs in one archive folder (the marker records the resolved path; a source keeps its label however
  its path is spelled); new tests pin label ownership, the lost-marker rule, `_make_private` never following a
  symlink, and skipping a symlinked sibling that points to another sibling.
- `image-risk.py`: trivy exit 0 with stdout that is not UTF-8 exits 2 with a message instead of a traceback and
  exit 1; a non-UTF-8 stderr no longer crashes the exit-2 path either.
- `image-risk.py`: trivy missing from `PATH` (or not executable) exits 2, "the scan cannot be trusted", with a
  message, instead of a traceback and exit 1 ("blockers") with none listed. The generated accepted-risk text no
  longer asserts that the consumer's Dockerfile upgrades OS packages; it says the rebuild picks fixes up if it does.
- `dev-marketplace.py`: a `--ref` missing from any checkout exits 1 and names those repos, without writing a
  catalog (it used to write one whose entries pointed at a ref that does not exist and exit 0). README: `--ref`
  takes a branch every repo has; a `<plugin>--v<version>` release tag exists in one repo only.
- `check-release.py --help`: the `--main-branch` example uses a neutral branch name.
- Release pins (the versions verified for the first public release of each plugin): conductor-kernel
  `conductor-kernel--v0.2.8`, conductor-dev `conductor-dev--v1.2.8`, context-guard `context-guard--v3.8.2`,
  governance `governance--v0.3.4`, bulletproof-orchestrator `bulletproof-orchestrator--v0.2.11`,
  validation-gate `validation-gate--v0.3.10`. Each plugin's README, SECURITY.md and CHANGELOG list its known
  limitations for this release.

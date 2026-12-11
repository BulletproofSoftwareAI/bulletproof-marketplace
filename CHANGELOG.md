# Changelog

## 2026-12-11: bulletproof-compliance 0.1.0

- bulletproof-compliance 0.1.0, its first stable release: the plugin installs the `bpc` client on
  first use, from the source of the tag it was installed from (`plugin/bpc.lock` pins tag `v0.1.0`
  and that source's sha256), so it no longer needs `bpc` installed by hand. New skill
  `build-compliance-report` (`bpc report`: a control-mapped report for one conductor build).
- The entry's `ref` moves to `v0.1.0` and its `sha` to the commit that tag points at; its
  description and the README say the plugin installs `bpc` itself.

## 2026-12-02: CodeQL code scanning

- New workflow `.github/workflows/codeql.yml`: CodeQL (`security-extended` queries) analyses the
  Python scripts and tests and the workflows themselves (`actions`) on every push and pull request
  to main, weekly, and on demand. No catalogue entry changes.

## 2026-12-01: release steps out of the README

- The maintainers' release steps moved, unchanged, from the README to `docs/RELEASING.md`. The README is for people installing the plugins; no catalogue entry changes.

## 2026-11-30: conductor-dev 1.2.13

- conductor-dev 1.2.13: the hardening gate's project create sends `"consent": "denied"`.
  Code Hardener 0.2.2 refuses a project create without an explicit LLM egress-consent
  decision (`400 CONSENT_REQUIRED`), so the gate's first call on a new project failed. With
  `denied`, Code Hardener never sends the project's code to an LLM; its scanners run either way.
- conductor-dev's own marketplace still pins conductor-kernel `0.2.11`.
- The conductor-dev entry's `sha` moves with its `ref` to the commit of the new tag.

## 2026-11-30: conductor-dev 1.2.12

- conductor-dev 1.2.12: the hardening gate works against a stock, production-mode Code Hardener.
  With the new `CODEHARDENER_API_KEY` set, it sends `Authorization: ApiKey <key>` instead of the
  `X-User-Id` header that a production Code Hardener refuses. The default URL is now
  `http://localhost:4000`, and the health probe asks `/health` first. The key's permissions and how
  to create it are in conductor-dev's README.
- conductor-dev's own marketplace still pins conductor-kernel `0.2.11`.
- The conductor-dev entry's `sha` moves with its `ref` to the commit of the new tag.

## 2026-11-29: conductor-kernel 0.2.11, conductor-dev 1.2.11, governance 0.3.16

- The memory-prefix fix. The bulletproof-memory server's docs register it as `bulletproof-memory`,
  so its tools arrive as `mcp__bulletproof-memory__*`; these three plugins named only
  `mcp__claude-memory__*`.
  - conductor-kernel 0.2.11 and conductor-dev 1.2.11: the agents that use memory list each memory
    tool under both names, so they can call the server as its docs register it.
  - governance 0.3.16: the memory guards match both names. Under the `bulletproof-memory`
    registration, a credential written into memory was not blocked before.
- conductor-dev's own marketplace pins conductor-kernel `0.2.11`.
- Each entry's `sha` moves with its `ref` to the commit of the new tag.

## Unreleased

- CI runs `scripts/check-release.py` against anonymous HTTPS clones of every plugin repository
  listed in the catalog. The repositories are public, so no token is needed; the workflow comment
  that said they were private is removed. No catalog change.

## 2026-11-28 (2): governance 0.3.15, compliance 0.1.0.dev15

- governance pinned to 0.3.15: one install name, `governance@bulletproof`, in its README and
  `docs/INSTALL.md`, and the disable-all-hooks tripwire also treats `governance@bulletproof` and
  `context-guard@bulletproof` as enforcing plugins (the hardened-mode installer pins are recomputed).
- bulletproof-compliance pinned to its v0.1.0.dev15 release (plugin 0.1.0-dev.15): a one-machine
  compose file and the setup instructions pinned to dev14; no change to the plugin's hooks or bpcd.
- Both entries' `sha` move with their `ref` to the commit of the new tag.

## 2026-11-28: compliance plugin, one install name, shared port table

- bulletproof-compliance added, pinned to its v0.1.0.dev14 release (plugin 0.1.0-dev.14). It lives in
  the `plugin/` directory of the product repo, so the entry is a `git-subdir` source; install it with
  `/plugin install bulletproof-compliance@bulletproof` (it needs the `bpc` client on `PATH`).
- `scripts/check-release.py` checks `git-subdir` entries too: the plugin.json under `path`, and a
  product release tag `v<version>` (PEP 440 spelling allowed) reported as a note, since no other
  plugin can depend on it. `scripts/dev-marketplace.py` keeps the `path` of such entries. CI's
  catalog check accepts them.
- PORTS.md: every product's default port and its override variable, the cross-product URLs, and the
  one install name of each plugin (`<plugin>@bulletproof`).

## 2026-11-14: Low-findings triage releases

- conductor-kernel pinned to 0.2.10 and conductor-dev to 1.2.10 (ship as a pair): fixes for rows 34,
  35, 36, 39, 40 and 42 of the 2026-11-13 Low-findings triage, and the opt-in Gemini review leg
  starts `agy` in an empty read-only directory. Read both changelogs before updating: the kernel
  takes the n8n URL only from `N8N_URL`, refuses a stream-state mutation when `jsonschema` is not
  installed and applies a skill patch only to an installed skill; in conductor-dev
  `workflows/hardening-loop.js` requires a nonce and the Live Notes lock moves from
  `/tmp/memory-note.lock.d` to `<MEMORY_FILE>.lock.d`.
- governance pinned to 0.3.6 (rows 29 and 31): `scripts/build-governance-venv.sh` installs fixed,
  hashed versions, and `teams_create_chat` is recorded as outbound in the observe tier (not
  blocked).
- bulletproof-orchestrator pinned to 0.2.13 (row 20: the installer keeps the mode of
  `settings.json`) and validation-gate to 0.3.12 (rows 17, 18 and 19: the confirmer reply goes
  through the primary judge's parser, the agent type is reduced to `[A-Za-z0-9:_.-]`, and a
  switched-off gate writes a `pass-through` log line).
- context-guard pinned to 3.8.3 (CI and docs only; no change to the hooks, the MCP server or the
  audit script).
- Every entry's `sha` moves with its `ref` to the commit of the new tag.

## 2026-11-10: security review releases

- conductor-kernel pinned to 0.2.9 and conductor-dev to 1.2.9 (ship as a pair): the audit sink comes
  from operator-owned config instead of the workflow state file, fractional phase gates are enforced,
  `/conduct` declares a scoped tool list, and the first workflow spawn is recorded when `jsonpatch` is
  installed. Read both changelogs before updating: an audit sink configured only in
  `conductor-state.json` stops sending until it is moved.
- governance pinned to 0.3.5: approval-bot settings are no longer taken from the environment, the
  approval hash covers the full input, oversized Bash commands are denied, and the vector search used
  by two opt-in hooks works again. Five pinned guard files changed, so re-run the hardened installer
  if you use it.
- bulletproof-orchestrator pinned to 0.2.12 and validation-gate to 0.3.11 (digest sanitiser fix;
  truncation and judge-marker fixes).
- context-guard stays at 3.8.2 (no plugin change).
- README: an "Access" section says the repositories are private and what a new user needs.
- Catalog owner URL points at the `BulletproofSoftwareAI` organisation.
- CI: a `ci` workflow compiles the scripts, checks that every catalog entry pins a release tag and
  runs the unit tests. It runs on the organisation's self-hosted runner when the repository
  variable `BP_RUNNER_LINUX` is set and on GitHub-hosted runners when it is not.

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

# bulletproof-marketplace

The Claude Code plugin marketplace for Bulletproof Software. One catalog lists every Bulletproof plugin,
each pinned to a release tag, so you install compatible versions together and receive updates in one place.

| Plugin | What it does |
|---|---|
| `conductor-kernel` | Phase-gated delivery workflow kernel: risk tiers, gate contract, audit trail |
| `conductor-dev` | Software-delivery conductor on top of the kernel (`/conductor-dev:conduct`) |
| `context-guard` | Context-window monitor with tiered warnings and compaction recovery |
| `governance` | Approval gates, audit trail and guard hooks armed on install, each with its own off switch |
| `bulletproof-orchestrator` | Scout / verifier / worker subagents with a citation contract |
| `validation-gate` | Completion gate: a judge model (local Ollama, your Claude subscription via the `claude` CLI, or an opt-in API) must fail to disprove a done-claim before the turn ends |
| `bulletproof-compliance` | Records sessions and tool use as evidence in a bulletproof-compliance (`bpcd`) server, plus its MCP tools; the plugin installs the `bpc` client on first use |

## Install

In a Claude Code session:

```text
/plugin marketplace add BulletproofSoftwareAI/bulletproof-marketplace
/plugin install context-guard@bulletproof
```

or from a shell:

```bash
claude plugin marketplace add BulletproofSoftwareAI/bulletproof-marketplace
claude plugin install conductor-dev@bulletproof
```

If your machine has no GitHub SSH key, set `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1` first so installs and
updates clone over HTTPS.

Every plugin installs on its own: `/plugin install <plugin>@bulletproof` pulls that plugin only (and,
for conductor-dev, the conductor-kernel it depends on). `<plugin>@bulletproof` is each plugin's one
install name, the same whether you install one plugin or all of them. [PORTS.md](PORTS.md) lists the
install names and the default ports of every Bulletproof service, so the products can run side by side.

### Services

The tools that run as containers (memory, authz-broker, AgentXDR, event-router and the rest) are not
Claude Code plugins, so they are listed beside the plugin catalog, in
[`catalog/services.json`](catalog/services.json): for each one, the release to install, the digest
of every image it publishes and the signer to verify them with, its ports and how it reports its
health. That file is the one place that says which release of each service is current; installers
read their versions from it. Its shape is the `catalog/v1` contract
([contracts/catalog-v1.md](contracts/catalog-v1.md)).

### Access

This catalog and every plugin repository it lists are public on GitHub (since 2026-11-28). The
commands above need no invitation, no GitHub account and no git credential: over HTTPS
(`CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1`), `marketplace add` and `plugin install` clone them
anonymously.

## Updates

Each plugin's version lives in its own `.claude-plugin/plugin.json`, and each catalog entry points at a
`<plugin>--v<version>` tag. The one exception is bulletproof-compliance, a plugin in the `plugin/`
directory of a product repo: its entry pins that repo's own release tag (`v0.4.0`), so no other
plugin can declare a dependency on it. A new release is a new tag plus a catalog commit that moves the
entry to it.

- **Automatic:** `/plugin` → **Marketplaces** → `bulletproof` → **Enable auto-update**.
- **Manual:** `/plugin marketplace update bulletproof`, or `claude plugin update <plugin>@bulletproof`.
- Every release lists user-visible changes and any configuration you must migrate in the plugin's
  `CHANGELOG.md`. Read it before updating across a minor version.

Plugin state (logs, ledgers, thresholds, audit trails) is kept outside the plugin directory, so updates do
not reset it. governance does this from 0.3.0 on (its audit trail and policy files move to
`~/.claude/plugins/data/governance-bulletproof/`, copied automatically from 0.2.0 on first run; see its
CHANGELOG).

> [!WARNING]
> `claude plugin uninstall` deletes the plugin's `~/.claude/plugins/data/<plugin>-bulletproof/` directory,
> and prints nothing about it. For governance that is the audit trail. Pass `--keep-data` to keep it
> (`claude plugin uninstall --keep-data governance@bulletproof`), or set `GOVERNANCE_DATA_DIR` to a directory
> outside `~/.claude/plugins/data/` so the governance audit trail survives an uninstall regardless.

## License

Apache-2.0. See [LICENSE](LICENSE).

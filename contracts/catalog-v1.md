# catalog/v1 — DRAFT

> Status: **draft for review**, part of the standalone-tools reset. `catalog/services.json` is the
> single source of truth for which release of each Bulletproof service to install (decided
> 2026-12-13); the shape below may still change before it is marked final. Twelve service
> entries, each pinned to the tool's latest release.

The catalog lists every Bulletproof tool, what release to install, how to verify and install it,
and which contracts it speaks, so an installer can offer any combination and a dashboard can find
each tool. Installers read it; they do not keep their own list of versions.

## Two files, one catalog

- **Plugins** stay in `.claude-plugin/marketplace.json`, unchanged, so
  `/plugin install <name>@bulletproof` keeps working. Claude Code reads that file and must
  not see non-plugin entries. `scripts/check-release.py` checks those pins.
- **Services** (tools that run as containers) are listed in `catalog/services.json`,
  beside it, validated by `catalog/services.schema.json` and `scripts/check-services.py`.

A name is unique across both files.

## Service entry

```json
{
  "name": "agentxdr",
  "kind": "service",
  "title": "AgentXDR",
  "description": "Detection and response for agents: signed telemetry, tiered detection, alerts.",
  "repo": "BulletproofSoftwareAI/bulletproof-agentxdr",
  "ref": "v0.4.3",
  "commit": "<40-hex: the tag's peeled commit>",
  "version": "0.4.3",
  "images": [
    {"ref": "ghcr.io/bulletproofsoftwareai/bulletproof-agentxdr:0.4.3", "digest": "sha256:<64-hex>"}
  ],
  "signer": {
    "certificate_identity_regexp": "^https://github.com/BulletproofSoftwareAI/bulletproof-agentxdr/\\.github/workflows/release\\.yml@refs/tags/v",
    "certificate_oidc_issuer": "https://token.actions.githubusercontent.com",
    "github_workflow_repository": "BulletproofSoftwareAI/bulletproof-agentxdr"
  },
  "install": {
    "script": "https://github.com/BulletproofSoftwareAI/bulletproof-agentxdr/releases/download/v0.4.3/install.sh",
    "sha256": "<64-hex of install.sh>",
    "command": "sh install.sh"
  },
  "ports": [{"default": 8701, "env": "AGENTXDR_PORT", "what": "AgentXDR API and analyst console"}],
  "health": {"path": "/health", "port": 8701, "contract": "health/v1"},
  "contracts": {"provides": ["health/v1"], "consumes": ["aab-principal/v1"]},
  "optional_links": [
    {"tool": "authz-broker", "env": ["AGENTXDR_BROKER_URL", "AGENTXDR_BROKER_TOKEN"], "role": "auditor"},
    {"tool": "event-router", "env": ["AGENTXDR_ROUTER_URL", "AGENTXDR_ROUTER_TOKEN"]}
  ],
  "off_switch": "docker compose -f ~/agentxdr/compose.yaml down"
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Install name, `^[a-z0-9][a-z0-9-]*$`, unique across both files. |
| `kind` | yes | `"service"`. |
| `title`, `description` | yes | One line each, for the picker. |
| `repo`, `ref`, `commit`, `version` | yes | The release: `ref` is `v<version>`; `commit` the tag's peeled commit. |
| `images[]` | yes | Every image the release publishes (`ref` tag is the version) and its digest; installers pull by digest. A tool with several containers (memory, agent-economics) lists each. |
| `signer` | yes | The keyless signer an installer must verify before running any image: `cosign verify <image>@<digest> --certificate-identity-regexp … --certificate-oidc-issuer … --certificate-github-workflow-repository …`. |
| `install` | no | The tool's own one-command install, pinned by checksum. Only tools whose release ships an `install.sh` have one. |
| `ports[]` | yes | Every host port the tool publishes by default (matches `PORTS.md`), the variable that moves it, and what listens. Empty for a stdio-only tool. |
| `health` | no | Where the tool answers a health request: path and which of its ports. `contract: "health/v1"` only when it serves `health/v1`. |
| `contracts.provides` / `consumes` | yes | Contract ids with versions. A contract is listed only when the tool's own tests at the pinned tag exercise it. |
| `optional_links` | no | Other tools it can use, and the settings that wire each one. None is required. |
| `off_switch` | with `install` | The one command that stops what `install` started. |

### Why `signer` names the repository

Most services are published by the organisation's shared release workflow
(`BulletproofSoftwareAI/.github`, `tool-release.yml`). Its keyless certificate identity is the same
for every tool, so the identity alone would accept any tool's image in place of another's.
`github_workflow_repository` is checked by cosign against the certificate's source repository and
must equal the entry's `repo`; `check-services.py` refuses an entry where it does not. A tool with
its own release workflow (AgentXDR) names that workflow instead.

## Compatibility table

Two tools are compatible when every contract one consumes from the other is provided by it
at the same major version. Contract ids are `<name>/v<major>`: `events/v1`, `aab-principal/v1`,
`memory-mcp/v1`, `health/v1`, `catalog/v1`.

## Rules

1. Every entry pins a released tag and its commit; no branches.
2. Every service image is signed and the entry names its signer; an installer refuses an
   image whose signature does not verify for that signer. CI runs `cosign verify` on every
   pinned digest.
3. A tool may not require another tool. Links are optional, and their absence shows as
   `off` in `health/v1`.
4. Adding, upgrading or removing a tool is a PR to this repo that changes only its entry
   (and `PORTS.md` when a port changes).
5. Installers derive their tool list's versions from this file. An installer that keeps its own
   copy (for offline use) carries it as a generated file with a check that it matches.

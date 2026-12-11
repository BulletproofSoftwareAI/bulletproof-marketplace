# catalog/v1 — DRAFT

> Status: **draft for review** (2026-12-11), part of the standalone-tools reset. Not yet
> binding. First entry: bulletproof-agentxdr v0.4.0.

The catalog lists every Bulletproof tool, what release to install, how to install it, and
which contracts it speaks, so an installer can offer any combination and a dashboard can
find each tool.

## Two files, one catalog

- **Plugins** stay in `.claude-plugin/marketplace.json`, unchanged, so
  `/plugin install <name>@bulletproof` keeps working. Claude Code reads that file and must
  not see non-plugin entries.
- **Services** (tools that run as a container) are listed in `catalog/services.json`,
  beside it, validated by `catalog/services.schema.json` and `scripts/check-services.py`.

## Service entry

```json
{
  "name": "agentxdr",
  "kind": "service",
  "title": "AgentXDR",
  "description": "Detection and response for agents: signed telemetry, tiered detection, alerts.",
  "repo": "BulletproofSoftwareAI/bulletproof-agentxdr",
  "ref": "v0.4.0",
  "commit": "<40-hex: the tag's commit>",
  "version": "0.4.0",
  "image": {
    "ref": "ghcr.io/bulletproofsoftwareai/bulletproof-agentxdr:0.4.0",
    "digest": "sha256:<64-hex>",
    "cosign": {
      "certificate_identity_regexp": "^https://github.com/BulletproofSoftwareAI/bulletproof-agentxdr/\\.github/workflows/release\\.yml@refs/tags/v",
      "certificate_oidc_issuer": "https://token.actions.githubusercontent.com"
    }
  },
  "install": {
    "script": "https://github.com/BulletproofSoftwareAI/bulletproof-agentxdr/releases/download/v0.4.0/install.sh",
    "sha256": "<64-hex of install.sh>",
    "command": "sh install.sh"
  },
  "port": {"default": 8701, "env": "AGENTXDR_PORT"},
  "health": {"path": "/health", "contract": "health/v1"},
  "contracts": {"provides": ["health/v1"], "consumes": ["events/v1", "aab/v1"]},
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
| `image.ref`, `image.digest` | yes | The published image and its digest; installers pull by digest. |
| `image.cosign` | yes | The keyless signer identity an installer must verify before running the image. |
| `install.script`, `install.sha256`, `install.command` | yes | The tool's own one-command install, pinned by checksum. |
| `port.default`, `port.env` | yes | Default loopback port (matches `PORTS.md`) and the variable that moves it. |
| `health` | yes | Where `health/v1` is served. |
| `contracts.provides` / `consumes` | yes | Contract ids with versions; the compatibility table is computed from these. |
| `optional_links` | no | Other tools it can use, and the settings that wire each one. None is required. |
| `off_switch` | yes | The one command that stops it. |

## Compatibility table

Two tools are compatible when every contract one consumes from the other is provided by it
at the same major version. CI in this repo computes the table from the entries; it is not
hand-maintained. Contract ids are `<name>/v<major>`: `events/v1`, `aab/v1`, `memory-mcp/v1`,
`health/v1`, `catalog/v1`.

## Rules

1. Every entry pins a released tag and its commit; no branches.
2. Every service image is signed and the entry names its signer; an installer refuses an
   image whose signature does not verify for that identity.
3. A tool may not require another tool. Links are optional, and their absence shows as
   `off` in `health/v1`.
4. Adding, upgrading or removing a tool is a PR to this repo that changes only its entry
   (and `PORTS.md` when the port changes).

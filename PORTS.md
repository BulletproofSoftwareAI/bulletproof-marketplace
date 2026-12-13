# Bulletproof ports and install names

One table for the whole suite. Each Bulletproof repo installs on its own, and every one of them can
also run next to the others on the same machine, so no two products default to the same host port.
Each repo's README links here; a change to a default port is made in the owning repo and in this
table in the same release.

## Service ports

Every port below is the product's default, published on `127.0.0.1` only. Each compose file lets you
move it with the variable in the last column (for example `EVENT_ROUTER_PORT=18085 docker compose up -d`).
Inside the suite installer (BulletproofSoftwareAI/bulletproofsoftware) the same services listen on the
same container ports, reached only through the suite's own gateways.

| Port | Owner repo | What listens | Override |
|---|---|---|---|
| 5681 | bulletproof-memory | governance HTTP port of the MCP server | `GOVERNANCE_HTTP_PORT` |
| 8085 | bulletproof-event-router | event API | `EVENT_ROUTER_PORT` |
| 8086 | bulletproof-metrics-engine | metrics API and dashboard | `METRICS_PORT` |
| 8090 | bulletproof-markdown-for-agents | HTML-to-Markdown proxy | `MFA_PORT` |
| 8092 | bulletproof-memory | memory dashboard | `DASHBOARD_PORT` |
| 8093 | bulletproof-runtime-security | runtime-security API and dashboard | `RUNTIME_SECURITY_PORT` |
| 8094 | bulletproof-docs-portal | docs portal (was 8090 before 2026-11-28, which clashed with markdown-for-agents) | `DOCS_PORTAL_PORT` |
| 8097 | bulletproof-agent-economics | economics API | `ECONOMICS_PORT` |
| 8098 | bulletproof-agent-economics | economics dashboard | `DASHBOARD_PORT` |
| 8100 | bulletproof-a2a-gateway | A2A gateway API (memory's `A2A_GATEWAY_URL` defaults here) | `A2A_GATEWAY_PORT` |
| 8440 | bulletproof-authz-broker | Agent Authorization Broker API (`/v1/decide`, `/v1/feed`); `AAB_BIND` moves the address | `AAB_PORT` |
| 8701 | bulletproof-agentxdr | AgentXDR API and analyst console (`/console`) | `AGENTXDR_PORT` |
| 8740 | bulletproof-compliance | `bpcd` compliance server | `BPCD_PORT` |
| none | bulletproof-process-knowledge-mcp | MCP server over stdio | |

`DASHBOARD_PORT` is used by both memory (8092) and agent-economics (8098). Each repo reads it from its
own `.env`, so the two never meet; set it per repo.

Stores a product starts for itself (Postgres 5432, Redis/Valkey 6379, Qdrant 6333, Ollama 11434, n8n 5678)
stay on that product's own compose network and are not published, except where the README's run-on-the-host
path needs one; those bind `127.0.0.1` and can be moved:

| Repo | Store | Host port | Override |
|---|---|---|---|
| bulletproof-process-knowledge-mcp | Qdrant | 6333 | `PKM_QDRANT_PORT` |
| bulletproof-memory | Qdrant | 6333 | `QDRANT_PORT` |
| bulletproof-memory | Postgres (pgvector) | 5432 | `MEMPG_PORT` |
| bulletproof-memory | Ollama | 11434 | `OLLAMA_PORT` |
| bulletproof-memory | n8n | 5679 (container 5678) | `N8N_PORT` |
| bulletproof-memory | Memgraph (optional) | 7687 | `MEMGRAPH_PORT` |

memory and process-knowledge-mcp both default their Qdrant to host port 6333; to run both on one machine,
move one (for example `PKM_QDRANT_PORT=6343`) or point process-knowledge-mcp's `QDRANT_URL` at memory's Qdrant.

Cross-product URLs, all optional and off or best-effort by default:

| Caller | Setting | Default | Points at |
|---|---|---|---|
| a2a-gateway | `A2A_AUDIT_EVENT_ROUTER_URL` | `http://localhost:8085/events` | event-router |
| agent-economics | `EVENT_ROUTER_URL` (sent only when `EVENT_ROUTER_TOKEN` is set) | `http://localhost:8085` | event-router |
| metrics-engine | `EVENT_ROUTER_URL` (empty = push ingest only) | `http://localhost:8085` | event-router |
| memory | `A2A_GATEWAY_URL` | `http://127.0.0.1:8100` | a2a-gateway |

## Plugin install names

Each plugin has one install name, `<plugin>@bulletproof`, from this catalog. Installing one plugin from
the catalog is the standalone install: it pulls that plugin only (plus its declared dependencies).

```text
/plugin marketplace add BulletproofSoftwareAI/bulletproof-marketplace
/plugin install <plugin>@bulletproof
```

| Plugin | Install name | Repo |
|---|---|---|
| conductor-kernel | `conductor-kernel@bulletproof` | bulletproof-conductor-kernel |
| conductor-dev | `conductor-dev@bulletproof` (needs conductor-kernel) | bulletproof-conductor-dev |
| context-guard | `context-guard@bulletproof` | bulletproof-context-guard |
| governance | `governance@bulletproof` | bulletproof-governance-plugin |
| bulletproof-orchestrator | `bulletproof-orchestrator@bulletproof` | bulletproof-orchestrator |
| validation-gate | `validation-gate@bulletproof` | bulletproof-validation-gate |
| bulletproof-compliance | `bulletproof-compliance@bulletproof` | bulletproof-compliance (`plugin/`) |

The plugin repos also carry a `.claude-plugin/marketplace.json` of their own. It is for developing
the plugin from a checkout, and it installs under a different id (`governance@governance`,
`context-guard@context-guard`, ...). Use one or the other, not both: Claude Code keeps plugin data per
install id (`~/.claude/plugins/data/<plugin>-<marketplace>/`), so governance installed as
`governance@governance` keeps a separate audit trail from `governance@bulletproof`. Do not rename a
development marketplace to `bulletproof`: adding a second marketplace with a name that is already
configured re-points the existing one at the new source, which would replace this catalog.

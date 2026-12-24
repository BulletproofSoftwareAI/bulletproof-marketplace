# Contracts

Bulletproof tools install and run on their own and meet only through small, versioned
contracts. Each contract has one owner; every tool tests its own side. catalog/v1 is final
(2026-12-13); health/v1 is final (2026-12-14).

| Contract | Owner | Status |
| --- | --- | --- |
| [`health/v1`](health-v1.md) | the dashboard | **final** (2026-12-14); served by bulletproof-agentxdr (since v0.4.2), event-router (v1.3.0), metrics-engine (v1.4.0), runtime-security (v2.1.0), markdown-for-agents (v1.2.0), a2a-gateway (v1.3.0) and compliance (v0.2.0) and, unreleased on `main`, by agent-economics and docs-portal. Not yet: memory. |
| [`catalog/v1`](catalog-v1.md) | this catalog | **final** (2026-12-13); the source of truth for service versions, `catalog/services.json` (12 entries) |
| `events/v1` | bulletproof-event-router | published in that repo (`contracts/events-v1.schema.json`, served at `GET /contracts/events/v1`); consumer tests in bulletproof-metrics-engine and conductor-kernel (the kernel's audit-event v1 schema must equal the copy events/v1 embeds) |
| `aab-principal/v1` | bulletproof-authz-broker | published in that repo (`contracts/aab-principal-v1/`, test vectors); consumer tests in memory, a2a-gateway and agentxdr |
| `memory-mcp/v1` | bulletproof-memory | published in that repo (`contracts/mcp-tools-v1.json`, the MCP tool manifest); consumer tests in conductor-dev, conductor-kernel and governance |

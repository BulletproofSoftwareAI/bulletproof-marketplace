# Contracts (DRAFT)

Bulletproof tools install and run on their own and meet only through small, versioned
contracts. Each contract has one owner; every tool tests its own side. The two drafted here are
for review with the standalone-tools reset plan and are not yet marked final.

| Contract | Owner | Status |
| --- | --- | --- |
| [`health/v1`](health-v1.md) | the dashboard | draft; implemented by bulletproof-agentxdr (since v0.4.2). Other services answer a health request in their own shape. |
| [`catalog/v1`](catalog-v1.md) | this catalog | draft; the source of truth for service versions, `catalog/services.json` (12 entries) |
| `events/v1` | bulletproof-event-router | published in that repo (`contracts/events-v1.schema.json`, served at `GET /contracts/events/v1`); consumer test in bulletproof-metrics-engine |
| `aab-principal/v1` | bulletproof-authz-broker | published in that repo (`contracts/aab-principal-v1/`, test vectors); consumer tests in memory, a2a-gateway and agentxdr |
| `memory-mcp/v1` | bulletproof-memory | published in that repo (`contracts/mcp-tools-v1.json`, the MCP tool manifest); consumer test in conductor-dev |

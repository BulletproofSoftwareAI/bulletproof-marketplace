# Contracts (DRAFT)

Bulletproof tools install and run on their own and meet only through small, versioned
contracts. Each contract has one owner; every tool tests its own side. These are drafts
for review with the standalone-tools reset plan (2026-12-11) and are not yet binding.

| Contract | Owner | Status |
| --- | --- | --- |
| [`health/v1`](health-v1.md) | the dashboard | draft; first implementation bulletproof-agentxdr v0.4.2 |
| [`catalog/v1`](catalog-v1.md) | this catalog | draft; first service entry `agentxdr` in `catalog/services.json` |
| `events/v1` | bulletproof-event-router | to write (the `POST /events` and `GET /events?after_id=` shapes) |
| `aab/v1` | bulletproof-authz-broker | to write (`/v1/decide`, `/v1/feed`, signed caller identity) |
| `memory-mcp/v1` | bulletproof-memory | to write (MCP tool names) |

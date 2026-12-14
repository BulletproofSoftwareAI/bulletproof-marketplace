# health/v1 — DRAFT

> Status: **draft for review** (2026-12-11), part of the standalone-tools reset. Not yet
> binding on any tool. First implementation: bulletproof-agentxdr (since v0.4.2; the catalog pins v0.4.4).

Every Bulletproof service answers one public health request in one shape, so a dashboard,
an installer or a monitor can show any tool, or show it as not installed, without knowing
anything about that tool.

## Request

`GET /health` on the service's own port. Public: no token, no cookies. Cheap: it reads
in-process state and never calls a dependency synchronously.

## Response

`Content-Type: application/json`, `Cache-Control: no-store`. HTTP **200** when `status` is
`ok` or `degraded`, **503** when `down`.

```json
{
  "contract": "health/v1",
  "name": "agentxdr",
  "version": "0.4.2",
  "status": "degraded",
  "checks": [
    {"name": "ledger", "status": "ok", "detail": "1204 records"},
    {"name": "judge", "status": "off", "detail": "not configured"},
    {"name": "broker_feed", "status": "degraded", "detail": "last pull failed (ConnectError); cursor 88"}
  ]
}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `contract` | string | Always `"health/v1"`. A reader that sees another value treats the tool as unknown. |
| `name` | string | The tool's catalog name (`catalog/v1` `name`). |
| `version` | string | The running release, semver without a leading `v`. |
| `status` | `ok` \| `degraded` \| `down` | The worst check status; `off` never counts. |
| `checks` | array | One entry per dependency the tool has, required or optional, in a stable order. |
| `checks[].name` | string | Stable snake_case id of the dependency. |
| `checks[].status` | `ok` \| `degraded` \| `down` \| `off` | See the rules below. |
| `checks[].detail` | string | One short human line. |

Readers ignore fields they do not know, so a tool may add its own top-level fields
(AgentXDR keeps `ok` and `mode` for older readers).

## Rules

1. **Required dependency** (the tool cannot do its job without it, e.g. its own store):
   `ok` or `down`. Any `down` makes the tool `down` and the answer 503.
2. **Optional dependency** (another Bulletproof tool, a model, a webhook): `off` when it is
   not configured, `ok` when it works, and `degraded` with the reason when it is configured
   but failing. **A missing optional dependency is never `down`.** A tool installed alone
   is `ok`.
3. `detail` carries counts, versions and error class names only: never a URL, host, token,
   path, user name or content.
4. The answer is the same for every caller and has no side effects.

## Readers

- A reader that cannot connect, or gets anything but a `health/v1` body, shows the tool as
  **not installed** (connection refused) or **unknown** (any other answer).
- A dashboard light: `ok` green, `degraded` amber with the degraded checks' details, `down` red.
- Reader tests use fixtures of this document, not a live tool, so no tool's suite runs
  another's.

## Conformance

A tool conforms when its own tests show: the shape above; 503 only when a required check
is down; every optional dependency `off` when unconfigured and `degraded` (not `down`)
when it fails; and no URL or secret in any `detail`. AgentXDR's are in
`tests/test_health.py` (bulletproof-agentxdr v0.4.2).

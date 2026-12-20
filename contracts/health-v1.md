# health/v1

> Status: **final** (2026-12-14), part of the standalone-tools reset. First drafted 2026-12-11.
> Implemented and tested by bulletproof-agentxdr (since v0.4.2), event-router (v1.3.0),
> metrics-engine (v1.4.0), runtime-security (v2.1.0), markdown-for-agents (v1.2.0), a2a-gateway
> (v1.3.0) and compliance (bpcd, v0.2.0), all released 2026-12-20, and, on each repository's
> `main` (unreleased as of 2026-12-20), agent-economics and docs-portal. The
> catalog lists a service under `contracts.provides: health/v1` only once it pins a release that
> serves it. Not yet implemented: memory.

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
`tests/test_health.py` (bulletproof-agentxdr v0.4.2); the other services' are their
`test_health_v1` tests (`tests/test_health_v1.py`, or
`src/api/routes/__tests__/health-v1.test.ts` in agent-economics and
`tests/server/test_health_v1.py` in compliance).

## Versioning

health/v1 is final: a reader written against this page keeps working for every answer whose
`contract` is `health/v1`.

- **Allowed within v1:** new checks; new top-level fields (readers ignore fields they do not
  know, which is also how a service keeps its older health fields beside these); new values of
  `detail`.
- **Needs health/v2:** removing or renaming a field, a new value of `status` or
  `checks[].status`, changing what HTTP status a `status` maps to, or letting a missing optional
  dependency make a tool `down`.

**Adopting v1 is not a v1 change.** `ok`, `degraded` and `down` (HTTP 200, 200 and 503) are
health/v1's own values, defined since its first version. A service whose older `/health` answered
one fixed value (`"ok"`, or a2a-gateway's `"healthy"` up to 1.2.18) and now answers health/v1 is
adopting v1, so it needs no v2 and may ship it as a minor version. Its `status` can now be
`degraded` or `down`, though, so a reader that compared the older field must treat only `ok` as
healthy and `degraded`, `down` or HTTP 503 as not; the bulletproofsoftware installer's per-service
checks do (bulletproofsoftware#186).

# Changelog

## 2027-01-02: memory 4.2.0

- **memory `v4.2.0`** @ `3f01e05`. Read "Before you upgrade" in its changelog first. A scheduler can have the server do the routine upkeep, and
  a session without the `all_projects` grant searches one project only. From 4.0.0, read the entry for 4.1.0 below too.
  - **Back up first, then import the workflows again.** From the checkout; on macOS write `shasum -a 256 -c` for `sha256sum -c`:

    ```bash
    bash init/backup.sh
    v=v4.2.0
    git checkout -- docker-compose.yml   # discards your own edits to this file: make them again after the mv
    git fetch --tags origin
    git checkout "$v"
    base=https://github.com/BulletproofSoftwareAI/bulletproof-memory/releases/download/$v
    curl -fsSLO "$base/bulletproof-memory-docker-compose.yml"
    curl -fsSLO "$base/bulletproof-memory-docker-compose.yml.sha256"
    # If this prints FAILED, stop here.
    sha256sum -c bulletproof-memory-docker-compose.yml.sha256 &&
      mv bulletproof-memory-docker-compose.yml docker-compose.yml
    docker compose pull
    docker compose up -d
    ( set -a; . ./.env; set +a; bash init/run-init.sh )
    bash packages/mcp-server/db/apply-schema.sh --compose
    bash workflows/import-workflows.sh   # also switches on workflows that you had turned off by hand
    docker compose restart n8n
    ```

  - The repository's `docker-compose.yml` on the tag still starts the 4.1.0 images. The commands above fetch the release file
    `bulletproof-memory-docker-compose.yml`, which starts the images pinned here.
  - **The server's own daily decay deletes no pheromone trail any more unless `BPM_TRAIL_DECAY_DELETES=on`.** The default is off: it lets all
    trails fade, marks those below 0.1 and logs how many it would delete, so the number of stored trails can grow. With `on`, a weak trail goes
    a day after it was marked, unless it was reinforced or pinned. Make a backup before you switch it on. Memories are not affected. The
    `decay` operation of the `stigmergy` tool follows the setting too.
  - **Weak trails can still be deleted while the setting is off.** The n8n decay, the upkeep job `decay_trails` and the tool `stigmergy_decay`
    do not read it. The import above switches the n8n decay on. It and `decay_trails` mark a weak trail first, delete it a day later and leave
    a trail with `pinned: true` in the collection `pheromone_trails`.
  - **A pin does not protect from `stigmergy_decay`.** That tool reads up to 1000 trails, lowers `strength` by the rate the caller gives and
    deletes at once what is then below 0.1. It ignores marks and `pheromone_strength`, and counts a missing `strength` as 1.0. It needs the
    `bulk` grant, which a session does not have by default.
  - The four workflows with corrections are `memory-stigmergy-decay-daily-4am.json`, `memory-tier-transfer-daily-330am.json`,
    `memory-hippocampal-consolidation-daily-3am.json` and `memory-contradiction-check-daily-100am.json`. Tier transfer and consolidation then
    copy up to 100 and 500 more memories each night until they have caught up; they delete no original. Without team mode both look at 10,000
    memories at most, and the n8n decay reads 200 trails at most.
  - **Newly refused, and narrower:** without the `all_projects` grant, which a session does not have by default (`BPM_ACCESS_DEFAULT=agent`),
    `sessions_search` and `sessions_list` refuse the `project` `/`. Any other `project` is exactly one working directory, without the
    folders below it, and the search of `memory_forget` finds only the session's project and `global`. To keep the wider search, give the
    grant in a policy file or use `BPM_ACCESS_DEFAULT=admin`, which is every grant.
  - **`BPM_WORKFLOW_KEY` now works without team mode,** where the server answered 409 before. It opens the workflows' calls, `/memory/move`,
    `/memory/derive` and the tool `contradiction_check` for the memories without an owner. Without a scheduler and without team mode, leave it
    empty.
  - With that key a scheduler can call the new upkeep and snapshot calls; nothing of this runs unless it is called. With `BPM_SHARED_ONLY`
    they all answer 403. Give each job to n8n or to the scheduler, not to both. **The job `expire_cold` deletes cold memories past their
    retention, which is new;** try it with `dry_run: true` first. A snapshot lies on the same disk and is not a backup, and deleted memories
    stay readable in it. If something else keeps removing snapshots, the sets grow without an end. With Qdrant before 1.20, do not run a
    backup at the same time as a snapshot.
  - `DASHBOARD_TRUSTED_HEADER_SECRET_FILE` is new and unset by default; the trusted-header sign-in then works as before, and every process
    that reaches the dashboard from loopback is trusted. **Let the front door send the secret as `X-Dashboard-Proxy-Secret` before you set
    it,** or nobody can sign in there. The dashboard does not start when the secret is not 32 to 512 printable characters without a
    space, when `DASHBOARD_TRUSTED_HEADER_FILE` is missing, or when the secret itself is in the environment as
    `DASHBOARD_TRUSTED_HEADER_SECRET`.
  - A new command, `forget-by-id-cli.js`, deletes a memory that contains one of the server's own credentials. With `--confirm` it cannot be
    undone, and it deletes any memory by its id, whoever it belongs to. It does not reach session transcripts, backups or snapshots, among
    others, so replace the credential too.
  - The audit log has two new actions, `workflow_upkeep` and `workflow_snapshot`. In the source tree, `tests/feature-self-test.test.ts` now
    runs only with `SELF_TEST_LIVE=1`; it writes into a real Qdrant.
  - **Way back to 4.1.0:** first finish any unfinished delete of a memory that contains one of the server's own credentials; 4.1.0 cannot.
    Then run the commands above with `v=v4.1.0`, the backup and the workflow import included. The database schema is the same, and 4.1.0 reads
    the memories that 4.2.0 wrote.
    - **4.1.0 deletes weak trails,** every 24 hours after its start and at every `decay` call of the `stigmergy` tool: those below 0.1 among the
      first 500. It ignores `BPM_TRAIL_DECAY_DELETES`, the mark and a pin, and counts a trail that has only `strength` as 0. No setting of 4.1.0
      stops that. The backup made before going back has these trails. To get them back, upgrade to 4.2.0 again and restore it then; a
      restore replaces everything that is stored.
    - **Its n8n decay deletes trails too, at once and without marking them first.** The workflow import switches it on. To prevent that, switch
      off "Memory: Stigmergy Decay (Daily 4AM)" in n8n right after the import. Every day at 4:00 in n8n's time zone it reads at most 200
      trails, multiplies `strength` by 0.95 and deletes those that are then below 0.1, pinned ones included. A trail without `strength` counts
      as 1.0 at first and is deleted on the 45th run that reads it, even if it was reinforced meanwhile.
    - Its tool `stigmergy_decay` deletes trails as in 4.2.0, pinned ones included.
    - Its tier transfer and consolidation start again with the same first memories every night; they delete no original.
    - Without team mode it answers 409 to `BPM_WORKFLOW_KEY`. The upkeep and snapshot calls and `forget-by-id-cli.js` are gone. Snapshots that
      were made stay on the disk, and nothing removes the old ones.
    - The wider project search is back. The dashboard ignores `DASHBOARD_TRUSTED_HEADER_SECRET_FILE` without a message, so every process that
      reaches it from loopback is trusted again.

## 2027-01-02: conductor-kernel 0.8.0 and conductor-dev 1.14.0

- **conductor-kernel `0.8.0`** @ `43254a8` and **conductor-dev `1.14.0`** @ `51e8842`. New workflows of the domain `dev` use
  process version 2; other domains stay on version 1. A workflow that is already running finishes under version 1, with all its gates.
  - **Update both while no run is working, conductor-dev first.** This order is new; for 1.13.1 it was the kernel first. An installed
    conductor-dev 1.13.1 holds the kernel at 0.7.x.

    ```bash
    claude plugin marketplace update bulletproof
    claude plugin update conductor-dev@bulletproof
    claude plugin update conductor-kernel@bulletproof
    claude plugin list
    ```

  - **Until both are new, conductor-dev is disabled and its hooks check nothing.** Go on only when `claude plugin list` shows both as enabled
    and no mismatch. Then run `/reload-plugins` in any open session.
  - In version 2 one design review takes the place of two critic checkpoints and the request-versus-plan check; the separate check of the
    security plan stays. It has at most two rounds and no repair round. **The run ends if a CRITICAL or HIGH finding, or an alignment
    finding above LOW, is still open after the second round.**
  - In version 2 a STANDARD run has no separately accepted plan any more: one builder records its plan and then builds. The record is not an
    approval. MINOR and MAJOR keep the accepted plan; at MINOR no hook checks it.
  - In version 2 the release gate also checks the README's sections, the operation of the service and the logging rules. **A check that fails
    or cannot be verified refuses the release**, unless an exception with a reason and a name covers it. A service needs
    `docs/OPERATIONS.md` and, in `.conductor/checks.json`, the commands for start, health and stop, and with stored data also backup and
    restore; the gate runs them. A project without a service gives the reason in `.conductor/design.json`; the gate refuses that reason when
    the files show a service, for example a compose file, a Dockerfile with `EXPOSE` or a `start` script in `package.json`.
  - The gate check now takes the last recorded review by its position, not by its time, also in version 1. A run whose last recorded
    review failed is stopped, even if an earlier entry has a later clock time.
  - The audit database, its side files and the JSONL fallback file lose all access for group and others at the next write. A reader
    that runs as another user, or through a group, must then run as the owner of the database. If the database is open to others and is
    reached through a symbolic link, its mode stays and new events go to the fallback file instead. Remove the access of group and others
    from the database file itself, or its readers miss those events.
  - Way back: first finish the runs of process version 2; 1.13.1 does not know that field and can stop them at the end of Phase 1, 2 or 3.
    Then install conductor-dev 1.13.1 and conductor-kernel 0.7.2 together. The commands are in conductor-dev's `docs/INSTALL.md`, "Way back
    to 1.13.1"; `claude plugin update` does not go back.

## 2027-01-02: agent-economics 2.0.0 and governance 0.9.0

Read the part about upgrading in each tool's changelog first. agent-economics 2.0.0 removes routes, settings and exports.

- **agent-economics `v2.0.0`** @ `afef34e`. An agent can have a monthly limit that is checked before a call, for callers that ask, and a
  budget threshold sends one alert per month.
  - **Back up, then run the migrations before you start the new version.** Migration 014 adds two tables and a column and drops the view
    `daily_cost_summary`. A view or function of your own that depends on that view stops the migration; nothing is lost then. The tool's
    changelog has the commands, with a check for such objects. Functions that name the view only in their text, and reports outside the
    database, do not stop the migration and fail afterwards.
  - The `compose.yaml` in the 2.0.0 tag still starts 1.2.1. Use the one on `main`, the release file
    `bulletproof-agent-economics-docker-compose.yml`, or the images pinned here.
  - Newly refused: `PUT /economics/projects/:id/budget` accepts `cap_cents` only. `period_type`, `inheritance_strategy`, `agent_weights`,
    `threshold_*_pct`, `alert_channels` and the channel addresses get 400. They were stored and never applied.
  - Removed: `POST /economics/routing/override`, `GET /economics/roi/:feature_id`, `GET /economics/cache/stats`, the `cache_savings`
    message and audit event, `total_savings_cents` in chargeback reports, `cache_hit_rate` in `GET /economics/live` and the withdrawn
    budget fields in `GET /economics/projects/:id/budget`.
  - `threshold_action` in `budget_update` messages and the audit events for thresholds now come once per threshold and month, and
    `DOWNGRADE` is now `WARN`. `project_id` is missing in messages about an agent's limit. A project already over a threshold gets this
    month's alerts with its next cost event.
  - A limit for an agent that is already in `budget_configs` applies from now on to callers that ask.
  - No longer read: `QDRANT_URL`, `OLLAMA_URL`, `CACHE_TTL_*`, `CACHE_SEMANTIC_SIMILARITY_THRESHOLD`, `ROI_*` and `ALERT_*`.
  - If you import the package as a library, several methods and exports are gone or fail with a `TypeError`, and `checkBudget()` also needs
    Postgres with migration 014. Read "Removed from the library" in its changelog.
  - To go back to 1.2.1, no restore is needed: stop the API and start the compose file you kept from before the upgrade. A file copied at
    the 1.2.1 tag starts 1.2.0. Limits per agent and the new alerts stop then.
- **governance `governance--v0.9.0`** @ `12046c7`. An approval of the install gate is good for one run; before, the approved command passed
  again until the request expired. If you run an approved command again, expect to be asked again. The session's own account can delete the
  notes of used approvals, so this does not stop a session that sets out to reuse one within the 8 minutes.
  - A request for an install command that is open during the update is asked again.
  - **With a policy directory (`GOVERNANCE_POLICY_DIR`), the memory and threat checks ignore `OLLAMA_URL`**; the completion gate still reads
    it. Write the address into `ollama_url` of that directory's `security-config.yaml` before you update; otherwise these checks ask
    `http://localhost:11434`. They also ignore proxy and certificate settings from the environment, so an Ollama behind a proxy or with a
    private certificate authority cannot be used with a policy directory.
  - If you run copies of the guards outside the plugin, replace `install_gate_guard.py` and `web_approval.py` together. The new gate beside
    an older `web_approval.py` refuses every command that needs an approval. Replace root-owned copies of the Telegram approver, of
    `web_approval.py` or of the whole plugin with this release too.
  - The `requests/` folder of the approvals directory and `requests/used/` must be on a file system with hard links; where such a folder
    cannot be used, the command is refused.
  - `telegram_approval.py await` ignores a request sent before it started. Send a new request first.

## 2027-01-01: event-router 1.5.0, docs-portal 0.3.0, runtime-security 2.3.0 and process-knowledge-mcp 1.0.10

Read the "Upgrade" section of the first three in each tool's changelog first. The same in these three:

- A person with a browser can sign in with the tool's token. The form is on after the update. A request without a token that asks for HTML
  still gets 401, now with the form instead of JSON. To keep the JSON answer and have no browser sign-in, set `BROWSER_SIGNIN=0` in `.env`
  before you start the new version.
- The compose file in the repository still starts the previous version. Use the compose file attached to the release or the image pinned
  here. The release file replaces your own, so carry over your changes to it.

What else needs your attention:

- **event-router `v1.5.0`** @ `6c43be0`. The dashboard page opens again; `GET /` answered 500 even with a valid token.
  - Browser sign-in needs one process. If you start more than one worker, set `BROWSER_SIGNIN=0`.
  - From 1.3.0 or older, check the event list first: the router does not start without one, nor when `categories:` is a YAML list
    (`- session`) instead of names with a colon (`session:`).
  - The database does not change. To go back to 1.4.0, start `docker-compose.yml` from the 1.5.0 tag; the one in the 1.4.0 tag starts 1.3.0.
    1.4.0 has no sign-in, and its dashboard page answers 500.
- **docs-portal `v0.3.0`** @ `9fb1197`. Two runtime dependencies are newer; an install from source has to install `requirements.txt`
  again, also when it goes back.
  - Browser sign-in needs one process. Run one worker, or set `BROWSER_SIGNIN=0` and keep several for clients that send the token in a header.
  - An older `compose.yaml` does not pass `BROWSER_SIGNIN` on; the new one does.
  - The portal stores nothing. To go back to 0.2.12, start `compose.yaml` from the 0.3.0 tag; the one in the 0.2.12 tag starts 0.2.11.
    0.2.12 has no sign-in, so a browser again needs something that adds the header.
- **runtime-security `v2.3.0`** @ `6063dc6`. Delivered events can be deleted after a period you choose, and a high rate of tool calls
  is recorded as a threat.
  - Newly refused: `POST /api/security/behavioral/sample` answers 400 when `session_id` was not issued to `agent_id`. Send the agent's own
    session or leave it out. The tool's changelog has a command that looks for such samples in your history; it sees only samples that
    raised an alarm, so an empty list is no proof.
  - Under `GUARDIAN_AUTONOMY=fully_autonomous` (the default is `advisory`), tool-call samples can now also suspend a session as tool abuse: from
    10 times the agent's usual rate, and with the defaults never below 20 calls a minute. If ordinary work goes that high, set a higher
    `TOOL_ABUSE_MIN_RATE`; a value of 0 or less stops the service at start. The behavioral anomaly check of earlier versions is unchanged and
    has no such minimum: after a quiet baseline it can still suspend a session for a single call, whatever `TOOL_ABUSE_MIN_RATE` says.
  - `POST /api/security/coordination/css` takes optional `session_a` and `session_b`, `.../tue` an optional `session_id`. A session that was
    not issued to the named agent is a 400. Under `fully_autonomous`, a css score below `CSS_ISOLATION_THRESHOLD` suspends the sessions sent.
    Without a session in the request, nothing is suspended, as before.
  - Browser sign-in keeps its sessions in memory. Run one worker process; the image already does.
  - A session's state change now names why the guardian acted, for example `guardian:suspend: critical TOOL_ABUSE` instead of
    `guardian:suspend`. Adapt a rule that compares the whole `reason`.
  - Retention is off by default (`FORENSIC_DELETE_AFTER_DAYS=0`). A value that is not a whole number from 0 to 36500 stops the service at
    start. Before you switch to another audit receiver, read "Retention" in its `docs/ADMINISTRATOR.md`. An old `FORENSIC_RETENTION_DAYS`
    line has no effect; remove it.
  - The library function `identity_lifecycle.verify_token`, which no route called, is gone.
  - The database gets one new table, `forensic_acknowledged`, at the first start; the existing tables do not change. It gains one small row for
    each event the audit receiver accepts in full, also while retention is off.
  - From 2.1.0 or older: a session `scope` nested more than 500 levels deep is refused.
  - To go back to 2.2.0, start `compose.yaml` from the 2.3.0 tag; the one in the 2.2.0 tag starts 2.1.0. 2.2.0 reads the same database and
    ignores the new table and settings. Events it delivers are never deleted by a later 2.3.0. Events that retention deleted do not come
    back, and a suspended session stays suspended.
- **process-knowledge-mcp `v1.0.10`** @ `1dd2fdf`. No tool behaviour and no dependency changed; an existing Compose install can
  stay as it is. The `compose.yaml` in the 1.0.10 tag starts 1.0.9, the one in the 1.0.9 tag starts 1.0.8. The compose file attached to the
  release starts 1.0.10.

## 2027-01-01: metrics-engine 1.6.0, a2a-gateway 1.5.1 and markdown-for-agents 1.3.1

- **metrics-engine `v1.6.0`** @ `7d2da16`. Cost forecasts show how accurate they were. Read its "Upgrade" section first.
  - `start` and `end` of `GET /api/rollups` must be `YYYY-MM-DD`; anything else is now a 422. Check your callers.
  - Remove the `PRICING_*` settings that the log names at start; they have no effect.
  - A container memory limit needs room for the hourly pass: about 375 MB with a million cost events.
  - The database gets one new column at the first start. Nothing is deleted, and 1.5.0 ignores the column.
  - The repository's `compose.yaml` on the tag still starts 1.5.0. Use the release file `bulletproof-metrics-engine-docker-compose.yml`
    or the image pinned here. To go back to 1.5.0, take `compose.yaml` from the 1.6.0 tag; the one in the 1.5.0 tag starts 1.4.0.
    1.5.0 counts a period without cost as 0% error, so its average error can then look too low.
- **a2a-gateway `v1.5.1`** @ `0281a93`. The same program as 1.5.0; what changes is which image the compose files start.
  - The `compose.yaml` in the 1.5.0 tag starts 1.4.1, which has no limit per API key and ignores `RATE_LIMIT_KEY_RPM` without a message.
    If you started from that file, switch to the release file `bulletproof-a2a-gateway-docker-compose.yml` (starts 1.5.1) or the image pinned
    here. The limit then applies, 300 requests a minute per key with the defaults; set `RATE_LIMIT_KEY_RPM` first if a key needs more.
  - To go back to 1.5.0, take `compose.yaml` from the 1.5.1 tag, not from the 1.5.0 tag.
- **markdown-for-agents `v1.3.1`** @ `6584493`. The same program code as 1.3.0; its `docker-compose.yml` now starts the 1.3.0 image. The file
  in the 1.3.0 tag starts 1.2.1, where a misspelled `INJECTION_DETECTION` or `INJECTION_ENVELOPE` switches the protection off without a
  warning. If you run that file, take the one from 1.3.1 and run `docker compose up -d`. `GET /health` then answers 1.3.0.

## 2027-01-01: memory 4.1.0 and governance 0.8.1

- **memory `v4.1.0`** @ `0dc1934`. Read its "Upgrading" section first.
  - Breaking for a rare setup: with `DASHBOARD_TRUSTED_HEADER_FILE` set, the dashboard no longer starts when its environment also has
    `UVICORN_FORWARDED_ALLOW_IPS` or `UVICORN_PROXY_HEADERS` (`UVICORN_PROXY_HEADERS=false` may stay). Remove the variable before the
    update; the message names it.
  - The dashboard's pages run only its own scripts, now without team mode too. What a proxy adds to them stops working: scripts, and styles,
    images and fonts from another address. Requests from the pages to another address are blocked as well. Turn such additions off in the
    proxy.
  - A dashboard without `DASHBOARD_USER` still signs in as `admin`, but that is deprecated: a later major version will require the setting.
    Choose a name and set it now. A compose file from 4.0.0 or older fills in `admin`
    when no name is set, and so hides the warning.
  - Import the workflow files again after the update; the stores are not changed. From a version before 4.0.0, the entry for 4.0.0 below
    holds too.
  - The repository's `docker-compose.yml` on the tag still starts the 4.0.0 images. Use the release file
    `bulletproof-memory-docker-compose.yml` or the images pinned here.
- **governance `governance--v0.8.1`** @ `7161ea5`. Newer libraries; the documents state hardened mode as macOS only. A hardened install that
  built its hook environment from Python 3.12 keeps the older libraries until this is run again from this release, with its host constants
  set: `sudo bash scripts/build-governance-venv.sh --base /abs/path/to/python3.12`. Without `--base` the script replaces that environment
  with one from `/usr/bin/python3`, which on macOS is 3.9 and gets the older libraries.

## 2027-01-01: new releases of eight tools and the Conductor kernel

Read the entry for the new version in each tool's changelog first. What needs your attention:

- **conductor-kernel `0.7.2`** @ `969deb2` and **conductor-dev `1.13.1`** @ `89aff73`. Update both together, the kernel first: with only one of
  them updated, STANDARD and MAJOR runs stop at Phase 2. A spec-alignment review with a MEDIUM or higher finding is DRIFT; a run that is in
  Phase 2 during the update may be asked for that review once. In an unattended headless run the main session can no longer continue an
  agent with `SendMessage`; it starts a fresh one. The texts of conductor-dev no longer suggest that a person's approval is checked; none is.
- **event-router `v1.4.0`** @ `45f5a1a`. It no longer starts without a `taxonomy.yaml` that lists categories. Check the file in
  `EVENTS_DIR` before the update.
- **a2a-gateway `v1.5.0`** @ `03862bd`. The rate limit also counts per API key, by default five times `RATE_LIMIT_RPM` (300 requests a minute
  if you have not changed that). Set `RATE_LIMIT_KEY_RPM` higher if one key sends more.
- **markdown-for-agents `v1.3.0`** @ `12dc32a`. In the 1.3.0 image a misspelled or blank `INJECTION_DETECTION` or `INJECTION_ENVELOPE` keeps the
  protection on. **With the release's `docker-compose.yml`, check the spelling first:** it now takes these settings from the shell or `.env`
  but still starts the 1.2.1 image, where a misspelled value switches the protection off without a warning. Leave the setting out to keep
  the protection on, or use the image pinned here. Other settings in `.env.example` that were ignored there until now take effect too.
- **runtime-security `v2.2.0`** @ `94441c6`. A session `scope` nested more than 500 levels deep is refused. A failed write to the audit mirror is
  repeated for every stored event, so an event deleted only from the mirror comes back; delete it from `forensic_events` as well.
- **metrics-engine `v1.5.0`** @ `0e66cd8`. New: `GET /api/rollups` reads the daily totals. The `PRICING_*` settings, which had no
  effect, are gone.
- **compliance-server and the plugin bulletproof-compliance `v0.5.1`** @ `d85f5bd`. Clear messages for lost or damaged ledger
  files; no new signing key is created beside an existing ledger.
- **agentxdr `v0.5.3`** @ `b85d432`. Memory rollback is no longer planned, and the texts say what the node does instead. A tokens file
  that cannot be looked at is refused in one line.

The compose files in these releases can still name the earlier image; the images pinned here are the new ones.

## 2027-01-01: memory 4.0.0

- **memory `v4.0.0`** @ `839f5a4`. Breaking: without an access policy file and without `BPM_ACCESS_DEFAULT`, the assistant's session may
  only read and write. Refused are, among others, deleting, bulk edits, verifying, decisions on held memories and storing into the project
  `global`; the release notes of 4.0.0 have the full list. To keep every grant, put `BPM_ACCESS_DEFAULT=admin` in `.env`
  before the update; a server that an MCP client starts itself takes it from the `env` of that client's configuration. The dashboard, the
  workflows and the governance bridge are not affected. Import the workflow files again after the update; the stores are not changed. From
  a version before 3.4.2, read the notes of 3.4.2 too. The release's own `docker-compose.yml` on the tag still names the 3.6.0 images; use
  the release file `bulletproof-memory-docker-compose.yml` or the images pinned here.

## 2026-12-31: agent-economics 1.2.1

- **agent-economics `v1.2.1`** @ `4681dc1`. Security: `ws` 8.23.4, the library behind the live metrics feed, corrects CVE-2026-162250 and
  CVE-2026-162251 (both HIGH). Audit events sent again from the spool carry their time as an ISO time. The release's own `compose.yaml` still
  names the 1.2.0 images; to run the corrected library, use the 1.2.1 images pinned here.

## 2026-12-30: memory 3.6.0 and compliance 0.5.0

- **memory `v3.6.0`** @ `20ed160`. The dashboard has a dark theme that follows the system's setting. Small faults in answers, pages and
  workflows are corrected. Import the workflow files again after the update; the stores are not changed. From a version before 3.4.2, read
  the notes of 3.4.2 too.
- **compliance-server and the plugin bulletproof-compliance `v0.5.0`** @ `5fa8eb4`. A page on the same origin that frames the portal can pass
  on its own light or dark choice. `bpc controls --framework` prints whole requirement texts. `bpc laws --check` reads only regular files of
  the project, up to 5 MiB; a symbolic link that leads out of the project, a broken link and a named pipe are now errors.

## 2026-12-30: docs-portal 0.2.12

- **docs-portal `v0.2.12`** @ `65bf61e`. The pages have a dark theme that follows the system's setting; a page that frames them on the same
  origin can set `data-theme` instead. New: `GET /health` in the `health/v1` shape, which the catalog now names. `/healthz` is unchanged.
  Nothing to do when you update.
- **agent-economics:** its entry now lists `health/v1`, which `v1.2.0` serves. The pinned release is unchanged.

## 2026-12-29: conductor-kernel 0.7.1

- **conductor-kernel `0.7.1`** @ `0373c29`. A status page that runs as another user can see whether a run is paused at its token cap: a run
  now also keeps `.conductor/runs/token-cap-status.out`. `token-cap-status` is a reserved check name from this version on. conductor-dev stays
  at `1.13.0`.

## 2026-12-29: new releases of seven tools

Read the entry for the new version in each tool's changelog first. What needs your attention:

- **agent-economics `v1.2.0`** @ `95a1157`. Calls under one cent now count in the ledger, the budgets and the reports. Stop every API instance
  of the earlier version, run migrations 011 to 013, then start the new ones. The Redis account needs `EVAL`.
- **memory `v3.5.1`** @ `9c9705f`. Moves, merges and deletes work with the memory as it is now. Back up, update, then import the workflow
  files again. `init/restore.sh` takes only backups made with `init/backup.sh`. From a version before 3.4.2, read the notes of 3.4.2 too.
- **compliance-server and the plugin bulletproof-compliance `v0.4.2`** @ `4ef38fb`. Evidence that arrives late no longer counts as new, so a
  control can turn stale. Update the server before the GitHub Action.
- **agentxdr `v0.5.2`** @ `b620f45`. Old `AGENTDR_` names in `.env` that the standalone compose file used to hide now count. A node whose
  `node.key` was replaced leaves out the response records from before that, and says so at each start.
- **governance `0.8.0`** @ `2b7c623`. If you use `GOVERNANCE_AUDIT_REQUIRE_TOKEN`, run `governance-audit init-token` once and restart every
  service that writes audit records. More guards decide with the vendored bulletproof-core. Restart Claude Code after the update.
- **conductor-kernel `0.7.0`** @ `02a64a1` and **conductor-dev `1.13.0`** @ `45104c2`. Upgrade both together. Each phase has a token budget;
  going over it is escalated, and an unattended run goes on and names the phase in its report. A shell command of the main session that only
  sleeps and looks is refused in a conductor workflow.

## 2026-12-29: stricter planted-flaw rehearsal

- `demo/planted-flaw/rehearse.py` first checks that the credential guard refuses a planted key, and stops with exit 2 if it does not. Before,
  `--scenario clean` alone went as expected with the guard switched off.
- The planted key goes to the guard through a pipe, so a rehearsal that is stopped leaves no file with it.
- In a scenario that expects a refusal, an entry of the `--require-complete` report that is not an object now counts against it, as any finding
  other than `incomplete` did before. In the `clean` scenario only the exit code and `ok` of that report count.
- The rehearsal sets `PYTHONDONTWRITEBYTECODE` for the tools it runs. A guard started with `python3 -I` ignores it.

## 2026-12-29: port numbers, prerelease ranges, and a correction

- `scripts/check-services.py` refuses a port `default` that is not a whole number from 1024 to 65535, as the schema already says. A text
  was used as a search pattern in PORTS.md, so `".*"` passed.
- `scripts/check-release.py` treats prereleases in version ranges as npm does. `^0.6.0 >=0.7.0-rc.1` no longer admits `0.7.0-rc.1`, and
  `>=0.6.0-0` admits the prereleases of 0.6.0.
- Correction to the entry of 2026-12-24 on the `release-notes` workflow: pull requests opened by Dependabot are not checked for a dated entry.

## 2026-12-28: signature check for the pinned release, and a correction

- `scripts/check-services.py --verify-signatures` now also requires that each image was signed for the release tag in `ref`. Before, a genuine
  image of another release of the same tool passed too. All images pinned today pass. A release published by hand (`workflow_dispatch`) must be
  started from its tag, or CI refuses its pin ([contracts/catalog-v1.md](contracts/catalog-v1.md)).
- The entry for memory 3.4.0 now says that skipping the import of the workflows holds only when you come from 3.3.x.

## 2026-12-27: memory 3.4.2

- **memory `v3.4.2`** @ `8580245`. **Read "Before you update" in its changelog first.** Up to 3.4.1, compaction kept only the first 200 characters
  of each memory it compacted and deleted the originals; it now takes only memories whose whole text fits. The daily cleanup of expired memories
  (the TTL sweep) did not delete anything until now. Its first run after you import the workflows again deletes what is past its expiry date, so
  make a backup and pin what is to stay before that. Then update, and run `bash workflows/import-workflows.sh` and `docker compose restart n8n`.
  The import also switches on workflows you had turned off: turn them off again in n8n.

## 2026-12-27: context-guard 3.10.1

- **context-guard `v3.10.1`** @ `c736935`. The level announcements and the message after a compaction are no longer shown on your screen. The model
  still gets each of them, and the status line shows the level as before. Update the plugin, then restart Claude Code.

## 2026-12-27: fixes from a second scan in five tools

Each changelog of these versions has the full list. The fixes were reviewed by Claude only.

- **conductor-kernel `v0.6.1`** @ `29aaaff` and **conductor-dev `v1.11.1`** @ `996a48e`. Update both, then restart Claude Code.
  - Their hooks and scripts no longer load Python modules from the project folder. If you set `PYTHONPATH` yourself and it names the project
    or has an empty entry, some calls still do.
  - A Code Hardener scan without a usable result no longer replaces the recorded verdict at the release gate. **A secret of low or info severity
    now stays open in the hardening verdict**, so a loop that passed before can stop.
  - A PASS from `agy` that contradicts itself in the asked form counts as FAIL. A paused run keeps its token record.
- **governance `v0.6.2`** @ `ec05e18`. A refusal stands also when its audit record cannot be written. **A delegation is refused when the earlier ones cannot
  be counted.** With `GOVERNANCE_AUDIT_REQUIRE_TOKEN` on (off by default), the audit records of the shipped hooks are still refused, so
  the delegation limit is never reached; each hook process now reports it. If building the hook environment with Python 3.9 failed, run
  `scripts/build-governance-venv.sh` again.
- **bulletproof-compliance `v0.4.1`** @ `2c27515`, plugin and server. `action/resend` no longer fails a run in which nothing was kept.
  **`bpc dossier build` now refuses some reports it accepted before**, for example one in UTF-16 with gitleaks findings. **`bpc dossier verify
  --require-complete` now fails when tracker entries have no id or share one, also for older dossiers.** A dossier with shared ids made by 0.4.1
  cannot be checked with bpc 0.4.0.
- **memory `v3.4.1`** @ `d6945ae`. **Import the workflows again after you updated the server** (`bash workflows/import-workflows.sh`). In team mode, releasing or
  rejecting a held memory needs a person's sign-in key or the operator's. A script that shares over `POST /memory/change` can get 409 when the
  text has changed, and `GET /api/my-sessions` ignores search words now. A move whose copy is held for review no longer removes the original.
  **Rejecting that copy still deletes the original when both have the same id**, as in the scheduled tier moves.
  Tested with stand-ins, not with a real Qdrant server or n8n.

## 2026-12-26: memory 3.4.0

- **memory `v3.4.0`** @ `27a8966`. The update does not change the stores, and no workflow has to be imported again when you come from
  3.3.x. From an older version, import the workflows again (see the entries below, from 3.1.0 on).
- **If you send tasks with `a2a_protocol`, update and restart every process that uses the store, when no task is running.** One of an earlier
  version can still replace the result of a completed task by a failure.
- **New, off by default: sending tasks to other agents over memory's HTTP bridge.** It is on only with `BPM_A2A_OVER_HTTP=true` and needs an
  a2a-gateway (`A2A_GATEWAY_URL`, `A2A_GATEWAY_API_KEY`). The compose file passes none of these on: add them to `mcp-server` yourself. The caller
  needs the `admin` grant, and in team mode it stays off.
- **A `poll` while `delegate` still waits now follows the running task** instead of marking it as failed. A task can still be recorded as failed
  while it runs, if `delegate` loses the gateway or no job id was stored. A completed task no longer comes with an old failure text.
- Reviewed by Claude only, scan by other models to follow.

## 2026-12-26: conductor-dev 1.11.0

- **conductor-dev `v1.11.0`** @ `b9eec27`. It needs the same conductor-kernel as 1.10.1 (`^0.6.0`). Update it, then restart Claude Code.
- **A release that passed the release-candidate gate with 1.10.1 can now be refused.** The gate refuses in four more cases; the refusal says what to do:
  - An independent validation of a step ended without a verdict (an error or a time-out) and no later one of the same step let the run
    proceed. Releases of a TRIVIAL or MINOR run are exempt; a run whose tier is not recorded is not.
  - No Code Hardener scan took place and no person gave a name and a reason for this version. Releases of a TRIVIAL or MINOR run, and projects
    without a run, are exempt; a run whose tier is not recorded is not.
  - Semgrep or Trivy has an open medium finding in a category that Code Hardener did not cover. Until now only critical and high ones counted.
  - The record of the run is missing and its exception names no person. An exception without a name that is already committed needs one, too.
- These rules guard against forgetting, not against intent: whoever can edit the project's files can get around them.
- Reviewed by Claude only, scan by other models to follow.

## 2026-12-26: conductor-dev 1.10.1

- **conductor-dev `v1.10.1`** @ `84a528d`. It needs the same conductor-kernel as 1.10.0 (`^0.6.0`). Update it, then restart Claude Code.
- **The change log gets a valid entry when its hook inherits bash's POSIX mode, `errexit`, `nounset` or `pipefail`.** With bash before 5.1, such as the one
  of macOS, an inherited POSIX mode gave invalid entries in `.conductor/change-log.jsonl` that named neither the tool nor the file. With
  any bash, an inherited `errexit` could leave the entry out. Invalid entries already written are not repaired.
- **A temporary file left by a stopped run can no longer keep the first proposed reason for a Code Hardener finding from being saved.** This concerned a
  project without a `.conductor/rc-gate.json`.
- Reviewed by Claude only, scan by other models to follow.

## 2026-12-26: conductor-kernel 0.6.0 with conductor-dev 1.10.0

- **conductor-kernel `v0.6.0`** @ `566efbc` and **conductor-dev `v1.10.0`** @ `4ecbc0b` **move together: update both, then restart Claude Code.**
  conductor-dev 1.10.0 requires conductor-kernel `^0.6.0`.
- **Independent validation without Google's `agy`.** Where `agy` is not installed, a separate Claude process validates, and the reports say "same model
  family as the builder". Such a computer now sends the material of a validation to Claude, if Claude Code is signed in with a Claude subscription;
  before, nothing was sent and the validation ended in an error. To keep that, start Claude Code with `CONDUCTOR_VALIDATOR=agy`.
- **A run can be tied to the PRD and design a person approved.** With `--expect-sha256` for the PRD or `--expect-design-sha256` for the design,
  `/conduct new`, a resumed run and the release gate refuse another version. The design's hash covers its text and images, so it is not the SHA-256 of
  the file: see conductor-dev's `docs/APPROVED-SOURCES.md`.
- **In a build with personal data, an agent may propose the GDPR entries a test gives evidence for.** The dossier says that an agent proposed them until a
  person confirms them. Proposing them and verifying such a dossier both need compliance 0.4.0 or later.
- **The hardening loop passes when no real finding is open, not at score 1000.** An open critical, high or medium finding in the project's files stops the
  build. For a false alarm of certain scanners an agent may write a reason, and a person must confirm it before the release. A finding about the whole
  repository blocks only the release.
- **Exceptions in `.conductor/rc-gate.json` for critical, high and medium findings and for secrets now need `confirmed_by`.** Existing entries without it
  waive nothing until a person adds the name.
- Both reviewed by Claude only, scan by other models to follow.

## 2026-12-26: memory 3.3.1

- **memory `v3.3.1`** @ `c5590ff` (patch, was 3.3.0): a memory that is deleted while a merge runs no longer stays in the merged memory.
- **Merged memories made by earlier versions are not changed.** If one took in another merged memory, delete the ids it was made from (`source_ids`).
- **A delete can take text of other memories with it.** Where the parts of a merged memory cannot be told apart, the whole part goes. The answer names the
  other memories whose text went and that you no longer have (`other_text_removed`). A delete with `collection` can also remove more than before.
- **Before you update:** update the server and the dashboard together, with the compose file attached to the release; the one in the tag still names the
  3.3.0 images. The workflows need no new import when you come from 3.3.0.
- Both image digests are the ones the release published. Reviewed by Claude only, scan by other models to follow. Not tested with real Qdrant and
  Postgres servers.

## 2026-12-25: memory 3.3.0

- **memory `v3.3.0`** @ `0d0df92` (minor, was 3.1.2; includes 3.2.0). Two changes:
  - **Team memory (3.2.0), off by default.** Several people can use one store. A memory is private to the person who stored it until that person
    shares it with the project. Private means hidden from teammates, not encrypted: whoever runs the server, and anyone with the store's keys or a
    backup, can read it.
  - **The audit log holds fingerprints instead of memory text (3.3.0).** The typed reason of a rollback, of the rejection of a quarantined memory
    and of a change to an agent identity stays readable. The log has only a fingerprint of a boost reason or a verification note. Entries of
    earlier versions stay as they are until you run `audit:clean`.
- **Before you update:** update the server and the dashboard together, give both the same `BPM_AUDIT_KEY` (`bash init/ensure-secrets.sh` makes one),
  and import the workflows again. A dashboard password over 1024 characters is refused: set a shorter one first. After private memories are
  stored, do not go back to 3.1.x: it shows them to everyone who uses the store.
- **Also without team mode:** a record that has an `owner` field and is not shared is left out of the answers, also one that an outside tool wrote.
- **Before you switch team mode on,** follow the steps in the memory repo's `docs/TEAM-MEMORY.md`.
- Both image digests are the ones the release published. Reviewed by Claude only, scan by other models to follow.

## 2026-12-25: compliance 0.4.0

- **compliance `v0.4.0`** @ `e400f90` (minor, was 0.3.0). `bpc laws` lists the law entries a build requirement can cite. `bpc report` and the proof
  dossier say when an agent chose a reference to a law and no person has confirmed it. The CI Action tries three times when the server gives no
  answer; with `on-unreachable: warn` it keeps the record as a build artifact, and `action/resend` can send it later from
  the same run. On a public repository anyone signed in to GitHub can read the kept record.
- A dossier that shows an agent-proposed reference has edition 4, which `bpc` 0.3.0 does not check. Update `bpc` where you verify dossiers.
- The plugin pin and `compliance-server` both move to `v0.4.0`; the image digest is the one the release published.
  Reviewed by Claude only, scan by other models to follow.

## 2026-12-25: memory 3.1.2

- **memory `v3.1.2`** @ `0b101be` (patch, was 3.1.1). A memory retired by a rollback stays stored until the undo: scheduled jobs, a prune and
  recall's own clean-up no longer delete it. **Import three workflows again after the update** (TTL sweep, tier transfer, contradiction check);
  the update of the server does not change workflows that are already imported. Both image digests are the ones the release published.
  Reviewed by Claude only, scan by other models to follow.

## 2026-12-25: conductor-kernel 0.5.0 with conductor-dev 1.9.0

- **conductor-kernel `v0.5.0`** @ `3210806` and **conductor-dev `v1.9.0`** @ `a2767c4` **move together: update both, then restart Claude Code.**
  conductor-dev 1.9.0 requires conductor-kernel `^0.5.0`, so with the kernel left at 0.4.0 Claude Code would not enable it.
- **An unattended run no longer has to end at a HIGH security finding before the code.** Before Phase 3, a review gate that reaches its cap gets one repair
  round. If the finding is still open and a failing test shows it, the run builds the app, and the release stays refused until a closing review confirms the
  fix. A CRITICAL still stops the run, and so does the gate `spec_alignment`. This applies to software projects (domain `dev`); attended runs do not change.
- The proof dossier lists these findings with the review that closed them, and with the commit if that was a closing review. While one is open there is no
  dossier; the script's list names it as a gap.
- **Going back:** conductor-kernel 0.4.0 refuses the state of a run in which a gate had a repair round, unless that same gate then stopped the run. Finish
  a run that has not stopped on 0.5.0.
- Both reviewed by Claude only, scan by other models to follow.

## 2026-12-25: conductor-kernel 0.4.0 with conductor-dev 1.8.0

- **conductor-kernel `v0.4.0`** @ `0e51b9c` and **conductor-dev `v1.8.0`** @ `cf60e90` **move together: update both, then restart Claude Code.**
  conductor-dev 1.8.0 requires conductor-kernel `^0.4.0`, so with the kernel left at 0.3.0 Claude Code would not enable it.
- **A run now has a token cap by default** (a STANDARD run 120M tokens). It shows an estimate first and warns at 80%. At the cap it saves its state and
  pauses: it is not failed, no gate is skipped, and the release gate refuses it until it is resumed. `--token-cap 200M` sets another cap,
  `--token-cap none` turns it off, `/conduct resume --token-cap <n>` goes on with a paused run.
- **`cost_tracking.budget_limit_usd` no longer stops a run,** because it compared guessed money. Set `--token-cap` or `CONDUCTOR_TOKEN_CAP` instead.
- Also contains conductor-kernel 0.3.1, which this catalog did not pin: the Gemini validator starts with a plain command, so a permission check that reads
  commands literally no longer refuses it.
- Both reviewed by Claude only, scan by other models to follow.

## 2026-12-24: memory 3.1.1

- **memory `v3.1.1`** @ `eddc037` (patch, was 3.1.0). A full delete also removes the memory's row in the Postgres cold tier; before, the row
  stayed and recall could show it again. Retiring a memory covers its copies in working memory and under another id. **Copies that an earlier
  version already brought back stay visible after the update;** the release notes say how to find and hide them. A Postgres that accepts
  connections but does not answer no longer blocks the server. Both image digests are the ones the release published. Reviewed by Claude only, scan by other models to follow.

## 2026-12-24: conductor-kernel 0.3.0 with conductor-dev 1.7.0

- **conductor-kernel `v0.3.0`** @ `60fb6bb` and **conductor-dev `v1.7.0`** @ `28c7cf6` **move together: update both, then restart Claude Code.**
  conductor-dev 1.7.0 requires conductor-kernel `^0.3.0`, so with the kernel left at 0.2.17 Claude Code would not enable it.
- **Security, privacy and acceptance are settled in one design step before the code.** The rules are in `.conductor/design.json`, with one test each,
  and the tests are recorded failing before Phase 3. The release gate refuses code that this step has not judged.
- **Breaking: one run per folder.** When `conductor-state.json` and `workflow-state.json` both name a run, every write of either is blocked until the
  state file of the finished run is moved out of the project.
- **Breaking: the last phase on record counts only for the run it belongs to.** The first state write of a run that is under way during the update is
  judged from phase 1, once. The release notes of both plugins have the steps and the limits.
- Both reviewed by Claude only, scan by other models to follow.

## 2026-12-24: release notes workflow

- Added the shared `release-notes` workflow: every change to this repository now needs a dated entry here.

## 2026-12-23: memory 3.1.0

- **memory `v3.1.0`** @ `cff806c` (minor, was 3.0.2). **Update the MCP server, the dashboard and the n8n workflows together, and import the
  workflow files of this version:** old workflow files keep writing to the store directly. Six workflows now need `MEMORY_SERVER_URL` and
  `GOVERNANCE_API_KEY` in n8n. Moving and copying memories needs Qdrant 1.16 or later. Scripts that edit, confirm or release a memory must send
  `content_sha256`, and `causal_debug` looks only at the active project and `global` unless told otherwise. Known limit: do not merge and delete
  the same memories at the same moment. The release notes have the steps. Both image digests are the ones the release published. Reviewed by
  Claude only, scan by other models to follow.

## 2026-12-22: agentxdr 0.5.1

- **agentxdr `v0.5.1`** @ `3cc5820` (patch, was 0.5.0). For nodes with a judge: long steps are judged in up to four parts, and a step that was
  not judged as a whole is recorded and counted. **You may see a new alert, `judge_incomplete`,** and more `judge` records in the ledger. The node
  now asks Ollama for a context of 8,192 tokens, which may need more memory; on a small machine set `AGENTXDR_JUDGE_NUM_CTX` lower. A decimal
  number in a field that is stored as it is, such as a token count, no longer fails the step. The image digest is the one in the release's
  `image-digest.txt`, the `install.sh` sha256 the one in its `SHA256SUMS`. Ports, health path and contracts are unchanged. Reviewed by Claude only,
  scan by other models to follow.

## 2026-12-22: conductor-dev 1.6.1, governance 0.6.1

- **conductor-dev `v1.6.1`** @ `6a4b926`. It works with conductor-kernel 0.2.17, as before. The hardening loops count only a completed scan with a
  valid result; until now a failed scan could count as a pass. **If a loop passed for you with an earlier version, look up its last scan in Code
  Hardener.** The loops commit with a script of their own, compare your uncommitted files before and after your commit hooks, and store those files
  as git objects first. `CODEHARDENER_URL` may hold only a host, port and path. Before the next release candidate, delete a leftover
  `.conductor-cache/round-findings.json` if its review rounds were recorded. The release notes have the steps and the limits.
- **governance `v0.6.1`** @ `3bd79a4` (patch). A command with a name in code after `.env`, such as `grep -rn self.env_name src`, runs unchanged
  again. An env file with an ending that is not on the list in `docs/CONFIGURATION.md`, such as `app.env_mycompany`, is shown; 0.6.0 masked it.
- Both reviewed by Claude only, scan by other models to follow.

## 2026-12-22: agentxdr 0.5.0

- **agentxdr `v0.5.0`** @ `e5bbf19` (minor, was 0.4.9). **Two changes can stop an update or a script:** the node no longer starts when two places
  name different modes, or when one place empties the mode while another sets it (`.env`, `compose.override.yaml`, your shell), so name it in one
  place only; and `POST /v1/release` needs a new body with the caller's own token again under `step_up`. No body works on both versions. Copy the
  tokens file before the update if you want to be able to go back. A contain token for a broker after 0.4.0 must hold the role `responder` only;
  the entry now says so. New: business units, alert export (OTLP and syslog), cases, forensic replay, the `analyst` role and six detections for
  delegation. Memory rollback is not available. The release notes have the steps, also for senders of your own in enforce mode. The image digest
  is the one in the release's `image-digest.txt`, the `install.sh` sha256 the one in its `SHA256SUMS`. Ports, health path and contracts are
  unchanged. Reviewed by Claude only, scan by other models to follow.

## 2026-12-22: governance 0.6.0

- **governance `v0.6.0`** @ `bd47bdf` (minor). Three of the four guards that are active after installation now decide with bulletproof-core, which
  the plugin brings along. **They refuse a little more than 0.5.0:** a background command that prints an env file, and more ways to signal the
  Claude Code session itself. Known false alarm: a command with a name that runs on after `.env`, such as `grep -rn self.env_name src`, is
  rewritten to mask its output, which can cause a permission prompt and is denied in a non-interactive `-p` run; the release notes name the way
  out. New, and not active on their own: a check that refuses pull requests which weaken tests or scans, and five optional guards. Reviewed by
  Claude only, scan by other models to follow.

## 2026-12-22: conductor-dev 1.6.0

- **conductor-dev `v1.6.0`** @ `1e6383d`. It requires conductor-kernel `^0.2.17`, which the pinned 0.2.17 satisfies. **The release candidate gate
  is stricter and can refuse a release that 1.5.0 tagged:** open HIGH findings of the scans, a CRITICAL finding of a review round that no later
  round resolved, a run whose state file is gone, and two state files that both name a run. The refusal names each finding, and an exception with
  a reason is possible. One rule is looser: a Code Hardener scan still counts when only `.conductor/rc-gate.json` changed since. The hardening
  loop and the project setup now commit only their own files; the release notes say how to check earlier commits. Known limit, as before: the
  hardening loops can still count a failed Code Hardener scan as a pass. Reviewed by Claude only, scan by other models to follow.

## 2026-12-22: compliance 0.3.0

- **compliance `v0.3.0`** @ `0dfac1b` (minor). It fixes a fault in 0.2.0: a skipped test could still count as proven in a proof dossier, because one
  passing test was enough. Build dossiers made with 0.2.0 again if you rely on them. New: the GDPR as evidence per article, the EU AI Act as
  amended by Regulation (EU) 2026/1744, and unsigned dossiers. A `legal_refs` value in `BRD-tracker.json` that names no entry of a law now stops
  `bpc report` and `bpc dossier build`. The plugin pin and `compliance-server` both move to `v0.3.0`; the image digest is the one in the release's
  `image-digest.txt`. Ports, health and contracts are unchanged. Reviewed by Claude only, scan by other models to follow.

## 2026-12-22: conductor-dev 1.5.0

- **conductor-dev `v1.5.0`** @ `f559de4`. It requires conductor-kernel `^0.2.17`, which the pinned 0.2.17 satisfies. Every agent works with a context of about 150,000 tokens, agents wait for long work without polling, and a low context level no longer ends a run. Start the conductor with `claude --autocompact 150k`; a plugin cannot set that for the session. Known limit, as in every release so far: the hardening loops can still count a failed Code Hardener scan as a pass, so check the scan's status before you rely on one. The release candidate gate accepts only a completed scan.

## 2026-12-22: conductor-dev 1.4.2

- **conductor-dev `v1.4.2`** @ `15d329c` (patch, no dependency change). The release candidate gate ends all child processes of a test, build or scan at a time limit, says more clearly why a scan was refused, and no longer fails on long lists in the tag message. A secret in a merge commit counts as a copy only when its whole text is the same.

## 2026-12-22: context-guard 3.10.0

- **context-guard `v3.10.0`** @ `80b7a97`. It uses fewer tokens: each warning level speaks once, tool calls inside subagents get no message, and the state save is asked for only while it is missing. The levels are measured against the point where the session really compacts: the window is the one Claude Code reports (2.1.336 or later), and subagent compactions no longer move the learned point. Each session has its own state file. `/context-guard:audit` shows what the plugin itself costs. Restart running sessions after the update.

## 2026-12-22: conductor-kernel 0.2.17, conductor-dev 1.4.1

- **conductor-kernel `v0.2.17`** @ `2542067`. It uses fewer tokens per run; no check was removed. In headless runs a workflow's agents run in the foreground, so the orchestrator does not poll for them. Every agent has a context window of 150,000 tokens, which needs Claude Code 2.1.296 or later.
- **conductor-dev `v1.4.1`** @ `f98db54`. It requires conductor-kernel `^0.2.16`, which 0.2.17 satisfies. The release candidate gate counts a scan (`semgrep`, `gitleaks`, `trivy` or Code Hardener) only when its output proves that it is complete. It needs the whole git history and git 2.31 or later. `semgrep` gets up to 600 seconds for one rule in one file (`CONDUCTOR_RC_SEMGREP_RULE_TIMEOUT`), so a scan can take longer.

## 2026-12-21: markdown-for-agents 1.2.1

- **markdown-for-agents `v1.2.1`** @ `384e4ab` (patch: security fix, no dependency or setting
  changes). The converter no longer logs a page URL's query string or credentials: every log
  line, uvicorn's access line included, shows `scheme://host[:port]/path` with the query as
  `?[redacted]` (a target holding `@` as `/[redacted]`), and a target URL with credentials
  (`user:password@`) is refused with `400` before it is fetched or logged. The image digest is
  the one in the release's `image-digest.txt`, signed by tool-release. The entry's ports,
  health, contracts and links are unchanged.

## 2026-12-21: conductor-kernel 0.2.16, conductor-dev 1.4.0

- **conductor-kernel `v0.2.16`** @ `ec422f6`. This release ports the efficiency proposals and adds recorded runs:
  - A review loop over its cap escalates. `review-budget.py answer` records an attended operator's answer, and an unattended run asks nobody.
  - Only CRITICAL, HIGH, stop-level and still-tracked findings are re-dispatched. Other MEDIUM, LOW and INFO findings wait in a review backlog that is fixed in one batch (`review-budget.py backlog`).
  - The canonical dispatcher prose carries the review wave, spike, scope freeze, tests-as-plan, Gemini reviewer allowlist and phase timeline rules.
  - In a project that declares `.conductor/checks.json`, a hook refuses a state write that sets a code gate to pass without a recorded run of its declared checks (blocking on STANDARD tiers and above; shell writes are not covered).
  - Behaviour change: a round whose only findings are MEDIUM, LOW or INFO now passes. `CONDUCTOR_REVIEW_BACKLOG_SEVERITIES=none` restores re-dispatching every finding.
- **conductor-dev `v1.4.0`** @ `ad7cb41`. It requires conductor-kernel `^0.2.16` (was `^0.2.15`), so upgrade both plugins together. The conductor's review budget follows the kernel's escalation and backlog. The canonical block and state schema are synced with 0.2.16, the agents keep interface-level specs with tests as the plan, and `rc-gate.py` understands the kernel's new open-item statuses.

## 2026-12-21: planted-flaw demo (W7-8)

- **`demo/planted-flaw/`**: three planted flaws and a clean control, rehearsed by one script,
  `python3 demo/planted-flaw/rehearse.py`. An SQL-injection plant is refused by the
  conductor-kernel W4-9 code gate, because its recorded test run fails. A hard-coded API key is
  refused by the governance W2-13 credential guard. A `# noqa` plus a skipped test is refused by
  the governance W2-7 suppression guard. The clean run passes all four checks. Each run's four
  recorded checks go into a signed `bpc dossier` that verifies, and only the clean one is
  complete. Tool commits are pinned in `versions.json`; a new CI job, `planted-flaw-demo`, runs
  the rehearsal.

## 2026-12-21: a2a-gateway 1.4.1

- **a2a-gateway `v1.4.1`** @ `58fa32d` (patch: two security fixes to `POST /api/v1/web/read`:
  the page is returned as the untrusted-content envelope alone, with no page-claimed frontmatter
  outside it, and a URL with credentials is refused before the authz broker is asked, which is
  told the URL with its query as `?[redacted]`; no dependency or setting changes). The image
  digest is the one in the release's `image-digest.txt`, signed by tool-release. The entry's
  ports, health, contracts and links are unchanged.

## 2026-12-21: a2a-gateway 1.4.0

- **a2a-gateway `v1.4.0`** @ `41a1608` (minor: one new route, `POST /api/v1/web/read`, which reads a
  page through the authz broker's web adapter and markdown-for-agents, and one new dependency,
  bulletproof-authz-broker 0.5.0; existing routes and settings are unchanged). The image digest is
  the one in the release's `image-digest.txt`, signed by tool-release. The entry's ports, health
  and contracts are unchanged. Its links are not extended yet: besides `AAB_URL` and
  `AAB_PEP_TOKEN` (the authz-broker link), the new route needs `AAB_NODE_ID` and
  `AAB_WEB_CONVERTER_URL` (a markdown-for-agents URL), which no link in this entry sets.

## 2026-12-20: health/v1 minor releases and compliance 0.2.0

- **Five services re-pinned to their health/v1 minor releases** in `catalog/services.json`, each
  now with `health.contract: health/v1` and `health/v1` in `contracts.provides` (each tool's
  tests at the tag exercise it): event-router `v1.3.0` @ `48202d3`, metrics-engine `v1.4.0` @
  `d3d963a`, a2a-gateway `v1.3.0` @ `a3698bc`, runtime-security `v2.1.0` @ `ae6be88`,
  markdown-for-agents `v1.2.0` @ `6b74d2f`. Each image digest is the one in the release's
  `image-digest.txt`, signed by tool-release. Their `/health` `status` is now `ok`, `degraded` or
  `down` (503); a2a-gateway's was `"healthy"`. The bulletproofsoftware installer's checks accept
  both (bulletproofsoftware#186).
- **compliance `0.2.0`** (minor, additive: `GET /health` in health/v1 shape and `bpc dossier`;
  `/healthz` and `/readyz` answer as before): the `bulletproof-compliance` plugin pin moves to
  `v0.2.0` @ `160922f`, and `compliance-server` to the same tag with image
  `bulletproof-compliance:0.2.0`. Its catalog health entry moves from `/healthz` to the health/v1
  `/health` on the same port, 8740.

## 2026-12-20: adopting health/v1 needs no v2

- **`contracts/health-v1.md` says how a service adopts v1.** `ok`, `degraded` and `down` (HTTP
  200, 200, 503) are health/v1's own values, so a service whose older `/health` answered one
  fixed value (`"ok"`, or a2a-gateway's `"healthy"`) moves to health/v1 within v1 and may release
  it as a minor version. Readers of the older field treat only `ok` as healthy; the
  bulletproofsoftware installer's per-service checks were changed to do so first (bulletproofsoftware#186).
  The 2026-12-20 entry below gains the AgentXDR token note for authz-broker 0.5.0.

## 2026-12-20: conductor-dev 1.3.2 and authz-broker 0.5.0

- **conductor-dev `1.3.2`** (patch; still `conductor-kernel ^0.2.15`, so the kernel pin stays at
  0.2.15): release candidate gate fixes (Code Hardener scan of the candidate commit, ancestor
  package-manager config per manager, a private checkout when `/tmp` is not safe, Yarn 1
  `--modules-folder`) and the interactive hardening loop reusing its Code Hardener project.
  Pin: `conductor-dev--v1.3.2` @ `358f588`.
- **authz-broker `0.5.0`** in `catalog/services.json`: tag `v0.5.0` @ `5ef4282`, image
  `ghcr.io/bulletproofsoftwareai/bulletproof-authz-broker:0.5.0` @ `sha256:13ba98d9924c...`,
  `install.sh` sha256 from the release's `SHA256SUMS`. Ports, health, contracts and the AgentXDR
  link are unchanged. 0.5.0 refuses some requests 0.4.0 accepted (console origins, operator
  step-up, tokens-file checks); read its CHANGELOG before upgrading. An AgentXDR contain token
  that holds the `operator` role must be re-minted as a `responder`-only token: 0.5.0 asks an
  operator for a step-up on unfreeze and release, which a machine caller cannot give. (The
  bulletproofsoftware installer already mints it with `--roles responder`.)

## 2026-12-15: optional links must name a catalog tool

- **`scripts/check-services.py` checks every `optional_links` tool.** Each must be the install name
  of another service or a plugin in the catalog, and named once per entry. Before, a misspelt or
  removed tool name passed (`"tool": "no-such-tool"` printed `ok`). `contracts/catalog-v1.md` states
  the rule; `tests/test_check_services.py` covers an unknown tool, a link to the entry itself, a tool
  named twice and a link to a plugin.

## 2026-12-15: authz-broker lists its AgentXDR link

- **`authz-broker` gains `optional_links`** for AgentXDR (`AAB_AGENTXDR_URL`, `AAB_AGENTXDR_TOKEN`).
  The pinned 0.3.1 already takes these settings in its `compose.yaml` and calls AgentXDR's
  `POST /v1/check` when they are set; the catalog now says so. `AAB_AGENTXDR_TIMEOUT_S` is a tuning
  setting with a default, not wiring, so it is not listed, as for the other entries. (#28)

## 2026-12-14: health/v1 is final

- **`contracts/health-v1.md` is final**, with a Versioning section (what v1 allows, what needs
  v2). Besides agentxdr, eight services now serve `GET /health` in this shape with conformance
  tests, merged on each repository's `main` and not yet released: event-router, metrics-engine,
  runtime-security, markdown-for-agents, a2a-gateway, agent-economics (which also gains the
  `/health` path the catalog already names), docs-portal and compliance. memory does not yet.
  `catalog/services.json` is unchanged: a service's health block gains `health/v1` when the
  catalog pins a release that serves it.

## 2026-12-14: conductor-dev 1.3.1 with conductor-kernel 0.2.15

- **conductor-dev `1.3.1` and conductor-kernel `0.2.15` move together** (conductor-dev 1.3.1 declares
  `conductor-kernel ^0.2.15`). The review budget's finding identity is now stored as `id_digest` (was
  `id_key`, which gitleaks' default `generic-api-key` rule flagged and the release-candidate gate then
  refused); an optional Phase 6 that never ran no longer blocks the 5 -> 7 transition, while a Phase 6
  that did run still enforces `post_deployment`; the release-candidate gate accepts the hook's new
  `.conductor-cache/phase_entered_<N>` marker. Pins: `conductor-kernel--v0.2.15` @ `e0966d7`,
  `conductor-dev--v1.3.1` @ `82c68f2`.

## 2026-12-14: conductor-dev 1.3.0 with conductor-kernel 0.2.14, and memory 3.0.2

- **conductor-dev `1.3.0` and conductor-kernel `0.2.14` move together.** conductor-dev 1.3.0 declares
  `conductor-kernel ^0.2.14` (its review budget runs the kernel's `scripts/review-budget.py`, first
  shipped in 0.2.14), so with the kernel left at 0.2.13 Claude Code would keep conductor-dev disabled.
  1.3.0 adds `/conduct new --prd`, unattended runs, capped review loops with time-boxed validations,
  and the release-candidate gate. Pins: `conductor-kernel--v0.2.14` @ `810cd48`, `conductor-dev--v1.3.0`
  @ `bc53ca9`.
- **memory `3.0.2`** in `catalog/services.json` (was 3.0.0): the release now attaches
  `bulletproof-memory-docker-compose.yml`, rendered with the release's own signed image digests, so an
  upgrade runs the images of the release it names. Images: `bulletproof-memory-mcp-server:3.0.2` and
  `bulletproof-memory-dashboard:3.0.2` with their published digests. `tests/test_check_services.py`'s
  duplicate-image case follows the new tag.
- **agentxdr `0.4.4`** (was 0.4.3) and **authz-broker `0.3.1`** (was 0.3.0, a security release: its
  `install.sh` checks the release image's signature) in `catalog/services.json`, each with the tag
  commit, the release's image digest and its `install.sh` sha256 (equal to the release's `SHA256SUMS`).
  Ports and health paths are unchanged. `contracts/health-v1.md` names the new agentxdr pin.

## 2026-12-13: service catalog (catalog/v1, final) and re-pin to the latest releases

- **`catalog/services.json` lists every Bulletproof service**, each at its latest release: agentxdr
  0.4.3, authz-broker 0.3.0, memory 3.0.0, event-router 1.2.0, metrics-engine 1.3.2, a2a-gateway
  1.2.18, markdown-for-agents 1.1.7, runtime-security 2.0.11, agent-economics 1.1.8, docs-portal
  0.2.11, compliance-server (bpcd) 0.1.1 and process-knowledge-mcp 1.0.8. It is the single source of
  truth for service versions; installers derive theirs from it. Shape: `contracts/catalog-v1.md`
  and `catalog/services.schema.json`. **catalog/v1 is final** (what may change within v1 and what
  needs v2: "Versioning" there). health/v1 stays a draft: only agentxdr serves it today.
- **Entry shape changes from the first draft:** `image` becomes `images[]` (memory and
  agent-economics publish several), `image.cosign` becomes `signer` and gains
  `github_workflow_repository` (required: the shared release workflow signs every tool with one
  identity, so the repository is what tells two tools' images apart), `port` becomes `ports[]`
  (memory and agent-economics publish two; process-knowledge-mcp none), `health` gains `port` and
  carries `contract: "health/v1"` only for a tool that serves it (agentxdr today), and `install` /
  `off_switch` are present only for tools whose release ships an `install.sh` (agentxdr,
  authz-broker). Contract ids follow the owners' names: `aab-principal/v1`, `memory-mcp/v1`.
- **CI verifies every signature:** `scripts/check-services.py --remote --verify-signatures` checks
  each tag's commit, each install.sh sha256 and each image digest against GitHub and ghcr.io, then
  runs `cosign verify` on every pinned digest with the entry's signer.
- **Plugin pins:** conductor-dev `1.2.15` (memory tool references tested against the memory MCP
  manifest; no behaviour change), governance `0.5.0` (four guards armed on install, each with its own
  off switch; the entry's description says so), bulletproof-compliance `v0.1.1` (`bp-audit`, the
  per-build audit timeline). conductor-kernel stays at `0.2.13`, its latest release.
- `PORTS.md`: authz-broker on 8440 (`AAB_PORT`) and AgentXDR on 8701 (`AGENTXDR_PORT`).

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

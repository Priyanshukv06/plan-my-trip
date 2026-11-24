# Backend hardening and verification

The backend remains one FastAPI application with Postgres, Gemini, Nominatim, and
Open-Meteo. The changes focus on predictable contracts, bounded work, anonymous trip
management, and recoverable operations. No UI redesign or deployment is included.

## Verification completed — 24 November 2026

- Backend: 204 tests passed, including real Postgres migrations in disposable schemas,
  concurrent budget reservations, concurrent idempotent saves, backup/restore, and
  transactional rollback of a truncated backup.
- Streaming: real HTTP disconnect cleanup, cancellation, 1,000 randomized JSON
  fragmentations, and a 100-request concurrent admission test passed.
- Frontend compatibility: 53 tests passed; generated API types, TypeScript checking,
  and the production build passed.
- Ruff lint and formatting checks passed. Backend dependency consistency passed.
  Python and npm dependency audits reported no known vulnerabilities at verification time.
- Live Gemini smoke: a two-day Kyoto itinerary passed validation on the first attempt
  in approximately 10.8 seconds.

The existing application database was not migrated. Database integration checks used
isolated, disposable schemas. Apply migration `0003` before testing against your normal
database. Deployment templates still need validation on the deployment host. These
results establish the tested behavior; they do not verify venue facts, prices, or every
possible production failure. The broad live model-quality evaluation was not rerun.

## Local setup and migration

From `backend`, use Python 3.13 and a project-local environment:

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install --require-hashes -r requirements.lock
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn app.main:app --reload
```

Migration `0003` adds daily usage reservations, call-log completeness and correlation,
geocode precision, and trip management fields. Existing trips remain readable. They
have no management token; their owners cannot be inferred retroactively. They can
be re-saved to obtain a manageable copy. Existing data is not deleted by the upgrade.

Do not run the old audit xfail suite as a release check. Its original results are
historical evidence. Active regressions now live in `tests/test_hardening_audit.py`.

## Behavior changes to test

1. Generate with `preferences.days=2`. The final response must contain two days.
   Invalid model output receives one repair attempt; further failure returns 502.
2. Stream a trip and cancel it. Provider reads close and the concurrency slot releases.
3. Refine normally: day count is preserved. To change it, explicitly send
   `allow_day_count_change=true`. For a narrow edit send `target_day_id`, plus the
   original `preferences`. Only that day is replaced; unrelated days remain exact.
   Stable place matches retain IDs and coordinates. New places receive fresh IDs.
   A targeted edit preserves the trip-level budget as an estimate; it does not obtain
   current prices or recalculate individual activity costs.
4. Query weather for both near and far dates. Sources are `forecast`,
   `historical_reference`, or `unavailable`. Historical data includes `reference_date`
   and is a single past observation, not a climate average or a forecast.
5. Map results distinguish `approximate`, `provided`, `unresolved`, and `skipped`.
   No coordinate is advertised as a verified venue. Public geocoding processes at
   most 100 stops per request; extra stops receive explicit skipped events.
   `missing` includes skipped stops, so `found + missing` equals the requested count.
6. Save, retry the save, revoke its share link, and delete the saved trip as described below.
7. `/api/health` is liveness/configuration. `/api/ready` checks storage connectivity,
   migration revision, and AI configuration. It does not spend tokens probing Gemini.

Generation and refinement allow 85 seconds total. Streaming allows 150 seconds and
each upstream read is bounded by the remaining deadline. Weather requests allow
25 seconds; map requests stop attempting lookups after 120 seconds and report
remaining unresolved work. Requests are bounded to 256,000 bytes by default.

## Save and manage a trip

`POST /api/trips` accepts `itinerary` and optional historical `request`. The response
adds `management_token`. Store that token privately; it cannot be recovered from the
public share link. Anyone with the share slug can read the itinerary while the link
is active. The management token is stored only as a SHA-256 hash.

For retry-safe creation, generate and retain a cryptographically random URL-safe
management token (at least 32 characters) and a random idempotency key (16–128
characters) **before** the first request. Send them as:

```text
Authorization: Bearer <management-token>
Idempotency-Key: <save-key>
```

Repeating the same token/key and payload returns the same trip. Changing the payload
under the same key returns 409. Idempotency keys are scoped to the management token.
Supplying a key without a management token is rejected, because a lost response would
otherwise lose the only copy of the management token.

`POST /api/trips/{slug}/revoke` and `DELETE /api/trips/{slug}` require the management
token in the Authorization header. Revocation immediately disables public reads.
Deletion removes the stored trip. Revocation and deletion return 204; wrong or missing
credentials return 401. Do not put management tokens in URLs. Responses use no-store.

## Limits and operational trade-offs

HTTP limits protect admission. Model budgets reserve capacity immediately before each
provider attempt, including retries and fallbacks. Invalid input spends no model
budget. Gemini SDK automatic retries are disabled so they cannot bypass accounting.

Postgres reservations are atomic and survive restarts. A configured database failure
blocks AI work rather than silently abandoning the cap. Without a database, development
mode uses process-local accounting. Production mode requires a database and a positive
daily call cap.

Token reservations include UTF-8 prompt/schema sizes, an overhead allowance, and the
configured maximum output. They are conservative workload reservations, not a monetary
billing guarantee. They are not refunded after failures or cancellations. Actual known
tokens are logged separately; `usage_complete=false` identifies requests with unknown
usage. Set provider-side billing limits as an independent monetary control.

The default ceiling is four concurrent AI requests. Excess work receives 429 rather
than waiting in an unbounded queue. Geocoder and weather caches combine identical
requests, bound pending work, expire results, and cancel upstream work after their
last waiter disconnects. Positive geocodes persist for 30 days; misses for one hour.

One worker remains required for public Nominatim and process-local HTTP limits.
Do not increase workers/instances without coordinating these limits or replacing the
public geocoder. Single-destination planning is the supported baseline; road trips,
opening hours, bookability, accessibility, and actual transport routes are not verified.

## Checks and observability

```powershell
.\check.ps1
# Opt in to disposable schemas on the configured Postgres server:
$env:TEST_USE_CONFIGURED_DB='1'
.venv/Scripts/python.exe -m pytest tests/test_postgres_integration.py -q
Remove-Item Env:TEST_USE_CONFIGURED_DB
```

CI provides its own Postgres instance and runs these integration tests automatically.
The tests exercise migrations, concurrent reservations, idempotent saves, and a full
application-data backup/restore. The normal suite also checks real HTTP streaming
disconnects, overload, cache cancellation, and database failure handling.

Set a random `METRICS_TOKEN` to enable `/api/metrics` with bearer authentication.
Metrics include per-route latency totals/errors, active AI requests, pending geocoding,
daily reservations, token totals, and fallback counts. Call logs include request IDs;
responses return `X-Request-ID`. Metrics and call logging are best-effort telemetry,
while the budget ledger is durable. Background telemetry queues are bounded.

## Deployment and recovery

Use `deploy/trip-planner.service` and `deploy/nginx.conf` as deployment templates.
Create the service user, install Python 3.13, install `requirements-runtime.lock`
with `--require-hashes`, and put secrets in `/etc/trip-planner.env` readable only by
the service user/root. Set `ENVIRONMENT=production`, the actual CORS origin, an
identifying geocoder User-Agent, and a verified Postgres TLS connection. Run migrations
before starting the service. Bind uvicorn to loopback only. Configure the real domain,
validate `nginx -t`, then install a TLS certificate before public use.

The templates disable SSE buffering and trust forwarded addresses only from the local
nginx proxy. Access logs omit share URLs and query strings. Verify HTTPS, streamed day
arrival, request cancellation, and readiness on the deployed host. These templates
have not been installed on an AWS server by this task.

For application-data backups, choose a new private filename on each run:

```text
python -m scripts.backup_db export /secure-backups/trip-planner-YYYYMMDD.jsonl
```

This consistent Postgres snapshot includes all application tables and a checksum.
It does not replace a full managed Postgres backup of roles/extensions/configuration.
Keep encrypted off-host copies and define retention for both backups and request logs.
Backups contain private itinerary data and management-token hashes.

To recover, create a separate empty database, point DATABASE_URL to it, apply migrations
to `0003`, then run:

```text
python -m scripts.backup_db restore /secure-backups/trip-planner-YYYYMMDD.jsonl --empty-target
```

Restore refuses a nonempty target, verifies the checksum, and rolls back on incomplete
or invalid data. Check readiness and sample saved trips before switching traffic.
Preserve the original database until recovery is verified. Restoring an older backup
also restores older usage counters and revoked/deleted data: reconcile today's provider
usage and the deletion/revocation history before serving traffic again.

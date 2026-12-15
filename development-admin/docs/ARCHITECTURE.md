# Architecture

The companion is a single Python package (`naimeshtally_devadmin`) with three
entry points: the CLI, the HTTP dashboard, and reusable service objects.

```
cli/main.py ──> app.build_runtime() ──> api.server.ApiServer
                                  ├─ security/auth.py      users, login throttling
                                  ├─ security/sessions.py  opaque session + CSRF
                                  ├─ security/authorization.py  role/dev-mode gates
                                  ├─ storage/database.py   SQLite schema
                                  ├─ storage/audit.py      hash-chained audit log
                                  ├─ services/monitoring.py  interval loop
                                  ├─ services/dashboard.py  API view model
                                  └─ services/diagnostics.py  11 independent checks
```

## Dependency direction

Adapters know nothing about the HTTP layer. Services depend on Protocols, not
concrete Windows or Tally classes, so tests can substitute fakes:

* `adapters/base.py` — `CheckResult`, `PortProbeResult`, `ProcessInfo`,
  `ServiceInfo`, `OdbcConnectionResult`.
* `adapters/tally_config.py` — read-only `.ini` parser.
* `adapters/tdl.py` — TDL inventory and SHA-256 hashing.
* `adapters/gateway.py` — TCP probe with optional one-line command.
* `adapters/odbc.py` — optional `pyodbc` driver discovery and DSN test.
* `adapters/xml.py` — optional HTTP/XML reachability probe.
* `adapters/logs.py` — bounded, redacted log collection.
* `adapters/windows.py` — process/service adapters behind Protocols.
* `adapters/backup.py` — manifest creation, verification, staging restore.

`services/diagnostics.py` runs each check through `_run_check()`, which catches
exceptions and records `duration_ms`; one broken adapter cannot abort the
snapshot. `services/monitoring.py` runs the first pass immediately and then on
an interval, guarding against overlapping runs. `services/dashboard.py`
assembles the API payload and exposes only four safe settings keys.

## Security model

* Passwords are stored as self-describing scrypt strings; verification is
  constant-time.
* Session and CSRF tokens are opaque; only SHA-256 hashes are persisted.
* Sessions rotate at login, expire by TTL, and are revoked on logout.
* Login failures are throttled per username and client address.
* Privileged routes require an administrator role **and** a valid CSRF token.
* Production mode returns 404 (not 403) for admin routes and refuses to start
  the API server.
* Responses carry `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, and a `default-src 'self'` CSP.
* Audit events are canonical JSON with a SHA-256 hash chain; secret-looking
  keys and bearer/authorization values are redacted before storage.

## HTTP surface

| Route | Method | Access |
|---|---|---|
| `/api/healthz` | GET | public |
| `/api/login`, `/api/logout` | POST | public / authenticated + CSRF |
| `/api/session` | GET | authenticated |
| `/api/dashboard` | GET | admin or developer |
| `/api/diagnostics` | GET | admin or developer |
| `/api/diagnostics/refresh` | POST | admin + CSRF |
| `/api/audit`, `/api/audit/export` | GET | admin |
| `/api/config` | GET | admin |
| `/api/settings` | POST | admin + CSRF |

Static files (`/`, `/index.html`, `/app.js`, `/styles.css`) are served from the
bundled `ui/` directory and are intentionally public so the login screen can
load; they contain no secrets.

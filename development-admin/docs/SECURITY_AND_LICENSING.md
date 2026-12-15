# Security and Licensing Boundary

## Authorization model

The companion separates three questions:

1. **Who are you?** A local account authenticated with a scrypt password hash.
2. **What may you do?** `admin` or `developer`; only administrators can refresh
   diagnostics, edit settings, export audit data, or manage accounts.
3. **Is this a development context?** Administration APIs are additionally
   gated by a separate development-authorization file. The application mode
   must be `development` *and* that file must say enabled.

Privileged mutations also require a CSRF token bound to the session. Sessions
are opaque, stored hashed, rotate at login, expire, and are revoked at logout.

## Fail-closed behaviour

* Missing or disabled `dev-authorization.json` means no admin API access.
* `--mode production` removes the authorization file and makes the API server
  refuse to start; admin routes return 404 rather than 403 so production
  deployments do not advertise the administration surface.
* A failed login never reveals whether the username exists.
* A failed configuration load aborts startup rather than falling back to
  permissive defaults.
* The listener is restricted to loopback; there is no LAN mode.

## Licensing boundary

The companion is separate application-owned development tooling. It does not
require, embed, or modify a TallyPrime or Tally Solutions commercial licence,
and its administration features do not depend on one.

That separation is not a bypass. The companion does not:

* patch, disable, forge, remove, or circumvent licence verification in
  `naimeshtally.exe`, `naimeshtallygatewayserver.exe`, or `naimeshSetup.exe`;
* modify `naimeshtallyprime.lic`, `naimeshtallycfg.tsf`, or
  `clientlicinfo.tsf`;
* change production configuration;
* produce a binary patch, hex edit, or modified copy of any protected
  executable.

If the original application requires a valid entitlement to start or to use a
feature, that requirement remains exactly as before. The companion can report
the observed state (for example, a gateway licence-state label or a process
failure) but cannot manufacture entitlement. A free companion installation
therefore does not grant Tally functionality; it only makes the development
environment easier to inspect.

## Data handling

* Passwords are never logged; audit details are redacted for keys that look
  like secrets and for bearer/authorization values.
* Diagnostic snapshots contain paths and hashes, not file contents, except
  where a log collector explicitly returns bounded, redacted lines.
* The SQLite database lives in the companion's own data directory and is not
  shared with the Tally application.

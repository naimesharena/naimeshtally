# Remaining Limitations

These limitations are properties of the environment and of the deliberate
licensing boundary; they are not hidden failures.

## Not executed in this workspace

* **Windows runtime verification.** This workspace is Linux/Python 3.11.2 with
  no .NET SDK, no Windows host, and no Tally installation. The process/service
  adapters, `pywin32` integration, event-log collection, registry-free ODBC
  discovery, and `pyinstaller` build are implemented but not executed on
  Windows here.
* **TallyPrime/Tally Gateway runtime.** No live TallyPrime or Tally Gateway
  Server was available. The gateway probe sends an optional one-line command
  and records the banner; it does not implement the full Tally.NET protocol.
  The XML probe checks reachability and HTTP status only; it does not invent
  request schemas.
* **ODBC.** `pyodbc` is not installed in this environment. The ODBC check
  reports `skipped` with an explanatory message; it cannot be claimed to pass
  until it is run against a machine with the Tally ODBC driver.
* **Database connectivity.** The database check requires a configured DSN and
  `pyodbc`; otherwise it is skipped.

## Licensing boundary

The companion does not verify, forge, disable, or circumvent TallyPrime or
Tally Solutions licence validation. It does not read, decode, or alter
`naimeshtallyprime.lic`, `naimeshtallycfg.tsf`, or `clientlicinfo.tsf`; those
files are treated as opaque, read-only inputs. If the original application
requires a valid commercial entitlement to start or to use a feature, that
requirement remains unchanged. The companion can only report the observed
state; it cannot manufacture entitlement, and a free companion installation
does not grant Tally functionality.

## Scope of write access

The companion writes only inside its own data directory:

* `config.json`, `dev-authorization.json`
* `devadmin.db` (users, sessions, audit chain, settings, diagnostic runs)
* log files it captures for display
* staging directories used for backup verification

It never writes to the Tally installation, its data directory, or licence files.
A "restore" copies verified files into a staging directory; it does not
overwrite the live application.

## Monitoring granularity

Diagnostics are point-in-time snapshots. The monitoring loop runs immediately
and then at the configured interval; it is not a real-time event stream. A
snapshot can take longer than the interval if a probe blocks; overlapping runs
are prevented, so the next pass starts after the current one finishes.

## Configuration scope

Only four settings are editable through the dashboard: monitoring interval,
gateway timeout, log capture size, and backup retention. All other values are
configuration-file controlled. Changing `config.json` by hand is possible but
not recommended; the validator rejects non-loopback listeners and unknown
modes.

## Backup retention

The backup module creates and verifies manifests and restores into staging.
It does not implement a scheduled retention/pruning job; `backup_retention_days`
is stored as a setting for future use and for the backup check's expectations.

## Process and service checks on non-Windows

On non-Windows hosts the process and service checks report `skipped` because
the Windows adapters are unavailable. This is expected and keeps the companion
portable for development on Linux/macOS.

## Audit export

`audit export` writes JSON lines to a caller-provided path. It is not a
tamper-proof archive; the hash chain in the database is the integrity record.
Exporting does not rotate or truncate the audit log.

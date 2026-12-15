# Documentation Index

| Document | Purpose |
|---|---|
| [../README.md](../README.md) | Product overview and quick start |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Module map, dependency direction, security model, HTTP surface |
| [BUILD_AND_INSTALL.md](BUILD_AND_INSTALL.md) | Requirements, editable install, wheel/sdist, optional PyInstaller wrapper |
| [DEVELOPMENT_PROVISIONING.md](DEVELOPMENT_PROVISIONING.md) | Creating an isolated data directory, configuring paths, creating accounts |
| [WINDOWS_VERIFICATION.md](WINDOWS_VERIFICATION.md) | Outstanding Windows/Tally verification checklist (not yet executed) |
| [TEST_RESULTS.md](TEST_RESULTS.md) | Commands actually run and their results, plus explicit non-verification notes |
| [ROLLBACK.md](ROLLBACK.md) | Stopping and removing the companion; restoring settings/database |
| [LIMITATIONS.md](LIMITATIONS.md) | Environment, licensing, and scope limitations |
| [SECURITY_AND_LICENSING.md](SECURITY_AND_LICENSING.md) | Authorization model, fail-closed behaviour, licensing boundary |

## Status summary

* Automated suite: 57 tests passing on Linux/Python 3.11 (see TEST_RESULTS).
* Live loopback server smoke test: passed (healthz, login, dashboard, audit,
  CSRF rejection).
* Windows process/service adapters: implemented, not executed.
* ODBC and database connectivity: implemented, not executed (`pyodbc` absent).
* TallyPrime/Tally Gateway runtime: not executed; no live gateway available.
* Licence verification: intentionally not touched; see SECURITY_AND_LICENSING.

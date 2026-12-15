# Windows / Tally Verification Checklist

This checklist is the remaining verification plan. **None of the steps below
were executed in this workspace** (Linux sandbox, no Windows host, no Tally
installation). They are written so a reviewer can execute them on a properly
provisioned development workstation and record the results.

Do not mark a step complete without a captured result; the automated suite in
[TEST_RESULTS.md](TEST_RESULTS.md) does not substitute for these checks.

## A. Installation and authentication

1. Install Python 3.10+ and create a virtual environment.
2. `pip install -e ".[windows,odbc]"` from the `development-admin` directory.
3. `ntda init --data-dir "%LOCALAPPDATA%\NaimeshTallyDevAdmin" --mode development`.
4. `ntda create-user --username admin --role admin` (enter a strong password).
5. `ntda run --no-browser`; open `http://127.0.0.1:8765`.
6. Confirm:
   * login succeeds;
   * a wrong password returns the generic error and increments the failure
     counter;
   * five failures lock the account temporarily;
   * logout invalidates the session (reusing the cookie returns 401);
   * the dashboard loads with 11 check cards.

## B. Development/production separation

1. `ntda init --data-dir "%LOCALAPPDATA%\NaimeshTallyDevAdminProd" --mode production`.
2. Confirm `dev-authorization.json` is absent.
3. `ntda --config ... run --no-browser` exits with code 2 and
   `refusing to start: administration API refuses to start outside development mode`.
4. Confirm no listener is created on the configured port.

## C. Original-application detection

1. Start TallyPrime and the gateway server.
2. Run `ntda doctor` with the workstation `.ini` configured.
3. Confirm `application`, `gateway_process`, `gateway_service`, and
   `gateway_port` report `ok` when both processes are running.
4. Stop the gateway and confirm the port check reports `error` while the
   process check changes accordingly.

## D. Configuration and TDL

1. Point `--config-file` at the real `naimeshtally.ini`.
2. Confirm the configuration check reports the parsed gateway host/port,
   server port, data path, and TDL count.
3. Confirm TDL files referenced by the configuration are listed with SHA-256
   hashes; temporarily rename one and confirm the check reports it missing.
4. Restore the file afterwards.

## E. Gateway and XML

1. Confirm the TCP probe connects to the configured gateway port.
2. Optionally set `--xml-url http://127.0.0.1:<port>` and enable the XML probe
   through the development feature flag; confirm the check reports the HTTP
   status. The probe does not send company-data commands.
3. Confirm an unreachable port produces an `error` with the connection error,
   not a crash.

## F. ODBC and database

1. Confirm `pyodbc` imports and the ODBC check lists registered drivers.
2. Confirm the Tally ODBC driver is reported present.
3. Configure `--odbc-dsn <DSN>` and confirm the `SELECT 1` connectivity check
   succeeds. Do not point this at a production DSN without a test database.
4. Remove the DSN and confirm the check degrades to `skipped`.

## G. Logs

1. Configure `--log-path` to a Tally log file.
2. Confirm the log check reports line counts and truncates large files.
3. Confirm obvious secrets (`password=`, bearer tokens) are redacted in the
   displayed sample.

## H. Backup and restore

1. `ntda backup create --source <file> --source <file> --label windows-check`.
2. `ntda backup verify --source <manifest root>` reports `ok: true`.
3. Modify one file and confirm `changed` lists it.
4. `ntda backup restore --source <root> --target <staging> --allowed-root <parent>`
   copies files into staging; confirm the live source is unchanged.
5. Attempt a restore target outside `--allowed-root` and confirm it is
   rejected.

## I. Audit

1. Perform login, refresh, settings change, and logout.
2. `ntda audit list` shows the corresponding events.
3. `ntda audit verify` reports `ok audit chain intact`.
4. `ntda audit export --output audit.json` writes the events.

## J. Packaging

1. Build the wheel (`pip wheel . --no-deps`).
2. Install it into a clean virtual environment and run `ntda --help`.
3. Optionally build the PyInstaller one-file wrapper and launch it once.

## K. Negative tests

* A non-loopback `listen_host` in `config.json` must fail validation.
* A malformed `config.json` must abort startup with a configuration error.
* An unauthenticated request to any `/api` route must return 401.
* A mutation without CSRF must return 403.
* A disabled user must not be able to authenticate.

# Development Provisioning

Provisioning creates an isolated companion data directory. It never edits the
original application's configuration, licence files, or data directory.

## 1. Create the companion data directory

```bash
ntda init --data-dir "C:\DevData\NaimeshTallyDevAdmin" --mode development
```

`init` creates the directory with owner-only permissions where supported,
writes `config.json`, enables `dev-authorization.json`, and initialises the
SQLite database and log directory. It refuses to overwrite an existing
configuration unless `--force` is supplied.

## 2. Point the companion at the development installation

Re-run `init` with the relevant paths (or edit `config.json` and reload):

```bash
ntda init --data-dir "C:\DevData\NaimeshTallyDevAdmin" --force ^
  --install-dir "Z:\TallyPrime" ^
  --config-file "Z:\TallyPrime\Config\naimeshtally.ini" ^
  --data-path "Z:\TallyPrime\Data" ^
  --gateway-host "PC3" --gateway-port 10000 ^
  --gateway-service-name "Tally Gateway Server 11.0 - 10000" ^
  --odbc-dsn "TallyDSN" ^
  --log-path "Z:\TallyPrime\Logs\tally.log"
```

Notes:

* `--config-file` may be repeated. The parser reads `[TALLY]` keys such as
  `Tally Gateway Server`, `ServerPort`, `Data`, and repeated `TDL` entries.
* `--data-path` is used only to verify that the configured data directory is
  readable; the companion never writes there.
* `--odbc-dsn` enables the database-connectivity check. Without it, that check
  is reported as skipped.
* `--xml-url` enables the HTTP/XML probe; the default gateway protocol is not
  assumed beyond reachability and HTTP status. `--xml-port` alone does not
  enable the probe because inventing an endpoint URL would be unsafe.
* `--gateway-service-name` enables the service-state check; on non-Windows
  hosts the check is skipped.

## 3. Create the first administrator

```bash
ntda --config "C:\DevData\NaimeshTallyDevAdmin\config.json" ^
  create-user --username admin --role admin
```

Passwords are read from the terminal twice, or from standard input with
`--password-stdin` for scripted provisioning. Minimum policy: 12 characters,
not a single repeated character, and no all-whitespace value. Hashes are
written to the companion database only.

Developer accounts (`--role developer`) can read the dashboard and diagnostics
but cannot refresh diagnostics, change settings, export audit data, or manage
users.

## 4. Start the dashboard

```bash
ntda --config "C:\DevData\NaimeshTallyDevAdmin\config.json" run
```

The server binds to `127.0.0.1` on the configured port (default 8765). A
browser is opened unless `--no-browser` is supplied.

## 5. Verify readiness

```bash
ntda --config "...\config.json" doctor
ntda --config "...\config.json" audit verify
```

`doctor` exits non-zero when any check reports `error`. Expected first-run
results on a workstation without a running gateway include `error` for the
TCP endpoint and `skipped` for checks whose inputs are not configured; that is
diagnostic information, not a crash.

## Production provisioning

```bash
ntda init --data-dir "C:\DevData\NaimeshTallyDevAdminProd" --mode production
```

Production mode removes the development authorization file, disables admin API
routes, and causes `run` to refuse to start the API server. A production
companion therefore cannot accidentally expose development administration.

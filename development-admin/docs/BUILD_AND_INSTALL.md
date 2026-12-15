# Build and Installation

## Requirements

* Python 3.10 or newer (the package targets `>=3.10`; this workspace was
  exercised with Python 3.11.2).
* Windows 10/11 for the full native feature set (process/service detection,
  registry-free ODBC discovery, event-log collection).
* Optional extras:
  * `windows` — `pywin32` for process/service queries.
  * `odbc` — `pyodbc` for driver and DSN diagnostics.
  * `packaging` — `pyinstaller` for a standalone one-file build.

The core dashboard, authentication, audit log, configuration parsing, TDL
inventory, TCP gateway probe, log collection, and backup verification work with
the base install.

## Install from source

```bash
cd development-admin
python -m venv .venv
.venv\Scripts\activate            # Windows
.venv/bin/activate                # Linux/macOS
python -m pip install --upgrade pip
python -m pip install -e ".[windows,odbc]"   # Windows
python -m pip install -e ".[dev]"           # Linux/macOS test environment
```

The console script `ntda` is installed alongside the package; every command
below is also available as `python -m naimeshtally_devadmin.cli.main`.

The web UI is served from the `ui/` directory in the source checkout. A wheel
install does not embed it; run from a checkout, or pass `--ui-dir` to `ntda run`
when the UI lives elsewhere. The dashboard still functions without a UI
directory (the API is unaffected); only the browser shell is missing.

## Build a wheel and sdist

```bash
python -m pip install build
python -m build
# dist/naimeshtally_devadmin-0.1.0-py3-none-any.whl
# dist/naimeshtally_devadmin-0.1.0.tar.gz
```

The wheel build was verified in this workspace with
`pip wheel . --no-deps`; the resulting wheel installed cleanly into a fresh
virtual environment and its `ntda` entry point ran.

Install the wheel into a fresh environment:

```bash
python -m pip install dist\naimeshtally_devadmin-0.1.0-py3-none-any.whl
ntda --help
```

## Optional standalone executable

```bash
python -m pip install ".[packaging]"
pyinstaller --noconfirm --onefile --name ntda ^
  --collect-data naimeshtally_devadmin ^
  src\naimeshtally_devadmin\cli\main.py
```

The resulting `dist\ntda.exe` is a convenience wrapper around the same code; it
is not a replacement for the protected NaimeshTally binaries and must not be
distributed with them.

## Verify the installation

```bash
ntda --help
ntda init --help
ntda doctor --help
```

Then provision a data directory as described in
[DEVELOPMENT_PROVISIONING.md](DEVELOPMENT_PROVISIONING.md).

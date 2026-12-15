# Stage 1 — read-only original-installation integration

## Scope and provenance

The original upload is the nine files listed by the base commit `84fdd470`: `naimeshtally.exe`, `naimeshSetup.exe`, `naimeshtallygatewayserver.exe`, `naimeshtally.ini`, `naimeshtallygateway.ini`, `clientlicinfo.tsf`, `naimeshtallycfg.tsf`, `naimeshtallyprime.lic`, `naimeshtallywin.dat`. They remain unmodified. The new C# code is **not** original source and is not installed in the original executable. No TallyPrime or original licensing logic is called or changed.

## Files

- `DevelopmentAdmin/Integrations/IntegrationModels.cs`: distinct per-component statuses and evidence-bearing snapshot.
- `DevelopmentAdmin/Integrations/OriginalIniReader.cs`: bounded, read-only INI parsing; preserves multiple `TDL` entries; only returns parsed settings to the inspector, which presents a redacted summary.
- `DevelopmentAdmin/Integrations/OriginalInstallationInspector.cs`: checks named original files, selected-folder process paths, TDL references inside that folder, Windows OS info and separate status labels. External/unsafe TDL paths are *not* followed.
- `DevelopmentAdmin/Integrations/GatewayPortDiagnostic.cs`: opt-in single TCP connect to **127.0.0.1** and only `LicServerPort` from selected original gateway INI; 2-second timeout. A successful connect means `REACHABLE`, not gateway identity/health/license verification.
- `DevelopmentAdmin/Integrations/OriginalIntegrationService.cs`: service-layer development authorization and audit for inspections and approved probes.
- `DevelopmentAdmin.Tests/OriginalIntegrationTests.cs`: synthetic-fixture tests for separation of file presence, configured ODBC, process state, TDL presence, no INI writes, and no unapproved network probe.
- `DevelopmentAdmin.App/MainWindow.xaml`, `.xaml.cs`: original-installation tab and explicit one-time loopback approval UI.
- `DevelopmentAdmin/Security/DevelopmentGate.cs`: fixes the existing `IWindowsContext.IsMemberOf` interface method declaration so the project can compile. No policy change.

## Behavior and limits

Select the folder containing the *installed* original files, sign in as an authorized elevated Windows development administrator, then choose **Inspect original installation**. This reads metadata/configuration and enumerates matching processes. File presence is `DETECTED`, a process observed at the **selected path** is `RUNNING`, and a missing process is `STOPPED`. Access-denied process inspection is `NOT VERIFIED`, never `STOPPED`. The TDL status `DETECTED` means file presence only; it does not mean the TDL loaded. ODBC `CONFIGURED` means the INI says `Yes`; it does not imply a driver or connection. XML and TallyPrime connections remain `NOT VERIFIED`. Development Admin `RUNNING` describes the companion only.

The inspector warns about missing original files and INIs, invalid gateway port, and TDL references outside the selected folder. It never reads company data or license payloads, executes binaries, starts services, sends XML/ODBC queries, or changes original INIs. The config viewer deliberately does **not** show full original paths, raw gateway settings, or other potentially sensitive values. It reports only safe classifications and TDL basenames. The Windows hostname/OS information describes the machine running the companion, not the original product's health.

For a single gateway socket check, approve the local test target in the UI checkbox and click **Check approved local gateway port**. No network call occurs during installation inspection. This test connects only to loopback IPv4 and the currently parsed `LicServerPort`; it does not authenticate or validate protocol, identity, licensing, or service ownership. Do not run even this optional test without permission from the local installation owner. No other hosts/ports are scanned.

## Tests and deployment status

Static XML/XAML parsing, source inspection and `git diff --check` can be done in this sandbox. **Windows build, WPF launch, Windows process inspection, live gateway TCP, SQLite administration, TDL loading, and real installation detection are NOT VERIFIED here**: this sandbox has no .NET SDK or Windows test installation. On an isolated authorized Windows/.NET 10 installation run:

```powershell
dotnet build DevelopmentAdmin.App/NaimeshTally.DevelopmentAdmin.App.csproj -c Release
dotnet test DevelopmentAdmin.Tests/NaimeshTally.DevelopmentAdmin.Tests.csproj
dotnet test Licensing.Tests/NaimeshTally.Licensing.Tests.csproj
```

Follow `DEVELOPMENT_ADMIN.md` provisioning; only then run real read-only checks against a **separately approved** installation. If tests or authorization checks fail, stop and fix; do not weaken the gate. Report snapshot values from that Windows run separately. No real original-installation behavior is claimed as currently working.

## Rollback

Revert the Stage 1 commit to remove the new integration classes, UI changes, tests, docs and interface-declaration fix; preserve the previous Development Admin commit and every original artifact. No original configuration/database migration is involved. The separate development audit DB may contain `original:inspect`/`gateway:loopback` outcome records but no original INI values. Do not remove that DB without an approved retention/backup decision.

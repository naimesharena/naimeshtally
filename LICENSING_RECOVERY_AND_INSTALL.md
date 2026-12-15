# NaimeshTally licensing investigation, recovery and new module

## Original artifact inventory (read-only)

| Artifact | Observed evidence | Limitation |
|---|---|---|
| `naimeshtallyprime.lic` | 15,928 bytes; starts `89 53 44 42 0d 0a 1a 0a` (YSDB-like proprietary signature) | Not a readable entitlement; ownership, validity, issuer and expiry unverified. Never edit it. |
| `clientlicinfo.tsf` | 568 bytes; same signature prefix | Contents and validity unknown. |
| `naimeshtallycfg.tsf` | 600,076 bytes; same signature prefix | Contents and role unknown. |
| `naimeshtally.ini` | `:6` gateway configured; `:16` LicTimeout empty; `:23` Tally Gold License Server empty; `:10–14` user TDL enabled, four add-ons referenced; `:26` data location; `:32–34` client/server and ODBC settings | Config alone proves no entitlement. Four add-on files are missing **from checkout**, not necessarily target installation. Values omitted to avoid disclosing paths/servers. |
| `naimeshtallygateway.ini` | `:2` LicServerPort set; `:3` AUTOINSTALL=0; `:4–5` service names set | Not proof of service installation or connectivity. |
| `naimeshtally.exe` | Native protected x64 GUI; strings include `License Expired`, `Invalid License`, `license activation`, `License Status`, and `Unable to connect to TallyPrime Server`; imports CRYPT32/WINTRUST/ncrypt/WININET | Strings/imports cannot establish control flow or verification mechanism. |
| `naimeshtallygatewayserver.exe` | Native protected x64 console; strings include `License server is Running`, `Invalid License`; CRYPT32/WININET imports | No gateway or entitlement service was started. |
| `naimeshSetup.exe` | Native protected x86 installer; `Unable to stop Tally License Server` string; administrator execution manifest | No installation procedure tested. |

Original files were inspected statically only. See `BINARY_SOURCE_RECOVERY_PHASE1.md` and `PHASE2_STRUCTURAL_RECONSTRUCTION.md` for PE evidence. No vendor documentation, source code, service installation record, purchase records, signed vendor entitlement verification, or matching PDB is provided. **No artifact is demonstrably damaged** from file signatures alone; no checksum baseline exists. Cannot establish which license config files once existed, how they were lost, whether the original server can be restored, or whether the existing license is valid. Original entitlement is **NOT recovered**. No original keys/server values should be reconstructed from guesses.

## Original licensing workflow: evidence vs hypothesis

| Stage | Observed | Not established |
|---|---|---|
| Startup/configuration | GUI/server binaries, gateway INI and license strings exist | Actual startup call sequence and config precedence |
| Server availability | Port/service keys and error strings exist | Server installed, running, authenticated or reachable |
| Validation/status | License-related strings, certificate/crypto imports | Algorithm, vendor authority, return values, active license |
| Expiration/renewal | `License Expired` string | Expiry computation, renewal protocol, grace period |
| Failure/restart | Connection-error and setup stop-server strings | Actual retry/shutdown/restart behavior |

A plausible workflow is config discovery → gateway contact → vendor entitlement check → status/error, but **every arrow is hypothetical**. Do not encode that hypothesis as an original protocol.

## Owner recovery checklist

1. Preserve original binaries, `.lic`/`.tsf` files and INIs; create offline backups and record SHA-256 hashes, host OS and installation/service details.
2. Retrieve vendor purchase/renewal proof, authorized account details and official entitlement/restoration instructions. Contact the original application publisher and TallyPrime vendor **separately**.
3. Request supported license migration/reactivation, installation media and missing TDL packages from authorized providers. Do not transfer or edit license files without permission.
4. On the licensed Windows machine, use vendor-supported UI/logs to verify actual entitlement and gateway service state; retain redacted diagnostic evidence. Confirm rights to reuse/replace licensing before deployment.
5. If no vendor-supported restoration exists, record entitlement as **UNKNOWN / VALIDATION REQUIRED**, not valid. A replacement NaimeshTally entitlement is independent and does not confer TallyPrime rights.

## Independent implementation and database

`Licensing/` is a .NET 10 Windows WPF class library; `Licensing.App/` is a standalone WPF administration host; `Licensing.Tests/` contains xUnit tests. This is **new source**, not reconstructed proprietary code. Install .NET 10 SDK on Windows, then run `dotnet test Licensing.Tests/NaimeshTally.Licensing.Tests.csproj` and `dotnet run --project Licensing.App/NaimeshTally.Licensing.App.csproj`. The Linux audit workspace has **no `dotnet` executable**, so build, UI and tests are **NOT EXECUTED / NOT VERIFIED** here.

The host uses `%LOCALAPPDATA%/NaimeshTally/Licensing/licenses.db`. Provision a **trusted publisher PUBLIC RSA key** as `publisher-public.pem` in that directory from an authorized publisher distribution, with restricted file ACL. The publisher alone must issue signed documents; no production private key or key generator is supplied. An entitlement document is JSON `{ "Payload": "base64 UTF-8 JSON LicenseInfo", "Signature": "base64 RSA-PSS-SHA256 signature over raw payload bytes" }`; expected issuer `naimeshtally-publisher`, audience `naimeshtally`. Missing/malformed key fails closed. Local wall-clock expiry checks are not a trusted time authority: production needs publisher policy for clock rollback, revocation, offline grace and renewal. **No remote entitlement API or activation service is implemented**, because none has been supplied or authorized.

`LicenseRepository` applies a transactional SQLite schema migration; seven requested tables are created. Only the independently signed NaimeshTally document is persisted, encrypted with Windows DPAPI `CurrentUser`. Audit records contain outcomes and actor IDs but no document, keys or server secrets. DB file ACL, backups, retention and migrations beyond v1 are operational responsibilities. An encrypted backup is portable only within the same Windows user profile; restoring on a different user/machine requires a new signed entitlement. Configuration table must never be used for third-party secrets.

The standalone host defaults to **NOT CONFIGURED**. Set `NAIMESHTALLY_DEVELOPMENT_MODE=1` explicitly to start in **DEVELOPMENT MODE** when no signed document exists; it never reports `VALID` in that case. Independent diagnostics and recovery remain available. Its import and backup/restore commands demand an elevated Windows administrator. Embedding apps must supply their own authenticated `IAdminAuthorization` and protect DB/public key files against user tampering. The sample host's elevation gate does not substitute for a multi-user enterprise authorization model. An untrusted local clock or swapped publisher key can undermine validation if the host is not protected; pin and deploy the public key through a trusted installer.

TallyPrime availability is a **filesystem candidate check only**; connection and entitlement always report `UNKNOWN`. Diagnostics TCP reachability likewise never reports entitlement. The module does not touch original license files, call protected binaries, impersonate vendor APIs, or produce fabricated activation responses. To implement a real TallyPrime status, integrate only with a vendor-documented authorized API and independently verify the returned state.

## Verification matrix / remaining work

| Scenario | Automated coverage | Remaining verification |
|---|---|---|
| Fresh install / no config / development mode / TallyPrime absent | Unit tests written | Run on Windows; confirm UI and DPAPI behavior |
| Signed authorized validation / expired entitlement / bad signature / admin denial | RSA-generated *test-only* fixture tests written; no production key | Run tests, integrate real publisher-issued key and documents |
| Invalid config, server unavailable/network interruption | Static validation and bounded TCP diagnostics implemented | Test DNS, network and vendor protocols in controlled environment |
| SQLite migration/recovery, encrypted backup/restore | Schema and DPAPI implementation present | Add Windows integration tests including corruption, concurrency, ACLs and backup lifecycle |
| Original license restoration and TallyPrime entitlement | Not implementable from supplied evidence | Vendor documentation and verified entitlement required |

**No claim of a working production license or completed original-license recovery is made.** This is an independent source implementation pending Windows build/test, publisher-issued entitlement and security review.

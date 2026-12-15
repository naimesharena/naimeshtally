# NAIMESHTALLY — Binary source recovery, phase 1

**Method and scope (2026-12-15).** Static, read-only inspection of the three named executables with PE-header parsing, `objdump`, bounded string searches, and configuration review. No binary was executed; no protection, license component, or encryption was bypassed. Original executable files were not modified. Initial metadata reads were performed against originals; subsequently byte-identical SHA-256-verified working copies were created under `/tmp` for any further analysis. No disassembly or modification was performed on the originals. This report is an analysis artifact, **not recovered source**. PE metadata is evidence of what is present on disk, not of runtime behavior.

## 1. Executable identification and compiler report

| File | PE / architecture / subsystem | Entry VA | Linker fingerprint | Version evidence | Protection/debug evidence |
|---|---|---|---|---|---|
| `naimeshtally.exe` | PE32+ x86-64; Windows GUI | `0x142fdb60f` | PE Optional Header linker **14.35** (Microsoft linker-compatible; exact compiler unproved) | VS_FIXEDFILEINFO candidate file/product **1.1.7.2** in resource region; not necessarily TallyPrime marketing version | `.vmp0`/`.vmp1` sections; COFF symbol pointer/count zero; PE Debug Directory zero; RSDS and basename `tally.pdb` found elsewhere in file, **not** evidence of an available PDB |
| `naimeshSetup.exe` | PE32 x86; Windows GUI | `0x008dbe6c` | Linker **14.35** | VS_FIXEDFILEINFO candidate **1.1.7.2** | `.vmp0`/`.vmp1`; COFF symbols zero; Debug Directory zero; embedded RSDS / `setup.pdb` string; PDB not supplied |
| `naimeshtallygatewayserver.exe` | PE32+ x86-64; Windows console | `0x1405dafa7` | Linker **14.35** | VS_FIXEDFILEINFO candidate **1.1.7.2** | `.vmp0`/`.vmp1`; COFF symbols zero; Debug Directory zero; embedded RSDS / `tallygatewayserver.pdb` string; PDB not supplied |

PE timestamps (not reliable build-provenance proof): gateway 2026-10-01 10:49:13 UTC, main 10:51:27 UTC, installer 11:05:33 UTC. All have nonzero resource and certificate directory entries; these do **not** verify signing or establish recoverability of resource contents. All have CLR Runtime Header directory RVA/size **zero**: **native PE, not conventional .NET managed assemblies**. The `.vmp*` names are a **strong fingerprint of VMProtect-style protection/virtualization**, not proof of exactly which regions were transformed, which version was used, or whether deprotection is possible. No bypass is proposed. Zero-sized raw `.text` and predominantly `.vmp1` raw code/storage strongly reduce reliability of ordinary static disassembly of the files as shipped. PE `HAS_DEBUG` flags reported by `objdump` do not override the explicitly empty PE Debug Directory or provide symbols.

**Caveat on version:** the four 16-bit parts were decoded from a VS_FIXEDFILEINFO signature (`bd 04 ef fe`) in each file's resource area. Full resource-tree validation and signature verification were not performed. Treat as a resource-derived candidate, not a verified product release identifier.

## 2. Source recovery feasibility (per executable)

| Binary | Original names/symbols | Native decompilation/pseudocode | Embedded resources | Source references | Feasibility |
|---|---|---|---|---|---|
| Main | 151 export table slots/names: **147 readable `FT_*`**, 2 `TT_*`, `ConfirmPluginSource`, and one invalid/unreadable name entry. These appear predominantly to be FreeType-related library exports, **not a map of application functions**. No COFF symbol table or supplied PDB. | Some unprotected machine-code ranges might yield assembly/pseudocode, but meaningful application reconstruction from this protected on-disk image is **not demonstrated**. No validated application-function pseudocode was produced. | `.rsrc` exists; version data candidate found. Individual dialogs/icons not enumerated. | RSDS/PDB basename exists in bytes, with no usable debug directory/PDB. No verified source file list. | **Low** for original source structure; **moderate** for metadata, strings, imports, and public exports. |
| Installer | Export header reports one entry but its name is malformed/unreadable; **no reliable named export**. No COFF symbols/PDB. | Protected image; no validated installer routine pseudocode. | `.rsrc` exists; version data candidate. | `setup.pdb` basename, no usable debug directory/PDB. | **Low** for original source; **moderate** for package metadata. |
| Gateway | Export header reports one entry with malformed/unreadable name; **no reliable named export**. No COFF symbols/PDB. | Protected image; no validated gateway routine pseudocode. | `.rsrc` exists; version data candidate. | `tallygatewayserver.pdb` basename, no usable debug directory/PDB. | **Low** for original source; **moderate** for service/network clues. |

`naimeshtally.exe` has an x64 exception/unwind directory of 863,616 bytes (at most 71,968 12-byte `RUNTIME_FUNCTION` slots if the entire directory is a conventional array); gateway has 128,172 bytes (at most 10,681 such slots). These are **not verified counts of distinct original functions**: protection, padding, fragments, and thunks may intervene. Installer is x86 and has no PE exception-directory function table. Decompilation of native binaries normally produces *inferred* control flow and types, not original comments, file hierarchy, variable names, or exact classes. Here even that is constrained by the observed protection layout.

## 3. Dependency inventory and map

Direct PE import-table DLL names (deduplicated; imports indicate linkage, not confirmed use of every feature):

- **Main:** `ADVAPI32.dll`, `COMDLG32.dll`, `CRYPT32.dll`, `GDI32.dll`, `IPHLPAPI.DLL`, `KERNEL32.dll`, `MPR.dll`, `MSIMG32.dll`, `MSWSOCK.dll`, `NETAPI32.dll`, `ODBC32.dll`, `OLEAUT32.dll`, `SHELL32.dll`, `SHLWAPI.dll`, `USER32.dll`, `VERSION.dll`, `WININET.dll`, `WINSPOOL.DRV`, `WINTRUST.dll`, `WS2_32.dll`, `gdiplus.dll`, `ncrypt.dll`, `ole32.dll`.
- **Installer:** `ADVAPI32.dll`, `COMCTL32.dll`, `CRYPT32.dll`, `GDI32.dll`, `IPHLPAPI.DLL`, `KERNEL32.dll`, `MPR.dll`, `NETAPI32.dll`, `OLEAUT32.dll`, `SHELL32.dll`, `SHLWAPI.dll`, `USER32.dll`, `WININET.dll`, `WS2_32.dll`, `ole32.dll`.
- **Gateway:** `ADVAPI32.dll`, `CRYPT32.dll`, `IPHLPAPI.DLL`, `KERNEL32.dll`, `MPR.dll`, `NETAPI32.dll`, `OLEAUT32.dll`, `SHELL32.dll`, `SHLWAPI.dll`, `USER32.dll`, `VERSION.dll`, `WININET.dll`, `WS2_32.dll`, `ole32.dll`.

Observed import-name examples: `LoadLibraryA` in all three means additional dynamic loads **may** occur; exact runtime module list cannot be inferred from static import tables. Main additionally has `GetFileVersionInfoA`, `RegSetValueExW`, and `InternetWriteFile` imports. DLL imports provide low-level context only: `ODBC32.dll` is **not** proof of successful SQL access, and `WININET.dll` is **not** an API endpoint list. Binary strings mention zlib, ZipArchive and TallyPrime; main exports include FreeType-style `FT_*`/`TT_*` names. These are library fingerprints, not verified standalone DLL requirements or exact source versions.

Evidence-linked relationships: `naimeshSetup.exe` **likely installs** product components (filename and installer-oriented strings; actual installer actions unknown); `naimeshtally.exe` is the GUI application; `naimeshtallygatewayserver.exe` is a console gateway/service candidate, with settings in `naimeshtallygateway.ini:2–5`. `naimeshtally.ini:6` configures a gateway, `:10–14` lists four TDL add-ons (not in checkout), `:26` configures a data location, and `:34` enables an ODBC server. Whether any particular executable communicates with another, or which protocol is used, was **not verified**. Native Windows x86/x64 runtime and installed system libraries are required; precise OS minimum, redistributables, registered ODBC drivers, and external dynamic loads remain unknown.

## 4. Function inventory and actual decompilation results

**Original named application exports:** main: `ConfirmPluginSource` (export-table name only; semantics not established). Main's `FT_*` and `TT_*` exports are library-style names (e.g., `FT_Init_FreeType`, `TT_New_Context`, `TT_RunIns` if individually present); do not mistake them for a complete app API. Installer/gateway: **none reliably named** in the parsed export tables. Entry addresses in table above are **PE entry points**, not identified business-function names. The export directories for installer/gateway yielded unreadable name bytes; this may reflect layout/protection or parser limitations and is not a basis for invented names.

**Imported function inventory (representative, not exhaustive):** `LoadLibraryA` (all), `GetFileVersionInfoA`, `RegSetValueExW`, `InternetWriteFile` (main). These are **Windows API names**, not recovered internal functions.

**Unidentified:** named configuration, database, network, UI, error-handling, and main-loop functions; class layouts; source-to-address mapping. Strings about TDL errors, ODBC, and TallyPrime were observed but cannot reliably be assigned to specific functions. No safe, well-supported function body was recovered. **Pseudocode delivered: none**; fabricating it from strings/imports would misrepresent source recovery. No class structures were reconstructed.

## 5. Reconstructed project specification — evidence versus inference

```text
[Observed packaged executables]
naimeshSetup.exe                 x86 native GUI installer candidate
naimeshtally.exe                 x64 native GUI application
naimeshtallygatewayserver.exe    x64 native console gateway candidate
        |                                   |
        | [inferred installation relation]  | [configured gateway relation only]
        +------------------------------- naimeshtally.ini / naimeshtallygateway.ini
                                             |
                               [configured] TDL entries, data path, ODBC setting
```

**Probable conceptual modules, all inferred rather than recovered original names:** installation; Windows GUI; TallyPrime/TDL integration; gateway/service; ODBC/data access; network communications; configuration; embedded font/rendering libraries. The diagram is a hypothesis from PE metadata and INI settings, **not** a recovered class/module tree or call graph. No original source file path, build target tree, or business-function pseudocode can presently be asserted.

## 6. Missing information and next steps

1. Request the original source tree, build project, matching PDBs (`tally.pdb`, `setup.pdb`, `tallygatewayserver.pdb`), third-party notices, and developer documentation from the authorized publisher. A PDB basename within file bytes is not the PDB itself.
2. With owner authorization, make hash-verified working copies and inspect PE resource trees and VERSIONINFO, import/export ordinals, certificates, and RSDS locations using a mature PE parser. Verify signatures on a suitable Windows host **without running** the binaries; avoid interpreting unrelated raw byte patterns as structured debug data.
3. Check whether independently supplied **unprotected** build artifacts or matching source/PDBs exist. Analyze only ordinary accessible code; do not remove, unpack, or defeat VMProtect, DRM, licensing, or encryption.
4. If permitted, produce static, bounded disassembly and cross-references for verified unprotected code ranges; label every inferred function and type as inferred and retain RVA/byte evidence. A decompiler is for native x86/x64 here, **not** ILSpy/.NET decompilation.
5. Inventory resources and distribution dependencies in a controlled offline analysis environment. Confirm any vendor redistribution terms before sharing extracted resources or pseudocode.

**Bottom line:** phase 1 recovers PE architecture, import/export metadata, probable toolchain family, resource-derived version candidates, and configuration relationships. **It does not recover the original application source structure or reliable application-function pseudocode.** The absence of supplied symbols/source and the `.vmp*`/zero-raw-`.text` layout are the principal technical limits.

# Rollback

The companion is additive. Rolling it back means stopping its processes and
removing its data directory; the original NaimeshTally installation is not
touched because no original file was modified.

## 1. Stop the companion

* Dashboard: close the window or press Ctrl+C in its console.
* Programmatic start: stop the owning process.
* Confirm nothing is listening:

  ```powershell
  Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 8765
  ```

## 2. Preserve evidence (optional)

```powershell
ntda --config "C:\DevData\NaimeshTallyDevAdmin\config.json" audit export ^
  --output "C:\DevData\audit-backup.json"
ntda --config "C:\DevData\NaimeshTallyDevAdmin\config.json" backup create ^
  --source "C:\DevData\NaimeshTallyDevAdmin\config.json" --label pre-rollback
```

## 3. Remove the companion

```powershell
Remove-Item -Recurse -Force "C:\DevData\NaimeshTallyDevAdmin"
```

If the package was installed per-user, uninstall it:

```powershell
python -m pip uninstall naimeshtally_devadmin
```

## 4. Confirm the original environment

* The original executables, `.ini`, `.lic`, and `.tsf` files were never written
  by the companion; their hashes are unchanged.
* The gateway and TallyPrime processes are unaffected.
* If a gateway probe was configured, re-open the original application and
  confirm its normal behaviour.

## 5. Restoring a mistaken setting change

Settings live only in the companion database. Re-run `init` with `--force` to
recreate a clean configuration, then create users again. No original setting is
involved.

## Database rollback

`devadmin.db` is a SQLite file. A backup can be copied aside before an upgrade:

```powershell
Copy-Item "C:\DevData\NaimeshTallyDevAdmin\devadmin.db" "C:\DevData\devadmin.db.bak"
```

To revert, stop the companion, replace `devadmin.db` with the copy, and restart.
The audit hash chain will report a break if the database is edited by hand;
that is expected and is itself an audit signal.

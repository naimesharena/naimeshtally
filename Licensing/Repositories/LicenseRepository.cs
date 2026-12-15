using System.Security.Cryptography;
using System.Text;
using Microsoft.Data.Sqlite;
using NaimeshTally.Licensing.Interfaces;
using NaimeshTally.Licensing.Models;
namespace NaimeshTally.Licensing.Repositories;
public sealed class LicenseRepository(string databasePath) : ILicenseRepository
{
    private SqliteConnection Open() { var c = new SqliteConnection(new SqliteConnectionStringBuilder { DataSource = databasePath, Mode = SqliteOpenMode.ReadWriteCreate }.ToString()); c.Open(); return c; }
    public async Task InitializeAsync(CancellationToken ct = default)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(databasePath))!);
        using var c = Open();
        using var pragma = c.CreateCommand(); pragma.CommandText = "PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL;"; await pragma.ExecuteNonQueryAsync(ct);
        using var migration = c.CreateCommand(); migration.CommandText = "CREATE TABLE IF NOT EXISTS SchemaMigrations (Version INTEGER PRIMARY KEY);"; await migration.ExecuteNonQueryAsync(ct);
        using var transaction = c.BeginTransaction();
        using var check = c.CreateCommand(); check.Transaction = transaction; check.CommandText = "SELECT count(*) FROM SchemaMigrations WHERE Version=1";
        if (Convert.ToInt64(await check.ExecuteScalarAsync(ct)) == 0)
        {
            // Embedded migration is kept in sync with Database/001_initial.sql for deployment independent of current directory.
            using var schema = c.CreateCommand(); schema.Transaction = transaction; schema.CommandText = Schema; await schema.ExecuteNonQueryAsync(ct);
            using var record = c.CreateCommand(); record.Transaction = transaction; record.CommandText = "INSERT INTO SchemaMigrations(Version) VALUES(1)"; await record.ExecuteNonQueryAsync(ct);
        }
        transaction.Commit();
    }
    private const string Schema = """
CREATE TABLE IF NOT EXISTS ApplicationLicenses (Id INTEGER PRIMARY KEY CHECK(Id=1), EncryptedDocument BLOB NOT NULL, UpdatedUtc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS LicenseEvents (Id INTEGER PRIMARY KEY AUTOINCREMENT, OccurredUtc TEXT NOT NULL, Category TEXT NOT NULL, Outcome TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS LicenseConfiguration (Name TEXT PRIMARY KEY, Value TEXT NOT NULL CHECK(length(Value)<=2048));
CREATE TABLE IF NOT EXISTS LicenseValidationHistory (Id INTEGER PRIMARY KEY AUTOINCREMENT, OccurredUtc TEXT NOT NULL, Status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS LicenseRecoveryHistory (Id INTEGER PRIMARY KEY AUTOINCREMENT, OccurredUtc TEXT NOT NULL, Outcome TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS IntegrationEntitlements (Name TEXT PRIMARY KEY, Status TEXT NOT NULL DEFAULT 'UNKNOWN', CheckedUtc TEXT);
CREATE TABLE IF NOT EXISTS LicenseAuditLogs (Id INTEGER PRIMARY KEY AUTOINCREMENT, OccurredUtc TEXT NOT NULL, Actor TEXT NOT NULL, Action TEXT NOT NULL, Outcome TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS IX_LicenseEvents_Time ON LicenseEvents(OccurredUtc DESC);
CREATE INDEX IF NOT EXISTS IX_LicenseAuditLogs_Time ON LicenseAuditLogs(OccurredUtc DESC);
""";
    public async Task<string?> ReadProtectedLicenseAsync(CancellationToken ct = default)
    {
        using var c = Open(); using var cmd = c.CreateCommand(); cmd.CommandText = "SELECT EncryptedDocument FROM ApplicationLicenses WHERE Id=1";
        var bytes = await cmd.ExecuteScalarAsync(ct) as byte[];
        return bytes is null ? null : Encoding.UTF8.GetString(ProtectedData.Unprotect(bytes, null, DataProtectionScope.CurrentUser));
    }
    public async Task StoreProtectedLicenseAsync(string document, string actor, CancellationToken ct = default)
    {
        if (document.Length > 32_768) throw new ArgumentException("Document too large.");
        byte[] protectedBytes = ProtectedData.Protect(Encoding.UTF8.GetBytes(document), null, DataProtectionScope.CurrentUser);
        using var c = Open(); using var tx = c.BeginTransaction();
        using var cmd = c.CreateCommand(); cmd.Transaction = tx;
        cmd.CommandText = "INSERT INTO ApplicationLicenses(Id,EncryptedDocument,UpdatedUtc) VALUES(1,$blob,$utc) ON CONFLICT(Id) DO UPDATE SET EncryptedDocument=$blob,UpdatedUtc=$utc";
        cmd.Parameters.AddWithValue("$blob", protectedBytes); cmd.Parameters.AddWithValue("$utc", DateTimeOffset.UtcNow.ToString("O")); await cmd.ExecuteNonQueryAsync(ct);
        using var audit = c.CreateCommand(); audit.Transaction = tx;
        audit.CommandText = "INSERT INTO LicenseAuditLogs(OccurredUtc,Actor,Action,Outcome) VALUES($utc,$actor,'import','stored')";
        audit.Parameters.AddWithValue("$utc", DateTimeOffset.UtcNow.ToString("O")); audit.Parameters.AddWithValue("$actor", actor); await audit.ExecuteNonQueryAsync(ct);
        tx.Commit();
    }
    public async Task RecordAsync(string category, string outcome, string actor, CancellationToken ct = default)
    {
        using var c = Open(); using var tx = c.BeginTransaction(); string utc = DateTimeOffset.UtcNow.ToString("O");
        using var cmd = c.CreateCommand(); cmd.Transaction = tx;
        cmd.CommandText = "INSERT INTO LicenseEvents(OccurredUtc,Category,Outcome) VALUES($utc,$cat,$out); INSERT INTO LicenseAuditLogs(OccurredUtc,Actor,Action,Outcome) VALUES($utc,$actor,$cat,$out);";
        cmd.Parameters.AddWithValue("$utc", utc); cmd.Parameters.AddWithValue("$cat", category); cmd.Parameters.AddWithValue("$out", outcome); cmd.Parameters.AddWithValue("$actor", actor); await cmd.ExecuteNonQueryAsync(ct);
        if (category == "validation") { using var h = c.CreateCommand(); h.Transaction = tx;
            h.CommandText = "INSERT INTO LicenseValidationHistory(OccurredUtc,Status) VALUES($utc,$out)";
            h.Parameters.AddWithValue("$utc", utc); h.Parameters.AddWithValue("$out", outcome); await h.ExecuteNonQueryAsync(ct); }
        if (category is "restore" or "backup") { using var h = c.CreateCommand(); h.Transaction = tx;
            h.CommandText = "INSERT INTO LicenseRecoveryHistory(OccurredUtc,Outcome) VALUES($utc,$out)";
            h.Parameters.AddWithValue("$utc", utc); h.Parameters.AddWithValue("$out", outcome); await h.ExecuteNonQueryAsync(ct); }
        tx.Commit();
    }
    public async Task<DateTimeOffset?> LastSuccessAsync(CancellationToken ct = default)
    {
        using var c = Open(); using var cmd = c.CreateCommand(); cmd.CommandText = "SELECT max(OccurredUtc) FROM LicenseValidationHistory WHERE Status='Valid'";
        var text = await cmd.ExecuteScalarAsync(ct) as string;
        return DateTimeOffset.TryParse(text, out var value) ? value : null;
    }
    public async Task<IReadOnlyList<LicenseEvent>> RecentEventsAsync(CancellationToken ct = default)
    {
        using var c = Open(); using var cmd = c.CreateCommand(); cmd.CommandText = "SELECT OccurredUtc,Category,Outcome FROM LicenseEvents ORDER BY Id DESC LIMIT 100";
        using var reader = await cmd.ExecuteReaderAsync(ct); var result = new List<LicenseEvent>();
        while (await reader.ReadAsync(ct)) result.Add(new(DateTimeOffset.Parse(reader.GetString(0)), reader.GetString(1), reader.GetString(2)));
        return result;
    }
}

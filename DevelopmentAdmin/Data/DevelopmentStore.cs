using Microsoft.Data.Sqlite;
using NaimeshTally.DevelopmentAdmin.Security;
namespace NaimeshTally.DevelopmentAdmin.Data;
public sealed record Activity(DateTimeOffset At, string ActorSid, string Action, string Outcome);
public sealed class DevelopmentStore(IDevelopmentEnvironment environment, DevelopmentAuthorization auth)
{
    private string DbPath { get { auth.DemandAdmin(); return Path.Combine(environment.DataDirectory, "development-admin.db"); } }
    private SqliteConnection Open()
    {
        var c = new SqliteConnection(new SqliteConnectionStringBuilder { DataSource = DbPath, Mode = SqliteOpenMode.ReadWriteCreate }.ToString());
        c.Open(); return c;
    }
    public void Initialize()
    {
        auth.DemandAdmin(); Directory.CreateDirectory(environment.DataDirectory);
        using var c = Open(); using var cmd = c.CreateCommand();
        cmd.CommandText = "PRAGMA busy_timeout=5000; PRAGMA journal_mode=DELETE; CREATE TABLE IF NOT EXISTS SchemaMigrations(Version INTEGER PRIMARY KEY);"; cmd.ExecuteNonQuery();
        using var tx = c.BeginTransaction();
        using var check = c.CreateCommand(); check.Transaction = tx; check.CommandText = "SELECT count(*) FROM SchemaMigrations WHERE Version=1";
        if (Convert.ToInt64(check.ExecuteScalar()) == 0)
        {
            using var migration = c.CreateCommand(); migration.Transaction = tx; migration.CommandText = """
CREATE TABLE DevelopmentSettings(Key TEXT PRIMARY KEY CHECK(length(Key)<=80), Value TEXT NOT NULL CHECK(length(Value)<=2048));
CREATE TABLE AdminActivity(Id INTEGER PRIMARY KEY AUTOINCREMENT, AtUtc TEXT NOT NULL, ActorSid TEXT NOT NULL, Action TEXT NOT NULL, Outcome TEXT NOT NULL);
CREATE INDEX IX_AdminActivity_At ON AdminActivity(AtUtc DESC);
INSERT INTO SchemaMigrations(Version) VALUES(1);
"""; migration.ExecuteNonQuery();
        }
        tx.Commit();
    }
    public void Record(string action, string outcome)
    {
        auth.DemandAdmin(); using var c = Open(); using var cmd = c.CreateCommand();
        cmd.CommandText = "INSERT INTO AdminActivity(AtUtc,ActorSid,Action,Outcome) VALUES($at,$sid,$action,$outcome)";
        cmd.Parameters.AddWithValue("$at", DateTimeOffset.UtcNow.ToString("O")); cmd.Parameters.AddWithValue("$sid", auth.Actor);
        cmd.Parameters.AddWithValue("$action", action); cmd.Parameters.AddWithValue("$outcome", outcome); cmd.ExecuteNonQuery();
    }
    public IReadOnlyList<Activity> Recent()
    {
        auth.DemandAdmin(); using var c = Open(); using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT AtUtc,ActorSid,Action,Outcome FROM AdminActivity ORDER BY Id DESC LIMIT 100";
        using var reader = cmd.ExecuteReader(); var rows = new List<Activity>();
        while (reader.Read()) rows.Add(new(DateTimeOffset.Parse(reader.GetString(0)), reader.GetString(1), reader.GetString(2), reader.GetString(3)));
        return rows;
    }
    public string? GetSetting(string key)
    {
        auth.DemandAdmin(); ValidateKey(key); using var c = Open(); using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT Value FROM DevelopmentSettings WHERE Key=$key"; cmd.Parameters.AddWithValue("$key", key);
        return cmd.ExecuteScalar() as string;
    }
    public void SetSetting(string key, string value)
    {
        auth.DemandAdmin(); ValidateKey(key);
        if (value.Length > 2048 || value.Any(char.IsControl)) throw new ArgumentException("Invalid setting value.");
        // Restrict arbitrary settings: never use this table for secrets, permissions or production config.
        if (key is not ("diagnosticNote" or "testDataLabel")) throw new UnauthorizedAccessException("Setting not approved.");
        using var c = Open(); using var tx = c.BeginTransaction(); using var cmd = c.CreateCommand(); cmd.Transaction = tx;
        cmd.CommandText = "INSERT INTO DevelopmentSettings(Key,Value) VALUES($key,$value) ON CONFLICT(Key) DO UPDATE SET Value=$value";
        cmd.Parameters.AddWithValue("$key", key); cmd.Parameters.AddWithValue("$value", value); cmd.ExecuteNonQuery();
        using var audit = c.CreateCommand(); audit.Transaction = tx;
        audit.CommandText = "INSERT INTO AdminActivity(AtUtc,ActorSid,Action,Outcome) VALUES($at,$sid,'setting:update','success')";
        audit.Parameters.AddWithValue("$at", DateTimeOffset.UtcNow.ToString("O")); audit.Parameters.AddWithValue("$sid", auth.Actor);
        audit.ExecuteNonQuery(); tx.Commit();
    }
    public string Integrity()
    {
        auth.DemandAdmin(); using var c = Open(); using var cmd = c.CreateCommand(); cmd.CommandText = "PRAGMA quick_check";
        return (string?)cmd.ExecuteScalar() ?? "unknown";
    }
    public void TestBackupRestore(string destination)
    {
        auth.DemandAdmin();
        var full = Path.GetFullPath(destination);
        var dataRoot = Path.GetFullPath(environment.DataDirectory).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        if (!full.StartsWith(dataRoot, StringComparison.OrdinalIgnoreCase) || !full.EndsWith(".test-backup.db", StringComparison.OrdinalIgnoreCase))
            throw new UnauthorizedAccessException("Backup test must stay in isolated data directory.");
        if (File.Exists(full)) throw new IOException("Refusing to overwrite backup.");
        using var source = Open(); using var backup = new SqliteConnection(new SqliteConnectionStringBuilder { DataSource = full, Mode = SqliteOpenMode.ReadWriteCreate }.ToString());
        backup.Open(); source.BackupDatabase(backup); backup.Close();
        // Verify by opening a COPY; never restore over active or production DB.
        using var restored = new SqliteConnection(new SqliteConnectionStringBuilder { DataSource = full, Mode = SqliteOpenMode.ReadOnly }.ToString());
        restored.Open(); using var cmd = restored.CreateCommand(); cmd.CommandText = "PRAGMA quick_check";
        if ((string?)cmd.ExecuteScalar() != "ok") throw new InvalidDataException("Backup validation failed.");
        Record("backup:test", "verified");
    }
    private static void ValidateKey(string key)
    { if (string.IsNullOrWhiteSpace(key) || key.Length > 80 || key.Any(c => !(char.IsAsciiLetterOrDigit(c) || c is '_' or '-'))) throw new ArgumentException("Invalid key."); }
}

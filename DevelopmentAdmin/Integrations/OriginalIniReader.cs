using System.Text;
namespace NaimeshTally.DevelopmentAdmin.Integrations;
/// <summary>Bounded read-only INI inspection. Does not return raw values to UI except safe booleans/port classification.</summary>
public sealed class OriginalIniReader
{
    public OriginalConfig Read(string directory)
    {
        var warnings = new List<string>();
        var main = Parse(Path.Combine(directory, "naimeshtally.ini"), warnings);
        var gateway = Parse(Path.Combine(directory, "naimeshtallygateway.ini"), warnings);
        var tdls = main.TryGetValue("TDL", out var refs) ? refs.Split('\n', StringSplitOptions.RemoveEmptyEntries) : [];
        int? port = null;
        if (gateway.TryGetValue("LicServerPort", out var setting))
        {
            if (int.TryParse(setting, out var value) && value is >= 1 and <= 65535) port = value;
            else warnings.Add("Gateway license-server port is invalid; no network check will be made.");
        }
        return new(main, gateway, tdls, port, warnings);
    }
    private static Dictionary<string, string> Parse(string path, List<string> warnings)
    {
        var values = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        try
        {
            if (!File.Exists(path)) { warnings.Add($"{Path.GetFileName(path)} missing."); return values; }
            var info = new FileInfo(path);
            if ((info.Attributes & FileAttributes.ReparsePoint) != 0 || info.Length > 64 * 1024)
            { warnings.Add($"{info.Name} is a reparse point or exceeds read limit."); return values; }
            using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
            using var reader = new StreamReader(stream, Encoding.UTF8, detectEncodingFromByteOrderMarks: true);
            int lines = 0;
            while (reader.ReadLine() is { } line)
            {
                if (++lines > 2048 || line.Length > 4096) { warnings.Add($"{info.Name} exceeds parsing limit."); break; }
                var trimmed = line.Trim();
                if (trimmed.Length == 0 || trimmed.StartsWith(';') || trimmed.StartsWith('#') || trimmed.StartsWith('[')) continue;
                int equal = trimmed.IndexOf('='); if (equal < 1) continue;
                var key = trimmed[..equal].Trim(); var value = trimmed[(equal + 1)..].Trim();
                if (key.Equals("TDL", StringComparison.OrdinalIgnoreCase))
                    values[key] = values.TryGetValue(key, out var existing) ? existing + "\n" + value : value;
                else values[key] = value;
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException)
        { warnings.Add($"Cannot read {Path.GetFileName(path)} ({e.GetType().Name})."); }
        return values;
    }
}

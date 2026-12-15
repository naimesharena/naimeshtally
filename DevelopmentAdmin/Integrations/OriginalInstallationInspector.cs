using System.Diagnostics;
namespace NaimeshTally.DevelopmentAdmin.Integrations;
public interface IOriginalProcesses
{
    // null means permission/inspection failure, not stopped.
    bool? IsRunning(string executableName, string expectedDirectory);
}
public sealed class WindowsOriginalProcesses : IOriginalProcesses
{
    public bool? IsRunning(string executableName, string expectedDirectory)
    {
        try
        {
            using var current = Process.GetCurrentProcess();
            foreach (var process in Process.GetProcessesByName(Path.GetFileNameWithoutExtension(executableName)))
            {
                using (process)
                {
                    try
                    {
                        var path = process.MainModule?.FileName;
                        if (path is not null && Path.GetFullPath(path).Equals(
                            Path.GetFullPath(Path.Combine(expectedDirectory, executableName)), StringComparison.OrdinalIgnoreCase)) return true;
                    }
                    catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException or UnauthorizedAccessException)
                    { return null; }
                }
            }
            return false;
        }
        catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException or UnauthorizedAccessException)
        { return null; }
    }
}
public sealed class OriginalInstallationInspector(OriginalIniReader ini, IOriginalProcesses processes)
{
    private static readonly string[] OriginalNames = ["naimeshtally.exe", "naimeshSetup.exe", "naimeshtallygatewayserver.exe",
        "naimeshtally.ini", "naimeshtallygateway.ini", "clientlicinfo.tsf", "naimeshtallycfg.tsf", "naimeshtallyprime.lic", "naimeshtallywin.dat"];
    public IntegrationSnapshot Inspect(string directory)
    {
        var warnings = new List<string>();
        var blank = new IntegrationStatus("Original NaimeshTally", IntegrationState.Unavailable, "No approved installation folder selected.");
        var notChecked = new IntegrationStatus("Gateway socket", IntegrationState.NotVerified, "No TCP request performed. Requires explicit local test approval.");
        if (string.IsNullOrWhiteSpace(directory)) return Empty(blank, notChecked, warnings);
        string full;
        try { full = Path.GetFullPath(directory); }
        catch (Exception e) when (e is ArgumentException or NotSupportedException or PathTooLongException)
        { warnings.Add("Invalid installation folder."); return Empty(blank, notChecked, warnings); }
        if (!Directory.Exists(full)) { warnings.Add("Installation folder is unavailable."); return Empty(blank, notChecked, warnings); }
        try
        {
            if ((new DirectoryInfo(full).Attributes & FileAttributes.ReparsePoint) != 0)
            { warnings.Add("Reparse-point installation folder refused."); return Empty(blank, notChecked, warnings); }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        { warnings.Add("Installation folder inaccessible."); return Empty(blank, notChecked, warnings); }
        bool Exists(string name)
        {
            try
            {
                var p = Path.Combine(full, name);
                if (!File.Exists(p)) return false;
                return (File.GetAttributes(p) & FileAttributes.ReparsePoint) == 0;
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { warnings.Add($"Cannot inspect {name}."); return false; }
        }
        foreach (var name in OriginalNames) if (!Exists(name)) warnings.Add($"{name}: absent or inaccessible in selected folder.");
        var cfg = ini.Read(full); warnings.AddRange(cfg.Warnings);
        IntegrationStatus ProcessStatus(string filename, string label)
        {
            if (!Exists(filename)) return new(label, IntegrationState.Unavailable, "Executable not found in selected folder.");
            var running = processes.IsRunning(filename, full);
            return running switch
            {
                true => new(label, IntegrationState.Running, "Matching Windows process path observed; application health not verified."),
                false => new(label, IntegrationState.Stopped, "No matching Windows process observed at inspection time."),
                null => new(label, IntegrationState.NotVerified, "Process path inspection unavailable; not assumed stopped.")
            };
        }
        var tdls = new List<TdlStatus>();
        foreach (var reference in cfg.TdlPaths)
        {
            var name = Path.GetFileName(reference.Replace('\\', '/'));
            if (string.IsNullOrWhiteSpace(name)) { warnings.Add("Invalid TDL reference."); continue; }
            // Absolute references may point outside installation; do not inspect arbitrary external paths.
            if (Path.IsPathRooted(reference) || reference.Contains(':') || reference.Contains("..", StringComparison.Ordinal))
            { tdls.Add(new(name, IntegrationState.NotVerified, "External/unsafe reference; presence not checked.")); continue; }
            string candidate;
            try { candidate = Path.GetFullPath(Path.Combine(full, reference.Replace('\\', Path.DirectorySeparatorChar))); }
            catch (Exception e) when (e is ArgumentException or NotSupportedException or PathTooLongException)
            { tdls.Add(new(name, IntegrationState.NotVerified, "Invalid reference; presence not checked.")); continue; }
            if (!candidate.StartsWith(full.TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            { tdls.Add(new(name, IntegrationState.NotVerified, "Reference leaves installation folder.")); continue; }
            bool present;
            try { present = File.Exists(candidate) && (File.GetAttributes(candidate) & FileAttributes.ReparsePoint) == 0; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { present = false; warnings.Add($"Cannot inspect configured TDL {name}."); }
            tdls.Add(new(name, present ? IntegrationState.Detected : IntegrationState.Unavailable,
                present ? "File present; TDL loading and license NOT VERIFIED." : "File absent or inaccessible in selected installation."));
        }
        var tdlState = tdls.Count == 0 ? IntegrationState.NotConfigured : tdls.All(x => x.State == IntegrationState.Detected)
            ? IntegrationState.Detected : IntegrationState.NotVerified;
        var summary = new List<string>
        {
            $"Main INI: {(Exists("naimeshtally.ini") ? "DETECTED" : "UNAVAILABLE")}",
            $"Gateway INI: {(Exists("naimeshtallygateway.ini") ? "DETECTED" : "UNAVAILABLE")}",
            $"Gateway port: {(cfg.GatewayPort.HasValue ? "CONFIGURED (value withheld from dashboard)" : "NOT CONFIGURED / invalid")}",
            $"User TDL: {YesNo(cfg.Main, "User TDL")}",
            $"ODBC enabled setting: {YesNo(cfg.Main, "Enable ODBC Server")}",
            $"Client Server setting: {(cfg.Main.ContainsKey("Client Server") ? "CONFIGURED" : "NOT CONFIGURED")}",
            $"Data/export paths: {(cfg.Main.ContainsKey("Data") || cfg.Main.ContainsKey("Export Path") ? "CONFIGURED; not accessed" : "NOT CONFIGURED")}",
            "No INI setting proves an active service, company database or license."
        };
        return new(DateTimeOffset.UtcNow, full, ProcessStatus("naimeshtally.exe", "Original NaimeshTally"),
            ProcessStatus("naimeshtallygatewayserver.exe", "Original gateway"),
            new("TallyPrime", IntegrationState.NotVerified, "No authorized TallyPrime process, connection or entitlement test performed."),
            new("TDL files", tdlState, $"{tdls.Count} references inspected; loading not verified."),
            new("ODBC", cfg.Main.TryGetValue("Enable ODBC Server", out var odbc) && odbc.Equals("Yes", StringComparison.OrdinalIgnoreCase)
                ? IntegrationState.Configured : IntegrationState.NotConfigured, "INI setting only; driver, listener and query NOT VERIFIED."),
            new("XML", IntegrationState.NotVerified, "No documented endpoint or authorized request; no XML call made."),
            new("Development Admin", IntegrationState.Running, "This companion process is running; original application is separate."),
            new("Windows", OperatingSystem.IsWindows() ? IntegrationState.Detected : IntegrationState.Unavailable,
                $"OS: {Environment.OSVersion.VersionString}; machine: {Environment.MachineName}; no external telemetry."),
            notChecked, tdls, summary, warnings);
    }
    private static string YesNo(IReadOnlyDictionary<string,string> values,string key)
        => values.TryGetValue(key,out var v) ? v.Equals("Yes", StringComparison.OrdinalIgnoreCase) ? "Yes (configured)" : "No/other (configured)" : "NOT CONFIGURED";
    private static IntegrationSnapshot Empty(IntegrationStatus app, IntegrationStatus port, List<string> warnings)
    {
        IntegrationStatus N(string n) => new(n, IntegrationState.Unavailable, "No approved original installation selected.");
        return new(DateTimeOffset.UtcNow, "", app, N("Original gateway"), N("TallyPrime"), N("TDL files"),
            N("ODBC"), N("XML"), new("Development Admin", IntegrationState.Running, "Separate companion process."),
            new("Windows", OperatingSystem.IsWindows() ? IntegrationState.Detected : IntegrationState.Unavailable,
                Environment.OSVersion.VersionString), port, [], [], warnings);
    }
}

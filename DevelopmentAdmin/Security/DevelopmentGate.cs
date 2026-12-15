using System.Security.Principal;
using System.Text.Json;
namespace NaimeshTally.DevelopmentAdmin.Security;
public interface IWindowsContext
{
    bool IsWindows { get; }
    string Sid { get; }
    string Name { get; }
    bool IsElevatedAdministrator { get; }
    bool IsMemberOf(string windowsGroup) { get; }
}
public sealed class WindowsContext : IWindowsContext
{
    public bool IsWindows => OperatingSystem.IsWindows();
    public string Sid => WindowsIdentity.GetCurrent().User?.Value ?? "";
    public string Name => WindowsIdentity.GetCurrent().Name;
    public bool IsElevatedAdministrator => new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);
    public bool IsMemberOf(string windowsGroup) => new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(windowsGroup);
}
public interface IDevelopmentEnvironment
{
    string DataDirectory { get; }
    void DemandVerified();
}
public sealed record InstallationMarker(int Schema, string InstallationId, string Purpose);
/// <summary>Dedicated executable installed under Program Files by an elevated operator; no env-var or license toggles.
/// Assumes Windows-managed Program Files ACLs are intact. A Windows administrator controls the host by definition.</summary>
public sealed class DevelopmentEnvironment(IWindowsContext windows, string installationDirectory,
    string programFilesDirectory, string dataDirectory) : IDevelopmentEnvironment
{
    public string DataDirectory => dataDirectory;
    public void DemandVerified()
    {
        if (!windows.IsWindows || !windows.IsElevatedAdministrator || !windows.IsMemberOf("NaimeshTallyDevelopers") ||
            string.IsNullOrWhiteSpace(windows.Sid)) throw new UnauthorizedAccessException("Elevated approved Windows developer required.");
        var root = Path.GetFullPath(programFilesDirectory).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        var expected = Path.GetFullPath(Path.Combine(root, "NaimeshTally", "DevelopmentAdmin")).TrimEnd(Path.DirectorySeparatorChar);
        var actual = Path.GetFullPath(installationDirectory).TrimEnd(Path.DirectorySeparatorChar);
        if (!actual.Equals(expected, StringComparison.OrdinalIgnoreCase) || !actual.StartsWith(root, StringComparison.OrdinalIgnoreCase))
            throw new UnauthorizedAccessException("Not the isolated development installation.");
        if (!Directory.Exists(actual)) throw new UnauthorizedAccessException("Development installation missing.");
        // Reparse points may redirect out of the protected install path: reject them.
        for (var directory = new DirectoryInfo(actual); directory is not null && directory.FullName.StartsWith(root, StringComparison.OrdinalIgnoreCase); directory = directory.Parent)
            if ((directory.Attributes & FileAttributes.ReparsePoint) != 0) throw new UnauthorizedAccessException("Reparse-point installation refused.");
        var markerPath = Path.Combine(actual, "development-installation.json");
        if (!File.Exists(markerPath) || (File.GetAttributes(markerPath) & FileAttributes.ReparsePoint) != 0)
            throw new UnauthorizedAccessException("Development installation not provisioned.");
        if (new FileInfo(markerPath).Length is < 30 or > 1024) throw new UnauthorizedAccessException("Invalid installation marker.");
        InstallationMarker? marker;
        try { marker = JsonSerializer.Deserialize<InstallationMarker>(File.ReadAllText(markerPath)); }
        catch (Exception e) when (e is IOException or JsonException) { throw new UnauthorizedAccessException("Invalid installation marker.", e); }
        if (marker is not { Schema: 1, Purpose: "NaimeshTally isolated development administration" } ||
            !Guid.TryParse(marker.InstallationId, out _)) throw new UnauthorizedAccessException("Invalid installation marker.");
        // Data must not be under production installation; require own ProgramData namespace.
        var expectedData = Path.GetFullPath(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
            "NaimeshTally", "DevelopmentAdmin")).TrimEnd(Path.DirectorySeparatorChar);
        if (!Path.GetFullPath(dataDirectory).TrimEnd(Path.DirectorySeparatorChar).Equals(expectedData, StringComparison.OrdinalIgnoreCase))
            throw new UnauthorizedAccessException("Development data directory mismatch.");
    }
}
public interface IClock { DateTimeOffset UtcNow { get; } }
public sealed class SystemClock : IClock { public DateTimeOffset UtcNow => DateTimeOffset.UtcNow; }
public sealed class DevelopmentAuthorization(IDevelopmentEnvironment environment, IWindowsContext windows, IClock clock)
{
    private string? sessionSid;
    private DateTimeOffset expires;
    public string Actor { get { DemandAdmin(); return windows.Sid; } }
    public void SignIn()
    {
        environment.DemandVerified();
        sessionSid = windows.Sid;
        expires = clock.UtcNow.AddMinutes(15);
    }
    public void SignOut() { sessionSid = null; expires = default; }
    public void DemandAdmin()
    {
        environment.DemandVerified();
        if (sessionSid is null || sessionSid != windows.Sid || clock.UtcNow >= expires)
        { SignOut(); throw new UnauthorizedAccessException("Development session expired; sign in with Windows again."); }
    }
    public TimeSpan Remaining { get { DemandAdmin(); return expires - clock.UtcNow; } }
}

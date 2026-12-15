namespace NaimeshTally.Licensing.Services;
/// <summary>Filesystem presence is NOT an entitlement or a live connection.</summary>
public sealed class TallyPrimeStatusService(string? executablePath = null)
{
    public string GetStatus() => !string.IsNullOrWhiteSpace(executablePath) && File.Exists(executablePath)
        ? "Installed candidate found; connection and entitlement UNKNOWN" : "Unavailable or not configured; entitlement UNKNOWN";
}

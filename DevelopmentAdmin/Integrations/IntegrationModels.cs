namespace NaimeshTally.DevelopmentAdmin.Integrations;
public enum IntegrationState
{
    Detected, Running, Stopped, Configured, NotConfigured, Reachable, NotReachable,
    Verified, NotVerified, Unavailable
}
public sealed record IntegrationStatus(string Component, IntegrationState State, string Evidence);
public sealed record TdlStatus(string Name, IntegrationState State, string Evidence);
public sealed record IntegrationSnapshot(DateTimeOffset CheckedUtc, string InstallationDirectory,
    IntegrationStatus OriginalApplication, IntegrationStatus Gateway, IntegrationStatus TallyPrime,
    IntegrationStatus Tdl, IntegrationStatus Odbc, IntegrationStatus Xml,
    IntegrationStatus DevelopmentAdmin, IntegrationStatus Windows,
    IntegrationStatus GatewayPort, IReadOnlyList<TdlStatus> TdlFiles,
    IReadOnlyList<string> ConfigurationSummary, IReadOnlyList<string> Warnings);
public sealed record OriginalConfig(IReadOnlyDictionary<string, string> Main,
    IReadOnlyDictionary<string, string> Gateway, IReadOnlyList<string> TdlPaths,
    int? GatewayPort, IReadOnlyList<string> Warnings);

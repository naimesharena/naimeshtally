using NaimeshTally.DevelopmentAdmin.Data;
using NaimeshTally.DevelopmentAdmin.Security;
namespace NaimeshTally.DevelopmentAdmin.Integrations;
public sealed class OriginalIntegrationService(DevelopmentAuthorization authorization, DevelopmentStore audit,
    OriginalInstallationInspector inspector, GatewayPortDiagnostic gateway)
{
    public IntegrationSnapshot Inspect(string directory)
    {
        authorization.DemandAdmin();
        if (directory.Length > 1024) throw new ArgumentException("Installation path too long.");
        var snapshot = inspector.Inspect(directory);
        audit.Record("original:inspect", "completed");
        return snapshot;
    }
    public async Task<IntegrationStatus> CheckApprovedGatewayAsync(string directory, bool approved, CancellationToken ct = default)
    {
        authorization.DemandAdmin();
        if (directory.Length > 1024) throw new ArgumentException("Installation path too long.");
        if (!approved) return new("Gateway socket", IntegrationState.NotVerified, "Explicit local test approval required.");
        // Only the installation chosen by the operator; only 127.0.0.1; only configured LicServerPort.
        var result = await gateway.CheckApprovedLoopbackAsync(directory, true, ct);
        audit.Record("gateway:loopback", result.State.ToString());
        return result;
    }
}

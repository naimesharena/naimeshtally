using System.Net;
using System.Net.Sockets;
namespace NaimeshTally.DevelopmentAdmin.Integrations;
/// <summary>Only explicit TCP check to fixed IPv4 loopback, never arbitrary hosts or a scan.</summary>
public sealed class GatewayPortDiagnostic(OriginalIniReader ini)
{
    public async Task<IntegrationStatus> CheckApprovedLoopbackAsync(string installationDirectory, bool approved,
        CancellationToken ct = default)
    {
        if (!approved) return new("Gateway socket", IntegrationState.NotVerified, "Explicit local test approval required.");
        var config = ini.Read(installationDirectory);
        if (config.GatewayPort is not { } port)
            return new("Gateway socket", IntegrationState.NotConfigured, "Valid LicServerPort not found; no connection attempted.");
        try
        {
            using var client = new TcpClient(AddressFamily.InterNetwork);
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
            timeout.CancelAfter(TimeSpan.FromSeconds(2));
            await client.ConnectAsync(IPAddress.Loopback, port, timeout.Token);
            return new("Gateway socket", IntegrationState.Reachable,
                "127.0.0.1 TCP connection succeeded; gateway identity, protocol and entitlement NOT VERIFIED.");
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested)
        { return new("Gateway socket", IntegrationState.NotReachable, "Loopback TCP timed out; service identity unknown."); }
        catch (SocketException)
        { return new("Gateway socket", IntegrationState.NotReachable, "Loopback TCP refused/unavailable; service identity unknown."); }
    }
}

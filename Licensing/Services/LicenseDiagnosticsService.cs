using System.Net.Sockets;
using NaimeshTally.Licensing.Interfaces;
namespace NaimeshTally.Licensing.Services;
public sealed class LicenseDiagnosticsService(ILicenseRepository repository)
{
    public Task<IReadOnlyList<Models.LicenseEvent>> HistoryAsync(CancellationToken ct = default) => repository.RecentEventsAsync(ct);
    // Connectivity only: never claim an entitlement from a successful TCP connection.
    public async Task<string> CheckServerAsync(string host, int port, CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(host) || host.Length > 253 || host.Any(c => !(char.IsAsciiLetterOrDigit(c) || c is '.' or '-')) || port is < 1 or > 65535)
            return "Invalid diagnostic host or port.";
        try { using var socket = new TcpClient(); using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
            timeout.CancelAfter(TimeSpan.FromSeconds(3)); await socket.ConnectAsync(host, port, timeout.Token);
            return "TCP reachable; entitlement and protocol not verified."; }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested) { return "Connection timeout."; }
        catch (SocketException) { return "Connection failed."; }
    }
}

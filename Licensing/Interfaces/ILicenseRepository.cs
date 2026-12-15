using NaimeshTally.Licensing.Models;
namespace NaimeshTally.Licensing.Interfaces;
public interface ILicenseRepository
{
    Task InitializeAsync(CancellationToken ct = default);
    Task<string?> ReadProtectedLicenseAsync(CancellationToken ct = default);
    Task StoreProtectedLicenseAsync(string document, string actor, CancellationToken ct = default);
    Task RecordAsync(string category, string outcome, string actor, CancellationToken ct = default);
    Task<IReadOnlyList<LicenseEvent>> RecentEventsAsync(CancellationToken ct = default);
    Task<DateTimeOffset?> LastSuccessAsync(CancellationToken ct = default);
}

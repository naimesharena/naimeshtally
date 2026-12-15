using NaimeshTally.Licensing.Models;
namespace NaimeshTally.Licensing.Interfaces;
public interface ILicenseService
{
    Task<LicenseSnapshot> CheckAsync(CancellationToken ct = default);
    Task<LicenseSnapshot> ImportAsync(string signedDocument, string actor, CancellationToken ct = default);
}

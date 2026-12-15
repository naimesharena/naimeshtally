using NaimeshTally.Licensing.Interfaces;
using NaimeshTally.Licensing.Models;
namespace NaimeshTally.Licensing.Services;
public sealed class LicenseService(ILicenseRepository repository, ILicenseProvider provider,
    TallyPrimeStatusService tally, IAdminAuthorization admin, bool developmentMode = false) : ILicenseService
{
    public async Task<LicenseSnapshot> CheckAsync(CancellationToken ct = default)
    {
        // Fail closed on missing key/storage or verification errors. Development mode is never VALID.
        try
        {
            await repository.InitializeAsync(ct);
            var doc = await repository.ReadProtectedLicenseAsync(ct);
            if (doc is null) return new(developmentMode ? LicenseStatus.DevelopmentMode : LicenseStatus.NotConfigured,
                null, await repository.LastSuccessAsync(ct), developmentMode ? "Development mode: no production entitlement." : "No application license configured.", tally.GetStatus());
            var result = provider.Verify(doc, DateTimeOffset.UtcNow);
            await repository.RecordAsync("validation", result.Status.ToString(), "system", ct);
            return new(result.Status, result.Info, await repository.LastSuccessAsync(ct), result.Message, tally.GetStatus());
        }
        catch (OperationCanceledException) { throw; }
        catch (Exception) { return new(LicenseStatus.Unknown, null, null, "License storage or validation unavailable.", tally.GetStatus()); }
    }
    public async Task<LicenseSnapshot> ImportAsync(string signedDocument, string actor, CancellationToken ct = default)
    {
        admin.DemandAdministrator();
        actor = admin.ActorId;
        await repository.InitializeAsync(ct);
        var result = provider.Verify(signedDocument, DateTimeOffset.UtcNow);
        if (result.Status != LicenseStatus.Valid) { await repository.RecordAsync("import", "rejected", actor, ct);
            return new(result.Status, result.Info, await repository.LastSuccessAsync(ct), result.Message, tally.GetStatus()); }
        await repository.StoreProtectedLicenseAsync(signedDocument, actor, ct);
        return await CheckAsync(ct);
    }
}

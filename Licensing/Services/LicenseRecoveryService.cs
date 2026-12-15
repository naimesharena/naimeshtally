using System.Security.Cryptography;
using System.Text.Json;
using NaimeshTally.Licensing.Interfaces;
namespace NaimeshTally.Licensing.Services;
public sealed class LicenseRecoveryService(ILicenseRepository repository, ILicenseProvider provider, IAdminAuthorization admin)
{
    public const string Instructions = "Retain original files unchanged. Contact the authorized publisher with purchase records and installation identity; request a new signed NaimeshTally entitlement. For TallyPrime, contact its vendor separately. A backup is not proof of a valid entitlement.";
    public async Task BackupAsync(string path, string actor, CancellationToken ct = default)
    {
        admin.DemandAdministrator(); actor = admin.ActorId;
        var doc = await repository.ReadProtectedLicenseAsync(ct) ?? throw new InvalidOperationException("No entitlement to back up.");
        // DPAPI CurrentUser backup: usable only in same Windows user profile; do not export plaintext.
        var bytes = ProtectedData.Protect(System.Text.Encoding.UTF8.GetBytes(doc), null, DataProtectionScope.CurrentUser);
        await File.WriteAllBytesAsync(path, bytes, ct);
        await repository.RecordAsync("backup", "created", actor, ct);
    }
    public async Task<bool> RestoreAsync(string path, string actor, CancellationToken ct = default)
    {
        admin.DemandAdministrator(); actor = admin.ActorId;
        var bytes = await File.ReadAllBytesAsync(path, ct);
        if (bytes.Length > 65_536) throw new InvalidDataException("Backup too large.");
        var doc = System.Text.Encoding.UTF8.GetString(ProtectedData.Unprotect(bytes, null, DataProtectionScope.CurrentUser));
        if (provider.Verify(doc, DateTimeOffset.UtcNow).Status != Models.LicenseStatus.Valid) {
            await repository.RecordAsync("restore", "rejected", actor, ct); return false;
        }
        await repository.StoreProtectedLicenseAsync(doc, actor, ct);
        await repository.RecordAsync("restore", "accepted", actor, ct);
        return true;
    }
}

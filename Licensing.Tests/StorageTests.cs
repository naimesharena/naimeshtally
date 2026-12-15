using NaimeshTally.Licensing.Repositories;
using NaimeshTally.Licensing.Services;
using NaimeshTally.Licensing.Interfaces;
using NaimeshTally.Licensing.Models;
using Xunit;
namespace NaimeshTally.Licensing.Tests;
public sealed class StorageTests
{
    private sealed class AllowAdmin : IAdminAuthorization { public string ActorId => "integration-test"; public void DemandAdministrator() { } }
    [Fact]
    public async Task WindowsSqliteMigrationAndDpapiRoundTrip()
    {
        if (!OperatingSystem.IsWindows()) return; // DPAPI integration requires Windows.
        var folder=Path.Combine(Path.GetTempPath(),"naimeshtally-test-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(folder);
        try {
            var repo=new LicenseRepository(Path.Combine(folder,"test.db"));
            await repo.InitializeAsync(); await repo.InitializeAsync();
            Assert.Null(await repo.ReadProtectedLicenseAsync());
            await repo.StoreProtectedLicenseAsync("test-only-document","integration-test");
            Assert.Equal("test-only-document",await repo.ReadProtectedLicenseAsync());
            await repo.RecordAsync("validation","ValidationRequired","integration-test");
            Assert.NotEmpty(await repo.RecentEventsAsync());
            Assert.Null(await repo.LastSuccessAsync());
        } finally { try { Directory.Delete(folder,true); } catch (IOException) { /* Windows SQLite handles may still release asynchronously. */ } }
    }
    [Fact]
    public async Task RecoveryRejectsBadEncryptedBackup()
    {
        if (!OperatingSystem.IsWindows()) return;
        var folder=Path.Combine(Path.GetTempPath(),"naimeshtally-test-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(folder);
        try {
            var repo=new LicenseRepository(Path.Combine(folder,"test.db")); await repo.InitializeAsync();
            var path=Path.Combine(folder,"bad.backup"); await File.WriteAllBytesAsync(path,new byte[]{1,2,3});
            var recovery=new LicenseRecoveryService(repo,new RejectProvider(),new AllowAdmin());
            await Assert.ThrowsAnyAsync<Exception>(()=>recovery.RestoreAsync(path,"caller"));
            Assert.Null(await repo.ReadProtectedLicenseAsync());
        } finally { try { Directory.Delete(folder,true); } catch (IOException) { } }
    }
    private sealed class RejectProvider : ILicenseProvider
    { public LicenseValidationResult Verify(string doc,DateTimeOffset now) => LicenseValidationResult.Failure(LicenseStatus.ValidationRequired,"Rejected"); }
}

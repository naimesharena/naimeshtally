using System.Security.Cryptography;
using System.Text.Json;
using NaimeshTally.Licensing.Models;
using NaimeshTally.Licensing.Interfaces;
using NaimeshTally.Licensing.Services;
using Xunit;
namespace NaimeshTally.Licensing.Tests;
public sealed class LicenseTests
{
    private sealed class MemoryRepository : ILicenseRepository
    {
        public string? Doc;
        public readonly List<LicenseEvent> Events = [];
        public Task InitializeAsync(CancellationToken ct=default) => Task.CompletedTask;
        public Task<string?> ReadProtectedLicenseAsync(CancellationToken ct=default) => Task.FromResult(Doc);
        public Task StoreProtectedLicenseAsync(string document,string actor,CancellationToken ct=default) { Doc=document; return Task.CompletedTask; }
        public Task RecordAsync(string category,string outcome,string actor,CancellationToken ct=default) { Events.Add(new(DateTimeOffset.UtcNow,category,outcome)); return Task.CompletedTask; }
        public Task<IReadOnlyList<LicenseEvent>> RecentEventsAsync(CancellationToken ct=default) => Task.FromResult<IReadOnlyList<LicenseEvent>>(Events);
        public Task<DateTimeOffset?> LastSuccessAsync(CancellationToken ct=default) => Task.FromResult<DateTimeOffset?>(null);
    }
    private sealed class Admin(bool allowed) : IAdminAuthorization
    { public string ActorId => "test-admin"; public void DemandAdministrator() { if (!allowed) throw new UnauthorizedAccessException(); } }
    private static (RsaLicenseProvider Provider, RSA Key) Publisher()
    { var rsa = RSA.Create(2048); return (new RsaLicenseProvider(rsa.ExportSubjectPublicKeyInfoPem(),"publisher","naimeshtally"),rsa); }
    private static string Sign(RSA key,DateTimeOffset from,DateTimeOffset until)
    { var payload = JsonSerializer.SerializeToUtf8Bytes(new LicenseInfo("id-1","owner","standard",from,until,"publisher","naimeshtally"));
      return JsonSerializer.Serialize(new SignedLicense(Convert.ToBase64String(payload),Convert.ToBase64String(key.SignData(payload,HashAlgorithmName.SHA256,RSASignaturePadding.Pss)))); }
    [Theory]
    [InlineData(false, LicenseStatus.NotConfigured)] [InlineData(true, LicenseStatus.DevelopmentMode)]
    public async Task FreshInstallDoesNotClaimValid(bool dev, LicenseStatus expected)
    { var (p,key)=Publisher(); using(key) { var service=new LicenseService(new MemoryRepository(),p,new TallyPrimeStatusService(),new Admin(false),dev);
       Assert.Equal(expected,(await service.CheckAsync()).Status); Assert.Contains("UNKNOWN",(await service.CheckAsync()).TallyPrimeStatus); } }
    [Fact] public void SignedEntitlementsAreVerifiedAndExpirationEnforced()
    { var (p,key)=Publisher();using(key) { var now=DateTimeOffset.UtcNow;
       var valid=Sign(key,now.AddDays(-1),now.AddDays(1)); Assert.Equal(LicenseStatus.Valid,p.Verify(valid,now).Status);
       Assert.Equal(LicenseStatus.Expired,p.Verify(valid,now.AddDays(2)).Status);
       Assert.NotEqual(LicenseStatus.Valid,p.Verify(valid.Replace("Signature","OtherSignature"),now).Status);
       Assert.NotEqual(LicenseStatus.Valid,p.Verify("not JSON",now).Status);
    } }
    [Fact] public async Task ImportRequiresAdministratorAndNeverPersistsRejectedDocument()
    { var (p,key)=Publisher();using(key) { var repo=new MemoryRepository();var svc=new LicenseService(repo,p,new TallyPrimeStatusService(),new Admin(false));
       await Assert.ThrowsAsync<UnauthorizedAccessException>(()=>svc.ImportAsync("bad","untrusted"));
       Assert.Null(repo.Doc); var adminSvc=new LicenseService(repo,p,new TallyPrimeStatusService(),new Admin(true));
       Assert.NotEqual(LicenseStatus.Valid,(await adminSvc.ImportAsync("bad","untrusted")).Status); Assert.Null(repo.Doc);
       var signed=Sign(key,DateTimeOffset.UtcNow.AddDays(-1),DateTimeOffset.UtcNow.AddDays(1));
       Assert.Equal(LicenseStatus.Valid,(await adminSvc.ImportAsync(signed,"untrusted")).Status); Assert.Equal(signed,repo.Doc); } }
    [Fact] public async Task MissingTallyPrimeNeverBlocksIndependentDevelopmentAdministration()
    { var (p,key)=Publisher();using(key) { var svc=new LicenseService(new MemoryRepository(),p,new TallyPrimeStatusService("/missing/tally.exe"),new Admin(false),true);
       var result=await svc.CheckAsync(); Assert.Equal(LicenseStatus.DevelopmentMode,result.Status); Assert.Contains("UNKNOWN",result.TallyPrimeStatus); } }
    [Fact] public void ChangedSignatureIsRejected()
    { var (p,key)=Publisher();using(key) { var now=DateTimeOffset.UtcNow;var parsed=JsonSerializer.Deserialize<SignedLicense>(Sign(key,now.AddDays(-1),now.AddDays(1)))!;
       var tampered=JsonSerializer.Serialize(parsed with { Signature=Convert.ToBase64String(new byte[256]) });
       Assert.Equal(LicenseStatus.ValidationRequired,p.Verify(tampered,now).Status); } }
}

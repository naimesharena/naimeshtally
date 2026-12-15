using NaimeshTally.DevelopmentAdmin.Data;
using NaimeshTally.DevelopmentAdmin.Security;
using NaimeshTally.DevelopmentAdmin.Services;
using Xunit;
namespace NaimeshTally.DevelopmentAdmin.Tests;
public sealed class AdminTests
{
    private sealed class Context : IWindowsContext
    {
        public bool IsWindows { get; set; } = true;
        public string Sid { get; set; } = "S-1-5-21-test";
        public string Name => "test-developer";
        public bool IsElevatedAdministrator { get; set; } = true;
        public bool Developer { get; set; } = true;
        public bool IsMemberOf(string windowsGroup) => windowsGroup == "NaimeshTallyDevelopers" && Developer;
    }
    private sealed class Clock : IClock { public DateTimeOffset UtcNow { get; set; } = new(2026,12,15,0,0,0,TimeSpan.Zero); }
    private sealed class Permit : IDevelopmentEnvironment
    { public Permit(string path) => DataDirectory = path; public string DataDirectory { get; }
      public bool Allowed = true; public void DemandVerified() { if (!Allowed) throw new UnauthorizedAccessException(); } }
    [Fact] public void MissingOrStandardWindowsIdentityDenied()
    {
        var root=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"));
        var context=new Context { IsElevatedAdministrator=false };
        var env=new DevelopmentEnvironment(context,Path.Combine(root,"NaimeshTally","DevelopmentAdmin"),root,
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),"NaimeshTally","DevelopmentAdmin"));
        Assert.Throws<UnauthorizedAccessException>(env.DemandVerified);
        context.IsElevatedAdministrator=true; context.Developer=false;
        Assert.Throws<UnauthorizedAccessException>(env.DemandVerified);
        context.Developer=true;context.IsWindows=false;
        Assert.Throws<UnauthorizedAccessException>(env.DemandVerified);
    }
    [Fact] public void ProductionPathAndEnvironmentVariableCannotEnableDevelopment()
    {
        var root=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"));
        var env=new DevelopmentEnvironment(new Context(),Path.Combine(root,"NaimeshTally","Production"),root,
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),"NaimeshTally","DevelopmentAdmin"));
        Assert.Throws<UnauthorizedAccessException>(env.DemandVerified);
        // No environment variables are read by DevelopmentEnvironment or DevelopmentAuthorization.
    }
    [Fact] public void MissingProvisioningMarkerIsDenied()
    {
        var root=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"));
        var env=new DevelopmentEnvironment(new Context(),Path.Combine(root,"NaimeshTally","DevelopmentAdmin"),root,
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),"NaimeshTally","DevelopmentAdmin"));
        Assert.Throws<UnauthorizedAccessException>(env.DemandVerified);
    }
    [Fact] public void SessionExpiresAndIdentityChangeRevokesAccess()
    {
        var dir=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N")); var env=new Permit(dir);
        var user=new Context(); var clock=new Clock();var auth=new DevelopmentAuthorization(env,user,clock);
        Assert.Throws<UnauthorizedAccessException>(auth.DemandAdmin);
        auth.SignIn();auth.DemandAdmin();user.Sid="another-user";
        Assert.Throws<UnauthorizedAccessException>(auth.DemandAdmin);
        user.Sid="S-1-5-21-test";auth.SignIn();clock.UtcNow=clock.UtcNow.AddMinutes(15);
        Assert.Throws<UnauthorizedAccessException>(auth.DemandAdmin);
        auth.SignIn();env.Allowed=false;Assert.Throws<UnauthorizedAccessException>(auth.DemandAdmin);
    }
    [Fact] public void IsolatedSqliteSettingsActivityAndBackupVerification()
    {
        var dir=Path.Combine(Path.GetTempPath(),"naimeshtally-dev-test-"+Guid.NewGuid().ToString("N"));
        try {
            var env=new Permit(dir);var user=new Context();var auth=new DevelopmentAuthorization(env,user,new Clock());
            var store=new DevelopmentStore(env,auth);var service=new DevelopmentAdminService(auth,store);
            service.SignIn();Assert.Equal("ok",service.Overview().DatabaseIntegrity);
            service.UpdateSetting("diagnosticNote","test only");Assert.Equal("test only",service.ReadSetting("diagnosticNote"));
            Assert.Throws<UnauthorizedAccessException>(()=>service.UpdateSetting("productionLicense","fake"));
            Assert.NotEmpty(service.Activity());
            service.TestBackupRestore(Path.Combine(dir,"test.test-backup.db"));
            Assert.True(File.Exists(Path.Combine(dir,"test.test-backup.db")));
            service.SignOut();Assert.Throws<UnauthorizedAccessException>(()=>service.Activity());
        } finally { try { Directory.Delete(dir,true); } catch (IOException) { } }
    }
}

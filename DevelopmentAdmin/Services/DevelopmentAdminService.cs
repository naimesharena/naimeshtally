using System.Diagnostics;
using NaimeshTally.DevelopmentAdmin.Data;
using NaimeshTally.DevelopmentAdmin.Security;
namespace NaimeshTally.DevelopmentAdmin.Services;
public sealed record DevelopmentOverview(string ActorSid, TimeSpan SessionRemaining, string DatabaseIntegrity,
    long ProcessWorkingSetBytes, string TallyPrimeEntitlement, string OriginalApplicationStatus);
/// <summary>Only new, isolated administration. No calls to original binaries or third-party licensing.</summary>
public sealed class DevelopmentAdminService(DevelopmentAuthorization authorization, DevelopmentStore store)
{
    public void SignIn() { authorization.SignIn(); store.Initialize(); store.Record("session:signin", "success"); }
    public void SignOut() { try { store.Record("session:signout", "success"); } finally { authorization.SignOut(); } }
    public DevelopmentOverview Overview()
    {
        authorization.DemandAdmin();
        return new(authorization.Actor, authorization.Remaining, store.Integrity(),
            Process.GetCurrentProcess().WorkingSet64, "UNKNOWN — vendor entitlement not queried", "NOT TESTED — original executable not connected");
    }
    public string? ReadSetting(string key) { authorization.DemandAdmin(); return store.GetSetting(key); }
    public void UpdateSetting(string key, string value) { authorization.DemandAdmin(); store.SetSetting(key, value); }
    public IReadOnlyList<Activity> Activity() { authorization.DemandAdmin(); return store.Recent(); }
    public void TestBackupRestore(string backupPath) { authorization.DemandAdmin(); store.TestBackupRestore(backupPath); }
    public string UserManagementGuidance()
    {
        authorization.DemandAdmin();
        return "Users and roles are managed by Windows: local Administrators and NaimeshTallyDevelopers membership. This application cannot create or elevate Windows accounts. Ask a Windows administrator to provision/revoke membership outside the app.";
    }
}

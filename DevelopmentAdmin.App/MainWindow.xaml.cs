using System.Windows;
using NaimeshTally.DevelopmentAdmin.Data;
using NaimeshTally.DevelopmentAdmin.Integrations;
using NaimeshTally.DevelopmentAdmin.Security;
using NaimeshTally.DevelopmentAdmin.Services;
namespace NaimeshTally.DevelopmentAdmin.App;
public partial class MainWindow : Window
{
    private readonly DevelopmentAdminService admin;
    private readonly DevelopmentAuthorization auth;
    private readonly string dataDirectory;
    private readonly OriginalIntegrationService integration;
    public MainWindow()
    {
        InitializeComponent();
        var windows = new WindowsContext();
        var programFiles = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
        dataDirectory = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "NaimeshTally", "DevelopmentAdmin");
        var environment = new DevelopmentEnvironment(windows, AppContext.BaseDirectory, programFiles, dataDirectory);
        auth = new DevelopmentAuthorization(environment, windows, new SystemClock());
        var store = new DevelopmentStore(environment, auth);
        admin = new DevelopmentAdminService(auth, store);
        var reader = new OriginalIniReader();
        integration = new OriginalIntegrationService(auth, store,
            new OriginalInstallationInspector(reader, new WindowsOriginalProcesses()), new GatewayPortDiagnostic(reader));
        Closed += (_, _) => auth.SignOut();
    }
    private void Run(Action action)
    {
        try { action(); Status.Text = "Operation completed — development installation only"; }
        catch (UnauthorizedAccessException) { Status.Text = "Access denied or session expired. Sign in again."; OverviewText.Text = ""; UsersText.Text = ""; OriginalStatus.Text = ""; PortStatus.Text = ""; ActivityList.ItemsSource = null; }
        catch (Exception) { Status.Text = "Operation failed. Consult Windows Event Log or administrator; no secrets displayed."; }
    }
    private void SignIn(object sender, RoutedEventArgs e) => Run(() => { admin.SignIn(); RefreshData(); });
    private void SignOut(object sender, RoutedEventArgs e) => Run(() => { admin.SignOut(); OverviewText.Text = ""; UsersText.Text = ""; OriginalStatus.Text = ""; PortStatus.Text = ""; ActivityList.ItemsSource = null; });
    private void Refresh(object sender, RoutedEventArgs e) => Run(RefreshData);
    private void RefreshData()
    {
        var overview = admin.Overview();
        OverviewText.Text = $"Windows SID: {overview.ActorSid}\nSession remaining: {overview.SessionRemaining:mm\\:ss}\nDevelopment DB integrity: {overview.DatabaseIntegrity}\nCurrent process memory: {overview.ProcessWorkingSetBytes:N0} bytes\nTallyPrime: {overview.TallyPrimeEntitlement}\nOriginal application: {overview.OriginalApplicationStatus}";
        UsersText.Text = admin.UserManagementGuidance();
    }
    private void SaveNote(object sender, RoutedEventArgs e) => Run(() => admin.UpdateSetting("diagnosticNote", Note.Text));
    private void TestBackup(object sender, RoutedEventArgs e) => Run(() => admin.TestBackupRestore(System.IO.Path.Combine(dataDirectory, $"{Guid.NewGuid():N}.test-backup.db")));
    private void InspectOriginal(object sender, RoutedEventArgs e) => Run(() =>
    {
        var snapshot = integration.Inspect(OriginalFolder.Text);
        var statuses = new[] { snapshot.OriginalApplication, snapshot.Gateway, snapshot.TallyPrime,
            snapshot.Tdl, snapshot.Odbc, snapshot.Xml, snapshot.DevelopmentAdmin, snapshot.Windows, snapshot.GatewayPort };
        OriginalStatus.Text = $"Checked: {snapshot.CheckedUtc:O}\n" +
            string.Join("\n", statuses.Select(x => $"{x.Component}: {x.State.ToString().ToUpperInvariant()} — {x.Evidence}")) +
            "\nTDL references:\n" + string.Join("\n", snapshot.TdlFiles.Select(x => $"{x.Name}: {x.State.ToString().ToUpperInvariant()} — {x.Evidence}")) +
            "\nConfiguration (redacted):\n" + string.Join("\n", snapshot.ConfigurationSummary) +
            "\nWarnings:\n" + string.Join("\n", snapshot.Warnings);
        PortStatus.Text = "NOT VERIFIED — no loopback TCP check made.";
        ApproveLoopback.IsChecked = false;
    });
    private async void CheckGatewayPort(object sender, RoutedEventArgs e)
    {
        try
        {
            var state = await integration.CheckApprovedGatewayAsync(OriginalFolder.Text, ApproveLoopback.IsChecked == true);
            PortStatus.Text = $"{state.State.ToString().ToUpperInvariant()} — {state.Evidence}";
            ApproveLoopback.IsChecked = false;
        }
        catch (UnauthorizedAccessException) { PortStatus.Text = "Access denied or session expired; sign in again."; ApproveLoopback.IsChecked = false; }
        catch (Exception e) { PortStatus.Text = $"NOT VERIFIED — diagnostic failed ({e.GetType().Name})."; ApproveLoopback.IsChecked = false; }
    }
    private void RefreshActivity(object sender, RoutedEventArgs e) => Run(() => ActivityList.ItemsSource = admin.Activity().Select(x => $"{x.At:O} | {x.ActorSid} | {x.Action} | {x.Outcome}").ToArray());
}

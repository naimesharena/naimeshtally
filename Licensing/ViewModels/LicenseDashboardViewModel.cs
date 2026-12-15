using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Runtime.CompilerServices;
using System.Windows.Input;
using NaimeshTally.Licensing.Interfaces;
using NaimeshTally.Licensing.Models;
using NaimeshTally.Licensing.Services;
namespace NaimeshTally.Licensing.ViewModels;
public sealed class AsyncCommand(Func<Task> action) : ICommand
{
    private bool running;
    public event EventHandler? CanExecuteChanged;
    public bool CanExecute(object? _) => !running;
    public async void Execute(object? _) { if (running) return; running = true; CanExecuteChanged?.Invoke(this, EventArgs.Empty);
        try { await action(); } catch (Exception) { /* UI action must not crash the process; action handlers report their own errors. */ } finally { running = false; CanExecuteChanged?.Invoke(this, EventArgs.Empty); } }
}
public sealed class LicenseDashboardViewModel : INotifyPropertyChanged
{
    private readonly ILicenseService service;
    private readonly LicenseDiagnosticsService diagnostics;
    private readonly LicenseRecoveryService recovery;
    private LicenseSnapshot snapshot = new(LicenseStatus.Unknown, null, null, "Not checked", "UNKNOWN");
    private string message = "Not checked", host = "", port = "", result = "", document = "", backupPath = "";
    public event PropertyChangedEventHandler? PropertyChanged;
    private void Notify([CallerMemberName] string? name = null) => PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(name));
    public string Status => snapshot.Status switch { LicenseStatus.NotConfigured => "NOT CONFIGURED", LicenseStatus.ConnectionError => "CONNECTION ERROR", LicenseStatus.ValidationRequired => "VALIDATION REQUIRED", LicenseStatus.DevelopmentMode => "DEVELOPMENT MODE", _ => snapshot.Status.ToString().ToUpperInvariant() };
    public LicenseInfo? Info => snapshot.Info;
    public DateTimeOffset? LastSuccessfulValidation => snapshot.LastSuccessfulValidation;
    public string TallyPrimeStatus => snapshot.TallyPrimeStatus;
    public string Message { get => message; private set { message = value; Notify(); } }
    public string DiagnosticHost { get => host; set { host = value; Notify(); } }
    public string DiagnosticPort { get => port; set { port = value; Notify(); } }
    public string DiagnosticResult { get => result; private set { result = value; Notify(); } }
    public string SignedDocument { get => document; set { document = value; Notify(); } }
    public string BackupPath { get => backupPath; set { backupPath = value; Notify(); } }
    public string RecoveryInstructions => LicenseRecoveryService.Instructions;
    public ObservableCollection<LicenseEvent> Events { get; } = [];
    public ICommand RefreshCommand { get; }
    public ICommand DiagnoseCommand { get; }
    public ICommand ImportCommand { get; }
    public ICommand BackupCommand { get; }
    public ICommand RestoreCommand { get; }
    public LicenseDashboardViewModel(ILicenseService service, LicenseDiagnosticsService diagnostics, LicenseRecoveryService recovery)
    {
        this.service = service; this.diagnostics = diagnostics; this.recovery = recovery;
        RefreshCommand = new AsyncCommand(RefreshAsync);
        DiagnoseCommand = new AsyncCommand(async () => { DiagnosticResult = int.TryParse(DiagnosticPort, out int n)
            ? await diagnostics.CheckServerAsync(DiagnosticHost, n) : "Invalid port.";
            Events.Clear(); foreach (var e in await diagnostics.HistoryAsync()) Events.Add(e); });
        ImportCommand = new AsyncCommand(async () => { try { Apply(await service.ImportAsync(SignedDocument, "", default)); SignedDocument = ""; }
            catch (Exception) { Message = "Import failed; check administrator access and storage."; } });
        BackupCommand = new AsyncCommand(async () => { try { await recovery.BackupAsync(BackupPath, ""); Message = "Encrypted backup created."; }
            catch (Exception) { Message = "Backup failed; verify path and administrator access."; } });
        RestoreCommand = new AsyncCommand(async () => { try { Message = await recovery.RestoreAsync(BackupPath, "") ? "Verified backup restored." : "Backup rejected."; await RefreshAsync(); }
            catch (Exception) { Message = "Restore failed; backup requires same Windows user profile and administrator access."; } });
    }
    private void Apply(LicenseSnapshot next) { snapshot = next; Message = next.Message;
        Notify(nameof(Status)); Notify(nameof(Info)); Notify(nameof(LastSuccessfulValidation)); Notify(nameof(TallyPrimeStatus)); }
    public async Task RefreshAsync() => Apply(await service.CheckAsync());
}

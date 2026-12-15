using System.Security.Principal;
using System.Windows;
using Microsoft.Extensions.DependencyInjection;
using NaimeshTally.Licensing.Interfaces;
using NaimeshTally.Licensing.Services;
using NaimeshTally.Licensing.ViewModels;
namespace NaimeshTally.Licensing.App;
public partial class MainWindow : Window
{
    private readonly ServiceProvider provider;
    public MainWindow()
    {
        InitializeComponent();
        var services = new ServiceCollection();
        var folder = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "NaimeshTally", "Licensing");
        // Operator provisions a TRUSTED publisher PUBLIC key locally; its absence must never create a valid license.
        var publicKeyFile = System.IO.Path.Combine(folder, "publisher-public.pem");
        var publicKey = System.IO.File.Exists(publicKeyFile) ? System.IO.File.ReadAllText(publicKeyFile) : "";
        services.AddSingleton<IAdminAuthorization, WindowsAdminAuthorization>();
        services.AddNaimeshTallyLicensing(System.IO.Path.Combine(folder, "licenses.db"), publicKey,
            "naimeshtally-publisher", "naimeshtally",
            developmentMode: Environment.GetEnvironmentVariable("NAIMESHTALLY_DEVELOPMENT_MODE") == "1");
        services.AddSingleton<LicenseDashboardViewModel>();
        provider = services.BuildServiceProvider();
        DataContext = provider.GetRequiredService<LicenseDashboardViewModel>();
        Loaded += async (_, _) => await ((LicenseDashboardViewModel)DataContext).RefreshAsync();
        Closed += (_, _) => provider.Dispose();
    }
    private sealed class WindowsAdminAuthorization : IAdminAuthorization
    {
        public string ActorId => WindowsIdentity.GetCurrent().Name;
        public void DemandAdministrator()
        {
            if (!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))
                throw new UnauthorizedAccessException("Elevated Windows administrator required.");
        }
    }
}

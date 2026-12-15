using Microsoft.Extensions.DependencyInjection;
using NaimeshTally.Licensing.Interfaces;
using NaimeshTally.Licensing.Repositories;
namespace NaimeshTally.Licensing.Services;
public static class LicenseModuleRegistration
{
    /// <summary>Host must register IAdminAuthorization backed by actual authenticated user roles.
    /// Public key must be provisioned from trusted publisher distribution, never from the license document.</summary>
    public static IServiceCollection AddNaimeshTallyLicensing(this IServiceCollection services,
        string databasePath, string publisherPublicKeyPem, string issuer, string audience, bool developmentMode, string? tallyPrimePath = null)
    {
        services.AddSingleton<ILicenseRepository>(_ => new LicenseRepository(databasePath));
        services.AddSingleton<ILicenseProvider>(_ => new RsaLicenseProvider(publisherPublicKeyPem, issuer, audience));
        services.AddSingleton(new TallyPrimeStatusService(tallyPrimePath));
        services.AddSingleton<ILicenseService>(sp => new LicenseService(sp.GetRequiredService<ILicenseRepository>(),
            sp.GetRequiredService<ILicenseProvider>(), sp.GetRequiredService<TallyPrimeStatusService>(),
            sp.GetRequiredService<IAdminAuthorization>(), developmentMode));
        services.AddSingleton<LicenseDiagnosticsService>(); services.AddSingleton<LicenseRecoveryService>();
        return services;
    }
}

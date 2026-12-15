namespace NaimeshTally.Licensing.Models;
public sealed record LicenseValidationResult(LicenseStatus Status, LicenseInfo? Info, string Message)
{
    public static LicenseValidationResult Failure(LicenseStatus status, string message) => new(status, null, message);
}

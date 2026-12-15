using NaimeshTally.Licensing.Models;
namespace NaimeshTally.Licensing.Interfaces;
public interface ILicenseProvider { LicenseValidationResult Verify(string signedDocument, DateTimeOffset now); }

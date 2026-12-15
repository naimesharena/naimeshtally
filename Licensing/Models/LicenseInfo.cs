namespace NaimeshTally.Licensing.Models;
// A publisher-signed payload. Never create a production entitlement in this application.
public sealed record LicenseInfo(string LicenseId, string Owner, string Edition, DateTimeOffset ValidFrom,
    DateTimeOffset ExpiresAt, string Issuer, string Audience);
public sealed record SignedLicense(string Payload, string Signature); // base64 UTF-8 JSON and base64 RSA-PSS signature
public sealed record LicenseSnapshot(LicenseStatus Status, LicenseInfo? Info, DateTimeOffset? LastSuccessfulValidation,
    string Message, string TallyPrimeStatus);
public sealed record LicenseEvent(DateTimeOffset OccurredAt, string Category, string Outcome);

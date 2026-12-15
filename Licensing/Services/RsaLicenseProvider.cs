using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using NaimeshTally.Licensing.Interfaces;
using NaimeshTally.Licensing.Models;
namespace NaimeshTally.Licensing.Services;
/// <summary>Independent NaimeshTally publisher-issued license format, NOT a TallyPrime validator.
/// Provision a trusted publisher public key through the installer; never accept a key from a license document.</summary>
public sealed class RsaLicenseProvider(string publisherPublicKeyPem, string expectedIssuer, string expectedAudience) : ILicenseProvider
{
    private static readonly JsonSerializerOptions Strict = new() { PropertyNameCaseInsensitive = false,
        UnmappedMemberHandling = System.Text.Json.Serialization.JsonUnmappedMemberHandling.Disallow };
    public LicenseValidationResult Verify(string signedDocument, DateTimeOffset now)
    {
        if (signedDocument.Length > 32_768) return LicenseValidationResult.Failure(LicenseStatus.ValidationRequired, "Document too large.");
        try
        {
            var envelope = JsonSerializer.Deserialize<SignedLicense>(signedDocument, Strict);
            if (envelope is null || string.IsNullOrWhiteSpace(envelope.Payload) || string.IsNullOrWhiteSpace(envelope.Signature))
                return LicenseValidationResult.Failure(LicenseStatus.ValidationRequired, "Incomplete signed document.");
            var payload = Convert.FromBase64String(envelope.Payload);
            var signature = Convert.FromBase64String(envelope.Signature);
            using var rsa = RSA.Create();
            rsa.ImportFromPem(publisherPublicKeyPem);
            if (!rsa.VerifyData(payload, signature, HashAlgorithmName.SHA256, RSASignaturePadding.Pss))
                return LicenseValidationResult.Failure(LicenseStatus.ValidationRequired, "Signature verification failed.");
            var info = JsonSerializer.Deserialize<LicenseInfo>(payload, Strict);
            if (info is null || string.IsNullOrWhiteSpace(info.LicenseId) || string.IsNullOrWhiteSpace(info.Owner)
                || string.IsNullOrWhiteSpace(info.Edition) || info.Issuer != expectedIssuer || info.Audience != expectedAudience
                || info.ExpiresAt <= info.ValidFrom)
                return LicenseValidationResult.Failure(LicenseStatus.ValidationRequired, "Invalid entitlement claims.");
            if (now < info.ValidFrom) return LicenseValidationResult.Failure(LicenseStatus.ValidationRequired, "Entitlement not yet effective.");
            if (now >= info.ExpiresAt) return new(LicenseStatus.Expired, info, "Entitlement expired. Request renewal from the publisher.");
            return new(LicenseStatus.Valid, info, "Publisher signature and validity window verified.");
        }
        catch (Exception e) when (e is JsonException or FormatException or CryptographicException or ArgumentException)
        { return LicenseValidationResult.Failure(LicenseStatus.ValidationRequired, "Unable to verify entitlement document."); }
    }
}

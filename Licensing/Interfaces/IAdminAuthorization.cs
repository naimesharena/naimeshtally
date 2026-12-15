namespace NaimeshTally.Licensing.Interfaces;
/// <summary>Host-provided authenticated authorization. The licensing library never authenticates a caller by a supplied name.</summary>
public interface IAdminAuthorization { void DemandAdministrator(); string ActorId { get; } }

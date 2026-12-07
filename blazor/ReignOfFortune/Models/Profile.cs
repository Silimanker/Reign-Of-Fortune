using System.Text.Json.Serialization;

namespace ReignOfFortune.Models;

public sealed class Profile
{
    [JsonPropertyName("id")]
    public string Id { get; set; } = "";

    [JsonPropertyName("name")]
    public string Name { get; set; } = "Cultivator";

    [JsonPropertyName("spirit_stones")]
    public decimal SpiritStones { get; set; }

    [JsonPropertyName("fortune_favor")]
    public int FortuneFavor { get; set; }

    [JsonPropertyName("terms_accepted_at")]
    public DateTimeOffset? TermsAcceptedAt { get; set; }

    [JsonPropertyName("created_at")]
    public DateTimeOffset CreatedAt { get; set; }

    public bool TermsAccepted => TermsAcceptedAt is not null;

    public Profile Clone() => new()
    {
        Id = Id,
        Name = Name,
        SpiritStones = SpiritStones,
        FortuneFavor = FortuneFavor,
        TermsAcceptedAt = TermsAcceptedAt,
        CreatedAt = CreatedAt,
    };
}

public sealed class AppUser
{
    [JsonPropertyName("id")]
    public string Id { get; set; } = "";

    [JsonPropertyName("email")]
    public string Email { get; set; } = "";

    [JsonPropertyName("user_metadata")]
    public UserMetadata? UserMetadata { get; set; }

    public string DisplayName =>
        !string.IsNullOrWhiteSpace(UserMetadata?.Name)
            ? UserMetadata!.Name!
            : Email.Split('@')[0];
}

public sealed class UserMetadata
{
    [JsonPropertyName("name")]
    public string? Name { get; set; }
}

public sealed class AuthSession
{
    [JsonPropertyName("access_token")]
    public string AccessToken { get; set; } = "";

    [JsonPropertyName("refresh_token")]
    public string RefreshToken { get; set; } = "";

    [JsonPropertyName("expires_in")]
    public int ExpiresIn { get; set; }

    [JsonPropertyName("token_type")]
    public string TokenType { get; set; } = "bearer";

    [JsonPropertyName("user")]
    public AppUser? User { get; set; }
}

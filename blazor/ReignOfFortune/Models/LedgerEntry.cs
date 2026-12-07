using System.Text.Json.Serialization;

namespace ReignOfFortune.Models;

public sealed class LedgerEntry
{
    [JsonPropertyName("id")]
    public long Id { get; set; }

    [JsonPropertyName("kind")]
    public string Kind { get; set; } = "";

    [JsonPropertyName("status")]
    public string Status { get; set; } = "done";

    [JsonPropertyName("amount")]
    public decimal Amount { get; set; }

    [JsonPropertyName("balance_after")]
    public decimal BalanceAfter { get; set; }

    [JsonPropertyName("note")]
    public string Note { get; set; } = "";

    [JsonPropertyName("created_at")]
    public DateTimeOffset CreatedAt { get; set; }

    public bool IsCredit =>
        Kind is "win" or "topup" or "bonus" or "adjust";

    public bool IsPending => Status == "pending";

    public string KindLabel => Kind switch
    {
        "topup" => "Top Up",
        "cashout" => "Cash Out",
        "stake" => "Stake",
        "win" => "Win",
        "bonus" => "Bonus",
        "adjust" => "Adjustment",
        _ => Kind,
    };
}

public sealed class RoundRecord
{
    [JsonPropertyName("id")]
    public long Id { get; set; }

    [JsonPropertyName("mode_slug")]
    public string ModeSlug { get; set; } = "";

    [JsonPropertyName("mode_name")]
    public string ModeName { get; set; } = "";

    [JsonPropertyName("stake")]
    public decimal Stake { get; set; }

    [JsonPropertyName("payout")]
    public decimal Payout { get; set; }

    [JsonPropertyName("is_win")]
    public bool IsWin { get; set; }

    [JsonPropertyName("cascades")]
    public int Cascades { get; set; }

    [JsonPropertyName("free_spins_won")]
    public int FreeSpinsWon { get; set; }

    [JsonPropertyName("feature")]
    public string Feature { get; set; } = "";

    [JsonPropertyName("created_at")]
    public DateTimeOffset CreatedAt { get; set; }
}

namespace ReignOfFortune.Models;

public sealed class WinLine
{
    public string Key { get; set; } = "";
    public string Name { get; set; } = "";
    public int Count { get; set; }
    public string Tier { get; set; } = "";
    public double Mult { get; set; }
}

public sealed class CascadeStep
{
    public List<string> Grid { get; set; } = new();
    public List<int> Cells { get; set; } = new();
    public List<WinLine> Wins { get; set; } = new();
    public double Mult { get; set; }
    public decimal Payout { get; set; }
    public decimal Cum { get; set; }
}

public sealed class FeatureSpin
{
    public int Index { get; set; }
    public List<string> Grid { get; set; } = new();
    public List<string> FinalGrid { get; set; } = new();
    public List<CascadeStep> Steps { get; set; } = new();
    public decimal Payout { get; set; }
    public int Cascades { get; set; }
    public double Mult { get; set; }
}

public sealed class FeatureResult
{
    public int Count { get; set; }
    public int Granted { get; set; }
    public int Played { get; set; }
    public decimal TriggerPay { get; set; }
    public decimal Total { get; set; }
    public double BestMult { get; set; }
    public List<FeatureSpin> Spins { get; set; } = new();
}

public sealed class SpinResult
{
    public bool Ok { get; set; } = true;
    public bool Win { get; set; }
    public decimal Stake { get; set; }
    public decimal Payout { get; set; }
    public decimal FavorBoost { get; set; }
    public int Scatters { get; set; }
    public int Cascades { get; set; }
    public List<string> Grid { get; set; } = new();
    public List<CascadeStep> Steps { get; set; } = new();
    public FeatureResult? Feature { get; set; }
    public string Message { get; set; } = "";
    public decimal Balance { get; set; }
    public int FortuneFavor { get; set; }
    public bool Forced { get; set; }
}

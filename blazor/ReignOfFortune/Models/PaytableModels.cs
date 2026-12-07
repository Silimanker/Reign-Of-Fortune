namespace ReignOfFortune.Models;

public sealed class SymbolStat
{
    public string Key { get; init; } = "";
    public string Name { get; init; } = "";
    public string Tier { get; init; } = "";
    public string Icon { get; init; } = "";
    public string Glyph { get; init; } = "";
    public string Color { get; init; } = "";
    public string Note { get; init; } = "";
    public double[] Pays { get; init; } = new double[3];
    public double CellPct { get; init; }
    public double HitPct { get; init; }
    public double[] Tiers { get; init; } = new double[3];
    public double ReturnPct { get; init; }
}

public sealed class ScatterStat
{
    public double EmblemPct { get; init; }
    public double SealPct { get; init; }
    public double AnyPct { get; init; }
    public string Odds { get; init; } = "-";
    public double TriggerPct { get; init; }
}

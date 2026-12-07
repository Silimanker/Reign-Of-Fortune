namespace ReignOfFortune.Models;

public sealed class SymbolDef
{
    public string Key { get; init; } = "";
    public string Name { get; init; } = "";
    public string Tier { get; init; } = "";
    public string Color { get; init; } = "";
    public double[] Pays { get; init; } = new double[3];
    public string Icon { get; init; } = "";
    public string Glyph { get; init; } = "";
    public string Note { get; init; } = "";

    public bool Scatter => Tier == Symbols.TierSpecial;

    public string IconUrl => string.IsNullOrEmpty(Icon)
        ? ""
        : $"/game/slot_machine_icons/{Icon}";

    public double PayAt(int index, double payScale, double topScale)
    {
        var value = Pays[index] * payScale;
        if (index == 2)
        {
            value *= topScale;
        }
        return Math.Round(value, 2);
    }

    public (double First, double Second, double Third) ScaledPays(
        double payScale, double topScale) =>
        (PayAt(0, payScale, topScale),
         PayAt(1, payScale, topScale),
         PayAt(2, payScale, topScale));
}

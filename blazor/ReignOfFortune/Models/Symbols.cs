namespace ReignOfFortune.Models;

public static class Symbols
{
    public const int Cols = 6;
    public const int Rows = 5;
    public const int Cells = Cols * Rows;
    public const int MaxCascades = 8;

    public const string TierRoyal = "royal";
    public const string TierLow = "low";
    public const string TierHigh = "high";
    public const string TierSpecial = "special";

    public const string PayTier8 = "8-9";
    public const string PayTier10 = "10-11";
    public const string PayTier12 = "12+";

    public const string ScatterKey = "dao_emblem";
    public const string TriggerKey = "heavenly_tribulation";
    public const string WildKey = "flying_sword";

    public const int ScatterMin = 4;
    public const double BonusMultStep = 1.0;
    public const double BonusMultCap = 5.0;
    public const int BonusRetrigger = 5;
    public const int BonusMaxSpins = 40;

    private const double ScatterMass = 0.032;

    private static readonly (string Key, double Weight)[] ScatterMix =
    {
        (ScatterKey, 21.0),
        (TriggerKey, 11.0),
    };

    private static readonly (string Key, double Weight)[] RoyalShape =
    {
        ("royal_j", 30.0), ("royal_k", 28.0),
        ("royal_q", 26.0), ("royal_a", 24.0),
    };

    private static readonly (string Key, double Weight)[] LadderShape =
    {
        ("spirit_leaf", 26.0), ("gathering_flower", 19.0),
        ("jade_bamboo", 15.0), ("demon_core", 12.0),
        ("talisman", 9.0), ("immortal_pill", 7.0),
        ("flying_sword", 5.0), ("phoenix_feather", 3.0),
    };

    public static readonly SymbolDef[] Royals =
    {
        new() { Key = "royal_j", Name = "1 Spirit Stone", Tier = TierRoyal, Color = "#737b8c",
                Pays = new[] { 0.4, 1.0, 2.5 }, Icon = "j.png",
                Note = "A single rough-cut Spirit Stone." },
        new() { Key = "royal_k", Name = "2 Spirit Stones", Tier = TierRoyal, Color = "#8a93a6",
                Pays = new[] { 0.5, 1.2, 3.0 }, Icon = "k.png",
                Note = "A pair of Spirit Stones." },
        new() { Key = "royal_q", Name = "3 Spirit Stones", Tier = TierRoyal, Color = "#a2a9b7",
                Pays = new[] { 0.6, 1.5, 4.0 }, Icon = "q.png",
                Note = "Three Spirit Stones bound in Qi." },
        new() { Key = "royal_a", Name = "4 Spirit Stones", Tier = TierRoyal, Color = "#c8cfdb",
                Pays = new[] { 0.8, 2.0, 5.0 }, Icon = "a.png",
                Note = "Four Spirit Stones — the highest of the stone tiles." },
    };

    public static readonly SymbolDef[] Ladder =
    {
        new() { Key = "spirit_leaf", Name = "Spirit Leaf", Tier = TierLow, Color = "#155e46",
                Pays = new[] { 2.5, 7.5, 20.0 }, Icon = "spirit_leaf.png",
                Note = "A common herb. Cheap, constant, comforting." },
        new() { Key = "gathering_flower", Name = "Gathering Flower", Tier = TierLow, Color = "#1a6b51",
                Pays = new[] { 4.0, 10.0, 30.0 }, Icon = "gathering_flower.png",
                Note = "Lotus that drinks ambient Qi." },
        new() { Key = "jade_bamboo", Name = "Jade Bamboo", Tier = TierLow, Color = "#1f785c",
                Pays = new[] { 5.0, 12.5, 40.0 }, Icon = "jade_bamboo.png",
                Note = "Bamboo hardened by a century of mist." },
        new() { Key = "demon_core", Name = "Demon Core", Tier = TierLow, Color = "#248567",
                Pays = new[] { 8.0, 15.0, 50.0 }, Icon = "demon_core.png",
                Note = "Cracked open from a slain beast." },
        new() { Key = "talisman", Name = "Talisman", Tier = TierHigh, Color = "#8a6414",
                Pays = new[] { 15.0, 30.0, 100.0 }, Icon = "talisman.png",
                Note = "Yellow paper, black ink, one warning." },
        new() { Key = "immortal_pill", Name = "Immortal Pill", Tier = TierHigh, Color = "#9c7219",
                Pays = new[] { 20.0, 50.0, 150.0 }, Icon = "immortal_pill.png",
                Note = "Alchemy furnace output, nine refinements." },
        new() { Key = "flying_sword", Name = "Flying Sword", Tier = TierHigh, Color = "#ae801e",
                Pays = new[] { 25.0, 100.0, 250.0 }, Icon = "flying_sword.png",
                Note = "A blade that answers to intent alone. Wild during the bonus." },
        new() { Key = "phoenix_feather", Name = "Phoenix Feather", Tier = TierHigh, Color = "#c08e23",
                Pays = new[] { 100.0, 250.0, 500.0 }, Icon = "phoenix_feather.png",
                Note = "One feather. One ash-fall. One fortune." },
    };

    public static readonly SymbolDef[] Scatters =
    {
        new() { Key = ScatterKey, Name = "Yin-Yang Emblem", Tier = TierSpecial, Color = "#5b3fa0",
                Pays = new[] { 0.0, 0.0, 0.0 }, Icon = "dao_emblem.png",
                Note = "Bonus scatter. 4 or more opens the Heavenly Tribulation." },
        new() { Key = TriggerKey, Name = "Heavenly Tribulation", Tier = TierSpecial, Color = "#6d4eb8",
                Pays = new[] { 0.0, 0.0, 0.0 }, Icon = "heavenly_tribulation.png",
                Note = "Lightning seal. Counted with the emblem." },
    };

    public static readonly SymbolDef[] All = Royals.Concat(Ladder).Concat(Scatters).ToArray();
    public static readonly SymbolDef[] PaysSymbols = Royals.Concat(Ladder).ToArray();
    public static readonly string[] GridKeys = All.Select(s => s.Key).ToArray();

    public static readonly IReadOnlyDictionary<string, SymbolDef> ByKey =
        All.ToDictionary(s => s.Key);

    public static SymbolDef Get(string key) =>
        ByKey.TryGetValue(key, out var symbol) ? symbol : Scatters[0];

    public static double[] ReelWeights(double royalMass)
    {
        var ladderMass = 1.0 - ScatterMass - royalMass;
        var raw = new Dictionary<string, double>();

        var royalSum = RoyalShape.Sum(entry => entry.Weight);
        foreach (var (key, weight) in RoyalShape)
        {
            raw[key] = royalMass * weight / royalSum;
        }

        var ladderSum = LadderShape.Sum(entry => entry.Weight);
        foreach (var (key, weight) in LadderShape)
        {
            raw[key] = ladderMass * weight / ladderSum;
        }

        var scatterSum = ScatterMix.Sum(entry => entry.Weight);
        foreach (var (key, weight) in ScatterMix)
        {
            raw[key] = ScatterMass * weight / scatterSum;
        }

        return GridKeys.Select(key => raw[key]).ToArray();
    }
}

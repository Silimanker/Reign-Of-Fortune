namespace ReignOfFortune.Models;

public sealed class Mode
{
    public string Slug { get; init; } = "";
    public string Name { get; init; } = "";
    public string Sect { get; init; } = "";
    public string Risk { get; init; } = "";
    public double Rtp { get; init; }
    public int MinStake { get; init; }
    public int MaxStake { get; init; }
    public string Description { get; init; } = "";
    public double RoyalMass { get; init; } = 0.30;
    public double PayScale { get; init; } = 1.0;
    public double TopScale { get; init; } = 1.0;

    public double SimRtp { get; init; }
    public double SimHitRate { get; init; }
    public double SimProfitRate { get; init; }
    public double SimFeatureRate { get; init; }
    public double SimAvgWin { get; init; }

    public double[] Weights => Symbols.ReelWeights(RoyalMass);

    public int DefaultStake => Math.Max(MinStake, Math.Min(100, MaxStake));

    public double Edge => Math.Round((1 - Rtp) * 100, 1);

    public double RtpPercent => Math.Round(Rtp * 100, 1);

    public double SimPercent => Math.Round(SimRtp * 100, 2);

    public double SimHitPercent => Math.Round(SimHitRate * 100, 1);

    public double SimProfitPercent => Math.Round(SimProfitRate * 100, 1);

    public string FeatureOdds => SimFeatureRate <= 0
        ? "-"
        : $"1 in {Math.Round(1 / SimFeatureRate)}";

    public string Art => $"/game/img/mode-{Slug}.jpg";
    public string Button => $"/game/buttons/{Slug}.png";
    public string Music => $"/game/audio/{Slug}.mp3";
}

public static class Modes
{
    public static readonly Mode[] All =
    {
        new()
        {
            Slug = "green-lotus", Name = "Green Lotus Hall", Sect = "Outer Sect",
            Risk = "Gentle", Rtp = 0.96, MinStake = 10, MaxStake = 500,
            Description = "Low stakes, the kindest return on the mountain. Where new " +
                          "disciples learn that fortune can be cultivated.",
            RoyalMass = 0.62700, PayScale = 1.0, TopScale = 1.0,
            SimRtp = 0.9589, SimHitRate = 0.358, SimProfitRate = 0.1439,
            SimFeatureRate = 0.0149, SimAvgWin = 2.67,
        },
        new()
        {
            Slug = "immortal-arena", Name = "Immortal Arena", Sect = "Inner Sect",
            Risk = "Bold", Rtp = 0.92, MinStake = 100, MaxStake = 10_000,
            Description = "Wider wagers and a steeper climb. Wins are rarer, but every " +
                          "one of them strikes harder than the outer hall ever could.",
            RoyalMass = 0.471155, PayScale = 1.25, TopScale = 1.0,
            SimRtp = 0.9142, SimHitRate = 0.1477, SimProfitRate = 0.0842,
            SimFeatureRate = 0.0148, SimAvgWin = 6.19,
        },
        new()
        {
            Slug = "heavens-gambit", Name = "Heaven's Gambit", Sect = "Ascension",
            Risk = "Volatile", Rtp = 0.89, MinStake = 1_000, MaxStake = 100_000,
            Description = "The highest ceiling on the mountain. The heavens rarely " +
                          "answer — but when they do, whole sects remember your name.",
            RoyalMass = 0.471257, PayScale = 1.15, TopScale = 2.5,
            SimRtp = 0.8925, SimHitRate = 0.1479, SimProfitRate = 0.0842,
            SimFeatureRate = 0.0148, SimAvgWin = 6.03,
        },
    };

    private static readonly IReadOnlyDictionary<string, Mode> BySlug =
        All.ToDictionary(mode => mode.Slug);

    public static Mode? Get(string slug) =>
        BySlug.TryGetValue(slug, out var mode) ? mode : null;

    public static Mode Default => All[0];
}

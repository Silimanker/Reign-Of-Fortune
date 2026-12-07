using System.Security.Cryptography;
using ReignOfFortune.Models;

namespace ReignOfFortune.Services;

public sealed class SlotEngine
{
    private readonly Random _rng;

    public SlotEngine()
    {
        _rng = new Random(RandomNumberGenerator.GetInt32(int.MaxValue));
    }

    public SpinResult Spin(Mode mode, decimal stake, (string Symbol, int Count)? forced = null)
    {
        var weights = mode.Weights;
        var baseGrid = forced is { } pick
            ? ForcedGrid(weights, pick.Symbol, pick.Count)
            : DrawGrid(weights);

        var chain = ResolveChain(
            baseGrid, (double)stake, weights,
            payScale: mode.PayScale, topScale: mode.TopScale);

        FeatureResult? feature = null;
        if (chain.Scatters >= Symbols.ScatterMin)
        {
            feature = PlayFeature(
                (double)stake, weights, chain.Scatters,
                payScale: mode.PayScale, topScale: mode.TopScale);
        }

        var total = chain.Total + (feature?.Total ?? 0m);
        return new SpinResult
        {
            Ok = true,
            Win = total > 0m,
            Stake = stake,
            Payout = Math.Round(total, 2, MidpointRounding.AwayFromZero),
            Scatters = chain.Scatters,
            Cascades = chain.Cascades,
            Grid = chain.FinalGrid,
            Steps = chain.Steps,
            Feature = feature,
            Forced = forced is not null,
        };
    }

    public List<string> DrawGrid(double[] weights, int count = Symbols.Cells)
    {
        var grid = new List<string>(count);
        for (var i = 0; i < count; i++)
        {
            grid.Add(Pick(weights));
        }
        return grid;
    }

    public List<string> ForcedGrid(double[] weights, string symbol, int count)
    {
        count = Math.Max(0, Math.Min(Symbols.Cells, count));

        var excluded = symbol is Symbols.ScatterKey or Symbols.TriggerKey
            ? new HashSet<string> { Symbols.ScatterKey, Symbols.TriggerKey }
            : new HashSet<string> { symbol };

        var pool = Symbols.GridKeys
            .Select((key, index) => (Key: key, Weight: weights[index]))
            .Where(entry => !excluded.Contains(entry.Key))
            .ToList();

        if (pool.Count == 0)
        {
            pool = Symbols.GridKeys
                .Select((key, index) => (Key: key, Weight: weights[index]))
                .ToList();
        }

        var keys = pool.Select(entry => entry.Key).ToArray();
        var odds = pool.Select(entry => entry.Weight).ToArray();

        var grid = new List<string>(Symbols.Cells);
        for (var i = 0; i < Symbols.Cells - count; i++)
        {
            grid.Add(Pick(keys, odds));
        }
        for (var i = 0; i < count; i++)
        {
            grid.Add(symbol);
        }

        Shuffle(grid);
        return grid;
    }

    public (List<WinLine> Wins, HashSet<int> Cells) Evaluate(
        List<string> grid, string? wild, double payScale, double topScale)
    {
        var counts = new Dictionary<string, int>();
        foreach (var key in grid)
        {
            counts[key] = counts.GetValueOrDefault(key) + 1;
        }

        var wilds = wild is not null ? counts.GetValueOrDefault(wild) : 0;
        var wins = new List<WinLine>();
        var cells = new HashSet<int>();

        foreach (var symbol in Symbols.PaysSymbols)
        {
            var own = counts.GetValueOrDefault(symbol.Key);
            var substitutes = wild is not null && wild != symbol.Key && own >= 1;
            var total = own + (substitutes ? wilds : 0);
            var tier = CountTier(total);
            if (tier is null)
            {
                continue;
            }

            var index = TierIndex(total);
            var mult = symbol.Pays[index] * payScale;
            if (index == 2)
            {
                mult *= topScale;
            }
            if (mult <= 0)
            {
                continue;
            }

            wins.Add(new WinLine
            {
                Key = symbol.Key,
                Name = symbol.Name,
                Count = total,
                Tier = tier,
                Mult = Math.Round(mult, 2),
            });

            for (var i = 0; i < grid.Count; i++)
            {
                if (grid[i] == symbol.Key || (substitutes && grid[i] == wild))
                {
                    cells.Add(i);
                }
            }
        }

        wins.Sort((a, b) => b.Mult.CompareTo(a.Mult));
        return (wins, cells);
    }

    public int ScatterCount(List<string> grid) =>
        grid.Count(key => key == Symbols.ScatterKey || key == Symbols.TriggerKey);

    public List<string> Refill(List<string> grid, HashSet<int> removed, double[] weights)
    {
        var output = new List<string>(grid);
        for (var column = 0; column < Symbols.Cols; column++)
        {
            var keep = new List<string>();
            for (var row = 0; row < Symbols.Rows; row++)
            {
                var index = row * Symbols.Cols + column;
                if (!removed.Contains(index))
                {
                    keep.Add(grid[index]);
                }
            }

            var fresh = DrawGrid(weights, Symbols.Rows - keep.Count);
            var columnCells = fresh.Concat(keep).ToList();
            for (var row = 0; row < Symbols.Rows; row++)
            {
                output[row * Symbols.Cols + column] = columnCells[row];
            }
        }
        return output;
    }

    public ChainResult ResolveChain(
        List<string> grid, double stake, double[] weights,
        double startMult = 1.0, double multCap = 1.0, string? wild = null,
        double payScale = 1.0, double topScale = 1.0)
    {
        var initial = new List<string>(grid);
        var steps = new List<CascadeStep>();
        var total = 0.0;
        var mult = startMult;
        var scatters = ScatterCount(grid);

        for (var cascade = 0; cascade < Symbols.MaxCascades; cascade++)
        {
            var (wins, cells) = Evaluate(grid, wild, payScale, topScale);
            if (wins.Count == 0)
            {
                break;
            }

            var payout = wins.Sum(win => win.Mult) * stake * mult;
            total += payout;
            steps.Add(new CascadeStep
            {
                Grid = new List<string>(grid),
                Cells = cells.OrderBy(index => index).ToList(),
                Wins = wins,
                Mult = Math.Round(mult, 2),
                Payout = Round(payout),
                Cum = Round(total),
            });

            if (mult < multCap)
            {
                mult = Math.Min(multCap, mult + Symbols.BonusMultStep);
            }

            grid = Refill(grid, cells, weights);
        }

        return new ChainResult
        {
            InitialGrid = initial,
            FinalGrid = new List<string>(grid),
            Steps = steps,
            Total = Round(total),
            Mult = mult,
            Scatters = scatters,
        };
    }

    public FeatureResult PlayFeature(
        double stake, double[] weights, int triggerCount,
        double payScale = 1.0, double topScale = 1.0)
    {
        var granted = FreeSpinsFor(triggerCount);
        var triggerPay = ScatterPay(triggerCount) * stake * payScale;
        var total = triggerPay;
        var spins = new List<FeatureSpin>();
        var queue = granted;
        var played = 0;
        var mult = 1.0;

        while (queue > 0 && played < Symbols.BonusMaxSpins)
        {
            queue--;
            played++;

            var grid = DrawGrid(weights);
            var chain = ResolveChain(
                grid, stake, weights,
                startMult: mult, multCap: Symbols.BonusMultCap,
                wild: Symbols.WildKey, payScale: payScale, topScale: topScale);

            mult = chain.Mult;
            total += (double)chain.Total;
            spins.Add(new FeatureSpin
            {
                Index = played,
                Grid = chain.InitialGrid,
                FinalGrid = chain.FinalGrid,
                Steps = chain.Steps,
                Payout = chain.Total,
                Cascades = chain.Cascades,
                Mult = chain.Mult,
            });

            if (chain.Scatters >= Symbols.ScatterMin && played < Symbols.BonusMaxSpins)
            {
                queue += Symbols.BonusRetrigger;
            }
        }

        return new FeatureResult
        {
            Count = triggerCount,
            Granted = granted,
            Played = played,
            TriggerPay = Round(triggerPay),
            Total = Round(total),
            BestMult = spins.Count > 0 ? spins.Max(spin => spin.Mult) : 1.0,
            Spins = spins,
        };
    }

    public SymbolStat[] SymbolStats(Mode mode)
    {
        var weights = mode.Weights;
        var map = Symbols.GridKeys
            .Select((key, index) => (key, weight: weights[index]))
            .ToDictionary(entry => entry.key, entry => entry.weight);

        var rows = new List<SymbolStat>();
        foreach (var symbol in Symbols.PaysSymbols)
        {
            var p = map[symbol.Key];
            var p8 = SumTier(p, 8, 9);
            var p10 = SumTier(p, 10, 11);
            var p12 = SumTier(p, 12, Symbols.Cells);

            var pays = symbol.ScaledPays(mode.PayScale, mode.TopScale);
            var ev = p8 * pays.First + p10 * pays.Second + p12 * pays.Third;

            rows.Add(new SymbolStat
            {
                Key = symbol.Key,
                Name = symbol.Name,
                Tier = symbol.Tier,
                Icon = symbol.IconUrl,
                Glyph = symbol.Glyph,
                Color = symbol.Color,
                Note = symbol.Note,
                Pays = new[] { pays.First, pays.Second, pays.Third },
                CellPct = Math.Round(p * 100, 3),
                HitPct = Math.Round((p8 + p10 + p12) * 100, 3),
                Tiers = new[]
                {
                    Math.Round(p8 * 100, 4),
                    Math.Round(p10 * 100, 4),
                    Math.Round(p12 * 100, 4),
                },
                ReturnPct = Math.Round(ev * 100, 3),
            });
        }
        return rows.ToArray();
    }

    public ScatterStat ScatterStats(Mode mode)
    {
        var weights = mode.Weights;
        var map = Symbols.GridKeys
            .Select((key, index) => (key, weight: weights[index]))
            .ToDictionary(entry => entry.key, entry => entry.weight);

        var p = map[Symbols.ScatterKey] + map[Symbols.TriggerKey];
        var trigger = BinomAtLeast(p, Symbols.Cells, Symbols.ScatterMin);

        return new ScatterStat
        {
            EmblemPct = Math.Round(map[Symbols.ScatterKey] * 100, 3),
            SealPct = Math.Round(map[Symbols.TriggerKey] * 100, 3),
            AnyPct = Math.Round(p * 100, 3),
            Odds = $"1 in {Math.Round(1 / trigger)}",
            TriggerPct = Math.Round(trigger * 100, 3),
        };
    }

    public static int FreeSpinsFor(int count) => count switch
    {
        < Symbols.ScatterMin => 0,
        4 => 10,
        5 => 15,
        6 => 20,
        _ => 25,
    };

    public static double ScatterPay(int count)
    {
        if (count < Symbols.ScatterMin)
        {
            return 0.0;
        }
        return count switch
        {
            4 => 2.0,
            5 => 5.0,
            6 => 10.0,
            _ => 25.0,
        };
    }

    public static string? CountTier(int count)
    {
        if (count < 8)
        {
            return null;
        }
        if (count <= 9)
        {
            return Symbols.PayTier8;
        }
        if (count <= 11)
        {
            return Symbols.PayTier10;
        }
        return Symbols.PayTier12;
    }

    public static int TierIndex(int count) =>
        count <= 9 ? 0 : (count <= 11 ? 1 : 2);

    private string Pick(double[] weights) => Pick(Symbols.GridKeys, weights);

    private string Pick(string[] keys, double[] weights)
    {
        var total = weights.Sum();
        var roll = _rng.NextDouble() * total;
        for (var i = 0; i < keys.Length; i++)
        {
            roll -= weights[i];
            if (roll <= 0)
            {
                return keys[i];
            }
        }
        return keys[^1];
    }

    private void Shuffle(List<string> items)
    {
        for (var i = items.Count - 1; i > 0; i--)
        {
            var j = _rng.Next(i + 1);
            (items[i], items[j]) = (items[j], items[i]);
        }
    }

    private static double SumTier(double p, int low, int high)
    {
        var sum = 0.0;
        for (var count = low; count <= high; count++)
        {
            sum += BinomTier(p, count, Symbols.Cells);
        }
        return sum;
    }

    private static double BinomTier(double p, int count, int n)
    {
        if (p <= 0)
        {
            return 0.0;
        }
        return Comb(n, count) * Math.Pow(p, count) * Math.Pow(1 - p, n - count);
    }

    private static double BinomAtLeast(double p, int n, int low)
    {
        if (p <= 0)
        {
            return 0.0;
        }
        if (p >= 1)
        {
            return 1.0;
        }

        var keep = Comb(n, low) * Math.Pow(p, low) * Math.Pow(1 - p, n - low);
        var prob = keep;
        for (var k = low; k < n; k++)
        {
            keep *= (double)(n - k) / (k + 1) * p / (1 - p);
            prob += keep;
        }
        return Math.Min(prob, 1.0);
    }

    private static double Comb(int n, int k)
    {
        if (k < 0 || k > n)
        {
            return 0.0;
        }
        if (k > n - k)
        {
            k = n - k;
        }

        var result = 1.0;
        for (var i = 1; i <= k; i++)
        {
            result = result * (n - k + i) / i;
        }
        return result;
    }

    private static decimal Round(double value) =>
        Math.Round((decimal)value, 2, MidpointRounding.AwayFromZero);
}

public sealed class ChainResult
{
    public List<string> InitialGrid { get; init; } = new();
    public List<string> FinalGrid { get; init; } = new();
    public List<CascadeStep> Steps { get; init; } = new();
    public decimal Total { get; init; }
    public double Mult { get; init; }
    public int Scatters { get; init; }
    public int Cascades => Steps.Count;
}

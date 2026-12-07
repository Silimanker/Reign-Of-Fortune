using ReignOfFortune.Models;

namespace ReignOfFortune.Services;

public sealed class GameService
{
    private const int FavorMax = 100;
    private const int FavorStep = 8;
    private const decimal FavorBonus = 0.25m;

    private readonly SlotEngine _engine;
    private readonly SupabaseClient _api;
    private readonly SessionState _session;

    public GameService(SlotEngine engine, SupabaseClient api, SessionState session)
    {
        _engine = engine;
        _api = api;
        _session = session;
    }

    public async Task<SpinResult> SpinAsync(
        Mode mode, decimal stake, (string Symbol, int Count)? forced = null)
    {
        var profile = _session.Profile
            ?? throw new SupabaseException("Sign in first.");

        stake = decimal.Round(stake, 2, MidpointRounding.AwayFromZero);
        if (stake <= 0)
        {
            throw new SupabaseException("Stake must be greater than zero.");
        }
        if (stake < mode.MinStake || stake > mode.MaxStake)
        {
            throw new SupabaseException(
                $"{mode.Name} takes {mode.MinStake:N0} to {mode.MaxStake:N0} Spirit Stones.");
        }
        if (stake > profile.SpiritStones)
        {
            throw new SupabaseException("Your wallet cannot cover that stake.");
        }

        var favorWasFull = profile.FortuneFavor >= FavorMax;
        var result = _engine.Spin(mode, stake, forced);

        var favorBoost = result.Win && favorWasFull
            ? decimal.Round(result.Payout * FavorBonus, 2, MidpointRounding.AwayFromZero)
            : 0m;
        var payout = result.Payout + favorBoost;

        result.Stake = stake;
        result.Payout = payout;
        result.FavorBoost = favorBoost;

        var triggerPay = result.Feature is null
            ? 0m
            : Math.Min(payout, result.Feature.TriggerPay);
        var regularPay = payout - triggerPay;
        var testTag = forced is null ? "" : " (test)";

        var entries = new List<object>
        {
            new
            {
                kind = "stake",
                status = "done",
                amount = -stake,
                note = $"{mode.Name} – spin{testTag}",
            },
        };

        if (regularPay > 0)
        {
            entries.Add(new
            {
                kind = "win",
                status = "done",
                amount = regularPay,
                note = WinNote(mode, result, testTag),
            });
        }

        if (triggerPay > 0 && result.Feature is not null)
        {
            entries.Add(new
            {
                kind = "bonus",
                status = "done",
                amount = triggerPay,
                note = $"Heavenly Tribulation – {result.Feature.Count} scatters",
            });
        }

        var balance = await _api.RecordSpinAsync(
            mode,
            stake,
            payout,
            result.Win,
            result.Cascades + (result.Feature?.Spins.Sum(spin => spin.Cascades) ?? 0),
            result.Feature?.Granted ?? 0,
            result.Feature is null ? "" : "heavenly_tribulation",
            entries);

        var favor = result.Win || favorWasFull
            ? 0
            : Math.Min(FavorMax, profile.FortuneFavor + FavorStep);

        _session.ApplyBalance(balance, favor);

        result.Balance = balance;
        result.FortuneFavor = favor;
        result.Message = BuildMessage(result, favorWasFull);
        return result;
    }

    public async Task TopUpAsync(decimal amount, string method, string account)
    {
        var lastFour = LastFour(account);
        if (lastFour.Length < 4)
        {
            throw new SupabaseException(
                "Enter the mobile number or bank account you are paying from.");
        }

        var balance = await _api.TopUpAsync(amount, method, lastFour);
        _session.SetBalance(balance);
    }

    public async Task CashOutAsync(
        decimal amount, string method, string account, string holder)
    {
        if (holder.Trim().Length < 2)
        {
            throw new SupabaseException("Enter the full name on the receiving account.");
        }

        var lastFour = LastFour(account);
        if (lastFour.Length < 4)
        {
            throw new SupabaseException("Enter a valid mobile number or bank account number.");
        }

        var balance = await _api.CashOutAsync(amount, method, lastFour, holder.Trim());
        _session.SetBalance(balance);
    }

    public async Task ResetAsync()
    {
        var balance = await _api.ResetAsync();
        _session.ApplyBalance(balance, 0);
        if (_session.Profile is not null)
        {
            _session.Profile.TermsAcceptedAt = null;
        }
    }

    public async Task UpdateNameAsync(string name)
    {
        if (name.Trim().Length < 2)
        {
            throw new SupabaseException("Enter a name of at least two characters.");
        }

        await _api.UpdateNameAsync(name.Trim());
        _session.SetName(name.Trim());
    }

    public static string LastFour(string account)
    {
        var digits = new string(account.Where(char.IsDigit).ToArray());
        return digits.Length >= 4 ? digits[^4..] : "";
    }

    private static string WinNote(Mode mode, SpinResult result, string testTag)
    {
        var parts = new List<string> { mode.Name };
        if (result.Cascades > 0)
        {
            parts.Add($"{result.Cascades} cascade{(result.Cascades == 1 ? "" : "s")}");
        }
        if (result.Feature is not null)
        {
            parts.Add($"Heavenly Tribulation ×{result.Feature.Played} spins");
        }
        return string.Join(" – ", parts) + testTag;
    }

    private static string BuildMessage(SpinResult result, bool favorWasFull)
    {
        string message;
        if (result.Win)
        {
            if (result.Feature is not null)
            {
                message = $"Heavenly Tribulation! {result.Feature.Granted} free spins, " +
                          $"best multiplier {result.Feature.BestMult:0.0}×.";
            }
            else if (result.Cascades > 1)
            {
                message = $"{result.Cascades} cascades — fortune builds on fortune.";
            }
            else
            {
                message = "The mountain yields its bounty.";
            }
        }
        else if (result.Scatters >= 2)
        {
            message = $"{result.Scatters} seals glow — one more and the gates open.";
        }
        else
        {
            message = "The cultivator endures.";
        }

        if (favorWasFull && result.Win)
        {
            message += " Heaven's Favor answers the streak.";
        }

        return message;
    }
}

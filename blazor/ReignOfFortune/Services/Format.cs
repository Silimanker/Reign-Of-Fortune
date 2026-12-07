using System.Globalization;

namespace ReignOfFortune.Services;

public static class Format
{
    private static readonly CultureInfo Ph = CultureInfo.GetCultureInfo("en-PH");

    public static string Money(decimal value) =>
        value.ToString("N2", Ph);

    public static string Compact(decimal value)
    {
        var number = (double)value;
        var abs = Math.Abs(number);
        if (abs >= 1_000_000_000)
        {
            return (number / 1_000_000_000).ToString("0.00", Ph) + "B";
        }
        if (abs >= 1_000_000)
        {
            return (number / 1_000_000).ToString("0.00", Ph) + "M";
        }
        return decimal.Truncate(value) == value
            ? value.ToString("N0", Ph)
            : Money(value);
    }

    public static string Exact(decimal value) => value.ToString("N0", Ph) + " SS";

    public static string Multiplier(double value) =>
        "×" + value.ToString("0.0", Ph);
}

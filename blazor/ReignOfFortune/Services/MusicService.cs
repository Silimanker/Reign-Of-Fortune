namespace ReignOfFortune.Services;

public sealed class MusicService
{
    public string Src { get; private set; } = "game/audio/landing_page.mp3";
    public string Label { get; private set; } = "Landing theme";

    public event Action? Changed;

    public void Set(string src, string label)
    {
        if (Src == src && Label == label)
        {
            return;
        }
        Src = src;
        Label = label;
        Changed?.Invoke();
    }

    public void Clear() => Set("", "");
}

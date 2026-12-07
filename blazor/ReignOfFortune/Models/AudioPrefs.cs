using System.Text.Json.Serialization;

namespace ReignOfFortune.Models;

public sealed class AudioPrefs
{
    [JsonPropertyName("musicVolume")]
    public double MusicVolume { get; set; } = 0.22;

    [JsonPropertyName("sfxVolume")]
    public double SfxVolume { get; set; } = 0.9;

    [JsonPropertyName("musicMuted")]
    public bool MusicMuted { get; set; }

    [JsonPropertyName("sfxMuted")]
    public bool SfxMuted { get; set; }
}

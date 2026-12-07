using Microsoft.JSInterop;
using ReignOfFortune.Models;

namespace ReignOfFortune.Services;

public sealed class AudioInterop
{
    private readonly IJSRuntime _js;

    public AudioInterop(IJSRuntime js)
    {
        _js = js;
    }

    public async Task SetTrackAsync(string src, string label)
    {
        try
        {
            await _js.InvokeVoidAsync("rofAudio.setTrack", src, label);
        }
        catch (JSDisconnectedException)
        {
        }
    }

    public async Task RefreshAsync()
    {
        try
        {
            await _js.InvokeVoidAsync("rofAudio.refresh");
        }
        catch (JSDisconnectedException)
        {
        }
    }

    public async Task<AudioPrefs> GetPrefsAsync()
    {
        try
        {
            return await _js.InvokeAsync<AudioPrefs>("rofAudio.readPrefs");
        }
        catch (JSDisconnectedException)
        {
            return new AudioPrefs();
        }
    }

    public async Task SetMusicVolumeAsync(double value) =>
        await SafeAsync("rofAudio.setMusicVolume", value);

    public async Task SetSfxVolumeAsync(double value) =>
        await SafeAsync("rofAudio.setSfxVolume", value);

    public async Task ToggleMusicAsync() =>
        await SafeAsync("rofAudio.toggleMusic");

    public async Task ToggleSfxAsync() =>
        await SafeAsync("rofAudio.toggleSfx");

    public async Task PreviewSfxAsync() =>
        await SafeAsync("ROF_SFX.preview");

    public async Task SpinAsync() => await SafeAsync("ROF_SFX.spin");

    public async Task LockAsync(int column) =>
        await SafeAsync("ROF_SFX.lock", column);

    public async Task MatchAsync(IEnumerable<WinLine> wins) =>
        await SafeAsync("ROF_SFX.match",
            wins.Select(win => new { tier = win.Tier }).ToArray());

    public async Task ThunderAsync() => await SafeAsync("ROF_SFX.thunder");

    public async Task PopupAsync(string key) =>
        await SafeAsync("ROF_SFX.popup", key);

    public async Task InvokeAsync(string key) =>
        await SafeAsync("ROF_SFX.invoke", key);

    private async Task SafeAsync(string identifier, params object?[] args)
    {
        try
        {
            await _js.InvokeVoidAsync(identifier, args);
        }
        catch (JSDisconnectedException)
        {
        }
    }
}

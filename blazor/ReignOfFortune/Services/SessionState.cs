using ReignOfFortune.Models;

namespace ReignOfFortune.Services;

public sealed class SessionState
{
    private readonly SupabaseClient _api;

    public SessionState(SupabaseClient api)
    {
        _api = api;
    }

    public Profile? Profile { get; private set; }
    public AppUser? User => _api.User;
    public bool IsSignedIn => _api.IsSignedIn && Profile is not null;
    public bool IsAuthenticated => _api.IsSignedIn;
    public bool TermsAccepted => Profile?.TermsAccepted ?? false;

    public event Action? Changed;

    public async Task InitializeAsync()
    {
        if (!await _api.RestoreAsync())
        {
            return;
        }

        Profile = await _api.GetProfileAsync();
        Notify();
    }

    public async Task SignInAsync(string email, string password)
    {
        await _api.SignInAsync(email, password);
        await LoadProfileAsync();
    }

    public async Task SignUpAsync(string email, string password, string name)
    {
        await _api.SignUpAsync(email, password, name);
        await LoadProfileAsync();
    }

    public async Task SignOutAsync()
    {
        await _api.SignOutAsync();
        Profile = null;
        Notify();
    }

    public async Task LoadProfileAsync()
    {
        Profile = await _api.GetProfileAsync();
        Notify();
    }

    public async Task AcceptTermsAsync()
    {
        await _api.AcceptTermsAsync();
        if (Profile is not null)
        {
            Profile.TermsAcceptedAt = DateTimeOffset.UtcNow;
        }
        Notify();
    }

    public void ApplyBalance(decimal balance, int favor)
    {
        if (Profile is null)
        {
            return;
        }
        Profile.SpiritStones = balance;
        Profile.FortuneFavor = favor;
        Notify();
    }

    public void SetBalance(decimal balance)
    {
        if (Profile is null)
        {
            return;
        }
        Profile.SpiritStones = balance;
        Notify();
    }

    public void SetName(string name)
    {
        if (Profile is not null)
        {
            Profile.Name = name;
        }
        Notify();
    }

    private void Notify() => Changed?.Invoke();
}

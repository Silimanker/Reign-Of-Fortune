using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.Extensions.Configuration;
using Microsoft.JSInterop;
using ReignOfFortune.Models;

namespace ReignOfFortune.Services;

public sealed class SupabaseException : Exception
{
    public HttpStatusCode Status { get; }

    public SupabaseException(string message, HttpStatusCode status = HttpStatusCode.BadRequest)
        : base(message)
    {
        Status = status;
    }
}

public sealed class SupabaseClient
{
    private const string StorageKey = "rof:session";

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    private readonly HttpClient _http;
    private readonly IJSRuntime _js;
    private readonly string _anonKey;
    private readonly string _baseUrl;

    private StoredSession? _stored;

    public SupabaseClient(HttpClient http, IConfiguration config, IJSRuntime js)
    {
        _http = http;
        _js = js;
        _baseUrl = (config["Supabase:Url"] ?? "").TrimEnd('/');
        _anonKey = config["Supabase:Key"] ?? "";

        if (string.IsNullOrWhiteSpace(_baseUrl) || string.IsNullOrWhiteSpace(_anonKey))
        {
            throw new InvalidOperationException(
                "Supabase:Url and Supabase:Key must be set in wwwroot/appsettings.json.");
        }
    }

    public AppUser? User => _stored?.User;
    public bool IsSignedIn => _stored is not null && !string.IsNullOrEmpty(_stored.AccessToken);

    public async Task<bool> RestoreAsync()
    {
        var raw = await ReadStorageAsync();
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        try
        {
            _stored = JsonSerializer.Deserialize<StoredSession>(raw, JsonOptions);
        }
        catch (JsonException)
        {
            _stored = null;
        }

        if (_stored is null)
        {
            await ClearStorageAsync();
            return false;
        }

        if (NeedsRefresh())
        {
            try
            {
                await RefreshAsync();
            }
            catch
            {
                await ClearLocalAsync();
                return false;
            }
        }

        return IsSignedIn;
    }

    public async Task<AppUser> SignUpAsync(string email, string password, string name)
    {
        var payload = new
        {
            email,
            password,
            data = new { name },
        };

        using var request = NewRequest(HttpMethod.Post, "/auth/v1/signup");
        request.Content = JsonContent(payload);
        var response = await _http.SendAsync(request);
        var body = await response.Content.ReadAsStringAsync();

        if (!response.IsSuccessStatusCode)
        {
            throw Failure(response.StatusCode, body, "Could not create the account.");
        }

        var session = TryDeserialize<AuthSession>(body);
        if (session is null || string.IsNullOrEmpty(session.AccessToken))
        {
            await SignInAsync(email, password);
            return User!;
        }

        await PersistAsync(session);
        return User!;
    }

    public async Task<AppUser> SignInAsync(string email, string password)
    {
        var payload = new { email, password };
        using var request = NewRequest(
            HttpMethod.Post, "/auth/v1/token?grant_type=password");
        request.Content = JsonContent(payload);

        var response = await _http.SendAsync(request);
        var body = await response.Content.ReadAsStringAsync();

        if (!response.IsSuccessStatusCode)
        {
            throw Failure(response.StatusCode, body, "Email or password is incorrect.");
        }

        var session = TryDeserialize<AuthSession>(body)
            ?? throw new SupabaseException("The realm returned no session.");

        await PersistAsync(session);
        return User!;
    }

    public async Task SignOutAsync()
    {
        if (IsSignedIn)
        {
            try
            {
                using var request = NewRequest(HttpMethod.Post, "/auth/v1/logout");
                request.Headers.Authorization =
                    new AuthenticationHeaderValue("Bearer", _stored!.AccessToken);
                await _http.SendAsync(request);
            }
            catch
            {
                // Local sign-out still proceeds when the network is unavailable.
            }
        }
        await ClearLocalAsync();
    }

    public async Task<Profile?> GetProfileAsync()
    {
        var user = RequireUser();
        var rows = await GetAsync<List<Profile>>(
            $"/rest/v1/profiles?select=*&id=eq.{Uri.EscapeDataString(user.Id)}");
        return rows.FirstOrDefault();
    }

    public async Task<List<LedgerEntry>> GetLedgerAsync(int limit = 60)
    {
        return await GetAsync<List<LedgerEntry>>(
            $"/rest/v1/ledger_entries?select=*&order=created_at.desc&limit={limit}");
    }

    public async Task<List<RoundRecord>> GetRoundsAsync(string? modeSlug = null, int limit = 8)
    {
        var filter = string.IsNullOrWhiteSpace(modeSlug)
            ? ""
            : $"&mode_slug=eq.{Uri.EscapeDataString(modeSlug)}";
        return await GetAsync<List<RoundRecord>>(
            $"/rest/v1/game_rounds?select=*&order=created_at.desc{filter}&limit={limit}");
    }

    public async Task AcceptTermsAsync()
    {
        await RpcAsync<object>("rof_accept_terms", new { });
    }

    public async Task UpdateNameAsync(string name)
    {
        await RpcAsync<object>("rof_update_name", new { p_name = name });
    }

    public async Task<decimal> TopUpAsync(
        decimal amount, string method, string lastFour)
    {
        return await RpcAsync<decimal>("rof_topup", new
        {
            p_amount = amount,
            p_method = method,
            p_last4 = lastFour,
        });
    }

    public async Task<decimal> CashOutAsync(
        decimal amount, string method, string lastFour, string holder)
    {
        return await RpcAsync<decimal>("rof_cashout", new
        {
            p_amount = amount,
            p_method = method,
            p_last4 = lastFour,
            p_holder = holder,
        });
    }

    public async Task<decimal> RecordSpinAsync(
        Mode mode, decimal stake, decimal payout, bool isWin,
        int cascades, int freeSpins, string feature, IEnumerable<object> entries)
    {
        return await RpcAsync<decimal>("rof_record_spin", new
        {
            p_mode_slug = mode.Slug,
            p_mode_name = mode.Name,
            p_stake = stake,
            p_payout = payout,
            p_is_win = isWin,
            p_cascades = cascades,
            p_free_spins = freeSpins,
            p_feature = feature,
            p_entries = entries,
        });
    }

    public async Task<decimal> ResetAsync()
    {
        return await RpcAsync<decimal>("rof_reset", new { });
    }

    public async Task UpdatePasswordAsync(string password)
    {
        await EnsureTokenAsync();
        using var request = NewRequest(HttpMethod.Put, "/auth/v1/user");
        request.Headers.Authorization =
            new AuthenticationHeaderValue("Bearer", _stored!.AccessToken);
        request.Content = JsonContent(new { password });

        var response = await _http.SendAsync(request);
        var body = await response.Content.ReadAsStringAsync();
        if (!response.IsSuccessStatusCode)
        {
            throw Failure(response.StatusCode, body, "Could not change the password.");
        }
    }

    public async Task DeleteAccountAsync()
    {
        await RpcAsync<object>("rof_delete_account", new { });
        await ClearLocalAsync();
    }

    private async Task<T> GetAsync<T>(string path)
    {
        await EnsureTokenAsync();
        using var request = NewRequest(HttpMethod.Get, path);
        request.Headers.Authorization =
            new AuthenticationHeaderValue("Bearer", _stored!.AccessToken);

        var response = await _http.SendAsync(request);
        var body = await response.Content.ReadAsStringAsync();
        if (!response.IsSuccessStatusCode)
        {
            throw Failure(response.StatusCode, body, "Could not load data from the realm.");
        }

        return JsonSerializer.Deserialize<T>(body, JsonOptions)
            ?? throw new SupabaseException("The realm returned an empty response.");
    }

    private async Task<T> RpcAsync<T>(string name, object payload)
    {
        await EnsureTokenAsync();
        using var request = NewRequest(HttpMethod.Post, $"/rest/v1/rpc/{name}");
        request.Headers.Authorization =
            new AuthenticationHeaderValue("Bearer", _stored!.AccessToken);
        request.Content = JsonContent(payload);

        var response = await _http.SendAsync(request);
        var body = await response.Content.ReadAsStringAsync();
        if (!response.IsSuccessStatusCode)
        {
            throw Failure(response.StatusCode, body, "The realm refused that request.");
        }

        if (typeof(T) == typeof(object))
        {
            return default!;
        }

        return JsonSerializer.Deserialize<T>(body, JsonOptions)
            ?? throw new SupabaseException("The realm returned an empty response.");
    }

    private async Task EnsureTokenAsync()
    {
        if (!IsSignedIn)
        {
            throw new SupabaseException("Sign in first.", HttpStatusCode.Unauthorized);
        }

        if (NeedsRefresh())
        {
            await RefreshAsync();
        }
    }

    private async Task RefreshAsync()
    {
        if (_stored is null || string.IsNullOrEmpty(_stored.RefreshToken))
        {
            throw new SupabaseException("The session expired. Sign in again.",
                HttpStatusCode.Unauthorized);
        }

        var payload = new { refresh_token = _stored.RefreshToken };
        using var request = NewRequest(
            HttpMethod.Post, "/auth/v1/token?grant_type=refresh_token");
        request.Content = JsonContent(payload);

        var response = await _http.SendAsync(request);
        var body = await response.Content.ReadAsStringAsync();
        if (!response.IsSuccessStatusCode)
        {
            throw Failure(response.StatusCode, body, "The session expired. Sign in again.");
        }

        var session = TryDeserialize<AuthSession>(body)
            ?? throw new SupabaseException("The realm returned no session.");
        await PersistAsync(session);
    }

    private async Task PersistAsync(AuthSession session)
    {
        _stored = new StoredSession
        {
            AccessToken = session.AccessToken,
            RefreshToken = session.RefreshToken,
            ExpiresAt = DateTimeOffset.UtcNow.ToUnixTimeSeconds() + Math.Max(60, session.ExpiresIn),
            User = session.User ?? _stored?.User,
        };

        var json = JsonSerializer.Serialize(_stored, JsonOptions);
        await _js.InvokeVoidAsync("localStorage.setItem", StorageKey, json);
    }

    private bool NeedsRefresh() =>
        _stored is not null &&
        _stored.ExpiresAt - 30 <= DateTimeOffset.UtcNow.ToUnixTimeSeconds();

    private AppUser RequireUser() =>
        User ?? throw new SupabaseException("Sign in first.", HttpStatusCode.Unauthorized);

    private async Task ClearLocalAsync()
    {
        _stored = null;
        await ClearStorageAsync();
    }

    private async Task ClearStorageAsync()
    {
        try
        {
            await _js.InvokeVoidAsync("localStorage.removeItem", StorageKey);
        }
        catch (JSDisconnectedException)
        {
        }
    }

    private async Task<string?> ReadStorageAsync()
    {
        try
        {
            return await _js.InvokeAsync<string?>("localStorage.getItem", StorageKey);
        }
        catch (JSDisconnectedException)
        {
            return null;
        }
    }

    private HttpRequestMessage NewRequest(HttpMethod method, string path)
    {
        var request = new HttpRequestMessage(method, _baseUrl + path);
        request.Headers.Add("apikey", _anonKey);
        request.Headers.Add("Accept", "application/json");
        return request;
    }

    private static StringContent JsonContent(object payload) =>
        new(JsonSerializer.Serialize(payload, JsonOptions), Encoding.UTF8, "application/json");

    private static T? TryDeserialize<T>(string body)
    {
        try
        {
            return JsonSerializer.Deserialize<T>(body, JsonOptions);
        }
        catch (JsonException)
        {
            return default;
        }
    }

    private static SupabaseException Failure(
        HttpStatusCode status, string body, string fallback)
    {
        var message = fallback;
        try
        {
            using var doc = JsonDocument.Parse(body);
            var root = doc.RootElement;
            foreach (var key in new[] { "msg", "error_description", "message", "error" })
            {
                if (root.TryGetProperty(key, out var value) &&
                    value.ValueKind == JsonValueKind.String &&
                    !string.IsNullOrWhiteSpace(value.GetString()))
                {
                    message = value.GetString()!;
                    break;
                }
            }
        }
        catch (JsonException)
        {
        }

        return new SupabaseException(message, status);
    }
}

public sealed class StoredSession
{
    [JsonPropertyName("access_token")]
    public string AccessToken { get; set; } = "";

    [JsonPropertyName("refresh_token")]
    public string RefreshToken { get; set; } = "";

    [JsonPropertyName("expires_at")]
    public long ExpiresAt { get; set; }

    [JsonPropertyName("user")]
    public AppUser? User { get; set; }
}

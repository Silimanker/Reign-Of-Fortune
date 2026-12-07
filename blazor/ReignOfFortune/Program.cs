using Microsoft.AspNetCore.Components.Web;
using Microsoft.AspNetCore.Components.WebAssembly.Hosting;
using ReignOfFortune;
using ReignOfFortune.Services;

var builder = WebAssemblyHostBuilder.CreateDefault(args);
builder.RootComponents.Add<App>("#app");
builder.RootComponents.Add<HeadOutlet>("head::after");

builder.Services.AddScoped(_ => new HttpClient());
builder.Services.AddScoped<SupabaseClient>();
builder.Services.AddScoped<SessionState>();
builder.Services.AddScoped<SlotEngine>();
builder.Services.AddScoped<GameService>();
builder.Services.AddScoped<ToastService>();
builder.Services.AddScoped<MusicService>();
builder.Services.AddScoped<AudioInterop>();

var host = builder.Build();

var session = host.Services.GetRequiredService<SessionState>();
try
{
    await session.InitializeAsync();
}
catch
{
    // A missing or expired session simply starts signed out.
}

await host.RunAsync();

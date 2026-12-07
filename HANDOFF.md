# Reign of Fortune — Blazor WASM + Supabase Handoff

_Last updated: 2026-12-07_

This document hands off the port of **Reign of Fortune** from a Django-rendered
frontend to a **Blazor WebAssembly** client backed directly by **Supabase**
(Auth + Postgres + PostgREST + RLS), deployed as a static site on Vercel.

---

## 1. Why this shape

The course rubric grades four things:

| Weight | Criterion | How this build satisfies it |
| --- | --- | --- |
| 30% | UI/UX | Reuses the existing Tailwind parchment/gold design in Razor; responsive; async loading states, validation, toasts |
| 30% | Code quality | Razor components + `Models/` + `Services/`; `async/await`; env-based config; no secrets committed |
| 25% | Supabase | Live Supabase project; `profiles`/`ledger_entries`/`game_rounds` tables; **anon/publishable key** in the browser; **RLS** on every table; atomic RPCs for wallet mutations |
| 15% | Deployment | Static Blazor WASM at the **site root** on Vercel with SPA fallback so refreshing `/play/green-lotus` does not 404 |

The old Django app remains in the repo as a reference/fallback but is **no
longer in the deployed request path**. The deployed app is pure Blazor WASM.

---

## 2. Current state

### Supabase — live and verified
- Project URL: `https://ehlprkjwqtoimmlcqqor.supabase.co`
- Public key: `sb_publishable_IKhyqLut1ZpwQZcafcoU1g_ArMqm2r5` (safe to ship;
  RLS is the boundary — the `service_role` key must never be committed).
- Schema applied from `supabase/schema.sql`:
  - `profiles` — one row per `auth.users` user; name, spirit stones, favor, ToS.
  - `ledger_entries` — wallet ledger (topup/cashout/stake/win/bonus/adjust).
  - `game_rounds` — one row per spin (mode, stake, payout, cascades, feature).
- RLS enabled on all three tables; each policy is scoped to `auth.uid()`.
- Atomic RPCs (all `security invoker`, so RLS still applies):
  `rof_accept_terms`, `rof_update_name`, `rof_topup`, `rof_cashout`,
  `rof_record_spin`, `rof_reset`.
- `rof_handle_new_user` trigger creates the profile + ₱5,000 welcome ledger row
  on signup and auto-confirms the email (so the demo does not require inbox
  verification).
- Verified live: signup → profile created, login → JWT issued,
  `GET /rest/v1/profiles` with JWT → 200, `rpc/rof_topup` → balance updated.

### Blazor — under construction
- Project: `blazor/ReignOfFortune/` (`dotnet new blazorwasm`, `net10.0`).
- Stock template pages removed; Bootstrap removed.
- Django's compiled `app.css`, fonts, audio, images, buttons, slot icons copied
  into `wwwroot/` so the visual design is preserved.
- Remaining: Razor pages, C# services, C# slot engine, animation, publish.

### Django — legacy, unchanged
- Full engine/wallet still exists and its tests pass; kept for reference only.

---

## 3. Target architecture

```
Browser (static files from Vercel)
  │
  ├─ Blazor WASM (C# in the browser)
  │    ├─ Supabase Auth        /auth/v1/*
  │    ├─ PostgREST reads      /rest/v1/profiles, ledger_entries, game_rounds
  │    └─ RPC wallet writes    /rest/v1/rpc/rof_*
  │
  └─ Supabase (Postgres + Auth + RLS)
```

- The slot outcome is computed in C# in the browser (client-authoritative RNG).
  This is acceptable for the demo; the wallet mutation still goes through
  `rof_record_spin`, which validates the stake against the balance and writes
  the ledger + round atomically.
- No CORS problems: Supabase allows browser calls with the public key.

---

## 4. Supabase data model

### `profiles`
`id uuid PK → auth.users`, `name`, `spirit_stones numeric(12,2)`,
`fortune_favor int`, `terms_accepted_at`, `created_at`, `updated_at`.

### `ledger_entries`
`id`, `user_id → profiles`, `kind` (`topup|cashout|stake|win|bonus|adjust`),
`status` (`done|pending`), `amount`, `balance_after`, `note`, `created_at`.

### `game_rounds`
`id`, `user_id → profiles`, `mode_slug`, `mode_name`, `stake`, `payout`,
`is_win`, `cascades`, `free_spins_won`, `feature`, `created_at`.

### RPCs
| RPC | Purpose |
| --- | --- |
| `rof_accept_terms()` | Stamp `terms_accepted_at` once |
| `rof_update_name(text)` | Rename cultivator (≥2 chars) |
| `rof_topup(amount, method, last4)` | Validate 100–100,000, credit, ledger |
| `rof_cashout(amount, method, last4, holder)` | Validate ≥100 and ≤balance, debit, pending ledger |
| `rof_record_spin(...)` | Apply stake/win/bonus entries atomically, update favor, insert round |
| `rof_reset()` | Demo reset to 5,000 SS and clean ledger/rounds |

---

## 5. Blazor project layout

```
blazor/ReignOfFortune/
  Program.cs                 DI: SupabaseClient, SessionState, SlotEngine, ToastService, AudioInterop
  App.razor                  Router + layouts
  _Imports.razor
  Layout/
    MainLayout.razor         shell: header, nav, music dock, toasts
    BareLayout.razor         landing/auth (no chrome)
  Models/
    Mode.cs, SymbolDef.cs, SpinResult.cs, Profile.cs, LedgerEntry.cs, Paytable.cs
  Services/
    SupabaseClient.cs        Auth (signup/login/refresh/logout) + PostgREST + RPC
    SessionState.cs          current session/profile; change notifications
    SlotEngine.cs            C# port of game/engine/{symbols,outcomes}.py
    ToastService.cs          in-app notifications
    AudioInterop.cs          JS interop for audio/music/sfx
  Pages/
    Landing.razor            "/"        hero + sign in/up + ToS
    Menu.razor               "/menu"    Sanctum
    Modes.razor              "/play"    Trials
    Slot.razor               "/play/{slug}"  the slot machine
    Paytable.razor           "/paytable"
    Wallet.razor             "/ring"
    TopUp.razor              "/topup"
    Settings.razor           "/settings"
  Shared/
    MusicDock.razor, ToastHost.razor, WinPopup.razor, TermsGate.razor
  wwwroot/
    index.html, css/app.css, fonts/, game/{audio,img,buttons,slot_machine_icons}/
    js/{audio,music,sfx}.js
```

---

## 6. Engine port notes

`SlotEngine.cs` mirrors `game/engine/symbols.py` + `outcomes.py`:

- 6×5 grid, 30 cells, max 8 cascades.
- Symbols and pay scales copied verbatim (royals, herbs, treasures, scatters).
- `Evaluate`, `Refill`, `ResolveChain`, `PlayFeature`, `Spin` ported 1:1.
- Wild (`flying_sword`) only substitutes during the free-spin feature.
- Free spins: 4/5/6/7+ scatters → 10/15/20/25 spins; retrigger +5; multiplier
  steps +1 up to ×5.
- Favor: +8% per losing spin, reset on win; at 100% a win pays +25%.

The C# result is serialised into the same JSON shape the old JS animation
expected, so the Razor page can animate it directly.

---

## 7. Deployment (Vercel static)

- Build: `dotnet publish blazor/ReignOfFortune -c Release -o publish`
- Vercel serves `publish/wwwroot` as the static root.
- `vercel.json` uses filesystem-first routing with an SPA fallback:
  ```json
  {
    "buildCommand": "dotnet publish blazor/ReignOfFortune -c Release -o publish",
    "outputDirectory": "publish/wwwroot",
    "routes": [
      { "handle": "filesystem" },
      { "src": "/.*", "dest": "/index.html" }
    ]
  }
  ```
- Refreshing any sub-route (`/play/green-lotus`, `/ring`, …) returns
  `index.html`, so Blazor's client router resolves it instead of 404ing.

---

## 8. Security notes

- The **publishable/anon key** is public by design and is the only Supabase key
  in the client. It grants nothing beyond what RLS allows.
- The `service_role` key is never used by the client and must never be committed.
- Every table has RLS; policies compare `auth.uid()` to the row owner.
- Wallet mutations run through `security invoker` RPCs, so RLS applies and a
  user can only touch their own rows.
- The slot RNG is client-side for the demo. A production build would move
  outcome generation into a Supabase Edge Function or DB function and have the
  client only animate the returned result.

---

## 9. Build / run

```powershell
# from repo root
dotnet build blazor/ReignOfFortune
dotnet run --project blazor/ReignOfFortune
# publish for Vercel
dotnet publish blazor/ReignOfFortune -c Release -o publish
```

Supabase config lives in `blazor/ReignOfFortune/wwwroot/appsettings.json`
(URL + publishable key — both public).

---

## 10. Remaining checklist

- [x] Supabase schema, RLS, RPCs, triggers applied and verified live
- [x] Email auto-confirm on signup
- [x] C# models + SupabaseClient + SessionState + ToastService + AudioInterop
- [x] C# SlotEngine port
- [x] Razor pages + layouts + shared components
- [x] Slot animation in C#
- [x] Copy assets, rewrite `index.html`, set `<base href="/">`
- [x] Publish + `vercel.json` SPA fallback
- [x] Browser smoke test (auth, spin, wallet, top-up, settings, refresh on sub-route)
- [x] Final README update, commit, push

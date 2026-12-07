# Reign of Fortune

A xianxia-themed **scatter-pay slot** built with **Blazor WebAssembly + Tailwind CSS + Supabase** (Auth, Postgres, PostgREST, RLS).
6&times;5 grid, pay-anywhere wins, cascades and the Heavenly Tribulation free-spin bonus.

> Prototype for client review. The wallet and payment screens simulate real
> deposits and withdrawals; no external gateway is contacted.

## Requirements (Blazor WASM)

- [.NET 10 SDK](https://dotnet.microsoft.com/download/dotnet/10.0)
- Supabase project (configured in `blazor/ReignOfFortune/wwwroot/appsettings.json` with the public publishable key; RLS enforces access control)

## Run it (Blazor WASM)

```powershell
cd "C:\Users\Surface\Documents\App Dev\Reign of Fortune"
dotnet run --project blazor/ReignOfFortune
```

## Legacy Django Prototype (Reference Only)

- Python 3.11+ (tested on 3.14)
- Node 20+ (only needed to rebuild the CSS)
- PostgreSQL 15+ / Supabase for the hosted database

## Run it

```powershell
cd "C:\Users\Surface\Documents\App Dev\Reign of Fortune"

py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python manage.py migrate
python manage.py runserver 127.0.0.1:8000 --noreload
```

Open <http://127.0.0.1:8000/>. Create an account on the landing page, accept
the Terms of Service, and the Sanctum opens with a 5,000 SS welcome credit.
1 Spirit Stone = &#8369;1.00.

## Database: Supabase Postgres

Database settings are environment driven. With no password configured the
project runs on SQLite (`db.sqlite3`), which is handy for tests. To use the
Supabase project:

1. Copy `.env.example` to `.env`.
2. Replace `[YOUR-DATABASE-PASSWORD]` with the database password from
   **Supabase → Project Settings → Database**.
3. Run the migrations against the pooler:

```powershell
python manage.py migrate
```

`.env` is git-ignored; `.env.example` documents the keys. Either form works:

```dotenv
DATABASE_URL=postgresql://postgres.ehlprkjwqtoimmlcqqor:PASSWORD@aws-1-ap-southeast-2.pooler.supabase.com:5432/postgres
```

or the split values (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`).
The split values are read first, which keeps passwords containing `#`, `@`, `:` or
other URL-reserved characters working; percent-encode them if you use
`DATABASE_URL` instead. The connection uses `sslmode=require`, `CONN_MAX_AGE=60` and
`DISABLE_SERVER_SIDE_CURSORS=True`, which is required behind the Supabase
PgBouncer pooler.

## Accounts and money flow

- Sign-up / sign-in lives on the landing page; the ToS gate appears before the
  first visit to the Sanctum.
- `Player.spirit_stones` is the wallet. Every change is mirrored in the
  append-only `Transaction` ledger: stake, win, bonus, top-up, cashout, reset.
- Top-ups choose a preset or custom amount, a channel (GCash, Maya, GrabPay,
  bank transfer) and the paying account. A short "secure payment" sheet
  simulates the gateway round-trip before the balance is credited.
- Cash-outs choose the destination platform, account name and account number.
  The ring is debited immediately and the payout is queued as `pending`.
- Acceptance of the Terms is stored on the player (`terms_accepted_at`).

## Screens

| Route | Screen |
| --- | --- |
| `/` | Splash / title, sign-in and registration |
| `/accounts/login/` | Sign in (renders the landing modal) |
| `/accounts/register/` | Create account (renders the landing modal) |
| `/terms/accept/` | Records ToS acceptance, then opens the Sanctum |
| `/menu/` | Sanctum (balance, top up, cash out, enter trials) |
| `/topup/` | Top up Spirit Stones |
| `/ring/` | Spatial Ring wallet + ledger + cashout |
| `/play/` | Choose a table |
| `/play/<table>/` | **Slots game screen** |
| `/paytable/` | Paytable & derived odds |

All game screens require a signed-in player who has accepted the Terms.

## Tables

| Table | Stake range | Target return |
| --- | --- | --- |
| Green Lotus Hall | 10 &ndash; 500 SS | 96% |
| Immortal Arena | 100 &ndash; 10,000 SS | 93% |
| Heaven's Gambit | 1,000 &ndash; 100,000 SS | 90% |

## Rebuilding the CSS

Tailwind v4 lives in `game/static/game/src/input.css`.

```powershell
npm install
npm run css          # one-shot build -> game/static/game/css/app.css
npm run css:watch    # rebuild on change
```

## Project layout

```
reign/                 Django project (settings, urls, wsgi)
game/
  engine/              Scatter-pay maths, no database access
    symbols.py         Grid geometry, symbols, pay tables, the three tables
    outcomes.py        Tier scoring, cascades, free spins, one resolved spin
    odds.py            Derived return per symbol, hit rate, Monte-Carlo
  services/            Domain logic between the engine and the controllers
    spins.py           Stake validation, payout, ledger writes, bonus features
    wallet.py          Accounts, welcome credit, top-up / cashout / reset
  views/               Controllers, one module per screen family
    access.py          Landing page, sign-in, register, settings, terms gate
    funds.py           Top up, wallet ledger, cashout, demo reset
    tables.py          Sanctum, trial list, play screen, paytable
    api.py             JSON spin endpoint
    helpers.py         Terms guard and safe redirect target
  models.py            Player, Transaction, GameRound
  forms.py             Landing-page registration and sign-in forms
  templatetags/
    formats.py         compact_money display filter
  templates/game/      Django templates
  static/game/         Assets: src/ (Tailwind source) + css/, js/, img/, audio/, fonts/, buttons/
    slot_machine_icons/  Reel symbols, favicon and the dao emblem served to the browser
scripts/
  tune_slots.py        Bisects each table's reel mix until measured RTP hits target
  probe_slots.py       Quick RTP / hit-rate sweep while tuning
```

## Code conventions

- **Python uses `snake_case`** for functions, methods, variables and module
  names. This is the documented alternative to camelCase: PEP 8, the Django
  framework, its ORM field names and its import paths all assume it, and
  mixed-case identifiers would break convention-based loading.
- **JavaScript uses `camelCase`** for functions, variables and object keys,
  matching the DOM and browser APIs the reels talk to. Values that are fixed
  at load time stay `SCREAMING_SNAKE_CASE` (`POPUP_TIERS`, `REEL_COUNT`).
- **CSS classes and HTML attributes use `kebab-case`**, which is the only
  form Tailwind utilities can generate and the form already used in the markup.
- **Database fields use `snake_case`**, following Django model conventions.
- **Names are spelled out** rather than abbreviated (`player_for_request`,
  `stake_steps`, `safe_next_url`, `parse_forced_grid`), and helpers receive
  what they work on as parameters instead of reading module or request state.
- **Related declarations are grouped** and separated by a blank line: engine
  geometry, then pay tiers, then symbol keys, then tuning constants; wallet
  limits, then channel lists.
- **Submitted source carries no comments or docstrings**; names and this
  README carry the explanation.

## Security notes

Settings are environment driven and fail closed once `DJANGO_DEBUG` is off:

- `DJANGO_DEBUG=0` requires `DJANGO_SECRET_KEY`; the development key can no
  longer be used in its place.
- With debug off, `DJANGO_ALLOWED_HOSTS` defaults to `localhost,127.0.0.1`
  instead of `*`, so a missing value cannot accept forged `Host` headers.
- `DJANGO_SECURE_TRANSPORT=1` turns on HTTPS redirect, HSTS (one year,
  subdomains, preload) and `Secure` session/CSRF cookies. It also trusts
  `X-Forwarded-Proto`, which is what a TLS-terminating proxy such as Supabase
  or a PaaS router sends. Leave it `0` for local `http://127.0.0.1`.
- Sessions are signed cookies with `HttpOnly` and `SameSite=Lax`; CSRF
  protection stays on for every state-changing route (`sign_out`,
  `topup_submit`, `cashout_submit`, `reset_demo`, `api/spin`). The spin
  endpoint is also guarded by the CSRF token read from the page meta tag.
- Redirect targets pass through `safe_next_url`, which only accepts same-host
  URLs, so `?next=` cannot bounce a player off-site.
- Player rows are locked with `select_for_update` inside a transaction before
  a stake, top-up or cashout is applied, so concurrent spins cannot spend the
  same balance twice.
- The client payload is never trusted for the outcome: the grid comes from the
  server engine, staked amounts are validated against the table limits, and
  forced test spins only work while `BETA_TOOLS` (debug, or
  `DJANGO_BETA_TOOLS=1`) is on.

The prototype keeps no payment gateway: `topup_submit` credits the balance
from a submitted amount, and `cashout_submit` queues a `pending` payout that
nothing settles. That is the documented simulation, so the wallet is a demo
balance and not real money. Before any public deployment, add a payment
provider, rate-limit sign-in, and enable Django's password validators
(`AUTH_PASSWORD_VALIDATORS`), which are intentionally empty here so a review
account can use a short demo password.

## Deploy on Vercel

Vercel detects `manage.py` and the `WSGI_APPLICATION` in `reign/settings.py`,
runs `collectstatic`, and serves `STATIC_ROOT` from its CDN. No custom
`api/index.py` is needed.

1. Push the repository to GitHub.
2. In Vercel, choose **Add New** &rarr; **Project**, import the GitHub repo, and keep
   the root directory at `./`. The Django preset is detected automatically.
3. Add these Environment Variables for **Production and Preview** so branch
   deployments build too:

   | Key | Value |
   | --- | --- |
   | `DJANGO_DEBUG` | `0` |
   | `DJANGO_SECRET_KEY` | A long random string, e.g. `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
   | `DJANGO_ALLOWED_HOSTS` | Your custom domain, if any. Vercel's own hosts are added automatically. |
   | `DJANGO_SECURE_TRANSPORT` | `1` |
   | `DJANGO_BETA_TOOLS` | `1` while the client reviews; `0` for public traffic |
   | `DB_HOST` | `aws-1-ap-southeast-2.pooler.supabase.com` |
   | `DB_PORT` | `5432` (the session pooler already tested here) |
   | `DB_NAME` | `postgres` |
   | `DB_USER` | `postgres.ehlprkjwqtoimmlcqqor` |
   | `DB_PASSWORD` | Your Supabase database password |
   | `DB_SSLMODE` | `require` |
   | `DB_POOL_MIN` | `0` |
   | `DB_POOL_MAX` | `2` |

   Use the split `DB_*` values rather than `DATABASE_URL`; the settings read
   them first and they tolerate passwords containing `#`, `@` or `:`.
4. Click **Deploy**. Vercel installs `requirements.txt`, collects static files,
   and routes every request to the Django function. `.python-version` pins
   Python 3.12, and `vercel.json` pins the function to `syd1` with a 60 second
   limit.
5. Run migrations once against Supabase from your machine (Vercel does not run
   them during a deploy):

   ```powershell
   $env:DB_HOST="aws-1-ap-southeast-2.pooler.supabase.com"
   $env:DB_PORT="5432"
   $env:DB_NAME="postgres"
   $env:DB_USER="postgres.ehlprkjwqtoimmlcqqor"
   $env:DB_PASSWORD="..."
   $env:DB_SSLMODE="require"
   python manage.py migrate
   ```

6. Open the deployment URL and sign in. Set `DJANGO_BETA_TOOLS=0` when the
   review is over.

The function is pinned to `syd1` in `vercel.json` to sit next to the
`ap-southeast-2` Supabase project. Keep `DB_POOL_MAX` small: each warm
function instance keeps its own pool, and Supabase caps concurrent
connections. If traffic grows, switch `DB_PORT` to `6543` (transaction
pooler) in a staging project first.

All artwork, music and generated CSS live under `game/static`, so there is no
media bucket to configure. Rebuild the CSS locally with `npm run css` and commit
`game/static/game/css/app.css` before deploying after a style change.

## Tests

```powershell
python manage.py test game
```

The suite covers the slot engine, the auth and ToS gate, top-up/cashout
ledger writes, forced beta spins and the table assets.

Tests always run on SQLite, even while `.env` points at Supabase, so the
hosted database never gets a throwaway `test_postgres`. Set
`DJANGO_TEST_POSTGRES=1` only if you deliberately want to run the suite
against Postgres.

## Odds

The paytable is derived, not hand-tuned. Each table owns one number —
`royal_mass`, the share of the 30 cells spent on the four low-pay J-A
tiles. `python scripts/tune_slots.py` bisects it against a Monte-Carlo of the
whole game (cascades, bonus, retriggers) until the measured return lands on
the table's target. Re-run it after changing any paytable value:

```powershell
python scripts/tune_slots.py            # tune and report
python scripts/tune_slots.py --check    # validate the baked values only
```

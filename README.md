# Reign of Fortune

A xianxia-themed **scatter-pay slot** prototype built with **Django + Tailwind CSS**.
6&times;5 grid, pay-anywhere wins, cascades and the Heavenly Tribulation free-spin bonus.

> Prototype for client review. The wallet and payment screens simulate real
> deposits and withdrawals; no external gateway is contacted.

## Requirements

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
  slots.py             Scatter-pay engine: reel weights, scoring, bonus, tuner maths
  services.py          Spin resolution, ledger writes, bonus features
  wallet.py            Accounts, welcome credit, top-up / cashout / reset
  forms.py             Landing-page registration and sign-in forms
  views.py             Screens, auth, terms gate + JSON spin endpoint
  models.py            Player, Transaction, GameRound
  templates/game/      Django templates
  static/game/         Tailwind input, built CSS, JS, the 10 symbol icons
scripts/
  tune_slots.py        Bisects each table's reel mix until measured RTP hits target
  probe_slots.py       Quick RTP / hit-rate sweep while tuning
```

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

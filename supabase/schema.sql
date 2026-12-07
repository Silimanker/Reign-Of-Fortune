-- Reign of Fortune — Supabase schema
-- Tables, row level security, and atomic RPCs for the Blazor WASM client.

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  name text not null default 'Cultivator',
  spirit_stones numeric(12,2) not null default 5000.00,
  fortune_favor integer not null default 0 check (fortune_favor between 0 and 100),
  terms_accepted_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.ledger_entries (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.profiles(id) on delete cascade,
  kind text not null check (kind in ('topup','cashout','stake','win','bonus','adjust')),
  status text not null default 'done' check (status in ('done','pending')),
  amount numeric(12,2) not null,
  balance_after numeric(12,2) not null,
  note text not null default '',
  created_at timestamptz not null default now()
);

create index if not exists ledger_entries_user_created_idx
  on public.ledger_entries (user_id, created_at desc);

create table if not exists public.game_rounds (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.profiles(id) on delete cascade,
  mode_slug text not null,
  mode_name text not null,
  stake numeric(12,2) not null,
  payout numeric(12,2) not null default 0,
  is_win boolean not null default false,
  cascades integer not null default 0,
  free_spins_won integer not null default 0,
  feature text not null default '',
  created_at timestamptz not null default now()
);

create index if not exists game_rounds_user_created_idx
  on public.game_rounds (user_id, created_at desc);

alter table public.profiles enable row level security;
alter table public.ledger_entries enable row level security;
alter table public.game_rounds enable row level security;

drop policy if exists profiles_select_own on public.profiles;
create policy profiles_select_own on public.profiles
  for select using (auth.uid() = id);

drop policy if exists profiles_insert_own on public.profiles;
create policy profiles_insert_own on public.profiles
  for insert with check (auth.uid() = id);

drop policy if exists profiles_update_own on public.profiles;
create policy profiles_update_own on public.profiles
  for update using (auth.uid() = id) with check (auth.uid() = id);

drop policy if exists ledger_select_own on public.ledger_entries;
create policy ledger_select_own on public.ledger_entries
  for select using (auth.uid() = user_id);

drop policy if exists ledger_insert_own on public.ledger_entries;
create policy ledger_insert_own on public.ledger_entries
  for insert with check (auth.uid() = user_id);

drop policy if exists rounds_select_own on public.game_rounds;
create policy rounds_select_own on public.game_rounds
  for select using (auth.uid() = user_id);

drop policy if exists rounds_insert_own on public.game_rounds;
create policy rounds_insert_own on public.game_rounds
  for insert with check (auth.uid() = user_id);

create or replace function public.rof_touch_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists rof_profiles_touch on public.profiles;
create trigger rof_profiles_touch
  before update on public.profiles
  for each row execute function public.rof_touch_updated_at();

create or replace function public.rof_handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  display_name text;
begin
  display_name := coalesce(
    nullif(trim(new.raw_user_meta_data->>'name'), ''),
    split_part(coalesce(new.email, 'cultivator@realm'), '@', 1),
    'Cultivator'
  );

  insert into public.profiles (id, name, spirit_stones)
  values (new.id, left(display_name, 60), 5000.00)
  on conflict (id) do nothing;

  insert into public.ledger_entries (user_id, kind, status, amount, balance_after, note)
  values (new.id, 'adjust', 'done', 5000.00, 5000.00,
          'Welcome credit – new cultivator');

  update auth.users
  set email_confirmed_at = coalesce(email_confirmed_at, now())
  where id = new.id;

  return new;
end;
$$;

drop trigger if exists rof_on_auth_user_created on auth.users;
create trigger rof_on_auth_user_created
  after insert on auth.users
  for each row execute function public.rof_handle_new_user();

create or replace function public.rof_accept_terms()
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
  if auth.uid() is null then
    raise exception 'Not authenticated';
  end if;
  update public.profiles
  set terms_accepted_at = coalesce(terms_accepted_at, now())
  where id = auth.uid();
end;
$$;

create or replace function public.rof_update_name(p_name text)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
  if auth.uid() is null then
    raise exception 'Not authenticated';
  end if;
  if p_name is null or length(trim(p_name)) < 2 then
    raise exception 'Enter a name of at least two characters.';
  end if;
  update public.profiles
  set name = left(trim(p_name), 60)
  where id = auth.uid();
end;
$$;

create or replace function public.rof_topup(
  p_amount numeric,
  p_method text,
  p_last4 text
)
returns numeric
language plpgsql
security definer
set search_path = public
as $$
declare
  uid uuid := auth.uid();
  new_balance numeric(12,2);
  masked text;
begin
  if uid is null then
    raise exception 'Not authenticated';
  end if;
  if p_amount is null or p_amount < 100 or p_amount > 100000 then
    raise exception 'Top-up must be between 100 and 100,000 Spirit Stones.';
  end if;

  select spirit_stones into new_balance
  from public.profiles where id = uid for update;

  new_balance := new_balance + p_amount;
  update public.profiles set spirit_stones = new_balance where id = uid;

  masked := case when coalesce(p_last4, '') <> ''
                 then ' •••• ' || p_last4 else '' end;
  insert into public.ledger_entries (user_id, kind, status, amount, balance_after, note)
  values (uid, 'topup', 'done', p_amount, new_balance,
          coalesce(p_method, 'GCash') || masked || ' – Spirit Stone top-up');

  return new_balance;
end;
$$;

create or replace function public.rof_cashout(
  p_amount numeric,
  p_method text,
  p_last4 text,
  p_holder text
)
returns numeric
language plpgsql
security definer
set search_path = public
as $$
declare
  uid uuid := auth.uid();
  new_balance numeric(12,2);
  masked text;
begin
  if uid is null then
    raise exception 'Not authenticated';
  end if;
  if p_amount is null or p_amount < 100 then
    raise exception 'Minimum cashout is 100.00 Spirit Stones.';
  end if;

  select spirit_stones into new_balance
  from public.profiles where id = uid for update;

  if p_amount > new_balance then
    raise exception 'That is more than your Spatial Ring holds.';
  end if;

  new_balance := new_balance - p_amount;
  update public.profiles set spirit_stones = new_balance where id = uid;

  masked := case when coalesce(p_last4, '') <> ''
                 then ' •••• ' || p_last4 else '' end;
  insert into public.ledger_entries (user_id, kind, status, amount, balance_after, note)
  values (uid, 'cashout', 'pending', p_amount, new_balance,
          coalesce(p_method, 'GCash') || masked
          || case when coalesce(p_holder, '') <> ''
                  then ' (' || left(p_holder, 40) || ')' else '' end
          || ' – Peso withdrawal');

  return new_balance;
end;
$$;

create or replace function public.rof_record_spin(
  p_mode_slug text,
  p_mode_name text,
  p_stake numeric,
  p_payout numeric,
  p_is_win boolean,
  p_cascades integer,
  p_free_spins integer,
  p_feature text,
  p_entries jsonb
)
returns numeric
language plpgsql
security definer
set search_path = public
as $$
declare
  uid uuid := auth.uid();
  new_balance numeric(12,2);
  entry jsonb;
  entry_amount numeric(12,2);
  entry_kind text;
  net_delta numeric(12,2) := 0;
begin
  if uid is null then
    raise exception 'Not authenticated';
  end if;
  if p_stake is null or p_stake <= 0 then
    raise exception 'Stake must be greater than zero.';
  end if;
  if p_payout is null or p_payout < 0 then
    raise exception 'Invalid payout amount.';
  end if;

  select spirit_stones into new_balance
  from public.profiles where id = uid for update;

  if new_balance is null then
    raise exception 'Profile missing.';
  end if;
  if p_stake > new_balance then
    raise exception 'Your wallet cannot cover that stake.';
  end if;

  for entry in select * from jsonb_array_elements(coalesce(p_entries, '[]'::jsonb))
  loop
    entry_kind := entry->>'kind';
    if entry_kind not in ('stake', 'win', 'bonus') then
      raise exception 'Invalid ledger entry kind.';
    end if;

    entry_amount := coalesce((entry->>'amount')::numeric, 0);
    if entry_kind = 'stake' and entry_amount <> -p_stake then
      raise exception 'Stake ledger entry mismatch.';
    end if;
    if entry_kind in ('win', 'bonus') and entry_amount < 0 then
      raise exception 'Win ledger entry cannot be negative.';
    end if;

    net_delta := net_delta + entry_amount;
    new_balance := new_balance + entry_amount;
    insert into public.ledger_entries
      (user_id, kind, status, amount, balance_after, note)
    values (
      uid,
      entry_kind,
      coalesce(entry->>'status', 'done'),
      entry_amount,
      new_balance,
      left(coalesce(entry->>'note', ''), 200)
    );
  end loop;

  if net_delta <> (p_payout - p_stake) then
    raise exception 'Ledger entries do not reconcile with spin totals.';
  end if;
  if new_balance < 0 then
    raise exception 'Balance cannot be negative.';
  end if;

  update public.profiles
  set spirit_stones = new_balance,
      fortune_favor = case
        when p_is_win then 0
        when fortune_favor >= 100 then 0
        else least(100, fortune_favor + 8)
      end
  where id = uid;

  insert into public.game_rounds
    (user_id, mode_slug, mode_name, stake, payout, is_win,
     cascades, free_spins_won, feature)
  values
    (uid, p_mode_slug, p_mode_name, p_stake, p_payout, p_is_win,
     coalesce(p_cascades, 0), coalesce(p_free_spins, 0),
     coalesce(p_feature, ''));

  return new_balance;
end;
$$;

create or replace function public.rof_reset()
returns numeric
language plpgsql
security definer
set search_path = public
as $$
declare
  uid uuid := auth.uid();
begin
  if uid is null then
    raise exception 'Not authenticated';
  end if;

  update public.profiles
  set spirit_stones = 5000.00,
      fortune_favor = 0,
      terms_accepted_at = null
  where id = uid;

  delete from public.ledger_entries where user_id = uid;
  delete from public.game_rounds where user_id = uid;

  insert into public.ledger_entries
    (user_id, kind, status, amount, balance_after, note)
  values (uid, 'adjust', 'done', 5000.00, 5000.00,
          'Demo reset – fresh ring');

  return 5000.00;
end;
$$;

create or replace function public.rof_delete_account()
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
  if auth.uid() is null then
    raise exception 'Not authenticated';
  end if;
  delete from auth.users where id = auth.uid();
end;
$$;

grant usage on schema public to anon, authenticated;
grant select on public.profiles to authenticated;
revoke insert, update on public.profiles from authenticated;
grant select on public.ledger_entries to authenticated;
revoke insert on public.ledger_entries from authenticated;
grant select on public.game_rounds to authenticated;
revoke insert on public.game_rounds from authenticated;
grant execute on function public.rof_accept_terms() to authenticated;
grant execute on function public.rof_update_name(text) to authenticated;
grant execute on function public.rof_topup(numeric, text, text) to authenticated;
grant execute on function public.rof_cashout(numeric, text, text, text) to authenticated;
grant execute on function public.rof_record_spin(text, text, numeric, numeric, boolean, integer, integer, text, jsonb) to authenticated;
grant execute on function public.rof_reset() to authenticated;
grant execute on function public.rof_delete_account() to authenticated;

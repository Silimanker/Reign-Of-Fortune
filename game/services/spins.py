"""Slot spin service: validation, payout, ledger, bonus features.

Replaces the old roulette-based services.py entirely.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction as db_transaction
from django.utils import timezone

from .. import engine
from ..models import GameRound, Player, Transaction

TransactionKind = Transaction.Kind

CENT = Decimal("0.01")

FAVOR_STEP = 8         # fortune-favor fills faster on the slot (more spins per session)
FAVOR_MAX  = 100
FAVOR_BONUS = Decimal("0.25")   # 25 % bonus payout on next hit when meter is full


class SpinError(Exception):
    """Raised for anything the player is not allowed to do."""


def _money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #

def _validate(mode: engine.Mode, stake, player: Player) -> Decimal:
    try:
        stake = _money(stake)
    except (InvalidOperation, TypeError, ValueError):
        raise SpinError("Enter a stake.")
    if not stake.is_finite() or stake <= 0:
        raise SpinError("Stake must be greater than zero.")
    if not (Decimal(mode.min_stake) <= stake <= Decimal(mode.max_stake)):
        raise SpinError(
            f"{mode.name} takes {mode.min_stake:,} to {mode.max_stake:,} Spirit Stones."
        )
    if stake > player.spirit_stones:
        raise SpinError("Your wallet cannot cover that stake.")
    return stake


# --------------------------------------------------------------------------- #
# Spin → result → JSON response
# --------------------------------------------------------------------------- #

def perform_spin(player: Player, mode: engine.Mode, stake,
                 forced: dict | None = None) -> dict:
    with db_transaction.atomic():
        locked = Player.objects.select_for_update().get(pk=player.pk)
        stake = _validate(mode, stake, locked)

        result = engine.spin(mode, float(stake), forced)
        total_payout = _money(result["total"])
        feat = result["feature"]
        is_win = result["win"]
        favor_ready = locked.fortune_favor >= FAVOR_MAX

        favor_boost = Decimal("0.00")
        if is_win and favor_ready:
            favor_boost = (total_payout * FAVOR_BONUS).quantize(CENT, ROUND_HALF_UP)
            total_payout += favor_boost

        # Deduct stake, then credit the base win and the trigger in one INSERT
        # instead of two or three separate ledger round trips.
        test_tag = " (test)" if forced else ""
        now = timezone.now()
        ledger: list[Transaction] = []

        def add_entry(kind, amount, note):
            ledger.append(Transaction(
                player=locked,
                kind=kind,
                amount=_money(amount),
                balance_after=locked.spirit_stones,
                note=note,
                created_at=now + timedelta(microseconds=len(ledger)),
            ))

        locked.spirit_stones = _money(locked.spirit_stones - stake)
        add_entry(TransactionKind.STAKE, stake, f"{mode.name} – spin{test_tag}")

        # Keep the feature trigger's ledger entry separate without double-counting it.
        trigger_pay = min(
            total_payout,
            _money(feat.get("triggerPay", 0)) if feat else Decimal("0.00"),
        )
        regular_payout = total_payout - trigger_pay
        if regular_payout > 0:
            locked.spirit_stones = _money(locked.spirit_stones + regular_payout)
            add_entry(TransactionKind.WIN, regular_payout,
                      _win_note(mode, result, feat) + test_tag)

        if trigger_pay > 0:
            locked.spirit_stones = _money(locked.spirit_stones + trigger_pay)
            add_entry(TransactionKind.BONUS, trigger_pay,
                      f"Heavenly Tribulation – {feat['count']} scatters")

        Transaction.objects.bulk_create(ledger)

        # Fortune Favor meter
        if favor_ready:
            locked.fortune_favor = 0
        elif is_win:
            locked.fortune_favor = 0
        else:
            locked.fortune_favor = min(FAVOR_MAX, locked.fortune_favor + FAVOR_STEP)

        locked.save(update_fields=[
            "spirit_stones", "fortune_favor", "updated_at",
        ])

        # Persist a light summary to GameRound
        first_grid = result["base"]["initial_grid"]
        first_sym = first_grid[0] if first_grid else "spirit_leaf"
        feature_outcome = {}
        free_spins_won = 0
        cascade_count = result["base"]["cascades"]
        if feat:
            free_spins_won = feat["granted"]
            cascade_count += sum(spin["cascades"] for spin in feat["spins"])
            feature_outcome = {
                "trigger_count": feat["count"],
                "granted": feat["granted"],
                "played": feat["played"],
                "trigger_payout": feat["triggerPay"],
                "bonus_payout": feat["total"],
                "best_multiplier": feat["bestMult"],
                "spins": [
                    {"payout": spin["payout"], "cascades": spin["cascades"],
                     "multiplier": spin["mult"]}
                    for spin in feat["spins"]
                ],
            }
        GameRound.objects.create(
            player=locked,
            mode_slug=mode.slug,
            mode_name=mode.name,
            bet_type="scatter",
            selection="grid",
            selection_label="6×5 Scatter Grid",
            stake=stake,
            multiplier=Decimal("0"),
            payout=total_payout,
            bonus_multiplier=Decimal(str(result["base"]["steps"][0]["mult"]))
                if result["base"]["steps"] else Decimal("1"),
            result_key=first_sym,
            result_name=engine.SYMBOL_BY_KEY.get(first_sym, engine.SCATTERS[0]).name,
            landed_deg=0.0,
            is_free=False,
            is_win=is_win,
            cascade_count=cascade_count,
            free_spins_won=free_spins_won,
            feature="heavenly_tribulation" if feat else "",
            feature_outcome=feature_outcome,
        )

        player = locked

    return _build_response(player, mode, stake, result, feat,
                           total_payout, favor_boost, favor_ready,
                           forced is not None)


def _win_note(mode: engine.Mode, result: dict, feat) -> str:
    cascades = result["base"]["cascades"]
    parts = [f"{mode.name}"]
    if cascades:
        parts.append(f"{cascades} cascade{'s' if cascades != 1 else ''}")
    if feat:
        parts.append(f"Heavenly Tribulation ×{feat['played']} spins")
    return " – ".join(parts)


def _serialise_steps(steps) -> list[dict]:
    """Turn engine cascade steps into JSON-safe objects for the reels."""
    return [
        {
            "grid":   step["grid"],
            "cells":  step["cells"],
            "wins":   step["wins"],
            "mult":   step["mult"],
            "payout": step["payout"],
        }
        for step in steps
    ]


def _build_response(player: Player, mode: engine.Mode,
                    stake: Decimal, result: dict, feat,
                    total_payout: Decimal, favor_boost: Decimal,
                    favor_was_full: bool, forced: bool = False) -> dict:
    """Build the JSON payload returned to the browser."""
    base  = result["base"]
    steps = base["steps"]

    # Serialise each cascade step for the frontend animator
    cascade_data = _serialise_steps(steps)

    feature_data = None
    if feat:
        # The free spins are already resolved on the server. Send the real
        # grids and cascade steps so the browser can roll each one through
        # the reels instead of only showing a summary.
        feature_spins = []
        for index, spin in enumerate(feat.get("spins", []), start=1):
            spin_steps = spin.get("steps") or []
            grid = spin.get("grid") or base["initial_grid"]
            final_grid = (spin.get("finalGrid")
                          or (spin_steps[-1]["grid"] if spin_steps else grid))
            feature_spins.append({
                "index":     index,
                "grid":      grid,
                "finalGrid": final_grid,
                "steps":     _serialise_steps(spin_steps),
                "payout":    spin.get("payout", 0),
                "cascades":  spin.get("cascades", 0),
                "mult":      spin.get("mult", 1.0),
            })

        feature_data = {
            "count":       feat["count"],
            "granted":     feat["granted"],
            "played":      feat["played"],
            "triggerPay":  feat["triggerPay"],
            "total":       feat["total"],
            "bestMult":    feat["bestMult"],
            "spins":       feature_spins,
            "spinSummary": [
                {"payout": s["payout"], "cascades": s["cascades"], "mult": s["mult"]}
                for s in feat["spins"]
            ],
        }

    scatter_count = base["scatters"]

    # Win-banner message
    if result["win"]:
        if feat:
            msg = (f"Heavenly Tribulation! {feat['granted']} free spins, "
                   f"best multiplier {feat['bestMult']:.1f}×.")
        elif base["cascades"] > 1:
            msg = f"{base['cascades']} cascades — fortune builds on fortune."
        else:
            msg = "The mountain yields its bounty."
    elif scatter_count >= 2:
        msg = f"{scatter_count} seals glow — one more and the gates open."
    else:
        msg = "The cultivator endures."

    if favor_was_full and result["win"]:
        msg += " Heaven's Favor answers the streak."

    return {
        "ok":           True,
        "win":          result["win"],
        "stake":        str(stake),
        "payout":       str(total_payout),
        "favorBoost":   str(favor_boost),
        "scatters":     scatter_count,
        "cascades":     base["cascades"],
        "grid":         base["final_grid"],
        "steps":        cascade_data,
        "feature":      feature_data,
        "message":      msg,
        "balance":      str(player.spirit_stones),
        "fortuneFavor": player.favor_percent,
        "forced":       forced,
    }

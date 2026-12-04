from __future__ import annotations

from .symbols import (
    COLS,
    ROWS,
    MAX_CASCADES,
    PAY_TIER_8,
    PAY_TIER_10,
    PAY_TIER_12,
    SCATTER_KEY,
    TRIGGER_KEY,
    WILD_KEY,
    SCATTER_MIN,
    BONUS_MULT_STEP,
    BONUS_MULT_CAP,
    BONUS_RETRIGGER,
    BONUS_MAX_SPINS,
    PAYS_SYMBOLS,
    draw_grid,
    forced_grid,
    Mode,
)

def count_tier(count: int) -> str | None:
    if count < 8:
        return None
    if count <= 9:
        return PAY_TIER_8
    if count <= 11:
        return PAY_TIER_10
    return PAY_TIER_12


def tier_index(count: int) -> int:
    return 0 if count <= 9 else (1 if count <= 11 else 2)


def evaluate(grid: list[str], wild: str | None = None,
             pay_scale: float = 1.0,
             top_scale: float = 1.0) -> tuple[list[dict], set[int]]:
    """Score one grid.

    Returns the winning clusters and the set of cell indexes to remove.
    When ``wild`` is set (the bonus) Flying Swords substitute for any ladder
    symbol that already appears at least once naturally.
    """
    counts: dict[str, int] = {}
    for key in grid:
        counts[key] = counts.get(key, 0) + 1
    wilds = counts.get(wild, 0) if wild else 0

    wins: list[dict] = []
    cells: set[int] = set()

    for sym in PAYS_SYMBOLS:
        own = counts.get(sym.key, 0)
        substitutes = bool(wild and wild != sym.key and own >= 1)
        total = own + (wilds if substitutes else 0)
        tier = count_tier(total)
        if tier is None:
            continue
        idx = tier_index(total)
        mult = sym.pays[idx] * pay_scale
        if idx == 2:
            mult *= top_scale
        if mult <= 0:
            continue
        wins.append({"key": sym.key, "name": sym.name, "count": total,
                     "tier": tier, "mult": mult})
        for i, key in enumerate(grid):
            if key == sym.key or (substitutes and key == wild):
                cells.add(i)

    wins.sort(key=lambda w: -w["mult"])
    return wins, cells


def scatter_count(grid: list[str]) -> int:
    n = 0
    for key in grid:
        if key == SCATTER_KEY or key == TRIGGER_KEY:
            n += 1
    return n


def refill(grid: list[str], removed: set[int], weights: tuple[float, ...]) -> list[str]:
    """Collapse the surviving cells to the floor of each column, drop new ones in."""
    out = list(grid)
    for c in range(COLS):
        keep = [grid[r * COLS + c] for r in range(ROWS) if (r * COLS + c) not in removed]
        fresh = draw_grid(weights, ROWS - len(keep))
        column = fresh + keep
        for r in range(ROWS):
            out[r * COLS + c] = column[r]
    return out


# --------------------------------------------------------------------------- #
# Cascade chains
# --------------------------------------------------------------------------- #

def resolve_chain(grid: list[str], stake: float, weights: tuple[float, ...],
                  *, start_mult: float = 1.0, mult_cap: float = 1.0,
                  wild: str | None = None,
                  pay_scale: float = 1.0,
                  top_scale: float = 1.0) -> dict:
    """Play one grid to exhaustion: score, remove, collapse, repeat."""
    initial_grid = list(grid)
    steps: list[dict] = []
    total = 0.0
    mult = start_mult
    # Scatters are read off the grid as it first lands; symbols that tumble in
    # afterwards can win, but they cannot open the bonus a second time.
    scatters = scatter_count(grid)

    for _ in range(MAX_CASCADES):
        wins, cells = evaluate(grid, wild, pay_scale, top_scale)
        if not wins:
            break

        payout = sum(w["mult"] for w in wins) * stake * mult
        total += payout
        steps.append({
            "grid": list(grid),
            "cells": sorted(cells),
            "wins": wins,
            "mult": round(mult, 2),
            "payout": round(payout, 2),
            "cum": round(total, 2),
        })

        if mult < mult_cap:
            mult = min(mult_cap, mult + BONUS_MULT_STEP)

        grid = refill(grid, cells, weights)

    return {
        "initial_grid": initial_grid,
        "final_grid": list(grid),
        "steps": steps,
        "total": round(total, 2),
        "mult": mult,
        "scatters": scatters,
        "cascades": len(steps),
    }


def free_spins_for(count: int) -> int:
    if count < SCATTER_MIN:
        return 0
    if count == 4:
        return 10
    if count == 5:
        return 15
    if count == 6:
        return 20
    return 25


def scatter_pay(count: int) -> float:
    """Cash paid for the scatters themselves, as a multiple of the stake."""
    if count < SCATTER_MIN:
        return 0.0
    return {4: 2.0, 5: 5.0, 6: 10.0}.get(count, 25.0)


# --------------------------------------------------------------------------- #
# The Heavenly Tribulation bonus
# --------------------------------------------------------------------------- #

def play_feature(stake: float, weights: tuple[float, ...], trigger_count: int,
                 rng_seed: int | None = None, pay_scale: float = 1.0,
                 top_scale: float = 1.0) -> dict:
    granted = free_spins_for(trigger_count)
    trigger_pay = scatter_pay(trigger_count) * stake * pay_scale
    total = trigger_pay
    spins: list[dict] = []
    queue = granted
    played = 0
    mult = 1.0

    while queue > 0 and played < BONUS_MAX_SPINS:
        queue -= 1
        played += 1
        grid = draw_grid(weights)
        chain = resolve_chain(grid, stake, weights,
                              start_mult=mult, mult_cap=BONUS_MULT_CAP, wild=WILD_KEY,
                              pay_scale=pay_scale, top_scale=top_scale)
        mult = chain["mult"]
        total += chain["total"]
        spins.append({
            "grid": chain["initial_grid"],
            "finalGrid": chain["final_grid"],
            "steps": chain["steps"],
            "payout": chain["total"],
            "cascades": chain["cascades"],
            "mult": chain["mult"],
        })
        if chain["scatters"] >= SCATTER_MIN and played < BONUS_MAX_SPINS:
            queue += BONUS_RETRIGGER

    return {
        "count": trigger_count,
        "spins": spins,
        "granted": granted,
        "played": played,
        "triggerPay": round(trigger_pay, 2),
        "total": round(total, 2),
        "bestMult": max([s["mult"] for s in spins], default=1.0),
    }


# --------------------------------------------------------------------------- #
# One paid spin
# --------------------------------------------------------------------------- #

def spin(mode: Mode, stake: float, forced: dict | None = None) -> dict:
    weights = mode.weights
    if forced:
        base_grid = forced_grid(weights, forced["symbol"], forced["count"])
    else:
        base_grid = draw_grid(weights)
    base = resolve_chain(base_grid, stake, weights,
                         pay_scale=mode.pay_scale, top_scale=mode.top_scale)

    feature = None
    if base["scatters"] >= SCATTER_MIN:
        feature = play_feature(stake, weights, base["scatters"],
                               pay_scale=mode.pay_scale, top_scale=mode.top_scale)

    total = base["total"] + (feature["total"] if feature else 0.0)
    return {
        "base": base,
        "feature": feature,
        "total": round(total, 2),
        "win": total > 0,
    }

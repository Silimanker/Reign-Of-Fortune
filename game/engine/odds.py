from __future__ import annotations

import math
import random

from .symbols import (
    COLS,
    ROWS,
    CELLS,
    MAX_CASCADES,
    SCATTER_KEY,
    TRIGGER_KEY,
    WILD_KEY,
    SCATTER_MIN,
    BONUS_MULT_STEP,
    BONUS_MULT_CAP,
    BONUS_RETRIGGER,
    BONUS_MAX_SPINS,
    GRID_KEYS,
    PAYS_SYMBOLS,
    LADDER_SHAPE,
    Mode,
)
from .outcomes import (
    evaluate,
    scatter_count,
    resolve_chain,
    free_spins_for,
    scatter_pay,
)

def binom_at_least(p: float, n: int = CELLS, low: int = 8) -> float:
    """P(Binomial(n, p) >= low), exact."""
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    keep = math.comb(n, low) * p**low * (1 - p) ** (n - low)
    prob = keep
    for k in range(low, n):
        keep *= (n - k) / (k + 1) * p / (1 - p)
        prob += keep
    return min(prob, 1.0)


def binom_tier(p: float, count: int, n: int = CELLS) -> float:
    """Exact P(Binomial(n, p) == count)."""
    if p <= 0:
        return 0.0
    return math.comb(n, count) * p**count * (1 - p) ** (n - count)


def symbol_stats(mode: Mode) -> list[dict]:
    """Per-symbol probability, hit rate and stake return for one table."""
    weights = dict(zip(GRID_KEYS, mode.weights))
    scale = mode.pay_scale
    rows: list[dict] = []

    for sym in PAYS_SYMBOLS:
        p = weights[sym.key]
        p8 = sum(binom_tier(p, k) for k in range(8, 10))
        p10 = sum(binom_tier(p, k) for k in range(10, 12))
        p12 = sum(binom_tier(p, k) for k in range(12, CELLS + 1))
        pays = (
            round(sym.pays[0] * scale, 2),
            round(sym.pays[1] * scale, 2),
            round(sym.pays[2] * scale * mode.top_scale, 2),
        )
        ev = p8 * pays[0] + p10 * pays[1] + p12 * pays[2]
        rows.append({
            "key": sym.key,
            "name": sym.name,
            "tier": sym.tier,
            "icon": sym.url,
            "glyph": sym.glyph,
            "color": sym.color,
            "note": sym.note,
            "pays": pays,
            "cell_pct": round(p * 100, 3),
            "hit_pct": round((p8 + p10 + p12) * 100, 3),
            "tiers": [round(p8 * 100, 4), round(p10 * 100, 4), round(p12 * 100, 4)],
            "return_pct": round(ev * 100, 3),
        })
    return rows


def base_rtp(mode: Mode) -> float:
    """Expected return of one paid grid before any cascade or feature."""
    return sum(row["return_pct"] for row in symbol_stats(mode)) / 100.0


def scatter_stats(mode: Mode) -> dict:
    weights = dict(zip(GRID_KEYS, mode.weights))
    p = weights[SCATTER_KEY] + weights[TRIGGER_KEY]
    return {
        "emblem_pct": round(weights[SCATTER_KEY] * 100, 3),
        "seal_pct": round(weights[TRIGGER_KEY] * 100, 3),
        "any_pct": round(p * 100, 3),
        "odds": f"1 in {round(1 / binom_at_least(p, low=SCATTER_MIN))}",
        "trigger_pct": round(binom_at_least(p, low=SCATTER_MIN) * 100, 3),
    }


# --------------------------------------------------------------------------- #
# Simulation (used by the tuner and quoted on the paytable)
# --------------------------------------------------------------------------- #

def simulate(mode: Mode, spins: int = 60_000, seed: int = 20261102) -> dict:
    """Monte-Carlo the whole game - cascades, bonus, retriggers included."""
    rng = random.Random(seed)
    weights = mode.weights

    wagered = 0.0
    returned = 0.0
    hits = 0
    profitable_spins = 0
    features = 0
    win_total = 0.0
    cascade_total = 0
    free_total = 0
    free_spins_played = 0
    best_spin = 0.0

    for _ in range(spins):
        wagered += 1.0
        grid = rng.choices(GRID_KEYS, weights=weights, k=CELLS)
        base = _sim_chain(grid, 1.0, weights, rng, 1.0, 1.0, None,
                          mode.pay_scale, mode.top_scale)
        spin_return = base["total"]
        cascade_total += base["cascades"]

        if base["scatters"] >= SCATTER_MIN:
            features += 1
            spin_return += scatter_pay(base["scatters"]) * mode.pay_scale
            queue, played, mult = free_spins_for(base["scatters"]), 0, 1.0
            while queue > 0 and played < BONUS_MAX_SPINS:
                queue -= 1
                played += 1
                free_spins_played += 1
                fgrid = rng.choices(GRID_KEYS, weights=weights, k=CELLS)
                chain = _sim_chain(fgrid, 1.0, weights, rng, mult, BONUS_MULT_CAP,
                                   WILD_KEY, mode.pay_scale, mode.top_scale)
                mult = chain["mult"]
                spin_return += chain["total"]
                free_total += chain["total"]
                if chain["scatters"] >= SCATTER_MIN:
                    queue += BONUS_RETRIGGER

        returned += spin_return
        if spin_return > 0:
            hits += 1
            win_total += spin_return
        if spin_return > 1.0:
            profitable_spins += 1
        best_spin = max(best_spin, spin_return)

    return {
        "rtp": returned / wagered,
        "hit_rate": hits / spins,
        "profit_rate": profitable_spins / spins,
        "feature_rate": features / spins,
        "avg_win": (win_total / hits) if hits else 0.0,
        "best_spin": best_spin,
        "avg_cascades": cascade_total / spins,
        "free_spins_per_bonus": free_spins_played / features if features else 0.0,
        "feature_share": free_total / returned if returned else 0.0,
        "spins": spins,
    }


def _sim_chain(grid: list[str], stake: float, weights: tuple[float, ...],
               rng: random.Random, start_mult: float, cap: float,
               wild: str | None, pay_scale: float = 1.0,
               top_scale: float = 1.0) -> dict:
    """``resolve_chain`` with an injectable RNG, for the tuner."""
    total = 0.0
    mult = start_mult
    scatters = scatter_count(grid)
    cascades = 0
    ladder = False
    ladder_keys = frozenset(k for k in LADDER_SHAPE)

    for _ in range(MAX_CASCADES):
        wins, cells = evaluate(grid, wild, pay_scale, top_scale)
        if not wins:
            break
        if not ladder and any(w["key"] in ladder_keys for w in wins):
            ladder = True
        total += sum(w["mult"] for w in wins) * stake * mult
        cascades += 1
        if mult < cap:
            mult = min(cap, mult + BONUS_MULT_STEP)

        out = list(grid)
        for c in range(COLS):
            keep = [grid[r * COLS + c] for r in range(ROWS) if (r * COLS + c) not in cells]
            fresh = rng.choices(population=GRID_KEYS, weights=weights, k=ROWS - len(keep))
            column = fresh + keep
            for r in range(ROWS):
                out[r * COLS + c] = column[r]
        grid = out

    return {"total": total, "mult": mult, "scatters": scatters,
            "cascades": cascades, "ladder": ladder}

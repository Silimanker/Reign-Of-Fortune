from __future__ import annotations

import json

from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse

from .. import engine
from ..models import GameRound
from ..services import wallet
from .helpers import terms_required


@terms_required
def menu(request):
    player = wallet.player_for_request(request)
    recent = list(GameRound.objects.filter(player=player)[:6])
    return render(request, "game/menu.html", {
        "player": player,
        "modes": engine.MODES,
        "recent": recent,
    })


@terms_required
def modes(request):
    return render(request, "game/modes.html", {
        "modes_info": [{"mode": mode} for mode in engine.MODES],
    })


@terms_required
def slot_screen(request, slug):
    mode = engine.get_mode(slug)
    if mode is None:
        return redirect("game:modes")

    player = wallet.player_for_request(request)

    mode_config = {
        "slug": mode.slug,
        "name": mode.name,
        "sect": mode.sect,
        "risk": mode.risk,
        "rtp": mode.rtp,
        "edge": mode.edge,
        "min": mode.min_stake,
        "max": mode.max_stake,
        "default": mode.default_stake,
    }
    player_config = {
        "balance": float(player.spirit_stones),
        "fortuneFavor": player.favor_percent,
    }
    symbol_config = [
        {
            "key": symbol.key,
            "name": symbol.name,
            "tier": symbol.tier,
            "icon": symbol.url,
            "glyph": symbol.glyph,
            "color": symbol.color,
            "pays": list(symbol.pays),
        }
        for symbol in engine.SYMBOLS
    ]

    config = {
        "spinUrl": reverse("game:spin"),
        "mode": mode_config,
        "scatterMin": engine.SCATTER_MIN,
        "symbols": symbol_config,
        "player": player_config,
    }

    return render(request, "game/slots.html", {
        "mode": mode,
        "config_json": json.dumps(config),
        "recent": list(GameRound.objects.filter(player=player)[:8]),
        "stake_steps": stake_steps(mode, player),
        "symbols": engine.display_symbols(mode),
        "scatter_min": engine.SCATTER_MIN,
        "player": player,
        "beta_tools": settings.BETA_TOOLS,
    })


def stake_steps(mode, player) -> list[tuple[str, int]]:
    balance = int(player.spirit_stones)
    candidates = [mode.min_stake, mode.max_stake // 4, mode.max_stake // 2, mode.max_stake]
    if balance < mode.min_stake:
        return [(f"{mode.min_stake:,}", mode.min_stake)]

    steps, seen = [], set()
    for value in candidates + [balance]:
        value = max(mode.min_stake, min(value, mode.max_stake, balance))
        if value > 0 and value not in seen:
            seen.add(value)
            steps.append((f"{value:,}", value))
    return steps[:4]


@terms_required
def paytable(request):
    slug = request.GET.get("mode", engine.MODES[0].slug)
    mode = engine.get_mode(slug) or engine.MODES[0]

    symbol_rows = engine.symbol_stats(mode)
    scatter_rows = engine.scatter_stats(mode)
    total_return = sum(row["return_pct"] for row in symbol_rows)

    return render(request, "game/paytable.html", {
        "mode": mode,
        "modes": engine.MODES,
        "sym_stats": symbol_rows,
        "scat_stats": scatter_rows,
        "total_return": round(total_return, 2),
        "house_edge": round(100 - mode.rtp * 100, 1),
        "sim_rtp": round(mode.sim_rtp * 100, 2),
        "sim_hit": round(mode.sim_hit_rate * 100, 1),
        "sim_profit": round(mode.sim_profit_rate * 100, 1),
        "sim_feat": mode.feature_odds,
        "sim_avg_win": round(mode.sim_avg_win, 2),
        "ladder_syms": engine.LADDER,
        "scatter_syms": engine.SCATTERS,
        "royal_syms": engine.ROYALS,
        "pay_tiers": engine.PAY_TIERS,
        "scatter_min": engine.SCATTER_MIN,
    })

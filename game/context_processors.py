from __future__ import annotations

from decimal import Decimal

from . import wallet


def realm(request):
    """Wallet state for the signed-in cultivator, available on every template."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"player": None, "spirit_stones": Decimal("0.00")}

    try:
        player = wallet.player_for(user)
    except Exception:  # pragma: no cover - tables not migrated yet
        return {"player": None, "spirit_stones": Decimal("0.00")}

    return {
        "player": player,
        "spirit_stones": player.spirit_stones,
    }

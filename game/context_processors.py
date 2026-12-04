from __future__ import annotations

from decimal import Decimal

from .services import wallet

def realm(request):
    player = wallet.player_for_request(request)
    if player is None:
        return {"player": None, "spirit_stones": Decimal("0.00")}

    return {
        "player": player,
        "spirit_stones": player.spirit_stones,
    }

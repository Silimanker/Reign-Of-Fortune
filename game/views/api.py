from __future__ import annotations

import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .. import engine, services
from ..services import wallet


@require_POST
def spin(request):
    if not request.user.is_authenticated:
        return JsonResponse({"ok": False, "error": "Sign in to spin."}, status=401)

    player = wallet.player_for_request(request)
    if player.terms_accepted_at is None:
        return JsonResponse(
            {"ok": False, "error": "Accept the Terms of Service to play."}, status=403)

    try:
        payload = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"ok": False, "error": "Malformed request."}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"ok": False, "error": "A spin request must be an object."}, status=400)

    mode = engine.get_mode(str(payload.get("mode", "")))
    if mode is None:
        return JsonResponse({"ok": False, "error": "Unknown table."}, status=400)

    forced = None
    raw_force = payload.get("force")
    if raw_force:
        if not settings.BETA_TOOLS:
            return JsonResponse(
                {"ok": False, "error": "Test spins are disabled."}, status=400)
        forced = parse_forced_grid(raw_force)
        if forced is None:
            return JsonResponse(
                {"ok": False, "error": "Unknown test symbol."}, status=400)

    try:
        result = services.perform_spin(player, mode, payload.get("stake", 0), forced)
    except services.SpinError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    return JsonResponse(result)


def parse_forced_grid(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None

    symbol = str(raw.get("symbol", ""))
    if symbol not in engine.SYMBOL_BY_KEY:
        return None

    try:
        count = int(raw.get("count", 8))
    except (TypeError, ValueError):
        return None

    return {"symbol": symbol, "count": max(1, min(engine.CELLS, count))}

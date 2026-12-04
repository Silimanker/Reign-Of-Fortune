from __future__ import annotations

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from ..services import wallet


def safe_next_url(request) -> str:
    candidate = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return ""


def terms_required(view):
    @login_required
    @wraps(view)
    def guarded(request, *args, **kwargs):
        player = wallet.player_for_request(request)
        if player.terms_accepted_at is None:
            return redirect("game:splash")
        return view(request, *args, **kwargs)

    return guarded

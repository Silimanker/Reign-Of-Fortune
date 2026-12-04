from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.staticfiles import finders
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from . import forms, slots, services, wallet
from .models import GameRound, Transaction


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

LANDING_TRACK = "game/audio/landing_page.mp3"


def _current_player(request):
    """Wallet for the signed-in user, or ``None`` for an anonymous visitor."""
    return wallet.player_for_request(request)


def _safe_next(request) -> str:
    candidate = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return ""


def terms_required(view):
    """Require a signed-in user who has accepted the Terms of Service."""

    @login_required
    @wraps(view)
    def _wrapped(request, *args, **kwargs):
        player = wallet.player_for_request(request)
        if player.terms_accepted_at is None:
            return redirect("game:splash")
        return view(request, *args, **kwargs)

    return _wrapped


def _splash_context(request, *, auth_form=None, auth_mode=""):
    has_landing = finders.find(LANDING_TRACK) is not None
    player = _current_player(request)
    signed_in = request.user.is_authenticated

    return {
        "landing_music": static(LANDING_TRACK) if has_landing else "",
        "signed_in": signed_in,
        "player": player,
        "spirit_stones": player.spirit_stones if player else Decimal("0.00"),
        "terms_accepted": bool(player and player.terms_accepted_at),
        "auto_tos": bool(signed_in and player and player.terms_accepted_at is None),
        "auth_form": auth_form,
        "auth_mode": auth_mode,
        "next": _safe_next(request),
    }


# --------------------------------------------------------------------------- #
# Landing page + account access
# --------------------------------------------------------------------------- #

@require_GET
def splash(request):
    # Only render the music dock when the landing track is actually on disk.
    # A missing file would let a stale cached copy (or the previous screen's
    # loop) keep playing behind the title screen.
    auth_mode = request.GET.get("auth", "")
    if auth_mode not in ("login", "register"):
        auth_mode = ""
    return render(
        request,
        "game/splash.html",
        _splash_context(request, auth_mode=auth_mode),
    )


def sign_in(request):
    if request.user.is_authenticated:
        player = _current_player(request)
        if player and player.terms_accepted_at:
            return redirect(_safe_next(request) or "game:menu")
        return redirect("game:splash")

    if request.method == "GET":
        target = reverse("game:splash")
        nxt = _safe_next(request)
        query = "?auth=login" + (f"&next={nxt}" if nxt else "")
        return redirect(target + query)

    form = forms.LoginForm(request.POST)
    if form.is_valid():
        user = authenticate(
            request,
            username=form.cleaned_data["email"],
            password=form.cleaned_data["password"],
        )
        if user is None:
            form.add_error(None, "Email or password is incorrect.")
        else:
            login(request, user)
            player = _current_player(request)
            if player is None or player.terms_accepted_at is None:
                return redirect("game:splash")
            return redirect(_safe_next(request) or "game:menu")

    return render(
        request,
        "game/splash.html",
        _splash_context(request, auth_form=form, auth_mode="login"),
    )


def register(request):
    if request.user.is_authenticated:
        return redirect("game:splash")

    if request.method == "GET":
        return redirect(reverse("game:splash") + "?auth=register")

    form = forms.RegisterForm(request.POST)
    if form.is_valid():
        try:
            user = form.save()
        except ValidationError as exc:
            form.add_error("email", exc)
        else:
            login(request, user)
            messages.success(
                request,
                f"Welcome, {user.first_name}. Review and accept the Terms to enter the realm.",
            )
            return redirect("game:splash")

    return render(
        request,
        "game/splash.html",
        _splash_context(request, auth_form=form, auth_mode="register"),
    )


@require_POST
def sign_out(request):
    logout(request)
    messages.success(request, "You have left the realm. Your wallet is safe until you return.")
    return redirect("game:splash")


@login_required
def account_settings(request):
    player = _current_player(request)
    profile_form = forms.ProfileForm(initial={"name": request.user.first_name})
    password_form = forms.ChangePasswordForm(user=request.user)
    delete_form = forms.DeleteAccountForm(user=request.user)

    if request.method == "POST":
        action = request.POST.get("action", "")

        if action == "profile":
            profile_form = forms.ProfileForm(request.POST)
            if profile_form.is_valid():
                name = profile_form.cleaned_data["name"]
                request.user.first_name = name
                request.user.save(update_fields=["first_name"])
                if player is not None:
                    player.name = name
                    player.save(update_fields=["name", "updated_at"])
                messages.success(request, "Cultivator name updated.")
                return redirect("game:settings")

        elif action == "password":
            password_form = forms.ChangePasswordForm(request.user, request.POST)
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, request.user)
                messages.success(request, "Password changed. Your other sessions can no longer use the old one.")
                return redirect("game:settings")

        elif action == "delete":
            if delete_form.is_valid():
                request.user.delete()
                logout(request)
                messages.success(request, "Your account, wallet and ledger have been erased.")
                return redirect("game:splash")
            messages.error(request, "Account not deleted. Check your password and the confirmation word.")

        else:
            messages.error(request, "Unknown settings action.")
            return redirect("game:settings")

    return render(request, "game/settings.html", {
        "profile_form": profile_form,
        "password_form": password_form,
        "delete_form": delete_form,
        "pending": wallet.pending_cashout(player) if player else None,
    })


@login_required
@require_POST
def accept_terms(request):
    player = _current_player(request)
    wallet.accept_terms(player)
    messages.success(request, "Terms accepted. The gates open.")
    return redirect(_safe_next(request) or "game:menu")


# --------------------------------------------------------------------------- #
# Screens
# --------------------------------------------------------------------------- #

@terms_required
def menu(request):
    player = _current_player(request)
    recent = list(GameRound.objects.filter(player=player)[:6])
    return render(request, "game/menu.html", {
        "player": player,
        "modes": slots.MODES,
        "recent": recent,
    })


@terms_required
def topup(request):
    return render(request, "game/topup.html", {
        "presets": (100, 500, 1000, 5000, 10000),
        "methods": wallet.TOPUP_METHODS,
        "topup_min": wallet.TOPUP_MIN,
        "topup_max": wallet.TOPUP_MAX,
    })


@require_POST
def topup_submit(request):
    player = _current_player(request)
    if player is None:
        return redirect("game:sign_in")
    if player.terms_accepted_at is None:
        return redirect("game:splash")

    custom = (request.POST.get("custom") or "").strip()
    raw = custom or request.POST.get("amount", "0")
    try:
        amount = Decimal(raw)
    except InvalidOperation:
        amount = Decimal("0")
    if not amount.is_finite():
        amount = Decimal("0")

    method = request.POST.get("method", wallet.TOPUP_METHODS[0])
    if method not in wallet.TOPUP_METHODS:
        method = wallet.TOPUP_METHODS[0]
    account = (request.POST.get("account") or "").strip()

    try:
        txn = wallet.top_up(player, amount, method, account=account)
    except (ValueError, InvalidOperation) as exc:
        message = str(exc) or "Enter a valid top-up amount."
        messages.error(request, message)
        return redirect("game:topup")

    messages.success(
        request,
        f"Payment confirmed. {txn.amount:,.2f} Spirit Stones credited to your wallet. "
        f"Balance: {player.spirit_stones:,.2f} SS.",
    )
    return redirect("game:ring")


@terms_required
def spatial_ring(request):
    player = _current_player(request)
    transactions = list(Transaction.objects.filter(player=player)[:60])
    # A pending cashout is always one of the newest rows, so read it from the
    # ledger page we already fetched instead of paying for a second query.
    pending = next(
        (t for t in transactions
         if t.kind == Transaction.Kind.CASHOUT
         and t.status == Transaction.Status.PENDING),
        None,
    )
    return render(request, "game/ring.html", {
        "player": player,
        "transactions": transactions,
        "cashout_min": wallet.CASHOUT_MIN,
        "methods": wallet.CASHOUT_METHODS,
        "pending": pending,
    })


@require_POST
def cashout_submit(request):
    player = _current_player(request)
    if player is None:
        return redirect("game:sign_in")
    if player.terms_accepted_at is None:
        return redirect("game:splash")

    try:
        amount = Decimal(request.POST.get("amount", "0"))
    except InvalidOperation:
        amount = Decimal("0")
    if not amount.is_finite():
        amount = Decimal("0")

    method = request.POST.get("method", wallet.CASHOUT_METHODS[0])
    if method not in wallet.CASHOUT_METHODS:
        method = wallet.CASHOUT_METHODS[0]
    account_name = (request.POST.get("account_name") or "").strip()
    account = (request.POST.get("account") or "").strip()

    if len(account_name) < 2:
        messages.error(request, "Enter the full name on the receiving account.")
        return redirect("game:ring")
    if len(account) < 4:
        messages.error(request, "Enter a valid mobile number or bank account number.")
        return redirect("game:ring")

    try:
        txn = wallet.cash_out(
            player, amount, method,
            account=account, account_name=account_name,
        )
    except (ValueError, InvalidOperation) as exc:
        message = str(exc) or "Enter a valid cashout amount."
        messages.error(request, message)
        return redirect("game:ring")

    messages.success(
        request,
        f"Cashout of {txn.amount:,.2f} SS (PHP {txn.amount:,.2f}) requested to "
        f"{method}. Reference {txn.pk:06d}. Processing time is 1–2 banking days.",
    )
    return redirect("game:ring")


@terms_required
def modes(request):
    return render(request, "game/modes.html", {
        "modes_info": [{"mode": m} for m in slots.MODES],
    })


@terms_required
def slot_screen(request, slug):
    mode = slots.get_mode(slug)
    if mode is None:
        return redirect("game:modes")

    player = _current_player(request)

    config = {
        "spinUrl": reverse("game:spin"),
        "mode": {
            "slug":    mode.slug,
            "name":    mode.name,
            "sect":    mode.sect,
            "risk":    mode.risk,
            "rtp":     mode.rtp,
            "edge":    mode.edge,
            "min":     mode.min_stake,
            "max":     mode.max_stake,
            "default": mode.default_stake,
        },
        "scatterMin": slots.SCATTER_MIN,
        "symbols": [
            {
                "key":   s.key,
                "name":  s.name,
                "tier":  s.tier,
                "icon":  s.url,
                "glyph": s.glyph,
                "color": s.color,
                "pays":  list(s.pays),
            }
            for s in slots.SYMBOLS
        ],
        "player": {
            "balance":       float(player.spirit_stones),
            "fortuneFavor":  player.favor_percent,
        },
    }

    return render(request, "game/slots.html", {
        "mode":        mode,
        "config_json": json.dumps(config),
        "recent":      list(GameRound.objects.filter(player=player)[:8]),
        "stake_steps": _stake_steps(mode, player),
        "symbols":     slots.display_symbols(mode),
        "scatter_min": slots.SCATTER_MIN,
        "player":      player,
        "beta_tools":  settings.BETA_TOOLS,
    })


def _stake_steps(mode, player) -> list[tuple[str, int]]:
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
    slug = request.GET.get("mode", slots.MODES[0].slug)
    mode = slots.get_mode(slug) or slots.MODES[0]

    sym_stats   = slots.symbol_stats(mode)
    scat_stats  = slots.scatter_stats(mode)
    total_return = sum(r["return_pct"] for r in sym_stats)

    return render(request, "game/paytable.html", {
        "mode":         mode,
        "modes":        slots.MODES,
        "sym_stats":    sym_stats,
        "scat_stats":   scat_stats,
        "total_return": round(total_return, 2),
        "house_edge":   round(100 - mode.rtp * 100, 1),
        "sim_rtp":      round(mode.sim_rtp * 100, 2),
        "sim_hit":      round(mode.sim_hit_rate * 100, 1),
        "sim_profit":    round(mode.sim_profit_rate * 100, 1),
        "sim_feat":     mode.feature_odds,
        "sim_avg_win":  round(mode.sim_avg_win, 2),
        "ladder_syms":  slots.LADDER,
        "scatter_syms": slots.SCATTERS,
        "royal_syms":   slots.ROYALS,
        "pay_tiers":    slots.PAY_TIERS,
        "scatter_min":  slots.SCATTER_MIN,
    })


@login_required
@require_POST
def reset_demo(request):
    player = _current_player(request)
    wallet.reset_player(player)
    messages.success(request, "Realm reset: 5,000 Spirit Stones, clean ledger.")
    return redirect("game:menu")


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #

@require_POST
def spin(request):
    if not request.user.is_authenticated:
        return JsonResponse({"ok": False, "error": "Sign in to spin."}, status=401)
    player = _current_player(request)
    if player.terms_accepted_at is None:
        return JsonResponse(
            {"ok": False, "error": "Accept the Terms of Service to play."}, status=403)

    try:
        payload = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"ok": False, "error": "Malformed request."}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"ok": False, "error": "A spin request must be an object."}, status=400)

    mode = slots.get_mode(str(payload.get("mode", "")))
    if mode is None:
        return JsonResponse({"ok": False, "error": "Unknown table."}, status=400)

    forced = None
    raw_force = payload.get("force")
    if raw_force:
        if not settings.BETA_TOOLS:
            return JsonResponse(
                {"ok": False, "error": "Test spins are disabled."}, status=400)
        forced = _parse_force(raw_force)
        if forced is None:
            return JsonResponse(
                {"ok": False, "error": "Unknown test symbol."}, status=400)

    try:
        result = services.perform_spin(
            player,
            mode,
            payload.get("stake", 0),
            forced,
        )
    except services.SpinError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    return JsonResponse(result)


def _parse_force(raw) -> dict | None:
    """Validate a beta-tester payload: {"symbol": key, "count": n}."""
    if not isinstance(raw, dict):
        return None
    symbol = str(raw.get("symbol", ""))
    if symbol not in slots.SYMBOL_BY_KEY:
        return None
    try:
        count = int(raw.get("count", 8))
    except (TypeError, ValueError):
        return None
    return {"symbol": symbol, "count": max(1, min(slots.CELLS, count))}

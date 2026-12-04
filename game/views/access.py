from __future__ import annotations

from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.staticfiles import finders
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from .. import forms
from ..services import wallet
from .helpers import safe_next_url

LANDING_TRACK = "game/audio/landing_page.mp3"


def splash_context(request, *, auth_form=None, auth_mode=""):
    has_landing = finders.find(LANDING_TRACK) is not None
    player = wallet.player_for_request(request)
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
        "next": safe_next_url(request),
    }


@require_GET
def splash(request):
    auth_mode = request.GET.get("auth", "")
    if auth_mode not in ("login", "register"):
        auth_mode = ""
    return render(
        request,
        "game/splash.html",
        splash_context(request, auth_mode=auth_mode),
    )


def sign_in(request):
    if request.user.is_authenticated:
        player = wallet.player_for_request(request)
        if player and player.terms_accepted_at:
            return redirect(safe_next_url(request) or "game:menu")
        return redirect("game:splash")

    if request.method == "GET":
        target = reverse("game:splash")
        nxt = safe_next_url(request)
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
            player = wallet.player_for_request(request)
            if player is None or player.terms_accepted_at is None:
                return redirect("game:splash")
            return redirect(safe_next_url(request) or "game:menu")

    return render(
        request,
        "game/splash.html",
        splash_context(request, auth_form=form, auth_mode="login"),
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
        splash_context(request, auth_form=form, auth_mode="register"),
    )


@require_POST
def sign_out(request):
    logout(request)
    messages.success(request, "You have left the realm. Your wallet is safe until you return.")
    return redirect("game:splash")


@login_required
def account_settings(request):
    player = wallet.player_for_request(request)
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
                messages.success(
                    request,
                    "Password changed. Your other sessions can no longer use the old one.",
                )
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
    player = wallet.player_for_request(request)
    wallet.accept_terms(player)
    messages.success(request, "Terms accepted. The gates open.")
    return redirect(safe_next_url(request) or "game:menu")

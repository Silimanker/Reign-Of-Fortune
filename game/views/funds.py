from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ..models import Transaction
from ..services import wallet
from .helpers import terms_required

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
    player = wallet.player_for_request(request)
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
    if not wallet.account_last_four(account):
        messages.error(
            request,
            "Enter the mobile number or bank account you are paying from.",
        )
        return redirect("game:topup")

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
def wallet_screen(request):
    player = wallet.player_for_request(request)
    transactions = list(Transaction.objects.filter(player=player)[:60])
    pending = next(
        (txn for txn in transactions
         if txn.kind == Transaction.Kind.CASHOUT
         and txn.status == Transaction.Status.PENDING),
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
    player = wallet.player_for_request(request)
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
    if not wallet.account_last_four(account):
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

@login_required
@require_POST
def reset_demo(request):
    player = wallet.player_for_request(request)
    wallet.reset_player(player)
    messages.success(request, "Realm reset: 5,000 Spirit Stones, clean ledger.")
    return redirect("game:menu")

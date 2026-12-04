"""Spirit Stone wallet and ledger helpers.

The ``Player`` row holds the balance (the wallet) and ``Transaction`` is the
append-only ledger. Every add or subtract - stake, win, bonus, top-up,
cashout, reset - goes through :func:`record` so the two never drift.
"""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction as db_transaction

from ..models import Player, Transaction

STARTING_STONES = Decimal("5000.00")
CASHOUT_MIN = Decimal("100.00")
TOPUP_MIN = Decimal("100.00")
TOPUP_MAX = Decimal("100000.00")

TOPUP_METHODS = ("GCash", "Maya", "GrabPay", "Bank Transfer")
CASHOUT_METHODS = ("GCash", "Maya", "Bank Transfer")


def display_name(user) -> str:
    name = (user.first_name or "").strip()
    if name:
        return name[:60]
    email = (getattr(user, "email", "") or user.get_username()).strip()
    return (email.split("@")[0] or "Cultivator")[:60]


def create_player(user) -> Player:
    """Create the wallet for a brand-new account with its welcome credit.

    Registration knows the player cannot exist yet, so this skips the
    ``get_or_create`` SELECT and its savepoint. The caller should wrap the
    user and wallet inserts in one transaction.
    """
    player = Player.objects.create(
        user=user,
        name=display_name(user),
        spirit_stones=STARTING_STONES,
        terms_accepted_at=None,
    )
    record(player, Transaction.Kind.ADJUST, STARTING_STONES,
           note="Welcome credit – new cultivator")
    return player


def player_for(user) -> Player:
    """Return the wallet for ``user``, creating it with a welcome credit once."""
    if user is None or not getattr(user, "is_authenticated", False):
        raise ValueError("A signed-in user is required for a wallet.")

    cached = getattr(user, "player", None)
    if cached is not None:
        return cached

    with db_transaction.atomic():
        player, created = Player.objects.get_or_create(
            user=user,
            defaults={
                "name": display_name(user),
                "spirit_stones": STARTING_STONES,
                "terms_accepted_at": None,
            },
        )
        if created:
            record(player, Transaction.Kind.ADJUST, STARTING_STONES,
                   note="Welcome credit – new cultivator")
    return player


def player_for_request(request) -> Player | None:
    """Resolve the wallet once per request.

    The auth backend selects ``user.player`` already, so the common path costs
    no extra query. The result is cached on the request because the context
    processor, the terms decorator and the view all ask for it.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return None

    cached = getattr(request, "_rof_player", None)
    if cached is not None:
        return cached

    player = getattr(user, "player", None)
    if player is None:
        player = player_for(user)

    request._rof_player = player
    return player


def record(player: Player, kind: str, amount, note: str = "",
           status: str = Transaction.Status.DONE) -> Transaction:
    return Transaction.objects.create(
        player=player,
        kind=kind,
        amount=Decimal(amount).quantize(Decimal("0.01")),
        balance_after=player.spirit_stones,
        note=note,
        status=status,
    )


def top_up(player: Player, amount: Decimal, method: str,
           account: str = "") -> Transaction:
    amount = Decimal(amount).quantize(Decimal("0.01"))
    if amount < TOPUP_MIN:
        raise ValueError(f"Minimum top-up is {TOPUP_MIN:,.2f} Spirit Stones.")
    if amount > TOPUP_MAX:
        raise ValueError(f"Maximum top-up is {TOPUP_MAX:,.2f} Spirit Stones.")
    with db_transaction.atomic():
        locked = Player.objects.select_for_update().get(pk=player.pk)
        locked.spirit_stones += amount
        locked.save(update_fields=["spirit_stones", "updated_at"])
        masked = f" •••• {account[-4:]}" if account else ""
        txn = record(locked, Transaction.Kind.TOPUP, amount,
                     note=f"{method}{masked} – Spirit Stone top-up")
    player.spirit_stones = locked.spirit_stones
    return txn


def cash_out(player: Player, amount: Decimal, method: str,
             account: str = "", account_name: str = "") -> Transaction:
    amount = Decimal(amount).quantize(Decimal("0.01"))
    with db_transaction.atomic():
        locked = Player.objects.select_for_update().get(pk=player.pk)
        if amount < CASHOUT_MIN:
            raise ValueError(f"Minimum cashout is {CASHOUT_MIN:,.2f} Spirit Stones.")
        if amount > locked.spirit_stones:
            raise ValueError("That is more than your Spatial Ring holds.")
        locked.spirit_stones -= amount
        locked.save(update_fields=["spirit_stones", "updated_at"])
        masked = f" •••• {account[-4:]}" if account else ""
        holder = f" ({account_name[:40]})" if account_name else ""
        txn = record(locked, Transaction.Kind.CASHOUT, amount,
                     note=f"{method}{masked}{holder} – Peso withdrawal",
                     status=Transaction.Status.PENDING)
    player.spirit_stones = locked.spirit_stones
    return txn


def pending_cashout(player: Player) -> Transaction | None:
    return (Transaction.objects
            .filter(player=player, kind=Transaction.Kind.CASHOUT,
                    status=Transaction.Status.PENDING)
            .order_by("-created_at")
            .first())


def accept_terms(player: Player) -> Player:
    from django.utils import timezone

    if player.terms_accepted_at is None:
        player.terms_accepted_at = timezone.now()
        player.save(update_fields=["terms_accepted_at", "updated_at"])
    return player


def reset_player(player: Player) -> Player:
    """Fresh ring and clean ledger for one account. Handy mid-demo."""
    with db_transaction.atomic():
        locked = Player.objects.select_for_update().get(pk=player.pk)
        locked.spirit_stones = STARTING_STONES
        locked.fortune_favor = 0
        locked.charm_active = False
        locked.free_spins = 0
        locked.save(update_fields=[
            "spirit_stones", "fortune_favor", "charm_active",
            "free_spins", "updated_at",
        ])
        locked.transactions.all().delete()
        locked.rounds.all().delete()
        record(locked, Transaction.Kind.ADJUST, STARTING_STONES,
               note="Demo reset – fresh ring")
    player.spirit_stones = STARTING_STONES
    player.fortune_favor = 0
    return player

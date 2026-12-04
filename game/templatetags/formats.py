"""Small display helpers for the realm templates."""

from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


def _as_decimal(value) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


@register.filter
def compact_money(value) -> str:
    """Shorten seven-figure balances so they fit the header and cards.

    ``586647760`` becomes ``586.65M``; values below a million keep the usual
    grouped form with two decimals. The exact figure stays available through
    ``intcomma`` wherever there is room for it.
    """
    amount = _as_decimal(value)
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    if amount >= Decimal("1000000000"):
        return f"{sign}{amount / Decimal('1000000000'):.2f}B"
    if amount >= Decimal("1000000"):
        return f"{sign}{amount / Decimal('1000000'):.2f}M"
    if amount == amount.to_integral_value():
        return f"{sign}{amount:,.0f}"
    return f"{sign}{amount:,.2f}"

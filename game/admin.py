from django.contrib import admin

from .models import GameRound, Player, Transaction


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = (
        "name", "user", "spirit_stones", "fortune_favor",
        "terms_accepted_at", "updated_at",
    )
    search_fields = ("name", "user__email", "user__username")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "player", "kind", "amount", "balance_after", "status")
    list_filter = ("kind", "status")
    search_fields = ("player__name", "player__user__email", "note")


@admin.register(GameRound)
class GameRoundAdmin(admin.ModelAdmin):
    list_display = ("created_at", "mode_name", "selection_label", "stake",
                    "multiplier", "payout", "cascade_count", "free_spins_won",
                    "result_key", "is_win", "is_free")
    list_filter = ("mode_slug", "bet_type", "is_win")

"""Auth backend that fetches the wallet in the same query as the user.

The header needs the cultivator's name and Spirit Stones on every screen. The
default backend loads the user, then the context processor loads the player:
two round trips. Selecting the reverse one-to-one relation here turns that into
one, which matters when the database is a pooler in another region.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class RealmModelBackend(ModelBackend):
    def get_user(self, user_id):
        User = get_user_model()
        try:
            return User.objects.select_related("player").get(pk=user_id)
        except User.DoesNotExist:
            return None

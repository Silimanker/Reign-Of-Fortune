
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

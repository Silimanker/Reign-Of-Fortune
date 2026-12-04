
from __future__ import annotations

from django.contrib.auth.hashers import PBKDF2PasswordHasher

class TunedPBKDF2PasswordHasher(PBKDF2PasswordHasher):
    iterations = 390_000

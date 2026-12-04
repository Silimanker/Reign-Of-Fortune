"""Password hashing tuned for a responsive prototype.

Django 6 hashes new passwords with 1.5 million PBKDF2 rounds, which costs
roughly a second on a laptop. This subclass keeps the same algorithm (so every
existing hash still verifies) with a lower work factor. Increase the count
before handling real credentials.
"""

from __future__ import annotations

from django.contrib.auth.hashers import PBKDF2PasswordHasher


class TunedPBKDF2PasswordHasher(PBKDF2PasswordHasher):
    iterations = 390_000

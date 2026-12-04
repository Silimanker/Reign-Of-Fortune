"""Account forms used by the landing-page auth modal."""

from __future__ import annotations

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db import transaction as db_transaction

from .services import wallet

User = get_user_model()


class RegisterForm(forms.Form):
    name = forms.CharField(max_length=60, min_length=2)
    email = forms.EmailField(max_length=150)
    password = forms.CharField(min_length=8, max_length=128)
    confirm = forms.CharField(min_length=8, max_length=128)

    def clean_name(self):
        name = (self.cleaned_data["name"] or "").strip()
        if len(name) < 2:
            raise ValidationError("Enter the name you want the sect to use.")
        return name

    def clean_email(self):
        # The unique constraint on the username is the real guard. Checking
        # here with a second SELECT would add another round trip to a database
        # that lives in another region; the insert reports a duplicate instead.
        return (self.cleaned_data["email"] or "").strip().lower()

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm = cleaned.get("confirm")
        if password and confirm and password != confirm:
            self.add_error("confirm", "The two passwords do not match.")
        return cleaned

    def save(self):
        email = self.cleaned_data["email"]
        try:
            # One transaction: user, wallet and welcome credit all commit
            # together, with no nested savepoint from get_or_create.
            with db_transaction.atomic():
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    password=self.cleaned_data["password"],
                    first_name=self.cleaned_data["name"],
                )
                wallet.create_player(user)
        except IntegrityError:
            raise ValidationError("An account with this email already exists.")
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(max_length=150)
    password = forms.CharField(max_length=128)

    def clean_email(self):
        return (self.cleaned_data["email"] or "").strip().lower()


class ProfileForm(forms.Form):
    name = forms.CharField(max_length=60, min_length=2)

    def clean_name(self):
        name = (self.cleaned_data["name"] or "").strip()
        if len(name) < 2:
            raise ValidationError("Enter a name of at least two characters.")
        return name


class ChangePasswordForm(forms.Form):
    current_password = forms.CharField(max_length=128, strip=False)
    new_password = forms.CharField(min_length=8, max_length=128, strip=False)
    confirm = forms.CharField(min_length=8, max_length=128, strip=False)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        value = self.cleaned_data["current_password"]
        if not self.user.check_password(value):
            raise ValidationError("That is not your current password.")
        return value

    def clean(self):
        cleaned = super().clean()
        new = cleaned.get("new_password")
        confirm = cleaned.get("confirm")
        if new and confirm and new != confirm:
            self.add_error("confirm", "The two passwords do not match.")
        if new and self.user.check_password(new):
            self.add_error("new_password", "Choose a password you have not used here before.")
        return cleaned

    def save(self):
        self.user.set_password(self.cleaned_data["new_password"])
        self.user.save(update_fields=["password"])
        return self.user


class DeleteAccountForm(forms.Form):
    password = forms.CharField(max_length=128, strip=False)
    confirm = forms.CharField(max_length=16)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        value = self.cleaned_data["password"]
        if not self.user.check_password(value):
            raise ValidationError("That is not your current password.")
        return value

    def clean_confirm(self):
        value = (self.cleaned_data["confirm"] or "").strip()
        if value.upper() != "DELETE":
            raise ValidationError('Type DELETE to confirm account deletion.')
        return value

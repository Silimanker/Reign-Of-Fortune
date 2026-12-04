"""Account forms used by the landing-page auth modal."""

from __future__ import annotations

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from . import wallet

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
        email = (self.cleaned_data["email"] or "").strip().lower()
        if User.objects.filter(username__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm = cleaned.get("confirm")
        if password and confirm and password != confirm:
            self.add_error("confirm", "The two passwords do not match.")
        return cleaned

    def save(self):
        email = self.cleaned_data["email"]
        user = User.objects.create_user(
            username=email,
            email=email,
            password=self.cleaned_data["password"],
            first_name=self.cleaned_data["name"],
        )
        wallet.player_for(user)
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(max_length=150)
    password = forms.CharField(max_length=128)

    def clean_email(self):
        return (self.cleaned_data["email"] or "").strip().lower()

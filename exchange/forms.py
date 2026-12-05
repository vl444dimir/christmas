from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import GiftGroup, Member


class SignupForm(UserCreationForm):
    class Meta:
        model = Member
        fields = ("first_name", "email", "avatar")
        widgets = {"email": forms.EmailInput(attrs={"autocomplete": "email"})}

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if Member.objects.filter(email=email).exists():
            raise forms.ValidationError("Эта почта уже зарегистрирована.")
        return email


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="Электронная почта", widget=forms.EmailInput(attrs={"autocomplete": "username"})
    )


class GroupForm(forms.ModelForm):
    class Meta:
        model = GiftGroup
        fields = ("name", "budget", "draw_date", "gift_date")
        widgets = {
            "draw_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "gift_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }

    def clean_budget(self):
        budget = self.cleaned_data["budget"]
        if budget <= 0:
            raise forms.ValidationError("Укажите бюджет больше нуля.")
        return budget

    def clean(self):
        data = super().clean()
        draw, gift = data.get("draw_date"), data.get("gift_date")
        if draw and gift and gift < draw:
            self.add_error("gift_date", "Вручение должно быть в день жеребьёвки или позже.")
        return data

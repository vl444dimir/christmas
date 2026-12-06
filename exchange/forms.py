from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import ChatMessage, GiftGroup, Member, Preference, Wish


class SignupForm(UserCreationForm):
    class Meta:
        model = Member
        fields = ("first_name", "email", "avatar")
        widgets = {
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "avatar": forms.RadioSelect(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password2"].help_text = ""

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


class WishForm(forms.ModelForm):
    class Meta:
        model = Wish
        fields = ("title", "comment", "link")

    def clean_link(self):
        link = self.cleaned_data["link"]
        if link and not link.lower().startswith(("http://", "https://")):
            raise forms.ValidationError("Введите ссылку с http или https.")
        return link


class PreferenceForm(forms.ModelForm):
    class Meta:
        model = Preference
        fields = ("avoid",)


class MessageForm(forms.ModelForm):
    class Meta:
        model = ChatMessage
        fields = ("body",)
        widgets = {"body": forms.Textarea(attrs={"rows": 2})}


class JoinForm(forms.Form):
    code = forms.CharField(label="Код приглашения", max_length=10)

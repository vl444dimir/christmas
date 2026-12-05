from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render

from .forms import GroupForm, SignupForm
from .models import Member


def home(request):
    groups = request.user.gift_groups.order_by("gift_date", "pk") if request.user.is_authenticated else ()
    return render(request, "exchange/home.html", {"groups": groups})


def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = SignupForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:
            if not Member.objects.filter(email=form.cleaned_data["email"]).exists():
                raise
            form.add_error("email", "Эта почта уже зарегистрирована.")
        else:
            login(request, user)
            return redirect("home")
    return render(request, "exchange/form.html", {
        "form": form, "title": "Создать аккаунт", "action": "Зарегистрироваться",
    })


@login_required
def create_group(request):
    form = GroupForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        with transaction.atomic():
            group = form.save(commit=False)
            group.organizer = request.user
            group.save()
            group.members.add(request.user)
        return redirect("home")
    return render(request, "exchange/form.html", {
        "form": form, "title": "Новая группа", "action": "Создать группу",
    })

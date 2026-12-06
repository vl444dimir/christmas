from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import GroupForm, SignupForm
from .models import Member
from .push import public_key


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


def home(request):
    if not request.user.is_authenticated:
        return render(request, "exchange/landing.html")
    groups = request.user.gift_groups.order_by("gift_date", "pk")
    return render(request, "exchange/home.html", {
        "groups": groups, "push_key": public_key(),
    })


def signup(request):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if not url_has_allowed_host_and_scheme(target, {request.get_host()}, require_https=request.is_secure()):
        target = ""
    if request.user.is_authenticated:
        return redirect(target or "home")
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
            return redirect(target or "home")
    return render(request, "exchange/form.html", {
        "form": form, "title": "Создать аккаунт", "action": "Зарегистрироваться", "next": target,
    })


@login_required
def create_group(request):
    form = GroupForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        with transaction.atomic():
            Member.objects.select_for_update().get(pk=request.user.pk)
            group = form.save(commit=False)
            group.organizer = request.user
            group.save()
            group.members.add(request.user)
        return redirect("group", group.pk)
    return render(request, "exchange/form.html", {
        "form": form, "title": "Новая группа", "action": "Создать группу",
    })

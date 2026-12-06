from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .draw import match_recipients
from .forms import JoinForm, MessageForm, PreferenceForm, WishForm
from .models import Assignment, Exclusion, GiftGroup, Invitation, Member, Preference, Wish
from .notifications import queue_events
from .push import public_key


def member_group(user, pk):
    return get_object_or_404(user.gift_groups, pk=pk)


def locked_organizer_group(user, pk):
    group = get_object_or_404(GiftGroup.objects.select_for_update(), pk=pk)
    if group.organizer_id != user.pk:
        raise PermissionDenied
    return group


@login_required
@never_cache
def group_detail(request, pk):
    group = member_group(request.user, pk)
    owner = request.user.pk == group.organizer_id
    context = {
        "group": group, "owner": owner, "push_key": public_key(),
        "roster": group.members.order_by("pk"),
        "my_wishes": Wish.objects.filter(group=group, member=request.user).order_by("pk"),
        "my_preference": Preference.objects.filter(group=group, member=request.user).first(),
    }
    if owner and not group.drawn_at:
        invite, _ = Invitation.objects.get_or_create(group=group)
        context.update(invite=invite, invite_url=request.build_absolute_uri(reverse("invite", args=[invite.code])),
                       exclusions=group.exclusions.select_related("first", "second").order_by("pk"))
    if group.drawn_at:
        giving = get_object_or_404(group.assignments.select_related("recipient"), giver=request.user)
        context.update(
            giving=giving, receiving=get_object_or_404(group.assignments, recipient=request.user),
            recipient_wishes=Wish.objects.filter(group=group, member_id=giving.recipient_id).order_by("pk"),
            recipient_preference=Preference.objects.filter(group=group, member_id=giving.recipient_id).first(),
        )
        if timezone.localdate() >= group.gift_date:
            context["reveal_open"] = True
            context["revealed_pairs"] = group.assignments.filter(
                revealed=True, giver__isnull=False, recipient__isnull=False
            ).select_related("giver", "recipient").order_by("giver__first_name", "pk")
        if owner:
            context["progress"] = group.assignments.filter(giver__isnull=False, recipient__isnull=False).aggregate(
                total=Count("pk"), bought=Count("pk", filter=Q(bought=True)),
                received=Count("pk", filter=Q(received=True)),
            )
    return render(request, "exchange/group.html", context)


@login_required
def join_by_code(request):
    form = JoinForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        code = form.cleaned_data["code"].upper()
        if Invitation.objects.filter(code=code).exists():
            return redirect("invite", code)
        form.add_error("code", "Группа не найдена. Проверьте код у организатора.")
    return render(request, "exchange/form.html", {"form": form, "title": "Вступить в группу", "action": "Найти группу"})


@login_required
@never_cache
def invitation(request, code):
    invite = get_object_or_404(Invitation.objects.select_related("group"), code=code.upper())
    group = invite.group
    if request.method == "POST":
        with transaction.atomic():
            get_object_or_404(Member.objects.select_for_update(), pk=request.user.pk)
            group = GiftGroup.objects.select_for_update().get(pk=group.pk)
            if group.members.filter(pk=request.user.pk).exists():
                return redirect("group", group.pk)
            if not group.drawn_at:
                group.members.add(request.user)
                return redirect("group", group.pk)
    elif group.members.filter(pk=request.user.pk).exists():
        return redirect("group", group.pk)
    return render(request, "exchange/invitation.html", {"group": group})


@login_required
@require_POST
@transaction.atomic
def draw(request, pk):
    group = locked_organizer_group(request.user, pk)
    if not group.drawn_at:
        people = list(group.members.values_list("pk", flat=True))
        if len(people) < 2:
            messages.error(request, "Для жеребьёвки нужны хотя бы два участника.")
            return redirect("group", pk)
        try:
            pairs = match_recipients(people, group.exclusions.values_list("first_id", "second_id"))
        except ValueError as error:
            messages.error(request, str(error))
        else:
            assignments = Assignment.objects.bulk_create([
                Assignment(group=group, giver_id=giver, recipient_id=recipient) for giver, recipient in pairs.items()
            ])
            group.drawn_at = timezone.now()
            group.save(update_fields=["drawn_at"])
            queue_events(group, "draw", [(pair.giver_id, pair.pk, f"draw:{pair.pk}") for pair in assignments])
    return redirect("group", pk)


@login_required
@require_POST
@transaction.atomic
def exclusion(request, pk, exclusion_id=None):
    group = locked_organizer_group(request.user, pk)
    if group.drawn_at:
        messages.error(request, "Жеребьёвка уже прошла. Состав пар зафиксирован.")
    elif exclusion_id is not None:
        get_object_or_404(group.exclusions, pk=exclusion_id).delete()
    else:
        values = [request.POST.get("first", ""), request.POST.get("second", "")]
        if all(value.isascii() and value.isdigit() and len(value) <= 18 for value in values):
            people = list(group.members.filter(pk__in=values).order_by("pk").values_list("pk", flat=True))
        else:
            people = []
        if len(people) == 2:
            Exclusion.objects.get_or_create(group=group, first_id=people[0], second_id=people[1])
        else:
            messages.error(request, "Выберите двух разных участников этой группы.")
    return redirect("group", pk)


@login_required
def wishes(request, pk):
    group = member_group(request.user, pk)
    form = WishForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        wish = form.save(commit=False)
        wish.group, wish.member = group, request.user
        wish.save()
        return redirect("group", pk)
    return render(request, "exchange/form.html", {
        "group": group, "form": form, "title": "Новое желание", "action": "Добавить желание",
    })


@login_required
@require_POST
def remove_wish(request, pk, wish_id):
    group = member_group(request.user, pk)
    get_object_or_404(Wish, pk=wish_id, group=group, member=request.user).delete()
    return redirect("group", pk)


@login_required
def preferences(request, pk):
    group = member_group(request.user, pk)
    current = Preference.objects.filter(group=group, member=request.user).first()
    form = PreferenceForm(request.POST if request.method == "POST" else None, instance=current)
    if form.is_valid():
        Preference.objects.update_or_create(group=group, member=request.user, defaults={"avoid": form.cleaned_data["avoid"]})
        return redirect("group", pk)
    return render(request, "exchange/form.html", {
        "group": group, "form": form, "title": "Что не дарить", "action": "Сохранить",
    })


@login_required
@never_cache
def chat(request, pk, role):
    group = member_group(request.user, pk)
    available = group.assignments.filter(giver__isnull=False, recipient__isnull=False)
    if role == "giving":
        pair = get_object_or_404(available.select_related("recipient"), giver=request.user)
        title = f"Чат с получателем · {pair.recipient.first_name}"
    elif role == "receiving":
        pair = get_object_or_404(available, recipient=request.user)
        title = "Чат с моим Сантой"
    else:
        raise Http404
    form = MessageForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        with transaction.atomic():
            pair = get_object_or_404(available.select_for_update(), pk=pair.pk)
            message = pair.messages.create(from_giver=role == "giving", body=form.cleaned_data["body"])
            target = pair.recipient_id if role == "giving" else pair.giver_id
            queue_events(group, "message", [(target, pair.pk, f"message:{message.pk}")])
        return redirect("chat", pk, role)
    return render(request, "exchange/chat.html", {
        "title": title, "group": group, "giving": role == "giving", "form": form,
        "thread": pair.messages.order_by("pk"),
    })


@login_required
@require_POST
def gift_status(request, pk, status):
    group = member_group(request.user, pk)
    if status == "bought":
        updated = group.assignments.filter(giver=request.user, recipient__isnull=False).update(bought=True)
    elif status == "received":
        updated = group.assignments.filter(recipient=request.user, giver__isnull=False).update(received=True)
    else:
        raise Http404
    if not updated:
        raise Http404
    return redirect("group", pk)


@login_required
@require_POST
def reveal(request, pk):
    group = member_group(request.user, pk)
    if not group.drawn_at or timezone.localdate() < group.gift_date:
        raise PermissionDenied
    if not group.assignments.filter(giver=request.user, recipient__isnull=False).update(revealed=True):
        raise Http404
    return redirect("group", pk)

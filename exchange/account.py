from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import Assignment, ChatMessage, GiftGroup, Member, Notification


@transaction.atomic
def erase_member(member):
    member = Member.objects.select_for_update(no_key=True).get(pk=member.pk)
    groups = member.gift_groups.select_for_update(of=("self",)).order_by("pk")
    for group in groups:
        if group.organizer_id == member.pk:
            successor = (GiftGroup.members.through.objects.filter(giftgroup_id=group.pk)
                         .exclude(member_id=member.pk).order_by("pk").values_list("member_id", flat=True).first())
            if successor is None:
                group.delete()
                continue
            group.organizer_id = successor
            group.save(update_fields=["organizer"])
    pairs = list(Assignment.objects.select_for_update().filter(Q(giver=member) | Q(recipient=member))
                 .order_by("pk").values_list("pk", flat=True))
    ChatMessage.objects.filter(assignment_id__in=pairs).delete()
    Notification.objects.filter(assignment_id__in=pairs).delete()
    member.delete()


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def delete_account(request):
    error = ""
    if request.method == "POST":
        if request.user.check_password(request.POST.get("current_password", "")):
            erase_member(request.user)
            logout(request)
            return redirect("home")
        error = "Неверный пароль. Попробуйте ещё раз."
    return render(request, "exchange/delete_account.html", {"error": error})

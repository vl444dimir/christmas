from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils.crypto import get_random_string


class MemberManager(BaseUserManager):
    def create_user(self, email, password=None, **fields):
        if not email:
            raise ValueError("Укажите почту")
        user = self.model(email=email.strip().lower(), **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **fields):
        fields.update(is_staff=True, is_superuser=True)
        return self.create_user(email, password, **fields)

    def get_by_natural_key(self, username):
        return self.get(email=username.strip().lower())


class Member(AbstractUser):
    username = None
    email = models.EmailField("Электронная почта", unique=True)
    first_name = models.CharField("Имя", max_length=80)
    avatar = models.CharField("Аватар", max_length=8, choices=[
        ("fir", "Ёлка"), ("fox", "Лиса"), ("deer", "Олень"),
    ], default="fir")
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name"]
    objects = MemberManager()


class GiftGroup(models.Model):
    name = models.CharField("Название", max_length=100)
    budget = models.DecimalField("Бюджет подарка, ₸", max_digits=10, decimal_places=2)
    draw_date = models.DateField("Дата жеребьёвки")
    gift_date = models.DateField("Дата вручения")
    organizer = models.ForeignKey(Member, on_delete=models.PROTECT, related_name="organized_groups")
    members = models.ManyToManyField(Member, related_name="gift_groups")
    drawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(budget__gt=0), name="positive_gift_budget"),
            models.CheckConstraint(
                condition=models.Q(gift_date__gte=models.F("draw_date")), name="ordered_gift_dates"
            ),
        ]


def invitation_code():
    return get_random_string(10, allowed_chars="23456789ABCDEFGHJKLMNPQRSTUVWXYZ")


class Invitation(models.Model):
    group = models.OneToOneField(GiftGroup, on_delete=models.CASCADE, related_name="invitation")
    code = models.CharField(max_length=10, unique=True, default=invitation_code)


class Wish(models.Model):
    group = models.ForeignKey(GiftGroup, on_delete=models.CASCADE)
    member = models.ForeignKey(Member, on_delete=models.CASCADE)
    title = models.CharField("Название желания", max_length=140)
    comment = models.CharField("Детали или размер", max_length=500, blank=True)
    link = models.URLField("Ссылка на подарок", blank=True)


class Preference(models.Model):
    group = models.ForeignKey(GiftGroup, on_delete=models.CASCADE)
    member = models.ForeignKey(Member, on_delete=models.CASCADE)
    avoid = models.CharField("Что не дарить", max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["group", "member"], name="one_preference_per_member")]


class Exclusion(models.Model):
    group = models.ForeignKey(GiftGroup, on_delete=models.CASCADE, related_name="exclusions")
    first = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="+")
    second = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "first", "second"], name="unique_excluded_pair"),
            models.CheckConstraint(condition=models.Q(first__lt=models.F("second")), name="ordered_excluded_pair"),
        ]


class Assignment(models.Model):
    group = models.ForeignKey(GiftGroup, on_delete=models.CASCADE, related_name="assignments")
    giver = models.ForeignKey(Member, null=True, on_delete=models.SET_NULL, related_name="+")
    recipient = models.ForeignKey(Member, null=True, on_delete=models.SET_NULL, related_name="+")
    bought = models.BooleanField(default=False)
    received = models.BooleanField(default=False)
    revealed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "giver"], name="one_recipient_per_giver"),
            models.UniqueConstraint(fields=["group", "recipient"], name="one_giver_per_recipient"),
            models.CheckConstraint(condition=~models.Q(giver=models.F("recipient")), name="no_self_gift"),
        ]


class ChatMessage(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="messages")
    from_giver = models.BooleanField()
    body = models.CharField("Сообщение", max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)


class PushSubscription(models.Model):
    member = models.ForeignKey(Member, on_delete=models.CASCADE)
    endpoint = models.URLField(max_length=2048, unique=True)
    p256dh = models.CharField(max_length=90)
    auth = models.CharField(max_length=24)


class Notification(models.Model):
    member = models.ForeignKey(Member, on_delete=models.CASCADE)
    group = models.ForeignKey(GiftGroup, on_delete=models.CASCADE)
    assignment = models.ForeignKey(Assignment, null=True, on_delete=models.CASCADE)
    subscription = models.ForeignKey(PushSubscription, null=True, on_delete=models.CASCADE)
    event = models.CharField(max_length=16)
    event_key = models.CharField(max_length=140, unique=True)
    available_at = models.DateTimeField()
    sent_at = models.DateTimeField(null=True)
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["available_at"], condition=models.Q(sent_at=None), name="unsent_notifications")]

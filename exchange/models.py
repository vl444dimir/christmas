from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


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
        ("fir", "🌲 Ёлка"), ("fox", "🦊 Лиса"), ("deer", "🦌 Олень"),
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

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(budget__gt=0), name="positive_gift_budget"),
            models.CheckConstraint(
                condition=models.Q(gift_date__gte=models.F("draw_date")), name="ordered_gift_dates"
            ),
        ]

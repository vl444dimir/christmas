from django.test import TestCase

from .models import GiftGroup, Member


class FirstExchangeTests(TestCase):
    def setUp(self):
        self.signup = {
            "first_name": "Вера", "email": "Vera@example.test", "avatar": "fox",
            "password1": "Winter gifts 4359!", "password2": "Winter gifts 4359!",
        }
        self.group = {
            "name": "Коллеги", "budget": "5000", "draw_date": "2027-01-10", "gift_date": "2027-01-18"
        }

    def test_new_organizer_can_return_to_their_group(self):
        self.assertContains(self.client.get("/"), "Тайный Санта")
        self.assertRedirects(self.client.post("/signup/", self.signup), "/")
        response = self.client.post("/groups/new/", self.group, follow=True)
        self.assertContains(response, "Коллеги")
        group = GiftGroup.objects.get()
        self.assertEqual(list(group.members.all()), [group.organizer])
        self.assertTrue(group.organizer.check_password(self.signup["password1"]))
        self.client.post("/logout/")
        response = self.client.post("/login/", {
            "username": "VERA@example.test", "password": self.signup["password1"],
        }, follow=True)
        self.assertContains(response, "Коллеги")

    def test_bad_dates_show_an_error_without_creating_a_group(self):
        user = Member.objects.create_user("vera@example.test", self.signup["password1"])
        self.client.force_login(user)
        response = self.client.post("/groups/new/", {**self.group, "gift_date": "2027-01-09"})
        self.assertContains(response, "Вручение должно быть")
        self.assertFalse(GiftGroup.objects.exists())

    def test_group_list_is_personal(self):
        owner = Member.objects.create_user("a@example.test")
        other = Member.objects.create_user("b@example.test")
        self.client.force_login(owner)
        self.client.post("/groups/new/", self.group)
        self.assertTrue(GiftGroup.objects.filter(name="Коллеги").exists())
        self.client.force_login(other)
        self.assertNotContains(self.client.get("/"), "Коллеги")

    def test_email_registration_is_case_insensitive(self):
        self.client.post("/signup/", self.signup)
        self.client.post("/logout/")
        response = self.client.post("/signup/", {**self.signup, "email": "VERA@example.test"})
        self.assertContains(response, "Эта почта уже зарегистрирована")
        self.assertEqual(Member.objects.count(), 1)

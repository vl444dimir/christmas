from datetime import date
from itertools import combinations, permutations

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .models import GiftGroup, Member
from .draw import match_recipients


class MatchingTests(SimpleTestCase):
    def test_every_set_of_exclusions_for_four_people(self):
        people = range(4)
        possible_pairs = list(combinations(people, 2))
        for n in range(len(possible_pairs) + 1):
            for blocked in combinations(possible_pairs, n):
                def allowed(a, b):
                    return a != b and tuple(sorted((a, b))) not in blocked
                possible = any(all(allowed(a, b) for a, b in zip(people, order)) for order in permutations(people))
                if possible:
                    result = match_recipients(people, blocked)
                    self.assertEqual(set(result.values()), set(people))
                    self.assertTrue(all(allowed(a, b) for a, b in result.items()))
                else:
                    with self.assertRaises(ValueError):
                        match_recipients(people, blocked)


class ExchangeFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.people = [
            Member.objects.create_user(f"{name}@example.test", first_name=name)
            for name in ("Anna", "Boris", "Vera", "Gleb")
        ]
        cls.owner = cls.people[0]
        cls.group = GiftGroup.objects.create(
            name="Новый год", budget=5000, draw_date=date(2026, 12, 18),
            gift_date=date(2026, 12, 26), organizer=cls.owner,
        )
        cls.group.members.add(cls.owner)

    def url(self, name, *args):
        return reverse(name, args=[self.group.pk, *args])

    def test_existing_group_invite_survives_login_and_repeat_join(self):
        self.client.force_login(self.owner)
        page = self.client.get(self.url("group"))
        invitation = page.context["invite"]
        url = reverse("invite", args=[invitation.code])
        self.client.logout()
        self.assertRedirects(self.client.get(url), reverse("login") + "?next=" + url)
        self.client.force_login(self.people[1])
        self.assertEqual(self.client.get(self.url("group")).status_code, 404)
        self.client.get(url)
        self.assertEqual(self.group.members.count(), 1)
        for _ in range(2):
            self.assertRedirects(self.client.post(url), self.url("group"))
        self.assertEqual(self.group.members.count(), 2)

    def test_exclusions_draw_is_private_and_cannot_be_repeated(self):
        self.group.members.add(*self.people[1:])
        self.client.force_login(self.owner)
        self.client.post(self.url("exclude"), {"first": self.owner.pk, "second": self.people[1].pk})
        self.client.post(self.url("draw"))
        pairs = dict(self.group.assignments.values_list("giver_id", "recipient_id"))
        self.assertEqual(set(pairs), {p.pk for p in self.people})
        self.assertEqual(set(pairs.values()), set(pairs))
        self.assertTrue(all(a != b for a, b in pairs.items()))
        self.assertNotEqual(pairs[self.owner.pk], self.people[1].pk)
        self.assertNotEqual(pairs[self.people[1].pk], self.owner.pk)
        self.client.post(self.url("draw"))
        self.assertEqual(pairs, dict(self.group.assignments.values_list("giver_id", "recipient_id")))
        self.client.force_login(self.people[1])
        self.assertEqual(self.client.post(self.url("draw")).status_code, 403)
        self.assertNotContains(self.client.get(self.url("group")), "Прогресс группы")

    def test_impossible_draw_can_be_corrected(self):
        self.group.members.add(*self.people[1:3])
        self.client.force_login(self.owner)
        self.client.post(self.url("exclude"), {"first": self.owner.pk, "second": self.people[1].pk})
        response = self.client.post(self.url("draw"), follow=True)
        self.assertContains(response, "Невозможно распределить")
        self.assertEqual(self.group.assignments.count(), 0)
        self.client.post(self.url("remove-exclusion", self.group.exclusions.get().pk))
        self.client.post(self.url("draw"))
        self.assertEqual(self.group.assignments.count(), 3)

    def test_late_invitation_does_not_change_completed_draw(self):
        self.group.members.add(self.people[1])
        self.client.force_login(self.owner)
        code = self.client.get(self.url("group")).context["invite"].code
        self.client.post(self.url("draw"))
        self.client.force_login(self.people[2])
        page = self.client.post(reverse("invite", args=[code]))
        self.assertContains(page, "Набор в этот обмен закрыт")
        self.assertEqual(self.group.members.count(), 2)
        self.assertEqual(self.group.assignments.count(), 2)

    def test_wishes_chat_and_status_are_scoped_to_own_exchange(self):
        self.group.members.add(*self.people[1:3])
        self.client.force_login(self.owner)
        self.client.post(self.url("draw"))
        pair = self.group.assignments.get(giver=self.owner)
        self.client.force_login(pair.recipient)
        self.client.post(self.url("wishes"), {"title": "Термос", "comment": "500 мл", "link": ""})
        self.client.post(self.url("preferences"), {"avoid": "Сладкое"})
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.url("group")), "Термос")
        self.assertContains(self.client.get(self.url("group")), "Сладкое")
        self.client.post(self.url("chat", "giving"), {"body": "Какой цвет?"})
        self.client.post(self.url("gift-status", "bought"))
        self.client.force_login(pair.recipient)
        page = self.client.get(self.url("chat", "receiving"))
        self.assertContains(page, "Какой цвет?")
        self.assertNotContains(page, self.owner.first_name)
        self.client.post(self.url("chat", "receiving"), {"body": "Зелёный"})
        self.client.post(self.url("gift-status", "received"))
        pair.refresh_from_db()
        self.assertTrue(pair.bought and pair.received)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.url("chat", "giving")), "Зелёный")
        self.client.force_login(self.people[3])
        self.assertEqual(self.client.post(self.url("chat", "giving"), {"body": "X"}).status_code, 404)
        self.assertEqual(self.client.post(self.url("gift-status", "received")).status_code, 404)

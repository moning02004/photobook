from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from apps.groups.models import Group, Membership


class GroupTests(APITestCase):
    def setUp(self):
        self.mom = User.objects.create_user("mom", password="pw-123456!")
        self.dad = User.objects.create_user("dad", password="pw-123456!")
        self.stranger = User.objects.create_user("x", password="pw-123456!")

    def test_create_join_and_last_used(self):
        self.client.force_authenticate(self.mom)
        g = self.client.post("/api/groups", {"name": "우리집"}, format="json").json()
        self.assertEqual(g["role"], "owner")
        self.assertIn("invite_code", g)

        self.client.force_authenticate(self.dad)
        self.assertEqual(self.client.get("/api/groups").json(), [])
        r = self.client.post("/api/groups/join", {"code": g["invite_code"].lower()}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertNotIn("invite_code", r.json())  # 멤버에게는 코드를 안 준다

        other = self.client.post("/api/groups", {"name": "친구들"}, format="json").json()
        self.client.post(f"/api/groups/{g['id']}/use")
        groups = self.client.get("/api/groups").json()
        self.assertEqual([x["id"] for x in groups], [g["id"], other["id"]])  # 마지막에 쓴 그룹이 먼저

    def test_owner_adds_member_by_username_and_stranger_cannot_see(self):
        g = Group.objects.create(name="우리집")
        Membership.objects.create(group=g, user=self.mom, role="owner")
        self.client.force_authenticate(self.mom)
        r = self.client.post(f"/api/groups/{g.id}/members", {"username": "DAD"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(self.client.get(f"/api/groups/{g.id}/members").json()), 2)

        self.client.force_authenticate(self.dad)
        self.assertEqual(self.client.post(f"/api/groups/{g.id}/members", {"username": "x"}).status_code, 403)

        self.client.force_authenticate(self.stranger)
        self.assertEqual(self.client.get(f"/api/groups/{g.id}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/groups/{g.id}/records").status_code, 404)

    def test_last_owner_must_hand_over_before_leaving(self):
        g = Group.objects.create(name="우리집")
        Membership.objects.create(group=g, user=self.mom, role="owner")
        Membership.objects.create(group=g, user=self.dad)
        self.client.force_authenticate(self.mom)
        self.assertEqual(self.client.delete(f"/api/groups/{g.id}/members/{self.mom.id}").status_code, 400)
        self.client.patch(f"/api/groups/{g.id}/members/{self.dad.id}", {"role": "owner"}, format="json")
        self.assertEqual(self.client.delete(f"/api/groups/{g.id}/members/{self.mom.id}").status_code, 204)
        self.assertTrue(Group.objects.filter(id=g.id).exists())

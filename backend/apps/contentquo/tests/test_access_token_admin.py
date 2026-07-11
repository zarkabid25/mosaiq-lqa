"""
Tests for the ContentQuo Access Token admin ViewSet
(actions: list / create / partial_update / destroy).

The ViewSet lives in apps.contentquo (it's a ContentQuo concern) but issues
the shared ApiKey credentials owned by apps.mqm_audible_apis.

Run: ./Virtualenv/bin/python manage.py test apps.contentquo.tests.test_access_token_admin
"""
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.mqm_audible_apis.models import ApiKey, Scopes

User = get_user_model()

LIST_URL = "/api/contentquo/access-tokens/"


class AccessTokenAdminTests(APITestCase):
    def _user(self, email, role):
        return User.objects.create(
            email=email, first_name="T", last_name="U", role=role, is_active=True
        )

    def setUp(self):
        self.admin = self._user("cq-admin@aurix.local", "admin")
        self.linguist = self._user("cq-ling@aurix.local", "linguist")

    def test_non_admin_forbidden(self):
        self.client.force_authenticate(self.linguist)
        self.assertEqual(self.client.get(LIST_URL).status_code, 403)
        self.assertEqual(
            self.client.post(LIST_URL, {"name": "x"}, format="json").status_code, 403
        )

    def test_unauthenticated_rejected(self):
        self.assertIn(self.client.get(LIST_URL).status_code, (401, 403))

    def test_create_returns_key_and_secret_once(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.post(
            LIST_URL, {"name": "ContentQuo Prod", "description": "Skyscanner key"}, format="json"
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertTrue(resp.data["key"])
        self.assertTrue(resp.data["secret"])
        self.assertEqual(resp.data["name"], "ContentQuo Prod")
        self.assertEqual(resp.data["description"], "Skyscanner key")
        self.assertTrue(resp.data["isActive"])
        self.assertIsInstance(resp.data["id"], str)

        key = ApiKey.objects.get(id=int(resp.data["id"]))
        self.assertIn(Scopes.CONTENTQUO_READ, key.scopes)
        self.assertIn(Scopes.CONTENTQUO_WRITE, key.scopes)
        self.assertTrue(key.is_wildcard)

    def test_create_requires_name(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.post(LIST_URL, {"description": "no name"}, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "INVALID_REQUEST_BODY")

    def test_list_excludes_secret_and_shows_created_token(self):
        self.client.force_authenticate(self.admin)
        created = self.client.post(LIST_URL, {"name": "CQ A"}, format="json").data
        resp = self.client.get(LIST_URL)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(created["id"], [t["id"] for t in resp.data])
        self.assertTrue(all("secret" not in t and "key" not in t for t in resp.data))

    def test_toggle_active_then_revoke(self):
        self.client.force_authenticate(self.admin)
        tid = self.client.post(LIST_URL, {"name": "CQ B"}, format="json").data["id"]

        r = self.client.patch(f"{LIST_URL}{tid}/", {"isActive": False}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["isActive"])
        self.assertIn(tid, [t["id"] for t in self.client.get(LIST_URL).data])

        r = self.client.patch(f"{LIST_URL}{tid}/", {"name": "CQ B renamed"}, format="json")
        self.assertEqual(r.data["name"], "CQ B renamed")

        r = self.client.delete(f"{LIST_URL}{tid}/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["success"])
        self.assertNotIn(tid, [t["id"] for t in self.client.get(LIST_URL).data])
        self.assertIsNotNone(ApiKey.objects.get(id=int(tid)).revoked_at)

"""End-to-end tests for the Taxonomy API.

Coverage philosophy: at least one happy path and one error path per
endpoint, plus the cross-cutting permission invariant (CustomerUser
cannot reach another tenant's taxonomy) and the seeding invariants
(auto-seed on Client.create, idempotency, reset).
"""
from __future__ import annotations

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.clients.models import Client, CustomerUser
from apps.taxonomy.models import TaxonomyCategory, TaxonomySubcategory
from apps.taxonomy.services.seeding_service import (
    DEFAULT_TAXONOMY,
    TaxonomySeedingService,
)
from apps.users.models import CustomUser


DEFAULT_CATEGORY_COUNT = len(DEFAULT_TAXONOMY)
DEFAULT_SUBCATEGORY_COUNT = sum(len(subs) for _, subs in DEFAULT_TAXONOMY)


def _envelope_data(response):
    """Project responses are wrapped in a StandardResponse envelope; extract data."""
    body = response.json()
    return body.get("data", body)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


class _ClientFixture:
    @classmethod
    def make(cls, test_case):
        test_case.staff_user = CustomUser.objects.create_user(
            email="staff@example.com",
            display_name="Staff",
            role="admin",
            status="active",
            is_active=True,
        )
        test_case.client_a = Client.objects.create(name="Acme A")
        test_case.client_b = Client.objects.create(name="Acme B")
        test_case.customer_user_a = CustomerUser.objects.create_user(
            email="user-a@example.com",
            client=test_case.client_a,
            full_name="User A",
        )
        test_case.api = APIClient()


# ---------------------------------------------------------------------------
# Seeding service + signal
# ---------------------------------------------------------------------------


class SeedingServiceTests(TestCase):
    def test_seed_on_client_create_via_signal(self):
        new_client = Client.objects.create(name="Brand new")
        categories = TaxonomyCategory.objects.filter(client=new_client)
        self.assertEqual(categories.count(), DEFAULT_CATEGORY_COUNT)
        self.assertTrue(all(c.origin == "system" for c in categories))
        subs = TaxonomySubcategory.objects.filter(category__client=new_client)
        self.assertEqual(subs.count(), DEFAULT_SUBCATEGORY_COUNT)

    def test_seed_is_idempotent(self):
        client = Client.objects.create(name="Idempotent")
        first = TaxonomySeedingService.seed_for_client(client)
        second = TaxonomySeedingService.seed_for_client(client)
        # First call ran via signal; service finds existing rows → 0.
        # Both calls into the service should return 0 (signal already seeded).
        self.assertEqual(first, 0)
        self.assertEqual(second, 0)
        self.assertEqual(
            TaxonomyCategory.objects.filter(client=client).count(),
            DEFAULT_CATEGORY_COUNT,
        )

    def test_save_on_existing_client_does_not_reseed(self):
        client = Client.objects.create(name="Update me")
        baseline = TaxonomyCategory.objects.filter(client=client).count()
        client.name = "Updated"
        client.save()
        self.assertEqual(
            TaxonomyCategory.objects.filter(client=client).count(),
            baseline,
        )

    def test_reset_wipes_custom_and_restores_defaults(self):
        client = Client.objects.create(name="Reset target")
        # Pollute with a custom category + system rename.
        TaxonomyCategory.objects.create(
            client=client, name="My custom", origin="custom"
        )
        TaxonomyCategory.objects.filter(
            client=client, origin="system"
        ).update(name="Renamed system")

        TaxonomySeedingService.reset_for_client(client)

        cats = TaxonomyCategory.objects.filter(client=client)
        self.assertEqual(cats.count(), DEFAULT_CATEGORY_COUNT)
        self.assertTrue(all(c.origin == "system" for c in cats))
        # The renamed system row was wiped.
        self.assertFalse(cats.filter(name="Renamed system").exists())
        # The custom row was wiped.
        self.assertFalse(cats.filter(origin="custom").exists())


# ---------------------------------------------------------------------------
# Permission invariant
# ---------------------------------------------------------------------------


class PermissionTests(TestCase):
    def setUp(self):
        _ClientFixture.make(self)

    def test_unauthenticated_is_denied(self):
        resp = self.api.get(
            f"/api/clients/{self.client_a.id}/taxonomy/categories/"
        )
        self.assertIn(
            resp.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        )

    def test_customer_user_cannot_access_other_client(self):
        self.api.force_authenticate(user=self.customer_user_a)
        resp = self.api.get(
            f"/api/clients/{self.client_b.id}/taxonomy/categories/"
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_customer_user_can_access_own_client(self):
        self.api.force_authenticate(user=self.customer_user_a)
        resp = self.api.get(
            f"/api/clients/{self.client_a.id}/taxonomy/categories/"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_staff_can_access_any_client(self):
        self.api.force_authenticate(user=self.staff_user)
        resp = self.api.get(
            f"/api/clients/{self.client_b.id}/taxonomy/categories/"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# GET /categories/
# ---------------------------------------------------------------------------


class ListCategoriesTests(TestCase):
    def setUp(self):
        _ClientFixture.make(self)
        self.api.force_authenticate(user=self.staff_user)

    def test_list_returns_seeded_defaults_with_nested_subcategories(self):
        resp = self.api.get(
            f"/api/clients/{self.client_a.id}/taxonomy/categories/"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = _envelope_data(resp)
        self.assertEqual(len(data), DEFAULT_CATEGORY_COUNT)
        names = {item["name"] for item in data}
        self.assertSetEqual(
            names, {cat for cat, _ in DEFAULT_TAXONOMY}
        )
        for item in data:
            self.assertEqual(item["origin"], "system")
            self.assertIn("subcategories", item)
            for sub in item["subcategories"]:
                self.assertEqual(sub["origin"], "system")

    def test_unknown_client_returns_404(self):
        resp = self.api.get("/api/clients/999999/taxonomy/categories/")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# POST /categories/
# ---------------------------------------------------------------------------


class CreateCategoryTests(TestCase):
    def setUp(self):
        _ClientFixture.make(self)
        self.api.force_authenticate(user=self.staff_user)
        self.url = f"/api/clients/{self.client_a.id}/taxonomy/categories/"

    def test_create_with_subcategories(self):
        resp = self.api.post(
            self.url,
            data={
                "name": "Regulatory",
                "subcategories": ["Off-label claim", "Disclaimer missing"],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        data = _envelope_data(resp)
        self.assertEqual(data["name"], "Regulatory")
        self.assertEqual(data["origin"], "custom")
        sub_names = {s["name"] for s in data["subcategories"]}
        self.assertSetEqual(sub_names, {"Off-label claim", "Disclaimer missing"})
        self.assertTrue(all(s["origin"] == "custom" for s in data["subcategories"]))

    def test_create_without_subcategories(self):
        resp = self.api.post(
            self.url, data={"name": "Empty"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        data = _envelope_data(resp)
        self.assertEqual(data["subcategories"], [])

    def test_empty_name_rejected(self):
        resp = self.api.post(
            self.url, data={"name": "   "}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_empty_subcategory_name_rejected(self):
        resp = self.api.post(
            self.url,
            data={"name": "X", "subcategories": ["good", "   "]},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# PATCH / DELETE category
# ---------------------------------------------------------------------------


class CategoryDetailTests(TestCase):
    def setUp(self):
        _ClientFixture.make(self)
        self.api.force_authenticate(user=self.staff_user)
        self.system_cat = TaxonomyCategory.objects.filter(
            client=self.client_a, origin="system"
        ).first()
        self.url = (
            f"/api/clients/{self.client_a.id}/taxonomy/categories/{self.system_cat.id}/"
        )

    def test_rename_preserves_origin(self):
        resp = self.api.patch(
            self.url, data={"name": "Renamed"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = _envelope_data(resp)
        self.assertEqual(data["name"], "Renamed")
        self.assertEqual(data["origin"], "system")
        self.assertIn("subcategories", data)

    def test_delete_cascades_subcategories(self):
        cat_id = self.system_cat.id
        before = TaxonomySubcategory.objects.filter(category_id=cat_id).count()
        self.assertGreater(before, 0)

        resp = self.api.delete(self.url)
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

        self.assertFalse(
            TaxonomyCategory.objects.filter(id=cat_id).exists()
        )
        self.assertEqual(
            TaxonomySubcategory.objects.filter(category_id=cat_id).count(), 0
        )

    def test_cross_client_category_returns_404(self):
        other_url = (
            f"/api/clients/{self.client_b.id}/taxonomy/categories/{self.system_cat.id}/"
        )
        resp = self.api.patch(other_url, data={"name": "Hack"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# POST / PATCH / DELETE subcategory
# ---------------------------------------------------------------------------


class SubcategoryTests(TestCase):
    def setUp(self):
        _ClientFixture.make(self)
        self.api.force_authenticate(user=self.staff_user)
        self.category = TaxonomyCategory.objects.filter(
            client=self.client_a, origin="system"
        ).first()
        self.list_url = (
            f"/api/clients/{self.client_a.id}/taxonomy/categories/"
            f"{self.category.id}/subcategories/"
        )

    def test_create_subcategory(self):
        resp = self.api.post(
            self.list_url, data={"name": "Numeric mismatch"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        data = _envelope_data(resp)
        self.assertEqual(data["name"], "Numeric mismatch")
        self.assertEqual(data["origin"], "custom")

    def test_create_empty_name_rejected(self):
        resp = self.api.post(self.list_url, data={"name": ""}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_rename_subcategory(self):
        sub = self.category.subcategories.first()
        url = f"{self.list_url}{sub.id}/"
        resp = self.api.patch(url, data={"name": "Critical omission"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = _envelope_data(resp)
        self.assertEqual(data["name"], "Critical omission")
        self.assertEqual(data["origin"], "system")  # unchanged

    def test_delete_subcategory(self):
        sub = self.category.subcategories.first()
        url = f"{self.list_url}{sub.id}/"
        resp = self.api.delete(url)
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(TaxonomySubcategory.objects.filter(id=sub.id).exists())

    def test_cross_category_subcategory_returns_404(self):
        other_category = TaxonomyCategory.objects.filter(
            client=self.client_a, origin="system"
        ).exclude(id=self.category.id).first()
        foreign_sub = self.category.subcategories.first()
        url = (
            f"/api/clients/{self.client_a.id}/taxonomy/categories/"
            f"{other_category.id}/subcategories/{foreign_sub.id}/"
        )
        resp = self.api.patch(url, data={"name": "x"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# POST /reset/
# ---------------------------------------------------------------------------


class ResetTests(TestCase):
    def setUp(self):
        _ClientFixture.make(self)
        self.api.force_authenticate(user=self.staff_user)
        self.url = f"/api/clients/{self.client_a.id}/taxonomy/reset/"

    def test_reset_wipes_custom_and_restores_system(self):
        TaxonomyCategory.objects.create(
            client=self.client_a, name="Custom thing", origin="custom"
        )
        # Mutate a system row so we can detect the reset.
        sys_cat = TaxonomyCategory.objects.filter(
            client=self.client_a, origin="system"
        ).first()
        sys_cat.name = "Mutated"
        sys_cat.save()

        resp = self.api.post(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = _envelope_data(resp)
        self.assertEqual(len(data), DEFAULT_CATEGORY_COUNT)
        names = {item["name"] for item in data}
        self.assertSetEqual(names, {cat for cat, _ in DEFAULT_TAXONOMY})
        self.assertFalse(
            TaxonomyCategory.objects.filter(
                client=self.client_a, origin="custom"
            ).exists()
        )

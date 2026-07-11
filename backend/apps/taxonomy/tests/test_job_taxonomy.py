"""End-to-end tests for the vendor-facing job taxonomy endpoint.

``GET /api/jobs/<job_id>/taxonomy/?role=<role>``

Covers assigned-linguist authorization (per role + the ``reviewer2`` →
``reviewer`` mapping), the internal-staff bypass, the 403 / 404 / 405 edges,
the orphaned-client fallback, and that the payload is byte-identical to the
client list endpoint so the frontend can share types.

Auth is mirrored from ``SegmentsIndexAPIView`` (``LQAAuthenticatedPermission``
+ ``JobRolePermission`` keyed off ``?role=``). Note: the shared
``JobRolePermission`` only reliably bypasses ``admin`` / ``is_staff`` /
``is_superuser`` — a bare ``project_manager`` is NOT auto-allowed — so these
tests deliberately don't assert PM access.
"""
from __future__ import annotations

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework import status
from rest_framework.test import APIClient

from apps.clients.models import Client, ClientProfile
from apps.jobs.models import Job
from apps.projects.models import Project
from apps.taxonomy.models import TaxonomyCategory, TaxonomySubcategory
from apps.taxonomy.services.seeding_service import DEFAULT_TAXONOMY
from apps.users.models import CustomUser


DEFAULT_CATEGORY_COUNT = len(DEFAULT_TAXONOMY)


def _envelope_data(response):
    """Project responses are wrapped in a StandardResponse envelope; extract data."""
    body = response.json()
    return body.get("data", body)


def _linguist(email):
    return CustomUser.objects.create_user(
        email=email,
        display_name=email,
        role="linguist",
        status="active",
        is_active=True,
    )


class _JobTaxonomyFixture:
    """A job whose project → client_profile → client owns a seeded taxonomy."""

    @classmethod
    def make(cls, tc):
        tc.api = APIClient()

        tc.admin = CustomUser.objects.create_user(
            email="admin@example.com",
            display_name="Admin",
            role="admin",
            status="active",
            is_active=True,
        )
        tc.staff_user = CustomUser.objects.create_user(
            email="staff@example.com",
            display_name="Staff",
            role="linguist",  # role is irrelevant; is_staff drives the bypass
            status="active",
            is_active=True,
            is_staff=True,
        )
        tc.translator = _linguist("translator@example.com")
        tc.reviewer = _linguist("reviewer@example.com")
        tc.arbitrator = _linguist("arbitrator@example.com")
        tc.outsider = _linguist("outsider@example.com")

        # Client.create auto-seeds the system taxonomy via post_save signal.
        tc.client_org = Client.objects.create(name="Acme Taxonomy")
        tc.profile = ClientProfile.objects.create(
            user=tc.admin, client=tc.client_org
        )
        tc.project = Project.objects.create(
            project_name="Acme Project", client=tc.profile
        )
        tc.job = Job.objects.create(
            name="acme-job-1",
            project=tc.project,
            translator=tc.translator,
            reviewer=tc.reviewer,
            arbitrator=tc.arbitrator,
        )
        tc.url = f"/api/jobs/{tc.job.id}/taxonomy/"


# ---------------------------------------------------------------------------
# Authorization
# ---------------------------------------------------------------------------


class JobTaxonomyAuthTests(TestCase):
    def setUp(self):
        _JobTaxonomyFixture.make(self)

    def test_assigned_translator_can_read(self):
        self.api.force_authenticate(user=self.translator)
        resp = self.api.get(self.url, {"role": "translator"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_assigned_reviewer_can_read(self):
        self.api.force_authenticate(user=self.reviewer)
        resp = self.api.get(self.url, {"role": "reviewer"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_reviewer2_role_maps_to_reviewer_field(self):
        # reviewer2 shares the reviewer FK; the job's reviewer passes with role=reviewer2.
        self.api.force_authenticate(user=self.reviewer)
        resp = self.api.get(self.url, {"role": "reviewer2"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_assigned_arbitrator_can_read(self):
        self.api.force_authenticate(user=self.arbitrator)
        resp = self.api.get(self.url, {"role": "arbitrator"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_admin_can_read_when_unassigned(self):
        self.api.force_authenticate(user=self.admin)
        resp = self.api.get(self.url, {"role": "translator"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_is_staff_user_can_read_when_unassigned(self):
        self.api.force_authenticate(user=self.staff_user)
        resp = self.api.get(self.url, {"role": "reviewer"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_unassigned_linguist_is_forbidden(self):
        self.api.force_authenticate(user=self.outsider)
        resp = self.api.get(self.url, {"role": "translator"})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_role_is_actually_checked(self):
        # The translator is NOT the reviewer; asking as reviewer must 403.
        self.api.force_authenticate(user=self.translator)
        resp = self.api.get(self.url, {"role": "reviewer"})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_unauthenticated_is_denied(self):
        resp = self.api.get(self.url, {"role": "translator"})
        self.assertIn(
            resp.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


# ---------------------------------------------------------------------------
# Response shape + freshness
# ---------------------------------------------------------------------------


class JobTaxonomyResponseTests(TestCase):
    def setUp(self):
        _JobTaxonomyFixture.make(self)
        self.api.force_authenticate(user=self.admin)

    def test_returns_seeded_taxonomy_with_nested_subcategories(self):
        resp = self.api.get(self.url, {"role": "translator"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = _envelope_data(resp)
        self.assertEqual(len(data), DEFAULT_CATEGORY_COUNT)
        names = {item["name"] for item in data}
        self.assertSetEqual(names, {cat for cat, _ in DEFAULT_TAXONOMY})
        for item in data:
            self.assertIn("subcategories", item)
            self.assertEqual(item["origin"], "system")

    def test_shape_is_identical_to_client_list_endpoint(self):
        # The vendor endpoint must return the same data the client list
        # endpoint does, so the FE can share taxonomyService types.
        vendor = self.api.get(self.url, {"role": "translator"})
        client = self.api.get(
            f"/api/clients/{self.client_org.id}/taxonomy/categories/"
        )
        self.assertEqual(vendor.status_code, status.HTTP_200_OK)
        self.assertEqual(client.status_code, status.HTTP_200_OK)
        self.assertEqual(_envelope_data(vendor), _envelope_data(client))

    def test_system_rows_precede_custom_rows(self):
        TaxonomyCategory.objects.create(
            client=self.client_org, name="Regulatory", origin="custom"
        )
        data = _envelope_data(self.api.get(self.url, {"role": "translator"}))
        origins = [item["origin"] for item in data]
        # No "custom" appears before a "system".
        self.assertEqual(origins, sorted(origins, key=lambda o: o != "system"))
        self.assertEqual(origins[-1], "custom")

    def test_pm_rename_is_reflected_without_caching(self):
        cat = TaxonomyCategory.objects.filter(
            client=self.client_org, origin="system"
        ).first()
        cat.name = "Renamed Accuracy"
        cat.save()
        data = _envelope_data(self.api.get(self.url, {"role": "translator"}))
        renamed = next(item for item in data if item["id"] == cat.id)
        self.assertEqual(renamed["name"], "Renamed Accuracy")
        self.assertEqual(renamed["origin"], "system")  # rename never flips origin

    def test_deleted_category_disappears(self):
        cat = TaxonomyCategory.objects.filter(
            client=self.client_org, origin="system"
        ).first()
        cat_id = cat.id
        cat.delete()
        data = _envelope_data(self.api.get(self.url, {"role": "translator"}))
        self.assertNotIn(cat_id, {item["id"] for item in data})

    def test_query_count_does_not_scale_with_taxonomy_size(self):
        # N+1 guard: adding categories + subcategories must not add queries.
        # Warm up once so any first-hit caching (content types, etc.) can't
        # skew the comparison — we want to measure only data-dependent queries.
        self.api.get(self.url, {"role": "translator"})
        with CaptureQueriesContext(connection) as small:
            self.api.get(self.url, {"role": "translator"})
        for i in range(5):
            extra = TaxonomyCategory.objects.create(
                client=self.client_org, name=f"Extra {i}", origin="custom"
            )
            TaxonomySubcategory.objects.create(
                category=extra, name=f"Sub {i}", origin="custom"
            )
        with CaptureQueriesContext(connection) as big:
            self.api.get(self.url, {"role": "translator"})
        self.assertEqual(
            len(small.captured_queries),
            len(big.captured_queries),
            "query count must not grow with taxonomy size (N+1)",
        )


# ---------------------------------------------------------------------------
# Edges: 404 / 405
# ---------------------------------------------------------------------------


class JobTaxonomyEdgeTests(TestCase):
    def setUp(self):
        _JobTaxonomyFixture.make(self)
        self.api.force_authenticate(user=self.admin)

    def test_unknown_job_returns_404(self):
        resp = self.api.get("/api/jobs/999999/taxonomy/", {"role": "translator"})
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_job_without_project_returns_404(self):
        orphan = Job.objects.create(name="orphan-no-project", project=None)
        resp = self.api.get(
            f"/api/jobs/{orphan.id}/taxonomy/", {"role": "translator"}
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_job_with_project_but_no_client_returns_404(self):
        project = Project.objects.create(project_name="No client", client=None)
        job = Job.objects.create(name="no-client-job", project=project)
        resp = self.api.get(
            f"/api/jobs/{job.id}/taxonomy/", {"role": "translator"}
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_write_methods_are_not_allowed(self):
        for method in ("post", "patch", "delete"):
            resp = getattr(self.api, method)(f"{self.url}?role=translator")
            self.assertEqual(
                resp.status_code,
                status.HTTP_405_METHOD_NOT_ALLOWED,
                msg=f"{method.upper()} should return 405",
            )

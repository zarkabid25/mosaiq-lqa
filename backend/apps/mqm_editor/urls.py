"""
URL conf for the M-Editor public API.

Mounted at ``/api/m-editor/`` in ``config/urls.py``. All endpoints are
unauthenticated; views opt out of DRF's project-wide auth defaults via
``authentication_classes = []``.

See ``documents/mqm-editor/DESIGN-mqm-editor-app-phase-1.md`` §6 for the
endpoint contracts.
"""
from django.urls import path

from apps.mqm_editor.views import (
    MEditorAIProvidersView,
    MEditorDemoFullFlowView,
    MEditorFileDownloadView,
    MEditorFileUploadView,
    MEditorJobCreateView,
    MEditorJobDetailView,
    MEditorQualityFrameworksView,
    MEditorStyleGuidesView,
    MEditorTermBasesView,
    MEditorTestTagTenantView,
)


app_name = "mqm_editor"

urlpatterns = [
    path(
        "file-upload/",
        MEditorFileUploadView.as_view(),
        name="file_upload",
    ),
    path(
        "ai-providers/",
        MEditorAIProvidersView.as_view(),
        name="ai_providers",
    ),
    path(
        "clients/<str:tms_client_id>/quality-frameworks/",
        MEditorQualityFrameworksView.as_view(),
        name="quality_frameworks",
    ),
    path(
        "clients/<str:tms_client_id>/term-bases/",
        MEditorTermBasesView.as_view(),
        name="term_bases",
    ),
    path(
        "clients/<str:tms_client_id>/style-guides/",
        MEditorStyleGuidesView.as_view(),
        name="style_guides",
    ),
    path(
        "jobs/",
        MEditorJobCreateView.as_view(),
        name="create_job",
    ),
    path(
        "jobs/<str:jobId>/",
        MEditorJobDetailView.as_view(),
        name="get_job",
    ),
    path(
        "file-download/<str:fileId>/",
        MEditorFileDownloadView.as_view(),
        name="file_download",
    ),
    # Demo endpoint — exercises every endpoint above end-to-end and
    # returns a JSON trace with copy-pasteable curl examples per step.
    # Intended for external dev verification; pre-provisions a deterministic
    # demo tenant on first call.
    path(
        "_demo/run-full-flow/",
        MEditorDemoFullFlowView.as_view(),
        name="demo_full_flow",
    ),
    # Test utility — given internal Client.id + Project.id, auto-assigns
    # tms_client_id / tms_project_id if missing. Idempotent. Not part of
    # the Argos contract.
    path(
        "_test/tag-tenant/",
        MEditorTestTagTenantView.as_view(),
        name="test_tag_tenant",
    ),
]

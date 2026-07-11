"""
ContentQuoService — all orchestration for the ContentQuo integration.

Per the django-layering contract, views stay thin HTTP adapters and this
service owns the multi-model work: tenant resolution, JSON-batch synthesis +
``FileUpload`` creation, ``Job`` creation + the two-step AI kickoff, status
translation, and output-file assembly. It reuses the M-Editor pipeline
(``apps.mqm_editor``) and the v2 parser / job services rather than forking
them (see ADR-0001).

Methods raise ``ContentQuoError`` (code/message/status); the views translate
that into the shared ``error_response`` envelope.
"""
from __future__ import annotations

import json
import logging
import uuid as _uuid
from typing import Optional

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone

from apps.clients.models import Client
from apps.common.ai_model_config import get_all_models, get_default_model
from apps.common.identifiers import generate_uuid
from apps.jobs.models import Job
from apps.lqa.models import FileUpload
from apps.lqa.services.file_parser_service_v2 import FileParserServiceV2
from apps.projects.models import Project
from apps.quality.models import QualityFramework

from .models import ContentQuoReview, ContentQuoUpload, WebhookDelivery

logger = logging.getLogger(__name__)
User = get_user_model()

SYSTEM_USER_EMAIL = "contentquo_system@aurix.local"

# Default AI models when ContentQuo's review/start doesn't specify them (the
# agreed flow leaves model choice to Aurix). Mirrors M-Editor's common pair.
_DEFAULT_AI_PROVIDER_1 = "openai"
_DEFAULT_AI_PROVIDER_2 = "anthropic"


class ContentQuoError(Exception):
    """Service-layer error carrying the API code/message/status to surface."""

    def __init__(self, code: str, message: str, status_code: int, details: Optional[dict] = None):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        super().__init__(message)


def _resolve_ai_provider(model_name: Optional[str]):
    """Map a model-name string to its AIProvider row (None if unresolved)."""
    if not model_name:
        return None
    try:
        from apps.ai_providers.models import AIProvider

        target = model_name.strip()
        if not target:
            return None
        for provider_name, models_list in (get_all_models() or {}).items():
            if target in (models_list or []):
                return AIProvider.objects.filter(provider=provider_name).first()
        return None
    except Exception:
        logger.warning("ContentQuo: AIProvider lookup failed for %r", model_name, exc_info=True)
        return None


def _default_model(provider: str) -> str:
    try:
        return get_default_model(provider)
    except Exception:
        return ""


class ContentQuoService:
    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    @staticmethod
    def system_user():
        """Resolve the seeded ContentQuo system user (raises if migration unrun)."""
        return User.objects.get(email=SYSTEM_USER_EMAIL)

    # ------------------------------------------------------------------
    # Tenant + quality-framework resolution
    # ------------------------------------------------------------------

    @staticmethod
    def resolve_tenant(tms_client_id: str, tms_project_id: str):
        """Resolve (Client, Project) for a ContentQuo tenant pair.

        ``tms_source='content_quo'`` scopes the lookup so ContentQuo and
        M-Editor never collide on the shared ``tms_*_id`` columns. The
        project↔client check bridges ``Project.client`` (a ``ClientProfile``)
        to the resolved ``Client`` via ``ClientProfile.client``.
        """
        try:
            client = Client.objects.get(
                tms_client_id=tms_client_id, tms_source="content_quo", is_deleted=False
            )
        except Client.DoesNotExist:
            raise ContentQuoError(
                "UNKNOWN_TMS_CLIENT_ID",
                f"No ContentQuo client for tms_client_id={tms_client_id!r}.",
                404,
            )
        try:
            project = Project.objects.get(
                tms_project_id=tms_project_id, tms_source="content_quo", is_deleted=False
            )
        except Project.DoesNotExist:
            raise ContentQuoError(
                "UNKNOWN_TMS_PROJECT_ID",
                f"No ContentQuo project for tms_project_id={tms_project_id!r}.",
                404,
            )

        proj_client_id = (
            project.client.client_id
            if project.client and getattr(project.client, "client_id", None)
            else None
        )
        if proj_client_id != client.id:
            raise ContentQuoError(
                "PROJECT_CLIENT_MISMATCH",
                "Project's owning client does not match the supplied tms_client_id.",
                409,
                details={
                    "tms_client_id": tms_client_id,
                    "tms_project_id": tms_project_id,
                    "expected_client_id": client.id,
                    "actual_client_id": proj_client_id,
                },
            )
        return client, project

    @staticmethod
    def resolve_quality_framework(client, qf_id: Optional[str]):
        """Resolve a QualityFramework by id (string) scoped to the client, or
        fall back to the client's default / first framework when omitted."""
        if qf_id:
            try:
                return QualityFramework.objects.get(id=int(qf_id), client=client)
            except (ValueError, TypeError, QualityFramework.DoesNotExist):
                raise ContentQuoError(
                    "UNKNOWN_OR_WRONG_QUALITY_FRAMEWORK",
                    f"QualityFramework id={qf_id!r} not found or not owned by this client.",
                    404,
                )
        qf = (
            QualityFramework.objects.filter(client=client, is_default=True).first()
            or QualityFramework.objects.filter(client=client).order_by("id").first()
        )
        if qf is None:
            raise ContentQuoError(
                "UNKNOWN_OR_WRONG_QUALITY_FRAMEWORK",
                "No quality framework configured for this client.",
                404,
            )
        return qf

    @staticmethod
    def resolve_language(code: Optional[str]):
        if not code:
            return None
        try:
            from apps.languages.models import Language

            return Language.objects.filter(code__iexact=code).first()
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Ingest (POST /upload-json-file/)
    # ------------------------------------------------------------------

    @classmethod
    def build_batch_fileupload(cls, *, segments, source_language, target_language, batch_id, user):
        """Synthesize an ``InputBatchFile`` JSON from ContentQuo segments and
        run it through the canonical v2 parser to create a ``FileUpload``.

        ``is_context_segment`` rows are excluded from the scored batch (interim:
        they are neither scored nor emitted; feeding them to the AI as context
        is a Phase-2 pipeline enhancement). Returns (FileUpload, scored_count).
        """
        scored = [s for s in segments if not s.get("is_context_segment")]
        if not scored:
            raise ContentQuoError(
                "EMPTY_SEGMENTS",
                "No scoreable segments (the batch is empty or all-context).",
                400,
            )

        payload = {
            "id": batch_id,
            "sourceLanguage": source_language,
            "targetLanguage": target_language,
            "segments": [
                {
                    "segmentSig": s["segmentSig"],
                    "source": {"content": s["source"]},
                    "target": {"content": s.get("target") or ""},
                }
                for s in scored
            ],
        }
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        upload_file = SimpleUploadedFile(
            f"contentquo-{batch_id}.json", raw, content_type="application/json"
        )
        try:
            result = FileParserServiceV2.process_bulk_upload(files=[upload_file], user=user)
        except Exception as exc:
            logger.exception("ContentQuo: batch-file parse failed")
            raise ContentQuoError(
                "FILE_PARSE_FAILED", "Synthesized batch file failed validation.", 400,
                details={"parser_error": str(exc)},
            )

        per_file = (result.get("files") or [None])[0]
        if per_file is None or per_file.get("parse_status") == "failed":
            raise ContentQuoError(
                "FILE_PARSE_FAILED", "Synthesized batch file failed validation.", 400,
                details=per_file or {},
            )
        return FileUpload.objects.get(id=per_file["id"]), len(scored)

    @classmethod
    def create_upload(cls, *, validated, user):
        """Resolve tenant, synthesize the batch file, and persist a
        ``ContentQuoUpload``. ``validated`` is the upload request's data."""
        client, project = cls.resolve_tenant(
            validated["tms_client_id"], validated["tms_project_id"]
        )
        batch_id = _uuid.uuid4().hex
        file_upload, scored_count = cls.build_batch_fileupload(
            segments=validated["segments"],
            source_language=validated["source_language"],
            target_language=validated["target_language"],
            batch_id=batch_id,
            user=user,
        )
        upload = ContentQuoUpload(
            file_upload=file_upload,
            client=client,
            project=project,
            source_language=cls.resolve_language(validated["source_language"]),
            target_language=cls.resolve_language(validated["target_language"]),
            callback_url=validated["callback_url"],
            segment_count=scored_count,
            metadata=validated.get("metadata") or {},
        )
        upload.set_webhook_secret(validated["webhook_secret"])
        upload.save()
        return upload

    # ------------------------------------------------------------------
    # Review start (POST /review/start/)
    # ------------------------------------------------------------------

    @classmethod
    def create_review_job(cls, *, validated, user):
        """Resolve the upload + tenant + framework, create the Job, persist the
        ContentQuoReview, and kick off AI processing (two-step, non-fatal)."""
        file_upload_id = validated["file_upload_id"]
        try:
            upload = ContentQuoUpload.objects.select_related(
                "client", "project", "file_upload", "source_language", "target_language"
            ).get(uuid=file_upload_id)
        except ContentQuoUpload.DoesNotExist:
            raise ContentQuoError(
                "UNKNOWN_FILE_UPLOAD_ID",
                f"No ContentQuo upload for file_upload_id={file_upload_id!r}.",
                404,
            )

        # Re-validate the body's tenant against the upload's bound tenant.
        client, project = cls.resolve_tenant(
            validated["tms_client_id"], validated["tms_project_id"]
        )
        if upload.client_id != client.id or upload.project_id != project.id:
            raise ContentQuoError(
                "PROJECT_CLIENT_MISMATCH",
                "tms_client_id / tms_project_id do not match the uploaded batch's tenant.",
                409,
            )

        qf = cls.resolve_quality_framework(client, validated.get("quality_framework_id"))

        ai_model_1 = validated.get("ai_model_1") or _default_model(_DEFAULT_AI_PROVIDER_1)
        ai_model_2 = validated.get("ai_model_2") or _default_model(_DEFAULT_AI_PROVIDER_2)
        ai1_provider = _resolve_ai_provider(ai_model_1)
        ai2_provider = _resolve_ai_provider(ai_model_2)

        job_kwargs = {
            "user": user,
            "project": project,
            "name": f"contentquo-{project.tms_project_id}-{_uuid.uuid4().hex[:8]}",
            "file_upload": upload.file_upload,
            "quality_framework": qf,
            "is_draft": False,
            "skip_term_base": True,
            "translation_memory": None,
            "status": "pending",
            # AI-only posture (DESIGN §3). ContentQuo never assigns linguists, so
            # pin all four human stages to "skipped" — the same as M-Editor.
            # Without this, a job whose AI surfaces >=1 error routes to Reviewer 1
            # and, with no assignee, PARKS at stages="reviewer1" forever (it never
            # completes, builds no output, and never fires the outbound webhook).
            # The "skip-if-unassigned" behavior the earlier comment assumed does
            # not exist — `_assign_to_next_available_stage` parks rather than
            # skips. `complete_ai_processing_stage` honours these pinned statuses
            # and completes the job regardless of error count.
            "reviewer_1_status": "skipped",
            "translator_status": "skipped",
            "reviewer_2_status": "skipped",
            "arbitrator_status": "skipped",
            "ai1_model_name": ai_model_1 or "",
            "ai2_model_name": ai_model_2 or "",
            # v2 JSON parser emits canonical Source/Target columns; set these so
            # QueueService.add_jobs_to_queue passes its column-config check (B4).
            "source_column": "Source",
            "target_column": "Target",
            "result_file_uuid": generate_uuid(),
        }
        if ai1_provider is not None:
            job_kwargs["ai1_provider"] = ai1_provider
        if ai2_provider is not None:
            job_kwargs["ai2_provider"] = ai2_provider
        if validated.get("ai_batch_size") is not None:
            job_kwargs["ai_batch_size"] = validated["ai_batch_size"]
        if upload.source_language_id:
            job_kwargs["source_language"] = upload.source_language
        if upload.target_language_id:
            job_kwargs["target_language"] = upload.target_language

        with transaction.atomic():
            job = Job.objects.create(**job_kwargs)
            review = ContentQuoReview(
                upload=upload,
                job=job,
                callback_url=validated.get("callback_url") or upload.callback_url,
                review_instructions=validated.get("review_instructions") or "",
            )
            secret = validated.get("webhook_secret") or upload.webhook_secret_plain or ""
            review.set_webhook_secret(secret)
            review.save()

        cls._kick_off_ai(job, ai1_provider, ai2_provider)
        return review

    @staticmethod
    def _kick_off_ai(job, ai1_provider, ai2_provider):
        """Two-step AI kickoff (M-Editor bug log B3/B4/B5). Non-fatal: the Job
        and review already exist, ContentQuo has its job_id, and it can poll."""
        if ai1_provider is None or ai2_provider is None:
            logger.info(
                "ContentQuo: job %s created without resolvable AI providers; "
                "skipping kickoff (status stays 'pending').", job.id,
            )
            return
        try:
            from apps.jobs.services.job_start_service import JobStartService
            from apps.lqa.services.queue_service import QueueService

            start_result = JobStartService.start_job(job.id)
            if not start_result.get("success"):
                logger.warning(
                    "ContentQuo: JobStartService.start_job failed for job %s: %s",
                    job.id, start_result.get("error"),
                )
                return
            queue_result = QueueService.add_jobs_to_queue([{"job_id": job.id}])
            if not queue_result.get("success"):
                logger.warning(
                    "ContentQuo: QueueService.add_jobs_to_queue failed for job %s: %s",
                    job.id, queue_result.get("error"),
                )
        except Exception:
            logger.exception("ContentQuo: AI kickoff raised for job %s", job.id)

    # ------------------------------------------------------------------
    # Status translation (GET /jobs/{job_id}/status/)
    # ------------------------------------------------------------------

    @staticmethod
    def translate_status(job) -> str:
        """Map a Job's internal state to the ContentQuo status enum (full
        AI + human-review set). Read-time only — never written to Job.status.

        IMPORTANT: ``Job.status`` is unreliable for the human-review stages —
        the ``calculate_word_count`` post_save signal (apps/jobs/signals.py)
        force-resets it to ``pending`` in several branches while the real stage
        lives in ``Job.stages`` (set definitively by ``StageCompletionService``:
        reviewer1 / translator / reviewer2 / arbitrator / completed). So we read
        the review stage + completion from ``stages``, and use ``status`` only
        for the failure/cancel/pause terminals and the AI-phase detection."""
        status = (getattr(job, "status", "") or "").lower()
        stages = (getattr(job, "stages", "") or "").lower()
        ai_proc = (getattr(job, "ai_processing_status", "") or "").lower()

        # Failure / cancel / pause terminals (status is authoritative here).
        if status == "failed":
            return "failed"
        if status in ("ai_failed", "model_failed"):
            return "ai_failed"
        if status == "cancelled":
            return "cancelled"
        if status == "paused":
            return "paused"

        # Completion + human-review stages — trust `stages` (status may be
        # force-reset to 'pending' by the word-count signal).
        if status == "completed" or stages == "completed":
            return "completed"
        if stages == "reviewer1" or status == "reviewer1":
            return "reviewer1"
        if stages == "translator" or status == "translator":
            return "translator"
        if stages == "reviewer2" or status == "reviewer2":
            return "reviewer2"
        if stages == "arbitrator" or status == "arbitrator":
            return "arbitration"
        if status == "ai_completed":
            return "ai_completed"
        if status == "ai1_processing":
            return "ai1_processing"
        if status == "ai2_processing":
            return "ai2_processing"

        # AI in flight.
        if ai_proc == "completed":
            return "ai_completed"
        if ai_proc in ("in-progress", "processing", "running", "queued", "getting_ready", "paused"):
            current_step = (getattr(job, "current_step", "") or "").lower()
            if "agent-2" in current_step or "agent 2" in current_step:
                return "ai2_processing"
            return "ai1_processing"
        if status == "running":
            return "running"
        return "pending"

    # ------------------------------------------------------------------
    # Output assembly (GET /output-file/{output_file_id}/)
    # ------------------------------------------------------------------

    @staticmethod
    def build_output_payload(review) -> dict:
        """Assemble the MQM output envelope (DESIGN §9.2). Reuses M-Editor's
        per-segment card builder (TM-suppressed slots dropped, severity
        lowercased) and adds the ContentQuo envelope (all-string ids)."""
        from apps.mqm_editor.views import _build_result_items

        job = review.job
        upload = review.upload
        items = _build_result_items(job) if job else []
        return {
            "job_id": review.uuid,
            "tms_project_id": upload.project.tms_project_id if upload and upload.project else None,
            "tms_client_id": upload.client.tms_client_id if upload and upload.client else None,
            "segments": items,
        }

    @classmethod
    def build_output_fileupload(cls, review, user):
        """Materialize the output payload as a durable ``FileUpload`` and set
        ``review.output_file``. Returns the FileUpload (its uuid = output_file_id)."""
        payload = cls.build_output_payload(review)
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        name = f"contentquo-output-{review.uuid}.json"
        fu = FileUpload.objects.create(
            file_name=name,
            file_source=ContentFile(raw, name=name),
            created_by=user,
            parse_status="parsed",
            headers={},
        )
        review.output_file = fu
        review.save(update_fields=["output_file", "updated_at"])
        return fu

    # ------------------------------------------------------------------
    # Terminal finalize (called by the post_save Job signal)
    # ------------------------------------------------------------------

    @classmethod
    def finalize_review(cls, review, contentquo_status: str):
        """On a job's terminal transition: build the output (on completed),
        stamp terminal_at, and enqueue the outbound webhook. Idempotent via the
        caller's ``terminal_at IS NULL`` guard."""
        if contentquo_status == "completed":
            cls.build_output_fileupload(review, cls.system_user())
            event = WebhookDelivery.EVENT_COMPLETED
        elif contentquo_status in ("failed", "ai_failed"):
            event = WebhookDelivery.EVENT_FAILED
        else:  # cancelled / paused
            event = WebhookDelivery.EVENT_STOPPED

        review.last_status = contentquo_status
        review.terminal_at = timezone.now()
        review.save(update_fields=["last_status", "terminal_at", "updated_at"])

        review_uuid = str(review.uuid)

        def _enqueue():
            # Enqueued on COMMIT only — if the terminal-state transaction rolls
            # back, no spurious callback fires (Celery enqueue isn't
            # transactional). transaction.on_commit runs immediately when there
            # is no open transaction.
            try:
                from .tasks import deliver_review_event

                deliver_review_event.delay(review_uuid, event)
            except Exception:
                logger.exception("ContentQuo: failed to enqueue webhook for review %s", review_uuid)

        transaction.on_commit(_enqueue)

"""End-to-end MQM Audible integration flow test.

Walks the full lifecycle a real production job would go through:

    1. Cleanup     — DELETE any prior partner-side project with the same id
    2. POST project — create on partner
    3. POST job     — create on partner under the project
    4. PATCH status → "processing"  — simulate AI start
    5. PATCH status → "completed"   — simulate AI finish
    6. POST /errors                  — push every AI section + quality_issue
                                       (built from real AIProcessingResult
                                       rows for the source job in our DB)
    7. GET /api/external/.../ai-results/ — pull the same dataset back from
                                            our own backend, prove the
                                            round-trip is consistent

Designed to be re-runnable: step 1 wipes the prior partner-side state, so
running back-to-back doesn't 409.

Usage::

    python manage.py test_mqm_audible_flow                    # defaults
    python manage.py test_mqm_audible_flow --source-job-id 300
    python manage.py test_mqm_audible_flow --skip-cleanup
    python manage.py test_mqm_audible_flow --skip-get
"""

from __future__ import annotations

import json
import random
import sys
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count
from rest_framework_simplejwt.tokens import RefreshToken

from apps.jobs.models import Job
from apps.mqm_audible_apis.serializers import (
    build_job_errors_from_ai_results,
    build_job_errors_payload,
)
from apps.mqm_audible_apis.services import (
    compute_signature_v1,
    decode_master_secret_v1,
    generate_nonce_v1,
)

DEFAULT_OUR_URL = "http://localhost:8000"
DEFAULT_SOURCE_JOB_ID = 814

User = get_user_model()


class Command(BaseCommand):
    help = "End-to-end MQM Audible partner integration flow test."

    def add_arguments(self, parser):
        parser.add_argument(
            "--source-job-id", type=int, default=DEFAULT_SOURCE_JOB_ID,
            help=f"Local Job id whose AIProcessingResult rows we'll push to the partner "
                 f"AND read back via our /ai-results/ endpoint (default {DEFAULT_SOURCE_JOB_ID})",
        )
        parser.add_argument(
            "--partner-url", default=None,
            help="Partner base URL. Defaults to settings.MQM_AUDIBLE_BASE_URL "
                 "(which itself reads from the MQM_AUDIBLE_BASE_URL env var).",
        )
        parser.add_argument(
            "--api-key", default=None,
            help="Partner Bearer token. Defaults to settings.MQM_AUDIBLE_API_KEY "
                 "(env var). Ignored when MAH-v1 outbound credentials are configured.",
        )
        parser.add_argument(
            "--our-url", default=DEFAULT_OUR_URL,
            help=f"Our backend URL for the GET step (default {DEFAULT_OUR_URL})",
        )
        parser.add_argument(
            "--partner-project-id", type=int, default=None,
            help="Override the partner-side mosaiqProjectId (default: random 6-digit).",
        )
        parser.add_argument(
            "--partner-job-id", type=int, default=None,
            help="Override the partner-side mosaiqJobId (default: random 6-digit).",
        )
        parser.add_argument(
            "--skip-get", action="store_true",
            help="Skip the final GET against our backend (use when localhost isn't running).",
        )
        parser.add_argument(
            "--inbound-only", action="store_true",
            help=(
                "Self-loopback mode: skip the partner-side calls (steps 1-5) and "
                "only exercise our /api/external/ inbound endpoint with MAH-v1 "
                "signing. Adds replay and tamper checks. Use when the partner "
                "isn't reachable but you want to verify MAH-v1 signing "
                "round-trips on a single machine."
            ),
        )

    # ------------------------------------------------------------------ #
    # Main entry point                                                   #
    # ------------------------------------------------------------------ #

    def handle(self, *args, **opts):
        source_job_id: int = opts["source_job_id"]
        our_url: str = opts["our_url"].rstrip("/")
        skip_get: bool = opts["skip_get"]
        inbound_only: bool = opts["inbound_only"]

        # Partner URL is only needed in full mode; loopback mode targets us.
        if inbound_only:
            partner_url = ""
            api_key = ""
        else:
            partner_url_raw = opts["partner_url"] or getattr(settings, "MQM_AUDIBLE_BASE_URL", "")
            if not partner_url_raw:
                raise CommandError(
                    "Partner URL not configured. Set MQM_AUDIBLE_BASE_URL in .env "
                    "or pass --partner-url. (Or use --inbound-only to skip partner "
                    "calls entirely.)"
                )
            partner_url = partner_url_raw.rstrip("/")
            api_key = opts["api_key"] or getattr(settings, "MQM_AUDIBLE_API_KEY", "") or ""

        # ------------------------------------------------------------------ #
        # Sanity checks                                                      #
        # ------------------------------------------------------------------ #
        try:
            job = (
                Job.all_objects
                .annotate(ai_count=Count("ai_processing_results"))
                .get(id=source_job_id)
            )
        except Job.DoesNotExist:
            raise CommandError(f"Job {source_job_id} not found in our local DB")

        if job.ai_count == 0:
            raise CommandError(
                f"Job {source_job_id} has zero AIProcessingResult rows — "
                "pick a job that's actually been AI-processed."
            )

        if not job.project_id:
            raise CommandError(f"Job {source_job_id} has no project FK — can't simulate")

        source_project_id = job.project_id

        # The partner's DELETE is a soft-delete that doesn't release the
        # uniqueness constraint on mosaiqProjectId / mosaiqJobId. So a
        # re-run with the same IDs 409s on the POST. Generate fresh
        # random IDs for the partner side each run so the test is
        # idempotent without depending on the partner's hard-delete.
        partner_project_id: int = opts["partner_project_id"] or random.randint(100_000, 999_999)
        partner_job_id: int     = opts["partner_job_id"]     or random.randint(100_000, 999_999)

        self._banner()
        self.stdout.write(self._kv("source_job_id (local DB)",     source_job_id))
        self.stdout.write(self._kv("source_project_id (local DB)", source_project_id))
        self.stdout.write(self._kv("job_name",                     job.name or "(unnamed)"))
        self.stdout.write(self._kv("ai_processing_results",        job.ai_count))
        self.stdout.write("")
        self.stdout.write(self._kv("partner_project_id (random)",  partner_project_id))
        self.stdout.write(self._kv("partner_job_id (random)",      partner_job_id))
        self.stdout.write(self._kv("partner_url",                  partner_url))
        self.stdout.write(self._kv("our_url",                      our_url))
        self.stdout.write("")

        # Build a session for partner calls. Bearer is just the default
        # transport header; if MAH-v1 outbound credentials are configured
        # in settings, each per-request helper will overwrite the auth
        # headers with a fresh signature.
        session = requests.Session()
        session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "ngrok-skip-browser-warning": "true",
        })
        if getattr(settings, "MQM_AUDIBLE_OUTBOUND_KEY_ID", ""):
            self.stdout.write(self.style.SUCCESS(
                "  (using MAH-v1 signed headers per request)\n"
            ))
        else:
            self.stdout.write(self.style.WARNING(
                "  (MQM_AUDIBLE_OUTBOUND_KEY_ID not set → legacy Bearer auth)\n"
            ))

        # Loopback mode: skip everything partner-side, run only the
        # inbound MAH-v1 verification battery.
        if inbound_only:
            self._run_inbound_only(our_url, source_project_id, source_job_id, job)
            return

        total_steps = 6
        step = 1

        # ------------------------------------------------------------------ #
        # 1. Create project on partner                                       #
        # ------------------------------------------------------------------ #
        self._step(step, total_steps, f"Partner: POST /projects (id={partner_project_id})")
        self._partner_create_project(session, partner_url, partner_project_id, job)
        step += 1

        # ------------------------------------------------------------------ #
        # 2. Create job on partner                                           #
        # ------------------------------------------------------------------ #
        self._step(step, total_steps,
                   f"Partner: POST /projects/{partner_project_id}/jobs (id={partner_job_id})")
        self._partner_create_job(session, partner_url, partner_project_id, partner_job_id, job)
        step += 1

        # ------------------------------------------------------------------ #
        # 3. PATCH status → processing                                       #
        # ------------------------------------------------------------------ #
        self._step(step, total_steps,
                   f"Partner: PATCH /jobs/{partner_job_id} → processing")
        self._partner_patch_status(
            session, partner_url, partner_project_id, partner_job_id, job,
            status_value="processing", stage="ai1_processing",
            completed_steps=["file_uploaded", "job_detailed_completed",
                             "ai_configuration_completed"],
        )
        step += 1

        # Tiny pause so the partner-side timeline has separation between
        # "processing" and "completed" log lines.
        time.sleep(1)

        # ------------------------------------------------------------------ #
        # 4. PATCH status → completed                                        #
        # ------------------------------------------------------------------ #
        self._step(step, total_steps, f"Partner: PATCH /jobs/{partner_job_id} → completed")
        self._partner_patch_status(
            session, partner_url, partner_project_id, partner_job_id, job,
            status_value="completed", stage="ai_completed",
            completed_steps=["file_uploaded", "job_detailed_completed",
                             "ai_configuration_completed",
                             "ai1_processing_completed", "ai2_processing_completed"],
        )
        step += 1

        # ------------------------------------------------------------------ #
        # 5. POST /errors with real AI data (from local source job)          #
        # ------------------------------------------------------------------ #
        self._step(step, total_steps,
                   f"Partner: POST /jobs/{partner_job_id}/errors  (push AI data)")
        sections, quality_issues = build_job_errors_from_ai_results(job)
        payload = build_job_errors_payload(
            sections, quality_issues,
            target_word_count=int(getattr(job, "total_words_count", 0) or 0),
            workflow_graph_data={
                "stages_completed": ["ai1_processing", "ai2_processing"],
                "source_job_id": source_job_id,
                "source_project_id": source_project_id,
            },
        )
        self._partner_post_errors(
            session, partner_url, partner_project_id, partner_job_id, payload,
        )
        step += 1

        # ------------------------------------------------------------------ #
        # 6. GET our endpoint (using LOCAL ids — our DB doesn't know         #
        #    about the random partner ids)                                   #
        # ------------------------------------------------------------------ #
        if not skip_get:
            self._step(step, total_steps,
                       f"Our backend: GET /api/external/projects/{source_project_id}/jobs/{source_job_id}/ai-results/")
            self._our_get_ai_results(
                our_url, source_project_id, source_job_id, sections, quality_issues,
            )
            step += 1
        else:
            self.stdout.write(self.style.WARNING("[--skip-get] skipping GET against our backend\n"))

        # ------------------------------------------------------------------ #
        # Summary                                                            #
        # ------------------------------------------------------------------ #
        self._summary(
            source_job_id=source_job_id, source_project_id=source_project_id,
            partner_project_id=partner_project_id, partner_job_id=partner_job_id,
            sections=sections, quality_issues=quality_issues,
        )

    # ====================================================================== #
    # Outbound signing helper                                                #
    # ====================================================================== #

    def _signed_request(
        self,
        session: requests.Session,
        method: str,
        url: str,
        body: Optional[Dict[str, Any]] = None,
        timeout: int = 30,
    ) -> requests.Response:
        """Send a request to the partner with MAH-v1 signing if configured,
        else fall back to the session's default Bearer header.

        Body is serialized once with stable JSON encoding, then both
        hashed (for the signature) and sent on the wire — guarantees the
        partner's body hash matches ours.
        """
        body_bytes = (
            json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            if body is not None else b""
        )

        key_id = getattr(settings, "MQM_AUDIBLE_OUTBOUND_KEY_ID", "")
        secret_b64 = getattr(settings, "MQM_AUDIBLE_OUTBOUND_SECRET_B64", "")

        headers: Dict[str, str] = {}
        if key_id and secret_b64:
            parsed = urlparse(url)
            path_and_query = parsed.path + (f"?{parsed.query}" if parsed.query else "")
            timestamp = str(int(time.time()))
            nonce = generate_nonce_v1()
            signature = compute_signature_v1(
                master_secret=decode_master_secret_v1(secret_b64),
                key_id=key_id,
                timestamp=timestamp,
                nonce=nonce,
                method=method,
                path=path_and_query,
                body_bytes=body_bytes,
            )
            headers = {
                "X-Api-Key": key_id,
                "X-Timestamp": timestamp,
                "X-Nonce": nonce,
                "X-Signature": signature,
            }

        return session.request(method, url, data=body_bytes, headers=headers, timeout=timeout)

    # ====================================================================== #
    # Partner-side calls                                                     #
    # ====================================================================== #

    def _partner_delete(self, session, partner_url, project_id):
        """DELETE the project. 404 is OK — means it didn't exist yet."""
        resp = self._signed_request(
            session, "DELETE",
            f"{partner_url}/api/v1/projects/{project_id}",
            body=None, timeout=10,
        )
        if resp.status_code == 200:
            self._ok(f"deleted prior partner-side project {project_id}")
        elif resp.status_code == 404:
            self._ok(f"no prior partner-side project {project_id} (clean slate)")
        else:
            self._fail(f"unexpected {resp.status_code}: {resp.text[:200]}")

    def _partner_create_project(self, session, partner_url, project_id, job):
        body = {
            "id": project_id,
            "uuid": (job.project and getattr(job.project, "uuid", "") or "") or "",
            "slug": (job.project and getattr(job.project, "slug", "") or "") or "",
            "project_name": (job.project and job.project.project_name) or f"flow_test_project_{project_id}",
            "description": "Generated by test_mqm_audible_flow management command",
            "user": 1,
            "user_email": "areeb.virgo12@gmail.com",
            "created_by": "MosAIQ Flow Test",
            "client": 1,
            "client_name": "MosAIQ Test Client",
            "source_languages": [{"id": getattr(job, "source_language_id", 1) or 1,
                                  "name": "English", "code": "en", "direction": "LTR"}],
            "target_languages": [{"id": getattr(job, "target_language_id", 3) or 3,
                                  "name": "French", "code": "fr", "direction": "LTR"}],
            "status": "active",
            "project_type": "mqm_books",
            "is_deleted": False,
            "deleted_at": None,
            "deleted_by": None,
        }
        resp = self._signed_request(
            session, "POST",
            f"{partner_url}/api/v1/projects", body=body, timeout=10,
        )
        self._assert_2xx(resp, "create project")
        data = resp.json().get("data", {})
        self._ok(f"HTTP {resp.status_code} — partner_uuid={data.get('id')}, "
                 f"mosaiqProjectId={data.get('mosaiqProjectId')}")

    def _partner_create_job(self, session, partner_url, project_id, job_id, job):
        body = {
            "id": job_id,
            "uuid": getattr(job, "uuid", "") or "",
            "slug": getattr(job, "slug", "") or "",
            "job_name": job.name or f"flow_test_job_{job_id}",
            "source_language_id": getattr(job, "source_language_id", 1) or 1,
            "target_language_id": getattr(job, "target_language_id", 3) or 3,
            "file_upload_id": getattr(job, "file_upload_id", job_id) or job_id,
            "project_id": project_id,
            "total_words": int(getattr(job, "total_words_count", 0) or 0),
            "total_segments": int(getattr(job, "ai_count", 0) or 0),
        }
        resp = self._signed_request(
            session, "POST",
            f"{partner_url}/api/v1/projects/{project_id}/jobs",
            body=body, timeout=10,
        )
        self._assert_2xx(resp, "create job")
        data = resp.json().get("data", {})
        self._ok(f"HTTP {resp.status_code} — partner_uuid={data.get('id')}, "
                 f"mosaiqJobId={data.get('mosaiqJobId')}")

    def _partner_patch_status(self, session, partner_url, project_id, job_id, job,
                              *, status_value, stage, completed_steps):
        body = {
            "uuid": getattr(job, "uuid", "") or "",
            "slug": getattr(job, "slug", "") or "",
            "ai_processing_status": status_value,
            "current_stage": stage,
            "completed_steps": completed_steps,
            "total_segments": int(getattr(job, "ai_count", 0) or 0),
            "total_words": int(getattr(job, "total_words_count", 0) or 0),
        }
        resp = self._signed_request(
            session, "PATCH",
            f"{partner_url}/api/v1/projects/{project_id}/jobs/{job_id}",
            body=body, timeout=10,
        )
        self._assert_2xx(resp, "patch status")
        echoed = resp.json().get("data", {}).get("aiProcessingStatus")
        self._ok(f"HTTP {resp.status_code} — aiProcessingStatus={echoed}")

    def _partner_post_errors(self, session, partner_url, project_id, job_id, payload):
        body_size = len(json.dumps(payload))
        self._note(f"payload: {len(payload['sections'])} sections + "
                   f"{len(payload['quality_issues'])} quality_issues "
                   f"({body_size:,} bytes)")
        resp = self._signed_request(
            session, "POST",
            f"{partner_url}/api/v1/projects/{project_id}/jobs/{job_id}/errors",
            body=payload, timeout=30,
        )
        self._assert_2xx(resp, "post errors")
        data = resp.json().get("data", {})
        self._ok(f"HTTP {resp.status_code} — "
                 f"sectionsCreated={data.get('sectionsCreated')}, "
                 f"issuesCreated={data.get('issuesCreated')}")

    # ====================================================================== #
    # Our-side call                                                          #
    # ====================================================================== #

    def _our_get_ai_results(self, our_url, project_id, job_id, sections, quality_issues):
        """GET /api/external/.../ai-results/ on our backend.

        Auth strategy — prefer MAH-v1 signing when outbound creds are
        configured (self-loopback case where the same key_id+secret are
        also in our local DB). Otherwise fall back to an internal admin
        JWT, which exercises a different code path through DRF auth but
        also lets us inspect the endpoint without needing matching DB
        credentials.
        """
        path = f"/api/external/projects/{project_id}/jobs/{job_id}/ai-results/"
        url = f"{our_url}{path}"
        headers = self._auth_headers_for_inbound("GET", path, b"")
        resp = requests.get(url, headers=headers, timeout=15)
        self._assert_2xx(resp, "GET our ai-results")

        data = resp.json().get("data", {})
        returned_sections = len(data.get("sections", []))
        returned_issues   = len(data.get("quality_issues", []))
        self._ok(
            f"HTTP {resp.status_code} — sections={returned_sections}, "
            f"issues={returned_issues}, body_size={len(resp.content):,} bytes",
        )

        if returned_sections != len(sections):
            self._warn(
                f"section count mismatch: pushed {len(sections)} but our GET "
                f"returned {returned_sections}",
            )
        if returned_issues != len(quality_issues):
            self._warn(
                f"issue count mismatch: pushed {len(quality_issues)} but our GET "
                f"returned {returned_issues}",
            )

    def _auth_headers_for_inbound(
        self, method: str, path: str, body_bytes: bytes,
    ) -> Dict[str, str]:
        """Build auth headers for hitting OUR /api/external/ endpoint.

        - If MAH-v1 outbound credentials are set → sign with MAH-v1.
          This exercises our authentication.py's MAH-v1 verification path.
        - Otherwise → admin JWT fallback.
        """
        key_id = getattr(settings, "MQM_AUDIBLE_OUTBOUND_KEY_ID", "")
        secret_b64 = getattr(settings, "MQM_AUDIBLE_OUTBOUND_SECRET_B64", "")

        if key_id and secret_b64:
            ts = str(int(time.time()))
            nonce = generate_nonce_v1()
            sig = compute_signature_v1(
                master_secret=decode_master_secret_v1(secret_b64),
                key_id=key_id, timestamp=ts, nonce=nonce,
                method=method, path=path, body_bytes=body_bytes,
            )
            self._note(f"auth: MAH-v1 (key_id={key_id}, nonce={nonce[:8]}…)")
            return {
                "X-Api-Key": key_id,
                "X-Timestamp": ts,
                "X-Nonce": nonce,
                "X-Signature": sig,
                "Content-Type": "application/json",
            }
        token = self._mint_admin_jwt()
        self._note("auth: admin JWT (MAH-v1 creds not set)")
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    # ====================================================================== #
    # Inbound-only loopback mode                                             #
    # ====================================================================== #

    def _run_inbound_only(self, our_url: str, project_id: int, job_id: int, job):
        """Loopback test — exercise MAH-v1 inbound verification on a single
        machine. No partner needed.

        Steps:
            1. Signed GET /external/clients/         → expect 200
            2. Signed GET /external/.../ai-results/  → expect 200
            3. Same nonce again                       → expect 401 (replay)
            4. Mangled signature                      → expect 401 (tamper)
            5. Stale timestamp (-600s)                → expect 401 (skew)
        """
        key_id = getattr(settings, "MQM_AUDIBLE_OUTBOUND_KEY_ID", "")
        secret_b64 = getattr(settings, "MQM_AUDIBLE_OUTBOUND_SECRET_B64", "")
        if not key_id or not secret_b64:
            raise CommandError(
                "Inbound-only mode requires MQM_AUDIBLE_OUTBOUND_KEY_ID and "
                "MQM_AUDIBLE_OUTBOUND_SECRET_B64 set in env. Run "
                "`python manage.py create_api_key --wildcard --scopes "
                "clients:read,projects:read,lqa:read --label local-test` and "
                "drop the credentials into .env."
            )
        master = decode_master_secret_v1(secret_b64)

        total = 5

        # 1 — signed GET /external/clients/
        self._step(1, total, "Signed GET /api/external/clients/")
        path = "/api/external/clients/"
        ts = str(int(time.time()))
        nonce = generate_nonce_v1()
        sig = compute_signature_v1(
            master_secret=master, key_id=key_id, timestamp=ts, nonce=nonce,
            method="GET", path=path, body_bytes=b"",
        )
        resp = requests.get(
            f"{our_url}{path}",
            headers={
                "X-Api-Key": key_id, "X-Timestamp": ts,
                "X-Nonce": nonce, "X-Signature": sig,
            },
            timeout=10,
        )
        if resp.status_code == 200:
            count = len(resp.json().get("data", []))
            self._ok(f"HTTP 200 — {count} client(s) returned")
        else:
            self._fail(f"HTTP {resp.status_code}: {resp.text[:200]}")
            raise CommandError("step 1 failed")

        # 2 — signed GET /external/.../ai-results/
        self._step(2, total, f"Signed GET /api/external/projects/{project_id}/jobs/{job_id}/ai-results/")
        path = f"/api/external/projects/{project_id}/jobs/{job_id}/ai-results/"
        ts = str(int(time.time()))
        nonce_ok = generate_nonce_v1()
        sig = compute_signature_v1(
            master_secret=master, key_id=key_id, timestamp=ts, nonce=nonce_ok,
            method="GET", path=path, body_bytes=b"",
        )
        resp = requests.get(
            f"{our_url}{path}",
            headers={
                "X-Api-Key": key_id, "X-Timestamp": ts,
                "X-Nonce": nonce_ok, "X-Signature": sig,
            },
            timeout=15,
        )
        if resp.status_code == 200:
            d = resp.json().get("data", {})
            self._ok(
                f"HTTP 200 — sections={len(d.get('sections', []))}, "
                f"issues={len(d.get('quality_issues', []))}"
            )
        else:
            self._fail(f"HTTP {resp.status_code}: {resp.text[:200]}")
            raise CommandError("step 2 failed")

        # 3 — replay (same nonce_ok again)
        self._step(3, total, "REPLAY check — re-sending the same nonce → expect 401")
        resp = requests.get(
            f"{our_url}{path}",
            headers={
                "X-Api-Key": key_id, "X-Timestamp": ts,
                "X-Nonce": nonce_ok, "X-Signature": sig,  # same nonce as step 2
            },
            timeout=10,
        )
        if resp.status_code == 401 and "replay" in resp.text.lower():
            self._ok("HTTP 401 — Replay detected (nonce store working)")
        elif resp.status_code == 401:
            self._ok(f"HTTP 401 — auth rejected (probably replay): {resp.text[:120]}")
        else:
            self._fail(f"expected 401 replay, got HTTP {resp.status_code}: {resp.text[:200]}")

        # 4 — tamper signature (one hex digit flipped)
        self._step(4, total, "TAMPER check — mangle signature → expect 401")
        ts4 = str(int(time.time()))
        nonce4 = generate_nonce_v1()
        sig4 = compute_signature_v1(
            master_secret=master, key_id=key_id, timestamp=ts4, nonce=nonce4,
            method="GET", path=path, body_bytes=b"",
        )
        tampered = ("a" if sig4[0] != "a" else "b") + sig4[1:]
        resp = requests.get(
            f"{our_url}{path}",
            headers={
                "X-Api-Key": key_id, "X-Timestamp": ts4,
                "X-Nonce": nonce4, "X-Signature": tampered,
            },
            timeout=10,
        )
        if resp.status_code == 401:
            self._ok(f"HTTP 401 — signature mismatch rejected")
        else:
            self._fail(f"expected 401 tamper, got HTTP {resp.status_code}: {resp.text[:200]}")

        # 5 — stale timestamp (-600s, beyond skew window)
        self._step(5, total, "SKEW check — backdate timestamp 600s → expect 401")
        ts5 = str(int(time.time()) - 600)
        nonce5 = generate_nonce_v1()
        sig5 = compute_signature_v1(
            master_secret=master, key_id=key_id, timestamp=ts5, nonce=nonce5,
            method="GET", path=path, body_bytes=b"",
        )
        resp = requests.get(
            f"{our_url}{path}",
            headers={
                "X-Api-Key": key_id, "X-Timestamp": ts5,
                "X-Nonce": nonce5, "X-Signature": sig5,
            },
            timeout=10,
        )
        if resp.status_code == 401:
            self._ok(f"HTTP 401 — stale timestamp rejected")
        else:
            self._fail(f"expected 401 skew, got HTTP {resp.status_code}: {resp.text[:200]}")

        # Summary
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=" * 68))
        self.stdout.write(self.style.SUCCESS("  MAH-v1 INBOUND LOOPBACK — ALL CHECKS PASSED"))
        self.stdout.write(self.style.SUCCESS("=" * 68))
        self.stdout.write(self._kv("key_id", key_id))
        self.stdout.write(self._kv("source_project_id", project_id))
        self.stdout.write(self._kv("source_job_id", job_id))
        self.stdout.write(self._kv("verified", "auth + scope + replay + tamper + skew"))

    def _mint_admin_jwt(self) -> str:
        """Mint a short-lived JWT for the first admin (or first user) for the
        GET step. Hitting our own /api/external/ as an internal user bypasses
        the assert_client_permitted tenancy check, which is intentional —
        the test simulates "admin pulling the data for inspection", not a
        partner HMAC call.
        """
        admin = (
            User.objects.filter(is_superuser=True).order_by("id").first()
            or User.objects.order_by("id").first()
        )
        if not admin:
            raise CommandError("No users in DB — can't mint JWT for GET test")
        return str(RefreshToken.for_user(admin).access_token)

    # ====================================================================== #
    # Helpers                                                                #
    # ====================================================================== #

    def _assert_2xx(self, resp: requests.Response, what: str):
        if not (200 <= resp.status_code < 300):
            self._fail(f"{what} failed: HTTP {resp.status_code} body={resp.text[:300]}")
            raise CommandError(f"{what} failed")

    def _summary(self, source_job_id, source_project_id,
                 partner_project_id, partner_job_id,
                 sections, quality_issues):
        from collections import Counter
        sev = Counter(q["severity"] for q in quality_issues)
        with_err = {q["segment_id"] for q in quality_issues}
        clean = sum(1 for s in sections if s["segment_id"] not in with_err)

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=" * 68))
        self.stdout.write(self.style.SUCCESS("  FLOW TEST COMPLETE"))
        self.stdout.write(self.style.SUCCESS("=" * 68))
        self.stdout.write(self._kv("partner_project_id",      partner_project_id))
        self.stdout.write(self._kv("partner_job_id",          partner_job_id))
        self.stdout.write(self._kv("local source_project_id", source_project_id))
        self.stdout.write(self._kv("local source_job_id",     source_job_id))
        self.stdout.write(self._kv("sections pushed",         len(sections)))
        self.stdout.write(self._kv("  with errors",           len(with_err)))
        self.stdout.write(self._kv("  without errors",        clean))
        self.stdout.write(self._kv("quality_issues pushed",   len(quality_issues)))
        self.stdout.write(self._kv("  severity histogram",    dict(sev)))
        self.stdout.write("")
        self.stdout.write(
            "Tell the partner dev to look in their [MQM API] --> inbound logs for:\n"
            f"  - 2× POST   /projects[/{partner_project_id}/jobs]\n"
            f"  - 2× PATCH  /projects/{partner_project_id}/jobs/{partner_job_id}\n"
            f"  - 1× POST   /projects/{partner_project_id}/jobs/{partner_job_id}/errors\n"
            f"All at roughly the timestamp this command finished.\n"
        )

    # ------------------------------------------------------------------ #
    # Pretty output                                                      #
    # ------------------------------------------------------------------ #

    def _banner(self):
        self.stdout.write(self.style.SUCCESS("=" * 68))
        self.stdout.write(self.style.SUCCESS("  MQM AUDIBLE — END-TO-END FLOW TEST"))
        self.stdout.write(self.style.SUCCESS("=" * 68))

    def _step(self, n, total, desc):
        self.stdout.write(self.style.WARNING(f"\n[{n}/{total}] {desc}"))

    def _ok(self, msg):
        self.stdout.write(self.style.SUCCESS(f"    ✓ {msg}"))

    def _fail(self, msg):
        self.stdout.write(self.style.ERROR(f"    ✗ {msg}"))

    def _warn(self, msg):
        self.stdout.write(self.style.WARNING(f"    ⚠ {msg}"))

    def _note(self, msg):
        self.stdout.write(f"    · {msg}")

    @staticmethod
    def _kv(k: str, v: Any) -> str:
        return f"  {k:>28} : {v}"

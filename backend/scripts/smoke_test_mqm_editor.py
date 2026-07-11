#!/usr/bin/env python3
"""
Smoke-test the M-Editor public API end-to-end against a running backend.

Run from the backend/ directory:

    ./Virtualenv/bin/python scripts/smoke_test_mqm_editor.py
    ./Virtualenv/bin/python scripts/smoke_test_mqm_editor.py --base-url http://localhost:8000
    ./Virtualenv/bin/python scripts/smoke_test_mqm_editor.py --cleanup

What it does:
  1. Boots Django so it can pre-provision a deterministic test tenant
     (Client / ClientProfile / Project / QualityFramework / TermBaseConfig /
     StyleGuideConfig) via the ORM. Idempotent — re-running re-uses the
     same rows.
  2. Probes the live server (HTTP) — no authentication header on any call.
  3. For each of the 8 endpoints, prints the request line, the HTTP
     status, and the response body in compact JSON. Marks PASS/FAIL based
     on the expected status code per the design doc.

The script does NOT use Django's TestCase — it talks to a real running
server. That makes it equivalent to what Argos's M-Editor will do.

Cleanup: pass --cleanup to delete the test tenant + uploaded files +
created jobs. By default the rows persist so you can inspect them.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
from typing import Optional

# ---------------------------------------------------------------------------
# Django bootstrap (so we can pre-provision via ORM)
# ---------------------------------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, BACKEND_ROOT)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# `config/settings.py` does `environ.Env.read_env(".env")` which resolves
# the .env path relative to the current working directory. Make sure we
# run from the backend root so it loads `backend/.env`, regardless of
# where the user invoked this script from.
os.chdir(BACKEND_ROOT)

import django  # noqa: E402

django.setup()

import requests  # noqa: E402

from apps.clients.models import Client, ClientProfile  # noqa: E402
from apps.jobs.models import Job  # noqa: E402
from apps.lqa.models import FileUpload  # noqa: E402
from apps.projects.models import Project  # noqa: E402
from apps.quality.models import QualityFramework  # noqa: E402
from apps.style_guide.models import StyleGuideConfig  # noqa: E402
from apps.term_base.models import TermBaseConfig  # noqa: E402
from apps.users.models import CustomUser  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SYSTEM_USER_EMAIL = "m_editor_system@aurix.local"
TMS_CLIENT_ID = "smoke_client_1"
TMS_PROJECT_ID = "smoke_proj_1"


def provision_tenant() -> dict:
    """Create the test tenant if it doesn't exist. Returns ids."""
    sys_user = CustomUser.objects.get(email=SYSTEM_USER_EMAIL)
    client, _ = Client.objects.get_or_create(
        tms_client_id=TMS_CLIENT_ID,
        defaults={"name": "Smoke Test Client"},
    )
    profile, _ = ClientProfile.objects.get_or_create(
        user=sys_user, client=client, defaults={"is_primary": True}
    )
    project, _ = Project.objects.get_or_create(
        tms_project_id=TMS_PROJECT_ID,
        defaults={
            "project_name": "Smoke Test Project",
            "client": profile,
            "user": sys_user,
        },
    )
    qf, _ = QualityFramework.objects.get_or_create(
        client=client,
        name="Smoke QF",
        defaults={
            "is_default": True,
            "scoring_model": "PERCENTAGE",
            "pass_threshold": 80.0,
        },
    )
    tb, _ = TermBaseConfig.objects.get_or_create(
        client=client,
        name="Smoke TB",
        defaults={"is_default": True, "is_processed": True},
    )
    sg, _ = StyleGuideConfig.objects.get_or_create(
        client=client,
        name="Smoke SG",
        defaults={"is_default": True, "is_processed": True},
    )
    return {
        "client_id": client.id,
        "project_id": project.id,
        "quality_framework_id": qf.id,
        "term_base_id": tb.id,
        "style_guide_id": sg.id,
    }


def cleanup_tenant() -> None:
    """Delete every row provisioned by this script."""
    # Jobs first (so FK on FileUpload doesn't block deletes)
    deleted_jobs = Job.objects.filter(
        user__email=SYSTEM_USER_EMAIL,
        name__startswith=f"meditor-{TMS_PROJECT_ID}-",
    ).delete()
    deleted_files = FileUpload.objects.filter(
        created_by__email=SYSTEM_USER_EMAIL,
        file_name="smoke_batch.csv",
    ).delete()
    deleted_tb = TermBaseConfig.objects.filter(
        client__tms_client_id=TMS_CLIENT_ID, name="Smoke TB"
    ).delete()
    deleted_sg = StyleGuideConfig.objects.filter(
        client__tms_client_id=TMS_CLIENT_ID, name="Smoke SG"
    ).delete()
    deleted_qf = QualityFramework.objects.filter(
        client__tms_client_id=TMS_CLIENT_ID, name="Smoke QF"
    ).delete()
    Project.objects.filter(tms_project_id=TMS_PROJECT_ID).delete()
    sys_user = CustomUser.objects.filter(email=SYSTEM_USER_EMAIL).first()
    if sys_user:
        ClientProfile.objects.filter(
            user=sys_user, client__tms_client_id=TMS_CLIENT_ID
        ).delete()
    Client.objects.filter(tms_client_id=TMS_CLIENT_ID).delete()
    print(
        f"  cleanup: jobs={deleted_jobs} files={deleted_files} "
        f"tb={deleted_tb} sg={deleted_sg} qf={deleted_qf}"
    )


# ---------------------------------------------------------------------------
# Pretty output
# ---------------------------------------------------------------------------

# ANSI colors (degrade gracefully on non-TTY)
_USE_COLOR = sys.stdout.isatty()
GREEN = "\033[32m" if _USE_COLOR else ""
RED = "\033[31m" if _USE_COLOR else ""
CYAN = "\033[36m" if _USE_COLOR else ""
YELLOW = "\033[33m" if _USE_COLOR else ""
DIM = "\033[2m" if _USE_COLOR else ""
RESET = "\033[0m" if _USE_COLOR else ""


def _pretty_json(value) -> str:
    try:
        return json.dumps(value, indent=2, ensure_ascii=False)
    except Exception:
        return str(value)


class StepResult:
    def __init__(self, name: str, ok: bool, detail: str = ""):
        self.name = name
        self.ok = ok
        self.detail = detail


_RESULTS: list[StepResult] = []


def step(
    name: str,
    method: str,
    url: str,
    expected_status: int,
    *,
    json_body: Optional[dict] = None,
    files: Optional[dict] = None,
    print_body_max_lines: int = 30,
):
    """Run one HTTP call and pretty-print the result."""
    print(f"\n{CYAN}── {name} ──{RESET}")
    print(f"  {method} {url}")
    if json_body is not None:
        print(f"  body: {json.dumps(json_body)}")
    elif files:
        print(f"  files: {list(files.keys())}")
    print(f"  expected: HTTP {expected_status}{DIM} (no Authorization header){RESET}")

    try:
        if method == "GET":
            resp = requests.get(url, timeout=15)
        elif method == "POST":
            if files:
                resp = requests.post(url, files=files, timeout=15)
            else:
                resp = requests.post(url, json=json_body or {}, timeout=15)
        else:
            raise ValueError(f"unsupported method {method!r}")
    except requests.RequestException as e:
        print(f"  {RED}NETWORK ERROR: {e}{RESET}")
        _RESULTS.append(StepResult(name, False, f"network: {e}"))
        return None

    ok = resp.status_code == expected_status
    badge = f"{GREEN}PASS{RESET}" if ok else f"{RED}FAIL{RESET}"
    print(f"  actual:   HTTP {resp.status_code}  [{badge}]")
    print(f"  response:")

    # Try to print as JSON, fall back to first N bytes
    body_text: str
    try:
        body_text = _pretty_json(resp.json())
    except (ValueError, requests.exceptions.JSONDecodeError):
        body_text = f"<{len(resp.content)} bytes of {resp.headers.get('Content-Type', '?')}>"
        if len(resp.content) < 200:
            try:
                body_text += "\n" + resp.content.decode("utf-8")
            except Exception:
                pass

    body_lines = body_text.splitlines()
    if len(body_lines) > print_body_max_lines:
        printed = "\n".join(body_lines[:print_body_max_lines])
        print(f"{DIM}    " + printed.replace("\n", "\n    ") + RESET)
        print(f"{DIM}    ... ({len(body_lines) - print_body_max_lines} more lines){RESET}")
    else:
        print(f"{DIM}    " + body_text.replace("\n", "\n    ") + RESET)

    _RESULTS.append(StepResult(name, ok, f"got {resp.status_code} expected {expected_status}"))
    return resp


# ---------------------------------------------------------------------------
# The smoke test itself
# ---------------------------------------------------------------------------


def run(base_url: str) -> int:
    base = base_url.rstrip("/")
    print(f"\n{YELLOW}== M-Editor smoke test =={RESET}")
    print(f"target: {base}")

    # 1. Pre-provision tenant via ORM
    print(f"\n{CYAN}── provisioning test tenant via Django ORM ──{RESET}")
    try:
        ids = provision_tenant()
    except CustomUser.DoesNotExist:
        print(
            f"  {RED}SYSTEM USER MISSING{RESET}: have you run "
            f"`./Virtualenv/bin/python manage.py migrate` yet?"
        )
        print("  The mqm_editor app's 0001_seed_system_user migration creates it.")
        return 2
    print(f"  client_id           = {ids['client_id']}   (tms_client_id={TMS_CLIENT_ID})")
    print(f"  project_id          = {ids['project_id']}  (tms_project_id={TMS_PROJECT_ID})")
    print(f"  quality_framework_id= {ids['quality_framework_id']}")
    print(f"  term_base_id        = {ids['term_base_id']}")
    print(f"  style_guide_id      = {ids['style_guide_id']}")

    # 2. Read-only listing endpoints (happy paths)
    step(
        "list AI providers",
        "GET",
        f"{base}/api/m-editor/ai-providers/",
        expected_status=200,
        print_body_max_lines=10,
    )
    step(
        "list quality frameworks for the test client",
        "GET",
        f"{base}/api/m-editor/clients/{TMS_CLIENT_ID}/quality-frameworks/",
        expected_status=200,
    )
    step(
        "list term bases for the test client",
        "GET",
        f"{base}/api/m-editor/clients/{TMS_CLIENT_ID}/term-bases/",
        expected_status=200,
    )
    step(
        "list style guides for the test client",
        "GET",
        f"{base}/api/m-editor/clients/{TMS_CLIENT_ID}/style-guides/",
        expected_status=200,
    )

    # 3. Error paths (proves auth is opt-out — returns 404, not 401/403)
    step(
        "list quality frameworks for an UNKNOWN client",
        "GET",
        f"{base}/api/m-editor/clients/does_not_exist/quality-frameworks/",
        expected_status=404,
    )
    step(
        "GET an UNKNOWN job id",
        "GET",
        f"{base}/api/m-editor/jobs/nopejob1/",
        expected_status=404,
    )

    # 4. Upload a real CSV → capture file id
    csv_bytes = b"Source,Target\nHello,Bonjour\nGoodbye,Au revoir\n"
    upload_resp = step(
        "upload a 2-row CSV",
        "POST",
        f"{base}/api/m-editor/file-upload/",
        expected_status=201,
        files={"file": ("smoke_batch.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    file_id = None
    if upload_resp is not None and upload_resp.status_code == 201:
        file_id = upload_resp.json().get("id")

    # 5. Create a job → capture jobId
    job_body = {
        "projectId": TMS_PROJECT_ID,
        "clientId": TMS_CLIENT_ID,
        "batch_file_id": file_id,
        "quality_framework": ids["quality_framework_id"],
        "ai_batch_size": 700,
        "ai_provider_model_1": "gpt-5.4",
        "ai_provider_model_2": "claude-sonnet-4-6",
        "ai_provider_model_3": "gemini-3.1-flash-lite-preview",
        "source_language": "en-US",
        "target_language": "fr-FR",
    }
    create_resp = None
    if file_id is not None:
        create_resp = step(
            "create job",
            "POST",
            f"{base}/api/m-editor/jobs/",
            expected_status=201,
            json_body=job_body,
        )
    else:
        print(
            f"\n{YELLOW}skipping job-create / status / download — "
            f"no file_id captured from upload{RESET}"
        )

    job_id = None
    if create_resp is not None and create_resp.status_code == 201:
        job_id = create_resp.json().get("jobId")

    # 6. Poll status (proves round-trip read works)
    if job_id:
        step(
            "poll job status (round-trip)",
            "GET",
            f"{base}/api/m-editor/jobs/{job_id}/",
            expected_status=200,
        )

    # 7. Download the uploaded file
    if file_id:
        download_resp = step(
            "download the uploaded file by id",
            "GET",
            f"{base}/api/m-editor/file-download/{file_id}/",
            expected_status=200,
            print_body_max_lines=5,
        )
        if download_resp is not None and download_resp.status_code == 200:
            print(f"  Content-Type: {download_resp.headers.get('Content-Type')}")
            print(f"  bytes:        {len(download_resp.content)}")

    # 8. 409 mismatch path — create another tenant and use mismatched parent-child
    other_client, _ = Client.objects.get_or_create(
        tms_client_id="smoke_client_OTHER",
        defaults={"name": "Smoke Other"},
    )
    sys_user = CustomUser.objects.get(email=SYSTEM_USER_EMAIL)
    other_profile, _ = ClientProfile.objects.get_or_create(
        user=sys_user, client=other_client, defaults={"is_primary": True}
    )
    Project.objects.get_or_create(
        tms_project_id="smoke_proj_OTHER",
        defaults={
            "project_name": "Smoke Other Project",
            "client": other_profile,
            "user": sys_user,
        },
    )
    if file_id is not None:
        bad_body = dict(job_body)
        bad_body["projectId"] = "smoke_proj_OTHER"  # belongs to other client
        step(
            "PROJECT_CLIENT_MISMATCH (project from a different client)",
            "POST",
            f"{base}/api/m-editor/jobs/",
            expected_status=409,
            json_body=bad_body,
        )

    # 9. Bad input → 400 (proves validation runs, not auth)
    step(
        "POST /jobs/ with empty body (should be 400, NOT 401)",
        "POST",
        f"{base}/api/m-editor/jobs/",
        expected_status=400,
        json_body={},
    )

    # ---------------------------------------------------------------------
    # Summary
    # ---------------------------------------------------------------------
    print(f"\n{YELLOW}== Summary =={RESET}")
    passed = sum(1 for r in _RESULTS if r.ok)
    failed = sum(1 for r in _RESULTS if not r.ok)
    for r in _RESULTS:
        badge = f"{GREEN}PASS{RESET}" if r.ok else f"{RED}FAIL{RESET}"
        print(f"  [{badge}] {r.name}  {DIM}({r.detail}){RESET}")
    print(f"\n  total: {len(_RESULTS)}   passed: {passed}   failed: {failed}")
    return 0 if failed == 0 else 1


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--base-url",
        default=os.environ.get("MQM_EDITOR_BASE_URL", "http://localhost:8000"),
        help="Backend base URL (default: %(default)s).",
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Delete the test tenant + jobs + files instead of running the smoke test.",
    )
    args = parser.parse_args()

    if args.cleanup:
        print(f"{YELLOW}== Cleaning up smoke test tenant =={RESET}")
        cleanup_tenant()
        print(f"{GREEN}done{RESET}")
        return 0

    return run(args.base_url)


if __name__ == "__main__":
    sys.exit(main())

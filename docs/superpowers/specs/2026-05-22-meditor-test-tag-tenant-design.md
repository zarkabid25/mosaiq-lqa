# M-Editor Test Endpoint — Tag Tenant by Internal IDs

**Status:** Approved, ready for implementation plan
**Author:** Jerry (areeb.virgo12@gmail.com)
**Date:** 2026-05-22
**Branch:** `created/api_for_tms`

## Purpose

Add a public HTTP test endpoint to the M-Editor public API surface that takes an internal `Client.id` and `Project.id` and auto-assigns `tms_client_id` / `tms_project_id` to those rows (if not already set). This is the HTTP analogue of the existing `python manage.py provision_meditor_tenant` shell command, but operates on already-existing Client/Project rows rather than creating new ones from scratch.

Lets ops / Argos quickly tag an existing customer tenant for M-Editor consumption without a Django shell.

## Non-goals

- Not a production-stable contract. Lives under the `_test/` prefix in the URL, same convention as `_demo/run-full-flow/`. Argos's generated client should never include it.
- No body override of generated values. Values come from server-side generation only.
- No "untag" or re-tag-with-409 mode. Idempotent only.
- No bulk variant. One tenant per call.

## Contract

### Request

```
POST /api/m-editor/_test/tag-tenant/
Content-Type: application/json
```

```json
{
  "client_id": 2,
  "project_id": 27
}
```

Both fields are required integers.

### Response 200

```json
{
  "client": {
    "id": 2,
    "name": "Acme",
    "tms_client_id": "meditor-c-a1B2c3D4",
    "was_generated": true
  },
  "project": {
    "id": 27,
    "project_name": "Acme Localization",
    "tms_project_id": "meditor-p-X9y8Z7w6",
    "was_generated": false
  }
}
```

`was_generated` semantics:
- `true` — this call assigned a fresh `tms_*_id` to the row.
- `false` — the row already had a `tms_*_id`; the existing value is returned unchanged (idempotent path).

Mixed state is permitted: one `was_generated=true` and one `was_generated=false` in a single response, when only one side was missing on entry.

### Error envelope

Reuses the existing `error_response()` helper in `apps/mqm_editor/serializers.py`. Shape:

```json
{
  "error": {
    "code": "UNKNOWN_CLIENT_ID",
    "message": "No client found for id=42.",
    "details": null
  }
}
```

### Status / error codes

| Status | Code | Trigger |
|---|---|---|
| 400 | `INVALID_REQUEST_BODY` | `client_id` / `project_id` missing or non-integer |
| 404 | `UNKNOWN_CLIENT_ID` | `Client.objects.filter(id=client_id, is_deleted=False)` empty |
| 404 | `UNKNOWN_PROJECT_ID` | `Project.objects.filter(id=project_id, is_deleted=False)` empty |
| 409 | `PROJECT_CLIENT_MISMATCH` | `project.client is None`, or `project.client.client_id != client.id` |
| 500 | `INTERNAL_ERROR` | Anything else, including the rare `IntegrityError` from a nanoid collision after the single retry |

## Implementation

### Generation rule

- Use `apps.common.identifiers.generate_uuid()` — the 8-char base62 nanoid helper already used by the public-identifiers feature.
- Compose: `f"meditor-c-{generate_uuid()}"` for client, `f"meditor-p-{generate_uuid()}"` for project.
- The `meditor-c-` / `meditor-p-` prefix makes it visually obvious which values came from this auto-generator vs. real Argos-supplied strings like `argos_client_1`. Distinguishes "generated for testing" from "agreed with the partner" at a glance.
- Collision handling: the `tms_client_id` / `tms_project_id` columns have partial unique indexes (`unique_tms_client_id_when_present` / equivalent on `Project`). On `IntegrityError`, retry exactly once with a fresh nanoid; if it fails again, return 500 `INTERNAL_ERROR`. With 8-char base62 (~218T combinations) two consecutive collisions are vanishingly unlikely; not worth a more complex retry loop.

### Idempotency

For each row independently:
1. If `client.tms_client_id` is non-null → leave it, mark `was_generated=false`.
2. Else → generate, assign, save `update_fields=["tms_client_id"]`, mark `was_generated=true`.

Same logic for `project.tms_project_id`. The two decisions are independent — a partially-tagged tenant on entry is permitted and will be completed by this call.

### Transaction boundary

Wrap the read + (optional) writes in a single `transaction.atomic()` block so a project-client mismatch detected mid-flight doesn't leave us with one side tagged and the other not. The two writes (client + project) commit together or not at all.

### Project↔client consistency check

After resolving both rows (and before any write), check:

```python
if project.client is None or project.client.client_id != client.id:
    return error_response(409, "PROJECT_CLIENT_MISMATCH", ...)
```

Mirrors the rule `MEditorJobCreateView` already enforces. `Project.client` is an FK to `ClientProfile`, which has a `client` FK back to `Client` — same two-hop pattern used elsewhere in the M-Editor flow.

### Files to change

| File | Change |
|---|---|
| `backend/apps/mqm_editor/views.py` | Add `MEditorTestTagTenantView` (~80 lines including swagger). Sits alongside `MEditorDemoFullFlowView` at the bottom of the file. |
| `backend/apps/mqm_editor/serializers.py` | Add `TagTenantRequestSerializer` (two `IntegerField`s, both required, `min_value=1`). Response uses a plain dict — too small to be worth a serializer. |
| `backend/apps/mqm_editor/urls.py` | Add `path("_test/tag-tenant/", MEditorTestTagTenantView.as_view(), name="test_tag_tenant")` next to the existing `_demo/run-full-flow/` route. |
| `backend/apps/mqm_editor/tests/test_endpoints.py` | Add 4 tests (see "Test cases" below). |
| `backend/apps/mqm_editor/CLAUDE.md` | Add a one-paragraph entry to the "Bonus" section alongside `_demo/run-full-flow/`. Mark it test-only. |

### Files NOT changed

- No model changes. `Client.tms_client_id` and `Project.tms_project_id` already exist with the right shape, indexes, and constraints — see `apps/clients/models.py:41` and `apps/projects/models.py`.
- No migration. Schema is unchanged.
- No new app. Lives in `apps/mqm_editor/` per its "owns no models, owns the tms_*_id semantics" pattern (CLAUDE.md rule #14).

## Auth posture

`authentication_classes = []` + `permission_classes = [AllowAny]`, same as every other M-Editor endpoint (CLAUDE.md rule #1). The `_test/` URL prefix is the convention for "utility, not part of the Argos contract." No settings flag — relies on the `_test/` naming to communicate intent.

## Test cases

In `apps/mqm_editor/tests/test_endpoints.py`:

1. **Happy / both generated** — fresh Client + Project (no `tms_*_id` set), POST → 200 with two non-null `tms_*_id` values, both `was_generated=true`. Re-read DB → values match the response.
2. **Idempotent re-call** — call #1 twice. Second call returns identical `tms_*_id` values with `was_generated=false` on both. DB values unchanged across the two calls.
3. **Unknown client** — Client doesn't exist → 404 `UNKNOWN_CLIENT_ID`, no DB writes.
4. **Project-client mismatch** — Project belongs to a different client → 409 `PROJECT_CLIENT_MISMATCH`, no DB writes.

Two cheap-to-add bonus cases (judgment call during implementation — add if they fit naturally):

5. **Partial pre-existing state** — Client already tagged, Project not. Response: client has `was_generated=false`, project has `was_generated=true`. DB confirms.
6. **Invalid body** — non-integer `client_id` → 400 `INVALID_REQUEST_BODY`.

## Risks & tradeoffs

| Risk | Mitigation |
|---|---|
| **Public endpoint that modifies tenant identity** can be called by anyone who reaches the staging URL. | Acceptable for Phase 1 — matches the rest of the M-Editor surface. If misused, an operator can null out the `tms_*_id` values from Django shell. Real customers' `tms_*_id` values are normally set deliberately, not via this endpoint. |
| **`meditor-c-` / `meditor-p-` prefix** could clash with a real Argos-supplied value of the same shape. | Argos's values use underscores (e.g. `argos_client_1`); ours use hyphens. Different namespace by convention. Documented in the spec. |
| **Idempotency means an operator can't easily "re-roll" a tag**. | Out of scope. If needed, manual Django shell: `client.tms_client_id = None; client.save(update_fields=["tms_client_id"])`. Document this in CLAUDE.md. |
| **No rate-limiting** on a public mutating endpoint. | Same posture as the rest of the M-Editor public surface. Phase-2 throttling will pick this up alongside the others. |

## Out of scope

- Body-supplied `tms_*_id` values.
- Bulk variant.
- "Untag" / delete endpoint.
- Auth or settings-flag gating.
- Argos-side spec / `Api List.yml` update — this is a test endpoint, not part of the contract.

## Approval

- Design approved by Jerry on 2026-05-22 (this conversation).
- Q&A:
  - **Value source:** Auto-generated by server.
  - **Re-provision behavior:** Idempotent — return existing values, never overwrite.
  - **Auth:** Public / no auth, same as other M-Editor endpoints.

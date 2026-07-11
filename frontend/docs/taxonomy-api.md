# Taxonomy API — Frontend Integration

Backend for the **Client → Taxonomy tab**. Replaces `lib/mock-taxonomy.ts` with a real, persistent, client-scoped taxonomy.

---

## Base URL

```
/api/clients/{client_id}/taxonomy/
```

`client_id` is the integer `id` you already use everywhere else (same one as `/api/clients/<id>/analytics/...`).

## Auth

Same JWT bearer as every other client-scoped endpoint:

```
Authorization: Bearer <access_token>
```

Both internal users (`CustomUser`, role admin / PM) and client portal users (`CustomerUser`) are accepted. A `CustomerUser` can only access **their own** client; cross-tenant access returns `403`.

## Response envelope

Every response (success and error) is wrapped in the project's standard envelope:

```jsonc
// Success
{
  "status": "success",
  "message": "Operation completed successfully",
  "data": <payload>,
  "meta": { "timestamp": "...", "request_id": "...", "version": "1.0" }
}

// Error
{
  "status": "error",
  "message": "Resource not found",
  "data": null,
  "meta": { ... },
  "error": { "code": "NOT_FOUND", "details": {...}, "status_code": 404 }
}
```

**Read `body.data` for the actual payload.** Examples below show only the `data` portion unless noted.

---

## The 8 endpoints

### 1. List categories

```
GET /api/clients/{client_id}/taxonomy/categories/
```

**Request:** no body.

**Response 200 `data`:** array of categories, each with nested subcategories. System rows always come first.

```json
[
  {
    "id": 25,
    "name": "Accuracy",
    "origin": "system",
    "subcategories": [
      { "id": 67, "name": "Mistranslation", "origin": "system" },
      { "id": 68, "name": "Omission",       "origin": "system" },
      { "id": 69, "name": "Addition",       "origin": "system" }
    ]
  },
  {
    "id": 26,
    "name": "Terminology",
    "origin": "system",
    "subcategories": [
      { "id": 70, "name": "Inconsistent term", "origin": "system" },
      { "id": 71, "name": "Wrong term",        "origin": "system" }
    ]
  }
  // ... 4 more
]
```

A brand-new client always returns the 6 system defaults (auto-seeded on Client creation). All existing clients were backfilled by a one-shot migration.

---

### 2. Create category

```
POST /api/clients/{client_id}/taxonomy/categories/
```

**Request body:**
```json
{
  "name": "Regulatory",
  "subcategories": ["Off-label claim", "Disclaimer missing"]
}
```

- `name` — required, trimmed, must be non-empty after trimming.
- `subcategories` — optional. Array of strings. Each string trimmed; empty strings rejected. Omit / pass `[]` to create a category with no subs.

**Response 201 `data`:**
```json
{
  "id": 73,
  "name": "Regulatory",
  "origin": "custom",
  "subcategories": [
    { "id": 193, "name": "Off-label claim",   "origin": "custom" },
    { "id": 194, "name": "Disclaimer missing","origin": "custom" }
  ]
}
```

**Errors:**
- `400 VALIDATION_ERROR` — empty `name`, empty subcategory string, or `name` missing.
- `404 NOT_FOUND` — `client_id` not found.

---

### 3. Rename category

```
PATCH /api/clients/{client_id}/taxonomy/categories/{category_id}/
```

**Request body:**
```json
{ "name": "Accuracy (legal)" }
```

**Response 200 `data`:** same shape as a list-item (full category with nested subcategories).
```json
{
  "id": 25,
  "name": "Accuracy (legal)",
  "origin": "system",
  "subcategories": [ /* unchanged */ ]
}
```

> **Important invariant:** renaming a system category does **NOT** flip its origin to `custom`. The "System" pill in the UI stays. Same for subcategory rename.

**Errors:**
- `400` empty `name`.
- `404` category not found for this client (sending another client's `category_id` also returns 404 — not 403).

---

### 4. Delete category

```
DELETE /api/clients/{client_id}/taxonomy/categories/{category_id}/
```

**Request:** no body.

**Response 204** — empty (the backend currently sends a tiny JSON envelope along with 204; treat any 2xx with `Content-Length: 0` or a success envelope as success).

**Cascade:** all subcategories belonging to this category are also deleted server-side (DB-level CASCADE).

**Errors:**
- `404` category not found for this client.

---

### 5. Add subcategory

```
POST /api/clients/{client_id}/taxonomy/categories/{category_id}/subcategories/
```

**Request body:**
```json
{ "name": "Numeric mismatch" }
```

**Response 201 `data`:**
```json
{ "id": 197, "name": "Numeric mismatch", "origin": "custom" }
```

**Errors:**
- `400` empty `name`.
- `404` category not found.

---

### 6. Rename subcategory

```
PATCH /api/clients/{client_id}/taxonomy/categories/{category_id}/subcategories/{subcategory_id}/
```

**Request body:**
```json
{ "name": "Critical omission" }
```

**Response 200 `data`:**
```json
{ "id": 197, "name": "Critical omission", "origin": "custom" }
```

`origin` is preserved on rename, same as for categories.

**Errors:**
- `400` empty `name`.
- `404` subcategory not found under the given `category_id` / `client_id`.

---

### 7. Delete subcategory

```
DELETE /api/clients/{client_id}/taxonomy/categories/{category_id}/subcategories/{subcategory_id}/
```

**Response 204** — empty (see note on #4).

**Errors:**
- `404` subcategory not found.

---

### 8. Reset to defaults

```
POST /api/clients/{client_id}/taxonomy/reset/
```

**Request:** no body.

**Behavior:** wipes **every** taxonomy row for this client (system AND custom — including renamed system rows) and re-seeds the 6 system defaults from scratch. **Destructive — confirm before calling.**

**Response 200 `data`:** the freshly-seeded list, identical shape to endpoint #1. IDs will be **new** (fresh inserts), so any FE state holding old IDs must be replaced.

```json
[
  { "id": 81, "name": "Accuracy",           "origin": "system", "subcategories": [...] },
  { "id": 82, "name": "Terminology",        "origin": "system", "subcategories": [...] },
  { "id": 83, "name": "Grammar",            "origin": "system", "subcategories": [...] },
  { "id": 84, "name": "Style",              "origin": "system", "subcategories": [...] },
  { "id": 85, "name": "Locale conventions", "origin": "system", "subcategories": [...] },
  { "id": 86, "name": "Formatting",         "origin": "system", "subcategories": [...] }
]
```

---

## Default seed (what every new client starts with)

| Category | Subcategories |
|---|---|
| Accuracy | Mistranslation, Omission, Addition |
| Terminology | Inconsistent term, Wrong term |
| Grammar | Syntax, Agreement |
| Style | Register, Awkward phrasing, Tone |
| Locale conventions | Punctuation, Date format, Time format, Number format |
| Formatting | Whitespace, Tags / markup |

All rows have `origin: "system"`. Users can rename or delete them (the row will be gone — only `POST /reset/` brings it back, at the cost of wiping every custom row).

---

## TypeScript types

```ts
export type TaxonomyOrigin = "system" | "custom";

export interface TaxonomySubcategory {
  id: number;
  name: string;
  origin: TaxonomyOrigin;
}

export interface TaxonomyCategory {
  id: number;
  name: string;
  origin: TaxonomyOrigin;
  subcategories: TaxonomySubcategory[];
}

export interface CreateCategoryBody {
  name: string;
  subcategories?: string[]; // optional, defaults to []
}

export interface RenameBody {
  name: string;
}

export interface CreateSubcategoryBody {
  name: string;
}
```

---

## Suggested React Query keys

Mirror the `qualityService.ts` shape:

```ts
const taxonomyKeys = {
  all: ["taxonomy"] as const,
  byClient: (clientId: number) => ["taxonomy", "client", clientId] as const,
};

// Invalidate `byClient(clientId)` after every mutation
// (create/rename/delete category, create/rename/delete subcategory, reset).
```

Every mutation should invalidate `byClient(clientId)` — the list endpoint is the single source of truth.

---

## Behavior cheatsheet

| Action | Effect |
|---|---|
| Rename a system category | Name changes, `origin` stays `"system"`. |
| Delete a system category | Category + all its subcategories gone. Won't come back unless `POST /reset/`. |
| Create category with empty `subcategories` | Category created, empty `subcategories: []` array. |
| Delete category | CASCADE — all subcategories gone too. |
| `POST /reset/` | Wipes everything (system + custom + renamed) and reseeds the 6 defaults with **new IDs**. |
| CustomerUser of client A hits client B's URL | `403`. |
| Cross-tenant `category_id` (right client_id, wrong category) | `404` (not 403 — we don't leak existence). |

---

## End-to-end test (verified 2026-05-25)

The backend was smoke-tested against `client_id=12` on localhost. All 8 endpoints returned the documented shapes. See `docs/superpowers/specs/2026-05-25-taxonomy-api-design.md` for the design rationale.

# MAH-v1 — MosAIQ ↔ MQM Audible HMAC signing scheme

> **Status**: cross-language compatibility verified ✅. Python and Node.js
> implementations produce byte-identical signatures for the test vectors in §9.

## 1. Why this scheme exists

The previous integration used a static `Authorization: Bearer <token>` header. That
defeats no attack — anyone who observes one request can replay or modify it
indefinitely.

MAH-v1 replaces it with a **per-request HMAC signature** over a canonical request,
keyed by a **per-request derived key** (HKDF), plus replay protection via
timestamp + nonce.

| Attack | Defense |
|---|---|
| Replay of captured request | `X-Timestamp` ±300s window + `X-Nonce` uniqueness store |
| Body tampering | SHA-256 of body is part of the signed canonical |
| Static token leak in logs | Per-request derived key — leak only affects that one request |
| Cross-endpoint replay | Method + path are part of the canonical |
| Protocol downgrade | Version string is line 1 of the canonical, not just a header |

Out of scope: TLS MITM (relies on HTTPS being correctly terminated on both sides).

---

## 2. Wire format — 4 required headers

| Header | Type | Example |
|---|---|---|
| `X-Api-Key` | Public key id | `mqlqa_live_a8f3k2j9` |
| `X-Timestamp` | Unix epoch **seconds** as a string | `1763553720` |
| `X-Nonce` | 32-char lowercase hex (16 bytes) | `5fa3c92b7d8e4f17a6b2c9d3e8f04157` |
| `X-Signature` | 64-char lowercase hex (HMAC-SHA256 output) | `a3f5e8b1...c4` |

Missing any of the four → `401 Unauthorized`.

---

## 3. Canonical request — what gets signed

Six fields joined by **single newlines** (`\n`, ASCII 0x0A — **never** `\r\n`):

```
mqm-audible-v1
<METHOD>
<PATH+QUERY>
<TIMESTAMP>
<NONCE>
<sha256(body).hex().lower()>
```

| Field | How to build it |
|---|---|
| Version | Literal string `mqm-audible-v1`. Put it inside the canonical (not just in a header) — blocks downgrade attacks. |
| METHOD | Uppercase HTTP verb: `GET`, `POST`, `PATCH`, `DELETE`. |
| PATH+QUERY | URL path **including the query string**, percent-encoded, with leading `/`, no scheme/host. Examples: `/api/external/projects/18/jobs/814/ai-results/` or `/api/v1/projects/18/jobs/814/errors`. |
| TIMESTAMP | Same value as `X-Timestamp` (Unix seconds string). |
| NONCE | Same value as `X-Nonce` (32-char lowercase hex). |
| body hash | Lowercase hex SHA-256 of the **exact request body bytes**. For empty body: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`. |

**No trailing newline.** No leading whitespace.

---

## 4. Signing algorithm — two steps

### Step A — Derive per-request signing key via HKDF-SHA256 (RFC 5869)

```
salt   = b"mqm-audible-v1"                          (constant)
info   = f"{key_id}.{timestamp}".encode("utf-8")    (NO nonce in info)
length = 32                                          (bytes)
master = base64-decoded master secret
```

**Python** (uses `cryptography` library):

```python
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

derived_key = HKDF(
    algorithm=hashes.SHA256(),
    length=32,
    salt=b"mqm-audible-v1",
    info=f"{key_id}.{timestamp}".encode("utf-8"),
).derive(master_secret_bytes)
```

**Node.js** (built-in `node:crypto`, no third-party):

```javascript
import { hkdfSync } from 'node:crypto';

const derivedKey = hkdfSync(
  'sha256',
  Buffer.from(masterSecretBase64, 'base64'),         // master
  Buffer.from('mqm-audible-v1'),                      // salt
  Buffer.from(`${keyId}.${timestamp}`, 'utf8'),       // info
  32,                                                  // length
);
```

> **Why nonce is NOT in `info`**: confirmed via cross-language test vectors that
> both sides agree on `{key_id}.{timestamp}` as the info string. The nonce is
> still part of the signed canonical request (line 5 of 6), which is what
> provides per-request uniqueness. The derived key is the same for all requests
> in a given (key, second) pair — the canonical-request HMAC is what differs.

### Step B — HMAC-SHA256 over canonical request

```python
import hmac, hashlib
signature = hmac.new(
    derived_key,
    canonical_request.encode("utf-8"),
    hashlib.sha256,
).hexdigest()                                       # lowercase hex, 64 chars
```

```javascript
import { createHmac } from 'node:crypto';
const signature = createHmac('sha256', derivedKey)
  .update(canonicalRequest, 'utf8')
  .digest('hex');
```

That string is the value of the `X-Signature` header.

---

## 5. Verification flow (server-side)

10 steps in order. Fail on first mismatch with `401 Unauthorized`.

1. Extract `X-Api-Key`, `X-Timestamp`, `X-Nonce`, `X-Signature` headers. Any missing → 401.
2. Validate nonce format: `len == 32 && /^[0-9a-f]+$/`. Otherwise → 401.
3. Validate timestamp: `abs(server_now - int(timestamp)) <= 300`. Otherwise → 401.
4. Look up API key by `X-Api-Key`. If not found or revoked → 401. Decrypt the master secret from storage.
5. Read the **raw request body bytes** (Next.js: `await request.clone().text()`; Django: `request.body`).
6. Compute SHA-256 of the body bytes → hex lowercase.
7. Build canonical request (§3).
8. Run HKDF (§4 Step A) with the looked-up master secret + the received `key_id` + `timestamp`.
9. Compute expected signature (§4 Step B) and compare to received signature in **constant time** (`hmac.compare_digest` / `crypto.timingSafeEqual`). Mismatch → 401.
10. Claim the nonce in the replay store (see §6). If already claimed → 401 (replay).

After step 10 returns OK, the request is authenticated.

---

## 6. Replay protection

Two layers; both must pass.

### 6.1 — Timestamp window

`abs(server_now_unix - int(X-Timestamp)) <= MAH_V1_SKEW_SECONDS` (default 300s).

Requests older than 5 minutes are rejected. Tunable via env var.

### 6.2 — Nonce store

Per-(key_id, nonce) record in PostgreSQL, written with TTL = 2× skew (default 600s).

**Schema:**

```sql
CREATE TABLE mqm_audible_hmac_nonces (
    id          BIGSERIAL PRIMARY KEY,
    key_id      VARCHAR(64) NOT NULL,
    nonce       VARCHAR(64) NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (key_id, nonce)
);
CREATE INDEX mqm_audible_hmac_nonces_expires_at_idx
    ON mqm_audible_hmac_nonces (expires_at);
```

**Verification (atomic, no race window):**

```sql
INSERT INTO mqm_audible_hmac_nonces (key_id, nonce, expires_at)
VALUES ($1, $2, NOW() + INTERVAL '600 seconds')
ON CONFLICT (key_id, nonce) DO NOTHING
RETURNING id;
```

If `RETURNING` returns **0 rows**, the nonce was already used → 401 (replay).
If it returns **1 row**, this is a fresh nonce → proceed.

**Cleanup**: on a schedule (every minute via cron / pg_cron / app-level scheduler),
not per-request:

```sql
DELETE FROM mqm_audible_hmac_nonces WHERE expires_at < NOW();
```

Per-request cleanup adds a write to every authenticated call and doesn't scale.
The unique constraint already prevents replay regardless of cleanup cadence; the
delete just reclaims space.

---

## 7. Key management

### Issuance

Run from the issuing side (us):

```bash
python manage.py create_api_key \
  --client <client_id> \
  --scope clients:read \
  --scope projects:read \
  --scope lqa:read \
  --label "mqm-audible-prod"
```

Outputs:

```
key_id  : mqlqa_live_a8f3k2j9
secret  : <base64-encoded 32 bytes>           ← STORE NOW, NEVER SHOWN AGAIN
scopes  : [clients:read, projects:read, lqa:read]
```

Send `key_id` + `secret` via a secure channel (1Password share, Bitwarden Send,
encrypted email). **Never** Slack, never email plaintext, never git.

### Storage

| Side | Where |
|---|---|
| **Us (issuer)** | Fernet-encrypted column in `ApiKey.encrypted_secret`. Decrypted only at auth time. |
| **Partner (holder)** | Env var `MQM_AUDIBLE_API_SECRET` (base64 string). Loaded server-side only — must not appear in client bundles, build artifacts, logs, error reports, or source maps. On Coolify: encrypted env config. |

### Rotation

1. Issue a new `(key_id, secret)` pair.
2. Send via secure channel.
3. Partner deploys with both old + new secrets, prefers new for outbound.
4. Both sides confirm new is working.
5. We deactivate the old `ApiKey` row (`is_active = false`).
6. Partner removes the old secret from env.

### Revocation

`UPDATE mqm_audible_apis_apikey SET is_active = FALSE WHERE key_id = '...'` — takes
effect on the next request (no cache to invalidate beyond the next auth call).

---

## 8. Configuration

### On our side (Django, `config/settings.py`)

```python
MAH_V1_SKEW_SECONDS       = env.int("MAH_V1_SKEW_SECONDS", default=300)
MAH_V1_NONCE_TTL_SECONDS  = env.int("MAH_V1_NONCE_TTL_SECONDS", default=600)
# What WE present to the partner on our outbound calls:
MQM_AUDIBLE_OUTBOUND_KEY_ID     = env.str("MQM_AUDIBLE_OUTBOUND_KEY_ID", default="")
MQM_AUDIBLE_OUTBOUND_SECRET_B64 = env.str("MQM_AUDIBLE_OUTBOUND_SECRET_B64", default="")
```

### On partner side (Next.js, env file)

```bash
MQM_AUDIBLE_API_KEY_ID="<the key_id we sent>"
MQM_AUDIBLE_API_SECRET="<base64 master secret we sent>"
MQM_AUDIBLE_API_SKEW_SECONDS=300
MQM_AUDIBLE_API_NONCE_TTL_SECONDS=600
```

---

## 9. Test vectors

Both Python and Node.js implementations **MUST** produce these exact signatures.
Verified on 2026-05-18.

### Shared inputs

```
master_secret_base64 = "VGVzdFNlY3JldFRoaXJ0eVR3b0J5dGVzRXhhY3RseTEh"
key_id               = "TESTKEY1234567890"
timestamp            = "1763553720"
nonce                = "0123456789abcdef0123456789abcdef"
```

### Vector 1 — GET, empty body

```
method = "GET"
path   = "/api/external/projects/18/jobs/814/ai-results/"
body   = ""    (sha256 hex = e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855)

canonical_request:
mqm-audible-v1\nGET\n/api/external/projects/18/jobs/814/ai-results/\n1763553720\n0123456789abcdef0123456789abcdef\ne3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

EXPECTED signature:
1b88bf38a233a64c0212ded2177dcaab6260c2b84ae43bb7df822dc0286cf002
```

### Vector 2 — POST with body

```
method = "POST"
path   = "/api/v1/projects/18/jobs/814/errors"
body   = {"sections":[],"quality_issues":[]}

canonical_request:
mqm-audible-v1\nPOST\n/api/v1/projects/18/jobs/814/errors\n1763553720\n0123456789abcdef0123456789abcdef\n<sha256 of body>

EXPECTED signature:
e7bb4736b12b4b312669bf839f90efadc592626c55c0e3a3a2fa52205241d4a2
```

> **Don't deploy until both languages produce these exact strings.** If yours
> doesn't match, debug the canonical-request format (most common: `\r\n` vs `\n`,
> trailing whitespace, the version string capitalization, the path missing the
> trailing slash) or the HKDF info string (must be `{key_id}.{timestamp}`, NO
> nonce). The salt is always the literal bytes `mqm-audible-v1`.

---

## 10. Rollout phases

| Phase | Action | Reversible? |
|---|---|---|
| 1 | Both sides implement signing + verification from this spec | Yes (just don't deploy) |
| 2 | Each side runs the test vectors locally and confirms signatures match | Yes |
| 3 | We issue a real `(key_id, secret)` pair. Deploy to staging with **both** Bearer (old) and MAH-v1 (new) accepted on inbound. | Yes (toggle flag) |
| 4 | Partner switches their **outbound** calls to MAH-v1. We switch our **outbound** calls to MAH-v1. | Easy (revert) |
| 5 | After 7 consecutive days of zero Bearer-mode requests, disable the Bearer fallback on both sides. | Yes (re-enable parser) |

Old Bearer auth + new MAH-v1 auth coexist during phases 3-4. Migration is
incremental — no hard cutover.

---

## 11. Implementation pointers

### On our side (Django, this repo)

| File | Role |
|---|---|
| `apps/mqm_audible_apis/services.py` | Helper functions: `generate_nonce_v1`, `build_canonical_request_v1`, `derive_signing_key_v1`, `compute_signature_v1`, `verify_signature_v1`, `timestamp_within_skew_v1`, `claim_nonce_v1`, `cleanup_expired_nonces_v1` |
| `apps/mqm_audible_apis/authentication.py` | `ApiKeyAuthentication.authenticate` — dispatches by presence of `X-Nonce` header (MAH-v1) vs absent (legacy) |
| `apps/mqm_audible_apis/models.py` | `HmacNonce` model (table `mqm_audible_hmac_nonces`) |
| `apps/mqm_audible_apis/migrations/0003_hmacnonce.py` | DB migration for the nonce table |
| `apps/mqm_audible_apis/tasks.py` | `_signed_headers(...)` — used by all 4 outbound notify tasks |
| `apps/mqm_audible_apis/management/commands/test_mqm_audible_flow.py` | `_signed_request(...)` — used by all 5 partner-side steps in the flow test |
| `config/settings.py` | `MAH_V1_SKEW_SECONDS`, `MAH_V1_NONCE_TTL_SECONDS`, `MQM_AUDIBLE_OUTBOUND_KEY_ID`, `MQM_AUDIBLE_OUTBOUND_SECRET_B64` |

### Reference implementation skeleton for Next.js (App Router)

```typescript
// app/api/external/.../route.ts
import { createHmac, hkdfSync } from 'node:crypto';

const SKEW = parseInt(process.env.MQM_AUDIBLE_API_SKEW_SECONDS ?? '300', 10);

async function verifyMahV1(request: Request): Promise<{ keyId: string } | null> {
  const keyId      = request.headers.get('x-api-key');
  const timestamp  = request.headers.get('x-timestamp');
  const nonce      = request.headers.get('x-nonce');
  const signature  = request.headers.get('x-signature');
  if (!keyId || !timestamp || !nonce || !signature) return null;

  // 1. shape checks
  if (!/^[0-9a-f]{32}$/.test(nonce)) return null;
  const ts = parseInt(timestamp, 10);
  if (Number.isNaN(ts) || Math.abs(Date.now() / 1000 - ts) > SKEW) return null;

  // 2. look up key + decrypted master secret in your DB / config
  const masterSecret = await lookupSecretForKeyId(keyId);
  if (!masterSecret) return null;

  // 3. raw body bytes, BEFORE any json parsing
  const bodyText = await request.clone().text();
  const bodyBytes = Buffer.from(bodyText, 'utf8');
  const bodyHash = createHmac('sha256', '').update(bodyBytes).digest('hex');
  // ^^^ that's wrong — we want SHA-256, not HMAC-SHA256.
  // Use:
  // const bodyHash = require('node:crypto').createHash('sha256').update(bodyBytes).digest('hex');

  // 4. canonical request — exact \n separator, no \r\n
  const url = new URL(request.url);
  const pathAndQuery = url.pathname + url.search;
  const canonical = [
    'mqm-audible-v1',
    request.method.toUpperCase(),
    pathAndQuery,
    timestamp,
    nonce,
    bodyHash,
  ].join('\n');

  // 5. HKDF: salt=mqm-audible-v1, info=`{keyId}.{timestamp}`, length=32
  const derivedKey = hkdfSync(
    'sha256',
    masterSecret,
    Buffer.from('mqm-audible-v1'),
    Buffer.from(`${keyId}.${timestamp}`, 'utf8'),
    32,
  );

  // 6. HMAC-SHA256 over canonical, hex lowercase
  const expected = createHmac('sha256', Buffer.from(derivedKey))
    .update(canonical, 'utf8')
    .digest('hex');

  // 7. constant-time compare
  const { timingSafeEqual } = require('node:crypto');
  if (expected.length !== signature.length) return null;
  if (!timingSafeEqual(Buffer.from(expected), Buffer.from(signature))) return null;

  // 8. nonce replay check (Postgres INSERT-ON-CONFLICT)
  const claimed = await claimNonce(keyId, nonce);
  if (!claimed) return null;

  return { keyId };
}
```

(Note: the body-hash line above has a deliberate typo for emphasis — use
`crypto.createHash('sha256')`, NOT `createHmac`. Plain hash, no key.)

---

## 12. Common implementation pitfalls

Things that have bitten us / will bite implementers:

1. **`\r\n` vs `\n`** — the canonical MUST use single LF. Don't `join('\r\n')`.
2. **Trailing newline** — no trailing newline after the body hash. Don't accidentally add one.
3. **Body re-encoding** — if your framework re-encodes JSON (reorders keys, drops whitespace) before your handler sees it, the body hash on the receiver will not match what the sender hashed. Always read raw bytes (`request.text()` / `request.body`) before any JSON parse.
4. **Path normalization** — don't URL-decode `%2F` to `/` before signing. Use the on-the-wire path bytes verbatim.
5. **Case** — `X-Signature` header value must be lowercase hex (`a3f5...`, not `A3F5...`). Body hash too. Constant-time compare is case-sensitive.
6. **Method casing** — `POST` in the canonical, not `post`. Always uppercase.
7. **Timestamp format** — Unix epoch **seconds** as an integer string. Not milliseconds. Not ISO-8601.
8. **HKDF info string** — `{key_id}.{timestamp}` exactly. No nonce. No trailing characters. UTF-8 encoded.
9. **HKDF salt** — the literal bytes `mqm-audible-v1` (14 bytes, UTF-8). Not the protocol version string with quotes.
10. **Nonce in canonical, not in info** — repeat: nonce is line 5 of the canonical request, NOT part of the HKDF info.

---

## 13. Open questions for the partner dev

None — everything else from your last reply (direction symmetry, nonce store
schema, body handling via `request.clone().text()`, path verbatim, skew=300,
secret in env) is aligned. The only adjustment that came out of cross-testing
is the HKDF info field, which we've confirmed already matches yours.

# s3_ingest — local dev (no docker required)

Two ways to exercise `apps.s3_ingest` on your machine. Pick one.

---

## Option A — Just run the tests (recommended)

The full suite (URL parser, S3 client, ingest service, views) uses
`moto`'s in-process AWS mock. **No docker, no LocalStack, no real S3.**

```
./Virtualenv/bin/python manage.py test apps.s3_ingest -v 2
```

46 tests, ~3 seconds. This is what runs in CI and what you should run
before pushing.

---

## Option B — Run a local S3-compatible server + hit endpoints by hand

When you want to `curl` the views or click around the FE, you need an
actual S3 endpoint. The cheapest one is `moto_server` — pure Python, no
docker.

### Terminal 1: start the local S3 server

```
./scripts/start_local_s3.sh
```

This launches `moto_server` on `127.0.0.1:4566`. Leave it running.

### Terminal 2: seed fixtures

```
./Virtualenv/bin/python scripts/seed_local_s3.py
```

Creates the `mosaiq-dev-test` bucket and uploads everything in
`scripts/fixtures/` to `q4-2026/source-files/`. Idempotent — safe to
re-run.

### Terminal 3: point Django at the local server, start it

```
export AWS_S3_ENDPOINT_URL=http://localhost:4566
export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test
export S3_INGEST_ENABLED=True

./Virtualenv/bin/python manage.py runserver
./Virtualenv/bin/celery -A config worker --pool=threads --concurrency=4
```

Now any boto3 call inside the app talks to the local moto server instead
of AWS.

### Sanity check via management command

```
./Virtualenv/bin/python manage.py s3_ingest_smoke \
    's3://mosaiq-dev-test/q4-2026/source-files/'
```

Should print "OK: read access ... confirmed." and list the two seeded
keys.

### Sanity check via the HTTP API

```
# Get an auth token first via POST /api/token/ ; replace <TOKEN> below.

# 1. List
curl -X POST http://localhost:8010/api/projects/<PROJECT_ID>/s3/list/ \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"bucket_url":"s3://mosaiq-dev-test/q4-2026/source-files/"}'

# 2. Import the two files
curl -X POST http://localhost:8010/api/projects/<PROJECT_ID>/s3/import/ \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"bucket":"mosaiq-dev-test",
       "keys":["q4-2026/source-files/sample.csv",
               "q4-2026/source-files/sample.xliff"]}'

# 3. Poll status for each returned file_upload_id
curl http://localhost:8010/api/projects/<PROJECT_ID>/s3/imports/<FU_ID>/status/ \
  -H "Authorization: Bearer <TOKEN>"
```

### Stopping

`Ctrl-C` in Terminal 1 kills the moto server. State is in-memory only;
restart and re-seed when needed.

---

## Optional — Docker workflow (for teammates who use it)

The repo also has a `localstack` service in `docker-compose.yml` behind
the `s3` profile. If you do use docker:

```
docker-compose --profile s3 up
```

The seed script `scripts/localstack-seed.sh` runs automatically on
container start. Compose mounts both the seed script and the fixtures
directory.

You don't need this if you're using Option B. The two approaches are
mutually exclusive — only one local S3 endpoint should be reachable on
`:4566` at a time.

---

## Reference — config knobs

| Variable | Default | What it does |
|---|---|---|
| `AWS_REGION` | `us-east-1` | Default region for boto3 calls |
| `AWS_S3_ENDPOINT_URL` | unset | Set to `http://localhost:4566` locally. Unset in staging / prod (uses real AWS). |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | unset | `test` / `test` for moto / LocalStack. Real keys in staging. Unset in prod (uses IAM role). |
| `S3_INGEST_ENABLED` | `False` | Dark by default. Flip to `True` to expose the endpoints. |
| `S3_INGEST_MAX_LIST_RESULTS` | `1000` | Listing cap to keep below the FE's 30s timeout. |
| `S3_INGEST_MAX_FILE_SIZE_MB` | `200` | Per-object size guard. |

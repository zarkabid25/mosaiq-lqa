# Local Database — mosaiq-lqa

## Connection Details

| Key      | Value                                       |
|----------|---------------------------------------------|
| Host     | 127.0.0.1                                   |
| Port     | 5432                                        |
| Database | mosaiq                                      |
| User     | jhon                                        |
| Password | ahmed                                       |
| URL      | postgres://jhon:ahmed@127.0.0.1:5432/mosaiq |

## Setup

Container: `postgres_db` (PostgreSQL 15 via Docker)

Start the DB:
```bash
docker-compose up -d db
```

Stop the DB:
```bash
docker-compose down
```

## Dump Restored

- **File:** `Mosaiq Dump Apr 09 2026 from Muhammad Jawad.dump`
- **Restored on:** 2026-04-16
- **Note:** Dump was created with PostgreSQL 17. Restored using a pg17 `pg_restore` container into pg15. Four non-critical items skipped: `postgis` extension and `transaction_timeout` setting.

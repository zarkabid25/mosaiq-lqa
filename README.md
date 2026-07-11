# MosAIQ LQA

A full-stack platform for **Language Quality Assurance (LQA)** and translation project management. It provides project/job workflows for Project Managers, Translators, Reviewers, Arbitrators, Clients, and Vendors, with AI-assisted translation and quality scoring.

---

## Repository Layout

| Path | Description |
|------|-------------|
| [backend/](backend/) | Django + DRF REST API (auth, projects, jobs, LQA, term base, style guide, AI providers, MQM editor). See [backend/README.md](backend/README.md). |
| [frontend/](frontend/) | Next.js / React / TypeScript / Tailwind PM & linguist web app. See [frontend/README.md](frontend/README.md). |
| [moisaq-vendor/](moisaq-vendor/) | Next.js vendor-facing portal. See [moisaq-vendor/README.md](moisaq-vendor/README.md). |
| [nginx/](nginx/) | Reverse-proxy configuration. |
| [DockerSwarm/](DockerSwarm/) | Docker Swarm stack files for `prod` and `test` environments. |
| [scripts/](scripts/) | Utility scripts. |
| [docs/](docs/) & [documents/](documents/) | Architecture notes, feature specs, and design docs. |
| [ext_volume/](ext_volume/) | Bind-mounted volumes for Postgres, Redis, media, static, and per-app migrations. |
| [docker-compose.yml](docker-compose.yml) | Local development stack (Django + Postgres + Redis + Celery). |
| [docker-compose.example.yml](docker-compose.example.yml) | Template with placeholder secrets — copy and customize. |
| [docker-compose.override.yml](docker-compose.override.yml) | Local dev overrides (auto-loaded by Docker Compose). |
| [LOCAL_DB.md](LOCAL_DB.md) | Local Postgres connection details and dump-restore notes. |
| [ANALYTICS_CHANGES.md](ANALYTICS_CHANGES.md) | Analytics-related change log. |

---

## Tech Stack

**Backend**
- Django 4.2+ / Django REST Framework
- PostgreSQL 15
- Redis (cache + Celery broker)
- Celery (async jobs)
- JWT authentication (Simple JWT)
- Swagger / OpenAPI docs

**Frontends**
- Next.js (App Router), React, TypeScript
- Tailwind CSS, Redux Toolkit, React Query

**AI Integrations**
- OpenAI, Anthropic (Claude), Google Gemini, AWS Bedrock

**Infra**
- Docker & Docker Compose (local)
- Docker Swarm (prod / test) — see [DockerSwarm/](DockerSwarm/)
- Nginx reverse proxy

---

## Quick Start (Docker Compose)

### Prerequisites
- Docker Desktop (or Docker Engine + Compose v2)
- Git

### 1. Clone
```bash
git clone https://github.com/zarkabid25/mosaiq-lqa.git
cd mosaiq-lqa
```

### 2. Configure environment
Copy the example file and fill in real values (**never commit real API keys**):
```bash
cp docker-compose.example.yml docker-compose.yml
```
Then edit `docker-compose.yml` (or a `.env` file) and set at minimum:
- `SECRET_KEY`
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY` (any providers you plan to use)

### 3. Build & start the stack
```bash
docker compose up -d --build
```
This starts:
- `db` — PostgreSQL 15
- `redis` — Redis cache / Celery broker
- `web` — Django API on http://localhost:8010
- `celery` — Celery worker

### 4. Run migrations & create a superuser (first run)
```bash
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
```

### 5. Start the frontends (separate terminals)
```bash
cd frontend && npm install && npm run dev        # http://localhost:3000
cd moisaq-vendor && npm install && npm run dev   # http://localhost:3002
```

### 6. Stopping
```bash
docker compose down
```

For local Postgres connection details (host user, dump-restore steps), see [LOCAL_DB.md](LOCAL_DB.md).

---

## Running Services Individually

### Backend only
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 0.0.0.0:8010
```

### Frontend (PM / linguist portal)
```bash
cd frontend
npm install
npm run dev        # http://localhost:3000
```

### Vendor portal
```bash
cd moisaq-vendor
npm install
npm run dev        # http://localhost:3002
```

---

## API

- Base URL: `http://localhost:8010/api/`
- Interactive docs: `http://localhost:8010/swagger/` (when the backend is running)
- Auth: JWT via `POST /api/token/` and `POST /api/token/refresh/`

See [backend/README.md](backend/README.md) for detailed endpoint documentation, roles, and app structure.

---

## Secrets & Configuration

- **Never commit real API keys or credentials.** [docker-compose.yml](docker-compose.yml) and [docker-compose.example.yml](docker-compose.example.yml) ship with placeholder values (`your-openai-api-key-here`, etc.).
- Store real values in an untracked `.env` file or in your deployment secrets manager.
- GitHub push protection is enabled on this repo — pushes containing detected secrets will be rejected.

If a secret is ever committed, **rotate it immediately** at the provider's dashboard before doing anything else.

---

## Deployment

Production and staging deployments use Docker Swarm. Stack files, volume bindings, and environment templates live in:
- [DockerSwarm/prod/](DockerSwarm/prod/)
- [DockerSwarm/test/](DockerSwarm/test/)
- [DockerSwarm/bindings_folders.sh](DockerSwarm/bindings_folders.sh)

---

## Contributing

1. Create a feature branch off `main`.
2. Keep changes scoped; match existing conventions in the sub-project you're touching (`backend/`, `frontend/`, `moisaq-vendor/`).
3. Run linters/tests locally before pushing:
   - Backend: `python manage.py test`
   - Frontends: `npm run lint`
4. Open a pull request with a clear description and note any UI / API impact.

---

## License

Proprietary — internal project. All rights reserved.

# Task Manager API

[![CI/CD](https://github.com/oflasfar/task-manager-cicd/actions/workflows/ci-cd.yml/badge.svg?branch=main)](https://github.com/oflasfar/task-manager-cicd/actions/workflows/ci-cd.yml)

A small FastAPI + PostgreSQL API with a complete CI/CD pipeline: every push to `main` is
linted, tested, built, scanned, published to GHCR and deployed to a Linux VPS over SSH,
with automatic rollback when the health check fails.

> **Status:** there is no live server. The deployment job is skipped until it is
> [enabled](#4-enable-the-deployment); the deploy and rollback script was tested locally.

## Architecture

```mermaid
flowchart LR
    dev[Developer] -->|push to main| gha

    subgraph gha[GitHub Actions]
        lint[Lint: ruff] --> image[Build + Trivy scan + push]
        test[Test: pytest + PostgreSQL] --> image
        image --> deploy[Deploy over SSH]
    end

    image -->|SHA + latest tags| ghcr[(GHCR)]
    deploy -->|deploy.sh| vps

    subgraph vps[VPS - Docker Compose]
        caddy[Caddy: HTTPS] --> api[FastAPI]
        api --> db[(PostgreSQL)]
    end

    ghcr -->|docker compose pull| vps
    user[Client] -->|HTTPS| caddy
```

## API

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/tasks` | Create a task |
| `GET` | `/tasks` | List tasks (`done`, `limit`, `offset` filters) |
| `GET` | `/tasks/{id}` | Read a task |
| `PATCH` | `/tasks/{id}` | Update some fields |
| `DELETE` | `/tasks/{id}` | Delete a task |
| `GET` | `/health` | `200` if the API can query its database, `503` otherwise |

Interactive documentation is served at `/docs`.

**The API has no authentication**: once deployed, anyone who knows the URL can read and change
tasks. This is a demo; add authentication before storing anything real.

## Run locally

Requires Docker with Compose.

```bash
cp .env.example .env
docker compose up --build -d --wait api
curl http://localhost:8000/health
```

Open <http://localhost:8000/docs>. Stop with `docker compose down` (add `-v` to erase the data).

### Tests and lint

Requires Python 3.12+.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements-dev.txt
docker compose up -d --wait db-test   # throwaway in-memory database on port 5433
pytest                                # fails below 80 % coverage
ruff check . && ruff format --check .
```

### Change a dependency or a model

Direct dependencies are in `requirements*.in`. After an edit, regenerate the lock files with
[pip-tools](https://pip-tools.readthedocs.io), using Python 3.13 like the image:

```bash
pip-compile --generate-hashes --strip-extras requirements.in
pip-compile --generate-hashes --strip-extras requirements-dev.in
```

After changing `app/models.py`, create a migration (a test fails if you forget):

```bash
export DATABASE_URL=postgresql+psycopg://test:test@localhost:5433/test
alembic upgrade head && alembic revision --autogenerate -m "describe the change"
```

## How the pipeline works

Everything is in [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml).

| Job | Pull request | Push to `main` |
| --- | --- | --- |
| `lint`: ruff | ✅ | ✅ |
| `test`: pytest against a PostgreSQL service | ✅ | ✅ |
| `image`: cached build, Trivy scan | ✅ | ✅ |
| `image`: push to GHCR (`<commit SHA>` and `latest`) | – | ✅ |
| `deploy`: SSH, migrate, switch, check, roll back if needed | – | ✅ if enabled |

The scan blocks on HIGH and CRITICAL vulnerabilities that have a fix available.

The deploy job copies the Compose files and `.env` to `~/task-manager` on the server, then runs
[`docker/deploy.sh`](docker/deploy.sh):

1. Pull the image tagged with the commit SHA.
2. Run the database migrations. If they fail, stop: the running version is untouched.
3. `docker compose up -d`, then request `https://DOMAIN/health` through Caddy.
4. On success, remember this image as the last good one. On failure, restart the previous one.
   The pipeline ends red in both failure cases, so a rollback never goes unnoticed.

A rollback restores the image, **not the database schema**. Migrations must stay compatible with
the previous version: for example, stop using a column in one release and drop it in the next.

## Configure the deployment

### 1. Server

- A Linux VPS with Docker and the Compose plugin, and a user allowed to run `docker`.
- A DNS record pointing your domain to the server.
- Ports 22, 80 and 443 (TCP) open, plus 443 (UDP) for HTTP/3.

### 2. Deployment key

Create a key used only for this purpose, and authorize it on the server:

```bash
ssh-keygen -t ed25519 -N "" -C deploy -f ~/.ssh/task_manager_deploy
ssh-copy-id -i ~/.ssh/task_manager_deploy.pub USER@HOST
```

### 3. GitHub Secrets

Add them in **Settings → Secrets and variables → Actions → New repository secret**. Never commit
them or paste them in an issue or a chat.

| Secret | Value |
| --- | --- |
| `SSH_HOST` | Server address |
| `SSH_USER` | Server user |
| `SSH_KEY` | Content of the private key `~/.ssh/task_manager_deploy` |
| `SSH_KNOWN_HOSTS` | Output of `ssh-keyscan HOST`, using the same address as `SSH_HOST` |
| `POSTGRES_USER` | For example `taskmanager` |
| `POSTGRES_PASSWORD` | Output of `openssl rand -hex 32` (hex avoids characters that need escaping) |
| `POSTGRES_DB` | For example `taskmanager` |
| `DATABASE_URL` | `postgresql+psycopg://<user>:<password>@db:5432/<database>`, with the values above |
| `DOMAIN` | For example `tasks.example.com` |

`GITHUB_TOKEN` is provided by GitHub; there is nothing to create for GHCR.

### 4. Enable the deployment

In **Settings → Secrets and variables → Actions → Variables**, create the repository variable
`DEPLOY_ENABLED` with the value `true`. The next push to `main` deploys.

PostgreSQL reads its password only when its volume is first created. To change it later, also run
`ALTER USER` in the database.

## Technical choices

| Choice | Why |
| --- | --- |
| Tests on PostgreSQL, not SQLite | Same engine as production, so no false confidence |
| Alembic migrations, run as a separate step | The schema evolves without data loss, and a failed migration never takes the site down |
| Multi-stage `python:slim` image, non-root, no pip | Small and with little attack surface |
| Allow-list `.dockerignore` | A stray `.env` cannot end up in the image |
| Build once, scan, push that same image | What runs in production is exactly what was scanned |
| Deploy by commit SHA, not `latest` | You know what is running, and rollback is unambiguous |
| Actions pinned to commit SHAs, dependencies to hashes | A hijacked tag or package cannot slip into the pipeline |
| Strict SSH host checking | The pipeline refuses to send secrets to an impostor server |
| Caddy | Obtains and renews HTTPS certificates by itself, with a three-line config |
| Docker Compose rather than Kubernetes | One server and three containers do not need more. The cost is a few seconds of downtime per deployment |

## Layout

```
app/                     FastAPI application
migrations/              Alembic migrations
tests/                   pytest suite
docker/                  Dockerfile, Caddy config, deploy.sh
docker-compose.yml       Local stack
docker-compose.prod.yml  Production stack
.github/workflows/       CI/CD pipeline
```

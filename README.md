# Sentinels of Truth

Live demo: **https://sentinelproof.onrender.com**

Sentinels searches for source evidence and produces a claim assessment, confidence estimate and links to retrieved sources. The reviewer workspace controls whether a verified claim enters the archival workflow. Public verification leaves the database untouched.

## Preview

![Sentinels of Truth — Desktop](docs/screenshots/desktop-home.png)
![Sentinels of Truth — Dark Mode](docs/screenshots/desktop-dark.png)
![Sentinels of Truth — Live Verification](docs/screenshots/desktop-result.png)

## Local setup

Use Python 3.12 and install requirements in a virtual environment. Copy .env.example to .env and set GEMINI_API_KEY. Exa and Tavily are optional alternate search providers. Start the service with python -m uvicorn backend.main:app and open http://127.0.0.1:8000/.

Configure SENTINELS_ADMIN_TOKEN to enable the reviewer workspace. Enter that token in the reviewer form when refreshing records or allowing archival. API clients can use X-Reviewer-Token or Bearer authentication in local mode. Confidence is an estimate from the evaluation workflow.

## Deployment

Build the included Dockerfile. Serve over HTTPS. The public verifier is rate-limited, and archive access requires a separate reviewer token. Supply Gemini and optional search keys through runtime secrets. Set a separate SENTINELS_ADMIN_TOKEN for reviewers. Providers and diagnostics remain server-side. The health endpoint is /api/health.

Mount a durable writable volume at /data for the container's SQLite file. Use a single app instance with this volume and back up the database separately. The local default remains ground_truth.db. To move an existing database, stop the current process, back up the file, and place the copy on the new volume before starting the container. Startup initializes the tables and applies missing SQLite columns.

The API and provider integrations live in backend/. Frontend HTML, styles and browser behavior live in frontend/. Benchmark inputs and historical results are maintained separately under benchmark/.

### Container commands

Set the runtime variables above in an ignored .env file first.

    docker build -t sentinels .
    docker run --rm --env-file .env -p 127.0.0.1:8000:8000 --mount source=sentinels-data,target=/data sentinels

The local port mapping is for manual review. On a hosting service, pass the same variables through the secrets dashboard and terminate HTTPS at the host.

## Deploy directly on a hosting service

Use Python 3.12. Install with pip install -r requirements.txt. Use python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT as the start command on a shell-based host. Set APP_ENV=production, configure provider keys and a reviewer token, and set DATABASE_URL to a PostgreSQL URL or to SQLite on a durable writable volume. Use a single service instance with SQLite. Health path: /api/health.

On Render Free, the default SQLite file lives on an ephemeral filesystem. Set DATABASE_URL to a persistent PostgreSQL service before relying on the reviewer archive. Existing SQLite data requires a separate export and import. Ordinary read-only claim verification can run without a persistent reviewer database. [Render free service limits](https://render.com/docs/free)

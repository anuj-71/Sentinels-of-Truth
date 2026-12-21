# Sentinels of Truth

Live demo: **https://sentinelproof.onrender.com**

Sentinels searches for source evidence and produces a claim assessment, confidence estimate and links to retrieved sources. The website is open to visitors. It saves web sources for repeat checks of the same claim for up to 24 hours and evaluates the evidence each time.

## Preview

![Sentinels of Truth — Desktop](docs/screenshots/desktop-home.png)
![Sentinels of Truth — Dark Mode](docs/screenshots/desktop-dark.png)
![Sentinels of Truth — Live Verification](docs/screenshots/desktop-result.png)

## Local setup

Use Python 3.12 and install requirements in a virtual environment. Copy .env.example to .env and set GEMINI_API_KEY. Exa and Tavily are optional alternate search providers. Start the service with python -m uvicorn backend.main:app and open http://127.0.0.1:8000/.

Confidence is an estimate from the evaluation workflow. The evidence cache uses a digest of the claim with normalized whitespace and does not store the original submission as a cache field. The Ground Truth archive and flagged queue are separate. If needed, configure `SENTINELS_ADMIN_TOKEN` to enable legacy editorial API access for trusted operators.

## Deployment

Build the included Dockerfile. Serve over HTTPS. The public verifier is rate-limited, and archive access requires a separate reviewer token. Supply Gemini and optional search keys through runtime secrets. Set a separate SENTINELS_ADMIN_TOKEN for reviewers. Providers and diagnostics remain server-side. The health endpoint is /api/health.

Mount a durable writable volume at /data for the container's SQLite file. Use a single app instance with this volume and back up the database separately. The local default remains ground_truth.db. To move an existing database, stop the current process, back up the file, and place the copy on the new volume before starting the container. Startup initializes the tables and applies missing SQLite columns.

The API and provider integrations live in backend/. Frontend HTML, styles and browser behavior live in frontend/. Benchmark inputs and historical results are maintained separately under benchmark/.

### Container commands

Set the runtime variables above in an ignored .env file first.

    docker build -t sentinels .
    docker run --rm --env-file .env -p 127.0.0.1:8000:8000 --mount source=sentinels-data,target=/data sentinels

The local port mapping is for manual review. On a hosting service, pass the same variables through the secrets dashboard and terminate HTTPS at the host.

## Deploy on Render without Docker

Use the Python runtime in `render.yaml`. The build command is `pip install -r requirements.txt`. The start command is `python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT`. Set provider keys and a persistent PostgreSQL `DATABASE_URL` in Render's environment settings. Set `SENTINELS_ADMIN_TOKEN` only if the legacy editorial API is needed. The website requires no credentials. `/api/health` checks database access and returns HTTP 503 if its tables cannot be read.

Keep a verified snapshot of any existing archive before replacing the database configuration or restarting the old service. Render Free local files are ephemeral and free Render PostgreSQL expires after 30 days. [Render free service limits](https://render.com/docs/free)

For an archive currently in SQLite, export a consistent backup from the running source database. Run `python -m backend.database.migrate_sqlite path/to/backup.db` to validate the snapshot and count its rows. Configure the target `DATABASE_URL` in your environment and repeat with `--apply` to copy into empty PostgreSQL archive tables. The script verifies the imported rows and aborts if either destination archive table already has data.

After the database is in place, verify a claim with web sources and confirm the response has `evidence_reused: false`. Restart the service, submit the same claim within 24 hours and check that `evidence_reused: true` and the source links match.

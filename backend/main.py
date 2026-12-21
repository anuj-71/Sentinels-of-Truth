from __future__ import annotations

from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
import time
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

from backend.api.routes import router
from backend.database.connection import init_db

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Sentinels of Truth",
    description="Multi-agent claim verification and ground truth archiving pipeline.",
    version="1.0.0",
    lifespan=lifespan,
)

_rate_buckets: dict[str, deque[float]] = defaultdict(deque)
_rate_lock = Lock()
_VERIFY_MAX_REQUESTS = 20
_VERIFY_WINDOW_SECONDS = 60.0


@app.middleware("http")
async def limit_public_verify(request, call_next):
    if request.method == "POST" and request.url.path == "/api/verify":
        forwarded = request.headers.get("X-Forwarded-For", "")
        client_ip = forwarded.split(",")[0].strip() if forwarded else (
            request.client.host if request.client else "unknown"
        )
        now = time.monotonic()
        with _rate_lock:
            bucket = _rate_buckets[client_ip]
            while bucket and now - bucket[0] > _VERIFY_WINDOW_SECONDS:
                bucket.popleft()
            if len(bucket) >= _VERIFY_MAX_REQUESTS:
                return JSONResponse(
                    {"detail": "Too many verification requests. Please wait a moment and retry."},
                    status_code=429,
                )
            bucket.append(now)
    return await call_next(request)


app.include_router(router)

frontend_path = Path(__file__).resolve().parent.parent / "frontend"
if frontend_path.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_path)), name="static")

    @app.get("/")
    def read_root():
        return FileResponse(frontend_path / "index.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)

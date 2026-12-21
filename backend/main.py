from __future__ import annotations

from contextlib import asynccontextmanager
import os
from secrets import compare_digest
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.security.utils import get_authorization_scheme_param
from base64 import b64decode
from binascii import Error as Base64Error
from fastapi.responses import FileResponse, PlainTextResponse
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

access_password = os.getenv("DEPLOY_ACCESS_PASSWORD")
if os.getenv("APP_ENV") == "production" and not access_password:
    raise RuntimeError("Set DEPLOY_ACCESS_PASSWORD before starting Sentinels in production.")


@app.middleware("http")
async def require_deployment_access(request, call_next):
    if not access_password or request.url.path == "/api/health":
        return await call_next(request)
    scheme, value = get_authorization_scheme_param(request.headers.get("Authorization"))
    try:
        authorized = scheme.lower() == "basic" and compare_digest(
            b64decode(value, validate=True), f"sentinels:{access_password}".encode()
        )
    except (Base64Error, ValueError):
        authorized = False
    if authorized:
        return await call_next(request)
    return PlainTextResponse(
        "Sign in to Sentinels of Truth.",
        status_code=401,
        headers={"WWW-Authenticate": 'Basic realm="Sentinels of Truth"'},
    )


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

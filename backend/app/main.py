"""Point d'entrée FastAPI de DocGuard."""
import asyncio
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import admin, analyses, auth, documents
from .core.config import settings
from .core.database import Base, SessionLocal, engine
from .services.core import purge_expired
from .services.seed import seed

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("docguard")


async def _purge_loop():
    while True:
        await asyncio.sleep(3600)
        try:
            with SessionLocal() as db:
                n = purge_expired(db)
                if n:
                    log.info("Rétention : %s document(s) supprimé(s)", n)
        except Exception as exc:  # ne jamais interrompre la boucle
            log.error("purge failed: %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
        purge_expired(db)
    task = asyncio.create_task(_purge_loop())
    yield
    task.cancel()


app = FastAPI(title="DocGuard API", version=settings.engine_version, lifespan=lifespan)

_hits: dict = defaultdict(deque)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # limitation de débit simple par IP (300 requêtes/minute ; 20/minute sur le login)
    ip = request.client.host if request.client else "?"
    if request.url.path.startswith("/api"):
        limit = 20 if request.url.path == "/api/auth/login" else 300
        q = _hits[(ip, limit)]
        t = time.time()
        while q and q[0] < t - 60:
            q.popleft()
        if len(q) >= limit:
            return JSONResponse({"detail": "rate_limited"}, status_code=429)
        q.append(t)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi")):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health():
    from .nlp.ner import engine_name
    from .ocr.engine import ocr_available
    return {"status": "ok", "version": settings.engine_version, "ocr": ocr_available(), "ner": engine_name("fr")}


for r in (auth.router, documents.router, analyses.router, admin.router):
    app.include_router(r)

_front = Path(settings.frontend_dir)
if _front.exists():
    app.mount("/static", StaticFiles(directory=_front), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(_front / "index.html")

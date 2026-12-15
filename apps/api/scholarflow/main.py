from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .core.config import get_settings
from .core.errors import AppError
from .core.logging import configure_logging, get_logger
from .db.session import get_engine
from .routers import auth, courses, insights, study, tutor

log = get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    s = get_settings()
    problems = s.validate_for_prod()
    for p in problems:
        log.warning("config.problem", problem=p)
    if s.env == "prod" and problems:
        raise RuntimeError("Refusing to start with insecure configuration: " + "; ".join(problems))
    log.info("startup", env=s.env, auth=s.auth_mode, llm=s.llm_provider, embeddings=s.embedding_provider, tasks=s.task_mode)
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="ScholarFlow API", version="0.1.0", lifespan=lifespan,
                  docs_url="/docs" if s.env != "prod" else None, redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_list, allow_credentials=False,
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Request-ID"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=rid, path=request.url.path, method=request.method)
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.error("request.unhandled", exc_info=True)
            response = JSONResponse({"error": {"code": "internal_error", "message": "Something went wrong on our side.", "details": None}}, 500)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path != "/health":
            log.info("request", status=response.status_code, ms=round((time.perf_counter() - t0) * 1000, 1),
                     user_id=getattr(request.state, "user_id", None))
        return response

    @app.exception_handler(AppError)
    async def app_error(_: Request, e: AppError):
        headers = {"Retry-After": str(e.details["retry_after"])} if e.code == "rate_limited" and e.details else None
        return JSONResponse({"error": {"code": e.code, "message": e.message, "details": e.details}}, e.status_code, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, e: RequestValidationError):
        fields = [{"field": ".".join(str(x) for x in err["loc"][1:]), "message": err["msg"]} for err in e.errors()]
        return JSONResponse({"error": {"code": "validation_error", "message": "Some fields are invalid.", "details": fields}}, 422)

    @app.get("/health", tags=["meta"])
    def health():
        try:
            with get_engine().connect() as conn:
                conn.execute(text("select 1"))
            return {"status": "ok"}
        except Exception:
            return JSONResponse({"status": "degraded"}, 503)

    for r in (auth.router, courses.router, tutor.router, study.router, insights.router):
        app.include_router(r, prefix="/api")
    _mount_web(app)
    return app


def _mount_web(app: FastAPI) -> None:
    """Serve the built frontend (apps/web/dist) from the API so the whole app runs as one local process."""
    from pathlib import Path

    from fastapi.responses import FileResponse

    dist = Path(__file__).resolve().parents[2] / "web" / "dist"
    index = dist / "index.html"
    if not index.is_file():
        return

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/") or path in ("api", "docs", "openapi.json"):
            return JSONResponse({"error": {"code": "not_found", "message": "Not found.", "details": None}}, 404)
        f = (dist / path).resolve()
        if path and f.is_file() and dist in f.parents:
            return FileResponse(f)
        return FileResponse(index)


app = create_app()

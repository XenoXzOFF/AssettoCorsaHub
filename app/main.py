"""Application FastAPI : assemblage, erreurs, en-têtes et page d'accueil."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__
from app.api import account, files, installations, live, server
from app.core.config import Settings, load_settings
from app.core.errors import PanelError
from app.panel import Panel

BASE = Path(__file__).resolve().parent
logger = logging.getLogger("asm")
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def _setup_logging(folder: Path) -> None:
    """Journal du panel, distinct de ceux d'AssettoServer."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in list(logger.handlers):
        logger.removeHandler(old)
        old.close()
    handler = RotatingFileHandler(
        folder / "panel.log", maxBytes=2 * 1024**2, backupCount=5, encoding="utf-8", delay=True
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construit une application indépendante, y compris pour les tests."""
    settings = settings or load_settings()
    _setup_logging(settings.data_dir / "logs")
    panel = Panel(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        panel.start_scheduler()
        logger.info("Panel %s démarré", __version__)
        yield
        panel.close()

    app = FastAPI(
        title="AssettoServer Manager",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.panel = panel
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if request.url.path.startswith("/static/"):
            # Sans cette règle, un navigateur garderait l'ancienne interface après une mise à jour.
            response.headers["Cache-Control"] = "no-cache"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(PanelError)
    async def panel_error(_request: Request, exc: PanelError) -> JSONResponse:
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # Les valeurs reçues ne sont pas renvoyées : elles peuvent être secrètes.
        fields = ", ".join(str(error["loc"][-1]) for error in exc.errors())
        return _error(422, "invalid_request", f"Données invalides : {fields}")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Erreur sur %s", request.url.path, exc_info=exc)
        return _error(500, "internal", "Erreur interne : consultez les logs du panel.")

    for module in (account, installations, server, files, live):
        app.include_router(module.router)
    app.mount("/static", StaticFiles(directory=BASE / "static", check_dir=False), name="static")
    templates = Jinja2Templates(directory=BASE / "templates")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index(request: Request) -> HTMLResponse:
        context = {"version": __version__, "simulation": settings.simulation}
        return templates.TemplateResponse(request, "index.html", context)

    return app

"""Dépendances communes : services, session et protection CSRF."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Annotated

import anyio
from fastapi import Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from app.core.errors import PanelError
from app.panel import Panel
from app.services.auth import Session

COOKIE = "asm_session"
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


def get_panel(request: Request) -> Panel:
    return request.app.state.panel


PanelDep = Annotated[Panel, Depends(get_panel)]


def require_session(request: Request, panel: PanelDep) -> Session:
    """Exige une session et, pour toute écriture, le jeton CSRF."""
    session = panel.auth.check(request.cookies.get(COOKIE))
    if request.method not in SAFE_METHODS:
        panel.auth.check_csrf(session, request.headers.get("x-csrf-token"))
    return session


SessionDep = Annotated[Session, Depends(require_session)]


def installation_path(installation_id: int, panel: PanelDep) -> Path:
    """Dossier d'une installation enregistrée et toujours présente."""
    path = panel.installations.path(installation_id)
    if not path.is_dir():
        raise PanelError("Le dossier de cette installation est introuvable.")
    return path


RootDep = Annotated[Path, Depends(installation_path)]


def event_stream(
    request: Request,
    read: Callable[[], dict],
    *,
    interval: float,
    finished: Callable[[dict], bool] = lambda _data: False,
) -> StreamingResponse:
    """Flux SSE qui s'arrête à la déconnexion ou à la fin de la session."""
    panel: Panel = request.app.state.panel
    token = request.cookies.get(COOKIE)

    def step() -> dict:
        panel.auth.check(token)
        return read()

    async def generate() -> AsyncIterator[str]:
        while not await request.is_disconnected():
            try:
                data = await run_in_threadpool(step)
            except PanelError as exc:
                failure = json.dumps({"code": exc.code, "message": exc.message})
                yield f"event: failure\ndata: {failure}\n\n"
                return
            yield f"data: {json.dumps(data)}\n\n"
            if finished(data):
                return
            await anyio.sleep(interval)

    headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    return StreamingResponse(generate(), media_type="text/event-stream", headers=headers)

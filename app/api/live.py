"""Flux temps réel et mises à jour du panel."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import PanelDep, event_stream, require_session

router = APIRouter(prefix="/api", tags=["Panel"], dependencies=[Depends(require_session)])


class StartBody(BaseModel):
    version: str = Field(max_length=40)


@router.get("/live")
def live(request: Request, panel: PanelDep, installation_id: int | None = None):
    """Un seul flux par onglet, qui n'envoie que les changements."""
    response: StreamingResponse = event_stream(
        request, lambda: panel.live.snapshot(installation_id), interval=1, only_changes=True
    )
    return response


@router.get("/updates")
def updates(panel: PanelDep) -> dict:
    return panel.updates.details()


@router.post("/updates/check")
def check_updates(panel: PanelDep) -> dict:
    panel.updates.check(force=True)
    return panel.updates.details()


@router.post("/updates/start")
def start_update(body: StartBody, panel: PanelDep) -> dict:
    """Installe une version publiée, plus récente ou plus ancienne."""
    panel.updates.start(body.version)
    panel.db.log_operation(None, "panel_update", detail=body.version)
    return {"ok": True}

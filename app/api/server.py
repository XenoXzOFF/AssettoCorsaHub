"""Processus, tableau de bord, journaux et console RCON."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import PanelDep, RootDep, event_stream, require_session
from app.services import connection, logs, overview, players

router = APIRouter(
    prefix="/api/installations/{installation_id}",
    tags=["Serveur"],
    dependencies=[Depends(require_session)],
)


class CommandBody(BaseModel):
    command: str = Field(max_length=500)


class PlayerBody(BaseModel):
    slot: int = Field(ge=0, le=1000)
    name: str = Field(max_length=200)
    reason: str = Field(default="", max_length=200)


class ListBody(BaseModel):
    ids: list[str] = Field(max_length=10_000)


@router.get("/status")
def status(installation_id: int, _root: RootDep, panel: PanelDep) -> dict:
    """État du processus et informations du serveur."""
    return panel.live.server(panel.installations.get(installation_id))


@router.post("/start")
def start(installation_id: int, panel: PanelDep) -> dict:
    panel.start_server(installation_id)
    return {"ok": True}


@router.post("/stop")
def stop(installation_id: int, panel: PanelDep) -> dict:
    return {"ok": True, "graceful": panel.stop_server(installation_id)}


@router.post("/restart")
def restart(installation_id: int, panel: PanelDep) -> dict:
    panel.restart_server(installation_id)
    return {"ok": True}


@router.get("/events")
def events(
    installation_id: int, _root: RootDep, request: Request, panel: PanelDep
) -> StreamingResponse:
    return event_stream(
        request,
        lambda: panel.live.server(panel.installations.get(installation_id)),
        interval=1,
        only_changes=True,
    )


@router.get("/diagnostic")
def diagnostic(installation_id: int, root: RootDep, panel: PanelDep) -> dict:
    """Ports et dernière tentative de connexion d'un joueur."""
    running = panel.processes.is_running(installation_id, root) and not panel.settings.simulation
    return connection.diagnose(root, panel.processes.output_path(installation_id), running=running)


@router.get("/logs")
def list_logs(installation_id: int, root: RootDep, panel: PanelDep) -> list[dict]:
    return logs.list_logs(root, panel.processes.output_path(installation_id))


@router.get("/logs/{name}")
def read_log(
    installation_id: int,
    name: str,
    root: RootDep,
    panel: PanelDep,
    lines: Annotated[int, Query(ge=1, le=5000)] = 300,
    level: Literal["", "DEBUG", "INFO", "WARNING", "ERROR"] = "",
    search: Annotated[str, Query(max_length=200)] = "",
) -> list[dict]:
    path = logs.log_path(root, panel.processes.output_path(installation_id), name)
    return logs.read_log(path, lines=lines, level=level, search=search)


@router.get("/logs/{name}/download")
def download_log(installation_id: int, name: str, root: RootDep, panel: PanelDep) -> FileResponse:
    path = logs.log_path(root, panel.processes.output_path(installation_id), name)
    return FileResponse(path, media_type="text/plain", filename=path.name)


@router.get("/console")
def console_state(root: RootDep) -> dict:
    """Indique si la console RCON officielle est activée."""
    port, password = overview.rcon_settings(root)
    return {"available": bool(port and password), "port": port}


@router.post("/console")
def console(installation_id: int, body: CommandBody, root: RootDep, panel: PanelDep) -> dict:
    return {"output": panel.command(installation_id, root, body.command)}


@router.post("/console/enable")
def enable_console(installation_id: int, root: RootDep, panel: PanelDep) -> dict:
    """Active RCON ; le serveur l'ouvre à son prochain démarrage."""
    port = panel.enable_console(installation_id, root)
    return {"port": port, "restart_required": panel.processes.is_running(installation_id, root)}


@router.get("/players")
def list_players(installation_id: int, root: RootDep, panel: PanelDep) -> list[dict]:
    return panel.players(installation_id, root)


@router.post("/players/{action}")
def exclude_player(
    installation_id: int,
    action: Literal["kick", "ban"],
    body: PlayerBody,
    root: RootDep,
    panel: PanelDep,
) -> dict:
    return {"output": panel.exclude(installation_id, root, action, **body.model_dump())}


@router.get("/lists/{name}")
def read_list(name: str, root: RootDep) -> dict:
    """Administrateurs, joueurs autorisés ou joueurs bannis."""
    return {"ids": players.read_list(root, name)}


@router.put("/lists/{name}")
def write_list(
    installation_id: int, name: str, body: ListBody, root: RootDep, panel: PanelDep
) -> dict:
    with panel.jobs.reserve(root):
        players.write_list(root, name, body.ids)
    panel.db.log_operation(installation_id, "list_saved", detail=name)
    return {"ids": players.read_list(root, name)}

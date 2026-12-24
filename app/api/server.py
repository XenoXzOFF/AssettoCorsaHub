"""Processus, tableau de bord, journaux et console RCON."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import PanelDep, RootDep, event_stream, require_session
from app.core.errors import ConflictError
from app.services import logs, overview, rcon

router = APIRouter(
    prefix="/api/installations/{installation_id}",
    tags=["Serveur"],
    dependencies=[Depends(require_session)],
)


class CommandBody(BaseModel):
    command: str = Field(max_length=500)


@router.get("/status")
def status(installation_id: int, root: RootDep, panel: PanelDep) -> dict:
    """État du processus et informations du serveur."""
    process = panel.processes.status(installation_id, root)
    running = process["state"] == "running"
    info = overview.describe(root, running=running and not panel.settings.simulation)
    if running and not panel.settings.simulation and info["live"] is None:
        # Le processus existe, mais son API HTTP ne répond pas encore.
        process["state"] = "starting" if process["uptime"] < 60 else "running"
    return {"process": process, "server": info}


@router.get("/events")
def events(
    installation_id: int, root: RootDep, request: Request, panel: PanelDep
) -> StreamingResponse:
    return event_stream(request, lambda: status(installation_id, root, panel), interval=2)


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
    return {"available": bool(port and password)}


@router.post("/console")
def console(installation_id: int, body: CommandBody, root: RootDep, panel: PanelDep) -> dict:
    port, password = overview.rcon_settings(root)
    if not port or not password:
        raise ConflictError("Console inactive : définissez RconPort dans extra_cfg.yml.")
    if panel.settings.simulation or not panel.processes.is_running(installation_id, root):
        raise ConflictError("Aucun serveur AssettoServer réel n'est démarré.")
    answer = rcon.execute(port, password, body.command)
    # La commande peut contenir un secret : seul son premier mot est conservé.
    panel.db.log_operation(installation_id, "console", detail=body.command.split()[0])
    return {"output": answer}

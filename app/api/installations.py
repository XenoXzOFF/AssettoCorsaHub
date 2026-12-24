"""Système, versions, installations et tâches d'installation."""

from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import PanelDep, event_stream, require_session
from app.core.errors import ConflictError, UnsupportedPlatformError
from app.core.paths import validate_install_dir
from app.services.installer import InstallMode
from app.services.releases import asset_name_for
from app.services.system_info import free_space

router = APIRouter(prefix="/api", tags=["Installations"], dependencies=[Depends(require_session)])


class AddBody(BaseModel):
    name: str = Field(max_length=200)
    path: str = Field(max_length=1000)


class InstallBody(AddBody):
    version: str | None = Field(default=None, max_length=60)


class UpdateBody(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    path: str | None = Field(default=None, max_length=1000)
    auto_backup_hours: int | None = Field(default=None, ge=0, le=720)


class VersionBody(BaseModel):
    mode: InstallMode
    version: str | None = Field(default=None, max_length=60)


class RemoveBody(BaseModel):
    confirmation: str = Field(max_length=200)
    delete_files: bool = False


@router.get("/system")
def system(panel: PanelDep) -> dict:
    """Résultat de la détection, avec l'archive officielle correspondante."""
    info = panel.system.to_dict()
    try:
        info["asset"] = asset_name_for(panel.system.os, panel.system.arch)
        info["unsupported_reason"] = None
    except UnsupportedPlatformError as exc:
        info["asset"] = None
        info["unsupported_reason"] = exc.message
    usage = shutil.disk_usage(panel.settings.data_dir)
    info["disk"] = {"free": usage.free, "total": usage.total}
    info["suggested_path"] = str(panel.settings.data_dir / "servers" / "assettoserver")
    return info


@router.get("/check-path")
def check_path(path: str) -> dict:
    """Vérifie un dossier avant de lancer l'assistant."""
    target = validate_install_dir(path)
    empty = not target.exists() or not any(target.iterdir())
    return {"path": str(target), "empty": empty, "free": free_space(target)}


@router.get("/releases")
def releases(panel: PanelDep) -> list[dict]:
    return [release.to_dict() for release in panel.catalog.list()]


@router.get("/installations")
def list_installations(panel: PanelDep) -> list[dict]:
    items = panel.installations.list()
    return [{**item, "auto_backup_hours": panel.auto_backup_hours(item["id"])} for item in items]


@router.post("/installations")
def add_installation(body: AddBody, panel: PanelDep) -> dict:
    """Enregistre une installation déjà présente sur le disque."""
    return panel.installations.add(body.name, body.path)


@router.post("/installations/install")
def install(body: InstallBody, panel: PanelDep) -> dict:
    return {"job": panel.install_new(body.name, body.path, body.version)}


@router.patch("/installations/{installation_id}")
def update_installation(installation_id: int, body: UpdateBody, panel: PanelDep) -> dict:
    if body.path is not None:
        old = panel.installations.path(installation_id)
        panel.require_stopped(installation_id, old)
    result = panel.installations.update(installation_id, name=body.name, path=body.path)
    if body.auto_backup_hours is not None:
        panel.set_auto_backup_hours(installation_id, body.auto_backup_hours)
    return result


@router.post("/installations/{installation_id}/remove")
def remove_installation(installation_id: int, body: RemoveBody, panel: PanelDep) -> dict:
    path = panel.installations.path(installation_id)
    with panel.jobs.reserve(path):
        if panel.processes.is_running(installation_id, path):
            raise ConflictError("Arrêtez le serveur avant de retirer cette installation.")
        panel.installations.remove(
            installation_id, body.confirmation, delete_files=body.delete_files
        )
    return {"ok": True}


@router.get("/installations/{installation_id}/update-check")
def update_check(installation_id: int, panel: PanelDep) -> dict:
    return panel.check_update(installation_id)


@router.post("/installations/{installation_id}/version")
def change_version(installation_id: int, body: VersionBody, panel: PanelDep) -> dict:
    if body.mode is InstallMode.INSTALL:
        raise ConflictError("Utilisez l'assistant pour une nouvelle installation.")
    return {"job": panel.change_version(installation_id, body.mode, body.version)}


@router.get("/jobs/{job_id}")
def job(job_id: str, panel: PanelDep) -> dict:
    return panel.jobs.get(job_id)


@router.get("/jobs/{job_id}/events")
def job_events(job_id: str, request: Request, panel: PanelDep) -> StreamingResponse:
    panel.jobs.get(job_id)
    return event_stream(
        request,
        lambda: panel.jobs.get(job_id),
        interval=0.4,
        finished=lambda data: data["state"] != "running",
    )


@router.get("/operations")
def operations(panel: PanelDep, installation_id: int | None = None) -> list[dict]:
    return panel.db.operations(installation_id)


@router.get("/export")
def export_settings(panel: PanelDep) -> dict:
    """Paramètres du panel, sans mot de passe ni session."""
    fields = ("name", "path", "auto_backup_hours")
    return {
        "installations": [
            {field: item[field] for field in fields} for item in list_installations(panel)
        ]
    }

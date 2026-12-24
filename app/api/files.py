"""Configurations, trafic IA, contenu et sauvegardes."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.deps import PanelDep, RootDep, require_session
from app.core.errors import PanelError
from app.panel import Panel
from app.services import content, server_config, traffic, yaml_config

router = APIRouter(
    prefix="/api/installations/{installation_id}",
    tags=["Fichiers"],
    dependencies=[Depends(require_session)],
)

ConfigName = Literal["server_cfg.ini", "entry_list.ini", "extra_cfg.yml"]
ContentKind = Literal["cars", "tracks"]


class RevisionBody(BaseModel):
    revision: str = Field(max_length=64)


class RawBody(RevisionBody):
    text: str = Field(max_length=2 * 1024**2)


class ChangesBody(RevisionBody):
    changes: dict[str, bool | int | float | str | None] = Field(max_length=500)


class TrafficBody(RevisionBody):
    action: Literal["add", "update", "remove", "enable", "disable"]
    ids: list[str] = Field(default=[], max_length=1000)
    values: dict[str, str] = Field(default={}, max_length=50)
    count: int = Field(default=1, ge=1, le=traffic.MAX_CARS)


class BackupBody(BaseModel):
    scope: Literal["config", "content", "program", "full"] = "config"


class LinkBody(BaseModel):
    url: str = Field(default="", max_length=2000)
    version: str = Field(default="", max_length=60)


class DownloadsBody(BaseModel):
    items: dict[str, LinkBody] = Field(max_length=500)


class ConfirmBody(BaseModel):
    confirm: Literal[True]


def _edit(
    panel: Panel,
    installation_id: int,
    root: Path,
    name: str,
    revision: str,
    change: Callable[[str], str],
) -> dict:
    """Écrit une configuration et rappelle si un redémarrage est nécessaire."""
    with panel.jobs.reserve(root):
        new_revision = panel.configs.edit(installation_id, root, name, revision, change)
    if new_revision != revision:
        panel.db.log_operation(installation_id, "config_saved", detail=name)
    running = panel.processes.is_running(installation_id, root)
    return {"revision": new_revision, "restart_required": running}


@router.get("/config/{name}")
def read_config(name: ConfigName, root: RootDep, panel: PanelDep) -> dict:
    text, revision = panel.configs.read(root, name)
    return {"text": text, "revision": revision}


@router.put("/config/{name}")
def write_config(
    installation_id: int, name: ConfigName, body: RawBody, root: RootDep, panel: PanelDep
) -> dict:
    return _edit(panel, installation_id, root, name, body.revision, lambda _text: body.text)


@router.get("/forms/server")
def server_form(root: RootDep, panel: PanelDep) -> dict:
    text, revision = panel.configs.read(root, "server_cfg.ini")
    return {**server_config.read_form(text), "revision": revision}


@router.patch("/forms/server")
def save_server_form(
    installation_id: int, body: ChangesBody, root: RootDep, panel: PanelDep
) -> dict:
    return _edit(
        panel,
        installation_id,
        root,
        "server_cfg.ini",
        body.revision,
        lambda text: server_config.update_form(text, body.changes),
    )


@router.post("/forms/server/infinite-practice")
def infinite_practice(
    installation_id: int, body: RevisionBody, root: RootDep, panel: PanelDep
) -> dict:
    """Ajoute INFINITE=1 dans [PRACTICE]."""
    change = server_config.ensure_infinite_practice
    return _edit(panel, installation_id, root, "server_cfg.ini", body.revision, change)


@router.get("/forms/extra")
def extra_form(root: RootDep, panel: PanelDep) -> dict:
    text, revision = panel.configs.read(root, "extra_cfg.yml")
    return {"options": yaml_config.list_options(text), "revision": revision}


@router.patch("/forms/extra")
def save_extra_form(
    installation_id: int, body: ChangesBody, root: RootDep, panel: PanelDep
) -> dict:
    return _edit(
        panel,
        installation_id,
        root,
        "extra_cfg.yml",
        body.revision,
        lambda text: yaml_config.update_options(text, body.changes),
    )


@router.get("/traffic")
def read_traffic(root: RootDep, panel: PanelDep) -> dict:
    text, revision = panel.configs.read(root, "entry_list.ini")
    return {"cars": traffic.list_cars(text), "revision": revision}


@router.post("/traffic")
def edit_traffic(installation_id: int, body: TrafficBody, root: RootDep, panel: PanelDep) -> dict:
    """Ajoute, modifie, supprime, active ou désactive des voitures."""
    if body.action != "add" and not body.ids:
        raise PanelError("Sélectionnez au moins une voiture.")
    ids = list(dict.fromkeys(body.ids))
    actions: dict[str, Callable[[str], str]] = {
        "add": lambda text: traffic.add_cars(text, body.values, body.count),
        "update": lambda text: traffic.update_cars(text, ids, body.values),
        "remove": lambda text: traffic.remove_cars(text, ids),
        "enable": lambda text: traffic.set_enabled(text, ids, True),
        "disable": lambda text: traffic.set_enabled(text, ids, False),
    }
    change = actions[body.action]
    return _edit(panel, installation_id, root, "entry_list.ini", body.revision, change)


@router.get("/content")
def list_content(root: RootDep) -> dict:
    return content.list_content(root)


@router.get("/browse")
def browse(root: RootDep, path: str = "") -> list[dict]:
    return content.browse(root, path)


@router.put("/content/{kind}")
async def import_content(
    installation_id: int,
    kind: ContentKind,
    request: Request,
    root: RootDep,
    panel: PanelDep,
    overwrite: bool = False,
) -> dict:
    """Importe un ZIP envoyé directement dans le corps de la requête."""
    folder = panel.settings.data_dir / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(suffix=".zip", dir=folder)
    archive = Path(name)
    try:
        received = 0
        with os.fdopen(descriptor, "wb") as output:
            async for chunk in request.stream():
                received += len(chunk)
                if received > panel.settings.max_upload_bytes:
                    raise PanelError("Archive trop volumineuse.")
                await run_in_threadpool(output.write, chunk)

        def work() -> dict:
            with panel.jobs.reserve(root):
                return content.import_archive(
                    root,
                    archive,
                    kind,
                    overwrite=overwrite,
                    backup=lambda: panel.backups.create(
                        installation_id, root, "pre_edit", "content"
                    ),
                )

        result = await run_in_threadpool(work)
    finally:
        archive.unlink(missing_ok=True)
    detail = ", ".join(result["items"][:5])
    panel.db.log_operation(installation_id, "content_imported", detail=detail)
    return result


@router.post("/content/{kind}/{name}/delete")
def delete_content(
    installation_id: int,
    kind: ContentKind,
    name: str,
    _body: ConfirmBody,
    root: RootDep,
    panel: PanelDep,
) -> dict:
    with panel.jobs.reserve(root):
        panel.require_stopped(installation_id, root)
        content.delete_item(
            root,
            kind,
            name,
            lambda: panel.backups.create(installation_id, root, "pre_edit", "content"),
        )
    panel.db.log_operation(installation_id, "content_deleted", detail=name)
    return {"ok": True}


@router.get("/downloads")
def read_downloads(installation_id: int, root: RootDep, panel: PanelDep) -> dict:
    """Contenu utilisé et liens annoncés par « Install missing content »."""
    return panel.downloads.describe(installation_id, root)


@router.post("/downloads")
def publish_downloads(
    installation_id: int, body: DownloadsBody, root: RootDep, panel: PanelDep
) -> dict:
    """Enregistre les liens et prépare les fichiers servis par le panel."""
    wanted = {key: value.model_dump() for key, value in body.items.items()}
    return {"job": panel.publish_downloads(installation_id, root, wanted)}


@router.get("/backups")
def list_backups(installation_id: int, panel: PanelDep) -> list[dict]:
    panel.installations.get(installation_id)
    return panel.backups.list(installation_id)


@router.post("/backups")
def create_backup(installation_id: int, body: BackupBody, root: RootDep, panel: PanelDep) -> dict:
    with panel.jobs.reserve(root):
        result = panel.backups.create(installation_id, root, "manual", body.scope)
    panel.db.log_operation(installation_id, "backup_created", detail=result["id"])
    return result


@router.get("/backups/{backup_id}")
def backup_detail(installation_id: int, backup_id: str, panel: PanelDep) -> dict:
    return panel.backups.detail(installation_id, backup_id)


@router.get("/backups/{backup_id}/download")
def download_backup(installation_id: int, backup_id: str, panel: PanelDep) -> FileResponse:
    path = panel.backups.file(installation_id, backup_id)
    return FileResponse(path, media_type="application/zip", filename=path.name)


@router.post("/backups/{backup_id}/restore")
def restore_backup(
    installation_id: int, backup_id: str, _body: ConfirmBody, root: RootDep, panel: PanelDep
) -> dict:
    with panel.jobs.reserve(root):
        panel.require_stopped(installation_id, root)
        count = panel.backups.restore(installation_id, backup_id, root)
    panel.db.log_operation(installation_id, "backup_restored", detail=backup_id)
    return {"files": count}


@router.post("/backups/{backup_id}/delete")
def delete_backup(
    installation_id: int, backup_id: str, _body: ConfirmBody, panel: PanelDep
) -> dict:
    panel.backups.delete(installation_id, backup_id)
    panel.db.log_operation(installation_id, "backup_deleted", detail=backup_id)
    return {"ok": True}

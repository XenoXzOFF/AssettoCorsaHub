"""Connexion, déconnexion et mot de passe."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app import __version__
from app.api.deps import COOKIE, PanelDep, SessionDep
from app.core.errors import PanelError
from app.panel import Panel
from app.services.auth import SESSION_SECONDS, AuthError, Session

router = APIRouter(prefix="/api", tags=["Compte"])


class CodeBody(BaseModel):
    code: str = Field(max_length=40)


class SetupBody(CodeBody):
    name: str = Field(max_length=80)
    password: str = Field(max_length=256)


class NameBody(BaseModel):
    name: str = Field(max_length=80)


class LoginBody(BaseModel):
    name: str = Field(default="", max_length=80)
    password: str = Field(max_length=256)


class PasswordBody(BaseModel):
    current: str = Field(max_length=256)
    new: str = Field(max_length=256)


def _client(request: Request) -> str:
    return request.client.host if request.client else "inconnu"


def _open(response: Response, panel: Panel, session: Session) -> dict:
    response.set_cookie(
        COOKIE,
        session.token,
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="strict",
        secure=panel.settings.cookie_secure,
        path="/",
    )
    return {"csrf": session.csrf}


@router.get("/health")
def health() -> dict:
    """Permet à la mise à jour de vérifier que le panel répond."""
    return {"version": __version__}


@router.post("/setup/check")
def check_setup(body: CodeBody, request: Request, panel: PanelDep) -> dict:
    """Contrôle le code de premier lancement puis décrit la machine."""
    panel.setup.check(body.code, _client(request))
    return panel.describe_system()


@router.post("/setup")
def complete_setup(body: SetupBody, request: Request, response: Response, panel: PanelDep) -> dict:
    """Crée le compte administrateur et ouvre la session."""
    session = panel.setup.complete(body.code, body.name, body.password, _client(request))
    panel.db.log_operation(None, "account_created", detail=body.name)
    return _open(response, panel, session)


@router.get("/session")
def session_state(request: Request, panel: PanelDep) -> dict:
    """État de connexion ; accessible sans authentification."""
    state = {
        "authenticated": False,
        "configured": panel.auth.is_configured(),
        "named": panel.auth.name() is not None,
        "simulation": panel.settings.simulation,
    }
    try:
        session = panel.auth.check(request.cookies.get(COOKIE))
    except AuthError:
        return state
    return {
        **state,
        "authenticated": True,
        "csrf": session.csrf,
        "version": __version__,
        "name": panel.auth.name(),
    }


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response, panel: PanelDep) -> dict:
    if not panel.auth.is_configured():
        raise PanelError("Aucun compte : terminez d'abord l'installation.")
    session = panel.auth.login(body.password, _client(request), body.name)
    return _open(response, panel, session)


@router.post("/name")
def change_name(body: NameBody, _session: SessionDep, panel: PanelDep) -> dict:
    """Définit le nom demandé à la connexion."""
    panel.auth.set_name(body.name)
    return {"name": panel.auth.name()}


@router.post("/logout")
def logout(session: SessionDep, response: Response, panel: PanelDep) -> dict:
    panel.auth.logout(session)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.post("/password")
def change_password(
    body: PasswordBody, _session: SessionDep, request: Request, panel: PanelDep
) -> dict:
    """Change le mot de passe et ferme toutes les sessions."""
    panel.auth.change_password(body.current, body.new, _client(request))
    return {"ok": True}

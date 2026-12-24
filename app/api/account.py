"""Connexion, déconnexion et mot de passe."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app import __version__
from app.api.deps import COOKIE, PanelDep, SessionDep
from app.core.errors import PanelError
from app.services.auth import SESSION_SECONDS, AuthError

router = APIRouter(prefix="/api", tags=["Compte"])


class LoginBody(BaseModel):
    password: str = Field(max_length=256)


class PasswordBody(BaseModel):
    current: str = Field(max_length=256)
    new: str = Field(max_length=256)


def _client(request: Request) -> str:
    return request.client.host if request.client else "inconnu"


@router.get("/session")
def session_state(request: Request, panel: PanelDep) -> dict:
    """État de connexion ; accessible sans authentification."""
    state = {
        "authenticated": False,
        "configured": panel.auth.is_configured(),
        "simulation": panel.settings.simulation,
    }
    try:
        session = panel.auth.check(request.cookies.get(COOKIE))
    except AuthError:
        return state
    return {**state, "authenticated": True, "csrf": session.csrf, "version": __version__}


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response, panel: PanelDep) -> dict:
    if not panel.auth.is_configured():
        raise PanelError("Aucun compte : exécutez « python -m app set-password ».")
    session = panel.auth.login(body.password, _client(request))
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

"""Hiérarchie centralisée des erreurs du panel.

Chaque erreur porte un message en français destiné à l'utilisateur, un code
stable destiné à l'interface et le statut HTTP correspondant.
"""

from __future__ import annotations


class PanelError(Exception):
    """Erreur attendue, dont le message peut être affiché tel quel."""

    code = "panel_error"
    status = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UnsafePathError(PanelError):
    """Chemin refusé car il sort du dossier autorisé ou est invalide."""

    code = "unsafe_path"


class ArchiveError(PanelError):
    """Archive illisible, dangereuse ou trop volumineuse."""

    code = "invalid_archive"


class ConflictError(PanelError):
    """L'opération entre en conflit avec l'état actuel."""

    code = "conflict"
    status = 409


class UnsupportedPlatformError(PanelError):
    """Aucune distribution officielle pour ce système."""

    code = "unsupported_platform"
    status = 422


class DownloadError(PanelError):
    """Échec réseau ou fichier téléchargé non conforme."""

    code = "download_failed"
    status = 502


class InstallError(PanelError):
    """Échec d'une étape d'installation."""

    code = "install_failed"
    status = 500

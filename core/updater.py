"""
core/updater.py — Gestionnaire de mises à jour automatiques via Velopack + GitHub Releases
"""
from __future__ import annotations
import logging
from version import APP_VERSION, GITHUB_REPO_URL

log = logging.getLogger(__name__)


def resolve_repo_url() -> str:
    """Retourne l'URL GitHub configurée (paramètre DB prioritaire, sinon version.GITHUB_REPO_URL)."""
    try:
        import core.dao as dao
        custom = str(dao.get_param("github_repo_url", "") or "").strip()
        if custom:
            return custom
    except Exception:
        pass
    return GITHUB_REPO_URL.strip()


def get_installed_version() -> str:
    """Retourne la version Velopack installée si disponible, sinon APP_VERSION."""
    try:
        import velopack
        mgr = velopack.UpdateManager()
        ver = mgr.get_current_version()
        if ver:
            return str(ver)
    except Exception:
        pass
    return APP_VERSION


def check_for_updates(repo_url: str | None = None, access_token: str | None = None, prerelease: bool = False):
    """
    Vérifie si une mise à jour Velopack est disponible sur GitHub Releases.
    Retourne (manager, update_info, message).
    - update_info est None si déjà à jour ou si erreur/non packagé.
    """
    url = (repo_url or resolve_repo_url()).strip()
    if not url:
        return None, None, "Aucune URL de dépôt GitHub configurée dans version.py (GITHUB_REPO_URL)."

    try:
        import velopack
    except ImportError:
        return None, None, "Le module Python 'velopack' n'est pas installé."

    try:
        source = velopack.GithubSource(url, access_token=access_token, prerelease=prerelease)
        mgr = velopack.UpdateManager(source)
        info = mgr.check_for_updates()
        if info is None:
            return mgr, None, f"Vous utilisez déjà la dernière version (v{get_installed_version()})."
        return mgr, info, "Une nouvelle version est disponible."
    except Exception as e:
        log.warning(f"Vérification mise à jour Velopack échouée : {e}")
        return None, None, f"Impossible de vérifier les mises à jour :\n{e}"


def download_and_restart(mgr, update_info) -> None:
    """Télécharge la mise à jour Velopack puis redémarre l'application."""
    mgr.download_updates(update_info)
    mgr.apply_updates_and_restart(update_info)

"""
core/paths.py — Résolution des dossiers ressources & données persistantes (compatible Velopack / PyInstaller)
"""
from __future__ import annotations
import os
import sys
from pathlib import Path
from version import APP_ID


def is_frozen() -> bool:
    """True lorsque l'application tourne en exécutable Nuitka / PyInstaller / Velopack."""
    return bool(getattr(sys, "frozen", False)) or ("__compiled__" in globals())


def resource_dir() -> Path:
    """Dossier contenant les ressources embarquées (assets/, etc.)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """
    Dossier persistant pour cheques.db, backups/ et app.log.
    - En mode packagé (Velopack / PyInstaller) : %LOCALAPPDATA%\\ChequesImpayes\\data
      (préservé lors des mises à jour automatiques Velopack qui remplacent current\\).
    - En mode développement (python main.py) : dossier racine du projet.
    """
    if is_frozen():
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        d = base / APP_ID / "data"
        d.mkdir(parents=True, exist_ok=True)
        return d
    return Path(__file__).resolve().parent.parent

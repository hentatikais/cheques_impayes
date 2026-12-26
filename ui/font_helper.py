"""
ui/font_helper.py — Gestion centralisée des polices (compatible Windows/Linux/Mac)
Utilise QFont.Weight enum pour PySide6 >= 6.4 (évite TypeError sur Windows).
"""
from __future__ import annotations
from PySide6.QtGui import QFont, QFontDatabase

_SANS_FAMILIES = [
    "Segoe UI",      # Windows 10/11
    "SF Pro Text",   # macOS
    "Roboto",        # cross-platform
    "Ubuntu",        # Ubuntu Linux
    "Cantarell",     # GNOME
    "Noto Sans",     # universel
    "Arial",         # fallback
]

_MONO_FAMILIES = [
    "Consolas",          # Windows
    "Cascadia Code",     # Windows Terminal
    "SF Mono",           # macOS
    "Ubuntu Mono",       # Ubuntu
    "DejaVu Sans Mono",  # Linux
    "Courier New",       # universel
]

_resolved_sans: str | None = None
_resolved_mono: str | None = None

# Poids compatibles PySide6 toutes versions
try:
    _BOLD   = QFont.Weight.Bold   # PySide6 >= 6.4
    _NORMAL = QFont.Weight.Normal
except AttributeError:
    _BOLD   = QFont.Weight.Bold          # anciennes versions
    _NORMAL = QFont.Normal


def _resolve_family(candidates: list[str]) -> str:
    available = set(QFontDatabase.families())
    for f in candidates:
        if f in available:
            return f
    return candidates[-1]


def init_fonts():
    """Appeler une fois après QApplication() — résout les familles disponibles."""
    global _resolved_sans, _resolved_mono
    _resolved_sans = _resolve_family(_SANS_FAMILIES)
    _resolved_mono = _resolve_family(_MONO_FAMILIES)


def sans(size: int, bold: bool = False) -> QFont:
    """QFont sans-serif, taille garantie > 0. Sûr avant init_fonts()."""
    size = max(size, 8)
    family = _resolved_sans or "Segoe UI"
    f = QFont(family)
    f.setPointSize(size)
    if bold:
        f.setBold(True)
    return f


def mono(size: int, bold: bool = False) -> QFont:
    """QFont monospace. Sûr avant init_fonts()."""
    size = max(size, 8)
    family = _resolved_mono or "Consolas"
    f = QFont(family)
    f.setPointSize(size)
    if bold:
        f.setBold(True)
    return f


def app_font() -> QFont:
    return sans(10)

"""
core/session.py — Gestion de la session utilisateur (agent connecté et droits d'accès)
"""
_USER = {"nom": "Agent Principal", "role": "admin"}

def login(nom: str, role: str):
    """Initialise la session après authentification."""
    global _USER
    _USER = {"nom": nom, "role": role}

def get_agent() -> str:
    """Retourne le nom de l'agent connecté."""
    return _USER["nom"]

def get_role() -> str:
    """Retourne le rôle de l'agent (admin/agent)."""
    return _USER.get("role", "agent")

def is_admin() -> bool:
    """Vérifie si l'utilisateur possède les droits administrateur."""
    return get_role() == "admin"

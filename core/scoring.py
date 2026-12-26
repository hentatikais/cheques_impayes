"""
core/scoring.py — Algorithme de scoring adapté au modèle 1 dossier N chèques
Version 2 : 13 critères exploitant les données comportementales
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, datetime

@dataclass
class ScoreDetail:
    total: int = 0
    breakdown: dict[str, float] = field(default_factory=dict)
    niveau: str = "pause"
    couleur: str = "#888780"
    label: str = "En pause"

# ── Poids par défaut (total = 100) ─────────────────────────────────────────
DEFAULT_WEIGHTS = {
    # Financiers
    "w_montant":       20,
    "w_interets":       7,
    "w_frais":          3,
    # Temporels
    "w_anciennete":    12,
    "w_prescription":  15,
    "w_relance":        8,
    # Comportementaux
    "w_incidents":      8,
    "w_promesses":     10,
    "w_rupture":        5,
    # Contextuels
    "w_retard_rdv":     5,
    "w_inactivite":     4,
    "w_statut":         3,
}

PROFILES = {
    "agressif": {
        "w_montant":25, "w_interets":10, "w_frais":3,
        "w_anciennete":10, "w_prescription":8, "w_relance":6,
        "w_incidents":10, "w_promesses":12, "w_rupture":6,
        "w_retard_rdv":4, "w_inactivite":3, "w_statut":3,
    },
    "prescription": {
        "w_montant":12, "w_interets":5, "w_frais":2,
        "w_anciennete":10, "w_prescription":30, "w_relance":10,
        "w_incidents":6, "w_promesses":6, "w_rupture":5,
        "w_retard_rdv":5, "w_inactivite":5, "w_statut":4,
    },
    "amiable": {
        "w_montant":15, "w_interets":5, "w_frais":2,
        "w_anciennete":8, "w_prescription":8, "w_relance":12,
        "w_incidents":8, "w_promesses":15, "w_rupture":8,
        "w_retard_rdv":6, "w_inactivite":8, "w_statut":5,
    },
}

# Mapping statut → score d'urgence (plus haut = plus urgent)
_STATUT_URGENCE = {
    "impaye":       0.7,
    "relance1":     0.5,
    "mdm":          0.4,
    "recouvrement": 0.3,
    "amiable":      0.2,
    "judiciaire":   0.1,
}


def compute_score(
    montant_total: float,
    anciennete_jours: int,
    j_prescription: int,
    j_depuis_relance: int,
    taux_interet: float = 8.0,
    nb_cheques: int = 1,
    nb_incidents: int = 0,
    nb_promesses_rompues: int = 0,
    rupture_accord: bool = False,
    jours_retard_rdv: int = 0,
    nb_actions_total: int = 0,
    statut: str = "impaye",
    risque: str = "faible",
    weights: dict | None = None,
) -> ScoreDetail:
    W = {**DEFAULT_WEIGHTS, **(weights or {})}
    max_w = max(sum(W.values()), 1)

    # ── Critères financiers ──────────────────────────────────────────────
    s_montant   = min(montant_total / 50_000, 1.0) * W["w_montant"]
    s_interets  = min(anciennete_jours / 365 * taux_interet / 100, 1.0) * W["w_interets"]
    s_frais     = min(nb_cheques / 10, 1.0) * W["w_frais"]

    # ── Critères temporels ───────────────────────────────────────────────
    s_anciennete   = min(anciennete_jours / 180, 1.0) * W["w_anciennete"]
    s_prescription = max(0.0, 1.0 - max(j_prescription, 0) / 365) * W["w_prescription"]
    s_relance      = min(j_depuis_relance / 30, 1.0) * W["w_relance"]

    # ── Critères comportementaux ─────────────────────────────────────────
    s_incidents = min(nb_incidents / 5, 1.0) * W["w_incidents"]
    s_promesses = min(nb_promesses_rompues / 3, 1.0) * W["w_promesses"]
    s_rupture   = (1.0 if rupture_accord else 0.0) * W["w_rupture"]

    # ── Critères contextuels ─────────────────────────────────────────────
    s_retard_rdv = min(jours_retard_rdv / 14, 1.0) * W["w_retard_rdv"]
    # Inversé : moins d'actions = plus prioritaire (dossier négligé)
    s_inactivite = max(0.0, 1.0 - min(nb_actions_total / 5, 1.0)) * W["w_inactivite"]
    s_statut     = _STATUT_URGENCE.get(statut, 0.5) * W["w_statut"]

    raw = (s_montant + s_interets + s_frais +
           s_anciennete + s_prescription + s_relance +
           s_incidents + s_promesses + s_rupture +
           s_retard_rdv + s_inactivite + s_statut)
    total = min(round(raw / max_w * 100), 100)

    # ── Bonus risque élevé (+5 points hors pondération) ──────────────────
    if risque and risque.lower() in ("élevé", "eleve", "elevé", "critique"):
        total = min(total + 5, 100)

    # ── Niveaux de priorité ──────────────────────────────────────────────
    if total >= 70:   niveau, couleur, label = "critique",    "#E24B4A", "Critique — Appel immédiat"
    elif total >= 40: niveau, couleur, label = "prioritaire", "#EF9F27", "Prioritaire — Sous 48h"
    elif total >= 20: niveau, couleur, label = "surveiller",  "#378ADD", "À surveiller"
    else:             niveau, couleur, label = "pause",       "#888780", "En pause"

    breakdown = {
        "Montant créance":       round(s_montant      / max_w * 100, 1),
        "Intérêts cumulés":      round(s_interets     / max_w * 100, 1),
        "Nb chèques (frais)":    round(s_frais        / max_w * 100, 1),
        "Ancienneté":            round(s_anciennete   / max_w * 100, 1),
        "Risque prescription":   round(s_prescription / max_w * 100, 1),
        "Délai relance":         round(s_relance      / max_w * 100, 1),
        "Incidents (refus…)":    round(s_incidents    / max_w * 100, 1),
        "Promesses rompues":     round(s_promesses    / max_w * 100, 1),
        "Accord rompu":          round(s_rupture      / max_w * 100, 1),
        "Retard RDV planifié":   round(s_retard_rdv   / max_w * 100, 1),
        "Dossier peu relancé":   round(s_inactivite   / max_w * 100, 1),
        "Urgence statut":        round(s_statut       / max_w * 100, 1),
    }
    return ScoreDetail(total=total, breakdown=breakdown,
                       niveau=niveau, couleur=couleur, label=label)


def score_from_row(row: dict, weights: dict | None = None) -> ScoreDetail:
    """Score depuis une ligne de v_dossiers ou v_appels."""
    anciennete  = max(0, int(row.get("anciennete_jours") or 0))
    j_presc     = int(row.get("jours_avant_prescription") if row.get("jours_avant_prescription") is not None else max(1095-anciennete, 0))
    nb_cheques  = int(row.get("nb_cheques") or 1)
    montant     = float(row.get("montant_total") or row.get("montant") or 0)

    derniere = row.get("derniere_action")
    if derniere:
        if isinstance(derniere, str):
            try: derniere = datetime.fromisoformat(derniere[:19])
            except Exception: derniere = None
        j_rel = (date.today() - derniere.date()).days if derniere else anciennete
    else:
        j_rel = anciennete

    return compute_score(
        montant_total        = montant,
        anciennete_jours     = anciennete,
        j_prescription       = j_presc,
        j_depuis_relance     = j_rel,
        taux_interet         = float(row.get("taux_interet") or 8),
        nb_cheques           = nb_cheques,
        nb_incidents         = int(row.get("nb_incidents") or 0),
        nb_promesses_rompues = int(row.get("nb_promesses_rompues") or 0),
        rupture_accord       = bool(row.get("rupture_accord") or False),
        jours_retard_rdv     = int(row.get("jours_retard_rdv") or 0),
        nb_actions_total     = int(row.get("nb_actions_total") or 0),
        statut               = str(row.get("statut") or "impaye"),
        risque               = str(row.get("risque") or "faible"),
        weights              = weights,
    )

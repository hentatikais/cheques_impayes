"""
core/dao.py — DAO pour le modèle 1 DOSSIER / N CHÈQUES
"""
from __future__ import annotations
import hashlib
import hmac
import json
import logging
import secrets
from datetime import date, datetime
from core.database import query, execute, executemany, DB, fts_insert
from core import session

log = logging.getLogger(__name__)

def enregistrer_action(dossier_id: int, type_action: str, agent: str = "", resultat: str = "", montant: float = 0, notes: str = "") -> int:
    """Enregistre une action dans l'historique du dossier."""
    if not agent:
        agent = session.get_agent()
    return execute("""
        INSERT INTO actions (dossier_id, type_action, agent, resultat, montant, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (dossier_id, type_action, agent, resultat, montant, notes))

def list_actions(dossier_id: int) -> list[dict]:
    """Récupère l' historique des actions d'un dossier."""
    return query("SELECT * FROM actions WHERE dossier_id = ? ORDER BY date_action DESC", (dossier_id,))


def normalize_numero_cheque(num: str | None, type_effet: str = "cheque") -> str:
    """Formate un N° de chèque numérique sur 7 chiffres (complété par des 0 à gauche).
    Pour une traite (lettre de change), la référence est conservée telle quelle.
    """
    s = (num or "").strip()
    if (type_effet or "cheque") == "traite":
        return s
    if s and s.isdigit() and len(s) < 7:
        return s.zfill(7)
    return s


# ── Classification des motifs de rejet de chèque (Code de commerce / BCT / SIBTEL) ──
MOTIFS_REJET_CNP: list[str] = [
    "ABSENCE DE PROVISION",
    "PROVISION INSUFFISANTE",
    "PROVISION INDISPONIBLE",
    "COMPTE CLÔTURÉ",
    "OPPOSITION DU TIREUR",
]

MOTIFS_REJET_PAPILLON: list[str] = [
    "SIGNATURE NON CONFORME",
    "ABSENCE DE SIGNATURE",
    "CHÈQUE BARRÉ / IRRÉGULIER",
    "SURCHARGE / RATURE NON APPROUVÉE",
    "DISCORDANCE MONTANT (CHIFFRES / LETTRES)",
    "ENDOSSEMENT IRRÉGULIER",
    "VICE DE FORME / MENTION MANQUANTE",
    "DÉCÈS DU TIREUR",
    "CHÈQUE PRESCRIT / PÉRIMÉ",
    "VALEUR CONTREFAITE / FALSIFIÉE",
    "PAPILLON DE REJET",
]

MOTIFS_REJET: list[str] = MOTIFS_REJET_CNP + MOTIFS_REJET_PAPILLON


def classify_motif_rejet(motif: str | None) -> dict:
    """Détermine la pièce bancaire générée par un motif de rejet de chèque en Tunisie :
    - CNP (ANR) : incidents de provision (absence, insuffisance, indisponibilité),
      compte clôturé, opposition du tireur (art. 410 ter C.com / Circulaire BCT).
    - Papillon de rejet : vices de forme et irrégularités matérielles (signature non conforme,
      absence de signature, surcharge/rature, chèque barré/irrégulier, endossement irrégulier,
      discordance lettres/chiffres, mention manquante, décès, prescrit, etc. — art. 410 bis C.com).
    """
    import unicodedata
    raw = (motif or "").strip()
    norm = "".join(
        ch for ch in unicodedata.normalize("NFD", raw.upper())
        if unicodedata.category(ch) != "Mn"
    )
    if not norm:
        return {
            "doc_type": "",
            "doc_short": "",
            "doc_label": "",
            "checkbox_label": "Attestation de refus (banque) reçue",
            "detail": "",
            "bg": "#F1EFE8",
            "fg": "#5F5E5A",
        }

    papillon_kw = (
        "PAPILLON", "SIGNATURE", "SIGNTURE", "SIGNEE", "SIGNE",
        "VICE DE FORME", "SURCHARGE", "RATURE", "IRREGULIER", "BARRE",
        "ENDOSSEMENT", "DISCORDANCE", "MENTION", "DECED", "DECES",
        "PRESCRIT", "PERIME", "CONTREFAIT", "FALSIF", "MAL PRESENTE",
        "MAL SAISIE", "ERREUR",
    )
    cnp_kw = (
        "CNP", "ANR", "PROVISION", "INSUFFIS", "CLOTUR", "OPPOSITION",
        "INDISPONIBLE", "SANS PROVISION",
    )

    if any(k in norm for k in papillon_kw):
        return {
            "doc_type": "papillon",
            "doc_short": "Papillon",
            "doc_label": "Papillon de rejet (Vice de forme)",
            "checkbox_label": "Papillon de rejet (banque) reçu",
            "detail": "Irrégularité formelle / vice de forme — Papillon de rejet (art. 410 bis C.com : provision réservée si disponible)",
            "bg": "#EEEDFE",
            "fg": "#534AB7",
        }
    if any(k in norm for k in cnp_kw):
        return {
            "doc_type": "cnp",
            "doc_short": "CNP (ANR)",
            "doc_label": "CNP (ANR) — Certificat de Non-Paiement",
            "checkbox_label": "CNP (ANR) — Certificat de Non-Paiement reçu",
            "detail": "Incident de provision / opposition — Certificat de Non-Paiement (CNP / ANR, art. 410 ter C.com / BCT)",
            "bg": "#FCEBEB",
            "fg": "#A32D2D",
        }
    return {
        "doc_type": "",
        "doc_short": "",
        "doc_label": "",
        "checkbox_label": "Attestation de refus (banque) reçue",
        "detail": "",
        "bg": "#F1EFE8",
        "fg": "#5F5E5A",
    }


def sql_rejet_type_clause(col: str, rejet_type: str | None) -> str:
    """Retourne une clause SQLite filtrant une colonne `motif_refus` selon
    'cnp', 'papillon' ou 'other' (cohérente avec `classify_motif_rejet`).
    """
    if not rejet_type:
        return "1=1"
    u = f"UPPER(COALESCE({col}, ''))"
    pap_cond = (
        f"({u} LIKE '%PAPILLON%' OR {u} LIKE '%SIGNATURE%' OR {u} LIKE '%SIGNTURE%' "
        f"OR {u} LIKE '%SIGNEE%' OR {u} LIKE '%SIGNE%' OR {u} LIKE '%VICE DE FORME%' "
        f"OR {u} LIKE '%SURCHARGE%' OR {u} LIKE '%RATURE%' OR {u} LIKE '%IRRÉGULIER%' "
        f"OR {u} LIKE '%IRREGULIER%' OR {u} LIKE '%BARRÉ%' OR {u} LIKE '%BARRE%' "
        f"OR {u} LIKE '%ENDOSSEMENT%' OR {u} LIKE '%DISCORDANCE%' OR {u} LIKE '%MENTION%' "
        f"OR {u} LIKE '%DECED%' OR {u} LIKE '%DÉCÈS%' OR {u} LIKE '%DECES%' "
        f"OR {u} LIKE '%PRESCRIT%' OR {u} LIKE '%PÉRIMÉ%' OR {u} LIKE '%PERIME%' "
        f"OR {u} LIKE '%CONTREFAIT%' OR {u} LIKE '%FALSIF%' OR {u} LIKE '%MAL PRESENTE%' "
        f"OR {u} LIKE '%MAL SAISIE%' OR {u} LIKE '%ERREUR%')"
    )
    cnp_cond = (
        f"(NOT {pap_cond} AND ("
        f"{u} LIKE '%CNP%' OR {u} LIKE '%ANR%' OR {u} LIKE '%PROVISION%' "
        f"OR {u} LIKE '%INSUFFIS%' OR {u} LIKE '%CLÔTUR%' OR {u} LIKE '%CLOTUR%' "
        f"OR {u} LIKE '%OPPOSITION%' OR {u} LIKE '%INDISPONIBLE%'))"
    )
    if rejet_type == "papillon":
        return pap_cond
    if rejet_type == "cnp":
        return cnp_cond
    if rejet_type == "other":
        return f"(NOT {pap_cond} AND NOT {cnp_cond})"
    return "1=1"


def add_business_days(start: date, days: int) -> date:
    """Ajoute `days` jours ouvrables bancaires (lundi–vendredi, règle BCT Tunisie)."""
    from datetime import timedelta
    cur = start
    added = 0
    while added < days:
        cur += timedelta(days=1)
        if cur.weekday() < 5:  # 0=lun .. 4=ven
            added += 1
    return cur


def legal_info_effet(chq: dict) -> dict:
    """Calcule le régime juridique tunisien (Code de commerce / Loi n° 2024-41) d'un effet."""
    from datetime import timedelta
    type_effet = (chq.get("type_effet") or "cheque").strip().lower()
    montant = float(chq.get("montant") or 0)
    dt_em_str = str(chq.get("date_cheque") or "")[:10]
    dt_pr_str = str(chq.get("date_presentation") or "")[:10]
    dt_ec_str = str(chq.get("date_echeance") or "")[:10]
    dt_pt_str = str(chq.get("protet_date") or "")[:10]
    acceptee = bool(chq.get("acceptee", 1))
    sans_protet = bool(chq.get("sans_protet", 0))
    today = date.today()

    def _parse(s: str) -> date | None:
        if len(s) < 10:
            return None
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").date()
        except ValueError:
            return None

    dt_em = _parse(dt_em_str)
    dt_pr = _parse(dt_pr_str)
    dt_ec = _parse(dt_ec_str)
    dt_pt = _parse(dt_pt_str)

    try:
        seuil_penal = float(get_param("seuil_penal_cheque", 5000) or 5000)
    except Exception:
        seuil_penal = 5000.0
    try:
        plafond_dt = float(get_param("plafond_cheque_dt", 30000) or 30000)
    except Exception:
        plafond_dt = 30000.0
    loi_date_str = str(get_param("date_entree_loi_2024", "2025-02-02") or "2025-02-02")[:10]

    if type_effet == "traite":
        base_int = dt_ec or dt_em
        if acceptee:
            duree_j = 1095
            base_presc = dt_ec or dt_em
            article = "Art. 335 C.com (3 ans contre l'accepteur)"
            regime = "traite_acceptee"
            regime_label = "Traite acceptée — Intérêts dès l'échéance (art. 311 C.com)"
        else:
            duree_j = 365
            base_presc = (dt_pt or dt_ec or dt_em) if not sans_protet else (dt_ec or dt_em)
            article = "Art. 335 C.com (1 an contre tireur / endosseurs)"
            regime = "traite_non_acceptee"
            regime_label = "Traite non acceptée — Intérêts dès l'échéance (art. 311 C.com)"
        restant = max(0, duree_j - (today - base_presc).days) if base_presc else duree_j
        return {
            "type_effet": "traite",
            "regime": regime,
            "regime_label": regime_label,
            "alerte_plafond": False,
            "date_depart_interets": base_int.isoformat() if base_int else "",
            "prescription_jours": duree_j,
            "prescription_restants": restant,
            "prescription_article": article,
        }

    # Chèque (Code de commerce + Loi n° 2024-41 + CPP + COC)
    is_post_loi = bool(dt_em_str and dt_em_str >= loi_date_str)
    loi_date_fr = f"{loi_date_str[8:10]}/{loi_date_str[5:7]}/{loi_date_str[:4]}" if len(loi_date_str) >= 10 else loi_date_str
    loi_badge = (
        f"Nouveau chèque (Loi 2024-41 · ≥ {loi_date_fr})"
        if is_post_loi
        else f"Ancien chèque (< {loi_date_fr})"
    )
    deja_verse = bool(chq.get("attestation") or dt_pr is not None)
    base_int = dt_pr or dt_em
    if deja_verse:
        base_presc = dt_pr or dt_em
        if montant <= seuil_penal:
            duree_j = 5475  # 15 ans action civile (art. 402 COC — dépénalisé ≤ 5 000 DT)
            article = "Art. 398 al. 3 C.com / art. 402 COC (15 ans — action civile)"
        else:
            duree_j = 1095  # 3 ans action pénale (art. 5 CPP)
            article = "Art. 5 CPP (3 ans — action pénale) ; 15 ans au civil (art. 402 COC)"
    else:
        base_presc = dt_em + timedelta(days=8) if dt_em else None
        duree_j = 180  # 6 mois recours cambiaire si non encore versé
        article = "Art. 398 C.com (6 mois cambiaire avant rejet ; 3 ans pénal / 15 ans civil après rejet)"
    restant = max(0, duree_j - (today - base_presc).days) if base_presc else duree_j
    alerte_plafond = is_post_loi and montant > plafond_dt
    if alerte_plafond:
        regime = "plafond_depasse"
        regime_label = f"Dépasse le plafond légal de {plafond_dt:,.0f} DT (Loi 2024-41)".replace(",", " ")
    elif not is_post_loi and montant > plafond_dt:
        regime = "ancien_cheque"
        regime_label = f"Ancien chèque > {plafond_dt:,.0f} DT autorisé · Régime pénal / conciliation".replace(",", " ")
    elif montant <= seuil_penal:
        regime = "civil_loi_2024"
        regime_label = f"Recours civil uniquement (≤ {seuil_penal:,.0f} DT — Loi 2024-41)".replace(",", " ")
    else:
        regime = "penal_loi_2024"
        regime_label = f"Régime pénal / conciliation possible (> {seuil_penal:,.0f} DT — Loi 2024-41)".replace(",", " ")

    bct_preavis_fin = ""
    bct_cnp_pret = False
    if dt_pr is not None and not bool(chq.get("attestation")):
        if classify_motif_rejet(chq.get("motif_refus"))["doc_type"] == "cnp":
            fin_preavis = add_business_days(dt_pr, 7)
            bct_preavis_fin = fin_preavis.isoformat()
            bct_cnp_pret = today >= fin_preavis

    return {
        "type_effet": "cheque",
        "is_post_loi": is_post_loi,
        "loi_badge": loi_badge,
        "regime": regime,
        "regime_label": regime_label,
        "alerte_plafond": alerte_plafond,
        "date_depart_interets": base_int.isoformat() if base_int else "",
        "prescription_jours": duree_j,
        "prescription_restants": restant,
        "prescription_article": article,
        "bct_preavis_fin": bct_preavis_fin,
        "bct_cnp_pret": bct_cnp_pret,
    }


def _fmt_date(val) -> str:
    if val is None: return ""
    if isinstance(val, (date, datetime)): return val.isoformat()[:10]
    s = str(val).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try: return datetime.strptime(s[:10], fmt).strftime("%Y-%m-%d")
        except ValueError: pass
    return s[:10] if s else ""


# ═════════════════════════════════════════════════════════════════════════════
# DÉBITEURS
# ═════════════════════════════════════════════════════════════════════════════

def list_debiteurs(search: str | None = None) -> list[dict]:
    where, params = ["1=1"], []
    if search:
        s = f"%{search}%"
        where.append("(raison_sociale LIKE ? OR telephone LIKE ? OR matricule_fiscal LIKE ?)")
        params += [s, s, s]
    return query(
        f"SELECT * FROM debiteurs WHERE {' AND '.join(where)} "
        "ORDER BY raison_sociale LIMIT 2000", params)


def get_debiteur(debiteur_id: int) -> dict | None:
    r = query("SELECT * FROM debiteurs WHERE id=?", (debiteur_id,))
    return r[0] if r else None


def find_or_create_debiteur(raison_sociale: str, telephone: str = "",
                             telephone2: str = "", banque: str = "") -> int:
    rs = raison_sociale.strip().upper()
    # Chercher par nom exact (insensible à la casse)
    r = query("SELECT id FROM debiteurs WHERE upper(raison_sociale)=?", (rs,))
    if r:
        return r[0]["id"]
    return create_debiteur({
        "raison_sociale": raison_sociale.strip(),
        "telephone": telephone, "telephone2": telephone2,
        "banque": banque,
        "type_personne":"physique","matricule_fiscal":"","cin":"",
        "gerant":"","email":"","adresse":"","gouvernorat":"",
        "agence_bancaire":"","secteur":"","risque":"faible","notes":"",
    })


def create_debiteur(data: dict) -> int:
    return execute("""
        INSERT INTO debiteurs (raison_sociale, type_personne, matricule_fiscal,
            cin, gerant, telephone, telephone2, email, adresse, gouvernorat,
            banque, agence_bancaire, secteur, risque, notes)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        data.get("raison_sociale",""),   data.get("type_personne","physique"),
        data.get("matricule_fiscal",""), data.get("cin",""),
        data.get("gerant",""),           data.get("telephone",""),
        data.get("telephone2",""),       data.get("email",""),
        data.get("adresse",""),          data.get("gouvernorat",""),
        data.get("banque",""),           data.get("agence_bancaire",""),
        data.get("secteur",""),          data.get("risque","faible"),
        data.get("notes",""),
    ))


def update_debiteur(debiteur_id: int, data: dict):
    allowed = {"raison_sociale","type_personne","matricule_fiscal","cin","gerant",
               "telephone","telephone2","email","adresse","gouvernorat","banque",
               "agence_bancaire","secteur","risque","notes"}
    cols = {k: v for k, v in data.items() if k in allowed}
    if not cols: return
    sets = ", ".join(f"{k}=?" for k in cols)
    execute(f"UPDATE debiteurs SET {sets}, updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?",
            list(cols.values()) + [debiteur_id])


# ═════════════════════════════════════════════════════════════════════════════
# DOSSIERS
# ═════════════════════════════════════════════════════════════════════════════

def next_numero_dossier(prefix: str = "CI", annee: int | None = None) -> str:
    if annee is None: annee = date.today().year
    r = query("SELECT COUNT(*)+1 AS n FROM dossiers WHERE prefix=? AND substr(created_at,1,4)=?",
              (prefix, str(annee)))
    n = r[0]["n"] if r else 1
    return f"{prefix}-{annee}-{str(n).zfill(4)}"


def list_dossiers(statut: str | None = None, search: str | None = None,
                  boite_id: int | None = None,
                  limit: int = 200, offset: int = 0,
                  emplacement_physique: str | None = None,
                  order_by: str | None = None,
                  societe_id: int | None = None,
                  certificat_paiement: int | None = None,
                  rejet_type: str | None = None) -> list[dict]:
    # FTS si recherche texte
    fts_ids = None
    if search and len(search.strip()) >= 2:
        from core.database import fts_search
        fts_ids = fts_search(search.strip())
        if not fts_ids:
            fts_ids = None   # fallback LIKE

    where, params = ["1=1"], []
    if statut and statut != "tous":
        where.append("statut=?"); params.append(statut)
    if boite_id:
        where.append("boite_id=?"); params.append(boite_id)
    if emplacement_physique:
        where.append("emplacements LIKE ?"); params.append(f"%{emplacement_physique}%")
    if societe_id is not None:
        if societe_id == -1:
            where.append("EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = v_dossiers.id AND ch.societe_id IS NULL)")
        else:
            where.append("EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = v_dossiers.id AND ch.societe_id = ?)")
            params.append(societe_id)
    if certificat_paiement is not None:
        if certificat_paiement == 1:
            where.append("EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = v_dossiers.id AND COALESCE(ch.certificat_paiement, 0) = 1)")
        else:
            where.append("NOT EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = v_dossiers.id AND COALESCE(ch.certificat_paiement, 0) = 1)")
    if rejet_type in ("cnp", "papillon", "other"):
        rc = sql_rejet_type_clause("ch.motif_refus", rejet_type)
        where.append(f"EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = v_dossiers.id AND {rc})")
    if fts_ids is not None:
        where.append(f"id IN ({','.join('?'*len(fts_ids))})")
        params.extend(fts_ids)
    elif search:
        s = f"%{search}%"
        where.append("(raison_sociale LIKE ? OR numero_dossier LIKE ? OR boite_code LIKE ? OR chemise LIKE ? OR id IN (SELECT dossier_id FROM cheques WHERE numero_cheque LIKE ?))")
        params += [s, s, s, s, s]
    params += [limit, offset]

    order_clause = "priorite_score DESC, date_premier_cheque ASC"
    if order_by:
        allowed = {
            "numero_dossier", "raison_sociale", "nb_cheques", "montant_total",
            "date_premier_cheque", "anciennete_jours", "interets_courus",
            "statut", "priorite_score", "boite_code", "total_creance",
            "societes_cheques", "nb_certificats_paiement",
        }
        parts = order_by.strip().split()
        if len(parts) >= 1 and parts[0] in allowed:
            direction = "ASC"
            if len(parts) >= 2 and parts[1].upper() in ("ASC", "DESC"):
                direction = parts[1].upper()
            order_clause = f"{parts[0]} {direction}"
            if parts[0] != "numero_dossier":
                order_clause += ", numero_dossier ASC"

    return query(f"""
        SELECT id, numero_dossier, prefix, statut, boite_id,
               societes_cheques, nb_certificats_paiement,
               certificat_paiement, certificat_paiement_date, certificat_paiement_ref,
               raison_sociale, telephone, risque, boite_code,
               nb_cheques, nb_traites, nb_cheques_civils, nb_cheques_plafond_depasse,
               types_effets, montant_total, date_premier_cheque,
               date_dernier_cheque, anciennete_jours,
               jours_avant_prescription, interets_courus,
               total_creance, priorite_score,
               next_action_date, next_action_type,
               agent_responsable, derniere_action, banques
        FROM v_dossiers
        WHERE {' AND '.join(where)}
        ORDER BY {order_clause}
        LIMIT ? OFFSET ?
    """, params)


def get_dossier(dossier_id: int) -> dict | None:
    r = query("SELECT * FROM v_dossiers WHERE id=?", (dossier_id,))
    return r[0] if r else None


def count_dossiers(
    statut: str | None = None,
    certificat_paiement: int | None = None,
    societe_id: int | None = None,
    rejet_type: str | None = None,
) -> int:
    where, params = ["1=1"], []
    if statut and statut != "tous":
        where.append("statut=?"); params.append(statut)
    if societe_id is not None:
        if societe_id == -1:
            where.append("EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = dossiers.id AND ch.societe_id IS NULL)")
        else:
            where.append("EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = dossiers.id AND ch.societe_id = ?)")
            params.append(societe_id)
    if certificat_paiement is not None:
        if certificat_paiement == 1:
            where.append("EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = dossiers.id AND COALESCE(ch.certificat_paiement, 0) = 1)")
        else:
            where.append("NOT EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = dossiers.id AND COALESCE(ch.certificat_paiement, 0) = 1)")
    if rejet_type in ("cnp", "papillon", "other"):
        rc = sql_rejet_type_clause("ch.motif_refus", rejet_type)
        where.append(f"EXISTS (SELECT 1 FROM cheques ch WHERE ch.dossier_id = dossiers.id AND {rc})")
    r = query(f"SELECT COUNT(*) AS n FROM dossiers WHERE {' AND '.join(where)}", params)
    return r[0]["n"] if r else 0


def create_dossier(data: dict) -> int:
    did = execute("""
        INSERT INTO dossiers (
            numero_dossier, prefix, debiteur_id, boite_id, statut,
            taux_interet, ref_bordereau, src_nom, src_ref, src_commission_pct,
            src_date_mandat, irr_motif, irr_date, chemise, emplacement_physique,
            agent_responsable, notes_internes, source_feuille, tribunal,
            certificat_paiement, certificat_paiement_date, certificat_paiement_ref
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        data.get("numero_dossier"),
        data.get("prefix","CI"),
        data.get("debiteur_id"),
        data.get("boite_id"),
        data.get("statut","impaye"),
        data.get("taux_interet", 8.0),
        data.get("ref_bordereau",""),
        data.get("src_nom",""),
        data.get("src_ref",""),
        data.get("src_commission_pct", 0),
        _fmt_date(data.get("src_date_mandat")),
        data.get("irr_motif",""),
        _fmt_date(data.get("irr_date")),
        data.get("chemise",""),
        data.get("emplacement_physique",""),
        data.get("agent_responsable",""),
        data.get("notes_internes",""),
        data.get("source_feuille",""),
        data.get("tribunal",""),
        1 if data.get("certificat_paiement") else 0,
        _fmt_date(data.get("certificat_paiement_date")),
        data.get("certificat_paiement_ref",""),
    ))
    return did


def create_dossier_complet(data: dict, cheques: list[dict]) -> int:
    """Crée un dossier complet (dossier, historique, chèques) dans une transaction atomique."""
    from core.database import DB
    with DB() as conn:
        # 0. Vérification des doublons d'effets (par type_effet)
        for chq in cheques:
            t_eff = (chq.get("type_effet") or "cheque").strip().lower()
            chq["type_effet"] = t_eff
            num_norm = normalize_numero_cheque(chq.get("numero"), type_effet=t_eff)
            chq["numero"] = num_norm
            if t_eff == "cheque" and num_norm and num_norm.isdigit() and len(num_norm) == 7:
                res = conn.execute(
                    "SELECT id, dossier_id FROM cheques "
                    "WHERE COALESCE(type_effet,'cheque')='cheque' AND ("
                    "  numero_cheque=? OR ("
                    "    trim(numero_cheque) != '' AND length(trim(numero_cheque)) < 7 "
                    "    AND trim(numero_cheque) NOT GLOB '*[^0-9]*' "
                    "    AND printf('%07d', CAST(trim(numero_cheque) AS INTEGER)) = ?"
                    "  )"
                    ")",
                    (num_norm, num_norm),
                ).fetchone()
            elif num_norm:
                res = conn.execute(
                    "SELECT id, dossier_id FROM cheques WHERE COALESCE(type_effet,'cheque')=? AND numero_cheque=?",
                    (t_eff, num_norm),
                ).fetchone()
            else:
                res = None
            if res:
                lbl_eff = "La traite" if t_eff == "traite" else "Le chèque"
                raise ValueError(f"{lbl_eff} N° {num_norm} existe déjà dans la base !")
        
        # 1. Insertion du dossier
        cur = conn.execute("""
            INSERT INTO dossiers (
                numero_dossier, prefix, debiteur_id, boite_id, statut,
                taux_interet, ref_bordereau, src_nom, src_ref, src_commission_pct,
                src_date_mandat, irr_motif, irr_date, chemise, emplacement_physique,
                agent_responsable, notes_internes, source_feuille, tribunal,
                certificat_paiement, certificat_paiement_date, certificat_paiement_ref
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            data.get("numero_dossier"),
            data.get("prefix","CI"),
            data.get("debiteur_id"),
            data.get("boite_id"),
            data.get("statut","impaye"),
            data.get("taux_interet", 8.0),
            data.get("ref_bordereau",""),
            data.get("src_nom",""),
            data.get("src_ref",""),
            data.get("src_commission_pct", 0),
            _fmt_date(data.get("src_date_mandat")),
            data.get("irr_motif",""),
            _fmt_date(data.get("irr_date")),
            data.get("chemise",""),
            data.get("emplacement_physique",""),
            data.get("agent_responsable",""),
            data.get("notes_internes",""),
            data.get("source_feuille",""),
            data.get("tribunal",""),
            1 if data.get("certificat_paiement") else 0,
            _fmt_date(data.get("certificat_paiement_date")),
            data.get("certificat_paiement_ref",""),
        ))
        did = cur.lastrowid
        
        # 2. Insertion de l'historique
        conn.execute("""
            INSERT INTO historique_numeros
                (dossier_id, numero, type_numero, source, notes)
            VALUES (?,?,?,?,?)
        """, (did, data.get("numero_dossier"), "interne", "Création manuelle", "Classement initial"))

        # 3. Insertion des chèques / traites
        for chq in cheques:
            c_cert = 1 if chq.get("certificat_paiement") else 0
            t_eff = (chq.get("type_effet") or "cheque").strip().lower()
            conn.execute("""
                INSERT INTO cheques (dossier_id, numero_cheque, banque, montant,
                                     date_cheque, motif_refus, attestation, notes, societe_id,
                                     certificat_paiement, certificat_paiement_date, certificat_paiement_ref,
                                     type_effet, date_presentation, date_echeance, acceptee,
                                     avaliseur, sans_protet, protet_recu, protet_date, huissier_nom, rib_tire)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (did, chq["numero"], chq["banque"], chq["montant"], chq["date_cheque"],
                  chq.get("motif",""), 1 if chq.get("attestation") else 0, chq.get("notes",""),
                  chq.get("societe_id"),
                  c_cert,
                  _fmt_date(chq.get("certificat_paiement_date")) if c_cert else "",
                  chq.get("certificat_paiement_ref", "") if c_cert else "",
                  t_eff,
                  _fmt_date(chq.get("date_presentation")),
                  _fmt_date(chq.get("date_echeance")),
                  1 if chq.get("acceptee", 1) else 0,
                  (chq.get("avaliseur") or "").strip(),
                  1 if chq.get("sans_protet") else 0,
                  1 if chq.get("protet_recu") else 0,
                  _fmt_date(chq.get("protet_date")) if chq.get("protet_recu") else "",
                  (chq.get("huissier_nom") or "").strip() if chq.get("protet_recu") else "",
                  (chq.get("rib_tire") or "").strip()))
        
        return did if did is not None else 0

def update_dossier(dossier_id: int, data: dict):
    allowed = {
        "statut","sous_statut","priorite_score","next_action_date","next_action_type",
        "src_nom","src_ref","src_commission_pct","src_date_mandat","ref_bordereau",
        "avocat_nom","tribunal","ref_judiciaire","date_injonction",
        "accord_montant","accord_date","accord_rabais_pct",
        "irr_motif","irr_date","irr_pieces",
        "boite_id","chemise","emplacement_physique",
        "certificat_paiement","certificat_paiement_date","certificat_paiement_ref",
        "plainte_penale","plainte_date","plainte_ref",
        "agent_responsable","notes_internes","taux_interet","debiteur_id",
    }
    cols = {k: v for k, v in data.items() if k in allowed}
    if not cols: return
    sets = ", ".join(f"{k}=?" for k in cols)
    execute(f"UPDATE dossiers SET {sets}, updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?",
            list(cols.values()) + [dossier_id])


def update_statut(dossier_id: int, statut: str, sous_statut: str = ""):
    execute("UPDATE dossiers SET statut=?, sous_statut=? WHERE id=?",
            (statut, sous_statut, dossier_id))
    
    # Synchronisation des chèques avec le statut global
    if statut in ('regle', 'irrecouvrables'):
        execute("UPDATE cheques SET statut_cheque=? WHERE dossier_id=? AND statut_cheque NOT IN ('regle', 'irrecouvrables')", (statut, dossier_id))
    elif statut == 'impaye':
        # Revenir à impayé uniquement si aucun vrai paiement partiel/total n'a été fait
        execute("UPDATE cheques SET statut_cheque='impaye' WHERE dossier_id=? AND statut_cheque IN ('regle', 'irrecouvrables') AND COALESCE(montant_rembourse,0) = 0", (dossier_id,))

def update_score(dossier_id: int, score: int):
    execute("UPDATE dossiers SET priorite_score=? WHERE id=?", (score, dossier_id))


def log_audit(
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    details: str = "",
    agent_nom: str = "",
) -> None:
    """Enregistre un événement sensible dans le journal d'audit (ne bloque jamais l'opération)."""
    try:
        agent = agent_nom or session.get_agent() or "Système"
        execute(
            "INSERT INTO audit_log (agent_nom, action, entity_type, entity_id, details) VALUES (?,?,?,?,?)",
            (agent, action, entity_type, entity_id, details[:500]),
        )
    except Exception as e:
        log.warning(f"log_audit échoué ({action} {entity_type}#{entity_id}): {e}")


def list_audit_logs(
    limit: int = 300,
    search: str | None = None,
    action: str | None = None,
) -> list[dict]:
    """Retourne les entrées récentes du journal d'audit."""
    where, params = ["1=1"], []
    if action:
        where.append("action = ?")
        params.append(action)
    if search:
        s = f"%{search}%"
        where.append("(agent_nom LIKE ? OR action LIKE ? OR entity_type LIKE ? OR details LIKE ?)")
        params.extend([s, s, s, s])
    params.append(limit)
    return query(
        f"SELECT * FROM audit_log WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
        tuple(params),
    )


def delete_dossier(dossier_id: int):
    r = query("SELECT numero_dossier FROM dossiers WHERE id=?", (dossier_id,))
    num = r[0]["numero_dossier"] if r else str(dossier_id)
    execute("DELETE FROM dossiers WHERE id=?", (dossier_id,))
    log_audit("DOSSIER_SUPPR", "dossier", dossier_id, f"Suppression dossier {num}")


# ═════════════════════════════════════════════════════════════════════════════
# CHÈQUES (du dossier)
# ═════════════════════════════════════════════════════════════════════════════

def list_cheques(dossier_id: int) -> list[dict]:
    return query("""
        SELECT c.*, s.nom AS societe_nom
        FROM cheques c
        LEFT JOIN societes s ON c.societe_id = s.id
        WHERE c.dossier_id=?
        ORDER BY c.date_cheque ASC
    """, (dossier_id,))


def get_cheque(cheque_id: int) -> dict | None:
    """Récupère les détails d'un chèque avec les infos du débiteur."""
    r = query("""
        SELECT c.*, d.numero_dossier, d.taux_interet, d.irr_motif,
               de.raison_sociale, de.matricule_fiscal, de.cin,
               s.nom AS societe_nom
        FROM cheques c
        JOIN dossiers d ON c.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        LEFT JOIN societes s ON c.societe_id = s.id
        WHERE c.id = ?
    """, (cheque_id,))
    return r[0] if r else None


def list_cheques_impayes(search: str | None = None) -> list[dict]:
    """Liste les chèques impayés non encore en SRC."""
    where = ["c.statut_cheque = 'impaye'", "c.is_src = 0"]
    params = []
    if search:
        s = f"%{search}%"
        where.append("(c.numero_cheque LIKE ? OR de.raison_sociale LIKE ?)")
        params += [s, s]
    
    return query(f"""
        SELECT c.*, d.numero_dossier, de.raison_sociale
        FROM cheques c
        JOIN dossiers d ON c.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE {' AND '.join(where)}
        ORDER BY c.date_cheque ASC
    """, params)


def add_cheque(dossier_id: int, numero: str, banque: str, montant: float,
               date_cheque: str, motif: str = "", attestation: bool = False,
               notes: str = "", societe_id: int | None = None,
               certificat_paiement: bool = False,
               certificat_paiement_date: str = "",
               certificat_paiement_ref: str = "",
               type_effet: str = "cheque",
               date_presentation: str = "",
               date_echeance: str = "",
               acceptee: bool = True,
               avaliseur: str = "",
               sans_protet: bool = False,
               protet_recu: bool = False,
               protet_date: str = "",
               huissier_nom: str = "",
               frais_protet: float = 0.0,
               injonction_statut: str = "",
               injonction_ref: str = "",
               injonction_date: str = "",
               rib_tire: str = "") -> int:
    c_cert = 1 if certificat_paiement else 0
    c_dt = _fmt_date(certificat_paiement_date) if c_cert else ""
    c_ref = (certificat_paiement_ref or "").strip() if c_cert else ""
    t_eff = (type_effet or "cheque").strip().lower()
    num_norm = normalize_numero_cheque(numero, type_effet=t_eff)
    inj_st = (injonction_statut or "").strip()
    with DB() as conn:
        cur = conn.execute("""
            INSERT INTO cheques (dossier_id, numero_cheque, banque, montant,
                                 date_cheque, motif_refus, attestation, notes, societe_id,
                                 certificat_paiement, certificat_paiement_date, certificat_paiement_ref,
                                 type_effet, date_presentation, date_echeance, acceptee,
                                 avaliseur, sans_protet, protet_recu, protet_date, huissier_nom,
                                 frais_protet, injonction_statut, injonction_ref, injonction_date, rib_tire)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (dossier_id, num_norm, banque, montant, date_cheque,
              motif, 1 if attestation else 0, notes, societe_id,
              c_cert, c_dt, c_ref,
              t_eff,
              _fmt_date(date_presentation),
              _fmt_date(date_echeance),
              1 if acceptee else 0,
              (avaliseur or "").strip(),
              1 if sans_protet else 0,
              1 if protet_recu else 0,
              _fmt_date(protet_date) if protet_recu else "",
              (huissier_nom or "").strip() if protet_recu else "",
              round(max(0.0, float(frais_protet or 0)), 3),
              inj_st,
              (injonction_ref or "").strip() if inj_st else "",
              _fmt_date(injonction_date) if inj_st else "",
              (rib_tire or "").strip()))
        # Si le dossier était marqué comme "regle", on le repasse en "impaye"
        conn.execute("UPDATE dossiers SET statut='impaye', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=? AND statut='regle'", (dossier_id,))
        return cur.lastrowid if cur.lastrowid is not None else 0


def update_cheque(cheque_id: int, data: dict):
    allowed = {"numero_cheque","banque","montant","date_cheque",
               "motif_refus","attestation","statut_cheque","notes",
               "montant_rembourse","remise_principal","date_remboursement",
               "arp_recue","arp_date","arp_ref","societe_id",
               "certificat_paiement","certificat_paiement_date","certificat_paiement_ref",
               "type_effet","date_presentation","date_echeance","acceptee",
               "avaliseur","sans_protet","protet_recu","protet_date","huissier_nom",
               "frais_protet","injonction_statut","injonction_ref","injonction_date","rib_tire"}
    cols = {k: v for k, v in data.items() if k in allowed}
    if not cols: return
    # Récupérer dossier_id, type_effet et champs sensibles avant la mise à jour
    r = query(
        "SELECT dossier_id, type_effet, numero_cheque, montant, statut_cheque, certificat_paiement FROM cheques WHERE id=?",
        (cheque_id,),
    )
    old = r[0] if r else {}
    dossier_id = old.get("dossier_id")
    t_eff = str(cols.get("type_effet") or old.get("type_effet") or "cheque").strip().lower()
    if "type_effet" in cols:
        cols["type_effet"] = t_eff
    if "numero_cheque" in cols:
        cols["numero_cheque"] = normalize_numero_cheque(cols["numero_cheque"], type_effet=t_eff)
    sets = ", ".join(f"{k}=?" for k in cols)
    
    with DB() as conn:
        conn.execute(f"UPDATE cheques SET {sets} WHERE id=?",
                     list(cols.values()) + [cheque_id])
        
        if dossier_id:
            # Vérifier si tous les titres actifs du dossier sont réglés (hors irrécouvrables)
            remaining = conn.execute(
                "SELECT COUNT(*) FROM cheques WHERE dossier_id=? AND statut_cheque NOT IN ('regle','irrecouvrables')",
                (dossier_id,)
            ).fetchone()[0]
            has_regle = conn.execute(
                "SELECT COUNT(*) FROM cheques WHERE dossier_id=? AND statut_cheque='regle'",
                (dossier_id,)
            ).fetchone()[0]

            if remaining > 0:
                d_stat = conn.execute("SELECT statut FROM dossiers WHERE id=?", (dossier_id,)).fetchone()
                if d_stat and d_stat[0] == 'regle':
                    conn.execute("UPDATE dossiers SET statut='impaye', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?", (dossier_id,))
            elif has_regle > 0:
                conn.execute("UPDATE dossiers SET statut='regle', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?", (dossier_id,))

    # Journalisation d'audit pour les modifications sensibles
    num_chq = cols.get("numero_cheque") or old.get("numero_cheque") or str(cheque_id)
    changes = []
    if "montant" in cols and abs(float(cols["montant"] or 0) - float(old.get("montant") or 0)) >= 0.001:
        changes.append(f"montant {float(old.get('montant') or 0):.3f} → {float(cols['montant'] or 0):.3f} DT")
    if "statut_cheque" in cols and cols["statut_cheque"] != old.get("statut_cheque"):
        changes.append(f"statut {old.get('statut_cheque')} → {cols['statut_cheque']}")
    if changes:
        log_audit("CHEQUE_MODIF", "cheque", cheque_id, f"Titre N°{num_chq} (dossier #{dossier_id}) : " + ", ".join(changes))
    if "certificat_paiement" in cols and int(cols["certificat_paiement"] or 0) == 1 and int(old.get("certificat_paiement") or 0) == 0:
        ref_c = cols.get("certificat_paiement_ref") or ""
        log_audit("CERTIFICAT_DELIVRE", "cheque", cheque_id, f"Certificat délivré pour titre N°{num_chq} (dossier #{dossier_id})" + (f" · Réf {ref_c}" if ref_c else ""))


INJONCTION_STATUTS: list[tuple[str, str]] = [
    ("", "— Aucune procédure —"),
    ("mise_en_demeure", "1. Mise en demeure (huissier)"),
    ("requete", "2. Requête injonction de payer"),
    ("ordonnance", "3. Ordonnance rendue (أمر بالدفع)"),
    ("signifiee", "4. Ordonnance signifiée"),
    ("opposition", "5. Opposition du tiré"),
    ("execution", "6. Exécution / Saisie"),
]

INJONCTION_LABELS: dict[str, str] = dict(INJONCTION_STATUTS)


def enregistrer_protet_injonction(
    cheque_id: int,
    protet_recu: bool,
    protet_date: str = "",
    huissier_nom: str = "",
    frais_protet: float = 0.0,
    injonction_statut: str = "",
    injonction_ref: str = "",
    injonction_date: str = "",
    notes: str = "",
) -> None:
    """Met à jour le protêt et/ou le suivi d'injonction de payer d'une traite + trace dans actions & audit."""
    chq = get_cheque(cheque_id)
    if not chq:
        raise ValueError("Traite introuvable.")
    dossier_id = chq["dossier_id"]
    inj_st = (injonction_statut or "").strip()
    frais_val = round(max(0.0, float(frais_protet or 0)), 3)

    update_cheque(cheque_id, {
        "protet_recu": 1 if protet_recu else 0,
        "protet_date": _fmt_date(protet_date) if protet_recu else "",
        "huissier_nom": (huissier_nom or "").strip() if protet_recu else "",
        "frais_protet": frais_val,
        "injonction_statut": inj_st,
        "injonction_ref": (injonction_ref or "").strip() if inj_st else "",
        "injonction_date": _fmt_date(injonction_date) if inj_st else "",
    })

    # Basculer le dossier en 'judiciaire' dès la requête d'injonction de payer
    if inj_st in ("requete", "ordonnance", "signifiee", "opposition", "execution"):
        execute(
            "UPDATE dossiers SET statut='judiciaire', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') "
            "WHERE id=? AND statut NOT IN ('regle','irrecouvrables')",
            (dossier_id,),
        )
    elif inj_st == "mise_en_demeure":
        execute(
            "UPDATE dossiers SET statut='mdm', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') "
            "WHERE id=? AND statut IN ('impaye','relance1')",
            (dossier_id,),
        )

    parts = [f"Traite N°{chq.get('numero_cheque', '')}"]
    if protet_recu:
        parts.append(f"Protêt {_fmt_date(protet_date)}" + (f" ({huissier_nom.strip()})" if huissier_nom.strip() else ""))
    if frais_val > 0:
        parts.append(f"Frais protêt/huissier : {frais_val:.3f} DT")
    if inj_st:
        lbl = INJONCTION_LABELS.get(inj_st, inj_st)
        parts.append(f"Injonction : {lbl}" + (f" · Réf {injonction_ref.strip()}" if inj_st and injonction_ref.strip() else ""))
    if notes.strip():
        parts.append(notes.strip())

    detail_txt = " | ".join(parts)
    enregistrer_action(
        dossier_id,
        "Protêt / Injonction traite",
        resultat=INJONCTION_LABELS.get(inj_st, "Protêt enregistré" if protet_recu else "Mis à jour"),
        montant=frais_val,
        notes=detail_txt,
    )
    log_audit("TRAITE_PROCEDURE", "cheque", cheque_id, detail_txt)


def delete_cheque(cheque_id: int):
    # Récupérer le dossier_id avant la suppression
    r = query("SELECT dossier_id, numero_cheque, montant FROM cheques WHERE id=?", (cheque_id,))
    dossier_id = r[0]["dossier_id"] if r else None
    num_chq = r[0]["numero_cheque"] if r else ""
    mt_chq = float(r[0]["montant"] or 0) if r else 0.0
    
    with DB() as conn:
        conn.execute("DELETE FROM cheques WHERE id=?", (cheque_id,))
        
        if dossier_id:
            # Vérifier s'il reste des titres actifs
            rows = conn.execute("SELECT statut_cheque FROM cheques WHERE dossier_id=?", (dossier_id,)).fetchall()
            if rows:
                remaining = sum(1 for row in rows if row[0] not in ('regle', 'irrecouvrables'))
                has_regle = any(row[0] == 'regle' for row in rows)
                if remaining == 0 and has_regle:
                    conn.execute("UPDATE dossiers SET statut='regle', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?", (dossier_id,))
                elif remaining > 0:
                    d_stat = conn.execute("SELECT statut FROM dossiers WHERE id=?", (dossier_id,)).fetchone()
                    if d_stat and d_stat[0] == 'regle':
                        conn.execute("UPDATE dossiers SET statut='impaye', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?", (dossier_id,))
    log_audit("CHEQUE_SUPPR", "cheque", cheque_id, f"Suppression titre N°{num_chq} ({mt_chq:.3f} DT) — dossier #{dossier_id}")


def cheques_stats(dossier_id: int) -> dict:
    r = query("""
        SELECT COUNT(*) AS nb, ROUND(SUM(montant),3) AS total,
               MIN(date_cheque) AS premier, MAX(date_cheque) AS dernier,
               GROUP_CONCAT(DISTINCT banque) AS banques,
               SUM(CASE WHEN arp_recue=1 AND statut_cheque='impaye' THEN 1 ELSE 0 END) AS nb_arp
        FROM cheques WHERE dossier_id=?
    """, (dossier_id,))
    return dict(r[0]) if r else {}


def marquer_arp(
    cheque_id: int,
    arp_date: str,
    arp_ref: str = "",
    encaisser: bool = False,
    agent: str = "",
) -> None:
    """
    Enregistre une ARP (Attestation de Reconstitution de Provision) sur un chèque.
    - Marque arp_recue=1, enregistre date et référence.
    - Si encaisser=True : passe le chèque en statut 'regle' et enregistre
      une action "ARP reçue + encaissement" sur le dossier.
    - Si encaisser=False : enregistre uniquement l'action "ARP reçue" sans solder.
    """
    today = date.today().isoformat()
    arp_d = _fmt_date(arp_date) or today

    # Récupérer les infos du chèque
    rows = query("SELECT * FROM cheques WHERE id=?", (cheque_id,))
    if not rows:
        raise ValueError(f"Chèque {cheque_id} introuvable")
    chq = rows[0]
    dossier_id = chq["dossier_id"]
    montant    = float(chq["montant"])
    paid       = float(chq.get("montant_rembourse") or 0.0)
    disc       = float(chq.get("remise_principal") or 0.0)
    reste_du   = max(0.0, round(montant - paid - disc, 3))
    agent_nom  = agent or session.get_agent()

    with DB() as conn:
        if encaisser:
            # ARP + encaissement immédiat (sans double-comptabiliser un éventuel paiement partiel)
            new_paid = round(paid + reste_du, 3)
            conn.execute("""
                UPDATE cheques SET
                    arp_recue=1, arp_date=?, arp_ref=?,
                    statut_cheque='regle',
                    montant_rembourse=?,
                    date_remboursement=?,
                    is_src=0
                WHERE id=?
            """, (arp_d, arp_ref, new_paid, today, cheque_id))

            # Enregistrer un paiement formel uniquement pour le reste dû (avec agent_nom)
            if reste_du > 0.0005:
                import json
                conn.execute("""
                    INSERT INTO paiements
                        (dossier_id, date_paiement, montant_verse,
                         mode_paiement, ref_paiement, cheques_soldes, agent_nom, notes, solder_dossier)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (
                    dossier_id, today, reste_du,
                    "ARP", arp_ref,
                    json.dumps([cheque_id]),
                    agent_nom,
                    f"Encaissement après ARP  ({arp_ref})",
                    0
                ))

                # Synchroniser l'échéancier éventuel
                reliquat_ech = reste_du
                echeances = conn.execute("""
                    SELECT id, montant_du, montant_paye
                    FROM echeances
                    WHERE dossier_id = ? AND statut NOT IN ('regle', 'paye')
                    ORDER BY date_echeance ASC, numero_verse ASC
                """, (dossier_id,)).fetchall()
                for ech in echeances:
                    if reliquat_ech <= 0:
                        break
                    due = float(ech["montant_du"] or 0) - float(ech["montant_paye"] or 0)
                    if due <= 0:
                        continue
                    paye_ech = min(reliquat_ech, due)
                    new_tot_ech = round(float(ech["montant_paye"] or 0) + paye_ech, 3)
                    new_st_ech = 'regle' if new_tot_ech >= (float(ech["montant_du"]) - 0.005) else 'partiel'
                    conn.execute("""
                        UPDATE echeances SET
                            montant_paye=?, statut=?, date_paiement=?,
                            mode_paiement='ARP', ref_paiement=?
                        WHERE id=?
                    """, (new_tot_ech, new_st_ech, today, arp_ref, ech["id"]))
                    reliquat_ech = round(reliquat_ech - paye_ech, 3)

            # Vérifier si tous les titres actifs du dossier sont réglés
            remaining = conn.execute(
                "SELECT COUNT(*) FROM cheques WHERE dossier_id=? AND statut_cheque NOT IN ('regle','irrecouvrables')",
                (dossier_id,)
            ).fetchone()[0]
            if remaining == 0:
                conn.execute(
                    "UPDATE dossiers SET statut='regle', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?",
                    (dossier_id,)
                )

            action_notes = (f"ARP reçue le {arp_d} — encaissement immédiat. "
                            f"Réf: {arp_ref}. Montant encaissé: {reste_du:.3f} DT.")
            conn.execute("""
                INSERT INTO actions (dossier_id, type_action, agent, resultat, montant, notes, date_action)
                VALUES (?,?,?,?,?,?,?)
            """, (dossier_id, "ARP reçue", agent_nom,
                  "Encaissé après reconstitution provision",
                  reste_du, action_notes, today))
        else:
            # ARP reçue, représentation en attente
            conn.execute("""
                UPDATE cheques SET arp_recue=1, arp_date=?, arp_ref=?
                WHERE id=?
            """, (arp_d, arp_ref, cheque_id))

            action_notes = (f"ARP reçue le {arp_d} — représentation en attente. "
                            f"Réf: {arp_ref}.")
            conn.execute("""
                INSERT INTO actions (dossier_id, type_action, agent, resultat, montant, notes, date_action)
                VALUES (?,?,?,?,?,?,?)
            """, (dossier_id, "ARP reçue", agent_nom,
                  "Provision reconstituée — à représenter",
                  0, action_notes, today))



# ═════════════════════════════════════════════════════════════════════════════
# PAIEMENTS
# ═════════════════════════════════════════════════════════════════════════════

def list_paiements(dossier_id: int) -> list[dict]:
    """Liste tous les paiements enregistrés pour un dossier."""
    return query("""
        SELECT * FROM paiements WHERE dossier_id=? ORDER BY date_paiement DESC
    """, (dossier_id,))


def get_paiement(pay_id: int) -> dict | None:
    """Récupère un paiement spécifique par son identifiant."""
    r = query("SELECT * FROM paiements WHERE id=?", (pay_id,))
    return r[0] if r else None



def enregistrer_paiement(
    dossier_id: int,
    cheque_ids: list[int],           # chèques soldés par ce paiement
    montant_verse: float,            # montant effectivement encaissé
    remise_interets: float = 0.0,    # intérêts remis
    remise_principal: float = 0.0,   # rabais sur capital
    mode_paiement: str = "",
    ref_paiement: str = "",
    notes: str = "",
    solder_dossier: bool = False,    # passer le dossier en statut 'regle'
    agent_nom: str = "",
    frais_src: float = 0.0,
) -> int:
    """
    Enregistre un paiement et marque les chèques correspondants comme 'regle'.
    Si solder_dossier=True, le dossier passe en statut 'regle'.
    Retourne l'ID du paiement créé.
    """
    if not agent_nom:
        agent_nom = session.get_agent()
    import json
    today = date.today().isoformat()

    with DB() as conn:
        # 1. Enregistrer le paiement
        cur = conn.execute("""
            INSERT INTO paiements
                (dossier_id, date_paiement, montant_verse,
                 remise_interets, remise_principal,
                 mode_paiement, ref_paiement, cheques_soldes, agent_nom, notes, solder_dossier, frais_src)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            dossier_id, today, montant_verse,
            remise_interets, remise_principal,
            mode_paiement, ref_paiement,
            json.dumps(cheque_ids), agent_nom, notes,
            1 if solder_dossier else 0,
            frais_src
        ))
        pay_id = cur.lastrowid

        # 2. Allouer la remise capital puis le versement sur le RESTE DÛ de chaque chèque
        #    (plafonné au nominal pour ne jamais imputer les intérêts/frais sur le capital),
        #    avec report d'arrondi sur le dernier chèque et conservation de l'historique SRC.
        cheques_data = []
        if cheque_ids:
            placeholders = ",".join("?" * len(cheque_ids))
            rows = conn.execute(
                f"SELECT id, montant, COALESCE(montant_rembourse, 0) as paid, COALESCE(remise_principal, 0) as disc "
                f"FROM cheques WHERE id IN ({placeholders}) ORDER BY date_cheque ASC, id ASC",
                cheque_ids
            ).fetchall()
            cheques_data = [dict(r) for r in rows]

        dues = [max(0.0, round(float(c["montant"]) - float(c["paid"]) - float(c["disc"]), 3)) for c in cheques_data]
        total_due = round(sum(dues), 3)
        target_disc = min(max(0.0, round(float(remise_principal), 3)), total_due)
        target_verse = min(max(0.0, round(float(montant_verse), 3)), max(0.0, round(total_due - target_disc, 3)))

        rem_disc_left = target_disc
        rem_verse_left = target_verse
        active_indices = [i for i, d in enumerate(dues) if d > 0]
        last_active_idx = active_indices[-1] if active_indices else -1

        for idx, chq in enumerate(cheques_data):
            chq_id = chq["id"]
            chq_montant = float(chq["montant"])
            due = dues[idx]
            if due <= 0:
                rem_princ = 0.0
                alloc_verse = 0.0
            elif idx == last_active_idx:
                rem_princ = min(due, round(rem_disc_left, 3))
                alloc_verse = min(max(0.0, round(due - rem_princ, 3)), round(rem_verse_left, 3))
            else:
                prop = due / total_due if total_due > 0 else 0.0
                rem_princ = min(due, round(target_disc * prop, 3))
                alloc_verse = min(max(0.0, round(due - rem_princ, 3)), round(target_verse * prop, 3))
            rem_disc_left = round(max(0.0, rem_disc_left - rem_princ), 3)
            rem_verse_left = round(max(0.0, rem_verse_left - alloc_verse), 3)

            # Nouveau montant total remboursé sur ce chèque
            total_after = round(float(chq["paid"]) + float(chq["disc"]) + alloc_verse + rem_princ, 3)

            new_statut = 'regle' if total_after >= (chq_montant - 0.005) else (
                'partiellement' if total_after > 0.005 else 'impaye'
            )

            conn.execute("""
                UPDATE cheques SET
                    statut_cheque      = ?,
                    montant_rembourse  = ROUND(COALESCE(montant_rembourse, 0) + ?, 3),
                    remise_principal   = ROUND(COALESCE(remise_principal, 0) + ?, 3),
                    date_remboursement = CASE WHEN ? > 0 OR ? > 0 THEN ? ELSE date_remboursement END,
                    is_src = CASE WHEN ? = 'regle' THEN 0 ELSE is_src END
                WHERE id = ?
            """, (new_statut, alloc_verse, rem_princ, alloc_verse, rem_princ, today, new_statut, chq_id))


        # 3. Synchroniser avec l'échéancier (si présent)
        # On alloue le montant versé aux échéances en attente par ordre chronologique
        reliquat_ech = montant_verse
        if reliquat_ech > 0:
            echeances = conn.execute("""
                SELECT id, montant_du, montant_paye 
                FROM echeances 
                WHERE dossier_id = ? AND statut NOT IN ('regle', 'paye')
                ORDER BY date_echeance ASC, numero_verse ASC
            """, (dossier_id,)).fetchall()
            
            for ech in echeances:
                if reliquat_ech <= 0: break
                
                due = ech["montant_du"] - (ech["montant_paye"] or 0)
                if due <= 0: continue
                
                paye_sur_cette_ech = min(reliquat_ech, due)
                new_total_paye = (ech["montant_paye"] or 0) + paye_sur_cette_ech
                new_statut = 'regle' if new_total_paye >= (ech["montant_du"] - 0.005) else 'partiel'
                
                conn.execute("""
                    UPDATE echeances SET
                        montant_paye = ?,
                        statut = ?,
                        date_paiement = ?,
                        mode_paiement = ?,
                        ref_paiement = ?
                    WHERE id = ?
                """, (new_total_paye, new_statut, today, mode_paiement, ref_paiement, ech["id"]))
                
                reliquat_ech -= paye_sur_cette_ech

        # 4. Enregistrer l'action
        parts = []
        if remise_interets > 0:
            parts.append(f"Remise intérêts : {remise_interets:.3f} DT")
        if remise_principal > 0:
            parts.append(f"Rabais principal : {remise_principal:.3f} DT")
        notes_action = f"Paiement {mode_paiement} {ref_paiement}. Versé : {montant_verse:.3f} DT."
        if parts:
            notes_action += " | " + " | ".join(parts)
        if notes:
            notes_action += f" | {notes}"

        conn.execute("""
            INSERT INTO actions (dossier_id, type_action, agent, resultat, montant, notes, date_action)
            VALUES (?,?,?,?,?,?,?)
        """, (
            dossier_id, "Paiement reçu", agent_nom,
            f"Réglé — {len(cheque_ids)} chèque(s)",
            montant_verse, notes_action, today
        ))

        # 5. Solder le dossier uniquement lorsqu'aucun titre actif ne reste impayé
        remaining = conn.execute(
            "SELECT COUNT(*) FROM cheques WHERE dossier_id=? AND statut_cheque NOT IN ('regle','irrecouvrables')",
            (dossier_id,)
        ).fetchone()[0]
        if remaining == 0:
            conn.execute(
                "UPDATE dossiers SET statut='regle', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?",
                (dossier_id,)
            )

    pid = pay_id if pay_id is not None else 0
    log_audit(
        "PAIEMENT_AJOUT",
        "paiement",
        pid,
        f"Dossier #{dossier_id} · Versé {montant_verse:.3f} DT · Remise cap. {remise_principal:.3f} DT · Mode {mode_paiement} · {len(cheque_ids)} titre(s)",
        agent_nom=agent_nom,
    )
    return pid


def supprimer_paiement(pay_id: int, action_id: int | None = None):
    """
    Supprime un paiement et restaure l'état des chèques, échéancier et dossier associés.
    """
    r = query("SELECT * FROM paiements WHERE id=?", (pay_id,))
    if not r:
        raise ValueError("Paiement introuvable")
    pay = r[0]

    if pay.get("is_remis_caisse"):
        raise ValueError("Impossible de supprimer un paiement déjà remis en caisse.")

    dossier_id = pay["dossier_id"]
    montant_verse = pay["montant_verse"] or 0.0
    remise_principal = pay["remise_principal"] or 0.0
    cheques_soldes = []
    
    import json
    if pay.get("cheques_soldes"):
        try:
            cheques_soldes = json.loads(pay["cheques_soldes"])
        except Exception as e:
            log.warning(f"supprimer_paiement: JSON cheques_soldes invalide (paiement {pay_id}): {e}")

    with DB() as conn:
        # 1. Restaurer l'état des chèques proportionnellement au payé/remise (sans effacer l'historique SRC)
        if cheques_soldes:
            placeholders = ",".join("?" * len(cheques_soldes))
            rows = conn.execute(
                f"SELECT id, montant, COALESCE(montant_rembourse, 0) as paid, COALESCE(remise_principal, 0) as disc, "
                f"COALESCE(date_remboursement, '') as date_remb "
                f"FROM cheques WHERE id IN ({placeholders}) ORDER BY date_cheque DESC, id DESC",
                cheques_soldes
            ).fetchall()
            cheques_data = [dict(row) for row in rows]
            total_paid = round(sum(float(c["paid"]) for c in cheques_data), 3)
            total_disc = round(sum(float(c["disc"]) for c in cheques_data), 3)
            rev_verse_left = min(max(0.0, round(float(montant_verse), 3)), total_paid)
            rev_disc_left = min(max(0.0, round(float(remise_principal), 3)), total_disc)
            target_rev_verse = rev_verse_left
            target_rev_disc = rev_disc_left
            paid_indices = [i for i, c in enumerate(cheques_data) if float(c["paid"]) > 0]
            disc_indices = [i for i, c in enumerate(cheques_data) if float(c["disc"]) > 0]
            last_paid_idx = paid_indices[-1] if paid_indices else -1
            last_disc_idx = disc_indices[-1] if disc_indices else -1

            for idx, chq in enumerate(cheques_data):
                chq_id = chq["id"]
                chq_montant = float(chq["montant"])
                paid = float(chq["paid"])
                disc = float(chq["disc"])

                if paid <= 0:
                    sub_verse = 0.0
                elif idx == last_paid_idx:
                    sub_verse = min(paid, round(rev_verse_left, 3))
                else:
                    sub_verse = min(paid, round(target_rev_verse * (paid / total_paid), 3)) if total_paid > 0 else 0.0
                rev_verse_left = round(max(0.0, rev_verse_left - sub_verse), 3)

                if disc <= 0:
                    sub_disc = 0.0
                elif idx == last_disc_idx:
                    sub_disc = min(disc, round(rev_disc_left, 3))
                else:
                    sub_disc = min(disc, round(target_rev_disc * (disc / total_disc), 3)) if total_disc > 0 else 0.0
                rev_disc_left = round(max(0.0, rev_disc_left - sub_disc), 3)

                new_rembourse = round(max(0.0, paid - sub_verse), 3)
                new_remise = round(max(0.0, disc - sub_disc), 3)
                total_after = round(new_rembourse + new_remise, 3)

                new_statut = 'regle'
                if total_after < (chq_montant - 0.005):
                    new_statut = 'partiellement'
                if total_after < 0.005:
                    new_statut = 'impaye'
                    date_remb = ''
                else:
                    date_remb = chq["date_remb"] or pay["date_paiement"]

                conn.execute("""
                    UPDATE cheques SET
                        statut_cheque      = ?,
                        montant_rembourse  = ?,
                        remise_principal   = ?,
                        date_remboursement = ?
                    WHERE id = ?
                """, (new_statut, new_rembourse, new_remise, date_remb, chq_id))

        # 2. Restaurer l'état de l'échéancier
        reliquat_ech = montant_verse
        if reliquat_ech > 0:
            echeances = conn.execute("""
                SELECT id, montant_du, montant_paye 
                FROM echeances 
                WHERE dossier_id = ? AND montant_paye > 0
                ORDER BY date_echeance DESC, numero_verse DESC
            """, (dossier_id,)).fetchall()

            for ech in echeances:
                if reliquat_ech <= 0: break

                paid = ech["montant_paye"] or 0.0
                if paid <= 0: continue

                remove_from_cette_ech = min(reliquat_ech, paid)
                new_total_paye = paid - remove_from_cette_ech
                new_statut = 'attente'
                if new_total_paye >= (ech["montant_du"] - 0.005):
                    new_statut = 'regle'
                elif new_total_paye >= 0.005:
                    new_statut = 'partiel'

                if new_total_paye < 0.005:
                    conn.execute("""
                        UPDATE echeances SET
                            montant_paye = 0.0,
                            statut = 'attente',
                            date_paiement = '',
                            mode_paiement = '',
                            ref_paiement = ''
                        WHERE id = ?
                    """, (ech["id"],))
                else:
                    conn.execute("""
                        UPDATE echeances SET
                            montant_paye = ?,
                            statut = ?
                        WHERE id = ?
                    """, (new_total_paye, new_statut, ech["id"]))

                reliquat_ech -= remove_from_cette_ech

        # 3. Supprimer l'action associée (une seule action max si action_id non fourni)
        if action_id:
            conn.execute("DELETE FROM actions WHERE id=?", (action_id,))
        else:
            conn.execute("""
                DELETE FROM actions
                WHERE id IN (
                    SELECT id FROM actions
                    WHERE dossier_id=? AND type_action='Paiement reçu' AND abs(montant - ?) < 0.005
                      AND substr(date_action, 1, 10) = ?
                    ORDER BY id DESC LIMIT 1
                )
            """, (dossier_id, montant_verse, pay["date_paiement"]))

        # 4. Supprimer le paiement lui-même
        conn.execute("DELETE FROM paiements WHERE id=?", (pay_id,))

        # 5. Mettre à jour le statut du dossier si nécessaire
        remaining = conn.execute(
            "SELECT COUNT(*) FROM cheques WHERE dossier_id=? AND statut_cheque NOT IN ('regle','irrecouvrables')",
            (dossier_id,)
        ).fetchone()[0]

        if remaining > 0:
            dossier_statut = conn.execute("SELECT statut FROM dossiers WHERE id=?", (dossier_id,)).fetchone()
            if dossier_statut and dossier_statut[0] == 'regle':
                conn.execute(
                    "UPDATE dossiers SET statut='impaye', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?",
                    (dossier_id,)
                )
    log_audit(
        "PAIEMENT_SUPPR",
        "paiement",
        pay_id,
        f"Suppression paiement #{pay_id} · Dossier #{dossier_id} · Versé {montant_verse:.3f} DT · Remise {remise_principal:.3f} DT",
    )


def annuler_reglement_cheque(cheque_id: int) -> dict:
    """Annule le règlement d'un chèque spécifique (remise en impayé) et ajuste
    automatiquement le paiement associé (y compris s'il s'agit d'un paiement groupé).
    Bloque uniquement si le paiement est lié à une remise en caisse réelle dans `remises_caisse`.
    """
    r = query("SELECT * FROM cheques WHERE id=?", (cheque_id,))
    if not r:
        raise ValueError("Chèque introuvable.")
    chq = r[0]
    dossier_id = chq["dossier_id"]
    paid = round(float(chq.get("montant_rembourse") or 0.0), 3)
    remise = round(float(chq.get("remise_principal") or 0.0), 3)
    if chq.get("statut_cheque") == "impaye" and paid < 0.005 and remise < 0.005:
        raise ValueError("Ce chèque est déjà en statut impayé.")

    # Trouver les paiements du dossier qui référencent ce chèque
    pays = query("SELECT * FROM paiements WHERE dossier_id=? ORDER BY id DESC", (dossier_id,))
    linked_pays: list[tuple[dict, list[int]]] = []
    for p in pays:
        try:
            cids = [int(x) for x in json.loads(p.get("cheques_soldes") or "[]")]
        except Exception:
            cids = []
        if cheque_id in cids:
            linked_pays.append((p, cids))

    # Vérifier qu'aucun paiement lié n'appartient à une vraie remise en caisse validée
    if linked_pays:
        remises = query("SELECT id, paiements_ids FROM remises_caisse")
        remis_pay_ids: set[int] = set()
        for rm in remises:
            try:
                for x in json.loads(rm.get("paiements_ids") or "[]"):
                    remis_pay_ids.add(int(x))
            except Exception:
                pass
        for p, _cids in linked_pays:
            if p["id"] in remis_pay_ids:
                raise ValueError(
                    f"Impossible d'annuler : le paiement #{p['id']} est inclus dans une remise en caisse validée."
                )

    adjusted_pays = 0
    deleted_pays = 0
    with DB() as conn:
        # 1. Remettre le chèque en impayé
        conn.execute(
            """UPDATE cheques
               SET statut_cheque='impaye',
                   montant_rembourse=0.0,
                   remise_principal=0.0,
                   date_remboursement=''
               WHERE id=?""",
            (cheque_id,),
        )

        # 2. Ajuster ou supprimer les paiements liés
        left_paid = paid
        left_remise = remise
        for p, cids in linked_pays:
            new_cids = [c for c in cids if c != cheque_id]
            p_verse = round(float(p.get("montant_verse") or 0.0), 3)
            p_rem = round(float(p.get("remise_principal") or 0.0), 3)
            sub_v = min(p_verse, left_paid) if left_paid > 0 else 0.0
            sub_r = min(p_rem, left_remise) if left_remise > 0 else 0.0
            left_paid = round(max(0.0, left_paid - sub_v), 3)
            left_remise = round(max(0.0, left_remise - sub_r), 3)
            new_verse = round(max(0.0, p_verse - sub_v), 3)
            new_rem = round(max(0.0, p_rem - sub_r), 3)

            if not new_cids or (new_verse < 0.005 and new_rem < 0.005):
                conn.execute("DELETE FROM paiements WHERE id=?", (p["id"],))
                conn.execute(
                    """DELETE FROM actions
                       WHERE id IN (
                           SELECT id FROM actions
                           WHERE dossier_id=? AND type_action='Paiement reçu'
                             AND abs(montant - ?) < 0.005
                             AND substr(date_action, 1, 10) = ?
                           ORDER BY id DESC LIMIT 1
                       )""",
                    (dossier_id, p_verse, p.get("date_paiement", "")[:10]),
                )
                deleted_pays += 1
            else:
                conn.execute(
                    "UPDATE paiements SET montant_verse=?, remise_principal=?, cheques_soldes=? WHERE id=?",
                    (new_verse, new_rem, json.dumps(new_cids), p["id"]),
                )
                adjusted_pays += 1

        # 3. Mettre à jour le statut du dossier si nécessaire
        d_row = conn.execute("SELECT statut FROM dossiers WHERE id=?", (dossier_id,)).fetchone()
        if d_row and d_row[0] == "regle":
            conn.execute(
                "UPDATE dossiers SET statut='impaye', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?",
                (dossier_id,),
            )

    log_audit(
        "PAIEMENT_SUPPR",
        "cheque",
        cheque_id,
        f"Annulation règlement titre N°{chq.get('numero_cheque','')} (dossier #{dossier_id}) · "
        f"Montant annulé {paid:.3f} DT · Paiements ajustés: {adjusted_pays}, supprimés: {deleted_pays}",
    )
    return {
        "cheque_id": cheque_id,
        "dossier_id": dossier_id,
        "montant_annule": paid,
        "adjusted_pays": adjusted_pays,
        "deleted_pays": deleted_pays,
    }


def find_duplicate_cheque(
    numero_cheque: str,
    banque: str = "",
    exclude_id: int | None = None,
    type_effet: str = "cheque",
    dossier_id: int | None = None,
    debiteur_id: int | None = None,
    raison_sociale: str = "",
) -> list[dict]:
    """Recherche des effets existants ayant le même numéro, la même banque
    et le même débiteur (par `debiteur_id`, `dossier_id` ou `raison_sociale`).
    """
    num = normalize_numero_cheque(numero_cheque, type_effet=type_effet)
    if not num:
        return []
    if debiteur_id is None and dossier_id is not None:
        r_d = query("SELECT debiteur_id FROM dossiers WHERE id=?", (dossier_id,))
        if r_d:
            debiteur_id = r_d[0].get("debiteur_id")

    where = ["c.numero_cheque = ?", "LOWER(TRIM(COALESCE(c.banque,''))) = LOWER(TRIM(?))"]
    params: list = [num, (banque or "").strip()]

    rs = (raison_sociale or "").strip()
    if debiteur_id is not None and rs:
        where.append("(d.debiteur_id = ? OR LOWER(TRIM(COALESCE(de.raison_sociale,''))) = LOWER(TRIM(?)))")
        params.extend([debiteur_id, rs])
    elif debiteur_id is not None:
        where.append("d.debiteur_id = ?")
        params.append(debiteur_id)
    elif rs:
        where.append("LOWER(TRIM(COALESCE(de.raison_sociale,''))) = LOWER(TRIM(?))")
        params.append(rs)

    if exclude_id is not None:
        where.append("c.id != ?")
        params.append(exclude_id)
    return query(
        f"""SELECT c.id, c.numero_cheque, c.banque, c.montant, c.statut_cheque,
                   d.numero_dossier, de.raison_sociale
            FROM cheques c
            JOIN dossiers d ON c.dossier_id = d.id
            JOIN debiteurs de ON d.debiteur_id = de.id
            WHERE {' AND '.join(where)}
            ORDER BY c.id DESC LIMIT 5""",
        tuple(params),
    )


def get_rejet_repartition() -> dict:
    """Répartition des chèques impayés entre CNP (ANR), Papillon de rejet et Non classés."""
    rows = query(
        """SELECT motif_refus,
                  MAX(0, montant - COALESCE(montant_rembourse,0) - COALESCE(remise_principal,0)) AS reste
           FROM cheques
           WHERE statut_cheque NOT IN ('regle','irrecouvrables')
             AND COALESCE(type_effet,'cheque') = 'cheque'"""
    )
    res = {
        "cnp_nb": 0, "cnp_montant": 0.0,
        "papillon_nb": 0, "papillon_montant": 0.0,
        "other_nb": 0, "other_montant": 0.0,
    }
    for r in rows:
        dt = classify_motif_rejet(r.get("motif_refus"))["doc_type"]
        val = float(r.get("reste") or 0.0)
        if dt == "cnp":
            res["cnp_nb"] += 1
            res["cnp_montant"] += val
        elif dt == "papillon":
            res["papillon_nb"] += 1
            res["papillon_montant"] += val
        else:
            res["other_nb"] += 1
            res["other_montant"] += val
    res["cnp_montant"] = round(res["cnp_montant"], 3)
    res["papillon_montant"] = round(res["papillon_montant"], 3)
    res["other_montant"] = round(res["other_montant"], 3)
    return res


def run_db_audit() -> dict:
    """Exécute un audit complet d'intégrité technique et métier sur la base."""
    from core.database import _get_conn
    conn = _get_conn()
    integrity = [r[0] for r in conn.execute("PRAGMA integrity_check").fetchall()]
    fk_violations = len(conn.execute("PRAGMA foreign_key_check").fetchall())

    dos_regle_avec_imp = query(
        """SELECT d.id, d.numero_dossier, COUNT(c.id) AS nb
           FROM dossiers d JOIN cheques c ON c.dossier_id = d.id
           WHERE d.statut = 'regle' AND c.statut_cheque NOT IN ('regle','irrecouvrables')
           GROUP BY d.id"""
    )
    dos_actifs_sans_imp = query(
        """SELECT d.id, d.numero_dossier, d.statut,
                  SUM(CASE WHEN c.statut_cheque='regle' THEN 1 ELSE 0 END) AS nb_reg
           FROM dossiers d JOIN cheques c ON c.dossier_id = d.id
           WHERE d.statut NOT IN ('regle','irrecouvrables')
           GROUP BY d.id
           HAVING nb_reg > 0
              AND SUM(CASE WHEN c.statut_cheque NOT IN ('regle','irrecouvrables') THEN 1 ELSE 0 END) = 0"""
    )
    ecarts_paiements = query(
        """WITH chq AS (SELECT dossier_id, ROUND(SUM(COALESCE(montant_rembourse,0)),3) AS s FROM cheques GROUP BY dossier_id),
                pay AS (SELECT dossier_id, ROUND(SUM(COALESCE(montant_verse,0)),3) AS s FROM paiements GROUP BY dossier_id)
           SELECT d.id, d.numero_dossier, COALESCE(chq.s,0) AS sum_chq, COALESCE(pay.s,0) AS sum_pay
           FROM dossiers d
           LEFT JOIN chq ON chq.dossier_id = d.id
           LEFT JOIN pay ON pay.dossier_id = d.id
           WHERE ABS(COALESCE(pay.s,0) - COALESCE(chq.s,0)) > 0.01"""
    )
    doublons = query(
        """SELECT c.numero_cheque, LOWER(TRIM(COALESCE(c.banque,''))) AS bq,
                  LOWER(TRIM(COALESCE(de.raison_sociale,''))) AS deb, COUNT(*) AS n
           FROM cheques c
           JOIN dossiers d ON c.dossier_id = d.id
           JOIN debiteurs de ON d.debiteur_id = de.id
           WHERE TRIM(COALESCE(c.numero_cheque,'')) != ''
           GROUP BY c.numero_cheque, bq, deb HAVING n > 1"""
    )
    legacy_motifs = preview_legacy_motifs()
    return {
        "integrity_ok": integrity == ["ok"],
        "integrity": integrity,
        "fk_violations": fk_violations,
        "dos_regle_avec_imp": dos_regle_avec_imp,
        "dos_actifs_sans_imp": dos_actifs_sans_imp,
        "ecarts_paiements": ecarts_paiements,
        "nb_doublons": len(doublons),
        "nb_legacy_motifs": sum(x["count"] for x in legacy_motifs),
        "legacy_motifs_preview": legacy_motifs[:10],
    }


def fix_db_inconsistencies() -> dict:
    """Corrige automatiquement les incohérences de statut dossier ↔ chèques."""
    audit = run_db_audit()
    fixed_to_regle = 0
    fixed_to_impaye = 0
    with DB() as conn:
        for d in audit["dos_actifs_sans_imp"]:
            conn.execute(
                "UPDATE dossiers SET statut='regle', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?",
                (d["id"],),
            )
            fixed_to_regle += 1
        for d in audit["dos_regle_avec_imp"]:
            conn.execute(
                "UPDATE dossiers SET statut='impaye', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id=?",
                (d["id"],),
            )
            fixed_to_impaye += 1
    if fixed_to_regle or fixed_to_impaye:
        log_audit(
            "AUDIT_CORRECTION",
            "system",
            0,
            f"Réparation cohérence : {fixed_to_regle} dossier(s) → regle, {fixed_to_impaye} dossier(s) → impaye",
        )
    return {"fixed_to_regle": fixed_to_regle, "fixed_to_impaye": fixed_to_impaye}


def preview_legacy_motifs() -> list[dict]:
    """Liste les anciens motif_refus non reconnus (réf. BC, noms d'agents, etc.)."""
    rows = query("SELECT motif_refus, COUNT(*) AS cnt FROM cheques GROUP BY motif_refus ORDER BY cnt DESC")
    out = []
    for r in rows:
        m = (r.get("motif_refus") or "").strip()
        if not m:
            continue
        if not classify_motif_rejet(m)["doc_type"]:
            out.append({"motif": m, "count": int(r["cnt"])})
    return out


def normalize_legacy_motifs() -> int:
    """Déplace les anciens motifs non standards (BC, noms d'agents, sociétés…) dans `notes`
    et nettoie `motif_refus` (vide pour 'NON VERSEE'/'PAS VERSEE', 'ABSENCE DE PROVISION' sinon).
    """
    rows = query("SELECT id, motif_refus, notes FROM cheques")
    updates = []
    for r in rows:
        m = (r.get("motif_refus") or "").strip()
        if not m or classify_motif_rejet(m)["doc_type"]:
            continue
        existing_notes = (r.get("notes") or "").strip()
        if m.lower() not in existing_notes.lower():
            new_notes = f"{existing_notes} · {m}" if existing_notes else m
        else:
            new_notes = existing_notes
        m_up = m.upper()
        if "NON VERSE" in m_up or "PAS VERSE" in m_up:
            new_motif = ""
        else:
            new_motif = "ABSENCE DE PROVISION"
        updates.append((new_motif, new_notes, r["id"]))
    if not updates:
        return 0
    with DB() as conn:
        conn.executemany("UPDATE cheques SET motif_refus=?, notes=? WHERE id=?", updates)
    log_audit(
        "AUDIT_CORRECTION",
        "cheque",
        0,
        f"Normalisation de {len(updates)} ancien(s) motif(s) Excel non standards vers notes",
    )
    return len(updates)


def get_encaissements_mensuels(nb_mois: int = 6) -> list[dict]:
    """Retourne les encaissements mensuels (montant + nb paiements) sur les N derniers mois."""
    today = date.today()
    months: list[str] = []
    y, m = today.year, today.month
    for _ in range(nb_mois):
        months.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()

    rows = query(
        """SELECT substr(date_paiement, 1, 7) AS mois,
                  ROUND(SUM(COALESCE(montant_verse, 0)), 3) AS total,
                  COUNT(*) AS nb
           FROM paiements
           WHERE substr(date_paiement, 1, 7) >= ?
           GROUP BY mois""",
        (months[0],),
    )
    by_m = {r["mois"]: r for r in rows}
    return [
        {
            "mois": ym,
            "label": f"{ym[5:7]}/{ym[2:4]}",
            "total": float(by_m[ym]["total"]) if ym in by_m else 0.0,
            "nb": int(by_m[ym]["nb"]) if ym in by_m else 0,
        }
        for ym in months
    ]


def list_remises_caisse(limit: int = 100) -> list[dict]:
    """Liste l'historique des remises en caisse validées."""
    return query(
        "SELECT * FROM remises_caisse ORDER BY date_remise DESC, id DESC LIMIT ?",
        (limit,),
    )


def get_remise_caisse_detail(remise_id: int) -> dict | None:
    """Retourne une remise en caisse avec le détail de ses paiements."""
    r = query("SELECT * FROM remises_caisse WHERE id=?", (remise_id,))
    if not r:
        return None
    rem = dict(r[0])
    try:
        pids = [int(x) for x in json.loads(rem.get("paiements_ids") or "[]")]
    except Exception:
        pids = []
    if pids:
        ph = ",".join("?" * len(pids))
        rem["paiements"] = query(
            f"""SELECT p.*, d.numero_dossier, de.raison_sociale
                FROM paiements p
                JOIN dossiers d ON p.dossier_id = d.id
                JOIN debiteurs de ON d.debiteur_id = de.id
                WHERE p.id IN ({ph})
                ORDER BY p.date_paiement DESC, p.id DESC""",
            tuple(pids),
        )
    else:
        rem["paiements"] = []
    return rem


def global_quick_search(term: str, limit: int = 25) -> list[dict]:
    """Recherche rapide transversale (dossier, débiteur, téléphone, N° chèque)."""
    q = (term or "").strip()
    if not q:
        return []
    like = f"%{q}%"
    return query(
        """SELECT DISTINCT d.id AS dossier_id, d.numero_dossier, d.statut,
                  de.raison_sociale, de.telephone,
                  (SELECT COUNT(*) FROM cheques c2 WHERE c2.dossier_id = d.id) AS nb_cheques,
                  (SELECT ROUND(SUM(c2.montant), 3) FROM cheques c2 WHERE c2.dossier_id = d.id) AS montant_total,
                  (SELECT GROUP_CONCAT(c3.numero_cheque, ', ')
                   FROM cheques c3 WHERE c3.dossier_id = d.id AND c3.numero_cheque LIKE ?) AS matched_cheques
           FROM dossiers d
           JOIN debiteurs de ON d.debiteur_id = de.id
           LEFT JOIN cheques c ON c.dossier_id = d.id
           WHERE d.numero_dossier LIKE ?
              OR de.raison_sociale LIKE ?
              OR de.telephone LIKE ?
              OR de.telephone2 LIKE ?
              OR c.numero_cheque LIKE ?
           ORDER BY d.priorite_score DESC, d.id DESC
           LIMIT ?""",
        (like, like, like, like, like, like, limit),
    )


def build_relance_message(dossier_id: int, lang: str = "fr") -> tuple[str, str]:
    """Génère un message de relance amiable (FR ou AR) et le numéro WhatsApp/SMS nettoyé."""
    dos = get_dossier(dossier_id)
    if not dos:
        raise ValueError("Dossier introuvable.")
    chqs = [
        c for c in list_cheques(dossier_id)
        if c.get("statut_cheque") not in ("regle", "irrecouvrables")
    ]
    soc = (get_param("raison_sociale_societe", "") or "notre société").strip()
    nom = (dos.get("raison_sociale") or "").strip()
    raw_tel = (dos.get("telephone") or dos.get("telephone2") or "").strip()
    digits = "".join(ch for ch in raw_tel if ch.isdigit())
    if len(digits) == 8:
        digits = "216" + digits

    nums = ", ".join(c.get("numero_cheque") or "" for c in chqs[:4] if c.get("numero_cheque"))
    if len(chqs) > 4:
        nums += f" (+{len(chqs) - 4})"
    reste = round(
        sum(
            max(0.0, float(c.get("montant") or 0) - float(c.get("montant_rembourse") or 0) - float(c.get("remise_principal") or 0))
            for c in chqs
        ),
        3,
    )
    mt_str = f"{reste:,.3f} DT".replace(",", " ")

    if lang == "ar":
        msg = (
            f"السلام عليكم {nom}،\n"
            f"نذكركم من {soc} بخصوص الملف عدد {dos.get('numero_dossier', '')} "
            f"(شيك عدد : {nums or '—'}) بمبلغ متبقي قدره {mt_str}.\n"
            f"الرجاء الاتصال بنا في أقرب وقت لتسوية الوضعية بصفة ودية. شكراً."
        )
    else:
        msg = (
            f"Bonjour {nom},\n"
            f"Nous vous contactons de la part de {soc} concernant le dossier {dos.get('numero_dossier', '')} "
            f"(chèque(s) N° {nums or '—'}) présentant un solde impayé de {mt_str}.\n"
            f"Merci de nous contacter rapidement afin de convenir d'une régularisation amiable. Cordialement."
        )
    return digits, msg



# ═════════════════════════════════════════════════════════════════════════════
# ACTIONS
# ═════════════════════════════════════════════════════════════════════════════

def add_action(dossier_id: int, type_action: str, agent: str = "",
               resultat: str = "", montant=None, notes: str = "",
               date_action=None) -> int:
    if not agent:
        agent = session.get_agent()
    dt = _fmt_date(date_action) if date_action else datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    return execute("""
        INSERT INTO actions (dossier_id, type_action, agent, resultat,
                             montant, notes, date_action)
        VALUES (?,?,?,?,?,?,?)
    """, (dossier_id, type_action, agent, resultat,
          montant or 0, notes, dt))


# ═════════════════════════════════════════════════════════════════════════════
# ÉCHÉANCES
# ═════════════════════════════════════════════════════════════════════════════

def list_echeances(dossier_id: int) -> list[dict]:
    return query("SELECT * FROM echeances WHERE dossier_id=? ORDER BY numero_verse",
                 (dossier_id,))


def echeances_en_retard() -> list[dict]:
    return query("""
        SELECT e.*, d.numero_dossier, de.raison_sociale, de.telephone
        FROM echeances e
        JOIN dossiers  d  ON e.dossier_id=d.id
        JOIN debiteurs de ON d.debiteur_id=de.id
        WHERE e.statut='attente' AND e.date_echeance < date('now')
        ORDER BY e.date_echeance
    """)


def create_echeancier(dossier_id: int, versements: list[dict]):
    execute("DELETE FROM echeances WHERE dossier_id=?", (dossier_id,))
    executemany(
        "INSERT INTO echeances (dossier_id,numero_verse,montant_du,date_echeance) VALUES(?,?,?,?)",
        [(dossier_id, v["numero"], v["montant"], _fmt_date(v["date"])) for v in versements]
    )


def payer_echeance(echeance_id: int, montant_paye: float, mode: str, ref: str):
    execute("""
        UPDATE echeances SET statut='regle', date_paiement=date('now'),
               montant_paye=?, mode_paiement=?, ref_paiement=?
        WHERE id=?
    """, (montant_paye, mode, ref, echeance_id))


# ═════════════════════════════════════════════════════════════════════════════
# BOÎTES D'ARCHIVE
# ═════════════════════════════════════════════════════════════════════════════

def list_boites() -> list[dict]:
    return query("""
        SELECT ba.*, COUNT(DISTINCT d.id) AS nb_dossiers
        FROM boites_archive ba
        LEFT JOIN dossiers d ON d.boite_id=ba.id
        GROUP BY ba.id ORDER BY ba.code
    """)


def create_boite(code: str, label: str, periode: str = "",
                 capacite: int = 200, emplacement: str = "",
                 couleur: str = "#1D9E75") -> int:
    return execute("""
        INSERT OR IGNORE INTO boites_archive(code,label,periode,capacite,emplacement,couleur)
        VALUES(?,?,?,?,?,?)
    """, (code, label, periode, capacite, emplacement, couleur))


def get_boite_by_code(code: str) -> dict | None:
    r = query("SELECT * FROM boites_archive WHERE code=?", (code,))
    return r[0] if r else None


def assigner_boite(dossier_id: int, boite_id: int,
                   chemise: str = "", emplacement: str = ""):
    # Récupérer l'ancien numéro de dossier
    r = query("SELECT numero_dossier, prefix FROM dossiers WHERE id=?", (dossier_id,))
    if r:
        old_num = r[0]["numero_dossier"]
        old_pfx = r[0]["prefix"]
        
        # Si une chemise est spécifiée et qu'elle est différente du numéro de dossier actuel
        if chemise and chemise.strip() and chemise.strip() != old_num:
            new_num = chemise.strip()
            # Déterminer le nouveau préfixe (ex: BOITE1 si chemise est BOITE1-007)
            new_pfx = new_num.split("-")[0] if "-" in new_num else old_pfx
            
            # Mettre à jour le numéro de dossier, le préfixe, et les infos de boîte
            execute("""
                UPDATE dossiers 
                SET boite_id=?, chemise=?, emplacement_physique=?, numero_dossier=?, prefix=?
                WHERE id=?
            """, (boite_id, chemise, emplacement, new_num, new_pfx, dossier_id))
            
            # Enregistrer l'ancien numéro dans l'historique
            execute("""
                INSERT INTO historique_numeros (dossier_id, numero, type_numero, date_affectation, source, notes)
                VALUES (?, ?, 'ancien', date('now'), 'Classement', 'Ancien numéro avant classement')
            """, (dossier_id, old_num))
            
            # Enregistrer le nouveau numéro dans l'historique
            execute("""
                INSERT INTO historique_numeros (dossier_id, numero, type_numero, date_affectation, source, notes)
                VALUES (?, ?, 'interne', date('now'), 'Classement', 'Nouveau numéro attribué lors du classement')
            """, (dossier_id, new_num))
            
            # Reconstruire l'index FTS
            from core.database import fts_rebuild
            fts_rebuild()
        else:
            # Sinon, simple mise à jour sans changement de numéro
            execute("UPDATE dossiers SET boite_id=?,chemise=?,emplacement_physique=? WHERE id=?",
                    (boite_id, chemise, emplacement, dossier_id))
    else:
        execute("UPDATE dossiers SET boite_id=?,chemise=?,emplacement_physique=? WHERE id=?",
                (boite_id, chemise, emplacement, dossier_id))


# ═════════════════════════════════════════════════════════════════════════════
# PARAMÈTRES
# ═════════════════════════════════════════════════════════════════════════════

def get_param(cle: str, default=None):
    r = query("SELECT valeur FROM parametres WHERE cle=?", (cle,))
    return r[0]["valeur"] if r else default


def set_param(cle: str, valeur: str):
    execute("INSERT OR REPLACE INTO parametres(cle,valeur) VALUES(?,?)", (cle, valeur))


def get_all_params() -> dict:
    return {r["cle"]: r["valeur"] for r in query("SELECT cle,valeur FROM parametres")}


# ═════════════════════════════════════════════════════════════════════════════
# TABLEAU DE BORD
# ═════════════════════════════════════════════════════════════════════════════

def dashboard_stats() -> dict:
    r = query("SELECT * FROM v_stats")
    if not r: return {}
    row = dict(r[0])
    return {
        "total":           row.get("total_dossiers", 0),
        "total_cheques":   row.get("total_cheques", 0),
        "nb_encours":      row.get("nb_encours", 0),
        "impaye":          row.get("nb_impaye", 0),
        "relance":         row.get("nb_relance", 0),
        "recouvrement":    row.get("nb_recouvrement", 0),
        "judiciaire":      row.get("nb_judiciaire", 0),
        "amiable":         row.get("nb_amiable", 0),
        "regle":           row.get("nb_regle", 0),
        "irrecouvrable":   row.get("nb_irrecouvrable", 0),
        "encours":         row.get("encours", 0),
        "nb_dossiers_encours": row.get("nb_dossiers_encours", 0),
        "interets_courus": row.get("interets_courus", 0),
        "total_creance":   row.get("total_creance", 0),
        "en_recouvrement": row.get("en_recouvrement", 0),
        "nb_recouvrement_cheques": row.get("nb_recouvrement_cheques", 0),
        "encours_interne": row.get("encours_interne", 0),
        "nb_encours_interne": row.get("nb_encours_interne", 0),
        "regle_montant":   row.get("regle_montant", 0),
        "irr_montant":     row.get("irr_montant", 0),
        "total_a_remettre": row.get("total_a_remettre", 0) or 0,
        "taux_recouvrement": round((row.get("regle_montant", 0) / (row.get("regle_montant", 0) + row.get("encours", 0)) * 100), 1) if (row.get("regle_montant", 0) + row.get("encours", 0)) > 0 else 0.0,
    }


def relances_urgentes() -> list[dict]:
    return query("""
        SELECT id, numero_dossier, priorite_score, next_action_date,
               raison_sociale, telephone, statut,
               nb_cheques, montant_total, anciennete_jours
        FROM v_dossiers
        WHERE statut NOT IN ('regle','irrecouvrables')
          AND priorite_score >= 40
        ORDER BY priorite_score DESC
        LIMIT 20
    """)


def list_recent_especes(limit: int = 10) -> list[dict]:
    return query("""
        SELECT p.*, d.numero_dossier, de.raison_sociale
        FROM paiements p
        JOIN dossiers d ON p.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE p.mode_paiement LIKE '%Espèce%'
        ORDER BY p.date_paiement DESC, p.id DESC
        LIMIT ?
    """, (limit,))


def echeances_semaine() -> list[dict]:
    return query("""
        SELECT e.*, d.numero_dossier, de.raison_sociale
        FROM echeances e
        JOIN dossiers  d  ON e.dossier_id=d.id
        JOIN debiteurs de ON d.debiteur_id=de.id
        WHERE e.statut='attente'
          AND e.date_echeance <= date('now','+7 days')
        ORDER BY e.date_echeance
    """)


def dashboard_alerts() -> dict:
    """Alertes proactives pour le tableau de bord :
    - traites impayées proches de la prescription (< 30 j avant 3 ans si acceptée / 1 an sinon — art. 335 C.com)
    - chèques > 5 000 DT proches de la prescription pénale (< 30 jours avant 3 ans)
    - titres avec ARP reçue non encore réglés
    """
    r_tr = query("""
        SELECT COUNT(*) AS n FROM cheques
        WHERE COALESCE(type_effet, 'cheque') = 'traite'
          AND statut_cheque NOT IN ('regle', 'irrecouvrables')
          AND COALESCE(NULLIF(date_echeance, ''), date_cheque, '') != ''
          AND (
            (COALESCE(acceptee, 1) = 1 AND (julianday('now') - julianday(COALESCE(NULLIF(date_echeance, ''), date_cheque))) BETWEEN 1065 AND 1095)
            OR
            (COALESCE(acceptee, 1) = 0 AND (julianday('now') - julianday(COALESCE(NULLIF(date_echeance, ''), date_cheque))) BETWEEN 335 AND 365)
          )
    """)
    r_presc = query("""
        SELECT COUNT(*) AS n FROM cheques
        WHERE COALESCE(type_effet, 'cheque') = 'cheque'
          AND statut_cheque NOT IN ('regle', 'irrecouvrables')
          AND montant > 5000
          AND COALESCE(NULLIF(date_presentation, ''), date_cheque, '') != ''
          AND (julianday('now') - julianday(COALESCE(NULLIF(date_presentation, ''), date_cheque))) BETWEEN 1065 AND 1095
    """)
    r_arp = query("""
        SELECT COUNT(*) AS n FROM cheques
        WHERE COALESCE(arp_recue, 0) = 1
          AND statut_cheque NOT IN ('regle', 'irrecouvrables')
    """)
    # Suivi délai de préavis / régularisation BCT (7 jours ouvrables après présentation)
    r_bct = query("""
        SELECT date_presentation, motif_refus FROM cheques
        WHERE COALESCE(type_effet, 'cheque') = 'cheque'
          AND statut_cheque NOT IN ('regle', 'irrecouvrables')
          AND COALESCE(attestation, 0) = 0
          AND COALESCE(date_presentation, '') != ''
    """)
    today = date.today()
    cnp_a_reclamer = 0
    preavis_bct_en_cours = 0
    for row in r_bct:
        if classify_motif_rejet(row.get("motif_refus"))["doc_type"] != "cnp":
            continue
        try:
            dt_p = datetime.strptime(str(row["date_presentation"])[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if today >= add_business_days(dt_p, 7):
            cnp_a_reclamer += 1
        else:
            preavis_bct_en_cours += 1

    # Sorties pour signature certificat non revenues depuis > 3 jours
    r_sig = query("""
        SELECT COUNT(*) AS n FROM mouvements_cheques
        WHERE type_mouvement = 'sortie_signature'
          AND statut = 'en_cours'
          AND (julianday('now') - julianday(substr(date_sortie, 1, 10))) >= 3
    """)

    return {
        "traites_prescription_30j": int(r_tr[0]["n"]) if r_tr else 0,
        "cheques_prescription_30j": int(r_presc[0]["n"]) if r_presc else 0,
        "arp_non_regles": int(r_arp[0]["n"]) if r_arp else 0,
        "cnp_a_reclamer": cnp_a_reclamer,
        "preavis_bct_en_cours": preavis_bct_en_cours,
        "sorties_signature_retard": int(r_sig[0]["n"]) if r_sig else 0,
    }


def list_alert_cheques() -> list[dict]:
    """Retourne la liste détaillée de tous les titres déclenchant une alerte prioritaire."""
    alerts: list[dict] = []
    today = date.today()

    # 1. Préavis BCT (7 jours ouvrables après présentation, motif CNP, attestation=0)
    r_bct = query("""
        SELECT c.id AS cheque_id, c.dossier_id, d.numero_dossier, de.raison_sociale, de.telephone,
               c.numero_cheque, c.banque, c.montant, c.date_presentation, c.motif_refus
        FROM cheques c
        JOIN dossiers d ON c.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE COALESCE(c.type_effet, 'cheque') = 'cheque'
          AND c.statut_cheque NOT IN ('regle', 'irrecouvrables')
          AND COALESCE(c.attestation, 0) = 0
          AND COALESCE(c.date_presentation, '') != ''
        ORDER BY c.date_presentation ASC
    """)
    for row in r_bct:
        if classify_motif_rejet(row.get("motif_refus"))["doc_type"] != "cnp":
            continue
        try:
            dt_p = datetime.strptime(str(row["date_presentation"])[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        fin = add_business_days(dt_p, 7)
        if today >= fin:
            alerts.append({
                **row,
                "alerte_code": "cnp_a_reclamer",
                "alerte_label": "🏦 CNP à réclamer (préavis BCT expiré)",
                "date_ref": str(row["date_presentation"])[:10],
                "detail": f"Fin préavis BCT : {fin.strftime('%d/%m/%Y')}",
            })
        else:
            alerts.append({
                **row,
                "alerte_code": "preavis_bct_en_cours",
                "alerte_label": "⏱️ Préavis BCT en cours (7 j ouvr.)",
                "date_ref": str(row["date_presentation"])[:10],
                "detail": f"Échéance préavis : {fin.strftime('%d/%m/%Y')}",
            })

    # 2. Traites proches de la prescription (< 30 j)
    r_tr = query("""
        SELECT c.id AS cheque_id, c.dossier_id, d.numero_dossier, de.raison_sociale, de.telephone,
               c.numero_cheque, c.banque, c.montant,
               COALESCE(NULLIF(c.date_echeance, ''), c.date_cheque) AS date_ref
        FROM cheques c
        JOIN dossiers d ON c.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE COALESCE(c.type_effet, 'cheque') = 'traite'
          AND c.statut_cheque NOT IN ('regle', 'irrecouvrables')
          AND COALESCE(NULLIF(c.date_echeance, ''), c.date_cheque, '') != ''
          AND (
            (COALESCE(c.acceptee, 1) = 1 AND (julianday('now') - julianday(COALESCE(NULLIF(c.date_echeance, ''), c.date_cheque))) BETWEEN 1065 AND 1095)
            OR
            (COALESCE(c.acceptee, 1) = 0 AND (julianday('now') - julianday(COALESCE(NULLIF(c.date_echeance, ''), c.date_cheque))) BETWEEN 335 AND 365)
          )
    """)
    for row in r_tr:
        alerts.append({
            **row,
            "alerte_code": "traites_prescription_30j",
            "alerte_label": "📄 Traite — prescription < 30 j",
            "detail": "Art. 335 C.com",
        })

    # 3. Chèques > 5 000 DT proches de la prescription pénale (< 30 j)
    r_pr = query("""
        SELECT c.id AS cheque_id, c.dossier_id, d.numero_dossier, de.raison_sociale, de.telephone,
               c.numero_cheque, c.banque, c.montant,
               COALESCE(NULLIF(c.date_presentation, ''), c.date_cheque) AS date_ref
        FROM cheques c
        JOIN dossiers d ON c.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE COALESCE(c.type_effet, 'cheque') = 'cheque'
          AND c.statut_cheque NOT IN ('regle', 'irrecouvrables')
          AND c.montant > 5000
          AND COALESCE(NULLIF(c.date_presentation, ''), c.date_cheque, '') != ''
          AND (julianday('now') - julianday(COALESCE(NULLIF(c.date_presentation, ''), c.date_cheque))) BETWEEN 1065 AND 1095
    """)
    for row in r_pr:
        alerts.append({
            **row,
            "alerte_code": "cheques_prescription_30j",
            "alerte_label": "⏳ Chèque > 5 000 DT — prescription < 30 j",
            "detail": "Art. 5 CPP (3 ans pénal)",
        })

    # 4. Titres avec ARP reçue non encore encaissés
    r_arp = query("""
        SELECT c.id AS cheque_id, c.dossier_id, d.numero_dossier, de.raison_sociale, de.telephone,
               c.numero_cheque, c.banque, c.montant,
               COALESCE(NULLIF(c.arp_date, ''), c.date_cheque) AS date_ref
        FROM cheques c
        JOIN dossiers d ON c.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE COALESCE(c.arp_recue, 0) = 1
          AND c.statut_cheque NOT IN ('regle', 'irrecouvrables')
    """)
    for row in r_arp:
        alerts.append({
            **row,
            "alerte_code": "arp_non_regles",
            "alerte_label": "📩 ARP reçue non encaissée",
            "detail": "Encaissement en attente",
        })

    # 5. Chèques sortis pour signature certificat depuis >= 3 jours
    r_sig_rows = query("""
        SELECT m.cheque_id, m.dossier_id, d.numero_dossier, de.raison_sociale, de.telephone,
               c.numero_cheque, c.banque, c.montant,
               substr(m.date_sortie, 1, 10) AS date_ref,
               m.porteur, m.emplacement_depart,
               CAST(julianday('now') - julianday(substr(m.date_sortie, 1, 10)) AS INTEGER) AS jours
        FROM mouvements_cheques m
        JOIN cheques c ON m.cheque_id = c.id
        JOIN dossiers d ON m.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE m.type_mouvement = 'sortie_signature'
          AND m.statut = 'en_cours'
          AND (julianday('now') - julianday(substr(m.date_sortie, 1, 10))) >= 3
        ORDER BY m.date_sortie ASC
    """)
    for row in r_sig_rows:
        port = row.get("porteur") or "Non précisé"
        j = int(row.get("jours") or 0)
        alerts.append({
            **row,
            "alerte_code": "sortie_signature_retard",
            "alerte_label": f"✍️ Sortie signature certificat ({j} j)",
            "detail": f"Porteur : {port} · Origine : {row.get('emplacement_depart') or 'Bureau'}",
        })

    return alerts


# ═════════════════════════════════════════════════════════════════════════════
# SORTIE / RETOUR CHÈQUE POUR SIGNATURE CERTIFICAT
# ═════════════════════════════════════════════════════════════════════════════

EMPL_SORTIE_SIGNATURE = "Sortie — Signature certificat"


def get_sortie_signature_active(cheque_id: int) -> dict | None:
    r = query(
        """SELECT * FROM mouvements_cheques
           WHERE cheque_id = ? AND type_mouvement = 'sortie_signature' AND statut = 'en_cours'
           ORDER BY id DESC LIMIT 1""",
        (cheque_id,),
    )
    return r[0] if r else None


def list_sorties_signature_en_cours() -> list[dict]:
    return query(
        """SELECT m.*, c.numero_cheque, c.banque, c.montant,
                  d.numero_dossier, de.raison_sociale
           FROM mouvements_cheques m
           JOIN cheques c ON m.cheque_id = c.id
           JOIN dossiers d ON m.dossier_id = d.id
           JOIN debiteurs de ON d.debiteur_id = de.id
           WHERE m.type_mouvement = 'sortie_signature' AND m.statut = 'en_cours'
           ORDER BY m.date_sortie DESC"""
    )


def sortir_cheque_signature(cheque_id: int, porteur: str = "", notes: str = "") -> int:
    """Enregistre la sortie physique d'un chèque pour signature / légalisation du certificat."""
    chq = get_cheque(cheque_id)
    if not chq:
        raise ValueError("Chèque introuvable.")
    active = get_sortie_signature_active(cheque_id)
    if active:
        raise ValueError(
            f"Ce chèque est déjà sorti pour signature depuis le {str(active.get('date_sortie',''))[:10]} "
            f"(porteur : {active.get('porteur') or '—'})."
        )
    dossier_id = int(chq["dossier_id"])
    empl_depart = (chq.get("emplacement_physique") or "Bureau").strip()
    if empl_depart == EMPL_SORTIE_SIGNATURE:
        empl_depart = "Bureau"
    agent = session.get_agent()
    today_iso = date.today().isoformat()
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    with DB() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO emplacements (nom) VALUES (?)",
            (EMPL_SORTIE_SIGNATURE,),
        )
        cur = conn.execute(
            """INSERT INTO mouvements_cheques
               (cheque_id, dossier_id, type_mouvement, emplacement_depart, emplacement_arrivee,
                porteur, motif, agent_nom, date_sortie, statut, notes)
               VALUES (?, ?, 'sortie_signature', ?, ?, ?, 'Signature certificat', ?, ?, 'en_cours', ?)""",
            (
                cheque_id, dossier_id, empl_depart, EMPL_SORTIE_SIGNATURE,
                porteur.strip(), agent, now_iso, notes.strip(),
            ),
        )
        mvt_id = cur.lastrowid or 0
        conn.execute(
            "UPDATE cheques SET emplacement_physique=?, date_emplacement=? WHERE id=?",
            (EMPL_SORTIE_SIGNATURE, today_iso, cheque_id),
        )
        conn.execute(
            """INSERT INTO actions (dossier_id, type_action, agent, resultat, montant, notes, date_action)
               VALUES (?, 'Sortie signature certificat', ?, ?, 0, ?, ?)""",
            (
                dossier_id,
                agent,
                f"Porteur : {porteur.strip() or 'Non précisé'}",
                f"Chèque N°{chq.get('numero_cheque','')} sorti de « {empl_depart} »"
                + (f" — {notes.strip()}" if notes.strip() else ""),
                now_iso,
            ),
        )
    log_audit(
        "SORTIE_SIGNATURE",
        "cheque",
        cheque_id,
        f"Sortie signature certificat · Chèque N°{chq.get('numero_cheque','')} (dossier #{dossier_id}) · "
        f"De {empl_depart} · Porteur : {porteur.strip() or '—'}",
    )
    return mvt_id


def retourner_cheque_signature(
    cheque_id: int,
    emplacement_retour: str = "",
    marquer_certificat: bool = False,
    notes: str = "",
) -> str:
    """Enregistre le retour physique d'un chèque sorti pour signature de certificat."""
    chq = get_cheque(cheque_id)
    if not chq:
        raise ValueError("Chèque introuvable.")
    active = get_sortie_signature_active(cheque_id)
    dest = (emplacement_retour or (active.get("emplacement_depart") if active else "") or "Bureau").strip()
    agent = session.get_agent()
    today_iso = date.today().isoformat()
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    dossier_id = int(chq["dossier_id"])

    with DB() as conn:
        if active:
            new_notes = active.get("notes") or ""
            if notes.strip():
                new_notes = f"{new_notes} · Retour: {notes.strip()}" if new_notes else f"Retour: {notes.strip()}"
            conn.execute(
                "UPDATE mouvements_cheques SET statut='retourne', date_retour=?, notes=? WHERE id=?",
                (now_iso, new_notes, active["id"]),
            )
        if marquer_certificat:
            conn.execute(
                """UPDATE cheques
                   SET emplacement_physique=?, date_emplacement=?,
                       certificat_paiement=1,
                       certificat_paiement_date=CASE WHEN COALESCE(certificat_paiement_date,'')='' THEN ? ELSE certificat_paiement_date END
                   WHERE id=?""",
                (dest, today_iso, today_iso, cheque_id),
            )
        else:
            conn.execute(
                "UPDATE cheques SET emplacement_physique=?, date_emplacement=? WHERE id=?",
                (dest, today_iso, cheque_id),
            )
        conn.execute(
            """INSERT INTO actions (dossier_id, type_action, agent, resultat, montant, notes, date_action)
               VALUES (?, 'Retour signature certificat', ?, ?, 0, ?, ?)""",
            (
                dossier_id,
                agent,
                f"Replacé à : {dest}" + (" · Certificat délivré" if marquer_certificat else ""),
                f"Retour chèque N°{chq.get('numero_cheque','')}"
                + (f" — {notes.strip()}" if notes.strip() else ""),
                now_iso,
            ),
        )
    log_audit(
        "SORTIE_SIGNATURE",
        "cheque",
        cheque_id,
        f"Retour signature certificat · Chèque N°{chq.get('numero_cheque','')} (dossier #{dossier_id}) · "
        f"Replacé à {dest}" + (" · Certificat délivré" if marquer_certificat else ""),
    )
    return dest


# ═════════════════════════════════════════════════════════════════════════════
# MOTEUR DE WORKFLOW DE RECOUVREMENT GUIDÉ
# ═════════════════════════════════════════════════════════════════════════════

WORKFLOW_STEPS: list[tuple[str, str]] = [
    ("impaye",       "Impayé"),
    ("relance1",     "Relance"),
    ("mdm",          "MDM"),
    ("amiable_src",  "Amiable / SRC"),
    ("judiciaire",   "Judiciaire"),
    ("regle",        "Réglé"),
]


def _wf_stage_index(statut: str) -> int:
    m = {
        "impaye": 0,
        "relance1": 1,
        "mdm": 2,
        "amiable": 3,
        "recouvrement": 3,
        "judiciaire": 4,
        "regle": 5,
        "irrecouvrables": 5,
    }
    return m.get(statut or "impaye", 0)


def get_workflow_recommendation(dossier_id: int) -> dict:
    """Calcule l'étape actuelle et la prochaine action recommandée selon les délais
    configurés dans Paramètres (3/15/30/45/90 j), la nature des titres (Chèque CNP,
    Papillon de rejet, Traite) et la Loi n° 2024-41.
    """
    dos = get_dossier(dossier_id)
    if not dos:
        raise ValueError("Dossier introuvable.")
    statut = str(dos.get("statut") or "impaye")
    stage_idx = _wf_stage_index(statut)
    anc = int(dos.get("anciennete_jours") or 0)
    rupture = bool(dos.get("rupture_accord"))

    def _p_int(cle: str, default: int) -> int:
        try:
            return int(float(get_param(cle, default) or default))
        except Exception:
            return default

    d_rel1 = _p_int("delai_relance1", 3)
    d_mdm1 = _p_int("delai_mdm1", 15)
    d_src  = _p_int("delai_src", 45)
    d_jud  = _p_int("delai_judiciaire", 90)

    if statut in ("regle", "irrecouvrables"):
        return {
            "statut": statut,
            "stage_index": stage_idx,
            "next_statut": "",
            "title": "Dossier soldé" if statut == "regle" else "Dossier classé irrécouvrable",
            "reason": "Aucune action de recouvrement requise.",
            "action_code": "",
            "action_type": "",
            "button_label": "",
            "next_days": 0,
            "is_urgent": False,
        }

    unpaid = [
        c for c in list_cheques(dossier_id)
        if c.get("statut_cheque") not in ("regle", "irrecouvrables")
    ]
    has_papillon = any(
        (c.get("type_effet") or "cheque").strip().lower() == "cheque"
        and classify_motif_rejet(c.get("motif_refus"))["doc_type"] == "papillon"
        for c in unpaid
    )
    has_traite = any((c.get("type_effet") or "cheque").strip().lower() == "traite" for c in unpaid)
    has_penal = any(
        (c.get("type_effet") or "cheque").strip().lower() == "cheque"
        and float(c.get("montant") or 0) > 5000
        for c in unpaid
    )

    # Priorité 1 : Préavis BCT 7 j ouvrables expiré sans CNP reçu
    today = date.today()
    for c in unpaid:
        if (
            (c.get("type_effet") or "cheque").strip().lower() == "cheque"
            and not c.get("attestation")
            and c.get("date_presentation")
            and classify_motif_rejet(c.get("motif_refus"))["doc_type"] == "cnp"
        ):
            try:
                dt_p = datetime.strptime(str(c["date_presentation"])[:10], "%Y-%m-%d").date()
                if today >= add_business_days(dt_p, 7):
                    return {
                        "statut": statut,
                        "stage_index": stage_idx,
                        "next_statut": statut,
                        "title": "Réclamer le CNP (ANR) à la banque",
                        "reason": "Préavis BCT de 7 jours ouvrables expiré — certificat non encore marqué reçu.",
                        "action_code": "banque_cnp",
                        "action_type": "Demande CNP Banque",
                        "button_label": "📄 Demander CNP",
                        "next_days": 5,
                        "is_urgent": True,
                    }
            except ValueError:
                pass

    # Priorité 2 : Chèque en Papillon de rejet (vice de forme) au stade initial
    if has_papillon and statut in ("impaye", "relance1"):
        return {
            "statut": statut,
            "stage_index": stage_idx,
            "next_statut": "relance1",
            "title": "Régularisation Papillon de rejet (vice de forme)",
            "reason": "Envoyer l'avis de régularisation pour remplacement du chèque (art. 410 bis C.com).",
            "action_code": "papillon",
            "action_type": "Courrier RAR",
            "button_label": "📎 Avis Papillon",
            "next_days": 5,
            "is_urgent": True,
        }

    # Priorité 3 : Rupture d'accord amiable
    if statut == "amiable" and rupture:
        return {
            "statut": statut,
            "stage_index": stage_idx,
            "next_statut": "mdm",
            "title": "Accord amiable rompu — Escalade MDM",
            "reason": "Échéance dépassée non réglée : envoyer une mise en demeure formelle.",
            "action_code": "mdm_traite" if has_traite else "mdm_cheque",
            "action_type": "Mise en demeure (MDM)",
            "button_label": "⚠️ Envoyer MDM",
            "next_days": 8,
            "is_urgent": True,
        }

    # Progression standard guidée par les délais Paramètres
    if statut == "impaye":
        if anc >= d_mdm1:
            return {
                "statut": statut,
                "stage_index": stage_idx,
                "next_statut": "mdm",
                "title": "Passer en Mise en demeure (MDM)",
                "reason": f"Ancienneté {anc} j ≥ délai MDM ({d_mdm1} j).",
                "action_code": "mdm_traite" if has_traite else "mdm_cheque",
                "action_type": "Mise en demeure (MDM)",
                "button_label": "⚠️ Passer en MDM",
                "next_days": max(7, d_src - d_mdm1),
                "is_urgent": True,
            }
        return {
            "statut": statut,
            "stage_index": stage_idx,
            "next_statut": "relance1",
            "title": "Effectuer la 1ère relance amiable",
            "reason": f"Délai 1ère relance : {d_rel1} j (ancienneté {anc} j).",
            "action_code": "whatsapp",
            "action_type": "Appel téléphonique",
            "button_label": "📞 Lancer 1ère relance",
            "next_days": max(3, d_mdm1 - d_rel1),
            "is_urgent": anc >= d_rel1,
        }

    if statut == "relance1":
        return {
            "statut": statut,
            "stage_index": stage_idx,
            "next_statut": "mdm",
            "title": "Envoyer la Mise en demeure (MDM)",
            "reason": f"Étape suivante après 1ère relance (seuil MDM : {d_mdm1} j, ancienneté {anc} j).",
            "action_code": "mdm_traite" if has_traite else "mdm_cheque",
            "action_type": "Mise en demeure (MDM)",
            "button_label": "⚠️ Passer en MDM",
            "next_days": 8,
            "is_urgent": anc >= d_mdm1,
        }

    if statut == "mdm":
        if anc >= d_jud or has_traite:
            return {
                "statut": statut,
                "stage_index": stage_idx,
                "next_statut": "judiciaire",
                "title": "Saisir l'Huissier / Passer en Judiciaire",
                "reason": (
                    "Traite impayée : protêt / injonction de payer."
                    if has_traite
                    else f"Ancienneté {anc} j ≥ seuil judiciaire ({d_jud} j) · "
                         + ("Voie pénale/civile (> 5 000 DT)" if has_penal else "Voie civile (≤ 5 000 DT)")
                ),
                "action_code": "huissier",
                "action_type": "Jugement / Injonction",
                "button_label": "⚖️ Réquisition Huissier",
                "next_days": 15,
                "is_urgent": anc >= d_jud,
            }
        return {
            "statut": statut,
            "stage_index": stage_idx,
            "next_statut": "amiable",
            "title": "Conclure un accord amiable ou confier à une SRC",
            "reason": f"Après MDM (seuil SRC : {d_src} j, ancienneté {anc} j).",
            "action_code": "protocole",
            "action_type": "Accord amiable",
            "button_label": "🤝 Protocole amiable",
            "next_days": 15,
            "is_urgent": anc >= d_src,
        }

    if statut == "amiable":
        return {
            "statut": statut,
            "stage_index": stage_idx,
            "next_statut": "amiable",
            "title": "Suivre l'échéancier amiable en cours",
            "reason": "Accord actif sans rupture détectée.",
            "action_code": "protocole",
            "action_type": "Accord amiable",
            "button_label": "🤝 Voir protocole",
            "next_days": 15,
            "is_urgent": False,
        }

    if statut == "recouvrement":
        return {
            "statut": statut,
            "stage_index": stage_idx,
            "next_statut": "judiciaire" if anc >= d_jud else "recouvrement",
            "title": "Escalader au judiciaire (Avocat)" if anc >= d_jud else "Suivi portefeuille SRC",
            "reason": f"Dossier en SRC (ancienneté {anc} j · seuil judiciaire {d_jud} j).",
            "action_code": "avocat",
            "action_type": "Jugement / Injonction",
            "button_label": "👨‍⚖️ Transmission Avocat",
            "next_days": 15,
            "is_urgent": anc >= d_jud,
        }

    # judiciaire
    return {
        "statut": statut,
        "stage_index": stage_idx,
        "next_statut": "judiciaire",
        "title": "Suivi contentieux (Avocat / Huissier)",
        "reason": "Transmettre le décompte actualisé à votre conseil juridique.",
        "action_code": "avocat",
        "action_type": "Jugement / Injonction",
        "button_label": "👨‍⚖️ Dossier Avocat",
        "next_days": 30,
        "is_urgent": False,
    }


def advance_workflow_step(
    dossier_id: int,
    next_statut: str,
    action_type: str,
    notes: str = "",
    next_days: int = 7,
) -> None:
    """Fait avancer le dossier dans le workflow, journalise l'action et planifie la suite."""
    from datetime import timedelta
    agent = session.get_agent()
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    next_dt = (date.today() + timedelta(days=max(1, next_days))).isoformat() if next_days > 0 else ""

    with DB() as conn:
        if next_statut:
            conn.execute(
                """UPDATE dossiers
                   SET statut=?, next_action_date=?, next_action_type=?, updated_at=?
                   WHERE id=?""",
                (next_statut, next_dt, action_type, now_iso, dossier_id),
            )
        else:
            conn.execute(
                "UPDATE dossiers SET next_action_date=?, next_action_type=?, updated_at=? WHERE id=?",
                (next_dt, action_type, now_iso, dossier_id),
            )
        if action_type:
            conn.execute(
                """INSERT INTO actions (dossier_id, type_action, agent, resultat, montant, notes, date_action)
                   VALUES (?, ?, ?, ?, 0, ?, ?)""",
                (dossier_id, action_type, agent, f"Workflow → {next_statut or 'suivi'}", notes, now_iso),
            )
    log_audit(
        "WORKFLOW_ETAPE",
        "dossier",
        dossier_id,
        f"Workflow dossier #{dossier_id} → statut '{next_statut}' · Action : {action_type} · Prochaine échéance : {next_dt}",
    )


# ═════════════════════════════════════════════════════════════════════════════
# INVENTAIRE PHYSIQUE DES CHÈQUES
# ═════════════════════════════════════════════════════════════════════════════

def list_inventaires(limit: int = 50) -> list[dict]:
    return query(
        "SELECT * FROM inventaires ORDER BY id DESC LIMIT ?",
        (limit,),
    )


def get_inventaire(inventaire_id: int) -> dict | None:
    r = query("SELECT * FROM inventaires WHERE id=?", (inventaire_id,))
    return r[0] if r else None


def create_inventaire(
    scope_type: str,
    scope_valeur: str = "",
    nom: str = "",
    notes: str = "",
    inclure_regles: bool = False,
) -> int:
    """Crée une session d'inventaire physique et pré-charge les chèques attendus."""
    agent = session.get_agent()
    today_lbl = date.today().strftime("%d/%m/%Y")
    if not nom.strip():
        if scope_type == "boite":
            nom = f"Inventaire Boîte {scope_valeur} — {today_lbl}"
        elif scope_type == "emplacement":
            nom = f"Inventaire {scope_valeur} — {today_lbl}"
        else:
            nom = f"Inventaire global — {today_lbl}"

    where = ["COALESCE(c.type_effet,'cheque') = 'cheque'"]
    params: list = []
    if not inclure_regles:
        where.append("c.statut_cheque NOT IN ('regle', 'irrecouvrables')")
    if scope_type == "emplacement" and scope_valeur:
        where.append("COALESCE(c.emplacement_physique, '') = ?")
        params.append(scope_valeur)
    elif scope_type == "boite" and scope_valeur:
        where.append("ba.code = ?")
        params.append(scope_valeur)

    expected = query(
        f"""SELECT c.id, c.numero_cheque, COALESCE(c.emplacement_physique, '') AS empl,
                   COALESCE(ba.code, '') AS boite_code
            FROM cheques c
            JOIN dossiers d ON c.dossier_id = d.id
            LEFT JOIN boites_archive ba ON d.boite_id = ba.id
            WHERE {' AND '.join(where)}
            ORDER BY c.numero_cheque ASC""",
        tuple(params),
    )

    with DB() as conn:
        cur = conn.execute(
            """INSERT INTO inventaires (nom, scope_type, scope_valeur, statut, agent_nom, notes)
               VALUES (?, ?, ?, 'en_cours', ?, ?)""",
            (nom.strip(), scope_type, scope_valeur, agent, notes.strip()),
        )
        inv_id = cur.lastrowid or 0
        if expected:
            conn.executemany(
                """INSERT INTO inventaire_lignes
                   (inventaire_id, cheque_id, numero_scanne, statut_ligne, emplacement_attendu)
                   VALUES (?, ?, ?, 'attendu', ?)""",
                [
                    (inv_id, r["id"], r["numero_cheque"] or "", r["empl"] or r["boite_code"])
                    for r in expected
                ],
            )
    log_audit(
        "INVENTAIRE",
        "inventaire",
        inv_id,
        f"Ouverture {nom} ({scope_type}={scope_valeur or 'tous'}) · {len(expected)} chèque(s) attendu(s)",
    )
    return inv_id


def scan_inventaire_cheque(inventaire_id: int, raw_numero: str) -> dict:
    """Pointe un numéro de chèque (clavier ou douchette) dans la session d'inventaire.
    Retourne {'status': 'present'|'deja_present'|'mal_classe'|'inconnu', 'message': ..., 'ligne_id': ...}
    """
    inv = get_inventaire(inventaire_id)
    if not inv:
        raise ValueError("Inventaire introuvable.")
    if inv.get("statut") == "cloture":
        raise ValueError("Cet inventaire est déjà clôturé.")

    num = normalize_numero_cheque(raw_numero, type_effet="cheque")
    if not num:
        raise ValueError("Veuillez saisir un numéro de chèque.")

    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    scope_val = inv.get("scope_valeur") or ""

    # 1. Déjà présent dans la session ?
    existing = query(
        """SELECT il.*, c.banque, c.montant, d.numero_dossier, de.raison_sociale
           FROM inventaire_lignes il
           LEFT JOIN cheques c ON il.cheque_id = c.id
           LEFT JOIN dossiers d ON c.dossier_id = d.id
           LEFT JOIN debiteurs de ON d.debiteur_id = de.id
           WHERE il.inventaire_id = ? AND il.numero_scanne = ?
           ORDER BY CASE il.statut_ligne WHEN 'attendu' THEN 0 ELSE 1 END, il.id ASC""",
        (inventaire_id, num),
    )
    if existing:
        # Priorité à une ligne encore 'attendu'
        att = next((x for x in existing if x["statut_ligne"] == "attendu"), None)
        if att:
            execute(
                "UPDATE inventaire_lignes SET statut_ligne='present', emplacement_trouve=?, scanned_at=? WHERE id=?",
                (scope_val, now_iso, att["id"]),
            )
            return {
                "status": "present",
                "ligne_id": att["id"],
                "message": (
                    f"✅ Chèque N° {num} pointé PRÉSENT — "
                    f"{att.get('numero_dossier') or ''} ({att.get('raison_sociale') or ''})"
                ),
            }
        first = existing[0]
        return {
            "status": "deja_present",
            "ligne_id": first["id"],
            "message": f"ℹ️ Chèque N° {num} déjà pointé ({first['statut_ligne']}).",
        }

    # 2. Absent des attendus : existe-t-il ailleurs dans la base ?
    in_db = query(
        """SELECT c.id, c.numero_cheque, c.banque, c.montant, c.statut_cheque,
                  COALESCE(c.emplacement_physique, '') AS empl,
                  d.numero_dossier, de.raison_sociale, COALESCE(ba.code, '') AS boite_code
           FROM cheques c
           JOIN dossiers d ON c.dossier_id = d.id
           JOIN debiteurs de ON d.debiteur_id = de.id
           LEFT JOIN boites_archive ba ON d.boite_id = ba.id
           WHERE c.numero_cheque = ?
           ORDER BY c.id DESC LIMIT 1""",
        (num,),
    )
    if in_db:
        c = in_db[0]
        note = (
            f"Enregistré en base : {c['numero_dossier']} ({c['raison_sociale']}) · "
            f"Statut={c['statut_cheque']} · Empl={c['empl'] or '—'} · Boîte={c['boite_code'] or '—'}"
        )
        lid = execute(
            """INSERT INTO inventaire_lignes
               (inventaire_id, cheque_id, numero_scanne, statut_ligne, emplacement_attendu, emplacement_trouve, scanned_at, notes)
               VALUES (?, ?, ?, 'mal_classe', ?, ?, ?, ?)""",
            (inventaire_id, c["id"], num, c["empl"] or c["boite_code"], scope_val, now_iso, note),
        )
        return {
            "status": "mal_classe",
            "ligne_id": lid,
            "message": f"🔀 Chèque N° {num} MAL CLASSÉ — {note}",
        }

    # 3. Totalement inconnu en base
    lid = execute(
        """INSERT INTO inventaire_lignes
           (inventaire_id, cheque_id, numero_scanne, statut_ligne, emplacement_trouve, scanned_at, notes)
           VALUES (?, NULL, ?, 'inconnu', ?, ?, 'Titre physique absent de la base de données')""",
        (inventaire_id, num, scope_val, now_iso),
    )
    return {
        "status": "inconnu",
        "ligne_id": lid,
        "message": f"🆕 Chèque N° {num} INCONNU en base de données.",
    }


def marquer_ligne_inventaire_present(ligne_id: int) -> None:
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    execute(
        "UPDATE inventaire_lignes SET statut_ligne='present', scanned_at=? WHERE id=? AND statut_ligne='attendu'",
        (now_iso, ligne_id),
    )


def corriger_emplacement_inventaire(inventaire_id: int, ligne_id: int) -> str:
    """Met à jour l'emplacement physique d'un chèque mal classé vers celui de l'inventaire."""
    inv = get_inventaire(inventaire_id)
    if not inv:
        raise ValueError("Inventaire introuvable.")
    if inv.get("scope_type") != "emplacement" or not inv.get("scope_valeur"):
        raise ValueError("La correction automatique d'emplacement est disponible pour un inventaire par emplacement.")
    r = query("SELECT * FROM inventaire_lignes WHERE id=? AND inventaire_id=?", (ligne_id, inventaire_id))
    if not r or not r[0].get("cheque_id"):
        raise ValueError("Ligne ou chèque introuvable.")
    line = r[0]
    new_empl = inv["scope_valeur"]
    today_iso = date.today().isoformat()
    with DB() as conn:
        conn.execute(
            "UPDATE cheques SET emplacement_physique=?, date_emplacement=? WHERE id=?",
            (new_empl, today_iso, line["cheque_id"]),
        )
        conn.execute(
            "UPDATE inventaire_lignes SET statut_ligne='present', emplacement_attendu=?, emplacement_trouve=?, notes=? WHERE id=?",
            (new_empl, new_empl, f"Emplacement corrigé → {new_empl}", ligne_id),
        )
    log_audit(
        "INVENTAIRE",
        "cheque",
        line["cheque_id"],
        f"Inventaire #{inventaire_id} : emplacement titre N°{line['numero_scanne']} corrigé → {new_empl}",
    )
    return new_empl


def list_inventaire_lignes(inventaire_id: int, filtre: str | None = None) -> list[dict]:
    where = ["il.inventaire_id = ?"]
    params: list = [inventaire_id]
    if filtre and filtre != "tous":
        where.append("il.statut_ligne = ?")
        params.append(filtre)
    return query(
        f"""SELECT il.*,
                   c.dossier_id, c.banque, c.montant, c.statut_cheque,
                   COALESCE(c.emplacement_physique, '') AS empl_actuel,
                   d.numero_dossier, de.raison_sociale, COALESCE(ba.code, '') AS boite_code
            FROM inventaire_lignes il
            LEFT JOIN cheques c ON il.cheque_id = c.id
            LEFT JOIN dossiers d ON c.dossier_id = d.id
            LEFT JOIN debiteurs de ON d.debiteur_id = de.id
            LEFT JOIN boites_archive ba ON d.boite_id = ba.id
            WHERE {' AND '.join(where)}
            ORDER BY CASE il.statut_ligne
                WHEN 'inconnu' THEN 0
                WHEN 'mal_classe' THEN 1
                WHEN 'attendu' THEN 2
                ELSE 3
            END, il.id DESC""",
        tuple(params),
    )


def get_inventaire_stats(inventaire_id: int) -> dict:
    rows = query(
        """SELECT il.statut_ligne, COUNT(*) AS nb,
                  ROUND(SUM(COALESCE(c.montant, 0)), 3) AS total
           FROM inventaire_lignes il
           LEFT JOIN cheques c ON il.cheque_id = c.id
           WHERE il.inventaire_id = ?
           GROUP BY il.statut_ligne""",
        (inventaire_id,),
    )
    m = {r["statut_ligne"]: (int(r["nb"]), float(r["total"] or 0.0)) for r in rows}
    present_nb, present_mt = m.get("present", (0, 0.0))
    manquant_nb, manquant_mt = m.get("attendu", (0, 0.0))
    mal_nb, mal_mt = m.get("mal_classe", (0, 0.0))
    inc_nb, _ = m.get("inconnu", (0, 0.0))
    attendus = present_nb + manquant_nb
    taux = round((present_nb / attendus * 100.0), 1) if attendus > 0 else 100.0
    return {
        "attendus": attendus,
        "present_nb": present_nb, "present_mt": round(present_mt, 3),
        "manquant_nb": manquant_nb, "manquant_mt": round(manquant_mt, 3),
        "mal_classe_nb": mal_nb, "mal_classe_mt": round(mal_mt, 3),
        "inconnu_nb": inc_nb,
        "taux_conformite": taux,
    }


def cloturer_inventaire(inventaire_id: int) -> None:
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    execute(
        "UPDATE inventaires SET statut='cloture', date_fin=? WHERE id=?",
        (now_iso, inventaire_id),
    )
    st = get_inventaire_stats(inventaire_id)
    log_audit(
        "INVENTAIRE",
        "inventaire",
        inventaire_id,
        f"Clôture inventaire #{inventaire_id} · Présents {st['present_nb']}/{st['attendus']} "
        f"({st['taux_conformite']}%) · Manquants {st['manquant_nb']} · Mal classés {st['mal_classe_nb']} · Inconnus {st['inconnu_nb']}",
    )


def delete_inventaire(inventaire_id: int) -> None:
    execute("DELETE FROM inventaires WHERE id=?", (inventaire_id,))


# ═════════════════════════════════════════════════════════════════════════════
# SCORING
# ═════════════════════════════════════════════════════════════════════════════

def recalculate_all_scores(weights: dict):
    rows = query("SELECT * FROM v_appels")
    from core.scoring import score_from_row
    with DB() as conn:
        for r in rows:
            sc = score_from_row(r, weights)
            conn.execute("UPDATE dossiers SET priorite_score=? WHERE id=?",
                         (sc.total, r["id"]))


def liste_appels_prioritaires(limit: int = 300) -> list[dict]:
    return query("SELECT * FROM v_appels ORDER BY priorite_score DESC LIMIT ?", (limit,))


# ═════════════════════════════════════════════════════════════════════════════
# HISTORIQUE DES NUMÉROS
# ═════════════════════════════════════════════════════════════════════════════

def add_numero_historique(dossier_id: int, numero: str,
                          type_numero: str = "interne",
                          source: str = "", notes: str = ""):
    """Enregistre un nouveau numéro dans l'historique du dossier."""
    execute("""
        INSERT INTO historique_numeros
            (dossier_id, numero, type_numero, source, notes)
        VALUES (?,?,?,?,?)
    """, (dossier_id, numero, type_numero, source, notes))


def list_historique_numeros(dossier_id: int) -> list[dict]:
    """Retourne tous les numéros successifs d'un dossier."""
    return query("""
        SELECT * FROM historique_numeros
        WHERE dossier_id=? ORDER BY created_at ASC
    """, (dossier_id,))


def changer_numero_dossier(dossier_id: int, nouveau_numero: str,
                           type_numero: str, source: str = "",
                           notes: str = "") -> str:
    """
    Change le numéro courant d'un dossier :
    1. Sauvegarde l'ancien numéro dans l'historique (type='ancien')
    2. Sauvegarde le nouveau numéro dans l'historique
    3. Met à jour dossiers.numero_dossier
    Retourne le nouveau numéro.
    """
    # Récupérer l'ancien numéro
    r = query("SELECT numero_dossier FROM dossiers WHERE id=?", (dossier_id,))
    if not r:
        raise ValueError(f"Dossier {dossier_id} introuvable")
    ancien = r[0]["numero_dossier"]

    # Archiver l'ancien
    add_numero_historique(dossier_id, ancien, "ancien",
                          source, f"Remplacé par {nouveau_numero}")
    # Enregistrer le nouveau
    add_numero_historique(dossier_id, nouveau_numero, type_numero,
                          source, notes)
    # Mettre à jour la table principale
    execute("UPDATE dossiers SET numero_dossier=? WHERE id=?",
            (nouveau_numero, dossier_id))
    return nouveau_numero


def passage_src(dossier_id: int, src_nom: str, src_ref: str,
                commission_pct: float, ref_bordereau: str,
                agent: str = "") -> str:
    """
    Passage d'un dossier à la société de recouvrement :
    - Nouveau N° SRC conservé dans historique
    - Statut → recouvrement
    - Action enregistrée
    """
    # Enregistrer le N° SRC dans l'historique
    add_numero_historique(dossier_id, src_ref, "src",
                          ref_bordereau,
                          f"Affecté par {src_nom}")
    # Mettre à jour le dossier
    update_dossier(dossier_id, {
        "statut":            "recouvrement",
        "src_nom":           src_nom,
        "src_ref":           src_ref,
        "src_commission_pct":commission_pct,
        "src_date_mandat":   _fmt_date(None) or "",
        "ref_bordereau":     ref_bordereau,
    })
    # Historiser l'action
    add_action(dossier_id, "Passage SRC", agent=agent,
               resultat="Transmis", notes=f"N° SRC: {src_ref} | Bordereau: {ref_bordereau}")
    return src_ref


def retour_irrecouvrable(dossier_id: int, motif: str,
                         ref_retour: str, agent: str = "") -> str:
    """
    Retour irrécouvrable depuis la SRC :
    - Nouveau N° IRR dans l'historique
    - Statut → irrecouvrables
    """
    # Générer un N° IRR interne
    r = query("SELECT numero_dossier FROM dossiers WHERE id=?", (dossier_id,))
    base = r[0]["numero_dossier"] if r else f"DOS-{dossier_id}"
    num_irr = f"{base}-IRR"

    add_numero_historique(dossier_id, num_irr, "irrecouvrables",
                          ref_retour, motif)
    update_dossier(dossier_id, {
        "statut":   "irrecouvrables",
        "irr_motif":motif,
        "irr_date": _fmt_date(None) or "",
    })
    add_action(dossier_id, "Retour irrécouvrabilité", agent=agent,
               notes=f"Motif: {motif} | Réf: {ref_retour}")
    return num_irr


# ── Gestion des Agents ───────────────────────────────────────────────────

def list_agents(actifs_uniquement: bool = False) -> list[dict]:
    sql = "SELECT * FROM agents"
    if actifs_uniquement:
        sql += " WHERE actif=1"
    sql += " ORDER BY nom"
    return query(sql)

_PWD_PREFIX = "pbkdf2_sha256$"
_PWD_ITER = 200_000


def hash_password(plain: str) -> str:
    """Hache un mot de passe avec PBKDF2-HMAC-SHA256 et sel aléatoire."""
    if not plain:
        return ""
    if plain.startswith(_PWD_PREFIX):
        return plain
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt.encode("ascii"), _PWD_ITER)
    return f"{_PWD_PREFIX}{_PWD_ITER}${salt}${dk.hex()}"


def verify_password(plain: str, stored: str) -> bool:
    """Vérifie un mot de passe contre un hash PBKDF2 ou un ancien mot de passe en clair."""
    stored = stored or ""
    plain = plain or ""
    if not stored:
        return plain == ""
    if stored.startswith(_PWD_PREFIX):
        parts = stored.split("$")
        if len(parts) != 4:
            return False
        try:
            iters = int(parts[1])
            salt = parts[2]
            expected = parts[3]
        except ValueError:
            return False
        dk = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt.encode("ascii"), iters)
        return hmac.compare_digest(dk.hex(), expected)
    return hmac.compare_digest(plain, stored)


def verify_agent(nom: str, password: str) -> dict | None:
    """Vérifie les identifiants (hash PBKDF2 ou migration transparente depuis clair) et retourne l'agent si ok."""
    r = query("SELECT * FROM agents WHERE nom=? AND actif=1", (nom,))
    if not r:
        return None
    agent = r[0]
    stored = agent.get("password") or ""
    if not verify_password(password, stored):
        return None
    # Migration transparente d'un ancien mot de passe en clair vers PBKDF2
    if stored and not stored.startswith(_PWD_PREFIX):
        try:
            execute("UPDATE agents SET password=? WHERE id=?", (hash_password(password), agent["id"]))
        except Exception as e:
            log.warning(f"Migration PBKDF2 échouée pour agent {agent['id']}: {e}")
    return agent


def create_agent(nom: str, password: str = "", role: str = "agent") -> int:
    pwd = hash_password(password) if password else ""
    return execute("INSERT INTO agents (nom, password, role) VALUES (?, ?, ?)", (nom, pwd, role))


def update_agent(agent_id: int, data: dict):
    allowed = {"nom", "password", "role", "actif"}
    cols = {k: v for k, v in data.items() if k in allowed}
    if "password" in cols and cols["password"]:
        cols["password"] = hash_password(str(cols["password"]))
    if not cols: return
    sets = ", ".join(f"{k}=?" for k in cols)
    execute(f"UPDATE agents SET {sets} WHERE id=?", list(cols.values()) + [agent_id])

def delete_agent(agent_id: int):
    execute("DELETE FROM agents WHERE id=?", (agent_id,))

def toggle_agent_status(agent_id: int, status: int):
    execute("UPDATE agents SET actif=? WHERE id=?", (status, agent_id))


# ── SRC (Sociétés de Recouvrement) ──────────────────────────────────────

def list_cheques_src(src_nom: str | None = None) -> list[dict]:
    """Liste les chèques actuellement en portefeuille chez une SRC."""
    sql = """
        SELECT c.*, d.numero_dossier, de.raison_sociale
        FROM cheques c
        JOIN dossiers d ON c.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE (c.is_src = 1 OR c.statut_cheque = 'irrecouvrables') 
          AND c.statut_cheque != 'regle'
          AND c.src_nom != '' AND c.src_nom IS NOT NULL
    """
    params = []
    if src_nom:
        sql += " AND c.src_nom = ?"
        params.append(src_nom)
    sql += " ORDER BY c.date_envoi_src DESC"
    return query(sql, tuple(params))

def get_src_stats(src_nom: str | None = None) -> dict:
    """Renvoie les statistiques du portefeuille SRC (Confie, Recouvre, Retourne, Solde)."""
    where_c = "WHERE src_nom != '' AND src_nom IS NOT NULL AND date_envoi_src IS NOT NULL"
    params_c = []
    if src_nom:
        where_c += " AND src_nom = ?"
        params_c.append(src_nom)
        
    where_p = "WHERE agent_nom = 'SRC'"
    params_p = []
    if src_nom:
        where_p += " AND notes LIKE ?"
        params_p.append(f"%{src_nom}%")
        
    with DB() as conn:
        r_confie = conn.execute(f"SELECT SUM(montant) FROM cheques {where_c}", tuple(params_c)).fetchone()
        total_confie = r_confie[0] or 0.0
        
        r_retour = conn.execute(f"SELECT SUM(montant) FROM cheques {where_c} AND is_src = 0 AND statut_cheque != 'regle'", tuple(params_c)).fetchone()
        total_retour = r_retour[0] or 0.0
        
        r_pay = conn.execute(f"SELECT SUM(montant_verse), SUM(frais_src) FROM paiements {where_p}", tuple(params_p)).fetchone()
        total_net = r_pay[0] or 0.0
        total_frais = r_pay[1] or 0.0
        
        r_encours = conn.execute(f"SELECT SUM(montant) FROM cheques {where_c} AND is_src = 1 AND statut_cheque != 'regle'", tuple(params_c)).fetchone()
        solde_encours = r_encours[0] or 0.0
        
    return {
        "confie": total_confie,
        "retourne": total_retour,
        "net": total_net,
        "frais": total_frais,
        "encours": solde_encours
    }

def marquer_envoi_src(cheque_ids: list[int], src_nom: str, date_envoi: str | None = None):
    if not date_envoi:
        date_envoi = date.today().isoformat()
    placeholders = ",".join("?" * len(cheque_ids))
    
    with DB() as conn:
        # 1. Marquer les chèques
        conn.execute(f"""
            UPDATE cheques 
            SET is_src = 1, src_nom = ?, date_envoi_src = ?,
                emplacement_physique = 'SRC', date_emplacement = ?
            WHERE id IN ({placeholders})
        """, (src_nom, date_envoi, date_envoi, *cheque_ids))
        
        # 2. Déplacer TOUS les dossiers concernés vers BOX-GLOB
        d_rows = conn.execute(f"SELECT DISTINCT dossier_id FROM cheques WHERE id IN ({placeholders})", tuple(cheque_ids)).fetchall()
        if d_rows:
            conn.execute("INSERT OR IGNORE INTO boites_archive (code, label) VALUES ('BOX-GLOB', 'Envoi SRC Global')")
            for r in d_rows:
                conn.execute("""
                    UPDATE dossiers
                    SET boite_id = (SELECT id FROM boites_archive WHERE code='BOX-GLOB'),
                        statut = 'recouvrement',
                        updated_at = strftime('%Y-%m-%dT%H:%M:%S','now')
                    WHERE id = ?
                """, (r[0],))

def marquer_retour_src(cheque_ids: list[int], irrecouvrable: bool = False):
    if not cheque_ids:
        return
    placeholders = ",".join("?" * len(cheque_ids))
    d_now = date.today().isoformat()
    
    with DB() as conn:
        # 1. Marquer les chèques (ne pas effacer src_nom et date_envoi_src pour l'historique/stats)
        statut = 'irrecouvrables' if irrecouvrable else 'impaye'
        conn.execute(f"""
            UPDATE cheques 
            SET is_src = 0, statut_cheque = ?,
                emplacement_physique = 'Bureau', date_emplacement = ?
            WHERE id IN ({placeholders})
        """, (statut, d_now, *cheque_ids))
        
        # 2. Si irrécouvrable -> ne basculer le dossier en BOX-IRR que s'il ne reste aucun titre actif
        if irrecouvrable:
            d_rows = conn.execute(f"SELECT DISTINCT dossier_id FROM cheques WHERE id IN ({placeholders})", tuple(cheque_ids)).fetchall()
            if d_rows:
                conn.execute("INSERT OR IGNORE INTO boites_archive (code, label) VALUES ('BOX-IRR', 'Irrécouvrables SRC')")
                for r in d_rows:
                    did = r[0]
                    actifs = conn.execute(
                        "SELECT COUNT(*) FROM cheques WHERE dossier_id=? AND statut_cheque NOT IN ('regle','irrecouvrables')",
                        (did,)
                    ).fetchone()[0]
                    if actifs == 0:
                        conn.execute(
                            "UPDATE dossiers SET boite_id = (SELECT id FROM boites_archive WHERE code='BOX-IRR'), statut='irrecouvrables', updated_at=strftime('%Y-%m-%dT%H:%M:%S','now') WHERE id = ?",
                            (did,)
                        )

def changer_emplacement_physique(cheque_id: int, emplacement: str):
    """Met à jour la position physique du titre (Bureau, Magasin, Chauffeur, etc.)."""
    execute("""
        UPDATE cheques 
        SET emplacement_physique = ?, date_emplacement = ?
        WHERE id = ?
    """, (emplacement, date.today().isoformat(), cheque_id))


# ── Gestion de la Caisse / Remises ──────────────────────────────────────

def list_paiements_non_remis(agent_nom: str | None = None) -> list[dict]:
    """Liste les paiements en espèces ou chèques non encore remis (caisse ou banque)."""
    sql = """
        SELECT p.*, d.numero_dossier, de.raison_sociale
        FROM paiements p
        JOIN dossiers d ON p.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE (p.mode_paiement LIKE '%Espèce%' OR p.mode_paiement LIKE '%Chèque%')
          AND p.is_remis_caisse = 0
    """
    params = []
    if agent_nom:
        sql += " AND p.agent_nom = ?"
        params.append(agent_nom)
    sql += " ORDER BY p.date_paiement DESC"
    return query(sql, tuple(params))

def valider_remise_caisse(agent_nom: str, paiements_ids: list[int], notes: str = "") -> int:
    """Enregistre une remise en caisse globale pour un agent (uniquement les paiements non encore remis)."""
    if not paiements_ids: return 0

    placeholders = ",".join("?" * len(paiements_ids))
    today = date.today().isoformat()

    with DB() as conn:
        elig = conn.execute(
            f"SELECT id, montant_verse FROM paiements WHERE id IN ({placeholders}) AND COALESCE(is_remis_caisse, 0) = 0",
            tuple(paiements_ids),
        ).fetchall()
        if not elig:
            return 0
        elig_ids = [r[0] for r in elig]
        total = round(sum(float(r[1] or 0) for r in elig), 3)
        ph2 = ",".join("?" * len(elig_ids))

        # 1. Créer la remise
        cur = conn.execute("""
            INSERT INTO remises_caisse (agent_nom, date_remise, montant_total, nb_paiements, paiements_ids, notes)
            VALUES (?,?,?,?,?,?)
        """, (agent_nom, today, total, len(elig_ids), json.dumps(elig_ids), notes))
        remise_id = cur.lastrowid

        # 2. Marquer uniquement les paiements éligibles comme remis
        conn.execute(f"""
            UPDATE paiements
            SET is_remis_caisse = 1, date_remise_caisse = ?
            WHERE id IN ({ph2}) AND COALESCE(is_remis_caisse, 0) = 0
        """, (today, *elig_ids))

    rid = remise_id if remise_id is not None else 0
    if rid:
        log_audit(
            "REMISE_CAISSE",
            "remise_caisse",
            rid,
            f"Agent {agent_nom} · {len(elig_ids)} paiement(s) · Total {total:.3f} DT",
            agent_nom=agent_nom,
        )
    return rid

def list_emplacements(actifs_uniquement: bool = False) -> list[dict]:
    """Liste les emplacements physiques paramétrés."""
    where = "WHERE actif=1" if actifs_uniquement else ""
    return query(f"SELECT * FROM emplacements {where} ORDER BY id ASC")

def add_emplacement(nom: str) -> int:
    """Ajoute un nouvel emplacement physique."""
    return execute("INSERT INTO emplacements (nom) VALUES (?)", (nom,))

def delete_emplacement(eid: int):
    """Supprime un emplacement."""
    execute("DELETE FROM emplacements WHERE id=?", (eid,))

def update_emplacement(eid: int, nom: str):
    """Modifie le nom d'un emplacement existant."""
    execute("UPDATE emplacements SET nom=? WHERE id=?", (nom, eid))


# ═════════════════════════════════════════════════════════════════════════════
# SOCIÉTÉS ÉMETTRICES (chèques / attestations) & CERTIFICAT DE PAIEMENT
# ═════════════════════════════════════════════════════════════════════════════

def list_societes(actifs_uniquement: bool = False) -> list[dict]:
    """Liste les sociétés émettrices configurées pour les dossiers / attestations."""
    where = "WHERE actif=1" if actifs_uniquement else ""
    return query(f"SELECT * FROM societes {where} ORDER BY est_defaut DESC, nom ASC")


def get_societe(societe_id: int) -> dict | None:
    r = query("SELECT * FROM societes WHERE id=?", (societe_id,))
    return r[0] if r else None


def get_default_societe() -> dict | None:
    r = query("SELECT * FROM societes WHERE actif=1 ORDER BY est_defaut DESC, id ASC LIMIT 1")
    return r[0] if r else None


def create_societe(data: dict) -> int:
    nom = (data.get("nom") or data.get("entete_fr_titre") or "").strip()
    if not nom:
        raise ValueError("Le nom de la société est obligatoire.")
    est_defaut = 1 if data.get("est_defaut") else 0
    with DB() as conn:
        if est_defaut:
            conn.execute("UPDATE societes SET est_defaut=0")
        cur = conn.execute("""
            INSERT INTO societes (
                type_personne, nom, matricule_fiscal,
                entete_fr_titre, entete_fr_sous_titre, entete_fr_details, ville_fr, pied_fr,
                entete_ar_titre, entete_ar_sous_titre, entete_ar_details, ville_ar, pied_ar,
                gerant_fr, gerant_ar, gerant_cin, gerant_cin_date,
                logo_path, est_defaut, actif
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)
        """, (
            (data.get("type_personne") or "morale").strip().lower(),
            nom,
            data.get("matricule_fiscal", ""),
            data.get("entete_fr_titre", nom),
            data.get("entete_fr_sous_titre", ""),
            data.get("entete_fr_details", ""),
            data.get("ville_fr", "Tunis") or "Tunis",
            data.get("pied_fr", ""),
            data.get("entete_ar_titre", nom),
            data.get("entete_ar_sous_titre", ""),
            data.get("entete_ar_details", ""),
            data.get("ville_ar", "تونس") or "تونس",
            data.get("pied_ar", ""),
            data.get("gerant_fr", ""),
            data.get("gerant_ar", ""),
            data.get("gerant_cin", ""),
            _fmt_date(data.get("gerant_cin_date")),
            data.get("logo_path", ""),
            est_defaut,
        ))
        return cur.lastrowid if cur.lastrowid is not None else 0


def update_societe(societe_id: int, data: dict):
    allowed = {
        "type_personne", "nom", "matricule_fiscal",
        "entete_fr_titre", "entete_fr_sous_titre", "entete_fr_details", "ville_fr", "pied_fr",
        "entete_ar_titre", "entete_ar_sous_titre", "entete_ar_details", "ville_ar", "pied_ar",
        "gerant_fr", "gerant_ar", "gerant_cin", "gerant_cin_date",
        "logo_path", "est_defaut", "actif",
    }
    cols = {k: v for k, v in data.items() if k in allowed}
    if not cols:
        return
    with DB() as conn:
        if cols.get("est_defaut"):
            conn.execute("UPDATE societes SET est_defaut=0")
        sets = ", ".join(f"{k}=?" for k in cols)
        conn.execute(f"UPDATE societes SET {sets} WHERE id=?", list(cols.values()) + [societe_id])


def set_default_societe(societe_id: int):
    with DB() as conn:
        conn.execute("UPDATE societes SET est_defaut=0")
        conn.execute("UPDATE societes SET est_defaut=1, actif=1 WHERE id=?", (societe_id,))


def delete_societe(societe_id: int):
    with DB() as conn:
        conn.execute("UPDATE cheques SET societe_id=NULL WHERE societe_id=?", (societe_id,))
        conn.execute("UPDATE dossiers SET societe_id=NULL WHERE societe_id=?", (societe_id,))
        conn.execute("DELETE FROM societes WHERE id=?", (societe_id,))
        # Si aucune société par défaut ne reste, promouvoir la première restante
        rem = conn.execute("SELECT id FROM societes WHERE est_defaut=1 LIMIT 1").fetchone()
        if not rem:
            first = conn.execute("SELECT id FROM societes ORDER BY id ASC LIMIT 1").fetchone()
            if first:
                conn.execute("UPDATE societes SET est_defaut=1 WHERE id=?", (first[0],))


def stats_par_societe() -> list[dict]:
    """Classement des effets et dossiers par société émettrice du certificat (inclut 'Non précisée')."""
    rows = query("""
        SELECT
            COALESCE(s.id, -1)                                        AS societe_id,
            COALESCE(s.nom, '— Non précisée —')                       AS societe_nom,
            COALESCE(s.type_personne, '')                             AS type_personne,
            COALESCE(s.matricule_fiscal, '')                          AS matricule_fiscal,
            COALESCE(s.est_defaut, 0)                                 AS est_defaut,
            COUNT(DISTINCT c.dossier_id)                              AS nb_dossiers,
            COUNT(c.id)                                               AS nb_effets,
            SUM(CASE WHEN COALESCE(c.type_effet,'cheque')='traite' THEN 1 ELSE 0 END) AS nb_traites,
            SUM(CASE WHEN c.statut_cheque = 'impaye' THEN 1 ELSE 0 END)               AS nb_impayes,
            SUM(CASE WHEN c.statut_cheque = 'regle' THEN 1 ELSE 0 END)                AS nb_regles,
            SUM(CASE WHEN COALESCE(c.certificat_paiement,0)=1 THEN 1 ELSE 0 END)      AS nb_certificats,
            ROUND(COALESCE(SUM(c.montant), 0), 3)                     AS total_montant,
            ROUND(COALESCE(SUM(CASE WHEN c.statut_cheque != 'regle' THEN c.montant ELSE 0 END), 0), 3) AS montant_impaye,
            ROUND(COALESCE(SUM(CASE WHEN c.statut_cheque = 'regle' THEN c.montant ELSE 0 END), 0), 3)  AS montant_regle
        FROM cheques c
        LEFT JOIN societes s ON c.societe_id = s.id
        GROUP BY COALESCE(s.id, -1)
        ORDER BY CASE WHEN s.id IS NULL THEN 1 ELSE 0 END, total_montant DESC, societe_nom ASC
    """)
    return rows


def set_certificat_paiement_cheque(
    cheque_id: int,
    existe: bool,
    date_cert: str = "",
    ref_cert: str = "",
):
    """Met à jour la présence et les métadonnées du certificat de paiement d'un chèque."""
    set_certificat_paiement_cheques([cheque_id], existe, date_cert, ref_cert)


def set_certificat_paiement_cheques(
    cheque_ids: list[int],
    existe: bool,
    date_cert: str = "",
    ref_cert: str = "",
):
    """Met à jour la présence du certificat de paiement sur un ou plusieurs chèques."""
    if not cheque_ids:
        return
    from datetime import date as _date
    val = 1 if existe else 0
    dt = _fmt_date(date_cert) if existe else ""
    if existe and not dt:
        dt = _date.today().isoformat()
    ref = (ref_cert or "").strip() if existe else ""
    placeholders = ",".join("?" * len(cheque_ids))
    with DB() as conn:
        conn.execute(
            f"""
            UPDATE cheques
            SET certificat_paiement=?, certificat_paiement_date=?, certificat_paiement_ref=?
            WHERE id IN ({placeholders})
            """,
            (val, dt, ref, *cheque_ids),
        )


def set_certificat_paiement(
    dossier_id: int,
    existe: bool,
    date_cert: str = "",
    ref_cert: str = "",
):
    """Compatibilité : met à jour tous les chèques d'un dossier."""
    cids = [r["id"] for r in query("SELECT id FROM cheques WHERE dossier_id=?", (dossier_id,))]
    set_certificat_paiement_cheques(cids, existe, date_cert, ref_cert)

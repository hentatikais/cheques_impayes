"""
reports/attestation_generator.py — Générateur d'attestations de paiement de chèque
Supporte : Français (LTR), Arabe (RTL natif via Qt HarfBuzz/ICU), et Bilingue (FR + AR).
L'en-tête et le pied de page sont entièrement modifiables et persistés dans la table `parametres`.
"""
from __future__ import annotations
import html as _html
import json
from datetime import date
from pathlib import Path

from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QFont, QImage, QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter

import core.dao as dao


# ═════════════════════════════════════════════════════════════════════════════
# EN-TÊTE / PIED DE PAGE PERSONNALISABLES (persistés dans `parametres`)
# ═════════════════════════════════════════════════════════════════════════════

HEADER_KEYS = [
    "att_entete_fr_titre",
    "att_entete_fr_sous_titre",
    "att_entete_fr_details",
    "att_entete_ar_titre",
    "att_entete_ar_sous_titre",
    "att_entete_ar_details",
    "att_ville_fr",
    "att_ville_ar",
    "att_pied_fr",
    "att_pied_ar",
    "att_gerant_fr",
    "att_gerant_ar",
    "att_gerant_cin",
    "att_gerant_cin_date",
    "att_logo_path",
]


def societe_to_header(soc: dict) -> dict:
    """Convertit une ligne de la table `societes` vers le dict d'en-tête `att_*`."""
    nom = soc.get("nom") or ""
    return {
        "att_entete_fr_titre":      soc.get("entete_fr_titre") or nom,
        "att_entete_fr_sous_titre": soc.get("entete_fr_sous_titre") or "",
        "att_entete_fr_details":    soc.get("entete_fr_details") or "",
        "att_entete_ar_titre":      soc.get("entete_ar_titre") or nom,
        "att_entete_ar_sous_titre": soc.get("entete_ar_sous_titre") or "",
        "att_entete_ar_details":    soc.get("entete_ar_details") or "",
        "att_ville_fr":             soc.get("ville_fr") or "Tunis",
        "att_ville_ar":             soc.get("ville_ar") or "تونس",
        "att_pied_fr":              soc.get("pied_fr") or "",
        "att_pied_ar":              soc.get("pied_ar") or "",
        "att_type_personne":        (soc.get("type_personne") or "morale").strip().lower(),
        "att_gerant_fr":            soc.get("gerant_fr") or "",
        "att_gerant_ar":            soc.get("gerant_ar") or "",
        "att_gerant_cin":           soc.get("gerant_cin") or "",
        "att_gerant_cin_date":      str(soc.get("gerant_cin_date") or "")[:10],
        "att_logo_path":            soc.get("logo_path") or "",
    }


def header_to_societe_fields(cfg: dict) -> dict:
    """Convertit un dict d'en-tête `att_*` vers les colonnes de la table `societes`."""
    return {
        "entete_fr_titre":      cfg.get("att_entete_fr_titre", ""),
        "entete_fr_sous_titre": cfg.get("att_entete_fr_sous_titre", ""),
        "entete_fr_details":    cfg.get("att_entete_fr_details", ""),
        "ville_fr":             cfg.get("att_ville_fr", "Tunis") or "Tunis",
        "pied_fr":              cfg.get("att_pied_fr", ""),
        "entete_ar_titre":      cfg.get("att_entete_ar_titre", ""),
        "entete_ar_sous_titre": cfg.get("att_entete_ar_sous_titre", ""),
        "entete_ar_details":    cfg.get("att_entete_ar_details", ""),
        "ville_ar":             cfg.get("att_ville_ar", "تونس") or "تونس",
        "pied_ar":              cfg.get("att_pied_ar", ""),
        "type_personne":        (cfg.get("att_type_personne") or "morale").strip().lower(),
        "gerant_fr":            cfg.get("att_gerant_fr", ""),
        "gerant_ar":            cfg.get("att_gerant_ar", ""),
        "gerant_cin":           cfg.get("att_gerant_cin", ""),
        "gerant_cin_date":      cfg.get("att_gerant_cin_date", ""),
        "logo_path":            cfg.get("att_logo_path", ""),
    }


def load_attestation_header(societe_id: int | None = None) -> dict:
    """
    Charge l'en-tête d'attestation pour la société donnée (`societe_id`),
    sinon la société par défaut, sinon repli sur `parametres`.
    """
    soc = None
    try:
        if societe_id is not None:
            soc = dao.get_societe(societe_id)
        if soc is None:
            soc = dao.get_default_societe()
    except Exception:
        soc = None

    if soc is not None:
        return societe_to_header(soc)

    params = dao.get_all_params()
    soc_default = params.get("raison_sociale_societe", "") or "Votre Société"
    mf_default = params.get("matricule_fiscal", "") or ""
    fr_details_default = f"Matricule Fiscal : {mf_default}" if mf_default else ""
    ar_details_default = f"المعرف الجبائي : {mf_default}" if mf_default else ""

    return {
        "att_entete_fr_titre":      params.get("att_entete_fr_titre") or soc_default,
        "att_entete_fr_sous_titre": params.get("att_entete_fr_sous_titre", ""),
        "att_entete_fr_details":    params.get("att_entete_fr_details") if "att_entete_fr_details" in params else fr_details_default,
        "att_entete_ar_titre":      params.get("att_entete_ar_titre") or soc_default,
        "att_entete_ar_sous_titre": params.get("att_entete_ar_sous_titre", ""),
        "att_entete_ar_details":    params.get("att_entete_ar_details") if "att_entete_ar_details" in params else ar_details_default,
        "att_ville_fr":             params.get("att_ville_fr") or "Tunis",
        "att_ville_ar":             params.get("att_ville_ar") or "تونس",
        "att_pied_fr":              params.get("att_pied_fr", ""),
        "att_pied_ar":              params.get("att_pied_ar", ""),
        "att_gerant_fr":            params.get("att_gerant_fr", ""),
        "att_gerant_ar":            params.get("att_gerant_ar", ""),
        "att_gerant_cin":           params.get("att_gerant_cin", ""),
        "att_gerant_cin_date":      params.get("att_gerant_cin_date", ""),
        "att_logo_path":            params.get("att_logo_path", ""),
    }


def save_attestation_header(cfg: dict, societe_id: int | None = None):
    """Persiste l'en-tête dans la société ciblée (ou par défaut) et synchronise `parametres` si défaut."""
    target_soc = None
    try:
        if societe_id is not None:
            target_soc = dao.get_societe(societe_id)
        if target_soc is None:
            target_soc = dao.get_default_societe()
    except Exception:
        target_soc = None

    if target_soc is not None:
        dao.update_societe(target_soc["id"], header_to_societe_fields(cfg))
        if not target_soc.get("est_defaut"):
            return

    for k in HEADER_KEYS:
        if k in cfg:
            dao.set_param(k, str(cfg[k] or ""))


# ═════════════════════════════════════════════════════════════════════════════
# FORMATAGE & CONVERSION MONTANT EN LETTRES (FR & AR — Dinars tunisiens)
# ═════════════════════════════════════════════════════════════════════════════

def fmt_money_num(val) -> str:
    try:
        return f"{float(val):,.3f}".replace(",", "\u00a0")
    except Exception:
        return "0.000"


def fmt_date_fr(val) -> str:
    if not val:
        return ""
    s = str(val)[:10]
    parts = s.split("-")
    if len(parts) == 3:
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    return s


def _int_to_words_fr(n: int) -> str:
    if n == 0:
        return "zéro"
    units = [
        "", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
        "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize",
        "dix-sept", "dix-huit", "dix-neuf",
    ]
    tens = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante"]

    def under_100(x: int) -> str:
        if x < 20:
            return units[x]
        if x < 70:
            t, u = divmod(x, 10)
            if u == 0:
                return tens[t]
            if u == 1:
                return f"{tens[t]} et un"
            return f"{tens[t]}-{units[u]}"
        if x < 80:
            u = x - 60
            if u == 11:
                return "soixante et onze"
            return f"soixante-{units[u]}"
        # 80..99
        u = x - 80
        if u == 0:
            return "quatre-vingts"
        return f"quatre-vingt-{units[u]}"

    def under_1000(x: int) -> str:
        h, r = divmod(x, 100)
        parts = []
        if h == 1:
            parts.append("cent")
        elif h > 1:
            parts.append(f"{units[h]} cent{'s' if r == 0 else ''}")
        if r:
            parts.append(under_100(r))
        return " ".join(parts)

    parts = []
    millions, rem = divmod(n, 1_000_000)
    if millions:
        if millions == 1:
            parts.append("un million")
        else:
            parts.append(f"{under_1000(millions)} millions")
    thousands, rem = divmod(rem, 1_000)
    if thousands:
        if thousands == 1:
            parts.append("mille")
        else:
            # accord "cent" / "vingt" retiré avant "mille"
            w = under_1000(thousands)
            if w.endswith("cents"):
                w = w[:-1]
            if w.endswith("vingts"):
                w = w[:-1]
            parts.append(f"{w} mille")
    if rem:
        parts.append(under_1000(rem))
    return " ".join(parts)


def montant_en_lettres_fr(val: float) -> str:
    """Convertit un montant en dinars tunisiens (3 décimales) en lettres françaises."""
    try:
        total_millimes = round(abs(float(val)) * 1000)
    except Exception:
        total_millimes = 0
    dinars, millimes = divmod(total_millimes, 1000)
    parts = []
    if dinars == 0 and millimes == 0:
        return "Zéro dinar"
    if dinars > 0:
        unit = "dinar" if dinars == 1 else "dinars"
        parts.append(f"{_int_to_words_fr(dinars)} {unit}")
    if millimes > 0:
        munit = "millime" if millimes == 1 else "millimes"
        parts.append(f"{_int_to_words_fr(millimes)} {munit}")
    res = " et ".join(parts)
    return res[0].upper() + res[1:]


def _int_to_words_ar(n: int) -> str:
    if n == 0:
        return "صفر"
    ones = [
        "", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة",
        "عشرة", "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر",
        "ستة عشر", "سبعة عشر", "ثمانية عشر", "تسعة عشر",
    ]
    tens = ["", "عشرة", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون"]
    hundreds = [
        "", "مائة", "مائتان", "ثلاثمائة", "أربعمائة", "خمسمائة",
        "ستمائة", "سبعمائة", "ثمانمائة", "تسعمائة",
    ]

    def under_1000(x: int) -> str:
        h, r = divmod(x, 100)
        p = []
        if h:
            p.append(hundreds[h])
        if r:
            if r < 20:
                p.append(ones[r])
            else:
                t, u = divmod(r, 10)
                if u:
                    p.append(ones[u])
                p.append(tens[t])
        return " و".join(p)

    parts = []
    millions, rem = divmod(n, 1_000_000)
    if millions:
        if millions == 1:
            parts.append("مليون")
        elif millions == 2:
            parts.append("مليونان")
        elif 3 <= millions <= 10:
            parts.append(f"{under_1000(millions)} ملايين")
        else:
            parts.append(f"{under_1000(millions)} مليون")

    thousands, rem = divmod(rem, 1_000)
    if thousands:
        if thousands == 1:
            parts.append("ألف")
        elif thousands == 2:
            parts.append("ألفان")
        elif 3 <= thousands <= 10:
            parts.append(f"{under_1000(thousands)} آلاف")
        else:
            parts.append(f"{under_1000(thousands)} ألف")

    if rem:
        parts.append(under_1000(rem))
    return " و".join(parts)


def montant_en_lettres_ar(val: float) -> str:
    """Convertit un montant en dinars tunisiens (3 décimales) en lettres arabes."""
    try:
        total_millimes = round(abs(float(val)) * 1000)
    except Exception:
        total_millimes = 0
    dinars, millimes = divmod(total_millimes, 1000)
    parts = []
    if dinars == 0 and millimes == 0:
        return "صفر دينار"
    if dinars > 0:
        if dinars == 1:
            parts.append("دينار واحد")
        elif dinars == 2:
            parts.append("ديناران")
        elif 3 <= (dinars % 100) <= 10:
            parts.append(f"{_int_to_words_ar(dinars)} دنانير")
        elif (dinars % 100) == 0:
            parts.append(f"{_int_to_words_ar(dinars)} دينار")
        else:
            parts.append(f"{_int_to_words_ar(dinars)} دينارا")
    if millimes > 0:
        if millimes == 1:
            parts.append("مليم واحد")
        elif millimes == 2:
            parts.append("مليمان")
        elif 3 <= (millimes % 100) <= 10:
            parts.append(f"{_int_to_words_ar(millimes)} مليمات")
        elif (millimes % 100) == 0:
            parts.append(f"{_int_to_words_ar(millimes)} مليم")
        else:
            parts.append(f"{_int_to_words_ar(millimes)} مليما")
    return " و".join(parts)


MODE_PAIEMENT_MAP_AR = {
    "Espèces": "نقداً",
    "Especes": "نقداً",
    "Virement bancaire": "تحويل بنكي",
    "Virement": "تحويل بنكي",
    "Versement bancaire": "إيداع بنكي",
    "Versement": "إيداع بنكي",
    "Chèque de remplacement": "شيك تعويضي",
    "Chèque": "شيك",
    "Carte bancaire": "بطاقة بنكية",
    "Traite": "كمبيالة",
}


def mode_to_ar(mode_fr: str) -> str:
    if not mode_fr:
        return "—"
    m = mode_fr.strip()
    if m in MODE_PAIEMENT_MAP_AR:
        return MODE_PAIEMENT_MAP_AR[m]
    ml = m.lower()
    if "esp" in ml:
        return "نقداً"
    if "vir" in ml:
        return "تحويل بنكي"
    if "vers" in ml:
        return "إيداع بنكي"
    if "chq" in ml or "chèq" in ml or "cheq" in ml:
        return "شيك"
    if "cart" in ml:
        return "بطاقة بنكية"
    if "trait" in ml:
        return "كمبيالة"
    return m


# ═════════════════════════════════════════════════════════════════════════════
# CHARGEMENT DES DONNÉES CHÈQUE(S) / DOSSIER / PAIEMENT
# ═════════════════════════════════════════════════════════════════════════════

def load_attestation_data(
    cheque_ids: list[int] | None = None,
    dossier_id: int | None = None,
    paiement_id: int | None = None,
) -> dict:
    """
    Charge les données pré-remplies pour une attestation à partir d'un ou plusieurs
    chèques, d'un dossier, ou d'un paiement.
    """
    cheques: list[dict] = []
    dos: dict | None = None
    pay: dict | None = None

    if paiement_id is not None:
        r = dao.query("SELECT * FROM paiements WHERE id=?", (paiement_id,))
        if r:
            pay = r[0]
            dossier_id = pay["dossier_id"]
            if pay.get("cheques_soldes"):
                try:
                    cids = json.loads(pay["cheques_soldes"])
                    if isinstance(cids, list) and cids:
                        cheque_ids = [int(x) for x in cids]
                except Exception:
                    pass

    if cheque_ids:
        placeholders = ",".join("?" * len(cheque_ids))
        cheques = dao.query(
            f"""
            SELECT c.*, d.numero_dossier, d.debiteur_id,
                   sc.nom AS societe_nom,
                   de.raison_sociale, de.matricule_fiscal, de.cin,
                   de.gerant, de.telephone, de.adresse, de.gouvernorat
            FROM cheques c
            JOIN dossiers d ON c.dossier_id = d.id
            JOIN debiteurs de ON d.debiteur_id = de.id
            LEFT JOIN societes sc ON c.societe_id = sc.id
            WHERE c.id IN ({placeholders})
            ORDER BY c.date_cheque ASC
            """,
            tuple(cheque_ids),
        )
        if cheques and dossier_id is None:
            dossier_id = cheques[0]["dossier_id"]

    if dossier_id is not None:
        dos = dao.get_dossier(dossier_id)
        if not cheques:
            cheques = dao.query(
                """
                SELECT c.*, d.numero_dossier, d.debiteur_id,
                       sc.nom AS societe_nom,
                       de.raison_sociale, de.matricule_fiscal, de.cin,
                       de.gerant, de.telephone, de.adresse, de.gouvernorat
                FROM cheques c
                JOIN dossiers d ON c.dossier_id = d.id
                JOIN debiteurs de ON d.debiteur_id = de.id
                LEFT JOIN societes sc ON c.societe_id = sc.id
                WHERE c.dossier_id = ?
                ORDER BY c.date_cheque ASC
                """,
                (dossier_id,),
            )

    # Chercher le paiement le plus récent couvrant le(s) chèque(s) si non fourni
    if pay is None and dossier_id is not None:
        pays = dao.query(
            "SELECT * FROM paiements WHERE dossier_id=? ORDER BY date_paiement DESC, id DESC",
            (dossier_id,),
        )
        if cheque_ids:
            target_set = set(cheque_ids)
            for p in pays:
                try:
                    cids = set(json.loads(p.get("cheques_soldes") or "[]"))
                    if target_set & cids:
                        pay = p
                        break
                except Exception:
                    continue
        if pay is None and pays:
            pay = pays[0]

    # Débiteur info
    first_c = cheques[0] if cheques else {}
    deb_nom = first_c.get("raison_sociale") or (dos.get("raison_sociale") if dos else "") or ""
    deb_mf = first_c.get("matricule_fiscal") or (dos.get("matricule_fiscal") if dos else "") or ""
    deb_cin = first_c.get("cin") or (dos.get("cin") if dos else "") or ""
    deb_gerant = first_c.get("gerant") or (dos.get("gerant") if dos else "") or ""
    deb_id_txt = f"MF : {deb_mf}" if deb_mf else ""

    numero_dossier = first_c.get("numero_dossier") or (dos.get("numero_dossier") if dos else "") or ""
    total_cheques = sum(float(c.get("montant") or 0) for c in cheques)
    total_rembourse = sum(float(c.get("montant_rembourse") or 0) for c in cheques)
    montant_paye = total_rembourse if total_rembourse > 0 else total_cheques

    # Date paiement
    date_paiement = ""
    if pay and pay.get("date_paiement"):
        date_paiement = str(pay["date_paiement"])[:10]
    else:
        for c in cheques:
            if c.get("date_remboursement"):
                date_paiement = str(c["date_remboursement"])[:10]
                break
    if not date_paiement:
        date_paiement = date.today().isoformat()

    mode_paiement = (pay.get("mode_paiement") if pay else "") or "Espèces"
    ref_paiement = (pay.get("ref_paiement") if pay else "") or ""

    ref_id = first_c.get("id") or dossier_id or 0
    ref_att = f"ATT-{date.today().year}-{ref_id:04d}" if ref_id else f"ATT-{date.today().year}"

    # Société émettrice et statut certificat déterminés depuis le(s) chèque(s)
    chq_societe_id = next((c.get("societe_id") for c in cheques if c.get("societe_id") is not None), None)
    chq_societe_nom = next((c.get("societe_nom") for c in cheques if c.get("societe_nom")), "")
    nb_cert = sum(1 for c in cheques if c.get("certificat_paiement"))
    cert_all = bool(cheques) and nb_cert == len(cheques)
    cert_dt = next((str(c.get("certificat_paiement_date") or "")[:10] for c in cheques if c.get("certificat_paiement") and c.get("certificat_paiement_date")), "")
    cert_ref = next((str(c.get("certificat_paiement_ref") or "") for c in cheques if c.get("certificat_paiement") and c.get("certificat_paiement_ref")), "")

    return {
        "dossier_id": dossier_id,
        "cheque_ids": [c["id"] for c in cheques if c.get("id") is not None],
        "societe_id": chq_societe_id,
        "societe_nom": chq_societe_nom,
        "certificat_paiement": cert_all,
        "certificat_paiement_date": cert_dt,
        "certificat_paiement_ref": cert_ref,
        "nb_certificats": nb_cert,
        "ref_attestation": ref_att,
        "date_delivrance": date.today().isoformat(),
        "date_paiement": date_paiement,
        "numero_dossier": numero_dossier,
        "debiteur_fr": deb_nom,
        "debiteur_ar": "",  # modifiable par l'utilisateur si souhaité
        "gerant_fr": deb_gerant,
        "gerant_ar": "",  # modifiable par l'utilisateur si souhaité
        "cin": deb_cin,
        "debiteur_identifiant": deb_id_txt,
        "debiteur_adresse": first_c.get("adresse") or "",
        "mode_paiement_fr": mode_paiement,
        "mode_paiement_ar": mode_to_ar(mode_paiement),
        "ref_paiement": ref_paiement,
        "montant_paye": montant_paye,
        "observations": "",
        "signataire_fr": "La Direction / Le Gérant",
        "signataire_ar": "الإدارة / الوكيل",
        "cheques": [
            {
                "id": c.get("id"),
                "societe_id": c.get("societe_id"),
                "societe_nom": c.get("societe_nom") or "",
                "type_effet": (c.get("type_effet") or "cheque").strip().lower(),
                "numero_cheque": c.get("numero_cheque") or "",
                "banque": c.get("banque") or "",
                "date_cheque": str(c.get("date_cheque") or "")[:10],
                "date_echeance": str(c.get("date_echeance") or "")[:10],
                "montant": float(c.get("montant") or 0),
            }
            for c in cheques
        ],
    }


# ═════════════════════════════════════════════════════════════════════════════
# CONSTRUCTION HTML (COMPATIBLE QTextDocument — LTR FR & RTL AR NATIF)
# ═════════════════════════════════════════════════════════════════════════════

def _esc(val: str) -> str:
    return _html.escape(val or "")


def _multiline(val: str) -> str:
    return _esc(val).replace("\n", "<br/>")


def _multiline_ar(val: str) -> str:
    """Échappe un texte RTL multi-lignes en protégeant les numéros (ex: 71 000 000) du retournement BiDi."""
    import re
    esc = _esc(val)
    # Encadrer les séquences numériques avec espaces (tél, fax, codes) par LRM
    esc = re.sub(r"(\d[\d\s\-/\.]{3,}\d)", lambda m: f"\u200e{m.group(1)}\u200e", esc)
    return esc.replace("\n", "<br/>")


def _logo_img_tag(logo_path: str, max_w: int = 85, max_h: int = 60) -> str:
    if not logo_path:
        return ""
    p = Path(logo_path)
    if not p.is_file():
        return ""
    img = QImage(str(p))
    if img.isNull():
        return ""
    iw, ih = img.width(), img.height()
    if iw <= 0 or ih <= 0:
        return ""
    scale = min(max_w / iw, max_h / ih, 1.0)
    w = max(1, int(iw * scale))
    h = max(1, int(ih * scale))
    url = QUrl.fromLocalFile(str(p.resolve())).toString()
    return f'<img src="{url}" width="{w}" height="{h}" />'


def _render_section_fr(data: dict, header: dict, compact: bool = False) -> str:
    pad_hdr = "5px" if compact else "11px"
    cell_pad = "3px 6px" if compact else "5px 7px"
    f_title = "11.5pt" if compact else "16pt"
    f_soc = "10.5pt" if compact else "14pt"
    f_body = "8.5pt" if compact else "10.5pt"
    f_tbl = "8pt" if compact else "9.5pt"
    f_sm = "7pt" if compact else "8.5pt"
    sp = "4px" if compact else "12px"
    p_margin = "2px" if compact else "6px"

    soc_titre = _esc(header.get("att_entete_fr_titre", ""))
    soc_sub = _esc(header.get("att_entete_fr_sous_titre", ""))
    soc_det = _multiline(header.get("att_entete_fr_details", ""))
    soc_gerant = _esc(header.get("att_gerant_fr", ""))
    soc_gerant_cin = _esc(header.get("att_gerant_cin", ""))
    soc_gerant_cin_dt = _esc(fmt_date_fr(header.get("att_gerant_cin_date", "")))
    ville = _esc(header.get("att_ville_fr", "Tunis"))
    pied = _multiline(header.get("att_pied_fr", ""))
    logo_html = _logo_img_tag(
        header.get("att_logo_path", ""),
        max_w=70 if compact else 90,
        max_h=50 if compact else 65,
    )

    cheques = data.get("cheques") or []
    plural = len(cheques) > 1
    types = {(c.get("type_effet") or "cheque").strip().lower() for c in cheques}
    only_tr = types == {"traite"}
    mixed = "traite" in types and "cheque" in types
    if only_tr:
        doc_title = (
            "ATTESTATION DE PAIEMENT DE TRAITES"
            if plural else "ATTESTATION DE PAIEMENT DE LETTRE DE CHANGE (TRAITE)"
        )
        chq_word = "des lettres de change (traites) détaillées" if plural else "de la lettre de change (traite) détaillée"
        col_num_fr, col_dt_fr = "N° Traite", "Date d'échéance"
    elif mixed:
        doc_title = "ATTESTATION DE PAIEMENT D'EFFETS DE COMMERCE"
        chq_word = "des effets de commerce (chèques et traites) détaillés"
        col_num_fr, col_dt_fr = "N° Effet", "Date / Échéance"
    else:
        doc_title = (
            "ATTESTATION DE PAIEMENT DE CHÈQUES"
            if plural else "ATTESTATION DE PAIEMENT DE CHÈQUE"
        )
        chq_word = "des chèques détaillés" if plural else "du chèque détaillé"
        col_num_fr, col_dt_fr = "N° Chèque", "Date du chèque"

    ref_att = _esc(data.get("ref_attestation", ""))
    date_del = _esc(fmt_date_fr(data.get("date_delivrance", "")))
    date_pay = _esc(fmt_date_fr(data.get("date_paiement", "")))
    num_dos = _esc(data.get("numero_dossier", ""))
    deb = _esc(data.get("debiteur_fr", "")) or "—"
    deb_id = _esc(data.get("debiteur_identifiant", ""))
    gerant = _esc(data.get("gerant_fr", ""))
    cin = _esc(data.get("cin", ""))
    mode = _esc(data.get("mode_paiement_fr", "")) or "—"
    ref_pay = _esc(data.get("ref_paiement", ""))
    montant = float(data.get("montant_paye") or 0)
    lettres = _esc(montant_en_lettres_fr(montant))
    obs_raw = (data.get("observations") or "").strip()
    obs_has_ar = any("\u0600" <= ch <= "\u06ff" for ch in obs_raw)
    obs = _multiline_ar(obs_raw) if obs_has_ar else f'<span dir="ltr">{_multiline(obs_raw)}</span>' if obs_raw else ""
    signataire = _esc(data.get("signataire_fr", "La Direction"))

    soc_is_phys = (header.get("att_type_personne") or "morale").strip().lower() == "physique"
    if soc_is_phys:
        if soc_gerant_cin:
            _cin_dt_fr = f" du <b>{soc_gerant_cin_dt}</b>" if soc_gerant_cin_dt else ""
            soc_rep_clause = f' (titulaire de la CIN N° <b>{soc_gerant_cin}</b>{_cin_dt_fr}),'
        else:
            soc_rep_clause = ','
        sig_gerant_html = ""
        nous_fr = "Je soussigné(e)"
        attestons_fr = "atteste"
    else:
        if soc_gerant and soc_gerant_cin:
            _cin_dt_fr = f" du <b>{soc_gerant_cin_dt}</b>" if soc_gerant_cin_dt else ""
            soc_rep_clause = f', représentée par son gérant <b>{soc_gerant}</b> (CIN N° <b>{soc_gerant_cin}</b>{_cin_dt_fr}),'
        elif soc_gerant:
            soc_rep_clause = f', représentée par son gérant <b>{soc_gerant}</b>,'
        else:
            soc_rep_clause = ','
        sig_gerant_html = f'<br/><span style="font-size:{f_sm}; color:#333;">{soc_gerant}</span>' if soc_gerant else ""
        nous_fr = "Nous soussignés"
        attestons_fr = "attestons"

    id_clause = f" ({deb_id})" if deb_id else ""
    if gerant and cin:
        rep_clause = f", représenté(e) par son gérant <b>{gerant}</b>, titulaire de la CIN N° <b>{cin}</b>,"
    elif gerant:
        rep_clause = f", représenté(e) par son gérant <b>{gerant}</b>,"
    elif cin:
        rep_clause = f" (CIN N° <b>{cin}</b>)"
    else:
        rep_clause = ""
    ref_pay_clause = f" (Réf. : {ref_pay})" if ref_pay else ""
    dos_clause = f" — Dossier N° <b>{num_dos}</b>" if num_dos else ""

    logo_cell = f'<td width="16%" valign="middle" align="left">{logo_html}</td>' if logo_html else ""
    soc_w = "54%" if logo_html else "68%"

    hdr_html = f"""
    <table width="100%" cellspacing="0" cellpadding="4" style="border-bottom:2px solid #0F6E56; margin-bottom:{sp};">
      <tr>
        {logo_cell}
        <td width="{soc_w}" valign="middle" align="left">
          <div style="font-size:{f_soc}; font-weight:bold; color:#0F6E56;">{soc_titre}</div>
          {f'<div style="font-size:{f_sm}; font-weight:bold; color:#1A1A2E; margin-top:2px;">{soc_sub}</div>' if soc_sub else ''}
          {f'<div style="font-size:{f_sm}; color:#555555; margin-top:2px;">{soc_det}</div>' if soc_det else ''}
        </td>
        <td width="30%" valign="middle" align="right" style="font-size:{f_sm}; color:#444444;">
          <b>Réf. :</b> {ref_att}<br/>
          <b>Date :</b> {date_del}
          {f'<br/><b>Dossier :</b> {num_dos}' if num_dos else ''}
        </td>
      </tr>
    </table>
    """

    rows_html = ""
    total_chq = 0.0
    for c in cheques:
        m = float(c.get("montant") or 0)
        total_chq += m
        is_tr = (c.get("type_effet") or "cheque").strip().lower() == "traite"
        num_cell = _esc(c.get("numero_cheque", "—"))
        if mixed:
            num_cell = f"{'Traite ' if is_tr else 'Chèque '}{num_cell}"
        dt_raw = (c.get("date_echeance") or c.get("date_cheque", "")) if is_tr else c.get("date_cheque", "")
        rows_html += f"""
        <tr>
          <td style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:center;">{num_cell}</td>
          <td style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:center;">{_esc(c.get('banque','—'))}</td>
          <td style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:center;">{_esc(fmt_date_fr(dt_raw))}</td>
          <td style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:right; font-weight:bold;">{fmt_money_num(m)}\u00a0DT</td>
        </tr>
        """
    if not rows_html:
        rows_html = f'<tr><td colspan="4" style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:center; color:#777;">—</td></tr>'

    tbl_html = f"""
    <table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse; font-size:{f_tbl}; margin-top:{sp}; margin-bottom:{sp};">
      <tr style="background-color:#0F6E56; color:#FFFFFF;">
        <th width="26%" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:center; font-weight:bold;">{col_num_fr}</th>
        <th width="26%" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:center; font-weight:bold;">Banque</th>
        <th width="23%" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:center; font-weight:bold;">{col_dt_fr}</th>
        <th width="25%" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:right; font-weight:bold;">Montant (DT)</th>
      </tr>
      {rows_html}
      <tr style="background-color:#E1F5EE; color:#0F6E56;">
        <td colspan="3" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:right; font-weight:bold;">TOTAL PAYÉ :</td>
        <td style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:right; font-weight:bold;">{fmt_money_num(montant)}\u00a0DT</td>
      </tr>
    </table>
    """

    obs_block = (
        f'<p style="font-size:{f_sm}; color:#444444; margin-top:{p_margin}; margin-bottom:{p_margin};"><b>Observations :</b> {obs}</p>'
        if obs else ""
    )
    pied_block = (
        f'<div style="border-top:1px solid #DDD; padding-top:3px; margin-top:{p_margin}; '
        f'text-align:center; font-size:6.5pt; color:#777;">{pied}</div>'
        if pied else ""
    )

    sig_space = "<br/>" if compact else "<br/><br/><br/><br/>"

    return f"""
    <div dir="ltr" style="font-family:'Segoe UI',Arial,sans-serif; color:#1A1A2E;">
      {hdr_html}
      <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:2px; margin-bottom:{sp};">
        <tr>
          <td align="center" style="background-color:#F0F7F4; border:1px solid #0F6E56; padding:{pad_hdr};">
            <span style="font-size:{f_title}; font-weight:bold; color:#0F6E56; letter-spacing:1px;">{doc_title}</span>
          </td>
        </tr>
      </table>

      <p style="font-size:{f_body}; text-align:justify; margin-top:{p_margin}; margin-bottom:{p_margin};">
        {nous_fr}, <b>{soc_titre}</b>{soc_rep_clause} {attestons_fr} par la présente que
        <b>{deb}</b>{id_clause}{rep_clause} a procédé au règlement intégral {chq_word}
        ci-dessous{dos_clause}, le <b>{date_pay}</b>, par <b>{mode}</b>{ref_pay_clause}.
      </p>

      {tbl_html}

      <p style="font-size:{f_body}; margin-top:{p_margin}; margin-bottom:{p_margin};">
        Arrêtée la présente attestation à la somme de :
        <b style="color:#0F6E56;">{lettres}</b>
        (<b>{fmt_money_num(montant)}\u00a0DT</b>).
      </p>

      <p style="font-size:{f_body}; margin-top:{p_margin}; margin-bottom:{p_margin};">
        La présente attestation est délivrée à l’intéressé(e) pour servir et valoir ce que de droit.
      </p>

      {obs_block}

      <table width="100%" cellspacing="0" cellpadding="2" style="margin-top:{'4px' if compact else '24px'};">
        <tr>
          <td width="55%" valign="top" style="font-size:{f_body};">
            Fait à <b>{ville}</b>, le <b>{date_del}</b>
          </td>
          <td width="45%" valign="top" align="center" style="font-size:{f_body};">
            <b>{signataire}</b>{sig_gerant_html}<br/>
            <span style="font-size:{f_sm}; color:#666;">Signature &amp; Cachet</span>
            {sig_space}
          </td>
        </tr>
      </table>
      {pied_block}
    </div>
    """


def _render_section_ar(data: dict, header: dict, compact: bool = False) -> str:
    pad_hdr = "5px" if compact else "11px"
    cell_pad = "3px 6px" if compact else "5px 7px"
    f_title = "12pt" if compact else "17pt"
    f_soc = "10.5pt" if compact else "14pt"
    f_body = "8.5pt" if compact else "11pt"
    f_tbl = "8pt" if compact else "9.5pt"
    f_sm = "7pt" if compact else "8.5pt"
    sp = "4px" if compact else "12px"
    p_margin = "2px" if compact else "6px"

    soc_titre = _esc(header.get("att_entete_ar_titre") or header.get("att_entete_fr_titre") or "")
    soc_sub = _esc(header.get("att_entete_ar_sous_titre", ""))
    soc_det = _multiline_ar(header.get("att_entete_ar_details", ""))
    soc_gerant = _esc(header.get("att_gerant_ar") or header.get("att_gerant_fr") or "")
    soc_gerant_cin = _esc(header.get("att_gerant_cin", ""))
    soc_gerant_cin_dt = _esc(fmt_date_fr(header.get("att_gerant_cin_date", "")))
    ville = _esc(header.get("att_ville_ar", "تونس"))
    pied = _multiline_ar(header.get("att_pied_ar", ""))
    logo_html = _logo_img_tag(
        header.get("att_logo_path", ""),
        max_w=70 if compact else 90,
        max_h=50 if compact else 65,
    )

    cheques = data.get("cheques") or []
    plural = len(cheques) > 1
    types = {(c.get("type_effet") or "cheque").strip().lower() for c in cheques}
    only_tr = types == {"traite"}
    mixed = "traite" in types and "cheque" in types
    if only_tr:
        doc_title = "شهادة خلاص كمبيالات" if plural else "شهادة خلاص كمبيالة"
        chq_phrase = "كامل مبلغ الكمبيالات المبينة تفاصيلها أدناه" if plural else "كامل مبلغ الكمبيالة المبينة تفاصيلها أدناه"
        col_num_ar, col_dt_ar = "رقم الكمبيالة", "تاريخ الاستحقاق"
    elif mixed:
        doc_title = "شهادة خلاص أوراق تجارية"
        chq_phrase = "كامل مبلغ الأوراق التجارية (الشيكات والكمبيالات) المبينة تفاصيلها أدناه"
        col_num_ar, col_dt_ar = "رقم الورقة", "التاريخ / الاستحقاق"
    else:
        doc_title = "شهادة خلاص شيكات" if plural else "شهادة خلاص شيك"
        chq_phrase = "كامل مبلغ الشيكات المبينة تفاصيلها أدناه" if plural else "كامل مبلغ الشيك المبين تفاصيله أدناه"
        col_num_ar, col_dt_ar = "رقم الشيك", "تاريخ الشيك"

    ref_att = _esc(data.get("ref_attestation", ""))
    date_del = _esc(fmt_date_fr(data.get("date_delivrance", "")))
    date_pay = _esc(fmt_date_fr(data.get("date_paiement", "")))
    num_dos = _esc(data.get("numero_dossier", ""))
    deb = _esc(data.get("debiteur_ar") or data.get("debiteur_fr") or "—")
    deb_id = _esc(data.get("debiteur_identifiant", ""))
    gerant = _esc(data.get("gerant_ar") or data.get("gerant_fr") or "")
    cin = _esc(data.get("cin", ""))
    mode = _esc(data.get("mode_paiement_ar") or mode_to_ar(data.get("mode_paiement_fr", "")))
    ref_pay = _esc(data.get("ref_paiement", ""))
    montant = float(data.get("montant_paye") or 0)
    lettres = _esc(montant_en_lettres_ar(montant))
    obs_raw = (data.get("observations") or "").strip()
    obs_has_ar = any("\u0600" <= ch <= "\u06ff" for ch in obs_raw)
    obs = _multiline_ar(obs_raw) if obs_has_ar else f'<span dir="ltr">{_multiline(obs_raw)}</span>' if obs_raw else ""
    signataire = _esc(data.get("signataire_ar", "الإدارة / الوكيل"))

    soc_is_phys = (header.get("att_type_personne") or "morale").strip().lower() == "physique"
    if soc_is_phys:
        if soc_gerant_cin:
            _cin_dt_ar = f' بتاريخ <span dir="ltr"><b>{soc_gerant_cin_dt}</b></span>' if soc_gerant_cin_dt else ""
            soc_rep_clause = f' (صاحب(ة) ب.ت.و عدد <span dir="ltr"><b>{soc_gerant_cin}</b></span>{_cin_dt_ar})،'
        else:
            soc_rep_clause = '،'
        sig_gerant_ar_html = ""
        nous_ar = "أنا الممضي(ة) أسفله"
        nashhad_ar = "أشهد"
    else:
        if soc_gerant and soc_gerant_cin:
            _cin_dt_ar = f' بتاريخ <span dir="ltr"><b>{soc_gerant_cin_dt}</b></span>' if soc_gerant_cin_dt else ""
            soc_rep_clause = f'، ممثلة في شخص وكيلها <b>{soc_gerant}</b> (صاحب ب.ت.و عدد <span dir="ltr"><b>{soc_gerant_cin}</b></span>{_cin_dt_ar})،'
        elif soc_gerant:
            soc_rep_clause = f'، ممثلة في شخص وكيلها <b>{soc_gerant}</b>،'
        else:
            soc_rep_clause = '،'
        sig_gerant_ar_html = f'<br/><span style="font-size:{f_sm}; color:#333;">{soc_gerant}</span>' if soc_gerant else ""
        nous_ar = "نحن الممضون أسفله"
        nashhad_ar = "نشهد"

    id_clause = f' (<span dir="ltr">{deb_id}</span>)' if deb_id else ""
    if gerant and cin:
        rep_clause = f'، ممثلة في شخص وكيلها <b>{gerant}</b>، صاحب بطاقة التعريف الوطنية عدد <span dir="ltr"><b>{cin}</b></span>،'
    elif gerant:
        rep_clause = f'، ممثلة في شخص وكيلها <b>{gerant}</b>،'
    elif cin:
        rep_clause = f'، صاحب(ة) بطاقة التعريف الوطنية عدد <span dir="ltr"><b>{cin}</b></span>،'
    else:
        rep_clause = ""
    ref_pay_clause = f' (المرجع: <span dir="ltr">{ref_pay}</span>)' if ref_pay else ""
    dos_clause = f' — الملف عدد <span dir="ltr"><b>{num_dos}</b></span>' if num_dos else ""

    # Pour RTL en QTextDocument, on place explicitement la cellule société à droite
    # et la cellule référence/date à gauche pour un alignement garanti.
    logo_cell = f'<td width="16%" valign="middle" align="right">{logo_html}</td>' if logo_html else ""
    soc_w = "54%" if logo_html else "68%"

    hdr_html = f"""
    <table width="100%" cellspacing="0" cellpadding="4" style="border-bottom:2px solid #0F6E56; margin-bottom:{sp};">
      <tr>
        <td width="30%" valign="middle" align="left" style="font-size:{f_sm}; color:#444444;">
          <div dir="rtl" align="left"><b>المرجع :</b> <span dir="ltr">{ref_att}</span></div>
          <div dir="rtl" align="left"><b>التاريخ :</b> <span dir="ltr">{date_del}</span></div>
          {f'<div dir="rtl" align="left"><b>الملف :</b> <span dir="ltr">{num_dos}</span></div>' if num_dos else ''}
        </td>
        <td width="{soc_w}" valign="middle" align="right">
          <div dir="rtl" align="right" style="font-size:{f_soc}; font-weight:bold; color:#0F6E56;">{soc_titre}</div>
          {f'<div dir="rtl" align="right" style="font-size:{f_sm}; font-weight:bold; color:#1A1A2E; margin-top:2px;">{soc_sub}</div>' if soc_sub else ''}
          {f'<div dir="rtl" align="right" style="font-size:{f_sm}; color:#555555; margin-top:2px;">{soc_det}</div>' if soc_det else ''}
        </td>
        {logo_cell}
      </tr>
    </table>
    """

    # Colonnes explicitement ordonnées de droite à gauche (droite = رقم الشيك, gauche = المبلغ)
    rows_html = ""
    for c in cheques:
        m = float(c.get("montant") or 0)
        is_tr = (c.get("type_effet") or "cheque").strip().lower() == "traite"
        num_cell = f'<span dir="ltr">{_esc(c.get("numero_cheque", "—"))}</span>'
        if mixed:
            num_cell = f"{'كمبيالة ' if is_tr else 'شيك '}{num_cell}"
        dt_raw = (c.get("date_echeance") or c.get("date_cheque", "")) if is_tr else c.get("date_cheque", "")
        rows_html += f"""
        <tr>
          <td style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:left; font-weight:bold;"><span dir="ltr">{fmt_money_num(m)}</span>\u00a0د.ت</td>
          <td style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:center;"><span dir="ltr">{_esc(fmt_date_fr(dt_raw))}</span></td>
          <td style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:center;">{_esc(c.get('banque','—'))}</td>
          <td style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:center;">{num_cell}</td>
        </tr>
        """
    if not rows_html:
        rows_html = f'<tr><td colspan="4" style="border:1px solid #CFD8DC; padding:{cell_pad}; text-align:center; color:#777;">—</td></tr>'

    tbl_html = f"""
    <table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse; font-size:{f_tbl}; margin-top:{sp}; margin-bottom:{sp};">
      <tr style="background-color:#0F6E56; color:#FFFFFF;">
        <th width="25%" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:left; font-weight:bold;">المبلغ (د.ت)</th>
        <th width="23%" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:center; font-weight:bold;">{col_dt_ar}</th>
        <th width="26%" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:center; font-weight:bold;">البنك</th>
        <th width="26%" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:center; font-weight:bold;">{col_num_ar}</th>
      </tr>
      {rows_html}
      <tr style="background-color:#E1F5EE; color:#0F6E56;">
        <td style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:left; font-weight:bold;"><span dir="ltr">{fmt_money_num(montant)}</span>\u00a0د.ت</td>
        <td colspan="3" style="border:1px solid #0F6E56; padding:{cell_pad}; text-align:right; font-weight:bold;">المبلغ الجملي المدفوع :</td>
      </tr>
    </table>
    """

    obs_block = (
        f'<p dir="rtl" align="right" style="font-size:{f_sm}; color:#444444; margin-top:{p_margin}; margin-bottom:{p_margin};"><b>ملاحظات :</b> {obs}</p>'
        if obs else ""
    )
    pied_block = (
        f'<div dir="rtl" align="center" style="border-top:1px solid #DDD; padding-top:3px; margin-top:{p_margin}; '
        f'font-size:6.5pt; color:#777;">{pied}</div>'
        if pied else ""
    )

    sig_space = "<br/>" if compact else "<br/><br/><br/><br/>"

    return f"""
    <div dir="rtl" style="font-family:Tahoma,'Segoe UI',Arial,sans-serif; color:#1A1A2E;">
      {hdr_html}
      <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:2px; margin-bottom:{sp};">
        <tr>
          <td align="center" style="background-color:#F0F7F4; border:1px solid #0F6E56; padding:{pad_hdr};">
            <span dir="rtl" style="font-size:{f_title}; font-weight:bold; color:#0F6E56;">{doc_title}</span>
          </td>
        </tr>
      </table>

      <p dir="rtl" align="right" style="font-size:{f_body}; margin-top:{p_margin}; margin-bottom:{p_margin};">
        {nous_ar}، <b>{soc_titre}</b>{soc_rep_clause} {nashhad_ar} بأن السيد(ة) / شركة
        <b>{deb}</b>{id_clause}{rep_clause} قد قام(ت) بخلاص {chq_phrase}{dos_clause}،
        وذلك بتاريخ <span dir="ltr"><b>{date_pay}</b></span>، عن طريق <b>{mode}</b>{ref_pay_clause}.
      </p>

      {tbl_html}

      <p dir="rtl" align="right" style="font-size:{f_body}; margin-top:{p_margin}; margin-bottom:{p_margin};">
        ضُبطت هذه الشهادة على مبلغ قدره :
        <b style="color:#0F6E56;">{lettres}</b>
        (<span dir="ltr"><b>{fmt_money_num(montant)}</b></span>\u00a0د.ت).
      </p>

      <p dir="rtl" align="right" style="font-size:{f_body}; margin-top:{p_margin}; margin-bottom:{p_margin};">
        سُلمت هذه الشهادة للمعني(ة) بالأمر للإدلاء بها عند الاقتضاء.
      </p>

      {obs_block}

      <table width="100%" cellspacing="0" cellpadding="2" style="margin-top:{'4px' if compact else '24px'};">
        <tr>
          <td width="45%" valign="top" align="center" style="font-size:{f_body};">
            <div dir="rtl" align="center">
              <b>{signataire}</b>{sig_gerant_ar_html}<br/>
              <span style="font-size:{f_sm}; color:#666;">الإمضاء والختم</span>
              {sig_space}
            </div>
          </td>
          <td width="55%" valign="top" align="right" style="font-size:{f_body};">
            <div dir="rtl" align="right">
              حُرر بـ <b>{ville}</b>، في <span dir="ltr"><b>{date_del}</b></span>
            </div>
          </td>
        </tr>
      </table>
      {pied_block}
    </div>
    """


def _render_body_for_lang(data: dict, header: dict, lang: str) -> tuple[str, str, str]:
    if lang == "ar":
        return (
            _render_section_ar(data, header, compact=False),
            "rtl",
            "Tahoma, 'Segoe UI', Arial, sans-serif",
        )
    if lang == "both":
        fr_part = _render_section_fr(data, header, compact=True)
        ar_part = _render_section_ar(data, header, compact=True)
        body = f"""
        {fr_part}
        <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:6px; margin-bottom:6px;">
          <tr><td style="border-top:1px dashed #999999; font-size:1pt;">&nbsp;</td></tr>
        </table>
        {ar_part}
        """
        return (body, "ltr", "'Segoe UI', Tahoma, Arial, sans-serif")
    return (
        _render_section_fr(data, header, compact=False),
        "ltr",
        "'Segoe UI', Arial, sans-serif",
    )


def build_attestation_html(data: dict, header: dict, lang: str = "fr") -> str:
    """
    Construit le HTML complet de l'attestation.
    lang : "fr" (Français), "ar" (Arabe), "both" (Bilingue FR + AR sur 1 page A4).
    """
    body, body_dir, font_fam = _render_body_for_lang(data, header, lang)

    return f"""<!DOCTYPE html>
<html dir="{body_dir}">
<head>
  <meta charset="utf-8" />
  <style>
    body {{
      font-family: {font_fam};
      color: #1A1A2E;
      margin: 0;
      padding: 0;
    }}
  </style>
</head>
<body>
{body}
</body>
</html>"""


def build_attestations_par_cheque_html(
    base_data: dict,
    default_header: dict,
    lang: str = "fr",
    headers_by_societe: dict[int, dict] | None = None,
) -> str:
    """
    Construit un document HTML multi-pages avec 1 attestation complète par chèque.
    Chaque chèque utilise l'en-tête de sa propre société émettrice (créditeur) s'il en a une,
    ce qui gère proprement les dossiers multi-créditeurs.
    """
    cheques = list(base_data.get("cheques") or [])
    if not cheques:
        return build_attestation_html(base_data, default_header, lang=lang)

    cache: dict[int, dict] = dict(headers_by_societe or {})
    base_ref = (base_data.get("ref_attestation") or "").strip()
    pages: list[str] = []
    body_dir = "rtl" if lang == "ar" else "ltr"
    font_fam = (
        "Tahoma, 'Segoe UI', Arial, sans-serif"
        if lang == "ar"
        else ("'Segoe UI', Tahoma, Arial, sans-serif" if lang == "both" else "'Segoe UI', Arial, sans-serif")
    )

    for idx, chq in enumerate(cheques, start=1):
        sid = chq.get("societe_id")
        if sid is not None:
            sid_int = int(sid)
            if sid_int not in cache:
                cache[sid_int] = load_attestation_header(societe_id=sid_int)
            hdr = cache[sid_int]
        else:
            hdr = default_header

        one_data = dict(base_data)
        one_data["cheques"] = [chq]
        one_data["montant_paye"] = float(chq.get("montant") or 0)
        if base_ref and len(cheques) > 1:
            one_data["ref_attestation"] = f"{base_ref}-{idx}"

        sec_html, _, _ = _render_body_for_lang(one_data, hdr, lang)
        if idx > 1:
            pages.append(f'<div style="page-break-before: always;">{sec_html}</div>')
        else:
            pages.append(sec_html)

    return f"""<!DOCTYPE html>
<html dir="{body_dir}">
<head>
  <meta charset="utf-8" />
  <style>
    body {{
      font-family: {font_fam};
      color: #1A1A2E;
      margin: 0;
      padding: 0;
    }}
  </style>
</head>
<body>
{"".join(pages)}
</body>
</html>"""


# ═════════════════════════════════════════════════════════════════════════════
# RENDU / EXPORT PDF / APERÇU AVANT IMPRESSION
# ═════════════════════════════════════════════════════════════════════════════

def _configure_a4_printer(printer: QPrinter, margin_mm: float = 12.0):
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    printer.setPageOrientation(QPageLayout.Orientation.Portrait)
    printer.setPageMargins(
        QMarginsF(margin_mm, margin_mm, margin_mm, margin_mm),
        QPageLayout.Unit.Millimeter,
    )


def render_attestation_document(html: str) -> QTextDocument:
    doc = QTextDocument()
    doc.setDefaultFont(QFont("Tahoma", 10))
    doc.setHtml(html)
    return doc


def _print_doc_to_printer(doc: QTextDocument, printer: QPrinter):
    """Imprime un QTextDocument sur QPrinter sans numéro de page automatique parasite."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QAbstractTextDocumentLayout, QPainter

    page_rect = printer.pageRect(QPrinter.Unit.DevicePixel)
    doc.documentLayout().setPaintDevice(printer)
    doc.setPageSize(page_rect.size())

    painter = QPainter(printer)
    try:
        page_count = doc.pageCount()
        ctx = QAbstractTextDocumentLayout.PaintContext()
        for page_idx in range(page_count):
            if page_idx > 0:
                printer.newPage()
            painter.save()
            y_offset = page_idx * page_rect.height()
            painter.translate(0, -y_offset)
            setattr(ctx, "clip", QRectF(0, y_offset, page_rect.width(), page_rect.height()))
            doc.documentLayout().draw(painter, ctx)
            painter.restore()
    finally:
        painter.end()


def export_attestation_pdf(html: str, output_path: str):
    """Exporte l'attestation HTML en PDF vectoriel A4 via QPrinter (arabe RTL natif)."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(output_path)
    _configure_a4_printer(printer, margin_mm=10.0)

    doc = render_attestation_document(html)
    _print_doc_to_printer(doc, printer)


def print_preview_attestation(parent, html: str, title: str = "Aperçu — Attestation de paiement"):
    """Ouvre un aperçu avant impression vectoriel natif Qt."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    _configure_a4_printer(printer, margin_mm=10.0)

    dialog = QPrintPreviewDialog(printer, parent)
    dialog.setWindowTitle(title)
    dialog.resize(980, 760)

    def _paint(p: QPrinter):
        doc = render_attestation_document(html)
        _print_doc_to_printer(doc, p)

    dialog.paintRequested.connect(_paint)
    dialog.exec()

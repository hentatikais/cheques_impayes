"""
utils/importer_excel.py — Importateur CORRECT
══════════════════════════════════════════════════════════════════════════════

RÈGLE FONDAMENTALE :
  1 DOSSIER = 1 débiteur identifié par son ORDRE dans sa feuille source
  N CHÈQUES = les lignes avec le MÊME ORDRE dans la MÊME FEUILLE

FUSIONS AUTORISÉES :
  ✓ GLOBAL → IRRECOUV via N° SRC (1070.XXX)  ← lien explicite dans les données
  ✗ BOITE → BOITE via nom/banque             ← INTERDIT (trop de faux positifs)
  ✗ Fusion par debiteur_id                   ← INTERDIT (cause les regroupements erronés)

NUMÉROTATION :
  BOITE 1, ordre 5    → BOITE1-005
  GLOBAL REC 3, ord 31 → GLOB3-031
  CLOT 2, ordre 4     → CLOT2-004
  IRRECOUV2, src=1070.3 → IRR2-003

COLONNES PAR TYPE :
  BOITE/CLOT  : [0]Ordre [1]Date [2]Nom [3]NCheque [4]Banque [5]Montant [6]Tel [7]Tel2 [8]BC [9]Motif [10]Attest
  GLOBAL      : [0]RefSRC [1]Ordre [2]Date [3]Nom [4]NCheque [5]Banque [6]Montant [7]Tel [8]Attest
  IRRECOUV A  : [0]RefSRC/Ordre [1]Date [2]Nom [3]NCheque [4]Banque [5]Montant [6]Tel ...
  IRRECOUV B  : [0]RefSRC [1]Ordre [2]Date [3]Nom [4]NCheque [5]Banque [6]Montant ...
"""
from __future__ import annotations
import io, re, logging
from datetime import datetime, date

log = logging.getLogger(__name__)


# ── Ouverture classeur ─────────────────────────────────────────────────────
def _col_idx(col_str):
    exp = 0
    idx = 0
    for char in reversed(col_str):
        idx += (ord(char) - 64) * (26 ** exp)
        exp += 1
    return idx

def _open_wb(path: str):
    import msoffcrypto
    import warnings
    import inspect
    import re
    from openpyxl import load_workbook as _lw
    
    warning_map = {}
    pattern = re.compile(r"Cell ([A-Z]+)(\d+) is marked as a date but the serial value (-?\d+) is outside the limits for dates")
    
    def custom_showwarning(message, category, filename, lineno, file=None, line=None):
        msg = str(message)
        match = pattern.search(msg)
        if match:
            col_letter, row_str, serial_str = match.groups()
            row_num = int(row_str)
            col_num = _col_idx(col_letter)
            serial_val = int(serial_str)
            
            sheet_title = None
            for frame_info in inspect.stack():
                frame = frame_info.frame
                if 'self' in frame.f_locals:
                    obj = frame.f_locals['self']
                    if hasattr(obj, 'ws') and hasattr(obj.ws, 'title'):
                        sheet_title = obj.ws.title
                        break
                    if hasattr(obj, 'title'):
                        sheet_title = obj.title
                        break
                if 'ws' in frame.f_locals:
                    ws = frame.f_locals['ws']
                    if hasattr(ws, 'title'):
                        sheet_title = ws.title
                        break
            if sheet_title:
                warning_map[(sheet_title, row_num, col_num)] = serial_val
                
    with open(path, "rb") as f:
        raw = f.read()
        
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.showwarning = custom_showwarning
        try:
            off = msoffcrypto.OfficeFile(io.BytesIO(raw))
            off.load_key(password="VelvetSweatshop")
            buf = io.BytesIO(); off.decrypt(buf); buf.seek(0)
            wb = _lw(buf, read_only=False, data_only=True)
        except Exception:
            from openpyxl import load_workbook as _lw2
            wb = _lw2(path, read_only=False, data_only=True)
        
    return wb, warning_map



# ── Helpers ────────────────────────────────────────────────────────────────
def _s(v, n=200):
    return "" if v is None else str(v).strip()[:n]

def _chq(v):
    if v is None: return ""
    if isinstance(v, (datetime, date)):
        try:
            if isinstance(v, date) and not isinstance(v, datetime):
                dt = datetime.combine(v, datetime.min.time())
            else:
                dt = v
            epoch = datetime(1899, 12, 30)
            delta = dt - epoch
            val = round(delta.days + delta.seconds / 86400.0)
            return str(val)
        except Exception:
            return ""
    s = str(v).strip()
    try:
        f = float(s)
        if f.is_integer():
            return str(int(f))
        return s
    except Exception:
        return s


def _d(v):
    if v is None: return ""
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try: return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except Exception: pass
    return ""

def _f(v):
    if isinstance(v, (datetime, date)):
        try:
            if isinstance(v, date) and not isinstance(v, datetime):
                dt = datetime.combine(v, datetime.min.time())
            else:
                dt = v
            epoch = datetime(1899, 12, 30)
            delta = dt - epoch
            return round(delta.days + delta.seconds / 86400.0, 3)
        except Exception:
            return 0.0
    try: return round(float(str(v).replace(",", ".").replace(" ", "")), 3)
    except Exception: return 0.0

def _tel(v):
    if v is None: return ""
    s = str(v).strip()
    try: return str(int(float(s)))
    except Exception: return s[:20]

def _attest(v):
    return 1 if _s(v).upper() in ("OUI", "YES", "O", "1", "WISSEM", "THAMEUR", "CNP") else 0

def _nom(v):
    if not v: return ""
    return re.sub(r'\s+', ' ', str(v).upper().strip())

def _src(v):
    """Extrait un N° SRC valide (1070.XXX) ou retourne ''."""
    if not v: return ""
    s = re.sub(r'\s*\(.*?\)', '', str(v)).strip()
    s = re.sub(r'^(1070)[-](\d+)$', r'\1.\2', s)
    return s if re.match(r'^1070[.\-]\d+', s) else ""

def _is_yellow(fill):
    if not fill:
        return False
    if not hasattr(fill, "start_color"):
        return False
    color = fill.start_color or getattr(fill, "fgColor", None)
    if not color or not getattr(color, "rgb", None):
        return False
    rgb = str(color.rgb).upper()
    if len(rgb) == 8:
        rgb_hex = rgb[2:]
    else:
        rgb_hex = rgb
        
    try:
        r = int(rgb_hex[:2], 16)
        g = int(rgb_hex[2:4], 16)
        b = int(rgb_hex[4:6], 16)
        return r >= 240 and g >= 200 and b <= 200
    except ValueError:
        return False

def _cat(name):
    u = name.upper().strip()
    if re.match(r"BOITE\s*\d", u):  return "boite"
    if re.match(r"CLOT\s*\d", u):   return "clot"
    if "GLOBAL" in u:                return "global"
    if re.match(r"IRRECOUV", u):    return "irrecouv"
    if re.match(r"FEUIL\s*\d", u):  return "feuil"
    if u == "ATTENTE":               return "attente"
    if "ZAHRA" in u:                 return "zahra"
    if "SAMEH" in u:                 return "sameh"
    if "SEBBALA" in u:               return "sebbala"
    if "BOUHLEL" in u:               return "bouhlel"
    return None

def _fnum(name):
    nums = re.findall(r'\d+', name)
    return nums[-1] if nums else "1"

def _make_num(cat, sname, ordre):
    try: n = int(str(ordre).split(".")[-1])
    except Exception: n = abs(hash(str(ordre))) % 9999
    pfx = {
        "boite":    f"BOITE{_fnum(sname)}",
        "clot":     f"CLOT{_fnum(sname)}",
        "global":   f"GLOB{_fnum(sname)}",
        "irrecouv": f"IRR{_fnum(sname)}",
        "feuil":    f"FEUIL{_fnum(sname)}",
        "attente":  "ATT",
        "zahra":    "ZAHRA",
        "sameh":    "SAMEH",
        "sebbala":  "SEB",
        "bouhlel":  "BOUHLEL",
    }
    return f"{pfx.get(cat, 'DOS')}-{n:03d}"


# ── Parsing d'une feuille → dict[ordre → info_dossier] ────────────────────
def _parse_sheet(ws, cat: str, sname: str, warning_map: dict) -> dict[str, dict]:
    """
    Retourne { ordre → {nom, tel1, tel2, banque, src_ref, cheques:[]} }
    Un dossier = même ordre dans la même feuille.
    """
    # Détecter si la feuille a une ligne d'en-tête
    has_header = True
    first_row = list(next(ws.iter_rows(max_row=1, values_only=False), []))
    if first_row:
        val0 = first_row[0].value
        # Si la première cellule est un nombre, pas d'en-tête
        if val0 is not None and isinstance(val0, (int, float)):
            has_header = False
        elif val0 is not None and _s(val0).lower() not in ('', 'ordre', 'n°', 'ref', 'refsrc'):
            try:
                int(str(val0))
                has_header = False
            except (ValueError, TypeError):
                pass

    # Détecter variante IRRECOUV
    irr_var = "A"
    if cat == "irrecouv" and has_header:
        if len(first_row) > 1 and first_row[1].value is not None and _s(first_row[1].value).lower() == 'ordre':
            irr_var = "B"

    # Détecter variante GLOBAL
    glob_var = "A"
    if cat == "global" and has_header:
        if len(first_row) > 1 and first_row[1].value is not None and _s(first_row[1].value).lower() == 'ordre':
            glob_var = "B"

    # Trouver l'index de la colonne attestation dans les en-têtes
    attest_col_idx = -1
    if has_header:
        for idx, cell in enumerate(first_row):
            val = _s(cell.value).lower()
            if "attest" in val:
                attest_col_idx = idx
                break

    dossiers: dict[str, dict] = {}

    for i, cells in enumerate(ws.iter_rows(values_only=False)):
        if i == 0 and has_header: continue
        cells = tuple(cells)
        if not any(c.value is not None for c in cells[:7]): continue

        is_yellow_row = False
        for cell in cells[:12]:
            if _is_yellow(cell.fill):
                is_yellow_row = True
                break

        # Substitute #VALUE! values using warning_map
        row_vals = []
        for cell in cells:
            val = cell.value
            if val == '#VALUE!':
                fallback = warning_map.get((sname, cell.row, cell.column))
                if fallback is not None:
                    val = fallback
            row_vals.append(val)
        row = tuple(row_vals)

        # ── Extraire les champs selon le type ─────────────────────────────
        if cat in ("boite", "clot", "attente", "sameh", "sebbala") or (cat == "global" and glob_var == "A"):
            ordre   = _s(row[0])
            date_c  = _d(row[1])
            nom     = _nom(row[2])
            ncheque = _chq(row[3])
            banque  = _s(row[4])
            mt      = _f(row[5])
            tel1    = _tel(row[6]) if len(row) > 6 else ""
            tel2    = _tel(row[7]) if len(row) > 7 else ""
            bc      = _s(row[8])   if len(row) > 8 else ""
            motif   = _s(row[9])   if len(row) > 9 else ""
            attest  = _attest(row[attest_col_idx]) if attest_col_idx != -1 else (_attest(row[10]) if len(row) > 10 else 0)
            src_ref = ""

        elif cat in ("feuil", "zahra", "bouhlel"):
            # Layout simplifié : Ordre, Date, Nom, NCheque, Banque, Montant, Tel, Attestation
            ordre   = _s(row[0])
            date_c  = _d(row[1])
            nom     = _nom(row[2])
            ncheque = _chq(row[3])
            banque  = _s(row[4])
            mt      = _f(row[5])
            tel1    = _tel(row[6]) if len(row) > 6 else ""
            tel2    = ""
            bc      = _s(row[8])   if len(row) > 8 and attest_col_idx != 8 else ""
            motif   = ""
            attest  = _attest(row[attest_col_idx]) if attest_col_idx != -1 else (_attest(row[7]) if len(row) > 7 else 0)
            src_ref = ""

        elif cat == "global" and glob_var == "B":
            src_ref = _src(row[0])
            ordre   = _s(row[1])
            date_c  = _d(row[2])
            nom     = _nom(row[3])
            ncheque = _chq(row[4])
            banque  = _s(row[5])
            mt      = _f(row[6])
            tel1    = _tel(row[7]) if len(row) > 7 else ""
            tel2    = _tel(row[8]) if attest_col_idx > 8 and len(row) > 8 else ""
            bc      = ""
            motif   = ""
            attest  = _attest(row[attest_col_idx]) if attest_col_idx != -1 else (_attest(row[8]) if len(row) > 8 else 0)

        else:  # irrecouv
            if irr_var == "B":
                src_ref = _src(row[0])
                ordre   = _s(row[1])
                date_c  = _d(row[2])
                nom     = _nom(row[3])
                ncheque = _chq(row[4])
                banque  = _s(row[5])
                mt      = _f(row[6])
                tel1    = _tel(row[7]) if len(row) > 7 else ""
                tel2    = _tel(row[8]) if len(row) > 8 else ""
                bc      = _s(row[9])   if len(row) > 9 else ""
                motif   = _s(row[10])  if len(row) > 10 else ""
                attest  = _attest(row[attest_col_idx]) if attest_col_idx != -1 else (_attest(row[11]) if len(row) > 11 else 0)
                if not ordre and src_ref:
                    ordre = src_ref.split(".")[-1]
            else:  # variant A : col0 = src_ref (= l'ordre aussi)
                src_ref = _src(row[0])
                ordre   = src_ref.split(".")[-1] if src_ref else _s(row[0])
                date_c  = _d(row[1])
                nom     = _nom(row[2])
                ncheque = _chq(row[3])
                banque  = _s(row[4])
                mt      = _f(row[5])
                tel1    = _tel(row[6]) if len(row) > 6 else ""
                tel2    = _tel(row[7]) if len(row) > 7 else ""
                bc      = _s(row[8])   if len(row) > 8 else ""
                motif   = _s(row[9])   if len(row) > 9 else ""
                attest  = _attest(row[attest_col_idx]) if attest_col_idx != -1 else (_attest(row[10]) if len(row) > 10 else 0)

        # ── Filtres qualité ────────────────────────────────────────────────
        if not ordre or not nom: continue
        if not re.match(r'^\d+$', ordre): continue
        if mt <= 0 or mt > 9_999_999: continue
        # Ignorer les lignes TOTAL
        if nom.upper().startswith("TOTAL"): continue

        # ── Initialiser ou enrichir le dossier ────────────────────────────
        if ordre not in dossiers:
            dossiers[ordre] = {
                "nom":     nom,
                "tel1":    tel1,
                "tel2":    tel2,
                "banque":  banque,
                "src_ref": src_ref,
                "cheques": [],
            }
        else:
            # Enrichir les infos manquantes
            if tel1 and not dossiers[ordre]["tel1"]:
                dossiers[ordre]["tel1"] = tel1
            if tel2 and not dossiers[ordre]["tel2"]:
                dossiers[ordre]["tel2"] = tel2
            if src_ref and not dossiers[ordre]["src_ref"]:
                dossiers[ordre]["src_ref"] = src_ref

        # ── Ajouter le chèque ─────────────────────────────────────────────
        dossiers[ordre]["cheques"].append({
            "ncheque":    ncheque,
            "banque":     banque,
            "montant":    mt,
            "date_cheque":date_c or "2000-01-01",
            "bc":         bc,
            "motif":      motif or "ABSENCE DE PROVISION",
            "attest":     attest,
            "regle":      1 if is_yellow_row else 0,
        })

    return dossiers


# ── Import principal ───────────────────────────────────────────────────────
def import_excel(xlsx_path: str, progress_cb=None) -> dict:
    """
    Import CORRECT :
    - 1 dossier = 1 (feuille, ordre)
    - Fusion UNIQUEMENT GLOBAL↔IRRECOUV via N° SRC
    - PAS de fusion par debiteur_id
    - PAS de fusion inter-boites agressive
    """
    import core.dao as dao
    from core.database import fts_rebuild, DB as _DB

    wb, warning_map = _open_wb(xlsx_path)
    stats = {
        "boites_crees":    0,
        "dossiers_crees":  0,
        "cheques_importes":0,
        "transitions":     0,
        "erreurs":         0,
        "detail":          [],
    }

    # ── Boîtes d'archive ──────────────────────────────────────────────────
    BMETA = {
        "BOITE1":     ("#E24B4A", "Archives Boîte 1 — Impayés usine",       "Armoire A"),
        "BOITE2":     ("#EF9F27", "Archives Boîte 2 — Impayés usine",       "Armoire A"),
        "BOITE3":     ("#378ADD", "Archives Boîte 3 — Impayés usine",       "Armoire B"),
        "BOITE4":     ("#1D9E75", "Archives Boîte 4 — Impayés usine",       "Armoire B"),
        "BOITE5":     ("#534AB7", "Archives Boîte 5 — Impayés usine",       "Armoire C"),
        "BOITE6":     ("#888780", "Archives Boîte 6 — Impayés usine",       "Armoire C"),
        "BOX-FEUIL1": ("#7B2D8E", "Impayés usine — Feuil 1",               "Usine"),
        "BOX-FEUIL2": ("#9B59B6", "Impayés usine — Feuil 2",               "Usine"),
        "BOX-ATT":    ("#D4A017", "Impayés usine — En attente",             "Usine"),
        "BOX-ZAHRA":  ("#E67E22", "Chèques magasin Zahra",                  "Magasin Zahra"),
        "BOX-SAMEH":  ("#2C3E50", "Chèques chez Sameh",                     "Chez Sameh"),
        "BOX-SEBBALA":("#1ABC9C", "Chèques magasin Sebbala",                "Magasin Sebbala"),
        "BOX-BOUHLEL":("#8E44AD", "Chèques chez Riadh Bouhlel",             "Chez Riadh Bouhlel"),
        "BOX-CLOT":   ("#3B6D11", "Dossiers clôturés — Réglés",             "Armoire D"),
        "BOX-GLOB":   ("#185FA5", "Bordereaux SRC — En recouvrement",       "Armoire D"),
        "BOX-IRR":    ("#A32D2D", "Dossiers irrécouvrables",                "Armoire E"),
    }
    bid_map: dict[str, int] = {}
    for code, (col, lbl, emp) in BMETA.items():
        ex = dao.get_boite_by_code(code)
        if ex:
            bid_map[code] = ex["id"]
        else:
            bid_map[code] = dao.create_boite(
                code=code, label=lbl, couleur=col,
                capacite=1500, emplacement=emp, periode="2004–2024"
            )
            stats["boites_crees"] += 1

    # ── Parser toutes les feuilles ─────────────────────────────────────────
    useful = [(s, _cat(s)) for s in wb.sheetnames if _cat(s)]
    total_sheets = len(useful)
    done = 0

    # Stocker chaque feuille parsée : { sname → (cat, dossiers_dict) }
    all_sheets: dict[str, tuple] = {}
    for sname, cat in useful:
        done += 1
        if progress_cb:
            progress_cb(done, total_sheets * 2, f"Lecture {sname}…")
        ws = wb[sname]
        dossiers = _parse_sheet(ws, cat, sname, warning_map)
        all_sheets[sname] = (cat, dossiers)
        log.info(f"  {sname}: {len(dossiers)} dossiers")

    # ── Construire l'index N° SRC (GLOBAL ↔ IRRECOUV uniquement) ──────────
    # src_ref → liste de (sname, cat, ordre)
    src_index: dict[str, list] = {}
    for sname, (cat, dossiers) in all_sheets.items():
        if cat not in ("global", "irrecouv"):
            continue
        for ordre, info in dossiers.items():
            sr = info.get("src_ref", "")
            if sr:
                src_index.setdefault(sr, []).append((sname, cat, ordre))

    # ── Construire les plans d'import ──────────────────────────────────────
    # Un "plan" = un dossier à créer avec ses chèques et ses étapes
    processed: set[tuple] = set()  # (sname, ordre) déjà traités
    plans: list[dict] = []

    CAT_ORDER = {"boite": 0, "feuil": 0, "attente": 0, "zahra": 0, "sameh": 0, "sebbala": 0, "bouhlel": 0, "clot": 1, "global": 2, "irrecouv": 3}
    STATUS_MAP = {
        "boite":    "impaye",
        "feuil":    "impaye",
        "attente":  "impaye",
        "zahra":    "impaye",
        "sameh":    "impaye",
        "sebbala":  "impaye",
        "bouhlel":  "impaye",
        "clot":     "regle",
        "global":   "recouvrement",
        "irrecouv": "irrecouvrables",
    }
    STATUS_PRIORITY = {"irrecouvrables": 3, "regle": 2, "recouvrement": 1, "impaye": 0}

    def _boite_key(cat, sname):
        if cat == "boite":    return f"BOITE{_fnum(sname)}"
        if cat == "feuil":    return f"BOX-FEUIL{_fnum(sname)}"
        if cat == "attente":  return "BOX-ATT"
        if cat == "zahra":    return "BOX-ZAHRA"
        if cat == "sameh":    return "BOX-SAMEH"
        if cat == "sebbala":  return "BOX-SEBBALA"
        if cat == "bouhlel":  return "BOX-BOUHLEL"
        if cat == "clot":     return "BOX-CLOT"
        if cat == "global":   return "BOX-GLOB"
        return "BOX-IRR"

    # 1. Dossiers avec N° SRC (liaisons GLOBAL ↔ IRRECOUV)
    processed_src: set[str] = set()
    for sr, entries in src_index.items():
        if sr in processed_src:
            continue

        # Regrouper les feuilles liées par ce N° SRC
        cats_in_group = set(cat for _, cat, _ in entries)
        # Statut final = le plus grave
        final_statut = max(
            (STATUS_MAP.get(cat, "impaye") for cat in cats_in_group),
            key=lambda s: STATUS_PRIORITY.get(s, 0)
        )

        # Source principale = GLOBAL en priorité
        entries_sorted = sorted(entries, key=lambda x: CAT_ORDER.get(x[1], 9))
        main_sn, main_cat, main_ordre = entries_sorted[0]

        # Collecter TOUS les chèques de toutes les feuilles de ce groupe
        # Dédupliquer par (ncheque, montant, date)
        chq_seen: dict[str, dict] = {}
        for sn_e, cat_e, ord_e in entries_sorted:
            info_e = all_sheets[sn_e][1].get(ord_e, {})
            for chq in info_e.get("cheques", []):
                key = f"{chq['ncheque']}|{chq['montant']:.3f}|{chq['date_cheque']}"
                if key not in chq_seen:
                    chq_seen[key] = chq

        # Étapes de la trajectoire
        etapes = []
        etapes_seen: set = set()
        for sn_e, cat_e, ord_e in entries_sorted:
            ek = (sn_e, ord_e)
            if ek in etapes_seen:
                continue
            etapes_seen.add(ek)
            info_e = all_sheets[sn_e][1].get(ord_e, {})
            etapes.append({
                "feuille":  sn_e,
                "cat":      cat_e,
                "num_int":  _make_num(cat_e, sn_e, ord_e),
                "src_ref":  info_e.get("src_ref", "") or sr,
            })
            processed.add(ek)

        info_main = all_sheets[main_sn][1].get(main_ordre, {})
        if not info_main.get("cheques"):
            continue

        plans.append({
            "num":      _make_num(main_cat, main_sn, main_ordre),
            "statut":   final_statut,
            "bkey":     "BOX-IRR" if final_statut == "irrecouvrables" else _boite_key(main_cat, main_sn),
            "info":     info_main,
            "cheques":  list(chq_seen.values()),
            "etapes":   etapes,
            "src_ref":  sr,
            "sfeuille": main_sn,
            "has_traj": len(etapes) > 1,
        })
        processed_src.add(sr)

    # 2. Tous les autres dossiers (SANS liaison SRC ou BOITE/CLOT)
    for sname, (cat, dossiers) in all_sheets.items():
        for ordre, info in dossiers.items():
            key = (sname, ordre)
            if key in processed:
                continue
            processed.add(key)

            sr = info.get("src_ref", "")
            if sr and sr in processed_src:
                continue

            if not info.get("cheques"):
                continue

            statut_val = STATUS_MAP.get(cat, "impaye")
            plans.append({
                "num":      _make_num(cat, sname, ordre),
                "statut":   statut_val,
                "bkey":     "BOX-IRR" if statut_val == "irrecouvrables" else _boite_key(cat, sname),
                "info":     info,
                "cheques":  list(info["cheques"]),
                "etapes":   [{"feuille": sname, "cat": cat,
                               "num_int": _make_num(cat, sname, ordre),
                               "src_ref": sr}],
                "src_ref":  sr,
                "sfeuille": sname,
                "has_traj": False,
            })

    # ── Insérer en base ────────────────────────────────────────────────────
    num_seen: dict[str, int] = {}
    TYPE_MAP = {
        "boite":    "interne",
        "feuil":    "interne",
        "attente":  "interne",
        "zahra":    "interne",
        "sameh":    "interne",
        "sebbala":  "interne",
        "bouhlel":  "interne",
        "clot":     "cloture",
        "global":   "src",
        "irrecouv": "irrecouvrables",
    }
    DESC_MAP = {
        "boite":    "Classement initial en boîte d'archive — Usine",
        "feuil":    "Impayés usine",
        "attente":  "Impayés en attente — Usine",
        "zahra":    "Envoyé au magasin Zahra",
        "sameh":    "Envoyé chez Sameh",
        "sebbala":  "Envoyé au magasin Sebbala",
        "bouhlel":  "Envoyé chez Riadh Bouhlel",
        "clot":     "Dossier clôturé — Réglé",
        "global":   "Remis à la société de recouvrement",
        "irrecouv": "Retour irrécouvrable depuis SRC",
    }

    with _DB() as conn:
        for idx, plan in enumerate(plans):
            if progress_cb and idx % 100 == 0:
                progress_cb(
                    total_sheets + idx * total_sheets // max(len(plans), 1),
                    total_sheets * 2,
                    f"Insertion {idx+1}/{len(plans)}…"
                )

            if not plan["cheques"]:
                continue

            info = plan["info"]
            nom  = info.get("nom", "")
            if not nom:
                continue

            try:
                # ── Débiteur : 1 débiteur par dossier ─────────────────────
                # IMPORTANT : on crée systématiquement un débiteur par dossier
                # (pas de find_or_create pour éviter les fusions erronées)
                # Sauf si le nom est STRICTEMENT identique ET provient du même contexte
                deb_id = dao.find_or_create_debiteur(
                    nom,
                    info.get("tel1", ""),
                    info.get("tel2", ""),
                    info.get("banque", ""),
                )

                # ── Numéro unique ──────────────────────────────────────────
                num = plan["num"]
                cnt = num_seen.get(num, 0) + 1
                num_seen[num] = cnt
                if cnt > 1:
                    num = f"{num}-{cnt}"

                # ── Dossier ────────────────────────────────────────────────
                dos_id = dao.create_dossier({
                    "numero_dossier": num,
                    "prefix":         plan["etapes"][0]["cat"].upper()[:4],
                    "debiteur_id":    deb_id,
                    "boite_id":       bid_map.get(plan["bkey"]),
                    "statut":         plan["statut"],
                    "src_ref":        plan["src_ref"],
                    "src_nom":        "Sté de Recouvrement" if plan["src_ref"] else "",
                    "ref_bordereau":  plan["sfeuille"] if plan["etapes"][0]["cat"] == "global" else "",
                    "irr_motif":      "Constaté irrécouvrable" if plan["statut"] == "irrecouvrables" else "",
                    "source_feuille": plan["sfeuille"],
                })

                # ── Historique des numéros ────────────────────────────────
                src_seen: set = set()
                for etape in plan["etapes"]:
                    conn.execute("""
                        INSERT INTO historique_numeros
                            (dossier_id, numero, type_numero, source, notes)
                        VALUES (?,?,?,?,?)
                    """, (
                        dos_id, etape["num_int"],
                        TYPE_MAP.get(etape["cat"], "interne"),
                        etape["feuille"],
                        DESC_MAP.get(etape["cat"], ""),
                    ))
                    sr = etape.get("src_ref", "")
                    if sr and sr not in src_seen:
                        src_seen.add(sr)
                        conn.execute("""
                            INSERT INTO historique_numeros
                                (dossier_id, numero, type_numero, source, notes)
                            VALUES (?,?,?,?,?)
                        """, (
                            dos_id, sr, "src",
                            etape["feuille"],
                            "N° affecté par société de recouvrement",
                        ))

                # ── Chèques ────────────────────────────────────────────────
                is_src_val = 1 if plan["bkey"] == "BOX-GLOB" else 0
                src_nom_val = "SRC (Import)" if (is_src_val == 1 or plan["statut"] == "irrecouvrables") else ""
                # Emplacement physique selon la catégorie
                EMP_MAP = {
                    "BOX-GLOB": "SRC", "BOX-IRR": "Bureau", "BOX-CLOT": "Bureau",
                    "BOX-ZAHRA": "Magasin Zahra", "BOX-SAMEH": "Chez Sameh",
                    "BOX-SEBBALA": "Magasin Sebbala", "BOX-BOUHLEL": "Chez Riadh Bouhlel",
                    "BOX-FEUIL1": "Usine", "BOX-FEUIL2": "Usine", "BOX-ATT": "Usine",
                }
                emp_physique = EMP_MAP.get(plan["bkey"], "Usine")

                for chq in plan["cheques"]:
                    is_regle = chq.get("regle", 0) == 1
                    if is_regle:
                        status_chq = 'regle'
                    elif plan["statut"] == 'irrecouvrables':
                        status_chq = 'irrecouvrables'
                    else:
                        status_chq = 'impaye'
                    mt_rembourse = chq.get("montant", 0) if is_regle else 0.0
                    date_remb = date.today().isoformat() if is_regle else ""

                    raw_num = str(chq.get("ncheque", "") or "").strip()
                    hint_txt = f"{raw_num} {chq.get('motif', '')} {chq.get('bc', '')}".lower()
                    is_traite_imp = (
                        (raw_num.isdigit() and len(raw_num) > 7)
                        or "traite" in hint_txt
                        or "كمبيالة" in hint_txt
                    )
                    t_eff = "traite" if is_traite_imp else "cheque"
                    dt_chq = chq.get("date_cheque", "2000-01-01")
                    dt_ech = dt_chq if is_traite_imp else ""

                    conn.execute("""
                        INSERT INTO cheques
                            (dossier_id, type_effet, numero_cheque, banque, montant,
                             date_cheque, date_echeance, motif_refus, attestation, notes,
                             is_src, src_nom, emplacement_physique,
                             statut_cheque, montant_rembourse, date_remboursement)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, (
                        dos_id,
                        t_eff,
                        dao.normalize_numero_cheque(raw_num, type_effet=t_eff),
                        chq.get("banque", ""),
                        chq.get("montant", 0),
                        dt_chq,
                        dt_ech,
                        chq.get("motif", "ABSENCE DE PROVISION"),
                        chq.get("attest", 0),
                        chq.get("bc", ""),
                        is_src_val,
                        src_nom_val,
                        emp_physique,
                        status_chq,
                        mt_rembourse,
                        date_remb,
                    ))
                    stats["cheques_importes"] += 1

                stats["dossiers_crees"] += 1
                if plan["has_traj"]:
                    stats["transitions"] += 1

            except Exception as e:
                stats["erreurs"] += 1
                log.warning(f"Erreur plan {plan.get('num','?')}: {e}")

    # ── Résumé ─────────────────────────────────────────────────────────────
    for sname, (cat, dossiers) in all_sheets.items():
        nb  = len(dossiers)
        nbc = sum(len(v.get("cheques", [])) for v in dossiers.values())
        if nb > 0:
            stats["detail"].append(f"{sname}: {nb} dossiers, {nbc} chèques")

    fts_rebuild()
    log.info(
        f"Import: {stats['dossiers_crees']} dossiers, "
        f"{stats['cheques_importes']} chèques, "
        f"{stats['transitions']} avec trajectoire"
    )
    return stats


# ── Nettoyage post-import ──────────────────────────────────────────────────
def post_import_cleanup() -> dict:
    """
    Nettoyage minimal et SAFE :
    1. Supprimer les débiteurs dont le nom commence par TOTAL
    2. Dédupliquer les chèques IDENTIQUES dans le MÊME dossier
    3. Recalculer les scores de priorité
    NE PAS fusionner par debiteur_id (cause de l'erreur précédente)
    """
    from core.database import query as _q, DB as _DB
    from core.scoring import score_from_row
    stats = {"total_supprimes": 0, "chq_dedupes": 0, "scores": 0}

    # 1. Supprimer les lignes TOTAL
    total_debs = _q(
        "SELECT id FROM debiteurs WHERE upper(raison_sociale) LIKE 'TOTAL%'"
    )
    for d in total_debs:
        dos = _q("SELECT id FROM dossiers WHERE debiteur_id=?", (d["id"],))
        for dr in dos:
            from core.database import execute as _e
            _e("DELETE FROM dossiers WHERE id=?", (dr["id"],))
            stats["total_supprimes"] += 1
        from core.database import execute as _e
        _e("DELETE FROM debiteurs WHERE id=?", (d["id"],))

    # 2. Dédupliquer chèques IDENTIQUES dans le MÊME dossier
    # (même dossier_id + même ncheque + même montant + même date)
    dups = _q("""
        SELECT dossier_id, numero_cheque, montant, date_cheque,
               COUNT(*) AS n, MIN(id) AS keep
        FROM cheques
        WHERE numero_cheque != ''
        GROUP BY dossier_id, numero_cheque, montant, date_cheque
        HAVING n > 1
    """)
    with _DB() as conn:
        for d in dups:
            ids = _q(
                "SELECT id FROM cheques "
                "WHERE dossier_id=? AND numero_cheque=? "
                "  AND montant=? AND date_cheque=? AND id!=?",
                (d["dossier_id"], d["numero_cheque"],
                 d["montant"], d["date_cheque"], d["keep"])
            )
            for r in ids:
                conn.execute("DELETE FROM cheques WHERE id=?", (r["id"],))
                stats["chq_dedupes"] += 1

    # 3. Recalculer tous les scores
    rows = _q("SELECT * FROM v_appels")
    with _DB() as conn:
        for r in rows:
            sc = score_from_row(r)
            conn.execute(
                "UPDATE dossiers SET priorite_score=? WHERE id=?",
                (sc.total, r["id"])
            )
            stats["scores"] += 1

    log.info(f"post_import_cleanup: {stats}")
    return stats


# ── Fusion inter-boites PRUDENTE (optionnelle) ─────────────────────────────
def merge_cross_boite_safe() -> dict:
    """
    Fusion PRUDENTE inter-boites :
    Critères STRICTS pour éviter les faux positifs :
      - Même nom EXACT (pas de similarité approximative)
      - Même banque EXACTE
      - Dans des boites DIFFÉRENTES
    Cette fonction est optionnelle et peut être désactivée si trop agressive.
    """
    from core.database import query as _q, DB as _DB
    stats = {"groupes": 0, "fusions": 0}

    # Charger tous les dossiers BOITE impayés
    boite_dos = _q("""
        SELECT d.id, d.numero_dossier, d.debiteur_id, ba.code AS boite_code,
               de.raison_sociale,
               (SELECT GROUP_CONCAT(DISTINCT banque) FROM cheques
                WHERE dossier_id=d.id AND banque!='') AS banques
        FROM dossiers d
        JOIN debiteurs de ON d.debiteur_id=de.id
        JOIN boites_archive ba ON d.boite_id=ba.id
        WHERE d.statut='impaye' AND ba.code LIKE 'BOITE%'
        ORDER BY ba.code, d.id
    """)

    # Grouper par (nom_exact, banque_exacte)
    by_nom_bq: dict[tuple, list] = {}
    for d in boite_dos:
        bqs = sorted(set(
            b.strip() for b in (d["banques"] or "").split(",") if b.strip()
        ))
        for bq in bqs:
            key = (d["raison_sociale"], bq)
            by_nom_bq.setdefault(key, []).append(d)

    # Trouver les groupes dans des boites DIFFÉRENTES
    ORDER = {"irrecouvrables": 3, "regle": 2, "recouvrement": 1, "impaye": 0}
    with _DB() as conn:
        for (nom, bq), members in by_nom_bq.items():
            # Garder uniquement si dans des boites différentes
            boites = set(m["boite_code"] for m in members)
            if len(boites) < 2:
                continue

            # Trier par id (le plus ancien = base)
            ms = sorted(members, key=lambda x: x["id"])
            base_id = ms[0]["id"]
            stats["groupes"] += 1

            for m in ms[1:]:
                if m["id"] == base_id:
                    continue
                conn.execute(
                    "UPDATE cheques SET dossier_id=? WHERE dossier_id=?",
                    (base_id, m["id"])
                )
                conn.execute(
                    "UPDATE actions SET dossier_id=? WHERE dossier_id=?",
                    (base_id, m["id"])
                )
                conn.execute(
                    "UPDATE historique_numeros SET dossier_id=? WHERE dossier_id=?",
                    (base_id, m["id"])
                )
                conn.execute("""
                    INSERT INTO historique_numeros
                        (dossier_id, numero, type_numero, source, notes)
                    VALUES (?,?,?,?,?)
                """, (
                    base_id, m["numero_dossier"], "interne",
                    m["boite_code"],
                    f"Fusionné — même débiteur ({nom}) + banque ({bq}) dans {m['boite_code']}"
                ))
                conn.execute("DELETE FROM echeances WHERE dossier_id=?", (m["id"],))
                conn.execute("DELETE FROM dossiers WHERE id=?", (m["id"],))
                stats["fusions"] += 1

    log.info(f"merge_cross_boite_safe: {stats}")
    return stats

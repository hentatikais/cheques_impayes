"""
reports/pdf_generator.py — Générateur de rapports PDF avec ReportLab
"""
from __future__ import annotations
from datetime import date, datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether, Flowable
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

import core.dao as dao

# ── Palette couleurs ────────────────────────────────────────────────────────
GREEN   = colors.HexColor("#0F6E56")
GREEN_L = colors.HexColor("#E1F5EE")
RED     = colors.HexColor("#A32D2D")
RED_L   = colors.HexColor("#FCEBEB")
AMBER   = colors.HexColor("#854F0B")
AMBER_L = colors.HexColor("#FAEEDA")
BLUE    = colors.HexColor("#185FA5")
GRAY    = colors.HexColor("#5F5E5A")
GRAY_L  = colors.HexColor("#F1EFE8")
DARK    = colors.HexColor("#1A1A2E")
WHITE   = colors.white

STATUT_LABEL = {
    "impaye": "Impayé", "relance1": "1ère relance", "mdm": "MDM",
    "recouvrement": "SRC", "judiciaire": "Judiciaire",
    "amiable": "Amiable", "regle": "Réglé", "irrecouvrables": "Irrécouvrable",
}
STATUT_COLOR = {
    "impaye": RED, "relance1": AMBER, "mdm": AMBER,
    "recouvrement": colors.HexColor("#534AB7"), "judiciaire": BLUE,
    "amiable": GREEN, "regle": GREEN, "irrecouvrables": GRAY,
}


def fmt_money(val) -> str:
    try:
        return f"{float(val):,.3f} DT".replace(",", " ")
    except Exception:
        return str(val) if val else "—"


def fmt_dt(val) -> str:
    if val is None:
        return "—"
    if hasattr(val, "strftime"):
        return val.strftime("%d/%m/%Y")
    return str(val)[:10]


def _base_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("TitleMain",  fontName="Helvetica-Bold",
               fontSize=16, textColor=DARK,    spaceAfter=4))
    styles.add(ParagraphStyle("SubTitle",   fontName="Helvetica",
               fontSize=11, textColor=GRAY,    spaceAfter=12))
    styles.add(ParagraphStyle("SectionHdr", fontName="Helvetica-Bold",
               fontSize=10, textColor=GREEN,   spaceBefore=10, spaceAfter=6,
               borderPad=4))
    styles.add(ParagraphStyle("Body",       fontName="Helvetica",
               fontSize=9,  textColor=DARK,    leading=14))
    styles.add(ParagraphStyle("BodyRight",  fontName="Helvetica",
               fontSize=9,  textColor=DARK,    alignment=TA_RIGHT))
    styles.add(ParagraphStyle("Small",      fontName="Helvetica",
               fontSize=8,  textColor=GRAY))
    styles.add(ParagraphStyle("Bold",       fontName="Helvetica-Bold",
               fontSize=9,  textColor=DARK))
    styles.add(ParagraphStyle("TotalLine",  fontName="Helvetica-Bold",
               fontSize=10, textColor=GREEN))
    styles.add(ParagraphStyle("Legal",      fontName="Helvetica-Oblique",
               fontSize=8,  textColor=GRAY,    leading=12, spaceBefore=8))
    return styles


def _header_table(societe: str, mf: str) -> Table:
    """En-tête avec logo texte + infos société."""
    logo_cell = Paragraph(
        "<font color='#0F6E56'><b>✓ Gestion Chèques Impayés</b></font>",
        ParagraphStyle("Logo", fontName="Helvetica-Bold", fontSize=14,
                       textColor=GREEN)
    )
    info_cell = Paragraph(
        f"<b>{societe}</b><br/>MF : {mf}<br/>"
        f"Date : {date.today().strftime('%d/%m/%Y')}",
        ParagraphStyle("InfoR", fontName="Helvetica", fontSize=9,
                       textColor=GRAY, alignment=TA_RIGHT)
    )
    t = Table([[logo_cell, info_cell]], colWidths=[10*cm, 9*cm])
    t.setStyle(TableStyle([
        ("VALIGN",       (0,0), (-1,-1), "MIDDLE"),
        ("LINEBELOW",    (0,0), (-1,-1), 1.5, GREEN),
        ("BOTTOMPADDING",(0,0), (-1,-1), 8),
    ]))
    return t


def _table_style_default(header_bg=GREEN) -> TableStyle:
    return TableStyle([
        ("BACKGROUND",   (0,0), (-1,0), header_bg),
        ("TEXTCOLOR",    (0,0), (-1,0), WHITE),
        ("FONTNAME",     (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE",     (0,0), (-1,0), 8),
        ("FONTNAME",     (0,1), (-1,-1), "Helvetica"),
        ("FONTSIZE",     (0,1), (-1,-1), 8),
        ("ROWBACKGROUNDS",(0,1),(-1,-1), [WHITE, colors.HexColor("#F5F6FA")]),
        ("GRID",         (0,0), (-1,-1), 0.25, colors.HexColor("#DDDDDD")),
        ("VALIGN",       (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING",   (0,0), (-1,-1), 5),
        ("BOTTOMPADDING",(0,0), (-1,-1), 5),
        ("LEFTPADDING",  (0,0), (-1,-1), 6),
        ("RIGHTPADDING", (0,0), (-1,-1), 6),
    ])


# ══════════════════════════════════════════════════════════════════════════════
# RAPPORT MENSUEL
# ══════════════════════════════════════════════════════════════════════════════

def rapport_mensuel(output_path: str):
    """Rapport mensuel complet : KPIs + liste dossiers actifs."""
    styles = _base_styles()
    params = dao.get_all_params()
    societe = params.get("raison_sociale_societe", "Votre Société")
    mf      = params.get("matricule_fiscal", "")
    stats   = dao.dashboard_stats()
    dossiers = dao.list_dossiers(limit=500)

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )
    story: list[Flowable] = []

    # En-tête
    story.append(_header_table(societe, mf))
    story.append(Spacer(1, 0.4*cm))
    story.append(Paragraph(
        f"RAPPORT MENSUEL — Chèques Impayés",
        styles["TitleMain"]
    ))
    story.append(Paragraph(
        f"Édité le {date.today().strftime('%d/%m/%Y')} · "
        f"Taux BCT : {params.get('taux_interet_legal','8')} %/an",
        styles["SubTitle"]
    ))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Spacer(1, 0.3*cm))

    # ── KPI résumé ───────────────────────────────────────────────────────
    story.append(Paragraph("SYNTHÈSE GÉNÉRALE", styles["SectionHdr"]))
    kpi_data = [
        ["Indicateur", "Valeur", ""],
        ["Total dossiers",          str(stats.get("total", 0)),              ""],
        ["Encours total",           fmt_money(stats.get("encours", 0)),      ""],
        ["Dont en recouvrement",    fmt_money(stats.get("en_recouvrement",0)), ""],
        ["Montant récupéré (cumul)",fmt_money(stats.get("regle_montant",0)), ""],
        ["Irrécouvrables",          fmt_money(stats.get("irr_montant",0)),   ""],
    ]
    kpi_table = Table(kpi_data, colWidths=[8*cm, 5*cm, 5*cm])
    kpi_table.setStyle(_table_style_default(GREEN))
    story.append(kpi_table)
    story.append(Spacer(1, 0.4*cm))

    # ── Répartition par statut ───────────────────────────────────────────
    story.append(Paragraph("RÉPARTITION PAR STATUT", styles["SectionHdr"]))
    stat_data = [["Statut", "Nb dossiers"]]
    for key, label in STATUT_LABEL.items():
        stat_data.append([label, str(stats.get(key, 0))])
    stat_table = Table(stat_data, colWidths=[8*cm, 4*cm])
    stat_table.setStyle(_table_style_default(DARK))
    story.append(stat_table)
    story.append(Spacer(1, 0.4*cm))

    # ── Liste dossiers actifs ────────────────────────────────────────────
    story.append(Paragraph("DOSSIERS ACTIFS", styles["SectionHdr"]))
    col_hdrs = ["N° Dossier", "Débiteur", "Montant", "Retour", "Anc. (j)", "Statut", "Score"]
    dos_data  = [col_hdrs]
    for d in dossiers:
        if d.get("statut") in ("regle","irrecouvrables"):
            continue
        dos_data.append([
            d.get("numero_dossier",""),
            (d.get("raison_sociale","") or "")[:22],
            fmt_money(d.get("montant",0)),
            fmt_dt(d.get("date_retour")),
            str(d.get("anciennete_jours",0)),
            STATUT_LABEL.get(d.get("statut",""),""),
            str(d.get("priorite_score",0)),
        ])

    dos_table = Table(dos_data, colWidths=[2.8*cm,4.5*cm,2.8*cm,2.2*cm,1.5*cm,2.5*cm,1.5*cm])
    style = _table_style_default(GREEN)

    # Colorier la colonne statut
    for r_idx, row in enumerate(dos_data[1:], start=1):
        statut_key = next((k for k, v in STATUT_LABEL.items() if v == row[5]), "")
        bg = STATUT_COLOR.get(statut_key, GRAY)
        style.add("BACKGROUND", (5, r_idx), (5, r_idx), bg)
        style.add("TEXTCOLOR",  (5, r_idx), (5, r_idx), WHITE)

    dos_table.setStyle(style)
    story.append(dos_table)
    story.append(Spacer(1, 0.4*cm))

    # ── Mention légale ───────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Paragraph(
        "Législation applicable : Code de Commerce tunisien art. 410-412 · "
        "Code Pénal art. 411 bis · Taux BCT en vigueur. "
        "Document confidentiel à usage interne.",
        styles["Legal"]
    ))

    doc.build(story)


# ══════════════════════════════════════════════════════════════════════════════
# FICHE DOSSIER
# ══════════════════════════════════════════════════════════════════════════════

def fiche_dossier(dossier_id: int, output_path: str):
    """Fiche individuelle complète d'un dossier."""
    styles  = _base_styles()
    params  = dao.get_all_params()
    societe = params.get("raison_sociale_societe", "")
    mf      = params.get("matricule_fiscal", "")
    dos     = dao.get_dossier(dossier_id)
    actions = dao.list_actions(dossier_id)
    ech     = dao.list_echeances(dossier_id)

    if not dos:
        return

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )
    story: list[Flowable] = []

    story.append(_header_table(societe, mf))
    story.append(Spacer(1, 0.3*cm))

    # Titre dossier
    statut_lbl = STATUT_LABEL.get(dos.get("statut",""),"")
    soc_lbl = dos.get("societes_cheques") or "—"
    nb_chq = int(dos.get("nb_cheques") or 0)
    nb_cert = int(dos.get("nb_certificats_paiement") or 0)
    if nb_cert == 0:
        cert_lbl = "Non délivré"
    elif nb_cert >= nb_chq and nb_chq > 0:
        cert_lbl = f"Délivré ({nb_cert}/{nb_chq})"
    else:
        cert_lbl = f"Partiel ({nb_cert}/{nb_chq})"
    story.append(Paragraph(
        f"DOSSIER {dos.get('numero_dossier','')} — {dos.get('raison_sociale','')}",
        styles["TitleMain"]
    ))
    story.append(Paragraph(
        f"Statut : <b>{statut_lbl}</b>  ·  "
        f"Société(s) (chèques) : <b>{soc_lbl}</b>  ·  "
        f"Certificats paiement : <b>{cert_lbl}</b><br/>"
        f"Score priorité : <b>{dos.get('priorite_score',0)}/100</b>  ·  "
        f"Ancienneté : <b>{dos.get('anciennete_jours',0)} jours</b>",
        styles["SubTitle"]
    ))
    story.append(HRFlowable(width="100%", thickness=1, color=GREEN))
    story.append(Spacer(1, 0.3*cm))

    # ── Informations chèque ──────────────────────────────────────────────
    story.append(Paragraph("INFORMATIONS CHÈQUE", styles["SectionHdr"]))
    cheque_data = [
        ["N° Chèque",   dos.get("numero_cheque","—"),
         "Banque tirée",dos.get("banque_tiree","—")],
        ["Montant",     fmt_money(dos.get("montant",0)),
         "Date émission",fmt_dt(dos.get("date_emission"))],
        ["Date retour", fmt_dt(dos.get("date_retour")),
         "Motif refus",  dos.get("motif_refus","—")],
        ["Attestation", "Oui" if dos.get("attestation_refus") else "Non",
         "Boîte archive",dos.get("boite_code","—")],
    ]
    kv_style = TableStyle([
        ("FONTNAME",  (0,0),(-1,-1), "Helvetica"),
        ("FONTNAME",  (0,0),(0,-1),  "Helvetica-Bold"),
        ("FONTNAME",  (2,0),(2,-1),  "Helvetica-Bold"),
        ("FONTSIZE",  (0,0),(-1,-1), 9),
        ("TEXTCOLOR", (0,0),(0,-1),  GRAY),
        ("TEXTCOLOR", (2,0),(2,-1),  GRAY),
        ("GRID",      (0,0),(-1,-1), 0.25, colors.HexColor("#EEE")),
        ("ROWBACKGROUNDS",(0,0),(-1,-1),[WHITE, colors.HexColor("#F9F9F9")]),
        ("TOPPADDING",(0,0),(-1,-1), 5), ("BOTTOMPADDING",(0,0),(-1,-1),5),
        ("LEFTPADDING",(0,0),(-1,-1),6), ("RIGHTPADDING",(0,0),(-1,-1),6),
    ])
    ch_table = Table(cheque_data, colWidths=[3.5*cm,5*cm,3.5*cm,6*cm])
    ch_table.setStyle(kv_style)
    story.append(ch_table)
    story.append(Spacer(1, 0.3*cm))

    # ── Débiteur ─────────────────────────────────────────────────────────
    story.append(Paragraph("DÉBITEUR", styles["SectionHdr"]))
    deb_data = [
        ["Raison sociale", dos.get("raison_sociale","—"),
         "MF",             dos.get("matricule_fiscal","—")],
        ["Gérant",         dos.get("gerant","—") or "—",
         "N° CIN",         dos.get("cin","—") or "—"],
        ["Téléphone",      dos.get("telephone","—"),
         "Email",          dos.get("email","—")],
        ["Risque",         (dos.get("risque","—") or "—").upper(),
         "",               ""],
    ]
    deb_table = Table(deb_data, colWidths=[3.5*cm,5*cm,3.5*cm,6*cm])
    deb_table.setStyle(kv_style)
    story.append(deb_table)
    story.append(Spacer(1, 0.3*cm))

    # ── Calcul créance ───────────────────────────────────────────────────
    story.append(Paragraph("CALCUL DE LA CRÉANCE", styles["SectionHdr"]))
    montant    = float(dos.get("montant_total") or dos.get("montant") or 0)
    interets   = float(dos.get("interets_courus") or 0)
    frais_bq   = float(dos.get("frais_bancaires") or 0)
    frais_mdm  = float(dos.get("frais_mdm") or 0)
    frais_prot = float(dos.get("total_frais_protet") or 0)
    frais_huis = round(float(dos.get("frais_huissier") or 0) + frais_prot, 3)
    total      = float(dos.get("total_creance") or montant+interets+frais_bq+frais_mdm+frais_huis)

    calc_data = [
        ["Composante", "Montant"],
        ["Capital (effets)", fmt_money(montant)],
        [f"Intérêts légaux ({dos.get('taux_interet',8)}%/an · {dos.get('anciennete_jours',0)} j)",
         fmt_money(interets)],
        ["Frais bancaires de retour", fmt_money(frais_bq)],
        ["Frais de mise en demeure",  fmt_money(frais_mdm)],
        ["Frais protêt / huissier / poursuite", fmt_money(frais_huis)],
        ["TOTAL CRÉANCE RÉCLAMÉE",    fmt_money(total)],
    ]
    calc_table = Table(calc_data, colWidths=[13*cm, 5*cm])
    c_style = _table_style_default(DARK)
    c_style.add("FONTNAME",   (0,6), (-1,6), "Helvetica-Bold")
    c_style.add("FONTSIZE",   (0,6), (-1,6), 10)
    c_style.add("TEXTCOLOR",  (0,6), (-1,6), GREEN)
    c_style.add("BACKGROUND", (0,6), (-1,6), GREEN_L)
    c_style.add("ALIGN",      (1,0), (1,-1), "RIGHT")
    calc_table.setStyle(c_style)
    story.append(calc_table)
    story.append(Spacer(1, 0.3*cm))

    # ── Détails cambiaires (Traites / Lettres de change) ─────────────────
    chqs_dos = dao.list_cheques(dossier_id)
    traites_dos = [c for c in chqs_dos if (c.get("type_effet") or "cheque").strip().lower() == "traite"]
    if traites_dos:
        story.append(Paragraph("DÉTAILS CAMBIAIRES — TRAITES / LETTRES DE CHANGE", styles["SectionHdr"]))
        tr_rows: list[list[object]] = [["N° Traite", "Échéance", "Acceptée", "Avaliseur", "Protêt / Huissier", "Frais protêt", "Injonction de payer"]]
        for tr in traites_dos:
            prot_s = (
                f"Oui {fmt_dt(tr.get('protet_date'))}" + (f" ({tr.get('huissier_nom')})" if tr.get("huissier_nom") else "")
                if tr.get("protet_recu")
                else ("Sans protêt" if tr.get("sans_protet") else "Non")
            )
            inj_short_map = {
                "mise_en_demeure": "MDM huissier",
                "requete": "Requête inj.",
                "ordonnance": "Ordonnance",
                "signifiee": "Signifiée",
                "opposition": "Opposition",
                "execution": "Exécution",
            }
            inj_code = str(tr.get("injonction_statut") or "")
            inj_s = inj_short_map.get(inj_code, "—") if inj_code else "—"
            if inj_code and tr.get("injonction_ref"):
                inj_s += f" ({tr.get('injonction_ref')})"
            tr_rows.append([
                str(tr.get("numero_cheque") or ""),
                fmt_dt(tr.get("date_echeance") or tr.get("date_cheque")),
                "Oui" if tr.get("acceptee", 1) else "Non",
                (tr.get("avaliseur") or "—")[:20],
                Paragraph(prot_s, styles["Small"]),
                fmt_money(float(tr.get("frais_protet") or 0)),
                Paragraph(inj_s, styles["Small"]),
            ])
        tr_table = Table(tr_rows, colWidths=[2.3*cm, 2.0*cm, 1.5*cm, 2.8*cm, 3.6*cm, 2.2*cm, 3.6*cm])
        ts_tr = _table_style_default(BLUE)
        ts_tr.add("FONTSIZE", (0, 0), (-1, -1), 7.5)
        ts_tr.add("ALIGN", (5, 0), (5, -1), "RIGHT")
        tr_table.setStyle(ts_tr)
        story.append(tr_table)
        story.append(Spacer(1, 0.3*cm))

    # ── Historique actions ───────────────────────────────────────────────
    if actions:
        story.append(Paragraph("HISTORIQUE DES ACTIONS", styles["SectionHdr"]))
        act_data = [["Date", "Type", "Agent", "Résultat / Notes", "Montant"]]
        for a in actions:
            act_data.append([
                fmt_dt(a.get("date_action")),
                (a.get("type_action","") or "")[:20],
                (a.get("agent","") or "")[:15],
                (a.get("notes","") or a.get("resultat","") or "")[:35],
                fmt_money(a.get("montant",0)) if a.get("montant") else "—",
            ])
        act_table = Table(act_data, colWidths=[2.3*cm,3.5*cm,2.5*cm,8.2*cm,2.5*cm])
        act_table.setStyle(_table_style_default(GREEN))
        story.append(act_table)
        story.append(Spacer(1, 0.3*cm))

    # ── Échéancier ───────────────────────────────────────────────────────
    if ech:
        story.append(Paragraph("ÉCHÉANCIER DE PAIEMENT", styles["SectionHdr"]))
        ech_data = [["N°","Échéance","Montant dû","Payé","Statut"]]
        for e in ech:
            ech_data.append([
                str(e.get("numero_verse","")),
                fmt_dt(e.get("date_echeance")),
                fmt_money(e.get("montant_du",0)),
                fmt_money(e.get("montant_paye",0)),
                e.get("statut","").capitalize(),
            ])
        ech_table = Table(ech_data, colWidths=[1.5*cm,3*cm,4*cm,4*cm,3*cm])
        ech_table.setStyle(_table_style_default(DARK))
        story.append(ech_table)

    # ── Pied de page légal ───────────────────────────────────────────────
    story.append(Spacer(1, 0.5*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Paragraph(
        "Code de Commerce tunisien (Loi n° 2024-41 · chèques art. 372-412 · traites art. 269-338) · "
        f"Taux BCT {params.get('taux_interet_legal','8')}%/an. Document confidentiel.",
        styles["Legal"]
    ))

    doc.build(story)


def mise_en_demeure_traite(dossier_id: int, output_path: str):
    """Génère une Mise en demeure de payer une ou plusieurs traites impayées (art. 308-311 C.com / art. 59 CPCC)."""
    dos = dao.get_dossier(dossier_id)
    if not dos:
        raise ValueError(f"Dossier {dossier_id} introuvable")
    all_chqs = dao.list_cheques(dossier_id)
    traites = [
        c for c in all_chqs
        if (c.get("type_effet") or "cheque").strip().lower() == "traite"
        and c.get("statut_cheque") not in ("regle", "irrecouvrables")
    ]
    if not traites:
        raise ValueError("Aucune traite impayée dans ce dossier.")

    params = dao.get_all_params()
    soc_nom = params.get("societe_nom", "Votre Société")
    soc_mf  = params.get("societe_mf", "")
    taux_def = float(dos.get("taux_interet") or params.get("taux_interet_legal") or 8.0)
    frais_def = float(params.get("frais_bancaires_defaut") or 10.0)

    # Si toutes les traites appartiennent à la même société émettrice, utiliser son nom
    sids = {c.get("societe_id") for c in traites if c.get("societe_id") is not None}
    if len(sids) == 1:
        soc_obj = dao.get_societe(next(iter(sids)))
        if soc_obj:
            soc_nom = soc_obj.get("nom") or soc_nom
            soc_mf  = soc_obj.get("matricule_fiscal") or soc_mf

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=1.8*cm, rightMargin=1.8*cm,
        topMargin=1.6*cm, bottomMargin=1.6*cm,
    )
    styles = _base_styles()
    story: list[Flowable] = []

    story.append(_header_table(soc_nom, soc_mf))
    story.append(Spacer(1, 0.4*cm))
    story.append(Paragraph("MISE EN DEMEURE DE PAYER — LETTRE(S) DE CHANGE IMPAYÉE(S)", styles["TitleMain"]))
    story.append(Paragraph(
        f"Dossier N° {dos.get('numero_dossier', '')}  ·  Établie le {date.today().strftime('%d/%m/%Y')}",
        styles["SubTitle"],
    ))
    story.append(HRFlowable(width="100%", thickness=1.5, color=RED))
    story.append(Spacer(1, 0.35*cm))

    avaliseurs = sorted({str(t.get("avaliseur") or "").strip() for t in traites if (t.get("avaliseur") or "").strip()})
    dest_lines = [
        f"<b>À l'attention du Tiré (Débiteur) :</b> {dos.get('raison_sociale') or '—'}",
    ]
    if dos.get("gerant"):
        dest_lines.append(f"<b>Représenté par (Gérant) :</b> {dos.get('gerant')}" + (f" (CIN : {dos.get('cin')})" if dos.get("cin") else ""))
    elif dos.get("cin"):
        dest_lines.append(f"<b>N° CIN :</b> {dos.get('cin')}")
    if dos.get("adresse"):
        dest_lines.append(f"<b>Adresse :</b> {dos.get('adresse')}")
    if avaliseurs:
        dest_lines.append(f"<b>Copie solidaire à l'Avaliseur (art. 289 C.com) :</b> {', '.join(avaliseurs)}")

    story.append(Paragraph("<br/>".join(dest_lines), styles["Body"]))
    story.append(Spacer(1, 0.3*cm))

    story.append(Paragraph(
        "Madame, Monsieur,<br/><br/>"
        f"Nous constatons que la ou les lettres de change (traites) détaillées ci-dessous, "
        f"tirées à notre ordre et revenues impayées à leur échéance, demeurent à ce jour impayées "
        f"malgré nos rappels :",
        styles["Body"],
    ))
    story.append(Spacer(1, 0.25*cm))

    today = date.today()
    rows_tr = [["N° Traite", "Banque / Domicil.", "Échéance", "Protêt", "Capital restant", "Intérêts", "Frais"]]
    tot_cap = tot_int = tot_frais = 0.0
    for tr in traites:
        cap = max(0.0, round(float(tr.get("montant") or 0) - float(tr.get("montant_rembourse") or 0) - float(tr.get("remise_principal") or 0), 3))
        dt_ref = str(tr.get("date_echeance") or tr.get("date_cheque") or "")[:10]
        inter = 0.0
        if len(dt_ref) == 10 and taux_def > 0 and cap > 0:
            try:
                jours = max(0, (today - datetime.strptime(dt_ref, "%Y-%m-%d").date()).days)
                inter = round(cap * taux_def / 100.0 * jours / 365.0, 3)
            except Exception:
                inter = 0.0
        fr = round(frais_def + float(tr.get("frais_protet") or 0), 3)
        tot_cap += cap
        tot_int += inter
        tot_frais += fr
        prot_s = f"Oui ({fmt_dt(tr.get('protet_date'))})" if tr.get("protet_recu") else ("Sans protêt" if tr.get("sans_protet") else "—")
        rows_tr.append([
            str(tr.get("numero_cheque") or ""),
            (tr.get("banque") or "")[:16],
            fmt_dt(dt_ref),
            prot_s,
            fmt_money(cap),
            fmt_money(inter),
            fmt_money(fr),
        ])

    tot_gen = round(tot_cap + tot_int + tot_frais, 3)
    rows_tr.append(["TOTAUX", "", "", "", fmt_money(tot_cap), fmt_money(tot_int), fmt_money(tot_frais)])
    t_tr = Table(rows_tr, colWidths=[2.6*cm, 3.0*cm, 2.2*cm, 2.5*cm, 2.7*cm, 2.3*cm, 2.1*cm])
    st_tr = _table_style_default(RED)
    st_tr.add("ALIGN", (4, 0), (6, -1), "RIGHT")
    st_tr.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    st_tr.add("BACKGROUND", (0, -1), (-1, -1), RED_L)
    t_tr.setStyle(st_tr)
    story.append(t_tr)
    story.append(Spacer(1, 0.35*cm))

    story.append(Paragraph(
        f"<b>TOTAL EXIGIBLE À CE JOUR : {fmt_money(tot_gen)}</b> "
        f"(Capital : {fmt_money(tot_cap)} · Intérêts légaux {taux_def:.1f}%/an art. 311 C.com : {fmt_money(tot_int)} · "
        f"Frais bancaires & protêt : {fmt_money(tot_frais)}).",
        styles["Body"],
    ))
    story.append(Spacer(1, 0.3*cm))

    story.append(Paragraph(
        "En conséquence, nous vous mettons formellement en demeure de procéder au règlement intégral "
        "de la somme susmentionnée dans un délai impératif de <b>huit (8) jours</b> à compter de la réception "
        "de la présente.<br/><br/>"
        "À défaut de régularisation dans ce délai, nous nous verrons contraints de transmettre le dossier "
        "à notre avocat / huissier-notaire aux fins de dresser protêt (le cas échéant) et d'introduire une "
        "<b>requête en injonction de payer (أمر بالدفع — art. 59 à 67 CPCC)</b> assortie de saisies exécutoires, "
        "à vos frais exclusifs et, le cas échéant, solidairement à l'encontre de l'avaliseur (art. 289 C.com).",
        styles["Body"],
    ))
    story.append(Spacer(1, 0.8*cm))

    sig = Table(
        [[Paragraph(f"<b>Pour {soc_nom}</b><br/>La Direction / Le Gérant<br/><br/><br/>Signature et cachet", styles["Body"]),
          Paragraph(f"Fait le {date.today().strftime('%d/%m/%Y')}", styles["Body"])]],
        colWidths=[11*cm, 6.4*cm],
    )
    story.append(sig)
    story.append(Spacer(1, 0.5*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Paragraph(
        "Code de Commerce tunisien art. 289, 308, 311 & 335 · Code de Procédure Civile et Commerciale art. 59-67.",
        styles["Legal"],
    ))
    doc.build(story)


# ══════════════════════════════════════════════════════════════════════════════
# ÉTAT COMPTABLE
# ══════════════════════════════════════════════════════════════════════════════

def etat_comptable(output_path: str):
    """État comptable des créances pour le bilan."""
    styles  = _base_styles()
    params  = dao.get_all_params()
    societe = params.get("raison_sociale_societe","")
    mf      = params.get("matricule_fiscal","")
    dossiers = dao.list_dossiers(limit=1000)

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )
    story: list[Flowable] = []
    story.append(_header_table(societe, mf))
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph("ÉTAT COMPTABLE DES CRÉANCES IMPAYÉES", styles["TitleMain"]))
    story.append(Paragraph(
        f"Arrêté au {date.today().strftime('%d/%m/%Y')}  —  "
        "Normes comptables tunisiennes",
        styles["SubTitle"]
    ))
    story.append(HRFlowable(width="100%", thickness=1, color=GREEN))
    story.append(Spacer(1, 0.3*cm))

    col_hdrs = ["N° Dossier","Débiteur","Capital","Intérêts","Frais","Total","Statut"]
    data = [col_hdrs]
    tot_capital = tot_int = tot_frais = tot_total = 0.0

    for d in dossiers:
        capital  = float(d.get("montant_total") or d.get("montant") or 0)
        interets = float(d.get("interets_courus",0))
        frais    = (float(d.get("frais_bancaires") or 0) +
                    float(d.get("frais_mdm") or 0) +
                    float(d.get("frais_huissier") or 0))
        total    = capital + interets + frais
        tot_capital += capital; tot_int += interets
        tot_frais += frais;     tot_total += total
        data.append([
            d.get("numero_dossier",""),
            (d.get("raison_sociale","") or "")[:20],
            fmt_money(capital), fmt_money(interets),
            fmt_money(frais),   fmt_money(total),
            STATUT_LABEL.get(d.get("statut",""),""),
        ])

    data.append([
        "TOTAL", "",
        fmt_money(tot_capital), fmt_money(tot_int),
        fmt_money(tot_frais),   fmt_money(tot_total), "",
    ])

    t = Table(data, colWidths=[2.5*cm,4*cm,2.8*cm,2.8*cm,2.3*cm,2.8*cm,2.3*cm])
    st = _table_style_default(GREEN)
    st.add("FONTNAME",   (0,-1),(-1,-1), "Helvetica-Bold")
    st.add("BACKGROUND", (0,-1),(-1,-1), GREEN_L)
    st.add("ALIGN",      (2,0), (-1,-1), "RIGHT")
    t.setStyle(st)
    story.append(t)

    story.append(Spacer(1, 0.5*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Paragraph(
        "Cet état est établi conformément aux normes comptables tunisiennes. "
        "Les créances irrécouvrables font l'objet d'une provision intégrale. "
        "Taux d'intérêt légal BCT applicable.",
        styles["Legal"]
    ))
    doc.build(story)


# ══════════════════════════════════════════════════════════════════════════════
# BORDEREAU DE REMISE — SOCIÉTÉ DE RECOUVREMENT
# ══════════════════════════════════════════════════════════════════════════════

def bordereau_remise_src(
    cheque_ids: list[int],
    src_nom: str,
    src_adresse: str,
    src_tel: str,
    src_mf: str,
    ref_bordereau: str,
    commission_pct: float,
    output_path: str,
    notes_mission: str = "",
    frais_dossier: float = 0.0,
):
    """
    Bordereau officiel de remise de chèques à une société de recouvrement.
    """
    styles  = _base_styles()
    params  = dao.get_all_params()
    societe = params.get("raison_sociale_societe", "")
    mf      = params.get("matricule_fiscal", "")
    today   = date.today()

    # Charger les chèques
    cheques = [dao.get_cheque(cid) for cid in cheque_ids]
    cheques = [c for c in cheques if c]

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=1.8*cm, rightMargin=1.8*cm,
        topMargin=1.8*cm,  bottomMargin=2*cm,
    )
    story: list[Flowable] = []

    # ── En-tête bipartite ─────────────────────────────────────────────────
    story.append(_header_table(societe, mf))
    story.append(Spacer(1, 0.5*cm))

    # ── Titre bordereau ───────────────────────────────────────────────────
    title_style = ParagraphStyle(
        "BordTitle", fontName="Helvetica-Bold", fontSize=15,
        textColor=WHITE, backColor=DARK, alignment=TA_CENTER,
        spaceAfter=0, spaceBefore=0, borderPad=10,
        leading=22,
    )
    story.append(Paragraph(
        "BORDEREAU DE REMISE — MISSION DE RECOUVREMENT",
        title_style,
    ))
    story.append(Spacer(1, 0.4*cm))

    # ── Bloc référence + date ─────────────────────────────────────────────
    ref_data = [
        [
            Paragraph(f"<b>Réf. bordereau :</b> {ref_bordereau}", styles["Body"]),
            Paragraph(f"<b>Date de remise :</b> {today.strftime('%d/%m/%Y')}", styles["Body"]),
            Paragraph(f"<b>Nb de chèques :</b> {len(cheques)}", styles["Body"]),
        ],
    ]
    ref_table = Table(ref_data, colWidths=[6.2*cm, 6.2*cm, 5.6*cm])
    ref_table.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), colors.HexColor("#F5F6FA")),
        ("BOX",           (0,0), (-1,-1), 0.5, GRAY),
        ("INNERGRID",     (0,0), (-1,-1), 0.5, colors.HexColor("#DDD")),
        ("TOPPADDING",    (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
        ("LEFTPADDING",   (0,0), (-1,-1), 10),
    ]))
    story.append(ref_table)
    story.append(Spacer(1, 0.4*cm))

    # ── Parties ───────────────────────────────────────────────────────────
    parties_style = ParagraphStyle(
        "Parties", fontName="Helvetica", fontSize=9, textColor=DARK, leading=14
    )
    parties_data = [[
        Paragraph(
            f"<b>MANDANT (Remettant) :</b><br/>"
            f"{societe}<br/>"
            f"MF : {mf}",
            parties_style
        ),
        Paragraph(
            f"<b>MANDATAIRE (Société de recouvrement) :</b><br/>"
            f"{src_nom}<br/>"
            f"{src_adresse}<br/>"
            f"Tél : {src_tel}  —  MF : {src_mf}",
            parties_style
        ),
    ]]
    parties_table = Table(parties_data, colWidths=[9*cm, 9*cm])
    parties_table.setStyle(TableStyle([
        ("BOX",           (0,0), (0,0), 1,   GREEN),
        ("BOX",           (1,0), (1,0), 1,   AMBER),
        ("BACKGROUND",    (0,0), (0,0), GREEN_L),
        ("BACKGROUND",    (1,0), (1,0), AMBER_L),
        ("TOPPADDING",    (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
        ("LEFTPADDING",   (0,0), (-1,-1), 10),
        ("RIGHTPADDING",  (0,0), (-1,-1), 10),
        ("VALIGN",        (0,0), (-1,-1), "TOP"),
        ("INNERGRID",     (0,0), (-1,-1), 0.5, colors.HexColor("#EEE")),
    ]))
    story.append(parties_table)
    story.append(Spacer(1, 0.5*cm))

    # ── Liste des chèques remis ──────────────────────────────────────────
    story.append(Paragraph("LISTE DES CHÈQUES REMIS EN RECOUVREMENT", styles["SectionHdr"]))

    col_hdrs = [
        "N°", "Dossier", "Débiteur", "MF / CIN",
        "N° Chèque", "Banque", "Date chq",
        "Montant", "Intérêts", "Frais", "Total",
    ]
    rows_data = [col_hdrs]

    tot_capital = tot_interets = tot_frais = tot_total = 0.0

    try:
        taux_def = float(params.get("taux_interet_legal", 8.0) or 8.0)
    except Exception:
        taux_def = 8.0
    try:
        frais_def = float(params.get("frais_bancaires_defaut", 10.0) or 10.0)
    except Exception:
        frais_def = 10.0

    for i, c in enumerate(cheques, 1):
        capital = max(
            0.0,
            round(
                float(c.get("montant") or 0)
                - float(c.get("montant_rembourse") or 0)
                - float(c.get("remise_principal") or 0),
                3,
            ),
        )
        taux_c = float(c.get("taux_interet") or taux_def)
        is_tr = (c.get("type_effet") or "cheque").strip().lower() == "traite"
        dt_ref = (
            (c.get("date_echeance") or c.get("date_cheque") or "")
            if is_tr
            else (c.get("date_presentation") or c.get("date_cheque") or "")
        )[:10]
        interets = 0.0
        if len(dt_ref) == 10 and taux_c > 0 and capital > 0:
            try:
                d0 = datetime.strptime(dt_ref, "%Y-%m-%d").date()
                jours = max(0, (today - d0).days)
                interets = round(capital * taux_c / 100.0 * jours / 365.0, 3)
            except Exception:
                interets = 0.0
        frais     = frais_def
        total     = round(capital + interets + frais, 3)
        tot_capital   += capital
        tot_interets  += interets
        tot_frais     += frais
        tot_total     += total

        rows_data.append([
            str(i),
            c.get("numero_dossier", ""),
            (c.get("raison_sociale") or "")[:18],
            (c.get("matricule_fiscal") or c.get("cin") or "")[:14],
            c.get("numero_cheque", ""),
            (c.get("banque") or "")[:8],
            fmt_dt(c.get("date_cheque")),
            fmt_money(capital),
            fmt_money(interets),
            fmt_money(frais),
            fmt_money(total),
        ])

    # Ligne total
    rows_data.append([
        "", "TOTAL", "", "", "", "", "",
        fmt_money(tot_capital),
        fmt_money(tot_interets),
        fmt_money(tot_frais),
        fmt_money(tot_total),
    ])

    col_widths = [0.8*cm, 2.4*cm, 3.2*cm, 2.4*cm,
                  2.0*cm, 1.6*cm, 2.0*cm,
                  2.2*cm, 2.0*cm, 1.8*cm, 2.3*cm]
    dos_table = Table(rows_data, colWidths=col_widths, repeatRows=1)

    ts = _table_style_default(DARK)
    ts.add("FONTSIZE",    (0, 0), (-1, -1), 7.5)
    ts.add("FONTSIZE",    (0, 0), (-1,  0), 7.5)
    ts.add("ALIGN",       (7, 0), (-1, -1), "RIGHT")
    ts.add("FONTNAME",    (0, -1), (-1, -1), "Helvetica-Bold")
    ts.add("BACKGROUND",  (0, -1), (-1, -1), GREEN_L)
    ts.add("TEXTCOLOR",   (0, -1), (-1, -1), DARK)
    ts.add("LINEABOVE",   (0, -1), (-1, -1), 1.0, GREEN)
    dos_table.setStyle(ts)
    story.append(dos_table)
    story.append(Spacer(1, 0.4*cm))

    # ── Récapitulatif financier ───────────────────────────────────────────
    story.append(Paragraph("RÉCAPITULATIF FINANCIER", styles["SectionHdr"]))
    
    unique_d_ids = set(c.get("dossier_id") for c in cheques if c.get("dossier_id") is not None)
    unique_dossiers_count = len(unique_d_ids)
    tot_frais_dossier = unique_dossiers_count * frais_dossier
    commission_mt = tot_total * commission_pct / 100
    net_total = tot_total - commission_mt - tot_frais_dossier

    recap_data = [
        ["Total capital (chèques)",               fmt_money(tot_capital)],
        ["Total intérêts légaux",                  fmt_money(tot_interets)],
        ["Total frais engagés",                    fmt_money(tot_frais)],
        ["TOTAL CRÉANCES REMISES",                 fmt_money(tot_total)],
        [f"Commission mandataire ({commission_pct:.2f}%)", fmt_money(commission_mt)],
    ]
    if frais_dossier > 0:
        recap_data.append([
            f"Frais par dossier ({unique_dossiers_count} dossier(s) × {frais_dossier:.3f} DT)",
            fmt_money(tot_frais_dossier)
        ])
    recap_data.append(["NET À REVERSER AU MANDANT", fmt_money(net_total)])

    recap_table = Table(recap_data, colWidths=[13*cm, 5*cm])
    
    rts_list = [
        ("FONTNAME",    (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE",    (0,0), (-1,-1), 9),
        ("ALIGN",       (1,0), (1,-1),  "RIGHT"),
        ("TOPPADDING",  (0,0), (-1,-1), 5),
        ("BOTTOMPADDING",(0,0),(-1,-1), 5),
        ("LEFTPADDING", (0,0), (-1,-1), 8),
        ("RIGHTPADDING",(0,0), (-1,-1), 8),
        ("ROWBACKGROUNDS",(0,0),(-1,-1),[WHITE, colors.HexColor("#F9F9F9")]),
        ("GRID",        (0,0), (-1,-1), 0.25, colors.HexColor("#DDD")),
        # Ligne total créances
        ("FONTNAME",    (0,3), (-1,3),  "Helvetica-Bold"),
        ("BACKGROUND",  (0,3), (-1,3),  DARK),
        ("TEXTCOLOR",   (0,3), (-1,3),  WHITE),
        ("FONTSIZE",    (0,3), (-1,3),  10),
        # Ligne commission
        ("TEXTCOLOR",   (0,4), (-1,4),  AMBER),
    ]
    if frais_dossier > 0:
        rts_list.append(("TEXTCOLOR", (0,5), (-1,5), colors.HexColor("#C0392B")))
        
    rts_list.extend([
        # Ligne net (dernière ligne)
        ("FONTNAME",    (0,-1), (-1,-1),  "Helvetica-Bold"),
        ("BACKGROUND",  (0,-1), (-1,-1),  GREEN_L),
        ("TEXTCOLOR",   (0,-1), (-1,-1),  GREEN),
        ("FONTSIZE",    (0,-1), (-1,-1),  10),
        ("LINEABOVE",   (0,-1), (-1,-1),  1.0, GREEN),
    ])
    
    recap_table.setStyle(TableStyle(rts_list))
    story.append(recap_table)
    story.append(Spacer(1, 0.4*cm))

    # Find competent tribunal from the first cheque's dossier
    tribunal_str = "Tribunal de Première Instance de Tunis"
    if cheques:
        first_dossier_id = cheques[0].get("dossier_id")
        if first_dossier_id:
            try:
                first_dossier = dao.get_dossier(first_dossier_id)
                if first_dossier and first_dossier.get("tribunal"):
                    tribunal_str = first_dossier.get("tribunal")
            except Exception:
                pass

    # ── Conditions de mission ─────────────────────────────────────────────
    story.append(Paragraph("CONDITIONS DE LA MISSION", styles["SectionHdr"]))
    conditions = [
        [
            Paragraph("<b>Durée de la mission :</b> 6 mois renouvelables", styles["Body"]),
            Paragraph(f"<b>Taux de commission :</b> {commission_pct:.2f}% HT sur encaissements", styles["Body"]),
        ],
        [
            Paragraph("<b>Reversement :</b> Dans les 5 jours ouvrables suivant chaque encaissement", styles["Body"]),
            Paragraph("<b>Reporting :</b> Rapport mensuel d'avancement obligatoire", styles["Body"]),
        ],
        [
            Paragraph("<b>Droit applicable :</b> Droit tunisien — Code de Commerce art. 410-412", styles["Body"]),
            Paragraph(f"<b>Juridiction compétente :</b> {tribunal_str}", styles["Body"]),
        ],
    ]
    cond_table = Table(conditions, colWidths=[9*cm, 9*cm])
    cond_table.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), colors.HexColor("#F9FBFF")),
        ("BOX",           (0,0), (-1,-1), 0.5, colors.HexColor("#B5D4F4")),
        ("INNERGRID",     (0,0), (-1,-1), 0.25, colors.HexColor("#DDD")),
        ("TOPPADDING",    (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
        ("LEFTPADDING",   (0,0), (-1,-1), 10),
    ]))
    story.append(cond_table)

    # Notes mission
    if notes_mission:
        story.append(Spacer(1, 0.3*cm))
        story.append(Paragraph("INSTRUCTIONS PARTICULIÈRES", styles["SectionHdr"]))
        story.append(Paragraph(notes_mission, styles["Body"]))

    story.append(Spacer(1, 0.6*cm))

    # ── Signatures ────────────────────────────────────────────────────────
    story.append(Paragraph("SIGNATURES ET CACHET", styles["SectionHdr"]))
    sig_data = [[
        Paragraph(
            f"<b>Le Mandant</b><br/><br/>{societe}<br/><br/><br/>"
            f"Nom &amp; Prénom : ________________________<br/><br/>"
            f"Qualité : ________________________<br/><br/>"
            f"Date : {today.strftime('%d/%m/%Y')}<br/><br/>"
            f"Signature &amp; Cachet :<br/><br/><br/>",
            styles["Body"]
        ),
        Paragraph(
            f"<b>Le Mandataire</b><br/><br/>{src_nom}<br/><br/><br/>"
            f"Nom &amp; Prénom : ________________________<br/><br/>"
            f"Qualité : ________________________<br/><br/>"
            f"Date : ________________________<br/><br/>"
            f"Signature &amp; Cachet :<br/><br/><br/>",
            styles["Body"]
        ),
    ]]
    sig_table = Table(sig_data, colWidths=[9*cm, 9*cm])
    sig_table.setStyle(TableStyle([
        ("BOX",           (0,0), (0,0), 1, GREEN),
        ("BOX",           (1,0), (1,0), 1, AMBER),
        ("TOPPADDING",    (0,0), (-1,-1), 12),
        ("BOTTOMPADDING", (0,0), (-1,-1), 12),
        ("LEFTPADDING",   (0,0), (-1,-1), 14),
        ("VALIGN",        (0,0), (-1,-1), "TOP"),
    ]))
    story.append(sig_table)

    # ── Pied de page légal ────────────────────────────────────────────────
    story.append(Spacer(1, 0.4*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Paragraph(
        f"Bordereau n° {ref_bordereau} — Émis le {today.strftime('%d/%m/%Y')} — "
        "Document contractuel à conserver. "
        "Toute reproduction partielle ou totale est soumise à l'accord des deux parties. "
        "Législation tunisienne applicable — Code de Commerce art. 410-412 — Code Pénal art. 411 bis.",
        styles["Legal"]
    ))

    doc.build(story)


# ══════════════════════════════════════════════════════════════════════════════
# BORDEREAU DE RÉCEPTION — CHÈQUE IRRÉCOUVRABLE
# ══════════════════════════════════════════════════════════════════════════════

def bordereau_irrecouvrable(
    cheque_ids: list[int],
    src_nom: str,
    src_ref_retour: str,
    ref_bordereau: str,
    output_path: str,
    observations: str = "",
):
    """
    Bordereau de réception / restitution de chèques déclarés irrécouvrables.
    Constate l'épuisement des voies de recours et le retour au mandant.
    """
    styles  = _base_styles()
    params  = dao.get_all_params()
    societe = params.get("raison_sociale_societe", "")
    mf      = params.get("matricule_fiscal", "")
    today   = date.today()

    cheques = [dao.get_cheque(cid) for cid in cheque_ids]
    cheques = [c for c in cheques if c]

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=1.8*cm, rightMargin=1.8*cm,
        topMargin=1.8*cm,  bottomMargin=2*cm,
    )
    story: list[Flowable] = []

    # ── En-tête ───────────────────────────────────────────────────────────
    story.append(_header_table(societe, mf))
    story.append(Spacer(1, 0.5*cm))

    # ── Titre ─────────────────────────────────────────────────────────────
    title_style = ParagraphStyle(
        "IrrTitle", fontName="Helvetica-Bold", fontSize=14,
        textColor=WHITE, backColor=RED, alignment=TA_CENTER,
        spaceBefore=0, spaceAfter=0, borderPad=10, leading=22,
    )
    story.append(Paragraph(
        "BORDEREAU DE RÉCEPTION — CHÈQUES IRRÉCOUVRABLES",
        title_style,
    ))
    story.append(Spacer(1, 0.3*cm))

    # ── Sous-titre légal ──────────────────────────────────────────────────
    sub_style = ParagraphStyle(
        "IrrSub", fontName="Helvetica-Oblique", fontSize=9,
        textColor=RED, alignment=TA_CENTER, spaceAfter=6,
    )
    story.append(Paragraph(
        "Constat d'épuisement des voies de recouvrement — "
        "Restitution des titres au mandant — "
        "Document probatoire à conserver 5 ans",
        sub_style,
    ))
    story.append(Spacer(1, 0.3*cm))

    # ── Bloc référence ────────────────────────────────────────────────────
    ref_data = [[
        Paragraph(f"<b>Réf. bordereau :</b> {ref_bordereau}", styles["Body"]),
        Paragraph(f"<b>Réf. retour SRC :</b> {src_ref_retour}", styles["Body"]),
        Paragraph(f"<b>Date de restitution :</b> {today.strftime('%d/%m/%Y')}", styles["Body"]),
        Paragraph(f"<b>Nb chèques :</b> {len(cheques)}", styles["Body"]),
    ]]
    ref_table = Table(ref_data, colWidths=[4.6*cm, 4.6*cm, 4.6*cm, 4.2*cm])
    ref_table.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), RED_L),
        ("BOX",           (0,0), (-1,-1), 1, RED),
        ("INNERGRID",     (0,0), (-1,-1), 0.5, colors.HexColor("#F7C1C1")),
        ("TOPPADDING",    (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
        ("LEFTPADDING",   (0,0), (-1,-1), 8),
    ]))
    story.append(ref_table)
    story.append(Spacer(1, 0.4*cm))

    # ── Parties ───────────────────────────────────────────────────────────
    parties_style = ParagraphStyle(
        "Parties2", fontName="Helvetica", fontSize=9, textColor=DARK, leading=14
    )
    parties_data = [[
        Paragraph(
            f"<b>BÉNÉFICIAIRE (Mandant) :</b><br/>"
            f"{societe}<br/>MF : {mf}",
            parties_style
        ),
        Paragraph(
            f"<b>SOCIÉTÉ DE RECOUVREMENT (Mandataire) :</b><br/>"
            f"{src_nom}<br/>"
            f"Réf. mission : {src_ref_retour}",
            parties_style
        ),
    ]]
    p_table = Table(parties_data, colWidths=[9*cm, 9*cm])
    p_table.setStyle(TableStyle([
        ("BOX",           (0,0), (0,0), 1, GREEN),
        ("BOX",           (1,0), (1,0), 1, RED),
        ("BACKGROUND",    (0,0), (0,0), GREEN_L),
        ("BACKGROUND",    (1,0), (1,0), RED_L),
        ("TOPPADDING",    (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
        ("LEFTPADDING",   (0,0), (-1,-1), 10),
        ("VALIGN",        (0,0), (-1,-1), "TOP"),
    ]))
    story.append(p_table)
    story.append(Spacer(1, 0.5*cm))

    # ── Déclaration d'irrécouvrabilité ────────────────────────────────────
    story.append(Paragraph("DÉCLARATION D'IRRÉCOUVRABILITÉ", styles["SectionHdr"]))
    decl_style = ParagraphStyle(
        "Decl", fontName="Helvetica", fontSize=9, textColor=DARK,
        leading=16, borderColor=RED, borderWidth=0.5,
        borderPad=10, borderRadius=4,
        backColor=RED_L,
    )
    story.append(Paragraph(
        f"La société <b>{src_nom}</b> déclare avoir épuisé l'ensemble des voies de "
        f"recouvrement amiable et judiciaire pour les dossiers listés ci-dessous, "
        f"et procède à leur restitution au mandant <b>{societe}</b>. "
        f"Ces dossiers sont désormais considérés irrécouvrables conformément "
        f"aux dispositions du droit tunisien et aux termes de la convention de mandat.",
        decl_style,
    ))
    story.append(Spacer(1, 0.4*cm))

    # ── Liste des dossiers restitués ──────────────────────────────────────
    story.append(Paragraph("LISTE DES CHÈQUES RESTITUÉS — IRRÉCOUVRABLES", styles["SectionHdr"]))

    col_hdrs = [
        "N°", "N° Dossier", "Débiteur", "N° Chèque",
        "Banque", "Date retour", "Capital",
        "Intérêts", "Frais engagés", "Perte totale",
        "Motif irrécouvrabilité",
    ]
    rows_data = [col_hdrs]

    tot_capital = tot_interets = tot_frais = tot_perte = 0.0
    try:
        taux_def = float(params.get("taux_interet_legal", 8.0) or 8.0)
    except Exception:
        taux_def = 8.0
    try:
        frais_def = float(params.get("frais_bancaires_defaut", 10.0) or 10.0)
    except Exception:
        frais_def = 10.0

    for i, c in enumerate(cheques, 1):
        capital = max(
            0.0,
            round(
                float(c.get("montant") or 0)
                - float(c.get("montant_rembourse") or 0)
                - float(c.get("remise_principal") or 0),
                3,
            ),
        )
        taux_c = float(c.get("taux_interet") or taux_def)
        is_tr = (c.get("type_effet") or "cheque").strip().lower() == "traite"
        dt_ref = (
            (c.get("date_echeance") or c.get("date_cheque") or "")
            if is_tr
            else (c.get("date_presentation") or c.get("date_cheque") or "")
        )[:10]
        interets = 0.0
        if len(dt_ref) == 10 and taux_c > 0 and capital > 0:
            try:
                d0 = datetime.strptime(dt_ref, "%Y-%m-%d").date()
                jours = max(0, (today - d0).days)
                interets = round(capital * taux_c / 100.0 * jours / 365.0, 3)
            except Exception:
                interets = 0.0
        frais     = frais_def
        perte     = round(capital + interets + frais, 3)
        tot_capital   += capital
        tot_interets  += interets
        tot_frais     += frais
        tot_perte     += perte

        # Vrai motif d'irrécouvrabilité enregistré sur le dossier (jamais un motif fictif)
        motif_irr = (c.get("irr_motif") or "Non précisé").strip()[:28]

        rows_data.append([
            str(i),
            c.get("numero_dossier", ""),
            (c.get("raison_sociale") or "")[:16],
            c.get("numero_cheque", ""),
            (c.get("banque") or "")[:8],
            fmt_dt(c.get("date_cheque")),
            fmt_money(capital),
            fmt_money(interets),
            fmt_money(frais),
            fmt_money(perte),
            motif_irr[:22],
        ])

    # Ligne totaux
    rows_data.append([
        "", "TOTAUX", "", "", "", "",
        fmt_money(tot_capital),
        fmt_money(tot_interets),
        fmt_money(tot_frais),
        fmt_money(tot_perte),
        "",
    ])

    col_widths = [0.7*cm, 2.2*cm, 2.8*cm, 2.0*cm,
                  1.6*cm, 2.0*cm, 2.0*cm, 1.9*cm,
                  2.0*cm, 2.0*cm, 3.0*cm]
    dos_table = Table(rows_data, colWidths=col_widths, repeatRows=1)

    ts = _table_style_default(RED)
    ts.add("FONTSIZE",    (0, 0), (-1, -1), 7)
    ts.add("FONTSIZE",    (0, 0), (-1,  0), 7)
    ts.add("ALIGN",       (6, 0), (9, -1),  "RIGHT")
    ts.add("FONTNAME",    (0, -1), (-1, -1), "Helvetica-Bold")
    ts.add("BACKGROUND",  (0, -1), (-1, -1), RED_L)
    ts.add("TEXTCOLOR",   (0, -1), (-1, -1), RED)
    ts.add("LINEABOVE",   (0, -1), (-1, -1), 1.0, RED)
    dos_table.setStyle(ts)
    story.append(dos_table)
    story.append(Spacer(1, 0.4*cm))

    # ── Synthèse pertes ───────────────────────────────────────────────────
    story.append(Paragraph("SYNTHÈSE DES PERTES", styles["SectionHdr"]))
    synth_data = [
        ["Capital total irrécupéré",          fmt_money(tot_capital)],
        ["Intérêts légaux perdus",             fmt_money(tot_interets)],
        ["Frais de recouvrement engagés",      fmt_money(tot_frais)],
        ["PERTE NETTE TOTALE",                 fmt_money(tot_perte)],
    ]
    synth_table = Table(synth_data, colWidths=[13*cm, 5*cm])
    sts = TableStyle([
        ("FONTNAME",    (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE",    (0,0), (-1,-1), 9),
        ("ALIGN",       (1,0), (1,-1),  "RIGHT"),
        ("TOPPADDING",  (0,0), (-1,-1), 5),
        ("BOTTOMPADDING",(0,0),(-1,-1), 5),
        ("LEFTPADDING", (0,0), (-1,-1), 8),
        ("RIGHTPADDING",(0,0), (-1,-1), 8),
        ("ROWBACKGROUNDS",(0,0),(-1,-1), [WHITE, colors.HexColor("#FFF5F5")]),
        ("GRID",        (0,0), (-1,-1), 0.25, colors.HexColor("#DDD")),
        ("FONTNAME",    (0,3), (-1,3),  "Helvetica-Bold"),
        ("FONTSIZE",    (0,3), (-1,3),  11),
        ("BACKGROUND",  (0,3), (-1,3),  RED),
        ("TEXTCOLOR",   (0,3), (-1,3),  WHITE),
        ("LINEABOVE",   (0,3), (-1,3),  1.0, RED),
    ])
    synth_table.setStyle(sts)
    story.append(synth_table)
    story.append(Spacer(1, 0.4*cm))

    # ── Pièces justificatives ─────────────────────────────────────────────
    story.append(Paragraph("PIÈCES JUSTIFICATIVES REMISES", styles["SectionHdr"]))
    pieces = [
        ["□", "PV de carence huissier / rapport d'enquête"],
        ["□", "Jugement de liquidation judiciaire (le cas échéant)"],
        ["□", "Attestation bancaire de clôture de compte"],
        ["□", "Rapport de mission détaillé de la société de recouvrement"],
        ["□", "Originaux des chèques impayés"],
        ["□", "Copies des mises en demeure envoyées"],
        ["□", "Autres pièces jointes : ___________________________________"],
    ]
    pieces_table = Table(pieces, colWidths=[0.8*cm, 17.2*cm])
    pieces_table.setStyle(TableStyle([
        ("FONTNAME",    (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE",    (0,0), (-1,-1), 9),
        ("TOPPADDING",  (0,0), (-1,-1), 5),
        ("BOTTOMPADDING",(0,0),(-1,-1), 5),
        ("LEFTPADDING", (0,0), (-1,-1), 8),
        ("ROWBACKGROUNDS",(0,0),(-1,-1),[WHITE, colors.HexColor("#FFF5F5")]),
        ("GRID",        (0,0), (-1,-1), 0.25, colors.HexColor("#EEE")),
        ("ALIGN",       (0,0), (0,-1),  "CENTER"),
    ]))
    story.append(pieces_table)

    # ── Observations ──────────────────────────────────────────────────────
    if observations:
        story.append(Spacer(1, 0.3*cm))
        story.append(Paragraph("OBSERVATIONS / NOTES", styles["SectionHdr"]))
        obs_style = ParagraphStyle(
            "Obs", fontName="Helvetica", fontSize=9, textColor=DARK,
            leading=14, backColor=AMBER_L,
            borderColor=AMBER, borderWidth=0.5, borderPad=8,
        )
        story.append(Paragraph(observations, obs_style))

    story.append(Spacer(1, 0.5*cm))

    # ── Mention comptable / fiscale ───────────────────────────────────────
    story.append(Paragraph("TRAITEMENT COMPTABLE ET FISCAL", styles["SectionHdr"]))
    compta_style = ParagraphStyle(
        "Compta", fontName="Helvetica", fontSize=8.5, textColor=DARK, leading=14,
        backColor=colors.HexColor("#F9FBFF"),
        borderColor=BLUE, borderWidth=0.5, borderPad=8,
    )
    story.append(Paragraph(
        "Conformément aux normes comptables tunisiennes et au Code de l'IRPP et de l'IS :<br/>"
        "• La créance irrécouvrable doit être passée en charge déductible (compte 654) "
        "sous réserve de justification documentée.<br/>"
        "• La TVA collectée éventuellement associée peut faire l'objet d'une note de crédit "
        "après accord de l'administration fiscale.<br/>"
        "• Le dossier doit être conservé <b>5 ans minimum</b> à des fins de contrôle fiscal.<br/>"
        "• Référence : Code IRPP/IS art. 12 — Conditions de déductibilité des créances irrécouvrables.",
        compta_style,
    ))
    story.append(Spacer(1, 0.5*cm))

    # ── Signatures ────────────────────────────────────────────────────────
    story.append(Paragraph("SIGNATURES ET ACCUSÉ DE RÉCEPTION", styles["SectionHdr"]))
    sig_data = [[
        Paragraph(
            f"<b>Reçu par le Mandant</b><br/><br/>"
            f"{societe}<br/><br/>"
            f"Nom &amp; Prénom : ________________________<br/><br/>"
            f"Qualité : ________________________<br/><br/>"
            f"Date : {today.strftime('%d/%m/%Y')}<br/><br/>"
            f"Signature &amp; Cachet :<br/><br/><br/><br/>",
            styles["Body"]
        ),
        Paragraph(
            f"<b>Remis par le Mandataire</b><br/><br/>"
            f"{src_nom}<br/><br/>"
            f"Nom &amp; Prénom : ________________________<br/><br/>"
            f"Qualité : ________________________<br/><br/>"
            f"Date : ________________________<br/><br/>"
            f"Signature &amp; Cachet :<br/><br/><br/><br/>",
            styles["Body"]
        ),
    ]]
    sig_table = Table(sig_data, colWidths=[9*cm, 9*cm])
    sig_table.setStyle(TableStyle([
        ("BOX",           (0,0), (0,0), 1, GREEN),
        ("BOX",           (1,0), (1,0), 1, RED),
        ("TOPPADDING",    (0,0), (-1,-1), 12),
        ("BOTTOMPADDING", (0,0), (-1,-1), 12),
        ("LEFTPADDING",   (0,0), (-1,-1), 14),
        ("VALIGN",        (0,0), (-1,-1), "TOP"),
    ]))
    story.append(sig_table)

    # ── Pied de page ──────────────────────────────────────────────────────
    story.append(Spacer(1, 0.3*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Paragraph(
        f"Bordereau d'irrécouvrabilité n° {ref_bordereau} — "
        f"Émis le {today.strftime('%d/%m/%Y')} — "
        "Document probatoire à valeur contractuelle. "
        "Code de Commerce tunisien art. 410-412 — Code Pénal art. 411 bis — "
        "Code IRPP/IS art. 12. Conservation obligatoire : 5 ans.",
        styles["Legal"]
    ))

    doc.build(story)


# ══════════════════════════════════════════════════════════════════════════════
# BORDEREAU DE RÈGLEMENT — SOCIÉTÉ DE RECOUVREMENT
# ══════════════════════════════════════════════════════════════════════════════

def bordereau_reglement_src(
    cheque_ids: list[int],
    src_nom: str,
    montant_net: float,
    frais_total: float,
    output_path: str,
    ref_bordereau: str = ""
):
    """
    Bordereau de règlement reçu d'une société de recouvrement.
    Détaille les chèques payés, les frais retenus et le montant net reversé.
    """
    from core.database import query
    from core.dao import get_all_params
    
    styles  = _base_styles()
    params  = get_all_params()
    societe = params.get("raison_sociale_societe", "")
    mf      = params.get("matricule_fiscal", "")
    today   = date.today()

    # Charger les chèques
    placeholders = ",".join("?" * len(cheque_ids))
    sql = f"""
        SELECT c.*, de.raison_sociale 
        FROM cheques c 
        JOIN dossiers d ON c.dossier_id = d.id
        JOIN debiteurs de ON d.debiteur_id = de.id
        WHERE c.id IN ({placeholders})
    """
    cheques = query(sql, tuple(cheque_ids))

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )
    story: list[Flowable] = []

    story.append(_header_table(societe, mf))
    story.append(Spacer(1, 0.5*cm))

    # Titre
    title_style = ParagraphStyle(
        "RegTitle", fontName="Helvetica-Bold", fontSize=15,
        textColor=WHITE, backColor=colors.HexColor("#27AE60"), alignment=TA_CENTER,
        borderPad=10, leading=22,
    )
    story.append(Paragraph("BORDEREAU DE RÈGLEMENT SRC", title_style))
    story.append(Spacer(1, 0.4*cm))

    # Infos
    info_data = [[
        Paragraph(f"<b>Provenance :</b> {src_nom}", styles["Body"]),
        Paragraph(f"<b>Date règlement :</b> {today.strftime('%d/%m/%Y')}", styles["Body"]),
        Paragraph(f"<b>Réf. Interne :</b> {ref_bordereau or '—'}", styles["Body"]),
    ]]
    info_table = Table(info_data, colWidths=[6.3*cm, 5.3*cm, 5.3*cm])
    info_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#F1F9F5")),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#27AE60")),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 0.6*cm))

    # Liste des chèques
    story.append(Paragraph("DÉTAIL DES TITRES ENCAISSÉS", styles["SectionHdr"]))
    col_hdrs = ["N° Chèque", "Banque", "Débiteur", "Date Chèque", "Montant Brut"]
    data = [col_hdrs]
    total_brut = 0.0
    for c in cheques:
        total_brut += c["montant"]
        data.append([
            c["numero_cheque"],
            (c["banque"] or "")[:15],
            (c["raison_sociale"] or "")[:30],
            fmt_dt(c["date_cheque"]),
            fmt_money(c["montant"])
        ])
    
    t = Table(data, colWidths=[3*cm, 3*cm, 7*cm, 2.5*cm, 2.5*cm])
    t.setStyle(_table_style_default(DARK))
    story.append(t)
    story.append(Spacer(1, 0.6*cm))

    # Synthèse financière
    story.append(Paragraph("SYNTHÈSE DU RÈGLEMENT", styles["SectionHdr"]))
    synth_data = [
        ["Total Brut des chèques encaissés", fmt_money(total_brut)],
        ["Frais de dossier & Honoraires SRC", f"- {fmt_money(frais_total)}"],
        ["MONTANT NET REÇU", fmt_money(montant_net)],
    ]
    st = Table(synth_data, colWidths=[12.5*cm, 4.5*cm])
    sts = TableStyle([
        ("FONTNAME", (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), 10),
        ("ALIGN", (1,0), (1,-1), "RIGHT"),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#DDD")),
        ("TOPPADDING", (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
        ("TEXTCOLOR", (1,1), (1,1), colors.HexColor("#C0392B")),
        ("FONTNAME", (0,2), (-1,2), "Helvetica-Bold"),
        ("BACKGROUND", (0,2), (-1,2), colors.HexColor("#F1F9F5")),
        ("TEXTCOLOR", (1,2), (1,2), colors.HexColor("#27AE60")),
    ])
    st.setStyle(sts)
    story.append(st)

    # Signatures
    story.append(Spacer(1, 1.5*cm))
    sig_data = [[
        Paragraph("<b>Cachet & Signature Agent</b>", styles["Body"]),
        Paragraph("<b>Validation Comptabilité</b>", styles["Body"]),
    ]]
    sig_t = Table(sig_data, colWidths=[9*cm, 9*cm])
    sig_t.setStyle(TableStyle([
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
        ("TOPPADDING", (0,0), (-1,-1), 10),
    ]))
    story.append(sig_t)

    doc.build(story)


def quittance_paiement(paiement_id: int, output_path: str):
    """
    Génère une quittance de paiement professionnelle au format PDF.
    """
    from core.database import query
    from core.dao import get_all_params, get_dossier
    import json

    styles  = _base_styles()
    params  = get_all_params()
    societe = params.get("raison_sociale_societe", "Votre Société")
    mf      = params.get("matricule_fiscal", "")
    today   = date.today()

    # 1. Récupérer le paiement
    r_pay = query("SELECT * FROM paiements WHERE id=?", (paiement_id,))
    if not r_pay:
        raise ValueError(f"Paiement #{paiement_id} introuvable")
    pay = r_pay[0]

    # 2. Récupérer le dossier
    dos = get_dossier(pay["dossier_id"])
    if not dos:
        raise ValueError(f"Dossier #{pay['dossier_id']} introuvable")

    # 3. Récupérer les chèques soldés ou concernés
    cheques = []
    if pay["cheques_soldes"]:
        try:
            cids = json.loads(pay["cheques_soldes"])
            if cids:
                placeholders = ",".join("?" * len(cids))
                cheques = query(f"SELECT * FROM cheques WHERE id IN ({placeholders})", tuple(cids))
        except Exception:
            pass

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )
    story: list[Flowable] = []

    # En-tête
    story.append(_header_table(societe, mf))
    story.append(Spacer(1, 0.5*cm))

    # Titre
    title_style = ParagraphStyle(
        "QuittTitle", fontName="Helvetica-Bold", fontSize=15,
        textColor=WHITE, backColor=GREEN, alignment=TA_CENTER,
        borderPad=10, leading=22,
    )
    story.append(Paragraph("QUITTANCE DE PAIEMENT", title_style))
    story.append(Spacer(1, 0.4*cm))

    # Infos du règlement
    info_data = [
        [
            Paragraph(f"<b>N° Quittance :</b> QUIT-{pay['id']}", styles["Body"]),
            Paragraph(f"<b>Date de paiement :</b> {fmt_dt(pay['date_paiement'])}", styles["Body"]),
            Paragraph(f"<b>Dossier N° :</b> {dos.get('numero_dossier','')}", styles["Body"]),
        ],
        [
            Paragraph(f"<b>Mode de règlement :</b> {pay.get('mode_paiement') or '—'}", styles["Body"]),
            Paragraph(f"<b>Référence :</b> {pay.get('ref_paiement') or '—'}", styles["Body"]),
            Paragraph(f"<b>Agent encaisseur :</b> {pay.get('agent_nom') or '—'}", styles["Body"]),
        ]
    ]
    info_table = Table(info_data, colWidths=[6.3*cm, 5.3*cm, 5.3*cm])
    info_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), GREEN_L),
        ("GRID", (0,0), (-1,-1), 0.5, GREEN),
        ("TOPPADDING", (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 0.6*cm))

    # Débiteur
    story.append(Paragraph("INFORMATIONS DÉBITEUR", styles["SectionHdr"]))
    deb_data = [
        [Paragraph(f"<b>Raison Sociale :</b> {dos.get('raison_sociale','')}", styles["Body"]),
         Paragraph(f"<b>Téléphone :</b> {dos.get('telephone','') or '—'}", styles["Body"])],
        [Paragraph(f"<b>Matricule Fiscal / CIN :</b> {dos.get('matricule_fiscal','') or dos.get('cin','') or '—'}", styles["Body"]),
         Paragraph(f"<b>Email :</b> {dos.get('email','') or '—'}", styles["Body"])]
    ]
    deb_table = Table(deb_data, colWidths=[9*cm, 8*cm])
    deb_table.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 0.25, colors.HexColor("#DDD")),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("LEFTPADDING", (0,0), (-1,-1), 8),
    ]))
    story.append(deb_table)
    story.append(Spacer(1, 0.6*cm))

    # Liste des titres réglés
    if cheques:
        story.append(Paragraph("DÉTAIL DES TITRES CONCERNÉS", styles["SectionHdr"]))
        col_hdrs = ["N° Chèque", "Banque", "Date Chèque", "Montant Brut", "Statut"]
        data = [col_hdrs]
        for c in cheques:
            statut_txt = "Réglé" if c.get("statut_cheque") == "regle" else "Partiel"
            data.append([
                c["numero_cheque"],
                c["banque"],
                fmt_dt(c["date_cheque"]),
                fmt_money(c["montant"]),
                statut_txt
            ])
        t = Table(data, colWidths=[3.5*cm, 4*cm, 3.5*cm, 3*cm, 3*cm])
        t.setStyle(_table_style_default(DARK))
        story.append(t)
        story.append(Spacer(1, 0.6*cm))

    # Synthèse financière de ce versement
    story.append(Paragraph("RÉCAPITULATIF FINANCIER DU VERSEMENT", styles["SectionHdr"]))

    synth_data = [
        ["Montant versé", fmt_money(pay["montant_verse"])],
    ]
    if float(pay.get("remise_principal") or 0) > 0:
        synth_data.append(["Rabais capital accordé", fmt_money(pay["remise_principal"])])
    if float(pay.get("remise_interets") or 0) > 0:
        synth_data.append(["Remise intérêts accordée", fmt_money(pay["remise_interets"])])

    # Ajouter le reliquat du dossier s'il en reste
    remaining_due = float(dos.get("total_creance") or 0)
    synth_data.append(["SOLDE RESTANT DÛ SUR LE DOSSIER", fmt_money(remaining_due)])

    st = Table(synth_data, colWidths=[12.5*cm, 4.5*cm])
    sts = TableStyle([
        ("FONTNAME", (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), 10),
        ("ALIGN", (1,0), (1,-1), "RIGHT"),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#DDD")),
        ("TOPPADDING", (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
        # Ligne montant versé
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("BACKGROUND", (0,0), (-1,0), GREEN_L),
        ("TEXTCOLOR", (1,0), (1,0), GREEN),
        # Ligne solde restant dû
        ("FONTNAME", (0,-1), (-1,-1), "Helvetica-Bold"),
        ("BACKGROUND", (0,-1), (-1,-1), colors.HexColor("#FFF5F5") if remaining_due > 0 else GREEN_L),
        ("TEXTCOLOR", (1,-1), (1,-1), RED if remaining_due > 0 else GREEN),
    ])
    st.setStyle(sts)
    story.append(st)

    if pay.get("notes"):
        story.append(Spacer(1, 0.4*cm))
        story.append(Paragraph(f"<b>Observations :</b> {pay['notes']}", styles["Body"]))

    # Signatures
    story.append(Spacer(1, 1.2*cm))
    sig_data = [[
        Paragraph("<b>Signature de l'Agent</b>", styles["Body"]),
        Paragraph("<b>Signature du Client / Débiteur</b>", styles["Body"]),
    ]]
    sig_t = Table(sig_data, colWidths=[9*cm, 9*cm])
    sig_t.setStyle(TableStyle([
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
        ("TOPPADDING", (0,0), (-1,-1), 10),
    ]))
    story.append(sig_t)

    # Pied de page légal
    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Paragraph(
        "Cette quittance est délivrée sous réserve de l'encaissement effectif des fonds (notamment pour les virements ou chèques). "
        "Document généré automatiquement par le système de gestion des chèques impayés.",
        styles["Legal"]
    ))

    doc.build(story)


def build_courrier_papillon_html(dossier_id: int) -> str:
    """Construit le HTML A4 de l'avis de régularisation pour chèque(s) rejeté(s)
    par Papillon de rejet (vice de forme — art. 410 bis C.com) pour aperçu / impression.
    """
    from html import escape
    dos = dao.get_dossier(dossier_id)
    if not dos:
        raise ValueError("Dossier introuvable.")
    all_chqs = dao.list_cheques(dossier_id)
    pap_chqs = [
        c for c in all_chqs
        if c.get("statut_cheque") not in ("regle", "irrecouvrables")
        and (c.get("type_effet") or "cheque").strip().lower() == "cheque"
        and dao.classify_motif_rejet(c.get("motif_refus"))["doc_type"] == "papillon"
    ]
    if not pap_chqs:
        raise ValueError("Aucun chèque impayé avec motif « Papillon de rejet » (vice de forme) dans ce dossier.")

    soc = escape(str(dao.get_param("raison_sociale_societe", "Société") or "Société"))
    mf = escape(str(dao.get_param("matricule_fiscal", "") or ""))
    mf_line = f"<div style='font-size:9pt;color:#555;'>MF : {mf}</div>" if mf else ""

    rows_html = []
    total = 0.0
    for c in pap_chqs:
        mt = float(c.get("montant") or 0)
        total += mt
        rows_html.append(
            "<tr>"
            f"<td style='padding:6px 8px;border:1px solid #DDD;'>{escape(str(c.get('numero_cheque') or ''))}</td>"
            f"<td style='padding:6px 8px;border:1px solid #DDD;'>{escape(str(c.get('banque') or ''))}</td>"
            f"<td style='padding:6px 8px;border:1px solid #DDD;'>{escape(fmt_dt(c.get('date_cheque')))}</td>"
            f"<td style='padding:6px 8px;border:1px solid #DDD;text-align:right;font-weight:600;'>{escape(fmt_money(mt))}</td>"
            f"<td style='padding:6px 8px;border:1px solid #DDD;'>{escape(str(c.get('motif_refus') or 'Vice de forme'))}</td>"
            "</tr>"
        )
    rows_html.append(
        "<tr style='background:#F5F4FE;font-weight:700;'>"
        "<td colspan='3' style='padding:7px 8px;border:1px solid #DDD;'>TOTAL</td>"
        f"<td style='padding:7px 8px;border:1px solid #DDD;text-align:right;color:#534AB7;'>{escape(fmt_money(total))}</td>"
        "<td style='padding:7px 8px;border:1px solid #DDD;'></td>"
        "</tr>"
    )

    dest = [
        f"<b>À l'attention de :</b> {escape(str(dos.get('raison_sociale') or ''))}",
        f"<b>Dossier N° :</b> {escape(str(dos.get('numero_dossier') or ''))}",
    ]
    if dos.get("adresse"):
        dest.append(f"<b>Adresse :</b> {escape(str(dos['adresse']))}")
    if dos.get("telephone"):
        dest.append(f"<b>Téléphone :</b> {escape(str(dos['telephone']))}")

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"></head>
<body style="font-family:'Segoe UI',Arial,sans-serif;font-size:10.5pt;color:#1A1A2E;line-height:1.55;">
  <table width="100%" cellspacing="0" cellpadding="0" style="border-bottom:2px solid #0F6E56;padding-bottom:8px;margin-bottom:14px;">
    <tr>
      <td><div style="font-size:13pt;font-weight:700;color:#0F6E56;">{soc}</div>{mf_line}</td>
      <td align="right" style="font-size:9.5pt;color:#555;">Tunis, le {date.today().strftime('%d/%m/%Y')}</td>
    </tr>
  </table>

  <h2 style="text-align:center;color:#534AB7;font-size:13pt;margin:12px 0 16px 0;">
    AVIS DE RÉGULARISATION — PAPILLON DE REJET (VICE DE FORME)
  </h2>

  <div style="background:#F8F9FA;border:1px solid #E5E7EB;border-radius:6px;padding:10px 14px;margin-bottom:16px;">
    {'<br>'.join(dest)}
  </div>

  <p>Madame, Monsieur,</p>
  <p>
    Nous vous informons que le(s) chèque(s) ci-dessous, émis à notre ordre, nous a/ont été retourné(s)
    par la banque accompagné(s) d'un <b>papillon de rejet pour vice de forme / irrégularité matérielle</b>
    (art. 410 bis du Code de commerce tunisien) :
  </p>

  <table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;margin:14px 0 16px 0;font-size:9.5pt;">
    <thead>
      <tr style="background:#534AB7;color:white;">
        <th align="left" style="padding:7px 8px;border:1px solid #534AB7;">N° Chèque</th>
        <th align="left" style="padding:7px 8px;border:1px solid #534AB7;">Banque</th>
        <th align="left" style="padding:7px 8px;border:1px solid #534AB7;">Date</th>
        <th align="right" style="padding:7px 8px;border:1px solid #534AB7;">Montant</th>
        <th align="left" style="padding:7px 8px;border:1px solid #534AB7;">Motif du papillon</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html)}
    </tbody>
  </table>

  <p>
    Conformément aux usages bancaires et à l'article 410 bis du Code de commerce, lorsque la provision
    est disponible, la banque réserve le montant correspondant jusqu'à régularisation.
  </p>
  <p>
    Nous vous prions de bien vouloir vous présenter auprès de nos services dans un délai de
    <b>cinq (5) jours ouvrables</b> afin de <b>régulariser la forme du/des titre(s) ou procéder à son/leur remplacement</b>
    (par un nouveau chèque régulier, virement bancaire ou règlement en espèces contre restitution du titre initial).
  </p>
  <p>
    À défaut de régularisation dans ce délai, nous nous verrons contraints d'engager les démarches de recouvrement appropriées.
  </p>

  <div style="text-align:right;margin-top:34px;font-weight:700;">Direction Recouvrement — {soc}</div>

  <hr style="border:none;border-top:1px solid #DDD;margin-top:40px;">
  <div style="font-size:8pt;color:#777;text-align:center;">
    Document généré automatiquement — Avis de régularisation pour vice de forme (Papillon de rejet).
  </div>
</body></html>"""


def courrier_regularisation_papillon(dossier_id: int, output_path: str):
    """Courrier de demande de régularisation / remplacement pour chèque(s) rejeté(s)
    par Papillon de rejet (vice de forme / irrégularité matérielle — art. 410 bis C.com).
    """
    dos = dao.get_dossier(dossier_id)
    if not dos:
        raise ValueError("Dossier introuvable.")
    all_chqs = dao.list_cheques(dossier_id)
    pap_chqs = [
        c for c in all_chqs
        if c.get("statut_cheque") not in ("regle", "irrecouvrables")
        and (c.get("type_effet") or "cheque").strip().lower() == "cheque"
        and dao.classify_motif_rejet(c.get("motif_refus"))["doc_type"] == "papillon"
    ]
    if not pap_chqs:
        raise ValueError("Aucun chèque impayé avec motif « Papillon de rejet » (vice de forme) dans ce dossier.")

    soc = dao.get_param("raison_sociale_societe", "Société") or "Société"
    mf = dao.get_param("matricule_fiscal", "") or ""
    styles = _base_styles()
    style_right = ParagraphStyle("RightPap", parent=styles["Body"], alignment=TA_RIGHT)

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm, topMargin=1.8*cm, bottomMargin=2*cm,
    )
    story: list[Flowable] = []
    story.append(_header_table(soc, mf))
    story.append(Spacer(1, 0.4*cm))
    story.append(Paragraph(f"Tunis, le {date.today().strftime('%d/%m/%Y')}", style_right))
    story.append(Spacer(1, 0.4*cm))

    story.append(Paragraph("AVIS DE RÉGULARISATION — PAPILLON DE REJET (VICE DE FORME)", styles["TitleMain"]))
    story.append(Spacer(1, 0.3*cm))

    dest_lines = [
        f"<b>À l'attention de :</b> {dos.get('raison_sociale', '')}",
        f"<b>Dossier N° :</b> {dos.get('numero_dossier', '')}",
    ]
    if dos.get("adresse"):
        dest_lines.append(f"<b>Adresse :</b> {dos['adresse']}")
    if dos.get("telephone"):
        dest_lines.append(f"<b>Téléphone :</b> {dos['telephone']}")
    story.append(Paragraph("<br/>".join(dest_lines), styles["Body"]))
    story.append(Spacer(1, 0.5*cm))

    story.append(Paragraph(
        "Madame, Monsieur,<br/><br/>"
        "Nous vous informons que le(s) chèque(s) ci-dessous, émis à notre ordre, nous a/ont été "
        "retourné(s) par la banque accompagné(s) d'un <b>papillon de rejet pour vice de forme / irrégularité matérielle</b> "
        "(art. 410 bis du Code de commerce tunisien) :",
        styles["Body"],
    ))
    story.append(Spacer(1, 0.4*cm))

    data = [["N° Chèque", "Banque", "Date", "Montant", "Motif du papillon"]]
    total = 0.0
    for c in pap_chqs:
        mt = float(c.get("montant") or 0)
        total += mt
        data.append([
            c.get("numero_cheque") or "",
            c.get("banque") or "",
            fmt_dt(c.get("date_cheque")),
            fmt_money(mt),
            c.get("motif_refus") or "Vice de forme",
        ])
    data.append(["TOTAL", "", "", fmt_money(total), ""])
    t = Table(data, colWidths=[3.0*cm, 3.3*cm, 2.5*cm, 3.0*cm, 5.2*cm])
    t.setStyle(_table_style_default(colors.HexColor("#534AB7")))
    story.append(t)
    story.append(Spacer(1, 0.5*cm))

    story.append(Paragraph(
        "Conformément aux usages bancaires et à l'article 410 bis du Code de commerce, lorsque la provision "
        "est disponible, la banque réserve le montant correspondant jusqu'à régularisation.<br/><br/>"
        "Nous vous prions de bien vouloir vous présenter auprès de nos services dans un délai de <b>cinq (5) jours ouvrables</b> "
        "afin de <b>régulariser la forme du/des titre(s) ou procéder à son/leur remplacement</b> (par un nouveau chèque régulier, "
        "virement bancaire ou règlement en espèces contre restitution du titre initial).<br/><br/>"
        "À défaut de régularisation dans ce délai, nous nous verrons contraints d'engager les démarches de recouvrement appropriées.",
        styles["Body"],
    ))
    story.append(Spacer(1, 0.9*cm))
    story.append(Paragraph(f"<b>Direction Recouvrement — {soc}</b>", style_right))
    story.append(Spacer(1, 1.0*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY_L))
    story.append(Paragraph(
        "Document généré automatiquement — Avis de régularisation pour vice de forme (Papillon de rejet).",
        styles["Legal"],
    ))
    doc.build(story)


def bordereau_remise_caisse(remise_id: int, output_path: str):
    """Génère le bordereau PDF officiel d'une remise en caisse validée."""
    rem = dao.get_remise_caisse_detail(remise_id)
    if not rem:
        raise ValueError(f"Remise en caisse #{remise_id} introuvable.")

    soc = dao.get_param("raison_sociale_societe", "Société") or "Société"
    mf = dao.get_param("matricule_fiscal", "") or ""
    styles = _base_styles()

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=1.8*cm, rightMargin=1.8*cm, topMargin=1.8*cm, bottomMargin=2*cm,
    )
    story: list[Flowable] = []
    story.append(_header_table(soc, mf))
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph(f"BORDEREAU DE REMISE EN CAISSE N° RC-{rem['id']:04d}", styles["TitleMain"]))
    story.append(Spacer(1, 0.3*cm))

    info = Table([
        [
            Paragraph(f"<b>Agent :</b> {rem.get('agent_nom') or '—'}", styles["Body"]),
            Paragraph(f"<b>Date remise :</b> {fmt_dt(rem.get('date_remise'))}", styles["Body"]),
            Paragraph(f"<b>Nb paiements :</b> {rem.get('nb_paiements', 0)}", styles["Body"]),
        ]
    ], colWidths=[6.2*cm, 5.6*cm, 5.6*cm])
    info.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), GREEN_L),
        ("GRID", (0, 0), (-1, -1), 0.5, GREEN),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(info)
    story.append(Spacer(1, 0.5*cm))

    data = [["#", "Date", "Dossier", "Débiteur", "Mode", "Montant"]]
    for idx, p in enumerate(rem.get("paiements", []), 1):
        data.append([
            str(idx),
            fmt_dt(p.get("date_paiement")),
            p.get("numero_dossier") or "",
            p.get("raison_sociale") or "",
            p.get("mode_paiement") or "",
            fmt_money(p.get("montant_verse") or 0),
        ])
    data.append(["", "", "", "", "TOTAL REMIS", fmt_money(rem.get("montant_total") or 0)])
    t = Table(data, colWidths=[1.0*cm, 2.3*cm, 2.8*cm, 5.5*cm, 2.8*cm, 3.0*cm])
    t.setStyle(_table_style_default(GREEN))
    story.append(t)
    story.append(Spacer(1, 1.0*cm))

    sig = Table([[
        Paragraph("<b>Signature de l'Agent remettant</b>", styles["Body"]),
        Paragraph("<b>Visa Caisse / Direction</b>", styles["Body"]),
    ]], colWidths=[8.7*cm, 8.7*cm])
    sig.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story.append(sig)
    doc.build(story)


def build_pv_inventaire_html(inventaire_id: int) -> str:
    """Construit le PV d'inventaire physique A4 en HTML (pour aperçu / impression)."""
    from html import escape
    inv = dao.get_inventaire(inventaire_id)
    if not inv:
        raise ValueError(f"Inventaire #{inventaire_id} introuvable.")
    st = dao.get_inventaire_stats(inventaire_id)
    lignes = dao.list_inventaire_lignes(inventaire_id)
    manquants = [l for l in lignes if l["statut_ligne"] == "attendu"]
    mal_classes = [l for l in lignes if l["statut_ligne"] == "mal_classe"]
    inconnus = [l for l in lignes if l["statut_ligne"] == "inconnu"]

    soc = escape(str(dao.get_param("raison_sociale_societe", "Société") or "Société"))
    mf = escape(str(dao.get_param("matricule_fiscal", "") or ""))
    mf_line = f"<div style='font-size:9pt;color:#555;'>MF : {mf}</div>" if mf else ""

    def _rows_table(title: str, color: str, items: list[dict], show_notes: bool = False) -> str:
        if not items:
            return ""
        trs = []
        for it in items:
            extra = escape(str(it.get("notes") or "")) if show_notes else escape(str(it.get("emplacement_attendu") or "—"))
            trs.append(
                "<tr>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(str(it.get('numero_scanne') or ''))}</td>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(str(it.get('numero_dossier') or '—'))}</td>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(str(it.get('raison_sociale') or '—'))}</td>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(str(it.get('banque') or '—'))}</td>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;text-align:right;'>{escape(fmt_money(it.get('montant') or 0)) if it.get('montant') else '—'}</td>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;'>{extra}</td>"
                "</tr>"
            )
        col_last = "Observation" if show_notes else "Empl. attendu"
        return (
            f"<h3 style='color:{color};font-size:11pt;margin:14px 0 6px 0;'>{title} ({len(items)})</h3>"
            "<table width='100%' cellspacing='0' cellpadding='0' style='border-collapse:collapse;font-size:8.8pt;'>"
            f"<thead><tr style='background:{color};color:white;'>"
            "<th align='left' style='padding:6px 7px;'>N° Chèque</th>"
            "<th align='left' style='padding:6px 7px;'>Dossier</th>"
            "<th align='left' style='padding:6px 7px;'>Débiteur</th>"
            "<th align='left' style='padding:6px 7px;'>Banque</th>"
            "<th align='right' style='padding:6px 7px;'>Montant</th>"
            f"<th align='left' style='padding:6px 7px;'>{col_last}</th>"
            "</tr></thead><tbody>" + "".join(trs) + "</tbody></table>"
        )

    ecarts_html = (
        _rows_table("❌ Chèques manquants (non pointés)", "#A32D2D", manquants)
        + _rows_table("🔀 Chèques mal classés / déplacés", "#854F0B", mal_classes, show_notes=True)
        + _rows_table("🆕 Chèques physiques inconnus en base", "#534AB7", inconnus, show_notes=True)
    )
    if not ecarts_html:
        ecarts_html = (
            "<div style='background:#E1F5EE;border:1px solid #0F6E56;border-radius:6px;"
            "padding:10px 14px;color:#0F6E56;font-weight:600;margin-top:12px;'>"
            "✅ Aucun écart constaté : 100 % des chèques attendus ont été pointés physiquement."
            "</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"></head>
<body style="font-family:'Segoe UI',Arial,sans-serif;font-size:10pt;color:#1A1A2E;line-height:1.45;">
  <table width="100%" cellspacing="0" cellpadding="0" style="border-bottom:2px solid #0F6E56;padding-bottom:8px;margin-bottom:12px;">
    <tr>
      <td><div style="font-size:13pt;font-weight:700;color:#0F6E56;">{soc}</div>{mf_line}</td>
      <td align="right" style="font-size:9pt;color:#555;">Édité le {date.today().strftime('%d/%m/%Y')}</td>
    </tr>
  </table>

  <h2 style="text-align:center;color:#1A1A2E;font-size:13pt;margin:10px 0 12px 0;">
    PROCÈS-VERBAL D'INVENTAIRE PHYSIQUE DES CHÈQUES N° INV-{inv['id']:04d}
  </h2>

  <table width="100%" cellspacing="0" cellpadding="6" style="background:#F8F9FA;border:1px solid #DDD;border-radius:6px;font-size:9.5pt;margin-bottom:12px;">
    <tr>
      <td><b>Session :</b> {escape(str(inv.get('nom') or ''))}</td>
      <td><b>Périmètre :</b> {escape(str(inv.get('scope_type') or ''))} ({escape(str(inv.get('scope_valeur') or 'Tous'))})</td>
      <td><b>Statut :</b> {escape(str(inv.get('statut') or ''))}</td>
    </tr>
    <tr>
      <td><b>Agent :</b> {escape(str(inv.get('agent_nom') or '—'))}</td>
      <td><b>Début :</b> {escape(fmt_dt(inv.get('date_debut')))}</td>
      <td><b>Clôture :</b> {escape(fmt_dt(inv.get('date_fin')) if inv.get('date_fin') else 'En cours')}</td>
    </tr>
  </table>

  <table width="100%" cellspacing="0" cellpadding="8" style="border-collapse:collapse;text-align:center;font-size:9.5pt;margin-bottom:12px;">
    <tr>
      <td style="border:1px solid #DDD;background:#E1F5EE;color:#0F6E56;"><b>Présents</b><br>{st['present_nb']} / {st['attendus']} ({st['taux_conformite']:.1f} %)<br><span style="font-size:8.5pt;">{escape(fmt_money(st['present_mt']))}</span></td>
      <td style="border:1px solid #DDD;background:#FCEBEB;color:#A32D2D;"><b>Manquants</b><br>{st['manquant_nb']}<br><span style="font-size:8.5pt;">{escape(fmt_money(st['manquant_mt']))}</span></td>
      <td style="border:1px solid #DDD;background:#FAEEDA;color:#854F0B;"><b>Mal classés</b><br>{st['mal_classe_nb']}<br><span style="font-size:8.5pt;">{escape(fmt_money(st['mal_classe_mt']))}</span></td>
      <td style="border:1px solid #DDD;background:#EEEDFE;color:#534AB7;"><b>Inconnus</b><br>{st['inconnu_nb']}</td>
    </tr>
  </table>

  {ecarts_html}

  <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:38px;">
    <tr>
      <td align="center" width="50%"><b>Signature de l'Agent inventaire</b><br><br><br>__________________________</td>
      <td align="center" width="50%"><b>Visa Direction / Contrôle</b><br><br><br>__________________________</td>
    </tr>
  </table>
</body></html>"""






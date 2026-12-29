"""
reports/courriers_generator.py — Modèles de courriers A4 (HTML pour aperçu / impression)
pour Débiteur, Huissier notaire, Avocat et Banque (Chèques & Traites — Tunisie).
"""
from __future__ import annotations
from datetime import date, datetime
from html import escape

import core.dao as dao
from reports.pdf_generator import fmt_money, fmt_dt


def _soc_header_html() -> tuple[str, str]:
    soc = escape(str(dao.get_param("raison_sociale_societe", "Société") or "Société"))
    mf = escape(str(dao.get_param("matricule_fiscal", "") or ""))
    mf_line = f"<div style='font-size:9pt;color:#555;'>Matricule Fiscal : {mf}</div>" if mf else ""
    hdr = f"""
    <table width="100%" cellspacing="0" cellpadding="0"
           style="border-bottom:2px solid #0F6E56;padding-bottom:8px;margin-bottom:14px;">
      <tr>
        <td><div style="font-size:13pt;font-weight:700;color:#0F6E56;">{soc}</div>{mf_line}</td>
        <td align="right" style="font-size:9.5pt;color:#555;">Tunis, le {date.today().strftime('%d/%m/%Y')}</td>
      </tr>
    </table>"""
    return soc, hdr


def _wrap_a4(body_html: str) -> str:
    return (
        '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"></head>'
        '<body style="font-family:\'Segoe UI\',Arial,sans-serif;font-size:10pt;'
        'color:#1A1A2E;line-height:1.5;">'
        f"{body_html}</body></html>"
    )


def _unpaid_effets(dossier_id: int, only_type: str | None = None) -> tuple[dict, list[dict]]:
    dos = dao.get_dossier(dossier_id)
    if not dos:
        raise ValueError("Dossier introuvable.")
    chqs = [
        c for c in dao.list_cheques(dossier_id)
        if c.get("statut_cheque") not in ("regle", "irrecouvrables")
    ]
    if only_type:
        chqs = [c for c in chqs if (c.get("type_effet") or "cheque").strip().lower() == only_type]
    return dos, chqs


def _effets_table_html(effets: list[dict], header_bg: str = "#0F6E56", show_motif: bool = True) -> tuple[str, float]:
    rows = []
    total = 0.0
    for c in effets:
        reste = max(
            0.0,
            float(c.get("montant") or 0)
            - float(c.get("montant_rembourse") or 0)
            - float(c.get("remise_principal") or 0),
        )
        total += reste
        is_tr = (c.get("type_effet") or "cheque").strip().lower() == "traite"
        typ = "Traite" if is_tr else "Chèque"
        dt_val = c.get("date_echeance") if is_tr and c.get("date_echeance") else c.get("date_cheque")
        motif_td = (
            f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(str(c.get('motif_refus') or '—'))}</td>"
            if show_motif else ""
        )
        rows.append(
            "<tr>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;'>{typ}</td>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;font-weight:600;'>{escape(str(c.get('numero_cheque') or ''))}</td>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(str(c.get('banque') or ''))}</td>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(fmt_dt(dt_val))}</td>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;text-align:right;font-weight:600;'>{escape(fmt_money(reste))}</td>"
            f"{motif_td}</tr>"
        )
    colspan = 4
    motif_th = f"<th align='left' style='padding:6px 7px;border:1px solid {header_bg};'>Motif</th>" if show_motif else ""
    motif_ft = "<td style='padding:6px 7px;border:1px solid #DDD;'></td>" if show_motif else ""
    rows.append(
        "<tr style='background:#F4F6F8;font-weight:700;'>"
        f"<td colspan='{colspan}' style='padding:6px 7px;border:1px solid #DDD;'>TOTAL PRINCIPAL IMPAYÉ</td>"
        f"<td style='padding:6px 7px;border:1px solid #DDD;text-align:right;color:{header_bg};'>{escape(fmt_money(total))}</td>"
        f"{motif_ft}</tr>"
    )
    tbl = (
        "<table width='100%' cellspacing='0' cellpadding='0' "
        "style='border-collapse:collapse;margin:12px 0;font-size:9pt;'>"
        f"<thead><tr style='background:{header_bg};color:white;'>"
        f"<th align='left' style='padding:6px 7px;border:1px solid {header_bg};'>Type</th>"
        f"<th align='left' style='padding:6px 7px;border:1px solid {header_bg};'>N° Titre</th>"
        f"<th align='left' style='padding:6px 7px;border:1px solid {header_bg};'>Banque</th>"
        f"<th align='left' style='padding:6px 7px;border:1px solid {header_bg};'>Date / Éch.</th>"
        f"<th align='right' style='padding:6px 7px;border:1px solid {header_bg};'>Solde dû</th>"
        f"{motif_th}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )
    return tbl, round(total, 3)


def _decompte_creance_html(dos: dict, effets: list[dict], principal: float) -> str:
    interets = float(dos.get("interets_courus") or 0)
    try:
        frais_u = float(dao.get_param("frais_bancaires_defaut", 10.0) or 10.0)
    except Exception:
        frais_u = 10.0
    frais_bq = round(len(effets) * frais_u, 3)
    frais_prot = round(sum(float(c.get("frais_protet") or 0) for c in effets), 3)
    total_du = round(principal + interets + frais_bq + frais_prot, 3)
    prot_row = (
        f"<tr><td style='padding:5px 8px;border:1px solid #DDD;'>Frais de protêt / huissier</td>"
        f"<td style='padding:5px 8px;border:1px solid #DDD;text-align:right;'>{escape(fmt_money(frais_prot))}</td></tr>"
        if frais_prot > 0 else ""
    )
    return f"""
    <table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;margin:10px 0;font-size:9.3pt;">
      <tr><td style="padding:5px 8px;border:1px solid #DDD;">Principal impayé</td>
          <td style="padding:5px 8px;border:1px solid #DDD;text-align:right;">{escape(fmt_money(principal))}</td></tr>
      <tr><td style="padding:5px 8px;border:1px solid #DDD;">Intérêts légaux courus (taux BCT {float(dos.get('taux_interet') or 8):.2f} %/an)</td>
          <td style="padding:5px 8px;border:1px solid #DDD;text-align:right;">{escape(fmt_money(interets))}</td></tr>
      <tr><td style="padding:5px 8px;border:1px solid #DDD;">Frais bancaires de retour ({len(effets)} titre(s))</td>
          <td style="padding:5px 8px;border:1px solid #DDD;text-align:right;">{escape(fmt_money(frais_bq))}</td></tr>
      {prot_row}
      <tr style="background:#FCEBEB;font-weight:700;color:#A32D2D;">
          <td style="padding:7px 8px;border:1px solid #DDD;">TOTAL CRÉANCE EXIGIBLE</td>
          <td style="padding:7px 8px;border:1px solid #DDD;text-align:right;">{escape(fmt_money(total_du))}</td></tr>
    </table>"""


# ── 1. DÉBITEUR — Mise en demeure Chèque impayé (CNP / Loi 2024-41) ──────────
def build_mdm_cheque_html(dossier_id: int) -> str:
    dos, chqs = _unpaid_effets(dossier_id, only_type="cheque")
    if not chqs:
        raise ValueError("Aucun chèque impayé dans ce dossier.")
    soc, hdr = _soc_header_html()
    tbl, principal = _effets_table_html(chqs, header_bg="#A32D2D")
    decompte = _decompte_creance_html(dos, chqs, principal)
    has_penal = any(float(c.get("montant") or 0) > 5000 for c in chqs)
    loi_dt = str(dao.get_param("date_entree_loi_2024", "2025-02-02") or "2025-02-02")[:10]
    nb_pre = sum(1 for c in chqs if str(c.get("date_cheque") or "")[:10] < loi_dt)
    nb_post = len(chqs) - nb_pre
    if nb_pre and nb_post:
        regime_txt = f"Mixte : {nb_pre} ancien(s) chèque(s) (< 02/02/2025) et {nb_post} nouveau(x) chèque(s) (Loi n° 2024-41)"
    elif nb_post:
        regime_txt = "Nouveau régime Loi n° 2024-41 (chèque(s) émis à compter du 02/02/2025)"
    else:
        regime_txt = "Ancien régime (< 02/02/2025) avec application des dispositions transitoires de la Loi n° 2024-41"
    voie = (
        "les poursuites judiciaires civiles et pénales prévues par le Code de commerce et la Loi n° 2024-41"
        if has_penal
        else "les procédures judiciaires civiles de recouvrement (injonction de payer, saisie conservatoire — Loi n° 2024-41)"
    )
    body = f"""
    {hdr}
    <h2 style="text-align:center;color:#A32D2D;font-size:13pt;margin:10px 0 14px 0;">
      MISE EN DEMEURE DE PAYER — CHÈQUE(S) IMPAYÉ(S) (LRAR)
    </h2>
    <div style="background:#F8F9FA;border:1px solid #DDD;border-radius:6px;padding:10px 12px;margin-bottom:14px;">
      <b>Destinataire :</b> {escape(str(dos.get('raison_sociale') or ''))}<br>
      <b>Dossier N° :</b> {escape(str(dos.get('numero_dossier') or ''))}
      {(' · <b>Tél :</b> ' + escape(str(dos['telephone']))) if dos.get('telephone') else ''}
      {('<br><b>Adresse :</b> ' + escape(str(dos['adresse']))) if dos.get('adresse') else ''}
    </div>
    <p><b>Objet :</b> Dernier avis avant poursuites judiciaires — Règlement de chèque(s) impayé(s)<br>
    <b>Régime applicable :</b> {escape(regime_txt)}</p>
    <p>Madame, Monsieur,<br><br>
    Malgré nos relances, le(s) chèque(s) ci-dessous émis à notre ordre demeure(nt) impayé(s) à ce jour :</p>
    {tbl}
    <p><b>Décompte arrêté à la date du {date.today().strftime('%d/%m/%Y')} :</b></p>
    {decompte}
    <p>Par la présente, nous vous mettons formellement en demeure de régler la somme totale exigible dans un délai
    impératif de <b>huit (8) jours</b> à compter de la réception de ce courrier (par virement, espèces ou chèque certifié).</p>
    <p>À défaut de règlement ou de prise de contact en vue d'une conciliation amiable dans ce délai, nous transmettrons
    immédiatement le dossier à notre conseil afin d'engager <b>{voie}</b>, tous frais et dépens restant à votre charge.</p>
    <div style="text-align:right;margin-top:30px;font-weight:700;">Direction Recouvrement — {soc}</div>
    """
    return _wrap_a4(body)


# ── 2. DÉBITEUR — Protocole d'accord amiable / Échéancier ────────────────────
def build_protocole_amiable_html(dossier_id: int) -> str:
    dos, effets = _unpaid_effets(dossier_id)
    if not effets:
        raise ValueError("Aucun titre impayé dans ce dossier.")
    soc, hdr = _soc_header_html()
    tbl, principal = _effets_table_html(effets, header_bg="#0F6E56", show_motif=False)
    echeances = dao.list_echeances(dossier_id)
    if echeances:
        erows = []
        for idx, e in enumerate(echeances, 1):
            erows.append(
                "<tr>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;'>Échéance #{idx}</td>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(fmt_dt(e.get('date_echeance')))}</td>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;text-align:right;font-weight:600;'>{escape(fmt_money(e.get('montant_du') or 0))}</td>"
                f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(str(e.get('mode_paiement') or 'Espèces / Virement'))}</td>"
                "</tr>"
            )
        ech_html = (
            "<table width='100%' cellspacing='0' cellpadding='0' style='border-collapse:collapse;margin:10px 0;font-size:9pt;'>"
            "<thead><tr style='background:#185FA5;color:white;'>"
            "<th align='left' style='padding:6px 7px;'>N°</th>"
            "<th align='left' style='padding:6px 7px;'>Date d'échéance</th>"
            "<th align='right' style='padding:6px 7px;'>Montant à verser</th>"
            "<th align='left' style='padding:6px 7px;'>Mode</th>"
            f"</tr></thead><tbody>{''.join(erows)}</tbody></table>"
        )
    else:
        ech_html = (
            "<p style='background:#F8F9FA;border:1px dashed #BBB;padding:10px;'>"
            "<b>Modalités convenues :</b> _______________________________________________________________<br>"
            "___________________________________________________________________________________________</p>"
        )

    body = f"""
    {hdr}
    <h2 style="text-align:center;color:#0F6E56;font-size:13pt;margin:10px 0 14px 0;">
      PROTOCOLE D'ACCORD AMIABLE &amp; RECONNAISSANCE DE DETTE
    </h2>
    <p><b>Entre les soussignés :</b><br>
    1. <b>{soc}</b>, ci-après dénommée « le Créancier » ;<br>
    2. <b>{escape(str(dos.get('raison_sociale') or ''))}</b>
    {(' (MF/CIN : ' + escape(str(dos.get('matricule_fiscal') or dos.get('cin'))) + ')') if (dos.get('matricule_fiscal') or dos.get('cin')) else ''},
    Dossier N° <b>{escape(str(dos.get('numero_dossier') or ''))}</b>, ci-après dénommé(e) « le Débiteur ».</p>
    <p><b>Article 1 — Reconnaissance de dette :</b> Le Débiteur reconnaît devoir au Créancier la somme en principal de
    <b>{escape(fmt_money(principal))}</b> au titre des effets impayés suivants :</p>
    {tbl}
    <p><b>Article 2 — Échéancier de règlement :</b> Le Débiteur s'engage irrévocablement à apurer sa dette selon
    l'échéancier ci-dessous :</p>
    {ech_html}
    <p><b>Article 3 — Clause de déchéance du terme :</b> Le non-paiement d'une seule échéance à sa date convenue entraînera
    de plein droit la déchéance du terme et l'exigibilité immédiate de la totalité du solde restant dû, majoré des
    intérêts légaux et frais, autorisant le Créancier à reprendre immédiatement les poursuites judiciaires.</p>
    <p><b>Article 4 — Restitution des titres :</b> Les originaux des effets seront restitués au Débiteur contre paiement
    intégral et encaissement effectif des sommes dues.</p>
    <p>Fait en deux exemplaires originaux à Tunis, le {date.today().strftime('%d/%m/%Y')}.</p>
    <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:26px;">
      <tr>
        <td align="center" width="50%"><b>Pour le Créancier ({soc})</b><br><br><br>_________________________</td>
        <td align="center" width="50%"><b>Le Débiteur</b><br><i>« Lu et approuvé, bon pour accord »</i><br><br>_________________________</td>
      </tr>
    </table>
    """
    return _wrap_a4(body)


# ── 3. HUISSIER NOTAIRE — Demande de signification / Sommation / Protêt ──────
def build_demande_huissier_html(dossier_id: int) -> str:
    dos, effets = _unpaid_effets(dossier_id)
    if not effets:
        raise ValueError("Aucun titre impayé dans ce dossier.")
    soc, hdr = _soc_header_html()
    tbl, principal = _effets_table_html(effets, header_bg="#1A1A2E")
    decompte = _decompte_creance_html(dos, effets, principal)
    has_tr = any((c.get("type_effet") or "cheque").strip().lower() == "traite" for c in effets)
    has_chq = any((c.get("type_effet") or "cheque").strip().lower() == "cheque" for c in effets)
    huissier = next((c.get("huissier_nom") for c in effets if c.get("huissier_nom")), "") or "Maître l'Huissier Notaire"

    actes = []
    if has_chq:
        actes.append("Signification de sommation de payer / avis de non-paiement sur chèque(s) impayé(s) (art. 410 ter C.com)")
    if has_tr:
        actes.append("Dressage de protêt faute de paiement et/ou sommation sur traite(s) (art. 316 C.com)")

    body = f"""
    {hdr}
    <h2 style="text-align:center;color:#1A1A2E;font-size:13pt;margin:10px 0 14px 0;">
      RÉQUISITION D'HUISSIER NOTAIRE — SIGNIFICATION / SOMMATION / PROTÊT
    </h2>
    <p><b>À l'attention de :</b> {escape(str(huissier))}</p>
    <div style="background:#F8F9FA;border:1px solid #DDD;border-radius:6px;padding:10px 12px;margin-bottom:12px;">
      <b>Partie requise (Débiteur) :</b> {escape(str(dos.get('raison_sociale') or ''))}<br>
      <b>Dossier N° :</b> {escape(str(dos.get('numero_dossier') or ''))}
      {(' · <b>MF/CIN :</b> ' + escape(str(dos.get('matricule_fiscal') or dos.get('cin')))) if (dos.get('matricule_fiscal') or dos.get('cin')) else ''}
      {(' · <b>Tél :</b> ' + escape(str(dos['telephone']))) if dos.get('telephone') else ''}
      {('<br><b>Adresse :</b> ' + escape(str(dos['adresse']))) if dos.get('adresse') else '<br><b>Adresse :</b> ___________________________'}
    </div>
    <p>Maître,<br><br>
    Nous avons l'honneur de vous confier le(s) titre(s) impayé(s) ci-après aux fins de procéder dans les meilleurs
    délais aux actes suivants :</p>
    <ul>{''.join(f'<li><b>{a}</b></li>' for a in actes)}</ul>
    {tbl}
    {decompte}
    <p>Vous trouverez ci-joint les pièces originales nécessaires à l'établissement de votre procès-verbal.
    Nous vous remercions de bien vouloir nous transmettre une copie de l'acte signifié dès son exécution.</p>
    <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:26px;">
      <tr>
        <td align="center" width="50%"><b>Cachet &amp; Signature ({soc})</b><br><br><br>_________________________</td>
        <td align="center" width="50%"><b>Accusé de réception — Huissier Notaire</b><br><br><br>_________________________</td>
      </tr>
    </table>
    """
    return _wrap_a4(body)


# ── 4. AVOCAT — Lettre de transmission & Bordereau de pièces ─────────────────
def build_transmission_avocat_html(dossier_id: int) -> str:
    dos, effets = _unpaid_effets(dossier_id)
    if not effets:
        raise ValueError("Aucun titre impayé dans ce dossier.")
    soc, hdr = _soc_header_html()
    tbl, principal = _effets_table_html(effets, header_bg="#185FA5")
    decompte = _decompte_creance_html(dos, effets, principal)
    avocat = dos.get("avocat_nom") or "Maître (Conseil juridique)"
    tribunal = dos.get("tribunal") or "Tribunal compétent"

    pieces = [
        f"Originaux des {len(effets)} titre(s) impayé(s) listés ci-dessus",
        "Certificat(s) de Non-Paiement (CNP / ANR) / Papillon(s) de rejet bancaire",
        "Copie(s) des mises en demeure / protêt / PV d'huissier notaire (le cas échéant)",
        "Copie du bon de commande / facture / relevé de compte client",
    ]
    body = f"""
    {hdr}
    <h2 style="text-align:center;color:#185FA5;font-size:13pt;margin:10px 0 14px 0;">
      TRANSMISSION DE DOSSIER CONTENTIEUX &amp; BORDEREAU DE PIÈCES — AVOCAT
    </h2>
    <p><b>À l'attention de :</b> {escape(str(avocat))}<br>
    <b>Juridiction envisagée :</b> {escape(str(tribunal))}</p>
    <div style="background:#EBF5FB;border:1px solid #B5D4F4;border-radius:6px;padding:10px 12px;margin-bottom:12px;">
      <b>Dossier N° :</b> {escape(str(dos.get('numero_dossier') or ''))} &nbsp;·&nbsp;
      <b>Débiteur :</b> {escape(str(dos.get('raison_sociale') or ''))}<br>
      <b>MF / CIN :</b> {escape(str(dos.get('matricule_fiscal') or dos.get('cin') or '—'))} &nbsp;·&nbsp;
      <b>Tél :</b> {escape(str(dos.get('telephone') or '—'))} &nbsp;·&nbsp;
      <b>Adresse :</b> {escape(str(dos.get('adresse') or '—'))}
    </div>
    <p>Maître,<br><br>
    Nous vous confions par la présente le recouvrement judiciaire de notre créance à l'encontre du débiteur susnommé,
    avec mandat d'engager toute procédure utile (injonction de payer, saisie conservatoire, recours civil ou pénal
    conformément à la Loi n° 2024-41 et au Code de commerce).</p>
    {tbl}
    {decompte}
    <p><b>Bordereau des pièces remises :</b></p>
    <ul>{''.join(f'<li>☐ {p}</li>' for p in pieces)}</ul>
    <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:26px;">
      <tr>
        <td align="center" width="50%"><b>Pour {soc}</b><br><br><br>_________________________</td>
        <td align="center" width="50%"><b>Reçu les pièces — Cachet de l'Avocat</b><br><br><br>_________________________</td>
      </tr>
    </table>
    """
    return _wrap_a4(body)


# ── 5. BANQUE — Demande de délivrance de CNP (ANR) après préavis BCT ─────────
def build_demande_banque_cnp_html(dossier_id: int) -> str:
    dos, chqs = _unpaid_effets(dossier_id, only_type="cheque")
    cnp_chqs = [c for c in chqs if dao.classify_motif_rejet(c.get("motif_refus"))["doc_type"] == "cnp"]
    if not cnp_chqs:
        cnp_chqs = chqs
    if not cnp_chqs:
        raise ValueError("Aucun chèque impayé dans ce dossier.")
    soc, hdr = _soc_header_html()
    banques = sorted({str(c.get("banque") or "").strip() for c in cnp_chqs if c.get("banque")})
    bq_txt = ", ".join(banques) if banques else "Monsieur le Directeur d'Agence"

    rows = []
    for c in cnp_chqs:
        dp = str(c.get("date_presentation") or "")[:10]
        fin_str = "—"
        if dp:
            try:
                fin_str = dao.add_business_days(datetime.strptime(dp, "%Y-%m-%d").date(), 7).strftime("%d/%m/%Y")
            except ValueError:
                pass
        rows.append(
            "<tr>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;font-weight:600;'>{escape(str(c.get('numero_cheque') or ''))}</td>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(str(c.get('banque') or ''))}</td>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;text-align:right;'>{escape(fmt_money(c.get('montant') or 0))}</td>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(fmt_dt(dp) if dp else fmt_dt(c.get('date_cheque')))}</td>"
            f"<td style='padding:5px 7px;border:1px solid #DDD;'>{escape(fin_str)}</td>"
            "</tr>"
        )
    tbl = (
        "<table width='100%' cellspacing='0' cellpadding='0' style='border-collapse:collapse;margin:12px 0;font-size:9pt;'>"
        "<thead><tr style='background:#854F0B;color:white;'>"
        "<th align='left' style='padding:6px 7px;'>N° Chèque</th>"
        "<th align='left' style='padding:6px 7px;'>Banque tirée</th>"
        "<th align='right' style='padding:6px 7px;'>Montant</th>"
        "<th align='left' style='padding:6px 7px;'>Présentation</th>"
        "<th align='left' style='padding:6px 7px;'>Fin préavis BCT (7 j ouvr.)</th>"
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )

    body = f"""
    {hdr}
    <h2 style="text-align:center;color:#854F0B;font-size:13pt;margin:10px 0 14px 0;">
      DEMANDE DE DÉLIVRANCE DE CERTIFICAT DE NON-PAIEMENT (CNP / ANR)
    </h2>
    <p><b>À l'attention de :</b> Monsieur le Directeur d'Agence — <b>{escape(bq_txt)}</b><br>
    <b>Tireur (Débiteur) :</b> {escape(str(dos.get('raison_sociale') or ''))} &nbsp;·&nbsp;
    <b>Dossier :</b> {escape(str(dos.get('numero_dossier') or ''))}</p>
    <p>Monsieur le Directeur,<br><br>
    Conformément aux dispositions de l'article 410 ter du Code de commerce tunisien et aux circulaires de la
    <b>Banque Centrale de Tunisie (BCT)</b>, nous vous prions de bien vouloir nous délivrer le(s)
    <b>Certificat(s) de Non-Paiement (CNP / Attestation de Non-Règlement)</b> relatif(s) au(x) chèque(s) impayé(s)
    ci-dessous, dont le délai légal de régularisation de 7 jours ouvrables est arrivé à expiration :</p>
    {tbl}
    <p>Ces documents nous sont indispensables afin de préserver nos droits et d'engager les recours légaux
    conformément à la réglementation en vigueur.</p>
    <p>Dans l'attente de votre diligence, veuillez agréer, Monsieur le Directeur, l'expression de nos salutations distinguées.</p>
    <div style="text-align:right;margin-top:30px;font-weight:700;">Direction Financière &amp; Recouvrement — {soc}</div>
    """
    return _wrap_a4(body)


# ── 6. BANQUE — Demande de suivi ARP / Encaissement ou Restitution ───────────
def build_demande_banque_arp_html(dossier_id: int) -> str:
    dos, chqs = _unpaid_effets(dossier_id, only_type="cheque")
    arp_chqs = [c for c in chqs if c.get("arp_recue")]
    target = arp_chqs if arp_chqs else chqs
    if not target:
        raise ValueError("Aucun chèque impayé dans ce dossier.")
    soc, hdr = _soc_header_html()
    banques = sorted({str(c.get("banque") or "").strip() for c in target if c.get("banque")})
    bq_txt = ", ".join(banques) if banques else "Monsieur le Directeur d'Agence"
    tbl, _ = _effets_table_html(target, header_bg="#1A5276", show_motif=True)
    objet = (
        "Encaissement suite à Attestation de Reconstitution de Provision (ARP)"
        if arp_chqs
        else "Demande de sort / suivi ARP ou restitution de titre(s) impayé(s)"
    )
    body = f"""
    {hdr}
    <h2 style="text-align:center;color:#1A5276;font-size:13pt;margin:10px 0 14px 0;">
      COURRIER BANQUE — SUIVI ARP / ENCAISSEMENT / RESTITUTION
    </h2>
    <p><b>À l'attention de :</b> Monsieur le Directeur d'Agence — <b>{escape(bq_txt)}</b><br>
    <b>Objet :</b> {objet}<br>
    <b>Tireur :</b> {escape(str(dos.get('raison_sociale') or ''))} &nbsp;·&nbsp;
    <b>Dossier :</b> {escape(str(dos.get('numero_dossier') or ''))}</p>
    <p>Monsieur le Directeur,<br><br>
    Nous vous prions de bien vouloir nous confirmer le sort bancaire (reconstitution de provision / ARP et mise en
    paiement, ou à défaut restitution des originaux accompagnés des pièces de rejet) concernant le(s) chèque(s) suivant(s) :</p>
    {tbl}
    <p>Nous restons à votre disposition pour toute présentation d'original ou pièce complémentaire nécessaire.</p>
    <div style="text-align:right;margin-top:30px;font-weight:700;">Direction Financière &amp; Recouvrement — {soc}</div>
    """
    return _wrap_a4(body)

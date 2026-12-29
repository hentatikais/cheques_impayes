"""
ui/tabs/dashboard_tab.py — Tableau de bord principal
"""
from __future__ import annotations
import logging
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QScrollArea, QFrame, QSizePolicy, QGridLayout
)
from PySide6.QtCore import Qt, QThread, Signal, QObject, QMargins
from PySide6.QtGui import QFont, QColor, QPainter
from PySide6.QtCharts import (
    QChart, QChartView, QPieSeries,
    QBarSeries, QBarSet, QBarCategoryAxis, QValueAxis,
)
from ui.font_helper import sans as _F

import core.dao as dao
from ui.widgets import (
    KpiCard, CardWithTitle, SectionTitle,
    PrimaryButton, SecondaryButton, fmt_dt, fmt_money,
    C_RED, C_AMBER, C_GREEN, C_BLUE, C_GRAY
)


def statut_badge_text(statut: str) -> str:
    m = {
        "impaye": "Impayé", "relance1": "1ère relance", "mdm": "MDM",
        "recouvrement": "SRC", "judiciaire": "Judiciaire",
        "amiable": "Amiable", "regle": "Réglé", "irrecouvrables": "Irrécouv."
    }
    return m.get(statut, statut)


class _Loader(QObject):
    done = Signal(dict, list, list, list)

    def run(self):
        stats    = dao.dashboard_stats()
        relances = dao.relances_urgentes()
        ech      = dao.echeances_semaine()
        esp      = dao.list_recent_especes(10)
        self.done.emit(stats, relances, ech, esp)


class DashboardTab(QWidget):
    open_cheques_filter = Signal(str, str)
    open_dossiers_filter = Signal(str)
    open_cheques_rejet_filter = Signal(str)
    open_dossier_id = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background:#F5F6FA;")

        container = QWidget()
        scroll.setWidget(container)
        self._scroll = scroll

        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.addWidget(scroll)

        self._lay = QVBoxLayout(container)
        self._lay.setContentsMargins(16, 12, 16, 14)
        self._lay.setSpacing(10)

        # ── Titre ───────────────────────────────────────────────────────
        title_row = QHBoxLayout()
        t = QLabel("Tableau de bord")
        t.setFont(_F(16,True))
        t.setStyleSheet("color:#1A1A2E;")
        title_row.addWidget(t)
        title_row.addStretch()
        btn_rapport = SecondaryButton("📊 Rapport mensuel (PDF)")
        btn_rapport.clicked.connect(self._export_rapport_mensuel)
        title_row.addWidget(btn_rapport)
        btn_refresh = SecondaryButton("↻ Actualiser")
        btn_refresh.clicked.connect(self.refresh)
        title_row.addWidget(btn_refresh)
        self._lay.addLayout(title_row)

        # ── Top Row : KPIs + Répartition (adaptatif à la largeur d'écran) ─
        self._top_box = QWidget()
        self._top_grid = QGridLayout(self._top_box)
        self._top_grid.setContentsMargins(0, 0, 0, 0)
        self._top_grid.setSpacing(10)

        self._kpi_widget = QWidget()
        self._kpi_grid = QGridLayout(self._kpi_widget)
        self._kpi_grid.setContentsMargins(0, 0, 0, 0)
        self._kpi_grid.setSpacing(8)
        self._kpi_creance      = KpiCard("Créance totale exigible",  "—", "", "#6B21A8")
        self._kpi_encours      = KpiCard("Encours principal",        "—", "", C_RED)
        self._kpi_encours_int  = KpiCard("Encours interne (non SRC)","—", "", "#1E40AF")
        self._kpi_recouvrement = KpiCard("En recouvrement (SRC)",    "—", "", C_AMBER)

        self._kpi_regle        = KpiCard("Récupéré (cumul)",         "—", "", C_GREEN)
        self._kpi_taux         = KpiCard("Taux recouvrement",        "—", "", C_GREEN)
        self._kpi_remises      = KpiCard("À remettre (Caisse/Bq)",   "—", "", "#D35400")
        self._kpi_irr          = KpiCard("Irrécouvrables",           "—", "", C_GRAY)

        self._kpi_impaye       = KpiCard("Impayés initiaux",         "—", "", C_RED)
        self._kpi_relance      = KpiCard("En relance / MDM",         "—", "", C_AMBER)
        self._kpi_amiable      = KpiCard("Accords amiables",         "—", "", C_BLUE)
        self._kpi_judiciaire   = KpiCard("Contentieux jud.",         "—", "", "#1A1A2E")

        self._kpi_list = [
            self._kpi_creance,     self._kpi_encours,     self._kpi_encours_int, self._kpi_recouvrement,
            self._kpi_regle,       self._kpi_taux,        self._kpi_remises,     self._kpi_irr,
            self._kpi_impaye,      self._kpi_relance,     self._kpi_amiable,     self._kpi_judiciaire,
        ]
        # Cartes KPI cliquables -> navigation directe vers la vue filtrée
        for card, sig_fn, tip in [
            (self._kpi_encours,      lambda: self.open_cheques_filter.emit("", "impaye"),          "Voir tous les chèques impayés"),
            (self._kpi_recouvrement, lambda: self.open_dossiers_filter.emit("recouvrement"),       "Voir les dossiers en recouvrement (SRC)"),
            (self._kpi_regle,        lambda: self.open_cheques_filter.emit("", "regle"),           "Voir les chèques réglés"),
            (self._kpi_irr,          lambda: self.open_cheques_filter.emit("", "irrecouvrables"),  "Voir les chèques irrécouvrables"),
            (self._kpi_impaye,       lambda: self.open_dossiers_filter.emit("impaye"),             "Voir les dossiers impayés"),
            (self._kpi_relance,      lambda: self.open_dossiers_filter.emit("relance1"),           "Voir les dossiers en relance"),
            (self._kpi_amiable,      lambda: self.open_dossiers_filter.emit("amiable"),            "Voir les dossiers en accord amiable"),
            (self._kpi_judiciaire,   lambda: self.open_dossiers_filter.emit("judiciaire"),         "Voir les dossiers judiciaires"),
            (self._kpi_remises,      self._open_remise_caisse,                                     "Ouvrir la remise en caisse"),
        ]:
            card.set_clickable(True, tip)
            card.clicked.connect(sig_fn)

        # ── Répartition statuts ─────────────────────────────────────────
        self._card_repartition = CardWithTitle("📊 Répartition par statut")
        self._card_repartition.setMinimumWidth(240)
        self._repartition_lay  = self._card_repartition.body()

        self._layout_mode = None
        self._apply_responsive_layout(1280)
        self._lay.addWidget(self._top_box)

        # ── Répartition pièces de rejet (CNP vs Papillon) ───────────────
        rejet_box = QFrame()
        rejet_box.setStyleSheet(
            "QFrame{background:white; border-radius:8px; border:1px solid #E5E7EB;}"
        )
        rejet_lay = QHBoxLayout(rejet_box)
        rejet_lay.setContentsMargins(12, 6, 12, 6)
        rejet_lay.setSpacing(14)
        self._lbl_rejet_cnp = SecondaryButton("📄 CNP (ANR) : —")
        self._lbl_rejet_cnp.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lbl_rejet_cnp.setStyleSheet(
            "QPushButton{background:#FCEBEB;color:#A32D2D;border:1px solid #F5C2C2;"
            "border-radius:6px;padding:4px 10px;font-weight:600;font-size:9pt;}"
            "QPushButton:hover{background:#FADBD8;}"
        )
        self._lbl_rejet_cnp.clicked.connect(lambda: self.open_cheques_rejet_filter.emit("cnp"))

        self._lbl_rejet_pap = SecondaryButton("📎 Papillon de rejet : —")
        self._lbl_rejet_pap.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lbl_rejet_pap.setStyleSheet(
            "QPushButton{background:#EEEDFE;color:#534AB7;border:1px solid #D3D0F9;"
            "border-radius:6px;padding:4px 10px;font-weight:600;font-size:9pt;}"
            "QPushButton:hover{background:#E0DDFD;}"
        )
        self._lbl_rejet_pap.clicked.connect(lambda: self.open_cheques_rejet_filter.emit("papillon"))

        self._lbl_rejet_oth = SecondaryButton("Non classés : —")
        self._lbl_rejet_oth.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lbl_rejet_oth.setStyleSheet(
            "QPushButton{background:#F1EFE8;color:#5F5E5A;border:1px solid #DDD;"
            "border-radius:6px;padding:4px 10px;font-size:8.5pt;}"
            "QPushButton:hover{background:#E7E4DA;}"
        )
        self._lbl_rejet_oth.clicked.connect(lambda: self.open_cheques_rejet_filter.emit("other"))
        lbl_rj_title = QLabel("<b>Impayés par rejet :</b>")
        lbl_rj_title.setStyleSheet("font-size:9pt; border:none;")
        rejet_lay.addWidget(lbl_rj_title)
        rejet_lay.addWidget(self._lbl_rejet_cnp)
        rejet_lay.addWidget(self._lbl_rejet_pap)
        rejet_lay.addWidget(self._lbl_rejet_oth)
        rejet_lay.addStretch()
        self._lay.addWidget(rejet_box)

        # ── Alerte légale ───────────────────────────────────────────────
        alert = QLabel(
            "⚖️  Rappel légal (Loi n° 2024-41) : présentation 8 jours (art. 372 C.com) · "
            "seuil pénal > 5 000 DT · prescription pénale 3 ans (art. 5 CPP) / civile 15 ans (art. 402 COC) · "
            "taux BCT 8 %/an"
        )
        alert.setWordWrap(True)
        alert.setStyleSheet(
            "background:#FAEEDA; color:#633806; border-radius:8px;"
            "border:1px solid #FAC775; padding:10px 14px; font-size:9pt;"
        )
        self._lay.addWidget(alert)

        # ── Alertes proactives dynamiques ───────────────────────────────
        self._alerts_box = QFrame()
        self._alerts_box.setStyleSheet(
            "QFrame{background:#FEF2F2; border-radius:8px; border:1px solid #FECACA;}"
        )
        alerts_row = QHBoxLayout(self._alerts_box)
        alerts_row.setContentsMargins(14, 8, 12, 8)
        alerts_row.setSpacing(10)
        self._lbl_alerts = QLabel("")
        self._lbl_alerts.setWordWrap(True)
        self._lbl_alerts.setStyleSheet(
            "color:#991B1B; font-size:9.5pt; font-weight:600; border:none; background:transparent;"
        )
        alerts_row.addWidget(self._lbl_alerts, 1)
        self._btn_alerts_go = SecondaryButton("Voir les titres →")
        self._btn_alerts_go.clicked.connect(self._on_alerts_click)
        alerts_row.addWidget(self._btn_alerts_go)
        self._alerts_box.setVisible(False)
        self._alerts_target_type = ""
        self._lay.addWidget(self._alerts_box)

        # ── Deux colonnes ───────────────────────────────────────────────
        cols = QHBoxLayout()
        cols.setSpacing(12)

        # Relances urgentes
        self._card_relances = CardWithTitle("🔔 Relances urgentes")
        self._relances_lay  = self._card_relances.body()
        cols.addWidget(self._card_relances, 6)

        # Échéances semaine
        self._card_ech = CardWithTitle("📅 Échéances — 7 prochains jours")
        self._ech_lay  = self._card_ech.body()
        cols.addWidget(self._card_ech, 4)

        self._lay.addLayout(cols)
 
        # Encaissements mensuels (6 derniers mois)
        self._card_mensuel = CardWithTitle("📈 Encaissements — 6 derniers mois")
        self._mensuel_lay = self._card_mensuel.body()
        self._lay.addWidget(self._card_mensuel)

        # Suivi Espèces
        self._card_especes = CardWithTitle("💰 Suivi des derniers paiements en espèces")
        esp_body = self._card_especes.body()
        
        btn_row_esp = QHBoxLayout()
        btn_row_esp.addStretch()
        btn_remise = PrimaryButton("📥 Valider remise en caisse")
        btn_remise.clicked.connect(self._open_remise_caisse)
        btn_row_esp.addWidget(btn_remise)
        esp_body.addLayout(btn_row_esp)
        
        self._especes_lay  = esp_body
        self._lay.addWidget(self._card_especes)
 


        self._lay.addStretch()

        self.refresh()

    # ────────────────────────────────────────────────────────────────────
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_responsive_layout(event.size().width())

    def _apply_responsive_layout(self, width: int):
        if width >= 1120:
            mode = ("wide", 4)
        elif width >= 820:
            mode = ("medium", 3)
        else:
            mode = ("narrow", 2)
        if mode == self._layout_mode:
            return
        self._layout_mode = mode
        kind, kpi_cols = mode

        # Réorganiser la grille des KPI
        for w in self._kpi_list:
            self._kpi_grid.removeWidget(w)
        for i, w in enumerate(self._kpi_list):
            self._kpi_grid.addWidget(w, i // kpi_cols, i % kpi_cols)
        for c in range(4):
            self._kpi_grid.setColumnStretch(c, 1 if c < kpi_cols else 0)

        # Réorganiser KPIs + Répartition (côte à côte si écran large, empilés sinon)
        self._top_grid.removeWidget(self._kpi_widget)
        self._top_grid.removeWidget(self._card_repartition)
        if kind == "wide":
            self._top_grid.addWidget(self._kpi_widget, 0, 0)
            self._top_grid.addWidget(self._card_repartition, 0, 1)
            self._top_grid.setColumnStretch(0, 7)
            self._top_grid.setColumnStretch(1, 3)
            self._card_repartition.setMaximumHeight(270)
        else:
            self._top_grid.addWidget(self._kpi_widget, 0, 0)
            self._top_grid.addWidget(self._card_repartition, 1, 0)
            self._top_grid.setColumnStretch(0, 1)
            self._top_grid.setColumnStretch(1, 0)
            self._card_repartition.setMaximumHeight(230)

    def _on_alerts_click(self):
        from PySide6.QtWidgets import QDialog, QMessageBox
        from ui.widgets import StyledTable

        dlg = QDialog(self)
        dlg.setWindowTitle("🚨 Titres en alerte prioritaire")
        dlg.setMinimumSize(940, 420)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        lbl = QLabel("Double-cliquez sur une ligne pour ouvrir la fiche du dossier concerné.")
        lbl.setStyleSheet("color:#555; font-size:9pt;")
        lay.addWidget(lbl)

        tbl = StyledTable([
            "Alerte", "Dossier", "Débiteur", "N° Titre", "Banque", "Montant", "Date réf.", "Détail"
        ])
        tbl.set_col_keys([
            "alerte_label", "numero_dossier", "raison_sociale", "numero_cheque",
            "banque", "montant_fmt", "date_fmt", "detail"
        ])
        lay.addWidget(tbl, 1)

        def _reload():
            items = dao.list_alert_cheques()
            rows = []
            for it in items:
                rows.append({
                    **it,
                    "montant_fmt": fmt_money(it.get("montant") or 0),
                    "date_fmt": fmt_dt(it.get("date_ref")),
                })
            tbl.load_rows(rows, [
                "alerte_label", "numero_dossier", "raison_sociale", "numero_cheque",
                "banque", "montant_fmt", "date_fmt", "detail"
            ])
            lbl.setText(
                f"<b>{len(rows)} titre(s) en alerte prioritaire</b> — "
                "double-cliquez sur une ligne pour ouvrir la fiche dossier."
            )

        def _open_selected():
            row = tbl.selected_row_data()
            if not isinstance(row, dict) or not row.get("dossier_id"):
                return
            from ui.dialogs.detail_dialog import DetailDialog
            d = DetailDialog(int(row["dossier_id"]), dlg)
            d.exec()
            _reload()
            self.refresh()

        def _mark_cnp_received():
            row = tbl.selected_row_data()
            if not isinstance(row, dict) or not row.get("cheque_id"):
                QMessageBox.information(dlg, "Sélection", "Sélectionnez un chèque dans la liste.")
                return
            if row.get("alerte_code") not in ("cnp_a_reclamer", "preavis_bct_en_cours"):
                QMessageBox.information(dlg, "Alerte", "Cette action s'applique aux chèques en attente de CNP.")
                return
            rep = QMessageBox.question(
                dlg, "Confirmer réception CNP",
                f"Marquer le CNP (ANR) comme reçu pour le chèque N° {row.get('numero_cheque')} "
                f"({row.get('raison_sociale')}) ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if rep == QMessageBox.StandardButton.Yes:
                dao.update_cheque(int(row["cheque_id"]), {"attestation": 1})
                _reload()
                self.refresh()

        def _retour_sig_selected():
            row = tbl.selected_row_data()
            if not isinstance(row, dict) or not row.get("cheque_id"):
                QMessageBox.information(dlg, "Sélection", "Sélectionnez un chèque dans la liste.")
                return
            if row.get("alerte_code") != "sortie_signature_retard":
                QMessageBox.information(dlg, "Alerte", "Cette action s'applique aux chèques sortis pour signature.")
                return
            from ui.dialogs.detail_dialog import open_retour_signature_dialog
            if open_retour_signature_dialog(dlg, int(row["cheque_id"])):
                _reload()
                self.refresh()

        tbl.row_double_clicked.connect(lambda _r: _open_selected())

        btns = QHBoxLayout()
        btn_open = PrimaryButton("📂 Ouvrir le dossier")
        btn_open.clicked.connect(_open_selected)
        btn_cnp = SecondaryButton("✅ Marquer CNP reçu")
        btn_cnp.clicked.connect(_mark_cnp_received)
        btn_ret_sig = SecondaryButton("↩️ Enregistrer retour signature")
        btn_ret_sig.clicked.connect(_retour_sig_selected)
        btn_close = SecondaryButton("Fermer")
        btn_close.clicked.connect(dlg.accept)
        btns.addWidget(btn_open)
        btns.addWidget(btn_cnp)
        btns.addWidget(btn_ret_sig)
        btns.addStretch()
        btns.addWidget(btn_close)
        lay.addLayout(btns)

        _reload()
        dlg.exec()

    def _open_remise_caisse(self):
        from ui.dialogs.remise_caisse_dialog import RemiseCaisseDialog
        dlg = RemiseCaisseDialog(self)
        if dlg.exec():
            self.refresh()

    def _export_rapport_mensuel(self):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from datetime import date
        default_name = f"Rapport_Recouvrement_{date.today().strftime('%Y-%m')}.pdf"
        path, _ = QFileDialog.getSaveFileName(
            self, "Enregistrer le rapport mensuel", default_name, "Fichiers PDF (*.pdf)"
        )
        if not path:
            return
        try:
            from reports.pdf_generator import rapport_mensuel
            rapport_mensuel(path)
            QMessageBox.information(self, "Rapport mensuel", f"✅ Rapport généré :\n{path}")
        except Exception as e:
            QMessageBox.critical(self, "Erreur PDF", f"Impossible de générer le rapport :\n{e}")

    def refresh(self):
        try:
            stats    = dao.dashboard_stats()
            relances = dao.relances_urgentes()
            ech      = dao.echeances_semaine()
            esp      = dao.list_recent_especes(10)
            alerts   = dao.dashboard_alerts()
            rejet    = dao.get_rejet_repartition()
            mensuel  = dao.get_encaissements_mensuels(6)
            self._apply(stats, relances, ech, alerts, rejet)
            self._update_mensuel(mensuel)
            self._update_especes(esp)
        except Exception as e:
            logging.getLogger(__name__).warning(f"DashboardTab.refresh ignoré : {e}")

    def _apply(self, stats: dict, relances: list, ech: list, alerts: dict | None = None, rejet: dict | None = None):
        if rejet:
            self._lbl_rejet_cnp.setText(
                f"📄 CNP (ANR) : {rejet['cnp_nb']} chèque(s) · {fmt_money(rejet['cnp_montant'])}"
            )
            self._lbl_rejet_pap.setText(
                f"📎 Papillon de rejet : {rejet['papillon_nb']} chèque(s) · {fmt_money(rejet['papillon_montant'])}"
            )
            self._lbl_rejet_oth.setText(
                f"Non classés : {rejet['other_nb']} ({fmt_money(rejet['other_montant'])})"
            )
        # Alertes proactives
        alerts = alerts or {}
        alert_parts = []
        n_tr = alerts.get("traites_prescription_30j", 0)
        n_pr = alerts.get("cheques_prescription_30j", 0)
        n_arp = alerts.get("arp_non_regles", 0)
        n_cnp = alerts.get("cnp_a_reclamer", 0)
        n_prev = alerts.get("preavis_bct_en_cours", 0)
        n_sig = alerts.get("sorties_signature_retard", 0)
        if n_sig:
            alert_parts.append(f"✍️ {n_sig} chèque(s) sorti(s) pour signature certificat depuis ≥ 3 j")
        if n_cnp:
            alert_parts.append(f"🏦 {n_cnp} chèque(s) : préavis BCT (7 j ouvrables) expiré — CNP à réclamer à la banque")
        if n_prev:
            alert_parts.append(f"⏱️ {n_prev} chèque(s) en cours de préavis BCT (7 j ouvrables)")
        if n_tr:
            alert_parts.append(f"📄 {n_tr} traite(s) à moins de 30 j de la prescription (art. 335 C.com)")
        if n_pr:
            alert_parts.append(f"⏳ {n_pr} chèque(s) > 5 000 DT à moins de 30 j de la prescription pénale")
        if n_arp:
            alert_parts.append(f"📩 {n_arp} titre(s) avec ARP reçue non encore encaissé(s)")
        if alert_parts:
            self._alerts_target_type = "traite" if n_tr else "cheque"
            self._lbl_alerts.setText("🚨  Alertes prioritaires :  " + "   ·   ".join(alert_parts))
            self._alerts_box.setVisible(True)
        else:
            self._alerts_box.setVisible(False)
        # KPI Ligne 1 : Créance & Encours
        self._kpi_creance.update_value(
            fmt_money(stats.get("total_creance", 0)),
            f"dont {fmt_money(stats.get('interets_courus', 0))} int. + frais"
        )
        nb_dossiers = stats.get('nb_dossiers_encours', 0)
        self._kpi_encours.update_value(
            fmt_money(stats.get("encours", 0)),
            f"{stats.get('nb_encours', 0)} chèques ({nb_dossiers} dossiers)"
        )
        self._kpi_encours_int.update_value(
            fmt_money(stats.get("encours_interne", 0)),
            f"{stats.get('nb_encours_interne', 0)} chèques internes"
        )
        self._kpi_recouvrement.update_value(
            fmt_money(stats.get("en_recouvrement", 0)),
            f"{stats.get('nb_recouvrement_cheques', stats.get('recouvrement', 0))} chèques SRC"
        )

        # KPI Ligne 2 : Recouvrement, Trésorerie & Pertes
        self._kpi_regle.update_value(
            fmt_money(stats.get("regle_montant", 0)),
            f"{stats.get('regle', 0)} chèques réglés"
        )
        taux = stats.get("taux_recouvrement", 0.0)
        self._kpi_taux.update_value(f"{taux:.1f} %", "sur principal global")
        self._kpi_remises.update_value(
            fmt_money(stats.get('total_a_remettre', 0)),
            "Espèces & chèques à verser"
        )
        self._kpi_irr.update_value(
            fmt_money(stats.get("irr_montant", 0)),
            f"{stats.get('irrecouvrable', 0)} chèques perdus"
        )

        # KPI Ligne 3 : Cycle des dossiers
        self._kpi_impaye.update_value(str(stats.get("impaye", 0)), "chèques à traiter")
        self._kpi_relance.update_value(str(stats.get("relance", 0)), "chèques en relance")
        self._kpi_amiable.update_value(str(stats.get("amiable", 0)), "chèques sous accord")
        self._kpi_judiciaire.update_value(str(stats.get("judiciaire", 0)), "chèques au tribunal")

        # Relances urgentes
        self._clear_layout(self._relances_lay, keep_title=True)
        if not relances:
            lbl = QLabel("✅ Aucune relance urgente")
            lbl.setStyleSheet("color:#888; padding:12px;")
            self._relances_lay.addWidget(lbl)
        else:
            from ui.widgets import StyledTable
            tbl_r = StyledTable(["Dossier", "Débiteur", "Score", "Montant"])
            tbl_r.setFixedHeight(180)
            rows_r = []
            for r in relances:
                score = r.get("priorite_score", 0)
                rows_r.append({
                    "id": r.get("id"),
                    "numero_dossier": r.get("numero_dossier", ""),
                    "raison_sociale": r.get("raison_sociale", ""),
                    "score_str": f"{score}/100",
                    "montant_fmt": fmt_money(r.get("montant_total", r.get("montant", 0)))
                })
            tbl_r.load_rows(rows_r, ["numero_dossier", "raison_sociale", "score_str", "montant_fmt"])
            tbl_r.row_double_clicked.connect(
                lambda row_d: self.open_dossier_id.emit(int(row_d["id"])) if isinstance(row_d, dict) and row_d.get("id") else None
            )
            for i, r in enumerate(relances):
                score = r.get("priorite_score", 0)
                color = C_RED if score >= 70 else C_AMBER if score >= 40 else C_BLUE
                item = tbl_r.item(i, 2)
                if item:
                    item.setForeground(QColor(color))
            self._relances_lay.addWidget(tbl_r)

        # Échéances
        self._clear_layout(self._ech_lay, keep_title=True)
        if not ech:
            lbl = QLabel("✅ Aucune échéance imminente")
            lbl.setStyleSheet("color:#888; padding:12px;")
            self._ech_lay.addWidget(lbl)
        else:
            from ui.widgets import StyledTable
            tbl_e = StyledTable(["Dossier", "Débiteur", "Échéance", "Montant"])
            tbl_e.setFixedHeight(180)
            rows_e = []
            for e in ech:
                rows_e.append({
                    "dossier_id": e.get("dossier_id"),
                    "numero_dossier": e.get("numero_dossier", ""),
                    "raison_sociale": e.get("raison_sociale", ""),
                    "date_fmt": fmt_dt(e.get("date_echeance")),
                    "montant_fmt": fmt_money(e.get("montant_du", 0)),
                    "retard": str(e.get("statut","")) == "retard"
                })
            tbl_e.load_rows(rows_e, ["numero_dossier", "raison_sociale", "date_fmt", "montant_fmt"])
            tbl_e.row_double_clicked.connect(
                lambda row_d: self.open_dossier_id.emit(int(row_d["dossier_id"])) if isinstance(row_d, dict) and row_d.get("dossier_id") else None
            )
            for i, r in enumerate(rows_e):
                if r["retard"]:
                    item = tbl_e.item(i, 2)
                    if item: item.setForeground(QColor("#A32D2D"))
            self._ech_lay.addWidget(tbl_e)

        # Répartition
        self._clear_layout(self._repartition_lay, keep_title=True)
        repartition_data = [
            ("impaye",         "Impayé",          C_RED,    stats.get("impaye", 0)),
            ("relance1",       "En relance/MDM",  C_AMBER,  stats.get("relance", 0)),
            ("recouvrement",   "SRC",             "#7F77DD",stats.get("recouvrement", 0)),
            ("judiciaire",     "Judiciaire",      C_BLUE,   stats.get("judiciaire", 0)),
            ("amiable",        "Amiable",         C_GREEN,  stats.get("amiable", 0)),
            ("regle",          "Réglé",           "#3B6D11",stats.get("regle", 0)),
            ("irrecouvrables", "Irrécouvrable",   C_GRAY,   stats.get("irrecouvrable", 0)),
        ]
        
        series = QPieSeries()
        series.setHoleSize(0.35) # Donut chart effect
        
        has_data = False
        for _, lbl_txt, color, count in repartition_data:
            if count > 0:
                has_data = True
                slice_ = series.append(lbl_txt, count)
                slice_.setBrush(QColor(color))
                slice_.setLabelVisible(False)
        
        if not has_data:
            lbl = QLabel("Aucun dossier enregistré")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._repartition_lay.addWidget(lbl)
        else:
            chart = QChart()
            chart.addSeries(series)
            chart.setMargins(QMargins(2, 2, 2, 2))
            chart.setAnimationOptions(QChart.AnimationOption.SeriesAnimations)
            chart.legend().setAlignment(Qt.AlignmentFlag.AlignRight)
            chart.legend().setFont(QFont("Segoe UI", 8))
            
            chart_view = QChartView(chart)
            chart_view.setMinimumHeight(180)
            chart_view.setMaximumHeight(215)
            chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)
            chart_view.setMinimumHeight(280)
            
            self._repartition_lay.addWidget(chart_view)

    def _stat_bar(self, label: str, count: int, total: int, color: str) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        dot = QLabel("●")
        dot.setStyleSheet(f"color:{color}; font-size:8pt;")
        dot.setFixedWidth(14)

        lbl = QLabel(label)
        lbl.setStyleSheet("color:#555; font-size:9pt;")
        lbl.setFixedWidth(130)

        track = QFrame()
        track.setFixedHeight(8)
        track.setStyleSheet("background:#EEE; border-radius:4px;")
        track.setMinimumWidth(80)
        track.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        cnt = QLabel(str(count))
        cnt.setFont(_F(10,True))
        cnt.setStyleSheet(f"color:{color}; min-width:28px;")
        cnt.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        lay.addWidget(dot)
        lay.addWidget(lbl)
        lay.addWidget(track, 1)
        lay.addWidget(cnt)

        # fill bar after layout
        pct = int(count / total * 100)
        fill = QFrame(track)
        fill.setFixedHeight(8)
        fill.setStyleSheet(f"background:{color}; border-radius:4px;")
        fill.setFixedWidth(max(int(track.minimumWidth() * pct / 100), 2))

        return w

    def _update_mensuel(self, mensuel: list[dict]):
        self._clear_layout(self._mensuel_lay, keep_title=True)
        if not mensuel or all(m["total"] <= 0 for m in mensuel):
            lbl = QLabel("Aucun encaissement enregistré sur les 6 derniers mois.")
            lbl.setStyleSheet("color:#888; padding:10px;")
            self._mensuel_lay.addWidget(lbl)
            return

        bar_set = QBarSet("Encaissements (DT)")
        bar_set.setColor(QColor("#0F6E56"))
        cats = []
        max_val = 0.0
        for m in mensuel:
            bar_set.append(m["total"])
            cats.append(f"{m['label']} ({m['nb']})")
            if m["total"] > max_val:
                max_val = m["total"]

        series = QBarSeries()
        series.append(bar_set)

        chart = QChart()
        chart.addSeries(series)
        chart.setMargins(QMargins(4, 4, 4, 4))
        chart.legend().setVisible(False)

        axis_x = QBarCategoryAxis()
        axis_x.append(cats)
        chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
        series.attachAxis(axis_x)

        axis_y = QValueAxis()
        axis_y.setRange(0, max(100.0, max_val * 1.15))
        axis_y.setLabelFormat("%.0f DT")
        chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
        series.attachAxis(axis_y)

        cv = QChartView(chart)
        cv.setRenderHint(QPainter.RenderHint.Antialiasing)
        cv.setFixedHeight(175)
        cv.setStyleSheet("background:transparent; border:none;")
        self._mensuel_lay.addWidget(cv)

    def _update_especes(self, especes: list[dict]):
        self._clear_layout(self._especes_lay, keep_title=True)
        if not especes:
            self._especes_lay.addWidget(QLabel("Aucun encaissement en espèces."))
            return
            
        from ui.widgets import StyledTable
        tbl = StyledTable(["Date", "Dossier", "Débiteur", "Montant", "Note"])
        tbl.set_col_keys(["date_paiement", "numero_dossier", "raison_sociale", "montant_verse", "notes"])
        tbl.setFixedHeight(200)
        
        rows = []
        for e in especes:
            rows.append({
                "date_paiement":  fmt_dt(e["date_paiement"]),
                "numero_dossier": e["numero_dossier"],
                "raison_sociale": e["raison_sociale"],
                "montant_verse":  fmt_money(e["montant_verse"]),
                "notes":          e.get("notes") or ""
            })
        tbl.load_rows(rows, ["date_paiement", "numero_dossier", "raison_sociale", "montant_verse", "notes"])
        self._especes_lay.addWidget(tbl)

    def _clear_layout(self, lay, keep_title: bool = False):
        # Supprimer tous les widgets sauf le premier (titre) si keep_title
        start = 1 if keep_title else 0
        while lay.count() > start:
            item = lay.takeAt(start)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout(), False)

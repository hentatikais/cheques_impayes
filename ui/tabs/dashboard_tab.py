"""
ui/tabs/dashboard_tab.py — Tableau de bord principal
"""
from __future__ import annotations
import logging
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QScrollArea, QFrame, QSizePolicy, QGridLayout
)
from PySide6.QtCore import Qt, QThread, Signal, QObject
from PySide6.QtGui import QFont, QColor, QPainter
from PySide6.QtCharts import QChart, QChartView, QPieSeries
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

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background:#F5F6FA;")

        container = QWidget()
        scroll.setWidget(container)

        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.addWidget(scroll)

        self._lay = QVBoxLayout(container)
        self._lay.setContentsMargins(24, 20, 24, 20)
        self._lay.setSpacing(16)

        # ── Titre ───────────────────────────────────────────────────────
        title_row = QHBoxLayout()
        t = QLabel("Tableau de bord")
        t.setFont(_F(18,True))
        t.setStyleSheet("color:#1A1A2E;")
        title_row.addWidget(t)
        title_row.addStretch()
        btn_refresh = SecondaryButton("↻ Actualiser")
        btn_refresh.clicked.connect(self.refresh)
        title_row.addWidget(btn_refresh)
        self._lay.addLayout(title_row)

        # ── Top Row : KPIs + Répartition ────────────────────────────────
        top_row = QHBoxLayout()
        top_row.setSpacing(16)

        kpi_widget = QWidget()
        kpi_grid = QGridLayout(kpi_widget)
        kpi_grid.setContentsMargins(0,0,0,0)
        kpi_grid.setSpacing(12)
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

        kpi_list = [
            self._kpi_creance,     self._kpi_encours,     self._kpi_encours_int, self._kpi_recouvrement,
            self._kpi_regle,       self._kpi_taux,        self._kpi_remises,     self._kpi_irr,
            self._kpi_impaye,      self._kpi_relance,     self._kpi_amiable,     self._kpi_judiciaire,
        ]
        for i, w in enumerate(kpi_list):
            kpi_grid.addWidget(w, i // 4, i % 4)

        top_row.addWidget(kpi_widget, 7)

        # ── Répartition statuts ─────────────────────────────────────────
        self._card_repartition = CardWithTitle("📊 Répartition par statut")
        self._repartition_lay  = self._card_repartition.body()
        top_row.addWidget(self._card_repartition, 3)

        self._lay.addLayout(top_row)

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
        cols.setSpacing(16)

        # Relances urgentes
        self._card_relances = CardWithTitle("🔔 Relances urgentes")
        self._relances_lay  = self._card_relances.body()
        cols.addWidget(self._card_relances, 6)

        # Échéances semaine
        self._card_ech = CardWithTitle("📅 Échéances — 7 prochains jours")
        self._ech_lay  = self._card_ech.body()
        cols.addWidget(self._card_ech, 4)

        self._lay.addLayout(cols)
 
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
    def _on_alerts_click(self):
        self.open_cheques_filter.emit(self._alerts_target_type, "impaye")

    def _open_remise_caisse(self):
        from ui.dialogs.remise_caisse_dialog import RemiseCaisseDialog
        dlg = RemiseCaisseDialog(self)
        if dlg.exec():
            self.refresh()

    def refresh(self):
        try:
            stats    = dao.dashboard_stats()
            relances = dao.relances_urgentes()
            ech      = dao.echeances_semaine()
            esp      = dao.list_recent_especes(10)
            alerts   = dao.dashboard_alerts()
            self._apply(stats, relances, ech, alerts)
            self._update_especes(esp)
        except Exception as e:
            logging.getLogger(__name__).warning(f"DashboardTab.refresh ignoré : {e}")

    def _apply(self, stats: dict, relances: list, ech: list, alerts: dict | None = None):
        # Alertes proactives
        alerts = alerts or {}
        alert_parts = []
        n_tr = alerts.get("traites_prescription_30j", 0)
        n_pr = alerts.get("cheques_prescription_30j", 0)
        n_arp = alerts.get("arp_non_regles", 0)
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
                    "numero_dossier": r.get("numero_dossier", ""),
                    "raison_sociale": r.get("raison_sociale", ""),
                    "score_str": f"{score}/100",
                    "montant_fmt": fmt_money(r.get("montant_total", r.get("montant", 0)))
                })
            tbl_r.load_rows(rows_r, ["numero_dossier", "raison_sociale", "score_str", "montant_fmt"])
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
                    "numero_dossier": e.get("numero_dossier", ""),
                    "raison_sociale": e.get("raison_sociale", ""),
                    "date_fmt": fmt_dt(e.get("date_echeance")),
                    "montant_fmt": fmt_money(e.get("montant_du", 0)),
                    "retard": str(e.get("statut","")) == "retard"
                })
            tbl_e.load_rows(rows_e, ["numero_dossier", "raison_sociale", "date_fmt", "montant_fmt"])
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
            chart.setAnimationOptions(QChart.AnimationOption.SeriesAnimations)
            chart.legend().setAlignment(Qt.AlignmentFlag.AlignRight)
            chart.legend().setFont(QFont("Segoe UI", 9))
            
            chart_view = QChartView(chart)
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

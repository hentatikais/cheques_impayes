"""
ui/dialogs/classement_societe_dialog.py — Classement des effets et dossiers par société (certificat)
"""
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)
import core.dao as dao
from ui.font_helper import sans as _F
from ui.widgets import PrimaryButton, SecondaryButton, fmt_money


HEADERS = [
    "Société (certificat)",
    "Type",
    "Dossiers",
    "Effets",
    "Traites",
    "Impayés",
    "Réglés",
    "Cert. délivrés",
    "Total (DT)",
    "Impayé (DT)",
    "Réglé (DT)",
]


class ClassementSocietesDialog(QDialog):
    """Tableau récapitulatif classant les dossiers/effets par société émettrice du certificat."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("📊 Classement par Société (Certificat)")
        self.setMinimumSize(1020, 520)
        self.selected_societe_id: int | None = None
        self._build()
        self._load()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        title = QLabel("Classement par Société émettrice (Certificat)")
        title.setFont(_F(14, True))
        title.setStyleSheet("color:#1A1A2E;")
        lay.addWidget(title)

        sub = QLabel("Double-cliquez sur une ligne pour filtrer la liste sur cette société.")
        sub.setStyleSheet("color:#666; font-size:9pt;")
        lay.addWidget(sub)

        self._tbl = QTableWidget(0, len(HEADERS))
        self._tbl.setHorizontalHeaderLabels(HEADERS)
        self._tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tbl.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tbl.setAlternatingRowColors(True)
        self._tbl.verticalHeader().setVisible(False)
        self._tbl.setShowGrid(False)
        self._tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._tbl.horizontalHeader().setStretchLastSection(True)
        self._tbl.setColumnWidth(0, 210)
        self._tbl.setColumnWidth(1, 90)
        self._tbl.setColumnWidth(2, 72)
        self._tbl.setColumnWidth(3, 62)
        self._tbl.setColumnWidth(4, 62)
        self._tbl.setColumnWidth(5, 68)
        self._tbl.setColumnWidth(6, 62)
        self._tbl.setColumnWidth(7, 92)
        self._tbl.setColumnWidth(8, 105)
        self._tbl.setColumnWidth(9, 105)
        self._tbl.setStyleSheet("""
            QTableWidget{background:white;border:1px solid #E5E7EB;border-radius:6px;font-size:9.5pt;}
            QTableWidget::item{padding:6px 8px;}
            QTableWidget::item:selected{background:#E1F5EE;color:#0F6E56;}
            QHeaderView::section{background:#F8F9FA;color:#555;font-size:8.5pt;
                font-weight:600;border:none;border-bottom:1px solid #E5E7EB;padding:6px;}
        """)
        self._tbl.cellDoubleClicked.connect(self._on_double_click)
        lay.addWidget(self._tbl, 1)

        self._lbl_totals = QLabel("")
        self._lbl_totals.setStyleSheet("color:#1A1A2E; font-weight:600; font-size:9.5pt;")
        lay.addWidget(self._lbl_totals)

        btns = QHBoxLayout()
        btn_refresh = SecondaryButton("↻ Actualiser")
        btn_refresh.clicked.connect(self._load)
        btns.addWidget(btn_refresh)
        btn_export = SecondaryButton("📤 Exporter Excel")
        btn_export.clicked.connect(self._export_excel)
        btns.addWidget(btn_export)
        btns.addStretch()
        btn_filter = PrimaryButton("Filtrer cette société")
        btn_filter.clicked.connect(self._accept_selected)
        btn_close = SecondaryButton("Fermer")
        btn_close.clicked.connect(self.reject)
        btns.addWidget(btn_close)
        btns.addWidget(btn_filter)
        lay.addLayout(btns)

    def _load(self):
        rows = dao.stats_par_societe()
        self._tbl.setRowCount(0)
        tot_eff = 0
        tot_cert = 0
        tot_mt = 0.0
        tot_imp = 0.0
        tot_reg = 0.0

        for r_data in rows:
            r = self._tbl.rowCount()
            self._tbl.insertRow(r)
            self._tbl.setRowHeight(r, 32)
            sid = int(r_data.get("societe_id") or -1)
            nom = str(r_data.get("societe_nom") or "— Non précisée —")
            if r_data.get("est_defaut"):
                nom = f"⭐ {nom}"
            tp = str(r_data.get("type_personne") or "")
            tp_lbl = "Physique" if tp == "physique" else ("Morale" if tp == "morale" else "—")

            nb_dos = int(r_data.get("nb_dossiers") or 0)
            nb_eff = int(r_data.get("nb_effets") or 0)
            nb_tr = int(r_data.get("nb_traites") or 0)
            nb_imp = int(r_data.get("nb_impayes") or 0)
            nb_reg = int(r_data.get("nb_regles") or 0)
            nb_cert = int(r_data.get("nb_certificats") or 0)
            mt_tot = float(r_data.get("total_montant") or 0)
            mt_imp = float(r_data.get("montant_impaye") or 0)
            mt_reg = float(r_data.get("montant_regle") or 0)

            tot_eff += nb_eff
            tot_cert += nb_cert
            tot_mt += mt_tot
            tot_imp += mt_imp
            tot_reg += mt_reg

            vals = [
                nom, tp_lbl, str(nb_dos), str(nb_eff), str(nb_tr),
                str(nb_imp), str(nb_reg), f"{nb_cert}/{nb_eff}",
                fmt_money(mt_tot), fmt_money(mt_imp), fmt_money(mt_reg),
            ]
            for ci, v in enumerate(vals):
                item = QTableWidgetItem(v)
                align = Qt.AlignmentFlag.AlignVCenter | (
                    Qt.AlignmentFlag.AlignLeft if ci in (0, 1)
                    else (Qt.AlignmentFlag.AlignRight if ci >= 8 else Qt.AlignmentFlag.AlignCenter)
                )
                item.setTextAlignment(align)
                if ci == 0:
                    item.setData(Qt.ItemDataRole.UserRole, sid)
                    if sid == -1:
                        item.setForeground(QBrush(QColor("#854F0B")))
                if ci == 9 and mt_imp > 0:
                    item.setForeground(QBrush(QColor("#A32D2D")))
                if ci == 10 and mt_reg > 0:
                    item.setForeground(QBrush(QColor("#0F6E56")))
                self._tbl.setItem(r, ci, item)

        self._lbl_totals.setText(
            f"{len(rows)} catégorie(s)  ·  {tot_eff} effets  ·  "
            f"Certificats : {tot_cert}/{tot_eff}  ·  "
            f"Total : {fmt_money(tot_mt)}  ·  "
            f"Impayé : {fmt_money(tot_imp)}  ·  "
            f"Réglé : {fmt_money(tot_reg)}"
        )

    def _on_double_click(self, row: int, _col: int = 0):
        item = self._tbl.item(row, 0)
        if item is None:
            return
        sid = item.data(Qt.ItemDataRole.UserRole)
        if sid is None:
            return
        self.selected_societe_id = int(sid)
        self.accept()

    def _accept_selected(self):
        row = self._tbl.currentRow()
        if row < 0:
            return
        self._on_double_click(row, 0)

    def _export_excel(self):
        from core.export import export_rows_to_excel
        rows = dao.stats_par_societe()
        data = []
        for r_data in rows:
            nom = str(r_data.get("societe_nom") or "— Non précisée —")
            tp = str(r_data.get("type_personne") or "")
            tp_lbl = "Physique" if tp == "physique" else ("Morale" if tp == "morale" else "—")
            nb_eff = int(r_data.get("nb_effets") or 0)
            nb_cert = int(r_data.get("nb_certificats") or 0)
            data.append([
                nom,
                tp_lbl,
                int(r_data.get("nb_dossiers") or 0),
                nb_eff,
                int(r_data.get("nb_traites") or 0),
                int(r_data.get("nb_impayes") or 0),
                int(r_data.get("nb_regles") or 0),
                f"{nb_cert}/{nb_eff}",
                round(float(r_data.get("total_montant") or 0), 3),
                round(float(r_data.get("montant_impaye") or 0), 3),
                round(float(r_data.get("montant_regle") or 0), 3),
            ])
        export_rows_to_excel(
            self,
            HEADERS,
            data,
            default_filename="classement_societes.xlsx",
            sheet_title="Classement Sociétés",
            money_cols={8, 9, 10},
        )

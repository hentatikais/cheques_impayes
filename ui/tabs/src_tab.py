"""
ui/tabs/src_tab.py — Gestion du portefeuille chez les sociétés de recouvrement
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView,
    QMessageBox, QFrame, QMenu
)
from PySide6.QtCore import Qt
from ui.widgets import (
    PrimaryButton, SecondaryButton, SectionTitle, 
    StyledTable, fmt_money, fmt_dt, C_AMBER, C_RED
)
import core.dao as dao

class SrcTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")
        
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(16)

        # En-tête
        hdr = QHBoxLayout()
        t = QLabel("💼 Portefeuille SRC")
        t.setStyleSheet("font-size:18pt; font-weight:bold; color:#1A1A2E;")
        hdr.addWidget(t)
        hdr.addStretch()
        
        btn_refresh = SecondaryButton("↻ Actualiser")
        btn_refresh.clicked.connect(self.refresh)
        hdr.addWidget(btn_refresh)
        lay.addLayout(hdr)

        # Filtre SRC
        f_lay = QHBoxLayout()
        f_lay.addWidget(QLabel("Filtrer par Société :"))
        self._cmb_src = QComboBox()
        self._cmb_src.setFixedWidth(250)
        self._cmb_src.currentTextChanged.connect(self.refresh)
        f_lay.addWidget(self._cmb_src)
        f_lay.addStretch()
        lay.addLayout(f_lay)

        # Tableau
        self._tbl = StyledTable([
            "Date Envoi", "N° Chèque", "Dossier", "Débiteur", 
            "Société SRC", "Montant", "Statut"
        ])
        self._tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tbl.customContextMenuRequested.connect(self._on_context_menu)
        self._tbl.row_double_clicked.connect(self._on_row_double_clicked)
        lay.addWidget(self._tbl)

        # Panneau des soldes
        self._panel_soldes = QFrame()
        self._panel_soldes.setStyleSheet("background:white; border-radius:8px; border:1px solid #DDE3ED;")
        ps_lay = QHBoxLayout(self._panel_soldes)
        ps_lay.setContentsMargins(15, 10, 15, 10)
        
        self._kpis = {}
        for key, lbl, col in [
            ("confie", "Total Confié", "#2C3E50"),
            ("net", "Recouvré (Net)", "#27AE60"),
            ("frais", "Frais Retenus", "#C0392B"),
            ("retourne", "Retours (Irréc.)", "#7F8C8D"),
            ("encours", "Solde en cours", "#E67E22"),
        ]:
            v_lay = QVBoxLayout()
            v_lay.setSpacing(2)
            t_lbl = QLabel(lbl)
            t_lbl.setStyleSheet("color:#888; font-size:9pt;")
            v_lbl = QLabel("0.000 DT")
            v_lbl.setStyleSheet(f"color:{col}; font-size:12pt; font-weight:bold;")
            v_lay.addWidget(t_lbl)
            v_lay.addWidget(v_lbl)
            self._kpis[key] = v_lbl
            ps_lay.addLayout(v_lay)
            if key != "encours":
                sep = QFrame()
                sep.setFrameShape(QFrame.Shape.VLine)
                sep.setStyleSheet("color:#EEE;")
                ps_lay.addWidget(sep)
                
        lay.addWidget(self._panel_soldes)

        self.refresh()

    def refresh(self):
        # Charger les noms de SRC pour le filtre
        self._cmb_src.blockSignals(True)
        current = self._cmb_src.currentText()
        self._cmb_src.clear()
        self._cmb_src.addItem("— Toutes les sociétés —")
        srcs = dao.query("SELECT DISTINCT src_nom FROM cheques WHERE is_src=1 AND src_nom != ''")
        for s in srcs:
            self._cmb_src.addItem(s["src_nom"])
        self._cmb_src.setCurrentText(current)
        self._cmb_src.blockSignals(False)

        # Charger les chèques
        filter_src = self._cmb_src.currentText()
        if filter_src == "— Toutes les sociétés —": filter_src = None
        
        cheques = dao.list_cheques_src(filter_src)
        
        rows = []
        total = 0.0
        for c in cheques:
            total += c["montant"]
            rows.append({
                "id": c["id"],
                "Date Envoi": fmt_dt(c["date_envoi_src"]),
                "N° Chèque": c["numero_cheque"],
                "Dossier": c["numero_dossier"],
                "Débiteur": c["raison_sociale"],
                "Société SRC": c["src_nom"],
                "Montant": fmt_money(c["montant"]),
                "Statut": c["statut_cheque"].upper()
            })
        
        self._tbl.load_rows(rows, ["Date Envoi", "N° Chèque", "Dossier", "Débiteur", "Société SRC", "Montant", "Statut"])
        
        # Mettre à jour les KPIs du portefeuille
        stats = dao.get_src_stats(filter_src)
        for key, val in stats.items():
            if key in self._kpis:
                self._kpis[key].setText(fmt_money(val))

    def _on_context_menu(self, pos):
        # Récupérer tous les IDs sélectionnés
        selected_rows = sorted(list(set(index.row() for index in self._tbl.selectedIndexes())))
        if not selected_rows: return
        
        cheques_data = []
        for r in selected_rows:
            item = self._tbl.item(r, 0)
            if item is None: continue
            row_data = item.data(Qt.ItemDataRole.UserRole)
            if not row_data: continue
            
            c_id = row_data['id']
            # Récupérer les infos nécessaires pour le calcul
            c_data = dao.query("SELECT * FROM cheques WHERE id=?", (c_id,))[0]
            cheques_data.append(c_data)

        menu = QMenu(self)
        
        if len(selected_rows) >= 1:
            act_pay = menu.addAction("💰  Valider règlement SRC (Net + Frais)")
            act_pay.triggered.connect(lambda: self._pay_src(cheques_data))
            menu.addSeparator()

        if len(selected_rows) == 1:
            act_return = menu.addAction("🔙  Marquer comme retourné (Bureau)")
            act_return.triggered.connect(lambda: self._mark_returned(cheques_data[0]["id"], False))
            
            act_irr = menu.addAction("💀  Marquer comme Irrécouvrable (box-irr)")
            act_irr.triggered.connect(lambda: self._mark_returned(cheques_data[0]["id"], True))
            menu.addSeparator()

            act_view = menu.addAction("🔍  Ouvrir le dossier")
            act_view.triggered.connect(lambda: self._open_dossier(cheques_data[0].get("dossier_id")))
        
        menu.exec(self._tbl.viewport().mapToGlobal(pos))

    def _open_dossier(self, dossier_id: int | None):
        if dossier_id is None:
            return
        from ui.dialogs.detail_dialog import DetailDialog
        dlg = DetailDialog(dossier_id, parent=self)
        dlg.exec()
        self.refresh()

    def _on_row_double_clicked(self, row_data: dict):
        if not isinstance(row_data, dict):
            return
        c_id = row_data.get("id")
        if c_id is None:
            return
        self._edit_cheque(int(c_id))

    def _edit_cheque(self, cheque_id: int):
        from ui.dialogs.cheque_dialog import ChequeDialog
        chq = dao.get_cheque(cheque_id)
        if not chq:
            return
        dossier_id = chq.get("dossier_id")
        if dossier_id is None:
            return
        dlg = ChequeDialog(int(dossier_id), chq, self)
        if dlg.exec():
            self.refresh()

    def _pay_src(self, cheques_data):
        from ui.dialogs.src_dialog import SrcSettlementDialog
        dlg = SrcSettlementDialog(cheques_data, self)
        if dlg.exec():
            self.refresh()

    def _mark_returned(self, cheque_id, irrecouvrable=False):
        msg = "Confirmer le retour de ce chèque du recouvrement externe ?"
        if irrecouvrable:
            msg = "Confirmer que ce chèque est IRRECOUVRABLE ?\n\nIl sera déplacé vers 'box-irr' et son statut passera à 'Irrécouvrable'."
            
        confirm = QMessageBox.question(self, "Confirmation", msg)
        if confirm == QMessageBox.StandardButton.Yes:
            dao.marquer_retour_src([cheque_id], irrecouvrable=irrecouvrable)
            self.refresh()

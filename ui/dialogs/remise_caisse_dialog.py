"""
ui/dialogs/remise_caisse_dialog.py — Validation de la remise en caisse par agent
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView,
    QMessageBox, QFrame, QCheckBox, QWidget
)
from PySide6.QtCore import Qt
from ui.widgets import PrimaryButton, SecondaryButton, fmt_money, StyledTable
import core.dao as dao

class RemiseCaisseDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Remise en caisse / Versement banque")
        self.setMinimumSize(900, 600)
        
        self._build_ui()
        self._load_agents()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(15)
        lay.setContentsMargins(20, 20, 20, 20)

        # En-tête
        hdr = QLabel("📥  Validation des remises (Caisse & Banque)")
        hdr.setStyleSheet("font-size:14pt; font-weight:bold; color:#1A1A2E;")
        lay.addWidget(hdr)

        # Filtre Agent
        f_lay = QHBoxLayout()
        f_lay.addWidget(QLabel("Agent :"))
        self._cmb_agent = QComboBox()
        self._cmb_agent.setFixedWidth(250)
        self._cmb_agent.currentTextChanged.connect(self._load_paiements)
        f_lay.addWidget(self._cmb_agent)
        f_lay.addStretch()
        lay.addLayout(f_lay)

        # Tableau des paiements non remis
        self._lbl_count = QLabel("Paiements en attente de remise :")
        self._lbl_count.setStyleSheet("font-weight:600; color:#555;")
        lay.addWidget(self._lbl_count)

        self._tbl = QTableWidget(0, 7)
        self._tbl.setHorizontalHeaderLabels(["", "Date", "Dossier / Débiteur", "Mode", "Agent", "Montant", "Réf / Note"])
        self._tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._tbl.setColumnWidth(0, 30)
        self._tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tbl.setStyleSheet("QTableWidget{border:1px solid #DDD; border-radius:4px;}")
        lay.addWidget(self._tbl)

        # Résumé et validation
        res_lay = QHBoxLayout()
        self._lbl_total = QLabel("Total à remettre : 0.000 DT")
        self._lbl_total.setStyleSheet("font-size:12pt; font-weight:bold; color:#0F6E56;")
        res_lay.addWidget(self._lbl_total)
        res_lay.addStretch()
        
        btn_all = SecondaryButton("Tout sélectionner")
        btn_all.clicked.connect(self._select_all)
        res_lay.addWidget(btn_all)
        
        lay.addLayout(res_lay)

        # Actions
        btns = QHBoxLayout()
        btns.addStretch()
        self._btn_ok = PrimaryButton("Valider la remise en caisse")
        self._btn_ok.clicked.connect(self._save)
        cancel = SecondaryButton("Fermer")
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel); btns.addWidget(self._btn_ok)
        lay.addLayout(btns)

    def _load_agents(self):
        self._cmb_agent.blockSignals(True)
        self._cmb_agent.clear()
        self._cmb_agent.addItem("— Tous les agents —", "")
        for a in dao.list_agents():
            self._cmb_agent.addItem(a["nom"], a["nom"])
        self._cmb_agent.blockSignals(False)
        self._load_paiements()

    def _load_paiements(self):
        agent = self._cmb_agent.currentData()
        pails = dao.list_paiements_non_remis(agent)
        
        self._tbl.setRowCount(0)
        for p in pails:
            row = self._tbl.rowCount()
            self._tbl.insertRow(row)
            
            chk = QCheckBox()
            chk.setChecked(True)
            chk.toggled.connect(self._update_total)
            w = QWidget(); l = QHBoxLayout(w); l.addWidget(chk); l.setAlignment(Qt.AlignmentFlag.AlignCenter); l.setContentsMargins(0,0,0,0)
            self._tbl.setCellWidget(row, 0, w)
            
            self._tbl.setItem(row, 1, QTableWidgetItem(p["date_paiement"]))
            self._tbl.setItem(row, 2, QTableWidgetItem(f"{p['numero_dossier']} - {p['raison_sociale']}"))
            self._tbl.setItem(row, 3, QTableWidgetItem(p.get("mode_paiement") or ""))
            self._tbl.setItem(row, 4, QTableWidgetItem(p.get("agent_nom") or "—"))
            
            mi = QTableWidgetItem(fmt_money(p["montant_verse"]))
            mi.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._tbl.setItem(row, 5, mi)
            
            self._tbl.setItem(row, 6, QTableWidgetItem(f"{p['ref_paiement']} {p['notes']}"))
            
            # Stocker l'ID et le montant
            it_dt = self._tbl.item(row, 1)
            if it_dt is not None:
                it_dt.setData(Qt.ItemDataRole.UserRole, p["id"])
                it_dt.setData(Qt.ItemDataRole.UserRole + 1, p["montant_verse"])
                it_dt.setData(Qt.ItemDataRole.UserRole + 2, p["agent_nom"])

        self._update_total()

    def _select_all(self):
        for r in range(self._tbl.rowCount()):
            cw = self._tbl.cellWidget(r, 0)
            chk = cw.findChild(QCheckBox) if cw is not None else None
            if chk: chk.setChecked(True)
        self._update_total()

    def _update_total(self):
        total = 0.0
        count = 0
        for r in range(self._tbl.rowCount()):
            cw = self._tbl.cellWidget(r, 0)
            chk = cw.findChild(QCheckBox) if cw is not None else None
            it = self._tbl.item(r, 1)
            if chk and chk.isChecked() and it is not None:
                total += float(it.data(Qt.ItemDataRole.UserRole + 1) or 0)
                count += 1
        self._lbl_total.setText(f"Total à remettre : {fmt_money(total)}")
        self._btn_ok.setEnabled(count > 0)

    def _save(self):
        # On doit grouper par agent car une remise est par agent
        to_remit = []
        for r in range(self._tbl.rowCount()):
            cw = self._tbl.cellWidget(r, 0)
            chk = cw.findChild(QCheckBox) if cw is not None else None
            it = self._tbl.item(r, 1)
            if chk and chk.isChecked() and it is not None:
                to_remit.append({
                    "id": it.data(Qt.ItemDataRole.UserRole),
                    "montant": it.data(Qt.ItemDataRole.UserRole + 1),
                    "agent": it.data(Qt.ItemDataRole.UserRole + 2)
                })
        
        if not to_remit: return
        
        # Si on a "Tous les agents", on demande de choisir un agent spécifique ou on traite par agent
        agents_involved = set(p["agent"] for p in to_remit)
        if len(agents_involved) > 1:
            QMessageBox.warning(self, "Attention", "Veuillez filtrer par un seul agent pour valider une remise.")
            return
        
        agent = list(agents_involved)[0]
        if not agent:
            QMessageBox.warning(self, "Erreur", "L'agent n'est pas défini pour certains paiements.")
            return

        ids = [p["id"] for p in to_remit]
        total = sum(p["montant"] for p in to_remit)
        
        confirm = QMessageBox.question(
            self, "Confirmation",
            f"Valider la remise en caisse de {fmt_money(total)} pour l'agent {agent} ?"
        )
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                dao.valider_remise_caisse(agent, ids)
                QMessageBox.information(self, "Succès", "Remise en caisse enregistrée.")
                self._load_paiements()
            except Exception as e:
                QMessageBox.critical(self, "Erreur", str(e))

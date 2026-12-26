"""
ui/tabs/echeances_tab.py — Suivi des échéanciers
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QMessageBox,
    QDialog, QFormLayout, QLineEdit, QComboBox, QDoubleSpinBox
)
from PySide6.QtGui import QFont
from PySide6.QtCore import Qt
from ui.font_helper import sans as _F
import core.dao as dao
from ui.widgets import (
    StyledTable, PrimaryButton, SecondaryButton,
    CardWithTitle, fmt_dt, fmt_money, C_RED, C_GREEN, C_AMBER
)


COLS = ["N° Dossier","Débiteur","Vers.","Montant dû","Échéance","Payé","Statut"]
KEYS = ["numero_dossier","raison_sociale","numero_verse","montant_du_fmt","date_echeance_fmt","montant_paye_fmt","statut"]


class PayerDialog(QDialog):
    def __init__(self, echeance: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Enregistrer un paiement")
        self.setMinimumWidth(380)
        self._ech = echeance

        lay = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        info = QLabel(
            f"<b>{echeance.get('raison_sociale','')}</b><br>"
            f"Dossier {echeance.get('numero_dossier','')} · "
            f"Versement {echeance.get('numero_verse','')} · "
            f"Dû : {fmt_money(echeance.get('montant_du',0))}"
        )
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setStyleSheet("background:#F5F6FA; border-radius:6px; padding:10px;")
        lay.addWidget(info)

        self._montant = QDoubleSpinBox()
        self._montant.setRange(0, 9_999_999)
        self._montant.setDecimals(3)
        self._montant.setSuffix(" DT")
        self._montant.setValue(float(echeance.get("montant_du", 0)))

        self._mode = QComboBox()
        self._mode.addItems(["Virement bancaire","Chèque de remplacement","Espèces","Traite","Compensation"])

        self._ref = QLineEdit()
        self._ref.setPlaceholderText("N° référence / chèque")

        for lbl, w in [("Montant payé *",self._montant),("Mode de règlement",self._mode),("Référence",self._ref)]:
            form.addRow(lbl, w)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        ok = PrimaryButton("Valider")
        cancel = SecondaryButton("Annuler")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel); btns.addWidget(ok)
        lay.addLayout(btns)

    def get_data(self) -> dict:
        return {"montant": self._montant.value(), "mode": self._mode.currentText(), "ref": self._ref.text()}


class EcheancesTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")
        root = QVBoxLayout(self)
        root.setContentsMargins(24,20,24,12)
        root.setSpacing(12)

        title_row = QHBoxLayout()
        t = QLabel("📅 Échéanciers & paiements")
        t.setFont(_F(18,True))
        t.setStyleSheet("color:#1A1A2E;")
        title_row.addWidget(t)
        title_row.addStretch()
        btn_creer = PrimaryButton("+ Créer un échéancier")
        btn_creer.setStyleSheet(
            "QPushButton{background:#185FA5;color:white;font-weight:bold;"
            "border-radius:6px;font-size:10pt;padding:0 14px;}"
            "QPushButton:hover{background:#1249A0;}"
        )
        btn_creer.clicked.connect(self._creer_echeancier)
        self._btn_payer = PrimaryButton("✓ Enregistrer paiement")
        self._btn_payer.clicked.connect(self._payer)
        title_row.addWidget(btn_creer)
        title_row.addWidget(self._btn_payer)
        root.addLayout(title_row)

        # Filtre
        filt = QHBoxLayout()
        filt.addWidget(QLabel("Filtrer :"))
        self._cmb = QComboBox()
        self._cmb.setFixedHeight(32)
        self._cmb.setStyleSheet("QComboBox{border:1px solid #DDD;border-radius:6px;padding:0 8px;font-size:10pt;background:white;}")
        for v,l in [("tous","Toutes"),("attente","En attente"),("retard","En retard"),("paye","Payées")]:
            self._cmb.addItem(l, v)
        self._cmb.currentIndexChanged.connect(self.refresh)
        filt.addWidget(self._cmb)
        filt.addStretch()
        self._lbl_count = QLabel("")
        self._lbl_count.setStyleSheet("color:#888;font-size:9pt;")
        filt.addWidget(self._lbl_count)
        root.addLayout(filt)

        self._table = StyledTable(COLS)
        self._table.set_col_keys(KEYS)
        self._table.setColumnWidth(0,110); self._table.setColumnWidth(1,160)
        self._table.setColumnWidth(2,50);  self._table.setColumnWidth(3,100)
        self._table.setColumnWidth(4,90);  self._table.setColumnWidth(5,90)
        root.addWidget(self._table, 1)

        self.refresh()

    def refresh(self):
        try:
            filtre = self._cmb.currentData()
            if filtre == "retard":
                rows = dao.echeances_en_retard()
            else:
                from core.database import query as _q
                if filtre == "paye":
                    where_sql = "WHERE e.statut IN ('paye','regle') "
                    params = ()
                elif filtre != "tous":
                    where_sql = "WHERE e.statut=? "
                    params = (filtre,)
                else:
                    where_sql = ""
                    params = ()
                sql = ("SELECT e.*, d.numero_dossier, de.raison_sociale "
                       "FROM echeances e "
                       "JOIN dossiers d ON e.dossier_id=d.id "
                       "JOIN debiteurs de ON d.debiteur_id=de.id "
                       + where_sql
                       + "ORDER BY e.date_echeance LIMIT 500")
                rows = _q(sql, params)
            for r in rows:
                r["montant_du_fmt"]  = fmt_money(r.get("montant_du", 0))
                r["montant_paye_fmt"]= fmt_money(r.get("montant_paye", 0))
                r["date_echeance_fmt"]= fmt_dt(r.get("date_echeance"))
            self._table.load_rows(rows, KEYS)
            self._lbl_count.setText(f"{len(rows)} échéance(s)")
        except Exception as e:
            self._lbl_count.setText(f"Erreur : {e}")

    def _payer(self):
        row = self._table.selected_row_data()
        if not row:
            QMessageBox.information(self, "Sélection", "Sélectionnez une échéance.")
            return
        dlg = PayerDialog(row, self)
        if dlg.exec():
            data = dlg.get_data()
            try:
                dao.payer_echeance(row["id"], data["montant"], data["mode"], data["ref"])
                self.refresh()
            except Exception as e:
                QMessageBox.critical(self, "Erreur", str(e))

    def _creer_echeancier(self):
        """Ouvre une boîte de recherche de dossier puis EcheancierDialog."""
        from PySide6.QtWidgets import QInputDialog
        from ui.dialogs.echeancier_dialog import EcheancierDialog

        # Chercher le dossier par numéro ou raison sociale
        numero, ok = QInputDialog.getText(
            self, "Sélectionner un dossier",
            "N° dossier ou raison sociale :"
        )
        if not ok or not numero.strip():
            return

        rows = dao.list_dossiers(search=numero.strip())
        if not rows:
            QMessageBox.information(self, "Introuvable",
                f"Aucun dossier trouvé pour : {numero.strip()}")
            return

        if len(rows) == 1:
            dossier_id = rows[0]["id"]
        else:
            # Plusieurs résultats → demander lequel
            from PySide6.QtWidgets import QDialog, QListWidget, QVBoxLayout, QDialogButtonBox
            dlg_pick = QDialog(self)
            dlg_pick.setWindowTitle("Choisir le dossier")
            dlg_pick.setMinimumWidth(400)
            ll = QVBoxLayout(dlg_pick)
            lw = QListWidget()
            for r in rows:
                lw.addItem(f"{r['numero_dossier']} — {r['raison_sociale']}")
            lw.setCurrentRow(0)
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(dlg_pick.accept)
            bb.rejected.connect(dlg_pick.reject)
            ll.addWidget(lw)
            ll.addWidget(bb)
            if not dlg_pick.exec():
                return
            dossier_id = rows[lw.currentRow()]["id"]

        dlg = EcheancierDialog(dossier_id, self)
        if dlg.exec():
            self.refresh()

"""
ui/dialogs/action_dialog.py
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QTextEdit, QDoubleSpinBox, QFormLayout, QDateEdit
)
from PySide6.QtCore import QDate, Qt
import core.dao as dao
from ui.widgets import PrimaryButton, SecondaryButton

TYPES_ACTION = [
    "Appel téléphonique","SMS","Email","Courrier RAR",
    "Visite terrain","Mise en demeure (MDM)","Accord amiable",
    "Passage SRC","Jugement / Injonction","Paiement reçu",
    "Protêt huissier","Plainte pénale","Autre",
]
RESULTATS = [
    "","Répondu — promesse de paiement","Répondu — refus de payer",
    "Répondu — contestation","Absent / injoignable","Messagerie vocale",
    "Sans suite","Accord trouvé","Paiement effectué",
]


class ActionDialog(QDialog):
    def __init__(self, dossier_id: int, raison_sociale: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Ajouter une action — {raison_sociale}")
        self.setMinimumWidth(440)
        self._dossier_id = dossier_id

        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        info = QLabel(f"<b>Dossier :</b> {raison_sociale}")
        info.setStyleSheet("background:#F5F6FA;border-radius:6px;padding:8px;")
        info.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(info)

        form = QFormLayout()
        form.setSpacing(10)

        self._type = QComboBox()
        self._type.addItems(TYPES_ACTION)

        self._date = QDateEdit()
        self._date.setDate(QDate.currentDate())
        self._date.setCalendarPopup(True)
        self._date.setDisplayFormat("dd/MM/yyyy")

        self._agent = QComboBox()
        self._agent.setEditable(True)
        self._agent.addItem("")
        for a in dao.list_agents(actifs_uniquement=True):
            self._agent.addItem(a["nom"])
        self._agent.setCurrentText("Agent Principal")

        self._resultat = QComboBox()
        self._resultat.addItems(RESULTATS)

        self._montant = QDoubleSpinBox()
        self._montant.setRange(0, 9_999_999)
        self._montant.setDecimals(3)
        self._montant.setSuffix(" DT")
        self._montant.setSpecialValueText("—")

        self._notes = QTextEdit()
        self._notes.setPlaceholderText("Détails de l'action, promesses, accord conclu…")
        self._notes.setFixedHeight(90)

        for lbl, w in [
            ("Type d'action *", self._type),
            ("Date", self._date),
            ("Agent", self._agent),
            ("Résultat", self._resultat),
            ("Montant (si paiement)", self._montant),
            ("Notes", self._notes),
        ]:
            form.addRow(lbl, w)

        # Avertissement quand "Paiement reçu" est sélectionné
        self._warn_pay = QLabel(
            "⚠️ <b>Paiement reçu</b> : cliquez Enregistrer pour ouvrir le module "
            "de paiement (lié aux chèques)."
        )
        self._warn_pay.setTextFormat(Qt.TextFormat.RichText)
        self._warn_pay.setWordWrap(True)
        self._warn_pay.setStyleSheet(
            "background:#FFF8E1;border:1px solid #F9A825;"
            "border-radius:6px;padding:8px;color:#795600;font-size:9pt;"
        )
        self._warn_pay.setVisible(False)
        form.addRow("", self._warn_pay)
        lay.addLayout(form)

        self._type.currentTextChanged.connect(self._on_type_changed)

        btns = QHBoxLayout()
        btns.addStretch()
        ok = PrimaryButton("Enregistrer")
        cancel = SecondaryButton("Annuler")
        ok.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel); btns.addWidget(ok)
        lay.addLayout(btns)

    def _on_type_changed(self, text: str):
        is_pay = (text == "Paiement reçu")
        self._warn_pay.setVisible(is_pay)
        # Désactiver le champ montant libre : il sera calculé dans SolderDialog
        self._montant.setEnabled(not is_pay)

    def _save(self):
        from datetime import datetime
        type_action = self._type.currentText()

        # → Paiement reçu : on redirige vers le module dédié (SolderDialog)
        # qui gère la liaison aux chèques, la remise et la table paiements.
        if type_action == "Paiement reçu":
            from ui.dialogs.solder_dialog import SolderDialog
            dlg = SolderDialog(self._dossier_id, self)
            result = dlg.exec()
            if result:
                self.accept()   # fermer aussi l'ActionDialog
            else:
                pass            # l'utilisateur a annulé, on reste ouvert
            return

        # → Autres types d'actions : enregistrement normal
        qd = self._date.date()
        dt = datetime(qd.year(), qd.month(), qd.day())
        montant = self._montant.value() if self._montant.value() > 0 else None
        dao.add_action(
            dossier_id  = self._dossier_id,
            type_action = type_action,
            agent       = self._agent.currentText(),
            resultat    = self._resultat.currentText(),
            montant     = montant,
            notes       = self._notes.toPlainText().strip(),
            date_action = dt,
        )
        self.accept()

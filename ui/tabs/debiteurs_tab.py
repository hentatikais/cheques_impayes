"""
ui/tabs/debiteurs_tab.py
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QMessageBox, QDialog, QFormLayout, QLineEdit,
    QComboBox, QTextEdit, QFrame
)
from PySide6.QtGui import QFont
from ui.font_helper import sans as _F
from PySide6.QtCore import Qt
import core.dao as dao
from ui.widgets import (
    StyledTable, SearchBar, PrimaryButton, SecondaryButton, DangerButton,
    CardWithTitle, SectionTitle, fmt_dt, fmt_money, C_RED, C_AMBER, C_GREEN,
    configure_searchable_combobox, resolve_combobox_text,
)

COLS = ["Raison sociale", "MF / CIN", "Téléphone", "Banque", "Incidents", "Risque"]
KEYS = ["raison_sociale", "matricule_fiscal", "telephone", "banque", "nb_incidents", "risque"]

GOUVERNORATS = [
    "Tunis","Ariana","Ben Arous","Manouba","Nabeul","Zaghouan","Bizerte",
    "Béja","Jendouba","Kef","Siliana","Sousse","Monastir","Mahdia",
    "Sfax","Kairouan","Kasserine","Sidi Bouzid","Gabès","Médenine",
    "Tataouine","Gafsa","Tozeur","Kébili",
]
BANQUES = [
    "STB","BNA","BIAT","Attijari Bank","UIB","BT","Amen Bank","ABC","ATB",
    "BH Bank","QNB Tunisie","Zitouna Bank","Al Baraka","BTL","UBCI","CIB",
    "Wifak Bank","BTK Bank","Chèques Postaux","BTE","TSB","BFT","TQB","BTS",
]


class DebiteurDialog(QDialog):
    def __init__(self, data: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Fiche débiteur")
        self.setMinimumWidth(520)
        self._data = data or {}

        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        def le(placeholder="", val=""):
            w = QLineEdit()
            w.setPlaceholderText(placeholder)
            w.setText(str(val) if val else "")
            return w

        self._rs    = le("Raison sociale / Nom *", self._data.get("raison_sociale",""))
        self._type  = QComboBox()
        self._type.addItems(["morale", "physique"])
        self._type.setCurrentText(self._data.get("type_personne","morale"))
        self._mf    = le("1234567A/M/A/000", self._data.get("matricule_fiscal",""))
        self._cin   = le("CIN", self._data.get("cin",""))
        self._gerant= le("Gérant / Responsable", self._data.get("gerant",""))
        self._tel   = le("+216 XX XXX XXX", self._data.get("telephone",""))
        self._tel2  = le("Téléphone 2", self._data.get("telephone2",""))
        self._email = le("email@société.tn", self._data.get("email",""))
        self._adr   = le("Adresse", self._data.get("adresse",""))

        self._gouv  = QComboBox()
        self._gouv.addItems(GOUVERNORATS)
        if self._data.get("gouvernorat") in GOUVERNORATS:
            self._gouv.setCurrentText(self._data["gouvernorat"])

        self._banque= QComboBox()
        configure_searchable_combobox(
            self._banque,
            BANQUES,
            select_text=self._data.get("banque") or None,
            placeholder="Tapez pour rechercher une banque…",
        )

        self._agence= le("Agence bancaire", self._data.get("agence_bancaire",""))
        self._secteur=le("Secteur d'activité", self._data.get("secteur",""))

        self._risque= QComboBox()
        self._risque.addItems(["faible","moyen","eleve","blacklist"])
        self._risque.setCurrentText(self._data.get("risque","faible"))

        self._notes = QTextEdit()
        self._notes.setPlaceholderText("Notes internes…")
        self._notes.setPlainText(self._data.get("notes",""))
        self._notes.setFixedHeight(80)

        for lbl, w in [
            ("Raison sociale *", self._rs),
            ("Type", self._type),
            ("Matricule fiscal", self._mf),
            ("CIN", self._cin),
            ("Gérant", self._gerant),
            ("Téléphone *", self._tel),
            ("Téléphone 2", self._tel2),
            ("Email", self._email),
            ("Adresse", self._adr),
            ("Gouvernorat", self._gouv),
            ("Banque", self._banque),
            ("Agence", self._agence),
            ("Secteur", self._secteur),
            ("Risque", self._risque),
            ("Notes", self._notes),
        ]:
            form.addRow(lbl, w)

        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        ok = PrimaryButton("Enregistrer")
        cancel = SecondaryButton("Annuler")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)

    def get_data(self) -> dict:
        return {
            "raison_sociale":  self._rs.text().strip(),
            "type_personne":   self._type.currentText(),
            "matricule_fiscal":self._mf.text().strip(),
            "cin":             self._cin.text().strip(),
            "gerant":          self._gerant.text().strip(),
            "telephone":       self._tel.text().strip(),
            "telephone2":      self._tel2.text().strip(),
            "email":           self._email.text().strip(),
            "adresse":         self._adr.text().strip(),
            "gouvernorat":     self._gouv.currentText(),
            "banque":          resolve_combobox_text(self._banque),
            "agence_bancaire": self._agence.text().strip(),
            "secteur":         self._secteur.text().strip(),
            "risque":          self._risque.currentText(),
            "notes":           self._notes.toPlainText().strip(),
        }


class DebiteursTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 12)
        root.setSpacing(12)

        title_row = QHBoxLayout()
        t = QLabel("👤 Débiteurs")
        t.setFont(_F(18,True))
        t.setStyleSheet("color:#1A1A2E;")
        title_row.addWidget(t)
        title_row.addStretch()
        self._btn_new  = PrimaryButton("+ Nouveau débiteur")
        self._btn_edit = SecondaryButton("Modifier")
        self._btn_del  = DangerButton("Supprimer")
        for b in [self._btn_edit, self._btn_del, self._btn_new]:
            title_row.addWidget(b)
        root.addLayout(title_row)

        self._search = SearchBar("Rechercher raison sociale, MF, téléphone…")
        self._search.search_changed.connect(lambda _: self._load())
        root.addWidget(self._search)

        self._table = StyledTable(COLS)
        self._table.set_col_keys(KEYS)
        self._table.setColumnWidth(0, 200)
        self._table.setColumnWidth(1, 130)
        self._table.setColumnWidth(2, 120)
        self._table.setColumnWidth(3, 100)
        self._table.setColumnWidth(4, 70)
        self._table.row_double_clicked.connect(self._edit)
        root.addWidget(self._table, 1)

        self._lbl_count = QLabel("0 débiteurs")
        self._lbl_count.setStyleSheet("color:#888; font-size:9pt;")
        root.addWidget(self._lbl_count)

        self._btn_new.clicked.connect(self._new)
        self._btn_edit.clicked.connect(lambda: self._edit(None))
        self._btn_del.clicked.connect(self._delete)

        self._load()

    def refresh(self):
        self._load()

    def _load(self):
        search = self._search.text().strip() or None
        try:
            rows = dao.list_debiteurs(search=search)
            self._table.load_rows(rows, KEYS)
            self._lbl_count.setText(f"{len(rows)} débiteur(s)")
        except Exception:
            pass

    def _new(self):
        dlg = DebiteurDialog(parent=self)
        if dlg.exec():
            data = dlg.get_data()
            if not data["raison_sociale"]:
                QMessageBox.warning(self, "Erreur", "Raison sociale obligatoire.")
                return
            try:
                dao.create_debiteur(data)
                self._load()
            except Exception as e:
                QMessageBox.critical(self, "Erreur DB", str(e))

    def _edit(self, row_data: dict | None):
        row = row_data or self._table.selected_row_data()
        if not row:
            QMessageBox.information(self, "Sélection", "Sélectionnez un débiteur.")
            return
        full = dao.get_debiteur(row["id"]) or row
        dlg = DebiteurDialog(data=full, parent=self)
        if dlg.exec():
            try:
                dao.update_debiteur(row["id"], dlg.get_data())
                self._load()
            except Exception as e:
                QMessageBox.critical(self, "Erreur DB", str(e))

    def _delete(self):
        row = self._table.selected_row_data()
        if not row:
            return
        rep = QMessageBox.question(
            self, "Confirmation",
            f"Supprimer le débiteur '{row.get('raison_sociale','')}'  ?\n"
            "Les dossiers associés seront orphelins.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if rep == QMessageBox.StandardButton.Yes:
            try:
                from core.database import execute
                execute("DELETE FROM debiteurs WHERE id=?", (row["id"],))
                self._load()
            except Exception as e:
                QMessageBox.critical(self, "Erreur DB", str(e))

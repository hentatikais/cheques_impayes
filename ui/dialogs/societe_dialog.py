"""
ui/dialogs/societe_dialog.py — Dialogue de création / modification d'une société émettrice
Enregistre : Nom, Identifiant unique (MF), Gérant (FR / AR), N° CIN et Date CIN du gérant.
Fournit aussi des helpers pour rendre les QComboBox de société recherchables par saisie directe.
"""
from __future__ import annotations
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)
import core.dao as dao
from ui.widgets import PrimaryButton, SecondaryButton, configure_searchable_combobox


def configure_societe_combobox(
    combo: QComboBox,
    include_empty: bool = True,
    select_id: int | None = None,
    use_default: bool = False,
):
    """Configure un QComboBox de société avec recherche par saisie directe et popup filtrée."""
    configure_searchable_combobox(
        combo,
        placeholder="Tapez pour rechercher une société…",
    )

    combo.blockSignals(True)
    combo.clear()
    if include_empty:
        combo.addItem("— Non précisée —", None)
        start_idx = 1
    else:
        start_idx = 0

    sel_idx = -1
    for i, s in enumerate(dao.list_societes(actifs_uniquement=True), start=start_idx):
        label = f"{s['nom']} (défaut)" if s.get("est_defaut") else s["nom"]
        combo.addItem(label, s["id"])
        if select_id is not None and s["id"] == select_id:
            sel_idx = i
        elif use_default and select_id is None and s.get("est_defaut"):
            sel_idx = i

    if sel_idx >= 0:
        combo.setCurrentIndex(sel_idx)
    elif include_empty:
        # Laisser le champ texte vide pour que le placeholder s'affiche et
        # que l'utilisateur puisse taper directement sans effacer "— Non précisée —"
        combo.setCurrentIndex(-1)
        combo.clearEditText()
    elif combo.count() > 0:
        combo.setCurrentIndex(0)
    le = combo.lineEdit()
    if le is not None:
        le.setCursorPosition(0)
    combo.blockSignals(False)


def resolve_societe_id(combo: QComboBox) -> int | None:
    """Retourne l'ID de la société sélectionnée ou saisie dans un QComboBox éditable."""
    text = combo.currentText().strip()
    if not text or text == "— Non précisée —":
        return None
    idx = combo.currentIndex()
    if idx >= 0 and combo.itemText(idx).strip() == text:
        data = combo.itemData(idx)
        return int(data) if data is not None else None
    needle = text.lower()
    for i in range(combo.count()):
        item_txt = combo.itemText(i).strip()
        clean_txt = item_txt.replace(" (défaut)", "").strip().lower()
        if item_txt.lower() == needle or clean_txt == needle:
            data = combo.itemData(i)
            return int(data) if data is not None else None
    # Recherche par identifiant unique / nom dans la base
    societes = dao.list_societes(actifs_uniquement=True)
    for s in societes:
        if (s.get("nom") or "").strip().lower() == needle:
            return int(s["id"])
        if (s.get("matricule_fiscal") or "").strip().lower() == needle:
            return int(s["id"])
    # Correspondance partielle unique (si >= 2 caractères saisis)
    if len(needle) >= 2:
        matches = [
            s for s in societes
            if needle in (s.get("nom") or "").strip().lower()
            or needle in (s.get("matricule_fiscal") or "").strip().lower()
        ]
        if len(matches) == 1:
            return int(matches[0]["id"])
    return None


def pending_societe_name(combo: QComboBox) -> str:
    """Retourne le nom saisi dans le combobox s'il ne correspond pas déjà à une société existante."""
    text = combo.currentText().strip()
    if not text or text == "— Non précisée —":
        return ""
    needle = text.replace(" (défaut)", "").strip().lower()
    for i in range(combo.count()):
        item_txt = combo.itemText(i).strip().replace(" (défaut)", "").strip().lower()
        if combo.itemData(i) is not None and item_txt == needle:
            return ""
    return text


class SocieteDialog(QDialog):
    """Fenêtre de création / édition d'une société émettrice de chèque / certificat."""

    def __init__(self, societe_data: dict | None = None, parent=None, initial_nom: str = ""):
        super().__init__(parent)
        self._edit = societe_data or {}
        self._initial_nom = (initial_nom or "").strip()
        is_edit = bool(self._edit.get("id"))
        self.setWindowTitle(
            "Modifier la société (certificat)" if is_edit else "Nouvelle société (certificat)"
        )
        self.setMinimumWidth(460)
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.setContentsMargins(18, 16, 18, 16)

        self._info = QLabel("")
        self._info.setWordWrap(True)
        self._info.setStyleSheet("color:#555; font-size:9pt;")
        lay.addWidget(self._info)

        form = QFormLayout()
        form.setSpacing(10)
        self._form = form

        self._type_personne = QComboBox()
        self._type_personne.addItem("🏢 Personne morale (شخص معنوي)", "morale")
        self._type_personne.addItem("👤 Personne physique (شخص طبيعي)", "physique")
        cur_tp = str(self._edit.get("type_personne") or "morale").strip().lower()
        tp_idx = self._type_personne.findData(cur_tp)
        self._type_personne.setCurrentIndex(tp_idx if tp_idx >= 0 else 0)
        self._type_personne.setFixedHeight(32)

        self._nom = QLineEdit(self._edit.get("nom") or self._initial_nom)
        self._nom.setFixedHeight(32)

        self._id_unique = QLineEdit(self._edit.get("matricule_fiscal") or "")
        self._id_unique.setFixedHeight(32)

        self._gerant_fr = QLineEdit(self._edit.get("gerant_fr") or "")
        self._gerant_fr.setPlaceholderText("Nom et prénom du gérant (FR)")
        self._gerant_fr.setFixedHeight(32)

        self._gerant_ar = QLineEdit(self._edit.get("gerant_ar") or "")
        self._gerant_ar.setPlaceholderText("اسم ولقب الوكيل (بالعربية)")
        self._gerant_ar.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._gerant_ar.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._gerant_ar.setFixedHeight(32)

        self._gerant_cin = QLineEdit(self._edit.get("gerant_cin") or "")
        self._gerant_cin.setPlaceholderText("Ex: 08123456")
        self._gerant_cin.setFixedHeight(32)

        raw_dt = str(self._edit.get("gerant_cin_date") or "")[:10]
        qd = QDate.fromString(raw_dt, "yyyy-MM-dd")
        self._chk_cin_date = QCheckBox("Renseigner")
        self._chk_cin_date.setChecked(qd.isValid())

        self._gerant_cin_date = QDateEdit()
        self._gerant_cin_date.setCalendarPopup(True)
        self._gerant_cin_date.setDisplayFormat("dd/MM/yyyy")
        self._gerant_cin_date.setDate(qd if qd.isValid() else QDate.currentDate())
        self._gerant_cin_date.setEnabled(qd.isValid())
        self._gerant_cin_date.setFixedHeight(32)
        self._chk_cin_date.toggled.connect(self._gerant_cin_date.setEnabled)

        dt_row = QHBoxLayout()
        dt_row.setContentsMargins(0, 0, 0, 0)
        dt_row.setSpacing(8)
        dt_row.addWidget(self._chk_cin_date)
        dt_row.addWidget(self._gerant_cin_date, 1)
        dt_w = QWidget()
        dt_w.setLayout(dt_row)

        self._lbl_nom = QLabel("Nom société * :")
        self._lbl_id_unique = QLabel("Identifiant unique :")
        self._lbl_cin = QLabel("N° CIN gérant :")

        form.addRow("Type * :", self._type_personne)
        form.addRow(self._lbl_nom, self._nom)
        form.addRow(self._lbl_id_unique, self._id_unique)
        form.addRow("Gérant (FR) :", self._gerant_fr)
        form.addRow("Gérant (AR) :", self._gerant_ar)
        form.addRow(self._lbl_cin, self._gerant_cin)
        form.addRow("Date CIN :", dt_w)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = SecondaryButton("Annuler")
        btn_ok = PrimaryButton("💾 Enregistrer")
        btn_cancel.clicked.connect(self.reject)
        btn_ok.clicked.connect(self._on_save)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        lay.addLayout(btns)

        self._type_personne.currentIndexChanged.connect(lambda _i=0: self._on_type_changed())
        self._on_type_changed()

    def _current_type(self) -> str:
        val = self._type_personne.currentData()
        return str(val or "morale")

    def _on_type_changed(self):
        is_phys = self._current_type() == "physique"
        is_edit = bool(self._edit.get("id"))
        if is_phys:
            self.setWindowTitle(
                "Modifier la personne physique (certificat)"
                if is_edit else "Nouvelle personne physique (certificat)"
            )
            self._info.setText(
                "Renseignez les informations de la personne physique (commerçant / particulier) "
                "ayant versé le chèque ou la traite (certificat de paiement)."
            )
            self._lbl_nom.setText("Nom & Prénom * :")
            self._nom.setPlaceholderText("Nom et prénom complet *")
            self._lbl_id_unique.setText("MF / Patente :")
            self._id_unique.setPlaceholderText("Optionnel (patente / MF si commerçant)")
            self._lbl_cin.setText("N° CIN :")
        else:
            self.setWindowTitle(
                "Modifier la société (certificat)"
                if is_edit else "Nouvelle société (certificat)"
            )
            self._info.setText(
                "Renseignez les informations de la société (personne morale) ayant versé "
                "le chèque ou la traite (certificat de paiement)."
            )
            self._lbl_nom.setText("Nom société * :")
            self._nom.setPlaceholderText("Raison sociale de la société *")
            self._lbl_id_unique.setText("Identifiant unique :")
            self._id_unique.setPlaceholderText("Ex: 0925722W / Identifiant unique")
            self._lbl_cin.setText("N° CIN gérant :")

        self._form.setRowVisible(self._gerant_fr, not is_phys)
        self._form.setRowVisible(self._gerant_ar, not is_phys)
        self.adjustSize()

    def get_data(self) -> dict:
        tp = self._current_type()
        is_phys = tp == "physique"
        nom = self._nom.text().strip()
        mf = self._id_unique.text().strip()
        return {
            "type_personne": tp,
            "nom": nom,
            "matricule_fiscal": mf,
            "gerant_fr": "" if is_phys else self._gerant_fr.text().strip(),
            "gerant_ar": "" if is_phys else self._gerant_ar.text().strip(),
            "gerant_cin": self._gerant_cin.text().strip(),
            "gerant_cin_date": (
                self._gerant_cin_date.date().toString("yyyy-MM-dd")
                if self._chk_cin_date.isChecked()
                else ""
            ),
        }

    def _on_save(self):
        if not self._nom.text().strip():
            msg = (
                "Le nom et prénom est obligatoire."
                if self._current_type() == "physique"
                else "Le nom de la société est obligatoire."
            )
            QMessageBox.warning(self, "Champ requis", msg)
            self._nom.setFocus()
            return
        self.accept()

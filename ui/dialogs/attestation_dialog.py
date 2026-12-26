"""
ui/dialogs/attestation_dialog.py — Dialogue d'attestation de paiement de chèque
Permet de prévisualiser, modifier l'en-tête (FR/AR + logo), choisir la langue
(Français / العربية / Bilingue), exporter en PDF et imprimer.
"""
from __future__ import annotations
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import core.dao as dao
from reports.attestation_generator import (
    build_attestation_html,
    build_attestations_par_cheque_html,
    export_attestation_pdf,
    header_to_societe_fields,
    load_attestation_data,
    load_attestation_header,
    mode_to_ar,
    print_preview_attestation,
    save_attestation_header,
    societe_to_header,
)
from ui.font_helper import sans as _F
from ui.widgets import PrimaryButton, SecondaryButton

_GRP_STYLE = (
    "QGroupBox{font-weight:700;font-size:9pt;color:#1A1A2E;"
    "border:1px solid #DDE3ED;border-radius:8px;"
    "margin-top:10px;padding-top:12px;background:white;}"
    "QGroupBox::title{subcontrol-origin:margin;left:12px;"
    "padding:0 5px;background:white;}"
)

_INPUT_STYLE = (
    "QLineEdit,QComboBox,QDateEdit,QDoubleSpinBox,QTextEdit{"
    "border:1px solid #CDD5E0;border-radius:5px;"
    "padding:3px 7px;font-size:9pt;color:#222;background:white;}"
    "QLineEdit:focus,QComboBox:focus,QDateEdit:focus,QDoubleSpinBox:focus,QTextEdit:focus{"
    "border-color:#0F6E56;}"
)


class AttestationHeaderEditor(QWidget):
    """Formulaire réutilisable d'édition de l'en-tête / pied de page FR & AR."""

    changed = Signal()

    def __init__(self, parent=None, societe_id: int | None = None):
        super().__init__(parent)
        self._societe_id: int | None = societe_id
        self._societe_nom: str = ""
        self.setStyleSheet(_INPUT_STYLE)
        self._build_ui()
        self.reload()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 8, 6, 8)
        root.setSpacing(10)

        # ── En-tête Français ──────────────────────────────────────────────
        grp_fr = QGroupBox("En-tête Français (LTR)")
        grp_fr.setStyleSheet(_GRP_STYLE)
        f_fr = QFormLayout(grp_fr)
        f_fr.setSpacing(7)
        f_fr.setContentsMargins(10, 8, 10, 10)

        self._fr_titre = QLineEdit()
        self._fr_titre.setPlaceholderText("Raison sociale / Nom de la société")
        self._fr_sub = QLineEdit()
        self._fr_sub.setPlaceholderText("Ex: Vente de meubles & équipements")
        self._fr_det = QTextEdit()
        self._fr_det.setPlaceholderText("Adresse, Matricule Fiscal, Tél, Email…")
        self._fr_det.setFixedHeight(64)
        self._fr_ville = QLineEdit()
        self._fr_ville.setPlaceholderText("Tunis")
        self._fr_pied = QLineEdit()
        self._fr_pied.setPlaceholderText("Texte optionnel de pied de page")

        f_fr.addRow("Titre :", self._fr_titre)
        f_fr.addRow("Sous-titre :", self._fr_sub)
        f_fr.addRow("Détails :", self._fr_det)
        f_fr.addRow("Ville :", self._fr_ville)
        f_fr.addRow("Pied de page :", self._fr_pied)
        root.addWidget(grp_fr)

        # ── En-tête Arabe ─────────────────────────────────────────────────
        grp_ar = QGroupBox("En-tête Arabe / الترويسة بالعربية (RTL)")
        grp_ar.setStyleSheet(_GRP_STYLE)
        f_ar = QFormLayout(grp_ar)
        f_ar.setSpacing(7)
        f_ar.setContentsMargins(10, 8, 10, 10)

        def _rtl_line(ph: str) -> QLineEdit:
            le = QLineEdit()
            le.setPlaceholderText(ph)
            le.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            le.setAlignment(Qt.AlignmentFlag.AlignRight)
            return le

        self._ar_titre = _rtl_line("الاسم التجاري / اسم الشركة")
        self._ar_sub = _rtl_line("مثال: تجارة الأثاث والتجهيزات")
        self._ar_det = QTextEdit()
        self._ar_det.setPlaceholderText("العنوان، المعرف الجبائي، الهاتف، البريد الإلكتروني…")
        self._ar_det.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._ar_det.setFixedHeight(64)
        self._ar_ville = _rtl_line("تونس")
        self._ar_pied = _rtl_line("نص اختياري أسفل الوثيقة")

        f_ar.addRow("Titre (AR) :", self._ar_titre)
        f_ar.addRow("Sous-titre (AR) :", self._ar_sub)
        f_ar.addRow("Détails (AR) :", self._ar_det)
        f_ar.addRow("Ville (AR) :", self._ar_ville)
        f_ar.addRow("Pied (AR) :", self._ar_pied)
        root.addWidget(grp_ar)

        # ── Gérant de la société émettrice ────────────────────────────────
        grp_ger = QGroupBox("Gérant de la société émettrice (qui a versé le chèque)")
        grp_ger.setStyleSheet(_GRP_STYLE)
        f_ger = QFormLayout(grp_ger)
        f_ger.setSpacing(7)
        f_ger.setContentsMargins(10, 8, 10, 10)
        self._soc_gerant_fr = QLineEdit()
        self._soc_gerant_fr.setPlaceholderText("Nom et prénom du gérant (FR)")
        self._soc_gerant_ar = _rtl_line("اسم ولقب الوكيل (بالعربية)")
        self._soc_gerant_cin = QLineEdit()
        self._soc_gerant_cin.setPlaceholderText("N° CIN du gérant (optionnel)")
        self._chk_soc_cin_date = QCheckBox("Renseigner")
        self._soc_gerant_cin_date = QDateEdit()
        self._soc_gerant_cin_date.setCalendarPopup(True)
        self._soc_gerant_cin_date.setDisplayFormat("dd/MM/yyyy")
        self._soc_gerant_cin_date.setDate(QDate.currentDate())
        self._soc_gerant_cin_date.setEnabled(False)
        self._chk_soc_cin_date.toggled.connect(self._soc_gerant_cin_date.setEnabled)
        _cin_dt_row = QHBoxLayout()
        _cin_dt_row.setContentsMargins(0, 0, 0, 0)
        _cin_dt_row.setSpacing(6)
        _cin_dt_row.addWidget(self._chk_soc_cin_date)
        _cin_dt_row.addWidget(self._soc_gerant_cin_date, 1)
        _cin_dt_w = QWidget()
        _cin_dt_w.setLayout(_cin_dt_row)
        f_ger.addRow("Gérant (FR) :", self._soc_gerant_fr)
        f_ger.addRow("Gérant (AR) :", self._soc_gerant_ar)
        f_ger.addRow("N° CIN :", self._soc_gerant_cin)
        f_ger.addRow("Date CIN :", _cin_dt_w)
        root.addWidget(grp_ger)

        # ── Logo ──────────────────────────────────────────────────────────
        grp_logo = QGroupBox("Logo (optionnel)")
        grp_logo.setStyleSheet(_GRP_STYLE)
        logo_lay = QHBoxLayout(grp_logo)
        logo_lay.setContentsMargins(10, 8, 10, 10)
        self._logo_path = QLineEdit()
        self._logo_path.setPlaceholderText("Aucun logo sélectionné…")
        self._logo_path.setReadOnly(True)
        btn_browse = SecondaryButton("Parcourir…")
        btn_browse.setFixedHeight(28)
        btn_browse.clicked.connect(self._browse_logo)
        btn_clear = SecondaryButton("Effacer")
        btn_clear.setFixedHeight(28)
        btn_clear.clicked.connect(lambda: self._logo_path.clear())
        logo_lay.addWidget(self._logo_path, 1)
        logo_lay.addWidget(btn_browse)
        logo_lay.addWidget(btn_clear)
        root.addWidget(grp_logo)

        # ── Bouton sauvegarder ────────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._btn_save = PrimaryButton("💾 Enregistrer l'en-tête")
        self._btn_save.setFixedHeight(34)
        self._btn_save.clicked.connect(self.save_to_db)
        btn_row.addWidget(self._btn_save)
        root.addLayout(btn_row)
        root.addStretch()

        # Connexions signal changed
        for le in (
            self._fr_titre, self._fr_sub, self._fr_ville, self._fr_pied,
            self._ar_titre, self._ar_sub, self._ar_ville, self._ar_pied,
            self._soc_gerant_fr, self._soc_gerant_ar, self._soc_gerant_cin,
            self._logo_path,
        ):
            le.textChanged.connect(lambda _text="": self.changed.emit())
        self._fr_det.textChanged.connect(lambda: self.changed.emit())
        self._ar_det.textChanged.connect(lambda: self.changed.emit())
        self._chk_soc_cin_date.toggled.connect(lambda _c=False: self.changed.emit())
        self._soc_gerant_cin_date.dateChanged.connect(lambda _d=None: self.changed.emit())

    def _browse_logo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choisir un logo", "", "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if path:
            self._logo_path.setText(path)

    def set_societe(self, societe_id: int | None, nom: str = ""):
        self._societe_id = societe_id
        self._societe_nom = nom
        if nom:
            self._btn_save.setText(f"💾 Enregistrer pour : {nom}")
        else:
            self._btn_save.setText("💾 Enregistrer l'en-tête")
        self.reload()

    def load_from_cfg(self, cfg: dict):
        widgets = (
            self._fr_titre, self._fr_sub, self._fr_det, self._fr_ville, self._fr_pied,
            self._ar_titre, self._ar_sub, self._ar_det, self._ar_ville, self._ar_pied,
            self._soc_gerant_fr, self._soc_gerant_ar, self._soc_gerant_cin,
            self._logo_path,
        )
        for w in widgets:
            w.blockSignals(True)
        self._fr_titre.setText(cfg.get("att_entete_fr_titre", ""))
        self._fr_sub.setText(cfg.get("att_entete_fr_sous_titre", ""))
        self._fr_det.setPlainText(cfg.get("att_entete_fr_details", ""))
        self._fr_ville.setText(cfg.get("att_ville_fr", "Tunis"))
        self._fr_pied.setText(cfg.get("att_pied_fr", ""))
        self._ar_titre.setText(cfg.get("att_entete_ar_titre", ""))
        self._ar_sub.setText(cfg.get("att_entete_ar_sous_titre", ""))
        self._ar_det.setPlainText(cfg.get("att_entete_ar_details", ""))
        self._ar_ville.setText(cfg.get("att_ville_ar", "تونس"))
        self._ar_pied.setText(cfg.get("att_pied_ar", ""))
        self._soc_gerant_fr.setText(cfg.get("att_gerant_fr", ""))
        self._soc_gerant_ar.setText(cfg.get("att_gerant_ar", ""))
        self._soc_gerant_cin.setText(cfg.get("att_gerant_cin", ""))
        self._chk_soc_cin_date.blockSignals(True)
        self._soc_gerant_cin_date.blockSignals(True)
        _raw_cdt = str(cfg.get("att_gerant_cin_date") or "")[:10]
        _qcdt = QDate.fromString(_raw_cdt, "yyyy-MM-dd")
        self._chk_soc_cin_date.setChecked(_qcdt.isValid())
        self._soc_gerant_cin_date.setDate(_qcdt if _qcdt.isValid() else QDate.currentDate())
        self._soc_gerant_cin_date.setEnabled(_qcdt.isValid())
        self._chk_soc_cin_date.blockSignals(False)
        self._soc_gerant_cin_date.blockSignals(False)
        self._logo_path.setText(cfg.get("att_logo_path", ""))
        for w in widgets:
            w.blockSignals(False)
        self.changed.emit()

    def reload(self):
        cfg = load_attestation_header(societe_id=self._societe_id)
        self.load_from_cfg(cfg)

    def values(self) -> dict:
        return {
            "att_entete_fr_titre":      self._fr_titre.text().strip(),
            "att_entete_fr_sous_titre": self._fr_sub.text().strip(),
            "att_entete_fr_details":    self._fr_det.toPlainText().strip(),
            "att_ville_fr":             self._fr_ville.text().strip() or "Tunis",
            "att_pied_fr":              self._fr_pied.text().strip(),
            "att_entete_ar_titre":      self._ar_titre.text().strip(),
            "att_entete_ar_sous_titre": self._ar_sub.text().strip(),
            "att_entete_ar_details":    self._ar_det.toPlainText().strip(),
            "att_ville_ar":             self._ar_ville.text().strip() or "تونس",
            "att_pied_ar":              self._ar_pied.text().strip(),
            "att_gerant_fr":            self._soc_gerant_fr.text().strip(),
            "att_gerant_ar":            self._soc_gerant_ar.text().strip(),
            "att_gerant_cin":           self._soc_gerant_cin.text().strip(),
            "att_gerant_cin_date":      (
                self._soc_gerant_cin_date.date().toString("yyyy-MM-dd")
                if self._chk_soc_cin_date.isChecked()
                else ""
            ),
            "att_logo_path":            self._logo_path.text().strip(),
        }

    def save_to_db(self):
        try:
            save_attestation_header(self.values(), societe_id=self._societe_id)
            label = f" pour « {self._societe_nom} »" if self._societe_nom else ""
            QMessageBox.information(
                self, "En-tête enregistré",
                f"✅ L'en-tête des attestations{label} a été enregistré."
            )
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'enregistrer l'en-tête :\n{e}")


class AttestationDialog(QDialog):
    """Dialogue principal : édition + aperçu en direct + export PDF / impression."""

    def __init__(
        self,
        cheque_id: int | None = None,
        cheque_ids: list[int] | None = None,
        dossier_id: int | None = None,
        paiement_id: int | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Attestation de paiement de chèque (FR / AR)")
        self.resize(1200, 780)
        self.setMinimumSize(960, 640)

        cids = list(cheque_ids) if cheque_ids else ([] if cheque_id is None else [cheque_id])
        self._data = load_attestation_data(
            cheque_ids=cids or None,
            dossier_id=dossier_id,
            paiement_id=paiement_id,
        )
        self._dossier_id: int | None = self._data.get("dossier_id")
        self._cheque_ids: list[int] = list(self._data.get("cheque_ids") or [])
        self._lang = "fr"
        self._has_multi_societes = False
        self._build_ui()
        self._populate_form()
        self._load_societes_combo(select_id=self._data.get("societe_id"))
        self._update_multi_cred_banner()
        if self._has_multi_societes:
            self._check_only_selected_societe()
        self._recalc_montant_from_checked()
        self._update_cert_badge()
        self._refresh_preview()

    # ── UI ─────────────────────────────────────────────────────────────────
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Header sombre
        hdr = QFrame()
        hdr.setFixedHeight(62)
        hdr.setStyleSheet("background:#1A1A2E;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(20, 0, 20, 0)
        hl.setSpacing(12)

        lbl_title = QLabel("📜  Attestation de paiement de chèque")
        lbl_title.setFont(_F(14, True))
        lbl_title.setStyleSheet("color:white;border:none;")
        hl.addWidget(lbl_title)
        hl.addStretch()

        # Sélecteur rapide de langue dans le bandeau supérieur
        self._lang_btns: dict[str, QPushButton] = {}
        for code, text in [
            ("fr", "Français"),
            ("ar", "العربية"),
            ("both", "Bilingue (FR + AR)"),
        ]:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setFixedHeight(32)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, c=code: self._set_lang(c))
            self._lang_btns[code] = btn
            hl.addWidget(btn)
        self._style_lang_buttons()
        outer.addWidget(hdr)

        # Corps : splitter gauche (formulaires) / droite (aperçu A4)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(4)
        splitter.setStyleSheet("QSplitter::handle{background:#DDE3ED;}")

        # ── Panneau gauche ────────────────────────────────────────────────
        left_tabs = QTabWidget()
        left_tabs.setMinimumWidth(390)
        left_tabs.setMaximumWidth(520)
        left_tabs.setStyleSheet("""
            QTabWidget::pane { border:none; border-right:1px solid #DDE3ED; background:#F5F6FA; }
            QTabBar::tab { background:#E1E5ED; color:#555; padding:9px 18px;
                           font-size:9pt; font-weight:600; margin-right:2px; }
            QTabBar::tab:selected { background:#F5F6FA; color:#0F6E56;
                                    border-bottom:2px solid #0F6E56; }
        """)

        # Tab 1 : Données attestation
        scroll_doc = QScrollArea()
        scroll_doc.setWidgetResizable(True)
        scroll_doc.setFrameShape(QFrame.Shape.NoFrame)
        doc_container = QWidget()
        doc_container.setStyleSheet("background:#F5F6FA;" + _INPUT_STYLE)
        doc_lay = QVBoxLayout(doc_container)
        doc_lay.setContentsMargins(10, 8, 10, 10)
        doc_lay.setSpacing(10)

        # Groupe société émettrice (liée au chèque)
        grp_soc = QGroupBox("Société émettrice du certificat (liée au chèque)")
        grp_soc.setStyleSheet(_GRP_STYLE)
        soc_lay = QHBoxLayout(grp_soc)
        soc_lay.setContentsMargins(10, 8, 10, 10)
        soc_lay.setSpacing(6)
        self._cmb_societe = QComboBox()
        self._cmb_societe.currentIndexChanged.connect(self._on_societe_changed)
        self._cmb_societe.currentTextChanged.connect(lambda _t="": self._on_societe_changed())
        self._btn_edit_soc = SecondaryButton("✏️")
        self._btn_edit_soc.setFixedHeight(28)
        self._btn_edit_soc.setToolTip("Modifier la société sélectionnée")
        self._btn_edit_soc.clicked.connect(self._edit_societe_inline)
        btn_add_soc = SecondaryButton("+ Société")
        btn_add_soc.setFixedHeight(28)
        btn_add_soc.clicked.connect(self._add_societe_inline)
        soc_lay.addWidget(self._cmb_societe, 1)
        soc_lay.addWidget(self._btn_edit_soc)
        soc_lay.addWidget(btn_add_soc)
        doc_lay.addWidget(grp_soc)

        # Bandeau d'alerte multi-créditeurs
        self._lbl_multi_cred = QLabel("")
        self._lbl_multi_cred.setWordWrap(True)
        self._lbl_multi_cred.setStyleSheet(
            "background:#FEF3C7; color:#92400E; border:1px solid #F59E0B;"
            "border-radius:6px; padding:7px 10px; font-size:8.5pt; font-weight:600;"
        )
        self._lbl_multi_cred.setVisible(False)
        doc_lay.addWidget(self._lbl_multi_cred)

        # Groupe document
        grp_doc = QGroupBox("Informations attestation")
        grp_doc.setStyleSheet(_GRP_STYLE)
        f_doc = QFormLayout(grp_doc)
        f_doc.setSpacing(7)
        f_doc.setContentsMargins(10, 8, 10, 10)

        self._ref_att = QLineEdit()
        self._date_del = QDateEdit()
        self._date_del.setCalendarPopup(True)
        self._date_del.setDisplayFormat("dd/MM/yyyy")
        self._num_dos = QLineEdit()
        f_doc.addRow("Référence :", self._ref_att)
        f_doc.addRow("Date délivrance :", self._date_del)
        f_doc.addRow("N° Dossier :", self._num_dos)
        doc_lay.addWidget(grp_doc)

        # Groupe débiteur
        grp_deb = QGroupBox("Débiteur / Payeur")
        grp_deb.setStyleSheet(_GRP_STYLE)
        f_deb = QFormLayout(grp_deb)
        f_deb.setSpacing(7)
        f_deb.setContentsMargins(10, 8, 10, 10)

        self._deb_fr = QLineEdit()
        self._deb_ar = QLineEdit()
        self._deb_ar.setPlaceholderText("اختياري — إذا تُرك فارغاً يُستعمل الاسم أعلاه")
        self._deb_ar.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._deb_ar.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._gerant_fr = QLineEdit()
        self._gerant_fr.setPlaceholderText("Nom du gérant (optionnel)")
        self._gerant_ar = QLineEdit()
        self._gerant_ar.setPlaceholderText("اسم الوكيل (اختياري)")
        self._gerant_ar.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._gerant_ar.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._cin = QLineEdit()
        self._cin.setPlaceholderText("N° CIN (ex: 07654321)")
        self._deb_id = QLineEdit()
        self._deb_id.setPlaceholderText("Matricule fiscal (optionnel)")
        f_deb.addRow("Nom (FR) :", self._deb_fr)
        f_deb.addRow("Nom (AR) :", self._deb_ar)
        f_deb.addRow("Gérant (FR) :", self._gerant_fr)
        f_deb.addRow("Gérant (AR) :", self._gerant_ar)
        f_deb.addRow("N° CIN :", self._cin)
        f_deb.addRow("MF / Autre :", self._deb_id)
        doc_lay.addWidget(grp_deb)

        # Groupe paiement
        grp_pay = QGroupBox("Détails du paiement")
        grp_pay.setStyleSheet(_GRP_STYLE)
        f_pay = QFormLayout(grp_pay)
        f_pay.setSpacing(7)
        f_pay.setContentsMargins(10, 8, 10, 10)

        self._date_pay = QDateEdit()
        self._date_pay.setCalendarPopup(True)
        self._date_pay.setDisplayFormat("dd/MM/yyyy")
        self._mode_fr = QComboBox()
        self._mode_fr.setEditable(True)
        self._mode_fr.addItems([
            "Espèces", "Virement bancaire", "Versement bancaire",
            "Chèque de remplacement", "Carte bancaire", "Traite",
        ])
        self._mode_ar = QLineEdit()
        self._mode_ar.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._mode_ar.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._ref_pay = QLineEdit()
        self._ref_pay.setPlaceholderText("N° virement / reçu (optionnel)")
        self._montant = QDoubleSpinBox()
        self._montant.setRange(0, 999_999_999)
        self._montant.setDecimals(3)
        self._montant.setSuffix(" DT")

        f_pay.addRow("Date paiement :", self._date_pay)
        f_pay.addRow("Mode (FR) :", self._mode_fr)
        f_pay.addRow("Mode (AR) :", self._mode_ar)
        f_pay.addRow("Réf. paiement :", self._ref_pay)
        f_pay.addRow("Montant payé :", self._montant)
        doc_lay.addWidget(grp_pay)

        # Groupe chèques (sélectionnable / modifiable / supprimable avant impression)
        grp_chq = QGroupBox("Chèque(s) concerné(s) — cocher / modifier / retirer")
        grp_chq.setStyleSheet(_GRP_STYLE)
        chq_l = QVBoxLayout(grp_chq)
        chq_l.setContentsMargins(8, 8, 8, 8)
        chq_l.setSpacing(6)

        self._chk_par_cheque = QCheckBox("📄 Imprimer 1 attestation séparée par chèque (en-tête propre à chaque créditeur)")
        self._chk_par_cheque.setStyleSheet("color:#0F6E56; font-size:8.5pt; font-weight:600;")
        self._chk_par_cheque.toggled.connect(self._on_mode_par_cheque_toggled)
        chq_l.addWidget(self._chk_par_cheque)

        chq_tools = QHBoxLayout()
        chq_tools.setSpacing(4)
        for txt, slot in [
            ("☑ Tous", lambda: self._check_all_cheques(True)),
            ("☐ Aucun", lambda: self._check_all_cheques(False)),
            ("🏢 Cette société", self._check_only_selected_societe),
            ("🗑 Retirer", self._remove_selected_cheque_row),
        ]:
            b = SecondaryButton(txt)
            b.setFixedHeight(25)
            b.setStyleSheet(
                "QPushButton{background:#F8FAFC;color:#1A1A2E;border:1px solid #CBD5E1;"
                "border-radius:4px;padding:0 7px;font-size:8pt;font-weight:600;}"
                "QPushButton:hover{background:#E2E8F0;}"
            )
            b.clicked.connect(slot)
            chq_tools.addWidget(b)
        chq_tools.addStretch()
        chq_l.addLayout(chq_tools)

        self._tbl_chq = QTableWidget(0, 6)
        self._tbl_chq.setHorizontalHeaderLabels(["✓", "N° Chèque", "Banque", "Date", "Montant", "Société"])
        self._tbl_chq.verticalHeader().setVisible(False)
        self._tbl_chq.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        hdr_chq = self._tbl_chq.horizontalHeader()
        hdr_chq.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._tbl_chq.setColumnWidth(0, 28)
        for ci in range(1, 6):
            hdr_chq.setSectionResizeMode(ci, QHeaderView.ResizeMode.Stretch)
        self._tbl_chq.setMinimumHeight(150)
        self._tbl_chq.setMaximumHeight(220)
        chq_l.addWidget(self._tbl_chq)
        doc_lay.addWidget(grp_chq)

        # Observations & Signataire
        grp_opt = QGroupBox("Observations & Signature")
        grp_opt.setStyleSheet(_GRP_STYLE)
        f_opt = QFormLayout(grp_opt)
        f_opt.setSpacing(7)
        f_opt.setContentsMargins(10, 8, 10, 10)
        self._obs = QTextEdit()
        self._obs.setPlaceholderText("Remarques optionnelles…")
        self._obs.setFixedHeight(52)
        self._sig_fr = QLineEdit()
        self._sig_ar = QLineEdit()
        self._sig_ar.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._sig_ar.setAlignment(Qt.AlignmentFlag.AlignRight)
        f_opt.addRow("Observations :", self._obs)
        f_opt.addRow("Signataire (FR) :", self._sig_fr)
        f_opt.addRow("Signataire (AR) :", self._sig_ar)
        doc_lay.addWidget(grp_opt)
        doc_lay.addStretch()

        scroll_doc.setWidget(doc_container)
        left_tabs.addTab(scroll_doc, "📄 Attestation")

        # Tab 2 : En-tête modifiable
        scroll_hdr = QScrollArea()
        scroll_hdr.setWidgetResizable(True)
        scroll_hdr.setFrameShape(QFrame.Shape.NoFrame)
        scroll_hdr.setStyleSheet("background:#F5F6FA;")
        self._hdr_editor = AttestationHeaderEditor()
        self._hdr_editor.setStyleSheet("background:#F5F6FA;" + _INPUT_STYLE)
        scroll_hdr.setWidget(self._hdr_editor)
        left_tabs.addTab(scroll_hdr, "✏️ En-tête")

        splitter.addWidget(left_tabs)

        # ── Panneau droit : aperçu A4 en direct ───────────────────────────
        preview_wrap = QFrame()
        preview_wrap.setStyleSheet("background:#DCE2EC;")
        pw_lay = QVBoxLayout(preview_wrap)
        pw_lay.setContentsMargins(18, 14, 18, 14)

        lbl_prev = QLabel("Aperçu en direct (format A4)")
        lbl_prev.setStyleSheet("color:#4A5568; font-size:9pt; font-weight:600; border:none;")
        pw_lay.addWidget(lbl_prev)

        self._preview = QTextBrowser()
        self._preview.setOpenExternalLinks(False)
        self._preview.setStyleSheet(
            "QTextBrowser{background:white; border:1px solid #B8C2D1; padding:18px;}"
        )
        self._preview.document().setDefaultFont(QFont("Tahoma", 10))
        pw_lay.addWidget(self._preview, 1)

        splitter.addWidget(preview_wrap)
        splitter.setSizes([430, 770])
        outer.addWidget(splitter, 1)

        # Barre inférieure d'actions
        foot = QFrame()
        foot.setFixedHeight(56)
        foot.setStyleSheet("background:white; border-top:1px solid #DDE3ED;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(20, 0, 20, 0)
        fl.setSpacing(10)

        self._chk_mark_cert = QCheckBox("Marquer le certificat comme délivré (ce(s) chèque(s))")
        self._chk_mark_cert.setStyleSheet("color:#1A1A2E;font-size:9pt;font-weight:600;")
        self._chk_mark_cert.setChecked(bool(self._cheque_ids))
        self._chk_mark_cert.setVisible(bool(self._cheque_ids))

        self._lbl_cert_badge = QLabel("")
        self._lbl_cert_badge.setStyleSheet("font-size:8.5pt;font-weight:600;padding:2px 8px;border-radius:6px;")
        self._lbl_cert_badge.setVisible(bool(self._cheque_ids))

        btn_pdf = SecondaryButton("📥 Exporter en PDF")
        btn_pdf.setFixedHeight(36)
        btn_pdf.clicked.connect(self._export_pdf)

        btn_print = PrimaryButton("🖨️ Aperçu & Imprimer")
        btn_print.setFixedHeight(36)
        btn_print.clicked.connect(self._print_preview)

        btn_close = SecondaryButton("Fermer")
        btn_close.setFixedHeight(36)
        btn_close.clicked.connect(self.accept)

        fl.addWidget(self._chk_mark_cert)
        fl.addWidget(self._lbl_cert_badge)
        fl.addStretch()
        fl.addWidget(btn_pdf)
        fl.addWidget(btn_print)
        fl.addWidget(btn_close)
        outer.addWidget(foot)
        self._update_cert_badge()

        # Connexions mise à jour temps réel
        for le in (
            self._ref_att, self._num_dos, self._deb_fr, self._deb_ar,
            self._gerant_fr, self._gerant_ar, self._cin, self._deb_id,
            self._mode_ar, self._ref_pay, self._sig_fr, self._sig_ar,
        ):
            le.textChanged.connect(self._refresh_preview)
        self._mode_fr.currentTextChanged.connect(self._on_mode_fr_changed)
        self._date_del.dateChanged.connect(self._refresh_preview)
        self._date_pay.dateChanged.connect(self._refresh_preview)
        self._montant.valueChanged.connect(self._refresh_preview)
        self._obs.textChanged.connect(self._refresh_preview)
        self._tbl_chq.itemChanged.connect(self._on_chq_table_changed)
        self._hdr_editor.changed.connect(self._refresh_preview)

    # ── Helpers ────────────────────────────────────────────────────────────
    def _style_lang_buttons(self):
        for code, btn in self._lang_btns.items():
            active = code == self._lang
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    "QPushButton{background:#0F6E56;color:white;border:1px solid #9FE1CB;"
                    "border-radius:6px;padding:0 14px;font-weight:bold;font-size:9pt;}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton{background:rgba(255,255,255,0.12);color:#DDE3ED;"
                    "border:1px solid rgba(255,255,255,0.22);border-radius:6px;"
                    "padding:0 14px;font-size:9pt;}"
                    "QPushButton:hover{background:rgba(255,255,255,0.22);}"
                )

    def _set_lang(self, lang: str):
        self._lang = lang
        self._style_lang_buttons()
        self._refresh_preview()

    def _on_mode_fr_changed(self, text: str):
        self._mode_ar.blockSignals(True)
        self._mode_ar.setText(mode_to_ar(text))
        self._mode_ar.blockSignals(False)
        self._refresh_preview()

    def _to_qdate(self, iso_str: str) -> QDate:
        qd = QDate.fromString((iso_str or "")[:10], "yyyy-MM-dd")
        return qd if qd.isValid() else QDate.currentDate()

    def _populate_form(self):
        d = self._data
        self.blockSignals(True)
        self._ref_att.setText(d.get("ref_attestation", ""))
        self._date_del.setDate(self._to_qdate(d.get("date_delivrance", "")))
        self._date_pay.setDate(self._to_qdate(d.get("date_paiement", "")))
        self._num_dos.setText(d.get("numero_dossier", ""))
        self._deb_fr.setText(d.get("debiteur_fr", ""))
        self._deb_ar.setText(d.get("debiteur_ar", ""))
        self._gerant_fr.setText(d.get("gerant_fr", ""))
        self._gerant_ar.setText(d.get("gerant_ar", ""))
        self._cin.setText(d.get("cin", ""))
        self._deb_id.setText(d.get("debiteur_identifiant", ""))
        self._mode_fr.setCurrentText(d.get("mode_paiement_fr", "Espèces"))
        self._mode_ar.setText(d.get("mode_paiement_ar", mode_to_ar(d.get("mode_paiement_fr", ""))))
        self._ref_pay.setText(d.get("ref_paiement", ""))
        self._montant.setValue(float(d.get("montant_paye") or 0))
        self._obs.setPlainText(d.get("observations", ""))
        self._sig_fr.setText(d.get("signataire_fr", "La Direction / Le Gérant"))
        self._sig_ar.setText(d.get("signataire_ar", "الإدارة / الوكيل"))

        cheques = d.get("cheques") or []
        self._tbl_chq.blockSignals(True)
        self._tbl_chq.setRowCount(0)
        for c in cheques:
            r = self._tbl_chq.rowCount()
            self._tbl_chq.insertRow(r)
            t_eff = (c.get("type_effet") or "cheque").strip().lower()
            chk_item = QTableWidgetItem("")
            chk_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            chk_item.setCheckState(Qt.CheckState.Checked)
            chk_item.setData(Qt.ItemDataRole.UserRole, c.get("id"))
            chk_item.setData(Qt.ItemDataRole.UserRole + 1, c.get("societe_id"))

            num_item = QTableWidgetItem(dao.normalize_numero_cheque(c.get("numero_cheque", ""), type_effet=t_eff))
            num_item.setData(Qt.ItemDataRole.UserRole, t_eff)
            dt_val = (c.get("date_echeance") or c.get("date_cheque", "")) if t_eff == "traite" else c.get("date_cheque", "")
            soc_item = QTableWidgetItem(str(c.get("societe_nom") or "—"))
            soc_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

            self._tbl_chq.setItem(r, 0, chk_item)
            self._tbl_chq.setItem(r, 1, num_item)
            self._tbl_chq.setItem(r, 2, QTableWidgetItem(str(c.get("banque", ""))))
            self._tbl_chq.setItem(r, 3, QTableWidgetItem(str(dt_val)[:10]))
            self._tbl_chq.setItem(r, 4, QTableWidgetItem(f"{float(c.get('montant') or 0):.3f}"))
            self._tbl_chq.setItem(r, 5, soc_item)
        self._tbl_chq.blockSignals(False)
        self.blockSignals(False)

    def _checked_cheque_ids(self) -> list[int]:
        ids: list[int] = []
        for r in range(self._tbl_chq.rowCount()):
            it_chk = self._tbl_chq.item(r, 0)
            if it_chk is not None and it_chk.checkState() == Qt.CheckState.Checked:
                cid = it_chk.data(Qt.ItemDataRole.UserRole)
                if cid is not None:
                    ids.append(int(cid))
        return ids

    def _recalc_montant_from_checked(self):
        tot = 0.0
        for r in range(self._tbl_chq.rowCount()):
            it_chk = self._tbl_chq.item(r, 0)
            if it_chk is None or it_chk.checkState() != Qt.CheckState.Checked:
                continue
            it_mt = self._tbl_chq.item(r, 4)
            if it_mt is not None:
                try:
                    tot += float(it_mt.text().strip().replace(" ", "").replace(",", "."))
                except ValueError:
                    pass
        self._montant.blockSignals(True)
        self._montant.setValue(round(tot, 3))
        self._montant.blockSignals(False)

    def _on_chq_table_changed(self, item: QTableWidgetItem):
        if item.column() in (0, 4):
            self._recalc_montant_from_checked()
            self._update_cert_badge()
        self._refresh_preview()

    def _check_all_cheques(self, checked: bool):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self._tbl_chq.blockSignals(True)
        for r in range(self._tbl_chq.rowCount()):
            it_chk = self._tbl_chq.item(r, 0)
            if it_chk is not None:
                it_chk.setCheckState(state)
        self._tbl_chq.blockSignals(False)
        self._recalc_montant_from_checked()
        self._update_cert_badge()
        self._refresh_preview()

    def _check_only_selected_societe(self):
        from ui.dialogs.societe_dialog import resolve_societe_id
        sid = resolve_societe_id(self._cmb_societe)
        self._tbl_chq.blockSignals(True)
        for r in range(self._tbl_chq.rowCount()):
            it_chk = self._tbl_chq.item(r, 0)
            if it_chk is not None:
                row_sid = it_chk.data(Qt.ItemDataRole.UserRole + 1)
                match = (sid is None) or (row_sid is None) or (int(row_sid) == sid)
                it_chk.setCheckState(Qt.CheckState.Checked if match else Qt.CheckState.Unchecked)
        self._tbl_chq.blockSignals(False)
        self._recalc_montant_from_checked()
        self._update_cert_badge()
        self._refresh_preview()

    def _remove_selected_cheque_row(self):
        rows = sorted({idx.row() for idx in self._tbl_chq.selectedIndexes()}, reverse=True)
        if not rows:
            QMessageBox.information(self, "Sélection", "Sélectionnez une ligne de chèque à retirer de l'attestation.")
            return
        self._tbl_chq.blockSignals(True)
        for r in rows:
            self._tbl_chq.removeRow(r)
        self._tbl_chq.blockSignals(False)
        self._update_multi_cred_banner()
        self._recalc_montant_from_checked()
        self._update_cert_badge()
        self._refresh_preview()

    def _on_mode_par_cheque_toggled(self, _checked: bool):
        self._refresh_preview()

    def _update_multi_cred_banner(self):
        counts: dict[str, int] = {}
        distinct_sids: set[int] = set()
        for r in range(self._tbl_chq.rowCount()):
            it_chk = self._tbl_chq.item(r, 0)
            it_soc = self._tbl_chq.item(r, 5)
            row_sid = it_chk.data(Qt.ItemDataRole.UserRole + 1) if it_chk is not None else None
            soc_lbl = it_soc.text().strip() if it_soc is not None else "—"
            if row_sid is not None:
                distinct_sids.add(int(row_sid))
            counts[soc_lbl] = counts.get(soc_lbl, 0) + 1
        self._has_multi_societes = len(distinct_sids) > 1
        if self._has_multi_societes:
            detail = ", ".join(f"{k} ({v})" for k, v in counts.items())
            self._lbl_multi_cred.setText(
                f"⚠️ Plusieurs créditeurs (sociétés) dans ce dossier : {detail}.\n"
                "Changez la société ci-dessus pour filtrer ses chèques, ou cochez « 1 attestation séparée par chèque »."
            )
            self._lbl_multi_cred.setVisible(True)
        else:
            self._lbl_multi_cred.setVisible(False)

    def _collect_data(self) -> dict:
        cheques = []
        for r in range(self._tbl_chq.rowCount()):
            it_chk = self._tbl_chq.item(r, 0)
            if it_chk is None or it_chk.checkState() != Qt.CheckState.Checked:
                continue
            it_num = self._tbl_chq.item(r, 1)
            it_bnq = self._tbl_chq.item(r, 2)
            it_dt = self._tbl_chq.item(r, 3)
            it_mt = self._tbl_chq.item(r, 4)
            it_soc = self._tbl_chq.item(r, 5)
            t_eff = str(it_num.data(Qt.ItemDataRole.UserRole) or "cheque") if it_num is not None else "cheque"
            num = dao.normalize_numero_cheque(it_num.text(), type_effet=t_eff) if it_num is not None else ""
            bnq = it_bnq.text().strip() if it_bnq is not None else ""
            dt = it_dt.text().strip() if it_dt is not None else ""
            mt_txt = it_mt.text().strip().replace(" ", "").replace(",", ".") if it_mt is not None else "0"
            try:
                mt = float(mt_txt)
            except ValueError:
                mt = 0.0
            cheques.append({
                "id": it_chk.data(Qt.ItemDataRole.UserRole),
                "societe_id": it_chk.data(Qt.ItemDataRole.UserRole + 1),
                "societe_nom": it_soc.text().strip() if it_soc is not None else "",
                "type_effet": t_eff,
                "numero_cheque": num,
                "banque": bnq,
                "date_cheque": dt,
                "date_echeance": dt if t_eff == "traite" else "",
                "montant": mt,
            })

        return {
            "ref_attestation": self._ref_att.text().strip(),
            "date_delivrance": self._date_del.date().toString("yyyy-MM-dd"),
            "date_paiement": self._date_pay.date().toString("yyyy-MM-dd"),
            "numero_dossier": self._num_dos.text().strip(),
            "debiteur_fr": self._deb_fr.text().strip(),
            "debiteur_ar": self._deb_ar.text().strip(),
            "gerant_fr": self._gerant_fr.text().strip(),
            "gerant_ar": self._gerant_ar.text().strip(),
            "cin": self._cin.text().strip(),
            "debiteur_identifiant": self._deb_id.text().strip(),
            "mode_paiement_fr": self._mode_fr.currentText().strip(),
            "mode_paiement_ar": self._mode_ar.text().strip(),
            "ref_paiement": self._ref_pay.text().strip(),
            "montant_paye": float(self._montant.value()),
            "observations": self._obs.toPlainText().strip(),
            "signataire_fr": self._sig_fr.text().strip(),
            "signataire_ar": self._sig_ar.text().strip(),
            "cheques": cheques,
        }

    def _current_html(self) -> str:
        data = self._collect_data()
        hdr = self._hdr_editor.values()
        if self._chk_par_cheque.isChecked():
            headers_cache: dict[int, dict] = {}
            if self._hdr_editor._societe_id is not None:
                headers_cache[self._hdr_editor._societe_id] = hdr
            return build_attestations_par_cheque_html(
                data,
                default_header=hdr,
                lang=self._lang,
                headers_by_societe=headers_cache,
            )
        return build_attestation_html(data, hdr, lang=self._lang)

    def _refresh_preview(self):
        self._preview.setHtml(self._current_html())

    # ── Helpers Sociétés & Certificat ──────────────────────────────────────
    def _load_societes_combo(self, select_id: int | None = None):
        from ui.dialogs.societe_dialog import configure_societe_combobox
        configure_societe_combobox(
            self._cmb_societe,
            include_empty=False,
            select_id=select_id,
            use_default=(select_id is None),
        )
        self._on_societe_changed()

    def _on_societe_changed(self):
        from ui.dialogs.societe_dialog import resolve_societe_id
        sid = resolve_societe_id(self._cmb_societe)
        if hasattr(self, "_btn_edit_soc"):
            self._btn_edit_soc.setEnabled(sid is not None)
        if sid is not None:
            if sid != self._hdr_editor._societe_id:
                soc = dao.get_societe(sid)
                if soc is not None:
                    self._hdr_editor.set_societe(soc["id"], soc["nom"])
            if self._has_multi_societes and not self._chk_par_cheque.isChecked():
                self._check_only_selected_societe()
            else:
                self._refresh_preview()

    def _edit_societe_inline(self):
        from ui.dialogs.societe_dialog import SocieteDialog, resolve_societe_id
        sid = resolve_societe_id(self._cmb_societe)
        if sid is None:
            return
        soc = dao.get_societe(sid)
        if not soc:
            return
        dlg = SocieteDialog(societe_data=soc, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            data = dlg.get_data()
            dao.update_societe(sid, data)
            self._load_societes_combo(select_id=sid)
            self._hdr_editor.set_societe(sid, data.get("nom") or soc.get("nom") or "")
            self._refresh_preview()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de modifier la société :\n{e}")

    def _add_societe_inline(self):
        from ui.dialogs.societe_dialog import SocieteDialog, pending_societe_name
        dlg = SocieteDialog(parent=self, initial_nom=pending_societe_name(self._cmb_societe))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            fields = header_to_societe_fields(self._hdr_editor.values())
            soc_data = dlg.get_data()
            fields.update(soc_data)
            fields["entete_fr_titre"] = soc_data["nom"]
            fields["entete_ar_titre"] = soc_data["nom"]
            if soc_data.get("matricule_fiscal"):
                mf = soc_data["matricule_fiscal"]
                fields["entete_fr_details"] = f"Identifiant unique / MF : {mf}"
                fields["entete_ar_details"] = f"المعرف الوحيد / الجبائي : {mf}"
            new_id = dao.create_societe(fields)
            self._load_societes_combo(select_id=new_id)
            QMessageBox.information(
                self, "Société ajoutée",
                f"✅ Société « {soc_data['nom']} » enregistrée.\n\n"
                "Vous pouvez compléter son en-tête FR/AR dans l'onglet « ✏️ En-tête »."
            )
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'ajouter la société :\n{e}")

    def _update_cert_badge(self):
        cids = self._checked_cheque_ids()
        if not cids:
            self._lbl_cert_badge.setText("Aucun chèque coché")
            self._lbl_cert_badge.setStyleSheet(
                "background:#FEF2F2;color:#991B1B;font-size:8.5pt;font-weight:600;"
                "padding:3px 9px;border-radius:6px;border:1px solid #FECACA;"
            )
            return
        placeholders = ",".join("?" * len(cids))
        rows = dao.query(
            f"SELECT certificat_paiement, certificat_paiement_date, certificat_paiement_ref FROM cheques WHERE id IN ({placeholders})",
            tuple(cids),
        )
        total = len(rows)
        done = [r for r in rows if r.get("certificat_paiement")]
        if done and len(done) == total:
            dt = (done[0].get("certificat_paiement_date") or "")[:10]
            ref = done[0].get("certificat_paiement_ref") or ""
            txt = f"✓ Certificat délivré ({len(done)}/{total})"
            if total == 1 and dt:
                txt += f" · {dt}"
            if total == 1 and ref:
                txt += f" · {ref}"
            self._lbl_cert_badge.setText(txt)
            self._lbl_cert_badge.setStyleSheet(
                "background:#E1F5EE;color:#0F6E56;font-size:8.5pt;font-weight:600;"
                "padding:3px 9px;border-radius:6px;border:1px solid #9FE1CB;"
            )
        elif done:
            self._lbl_cert_badge.setText(f"Certificat partiel ({len(done)}/{total})")
            self._lbl_cert_badge.setStyleSheet(
                "background:#FAEEDA;color:#854F0B;font-size:8.5pt;font-weight:600;"
                "padding:3px 9px;border-radius:6px;border:1px solid #F5CBA7;"
            )
        else:
            self._lbl_cert_badge.setText("Certificat non délivré")
            self._lbl_cert_badge.setStyleSheet(
                "background:#F3F4F6;color:#666;font-size:8.5pt;font-weight:600;"
                "padding:3px 9px;border-radius:6px;border:1px solid #DDD;"
            )

    def _check_before_output(self) -> bool:
        data = self._collect_data()
        cheques = data.get("cheques") or []
        if not cheques:
            QMessageBox.warning(self, "Aucun chèque sélectionné", "Veuillez cocher au moins un chèque avant d'imprimer ou d'exporter.")
            return False
        if not self._chk_par_cheque.isChecked():
            sids = {int(c["societe_id"]) for c in cheques if c.get("societe_id") is not None}
            if len(sids) > 1:
                noms = sorted({str(c.get("societe_nom") or "—") for c in cheques})
                rep = QMessageBox.warning(
                    self,
                    "Plusieurs créditeurs sélectionnés",
                    "Les chèques cochés appartiennent à plusieurs sociétés différentes :\n"
                    f"• {', '.join(noms)}\n\n"
                    "Une attestation groupée ne doit normalement couvrir qu'une seule société émettrice.\n"
                    "Conseil : cliquez « 🏢 Cette société » ou cochez « 📄 Imprimer 1 attestation séparée par chèque ».\n\n"
                    "Voulez-vous quand même continuer avec cette attestation groupée ?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                return rep == QMessageBox.StandardButton.Yes
        return True

    def _record_certificate_if_checked(self):
        cids = self._checked_cheque_ids()
        if not cids:
            return
        from ui.dialogs.societe_dialog import resolve_societe_id
        sid = resolve_societe_id(self._cmb_societe)
        # Ne jamais écraser la société d'un chèque déjà affecté à un autre créditeur
        if sid is not None and not self._chk_par_cheque.isChecked():
            placeholders = ",".join("?" * len(cids))
            rows = dao.query(f"SELECT id, societe_id FROM cheques WHERE id IN ({placeholders})", tuple(cids))
            for r in rows:
                if r.get("societe_id") is None:
                    dao.update_cheque(r["id"], {"societe_id": sid})
        if not self._chk_mark_cert.isChecked():
            return
        dao.set_certificat_paiement_cheques(
            cheque_ids=cids,
            existe=True,
            date_cert=self._date_del.date().toString("yyyy-MM-dd"),
            ref_cert=self._ref_att.text().strip(),
        )
        self._update_cert_badge()

    # ── Export / Impression ───────────────────────────────────────────────
    def _export_pdf(self):
        if not self._check_before_output():
            return
        ref = self._ref_att.text().strip() or f"attestation_{date.today().isoformat()}"
        suffix = {"fr": "FR", "ar": "AR", "both": "FR_AR"}.get(self._lang, "FR")
        default_name = f"{ref}_{suffix}.pdf"
        path, _ = QFileDialog.getSaveFileName(
            self, "Exporter l'attestation en PDF", default_name, "Fichiers PDF (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            export_attestation_pdf(self._current_html(), path)
            self._record_certificate_if_checked()
            QMessageBox.information(
                self, "Export PDF réussi",
                f"✅ Attestation enregistrée :\n{path}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Erreur Export PDF", f"Impossible de générer le PDF :\n{e}")

    def _print_preview(self):
        if not self._check_before_output():
            return
        try:
            title_map = {
                "fr": "Aperçu — Attestation de paiement (FR)",
                "ar": "معاينة — شهادة خلاص شيك (AR)",
                "both": "Aperçu — Attestation de paiement (FR / AR)",
            }
            print_preview_attestation(
                self,
                self._current_html(),
                title=title_map.get(self._lang, "Aperçu — Attestation de paiement"),
            )
            self._record_certificate_if_checked()
        except Exception as e:
            QMessageBox.critical(self, "Erreur Impression", f"Impossible d'imprimer :\n{e}")

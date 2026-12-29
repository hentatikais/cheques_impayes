"""
ui/dialogs/cheque_dialog.py — Ajout / modification d'un chèque dans un dossier
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QDoubleSpinBox, QDateEdit, QComboBox,
    QCheckBox, QLabel, QMessageBox, QInputDialog, QWidget
)
from PySide6.QtCore import QDate, Qt
from ui.widgets import (
    PrimaryButton, SecondaryButton, fmt_money,
    configure_searchable_combobox, resolve_combobox_text,
)
import core.dao as dao

BANQUES = [
    "STB","BNA","BIAT","Attijari Bank","UIB","BT","Amen Bank","ABC","ATB",
    "BH Bank","QNB Tunisie","Zitouna Bank","Al Baraka","BTL","UBCI","CIB",
    "Wifak Bank","BTK Bank","Chèques Postaux","BTE","TSB","BFT","TQB","BTS","Autre",
]
MOTIFS = list(dao.MOTIFS_REJET)


class ChequeDialog(QDialog):
    def __init__(self, dossier_id: int, cheque_data: dict | None = None,
                 parent=None):
        super().__init__(parent)
        self._dossier_id = dossier_id
        self._edit = cheque_data or {}
        self.setWindowTitle("Ajouter un chèque" if not cheque_data else "Modifier le chèque")
        self.setMinimumWidth(560)
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        # Info dossier
        dos = dao.get_dossier(self._dossier_id)
        if dos:
            info = QLabel(
                f"<b>{dos.get('raison_sociale','')}</b> — "
                f"Dossier {dos.get('numero_dossier','')}"
            )
            info.setTextFormat(Qt.TextFormat.RichText)
            info.setStyleSheet(
                "background:#E1F5EE;border-radius:6px;"
                "padding:8px 12px;color:#0F6E56;"
            )
            lay.addWidget(info)

        form = QFormLayout(); form.setSpacing(10)

        self._type_effet = QComboBox()
        self._type_effet.addItem("💳 Chèque (شيك)", "cheque")
        self._type_effet.addItem("📄 Traite / Lettre de change (كمبيالة)", "traite")
        cur_type = str(self._edit.get("type_effet") or "cheque").strip().lower()
        t_idx = self._type_effet.findData(cur_type)
        self._type_effet.setCurrentIndex(t_idx if t_idx >= 0 else 0)
        self._type_effet.setFixedHeight(32)

        self._num = QLineEdit(dao.normalize_numero_cheque(self._edit.get("numero_cheque", ""), type_effet=cur_type))
        self._num.setPlaceholderText("N° du chèque (7 chiffres)")
        self._num.setFixedHeight(32)
        self._num.editingFinished.connect(
            lambda: self._num.setText(
                dao.normalize_numero_cheque(self._num.text(), type_effet=self._current_type())
            )
        )

        self._banque = QComboBox()
        configure_searchable_combobox(
            self._banque,
            BANQUES,
            select_text=self._edit.get("banque") or None,
            placeholder="Tapez pour rechercher une banque…",
        )

        self._montant = QDoubleSpinBox()
        self._montant.setRange(0.001, 9_999_999)
        self._montant.setDecimals(3)
        self._montant.setSuffix(" DT")
        self._montant.setSingleStep(50)
        self._montant.setValue(float(self._edit.get("montant",0) or 0))
        self._montant.setFixedHeight(32)

        self._lbl_legal = QLabel("")
        self._lbl_legal.setWordWrap(True)
        self._lbl_legal.setStyleSheet("font-size:8.5pt; padding:5px 8px; border-radius:5px;")

        self._date = QDateEdit()
        self._date.setCalendarPopup(True)
        self._date.setDisplayFormat("dd/MM/yyyy")
        self._date.setFixedHeight(32)
        d = self._edit.get("date_cheque","")
        if d and len(d)>=10:
            try:
                from datetime import datetime
                dt = datetime.strptime(d[:10], "%Y-%m-%d")
                self._date.setDate(QDate(dt.year, dt.month, dt.day))
            except Exception:
                self._date.setDate(QDate.currentDate())
        else:
            self._date.setDate(QDate.currentDate())

        self._motif = QComboBox()
        self._motif.setFixedHeight(32)
        self._motif.addItems(MOTIFS)
        cur_motif = (self._edit.get("motif_refus") or "").strip()
        if cur_motif:
            if cur_motif.upper() in ("CNP", "ANR", "CNP (ANR)"):
                self._motif.setCurrentText("ABSENCE DE PROVISION")
            elif cur_motif in MOTIFS:
                self._motif.setCurrentText(cur_motif)
            else:
                self._motif.insertItem(0, cur_motif)
                self._motif.setCurrentIndex(0)

        self._lbl_rejet_doc = QLabel("")
        self._lbl_rejet_doc.setWordWrap(True)
        self._lbl_rejet_doc.setStyleSheet("font-size:8.5pt; padding:4px 8px; border-radius:5px;")

        self._societe = QComboBox()
        self._societe.setFixedHeight(32)
        self._btn_edit_soc = SecondaryButton("✏️ Modifier")
        self._btn_edit_soc.setFixedHeight(32)
        self._btn_edit_soc.setToolTip("Modifier la société sélectionnée")
        self._btn_edit_soc.clicked.connect(self._edit_societe)
        btn_new_soc = SecondaryButton("+ Nouvelle")
        btn_new_soc.setFixedHeight(32)
        btn_new_soc.clicked.connect(self._create_societe)
        self._societe.currentIndexChanged.connect(lambda _i=0: self._update_edit_soc_btn())
        self._societe.currentTextChanged.connect(lambda _t="": self._update_edit_soc_btn())
        self._load_societes(
            select_id=self._edit.get("societe_id"),
            use_default=not bool(self._edit.get("id")),
        )
        soc_row = QHBoxLayout()
        soc_row.setContentsMargins(0, 0, 0, 0)
        soc_row.setSpacing(6)
        soc_row.addWidget(self._societe, 1)
        soc_row.addWidget(self._btn_edit_soc)
        soc_row.addWidget(btn_new_soc)
        soc_w = QWidget()
        soc_w.setLayout(soc_row)

        self._attest = QCheckBox("Attestation de refus (banque) reçue")
        self._attest.setChecked(bool(self._edit.get("attestation",0)))

        self._cert_paiement = QCheckBox("Certificat de paiement délivré (ce chèque)")
        self._cert_paiement.setChecked(bool(self._edit.get("certificat_paiement", 0)))

        self._cert_date = QDateEdit()
        self._cert_date.setCalendarPopup(True)
        self._cert_date.setDisplayFormat("dd/MM/yyyy")
        self._cert_date.setFixedHeight(30)
        raw_cdt = str(self._edit.get("certificat_paiement_date") or "")[:10]
        qcdt = QDate.fromString(raw_cdt, "yyyy-MM-dd")
        self._cert_date.setDate(qcdt if qcdt.isValid() else QDate.currentDate())
        self._cert_date.setEnabled(self._cert_paiement.isChecked())

        self._cert_ref = QLineEdit(self._edit.get("certificat_paiement_ref") or "")
        self._cert_ref.setPlaceholderText("Réf. certificat (optionnel)")
        self._cert_ref.setFixedHeight(30)
        self._cert_ref.setEnabled(self._cert_paiement.isChecked())

        self._cert_paiement.toggled.connect(self._cert_date.setEnabled)
        self._cert_paiement.toggled.connect(self._cert_ref.setEnabled)

        cert_row = QHBoxLayout()
        cert_row.setContentsMargins(0, 0, 0, 0)
        cert_row.setSpacing(6)
        cert_row.addWidget(self._cert_date)
        cert_row.addWidget(self._cert_ref, 1)
        cert_meta_w = QWidget()
        cert_meta_w.setLayout(cert_row)

        self._bc = QLineEdit(self._edit.get("notes",""))
        self._bc.setPlaceholderText("N° BC / notes")
        self._bc.setFixedHeight(32)

        # Chèque : date de présentation en banque (art. 391 C.com)
        raw_pres = str(self._edit.get("date_presentation") or "")[:10]
        qpres = QDate.fromString(raw_pres, "yyyy-MM-dd")
        self._chk_pres = QCheckBox("Date de présentation")
        self._chk_pres.setChecked(qpres.isValid())
        self._date_pres = QDateEdit()
        self._date_pres.setCalendarPopup(True)
        self._date_pres.setDisplayFormat("dd/MM/yyyy")
        self._date_pres.setDate(qpres if qpres.isValid() else self._date.date())
        self._date_pres.setEnabled(qpres.isValid())
        self._date_pres.setFixedHeight(30)
        self._chk_pres.toggled.connect(self._date_pres.setEnabled)
        pres_row = QHBoxLayout()
        pres_row.setContentsMargins(0, 0, 0, 0)
        pres_row.setSpacing(6)
        pres_row.addWidget(self._chk_pres)
        pres_row.addWidget(self._date_pres, 1)
        self._pres_w = QWidget()
        self._pres_w.setLayout(pres_row)

        # Traite / Lettre de change (Code de commerce art. 268-338)
        raw_ech = str(self._edit.get("date_echeance") or "")[:10]
        qech = QDate.fromString(raw_ech, "yyyy-MM-dd")
        self._date_echeance = QDateEdit()
        self._date_echeance.setCalendarPopup(True)
        self._date_echeance.setDisplayFormat("dd/MM/yyyy")
        self._date_echeance.setDate(qech if qech.isValid() else self._date.date())
        self._date_echeance.setFixedHeight(32)

        self._rib_tire = QLineEdit(self._edit.get("rib_tire") or "")
        self._rib_tire.setPlaceholderText("RIB / domiciliation du tiré (20 chiffres)")
        self._rib_tire.setFixedHeight(30)

        self._avaliseur = QLineEdit(self._edit.get("avaliseur") or "")
        self._avaliseur.setPlaceholderText("Nom / CIN de l'avaliseur (optionnel)")
        self._avaliseur.setFixedHeight(30)

        self._acceptee = QCheckBox("Traite acceptée par le tiré (prescription 3 ans — art. 335)")
        self._acceptee.setChecked(bool(self._edit.get("acceptee", 1)))

        self._sans_protet = QCheckBox("Clause « retour sans frais / sans protêt »")
        self._sans_protet.setChecked(bool(self._edit.get("sans_protet", 0)))

        self._protet_recu = QCheckBox("Protêt dressé (huissier-notaire)")
        self._protet_recu.setChecked(bool(self._edit.get("protet_recu", 0)))
        raw_ptd = str(self._edit.get("protet_date") or "")[:10]
        qptd = QDate.fromString(raw_ptd, "yyyy-MM-dd")
        self._protet_date = QDateEdit()
        self._protet_date.setCalendarPopup(True)
        self._protet_date.setDisplayFormat("dd/MM/yyyy")
        self._protet_date.setDate(qptd if qptd.isValid() else QDate.currentDate())
        self._protet_date.setEnabled(self._protet_recu.isChecked())
        self._protet_date.setFixedHeight(30)
        self._huissier = QLineEdit(self._edit.get("huissier_nom") or "")
        self._huissier.setPlaceholderText("Huissier-notaire")
        self._huissier.setEnabled(self._protet_recu.isChecked())
        self._huissier.setFixedHeight(30)
        self._protet_recu.toggled.connect(self._protet_date.setEnabled)
        self._protet_recu.toggled.connect(self._huissier.setEnabled)
        prot_row = QHBoxLayout()
        prot_row.setContentsMargins(0, 0, 0, 0)
        prot_row.setSpacing(6)
        prot_row.addWidget(self._protet_date)
        prot_row.addWidget(self._huissier, 1)
        self._prot_meta_w = QWidget()
        self._prot_meta_w.setLayout(prot_row)

        self._frais_protet = QDoubleSpinBox()
        self._frais_protet.setRange(0, 99999)
        self._frais_protet.setDecimals(3)
        self._frais_protet.setSuffix(" DT")
        self._frais_protet.setValue(float(self._edit.get("frais_protet") or 0))
        self._frais_protet.setFixedHeight(30)

        self._inj_statut = QComboBox()
        self._inj_statut.setFixedHeight(30)
        for code, lbl in dao.INJONCTION_STATUTS:
            self._inj_statut.addItem(lbl, code)
        cur_inj = str(self._edit.get("injonction_statut") or "")
        idx_inj = self._inj_statut.findData(cur_inj)
        if idx_inj >= 0:
            self._inj_statut.setCurrentIndex(idx_inj)

        raw_id = str(self._edit.get("injonction_date") or "")[:10]
        qid = QDate.fromString(raw_id, "yyyy-MM-dd")
        self._inj_date = QDateEdit()
        self._inj_date.setCalendarPopup(True)
        self._inj_date.setDisplayFormat("dd/MM/yyyy")
        self._inj_date.setDate(qid if qid.isValid() else QDate.currentDate())
        self._inj_date.setEnabled(bool(cur_inj))
        self._inj_date.setFixedHeight(30)
        self._inj_ref = QLineEdit(self._edit.get("injonction_ref") or "")
        self._inj_ref.setPlaceholderText("N° affaire / ordonnance (art. 59 CPCC)")
        self._inj_ref.setEnabled(bool(cur_inj))
        self._inj_ref.setFixedHeight(30)
        self._inj_statut.currentIndexChanged.connect(
            lambda _i=0: (
                self._inj_date.setEnabled(bool(self._inj_statut.currentData())),
                self._inj_ref.setEnabled(bool(self._inj_statut.currentData())),
            )
        )
        inj_row = QHBoxLayout()
        inj_row.setContentsMargins(0, 0, 0, 0)
        inj_row.setSpacing(6)
        inj_row.addWidget(self._inj_date)
        inj_row.addWidget(self._inj_ref, 1)
        self._inj_meta_w = QWidget()
        self._inj_meta_w.setLayout(inj_row)

        self._form = form
        self._lbl_num = QLabel("N° Chèque *")
        self._lbl_date = QLabel("Date émission *")
        form.addRow("Type d'effet",         self._type_effet)
        form.addRow(self._lbl_num,          self._num)
        form.addRow("Banque",               self._banque)
        form.addRow("Montant *",            self._montant)
        form.addRow("",                     self._lbl_legal)
        form.addRow(self._lbl_date,         self._date)
        form.addRow("Présentation (bqe)",   self._pres_w)
        form.addRow("Date d'échéance *",    self._date_echeance)
        form.addRow("RIB / Domiciliation",  self._rib_tire)
        form.addRow("Avaliseur",            self._avaliseur)
        form.addRow("",                     self._acceptee)
        form.addRow("",                     self._sans_protet)
        form.addRow("",                     self._protet_recu)
        form.addRow("Date / Huissier",      self._prot_meta_w)
        form.addRow("Frais protêt/huiss.",  self._frais_protet)
        form.addRow("Injonction de payer",  self._inj_statut)
        form.addRow("Date / N° affaire",    self._inj_meta_w)
        form.addRow("Société (certificat)", soc_w)
        form.addRow("Motif refus",          self._motif)
        form.addRow("",                     self._lbl_rejet_doc)
        form.addRow("",                     self._attest)
        form.addRow("",                     self._cert_paiement)
        form.addRow("Date / Réf. cert.",    cert_meta_w)
        form.addRow("N° BC / Notes",        self._bc)
        lay.addLayout(form)

        self._type_effet.currentIndexChanged.connect(lambda _i=0: self._on_type_changed())
        self._motif.currentTextChanged.connect(lambda _t="": (self._update_motif_doc(), self._update_legal_badge()))
        self._montant.valueChanged.connect(lambda _v=0: self._update_legal_badge())
        self._date.dateChanged.connect(lambda _d=None: self._update_legal_badge())
        self._chk_pres.toggled.connect(lambda _b=False: self._update_legal_badge())
        self._date_pres.dateChanged.connect(lambda _d=None: self._update_legal_badge())
        self._attest.toggled.connect(lambda _b=False: self._update_legal_badge())
        self._date_echeance.dateChanged.connect(lambda _d=None: self._update_legal_badge())
        self._acceptee.toggled.connect(lambda _b=False: self._update_legal_badge())
        self._sans_protet.toggled.connect(lambda _b=False: self._update_legal_badge())
        self._on_type_changed()

        btns = QHBoxLayout()
        btns.addStretch()
        ok = PrimaryButton("Enregistrer")
        cancel = SecondaryButton("Annuler")
        ok.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel); btns.addWidget(ok)
        lay.addLayout(btns)

    def _load_societes(self, select_id: int | None = None, use_default: bool = False):
        from ui.dialogs.societe_dialog import configure_societe_combobox
        configure_societe_combobox(
            self._societe,
            include_empty=True,
            select_id=select_id,
            use_default=use_default,
        )
        self._update_edit_soc_btn()

    def _update_edit_soc_btn(self):
        from ui.dialogs.societe_dialog import resolve_societe_id
        if hasattr(self, "_btn_edit_soc"):
            self._btn_edit_soc.setEnabled(resolve_societe_id(self._societe) is not None)

    def _edit_societe(self):
        from ui.dialogs.societe_dialog import SocieteDialog, resolve_societe_id
        sid = resolve_societe_id(self._societe)
        if sid is None:
            return
        soc = dao.get_societe(sid)
        if not soc:
            return
        dlg = SocieteDialog(societe_data=soc, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            dao.update_societe(sid, dlg.get_data())
            self._load_societes(select_id=sid)
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de modifier la société :\n{e}")

    def _create_societe(self):
        from ui.dialogs.societe_dialog import SocieteDialog, pending_societe_name
        dlg = SocieteDialog(parent=self, initial_nom=pending_societe_name(self._societe))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            data = dlg.get_data()
            if data.get("matricule_fiscal"):
                mf = data["matricule_fiscal"]
                data["entete_fr_details"] = f"Identifiant unique / MF : {mf}"
                data["entete_ar_details"] = f"المعرف الوحيد / الجبائي : {mf}"
            new_id = dao.create_societe(data)
            self._load_societes(select_id=new_id)
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'ajouter la société :\n{e}")

    def _current_type(self) -> str:
        val = self._type_effet.currentData()
        return str(val or "cheque")

    def _on_type_changed(self):
        is_tr = self._current_type() == "traite"
        self._lbl_num.setText("N° Traite / Réf. *" if is_tr else "N° Chèque *")
        self._num.setPlaceholderText(
            "Référence de la traite / lettre de change" if is_tr else "N° du chèque (7 chiffres)"
        )
        if not is_tr:
            self._num.setText(dao.normalize_numero_cheque(self._num.text(), type_effet="cheque"))
        if self._edit.get("id"):
            self.setWindowTitle("Modifier la traite" if is_tr else "Modifier le chèque")
        else:
            self.setWindowTitle("Ajouter une traite" if is_tr else "Ajouter un chèque")

        self._cert_paiement.setText(
            "Certificat de paiement délivré (cette traite)"
            if is_tr
            else "Certificat de paiement délivré (ce chèque)"
        )
        # Visibilité des champs chèque vs traite
        for w in (self._pres_w, self._attest, self._lbl_rejet_doc):
            self._form.setRowVisible(w, not is_tr)
        for w in (
            self._date_echeance, self._rib_tire, self._avaliseur,
            self._acceptee, self._sans_protet, self._protet_recu, self._prot_meta_w,
            self._frais_protet, self._inj_statut, self._inj_meta_w,
        ):
            self._form.setRowVisible(w, is_tr)
        self._update_motif_doc()
        self._update_legal_badge()

    def _update_motif_doc(self):
        if self._current_type() == "traite":
            return
        info = dao.classify_motif_rejet(self._motif.currentText())
        self._attest.setText(info["checkbox_label"])
        if info["doc_type"] == "cnp":
            self._lbl_rejet_doc.setText(f"📄 Pièce bancaire : {info['detail']}")
            self._lbl_rejet_doc.setStyleSheet(
                f"background:{info['bg']}; color:{info['fg']}; font-size:8.5pt; padding:4px 8px; border-radius:5px; font-weight:600;"
            )
            self._form.setRowVisible(self._lbl_rejet_doc, True)
        elif info["doc_type"] == "papillon":
            self._lbl_rejet_doc.setText(f"📎 Pièce bancaire : {info['detail']}")
            self._lbl_rejet_doc.setStyleSheet(
                f"background:{info['bg']}; color:{info['fg']}; font-size:8.5pt; padding:4px 8px; border-radius:5px; font-weight:600;"
            )
            self._form.setRowVisible(self._lbl_rejet_doc, True)
        else:
            self._lbl_rejet_doc.setText("")
            self._form.setRowVisible(self._lbl_rejet_doc, False)

    def _update_legal_badge(self):
        t_eff = self._current_type()
        info = dao.legal_info_effet({
            "type_effet": t_eff,
            "montant": self._montant.value(),
            "date_cheque": self._date.date().toString("yyyy-MM-dd"),
            "date_presentation": self._date_pres.date().toString("yyyy-MM-dd") if self._chk_pres.isChecked() else "",
            "attestation": 1 if self._attest.isChecked() else 0,
            "motif_refus": self._motif.currentText(),
            "date_echeance": self._date_echeance.date().toString("yyyy-MM-dd"),
            "acceptee": 1 if self._acceptee.isChecked() else 0,
            "sans_protet": 1 if self._sans_protet.isChecked() else 0,
            "protet_date": self._protet_date.date().toString("yyyy-MM-dd") if self._protet_recu.isChecked() else "",
        })
        reg = info["regime"]
        if reg == "plafond_depasse":
            bg, fg = "#FCEBEB", "#A32D2D"
            icon = "⚠️"
        elif reg == "civil_loi_2024":
            bg, fg = "#E6F1FB", "#185FA5"
            icon = "ℹ️"
        elif reg == "penal_loi_2024":
            bg, fg = "#FAEEDA", "#854F0B"
            icon = "⚖️"
        elif reg == "ancien_cheque":
            bg, fg = "#F1EFE8", "#5F5E5A"
            icon = "📜"
        else:
            bg, fg = "#E1F5EE", "#0F6E56"
            icon = "📄"
        extra_bct = ""
        if info.get("bct_preavis_fin"):
            if info.get("bct_cnp_pret"):
                extra_bct = f"  ·  🏦 Préavis BCT (7 j ouvr.) expiré le {info['bct_preavis_fin']} : CNP à réclamer"
            else:
                extra_bct = f"  ·  ⏱️ Préavis BCT (7 j ouvr.) jusqu'au {info['bct_preavis_fin']}"
        loi_pfx = f"[{info['loi_badge']}]  ·  " if info.get("loi_badge") else ""
        self._lbl_legal.setText(
            f"{icon} {loi_pfx}{info['regime_label']}  ·  Prescription : {info['prescription_restants']} j restants ({info['prescription_article']}){extra_bct}"
        )
        self._lbl_legal.setStyleSheet(
            f"background:{bg}; color:{fg}; font-size:8.5pt; padding:5px 8px; border-radius:5px;"
        )

    def _save(self):
        if self._montant.value() == 0:
            QMessageBox.warning(self,"Erreur","Montant obligatoire."); return

        qd = self._date.date()
        date_str = f"{qd.year()}-{qd.month():02d}-{qd.day():02d}"
        t_eff = self._current_type()
        is_tr = t_eff == "traite"
        pres_str = self._date_pres.date().toString("yyyy-MM-dd") if (not is_tr and self._chk_pres.isChecked()) else ""
        ech_str = self._date_echeance.date().toString("yyyy-MM-dd") if is_tr else ""
        prot_ok = is_tr and self._protet_recu.isChecked()
        prot_dt = self._protet_date.date().toString("yyyy-MM-dd") if prot_ok else ""
        huiss = self._huissier.text().strip() if prot_ok else ""
        frais_prot = float(self._frais_protet.value()) if is_tr else 0.0
        inj_st = str(self._inj_statut.currentData() or "") if is_tr else ""
        inj_dt = self._inj_date.date().toString("yyyy-MM-dd") if inj_st else ""
        inj_ref = self._inj_ref.text().strip() if inj_st else ""

        from ui.dialogs.societe_dialog import resolve_societe_id
        soc_id = resolve_societe_id(self._societe)
        try:
            cert_ok = self._cert_paiement.isChecked()
            cert_dt = self._cert_date.date().toString("yyyy-MM-dd") if cert_ok else ""
            cert_ref = self._cert_ref.text().strip() if cert_ok else ""
            num_norm = dao.normalize_numero_cheque(self._num.text(), type_effet=t_eff)
            self._num.setText(num_norm)
            banque_val = resolve_combobox_text(self._banque)
            if num_norm:
                dups = dao.find_duplicate_cheque(
                    num_norm, banque_val,
                    exclude_id=self._edit.get("id"),
                    type_effet=t_eff,
                    dossier_id=self._dossier_id,
                )
                if dups:
                    lines = "\n".join(
                        f"• Dossier {d['numero_dossier']} ({d['raison_sociale']}) — "
                        f"{d['banque']} · {fmt_money(d['montant'])} · {d['statut_cheque']}"
                        for d in dups
                    )
                    rep = QMessageBox.warning(
                        self,
                        "Doublon détecté",
                        f"Le titre N° {num_norm} ({banque_val or 'banque non précisée'}) existe déjà :\n\n"
                        f"{lines}\n\nVoulez-vous quand même l'enregistrer ?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if rep != QMessageBox.StandardButton.Yes:
                        return
            if self._edit.get("id"):
                dao.update_cheque(self._edit["id"], {
                    "type_effet":               t_eff,
                    "numero_cheque":            num_norm,
                    "banque":                   resolve_combobox_text(self._banque),
                    "montant":                  self._montant.value(),
                    "date_cheque":              date_str,
                    "date_presentation":        pres_str,
                    "date_echeance":            ech_str,
                    "acceptee":                 1 if (is_tr and self._acceptee.isChecked()) else 0,
                    "avaliseur":                self._avaliseur.text().strip() if is_tr else "",
                    "sans_protet":              1 if (is_tr and self._sans_protet.isChecked()) else 0,
                    "protet_recu":              1 if prot_ok else 0,
                    "protet_date":              prot_dt,
                    "huissier_nom":             huiss,
                    "frais_protet":             frais_prot,
                    "injonction_statut":        inj_st,
                    "injonction_ref":           inj_ref,
                    "injonction_date":          inj_dt,
                    "rib_tire":                 self._rib_tire.text().strip() if is_tr else "",
                    "motif_refus":              self._motif.currentText(),
                    "attestation":              1 if (not is_tr and self._attest.isChecked()) else 0,
                    "notes":                    self._bc.text().strip(),
                    "societe_id":               soc_id,
                    "certificat_paiement":      1 if cert_ok else 0,
                    "certificat_paiement_date": cert_dt,
                    "certificat_paiement_ref":  cert_ref,
                })
            else:
                dao.add_cheque(
                    dossier_id               = self._dossier_id,
                    numero                   = num_norm,
                    banque                   = resolve_combobox_text(self._banque),
                    montant                  = self._montant.value(),
                    date_cheque              = date_str,
                    motif                    = self._motif.currentText(),
                    attestation              = (not is_tr and self._attest.isChecked()),
                    notes                    = self._bc.text().strip(),
                    societe_id               = soc_id,
                    certificat_paiement      = cert_ok,
                    certificat_paiement_date = cert_dt,
                    certificat_paiement_ref  = cert_ref,
                    type_effet               = t_eff,
                    date_presentation        = pres_str,
                    date_echeance            = ech_str,
                    acceptee                 = (self._acceptee.isChecked() if is_tr else True),
                    avaliseur                = self._avaliseur.text().strip() if is_tr else "",
                    sans_protet              = (is_tr and self._sans_protet.isChecked()),
                    protet_recu              = prot_ok,
                    protet_date              = prot_dt,
                    huissier_nom             = huiss,
                    frais_protet             = frais_prot,
                    injonction_statut        = inj_st,
                    injonction_ref           = inj_ref,
                    injonction_date          = inj_dt,
                    rib_tire                 = self._rib_tire.text().strip() if is_tr else "",
                )
            self.accept()
        except Exception as e:
            QMessageBox.critical(self,"Erreur DB", str(e))

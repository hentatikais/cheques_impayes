"""
ui/dialogs/dossier_dialog.py — Création d'un nouveau dossier + ses chèques
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QLineEdit, QDoubleSpinBox, QDateEdit, QCheckBox,
    QTabWidget, QWidget, QFormLayout, QTextEdit, QMessageBox,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QPushButton, QFrame
)
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QFont  # noqa
from ui.font_helper import sans as _F
from ui.widgets import (
    PrimaryButton, SecondaryButton, DangerButton, fmt_money,
    configure_searchable_combobox, resolve_combobox_text,
)
import core.dao as dao
from datetime import date

BANQUES = ["STB","BNA","BIAT","Attijari Bank","UIB","BT","Amen Bank","ABC","ATB",
           "BH Bank","QNB Tunisie","Zitouna Bank","Al Baraka","BTL","UBCI","CIB","Wifak Bank","BTK Bank","Chèques Postaux","BTE","TSB","BFT","TQB","BTS","Autre"]
MOTIFS  = list(dao.MOTIFS_REJET)
PREFIXES= ["CI","SRC","IRR","CLOT","GLOB","JUD","AMI","ARC"]
GOUVERNORATS = ["Tunis","Ariana","Ben Arous","Manouba","Nabeul","Zaghouan","Bizerte",
    "Béja","Jendouba","Kef","Siliana","Sousse","Monastir","Mahdia","Sfax",
    "Kairouan","Kasserine","Sidi Bouzid","Gabès","Médenine","Tataouine","Gafsa","Tozeur","Kébili"]

CMB_STYLE = """
    QComboBox{border:1px solid #DDD;border-radius:6px;
              padding:0 10px;font-size:10pt;background:white;}
    QComboBox:focus{border-color:#0F6E56;}
    QComboBox::drop-down{border:none;}
"""


class DossierDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nouveau dossier")
        self.setMinimumWidth(680); self.setMinimumHeight(620)
        self._cheques_temp: list[dict] = []   # chèques saisis avant insertion
        self._editing_idx = -1
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(0); lay.setContentsMargins(0,0,0,0)

        # Header
        hdr = QFrame(); hdr.setFixedHeight(52); hdr.setStyleSheet("background:#1A1A2E;")
        hl = QHBoxLayout(hdr); hl.setContentsMargins(20,0,20,0)
        t = QLabel("Nouveau dossier chèques impayés")
        t.setFont(_F(14,True)); t.setStyleSheet("color:#9FE1CB;border:none;")
        hl.addWidget(t)
        lay.addWidget(hdr)

        tabs = QTabWidget()
        tabs.setStyleSheet("""
            QTabWidget::pane{border:none;background:#F5F6FA;}
            QTabBar::tab{padding:9px 20px;font-size:10pt;background:#EAEAF0;border:none;margin-right:2px;}
            QTabBar::tab:selected{background:white;color:#0F6E56;font-weight:600;border-top:3px solid #0F6E56;}
        """)

        # ── Tab 1 : Débiteur ──────────────────────────────────────────────
        tab_deb = QWidget(); tab_deb.setStyleSheet("background:white;")
        f1 = QFormLayout(tab_deb); f1.setSpacing(10); f1.setContentsMargins(20,16,20,16)

        self._cmb_deb = QComboBox()
        self._cmb_deb.setEditable(True)
        self._cmb_deb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        completer = self._cmb_deb.completer()
        if completer is not None:
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
        line_edit = self._cmb_deb.lineEdit()
        if line_edit is not None:
            line_edit.setPlaceholderText("Chercher ou sélectionner un débiteur…")
        self._cmb_deb.setStyleSheet(CMB_STYLE)
        self._cmb_deb.setMinimumWidth(280); self._cmb_deb.setFixedHeight(32)
        self._btn_new_deb = SecondaryButton("+ Nouveau")
        self._btn_new_deb.clicked.connect(self._create_debiteur)
        deb_row = QHBoxLayout(); deb_row.addWidget(self._cmb_deb,1); deb_row.addWidget(self._btn_new_deb)
        deb_w = QWidget(); deb_w.setLayout(deb_row)
        f1.addRow("Débiteur *", deb_w)
        self._load_debiteurs()

        f1.addRow("", QLabel("<i style='color:#888;font-size:8pt;'>Sélectionner un débiteur existant ou en créer un nouveau</i>"))
        tabs.addTab(tab_deb, "👤 Débiteur")

        # ── Tab 2 : Dossier ───────────────────────────────────────────────
        tab_dos = QWidget(); tab_dos.setStyleSheet("background:white;")
        f2 = QFormLayout(tab_dos); f2.setSpacing(10); f2.setContentsMargins(20,16,20,16)

        self._pfx = QComboBox(); self._pfx.addItems(PREFIXES)
        self._pfx.currentTextChanged.connect(self._update_num)
        self._num_dos = QLabel("—"); self._num_dos.setStyleSheet(
            "color:#0F6E56;font-family:Consolas,monospace;font-size:10pt;font-weight:600;")

        self._taux = QDoubleSpinBox(); self._taux.setRange(0,50); self._taux.setDecimals(2)
        self._taux.setSuffix(" %"); self._taux.setValue(8.0); self._taux.setFixedHeight(32)

        self._cmb_boite = QComboBox(); self._cmb_boite.setFixedHeight(32)
        self._cmb_boite.addItem("— Aucune —", None)
        for b in dao.list_boites():
            self._cmb_boite.addItem(f"{b['code']} — {b['label']}", b["id"])

        self._chemise   = QLineEdit(); self._chemise.setPlaceholderText("Chemise n°…"); self._chemise.setFixedHeight(32)
        self._emp_phys  = QLineEdit(); self._emp_phys.setPlaceholderText("Étagère · Rang · Position"); self._emp_phys.setFixedHeight(32)
        
        self._tribunal = QComboBox()
        self._tribunal.setEditable(True)
        self._tribunal.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._tribunal.setFixedHeight(32)
        self._tribunal.setStyleSheet(CMB_STYLE)
        self._tribunal.addItem("")
        try:
            trib_str = dao.get_param("tribunaux_competents", "") or ""
            trib_list = [t.strip() for t in trib_str.split("\n") if t.strip()]
            for t in trib_list:
                self._tribunal.addItem(t)
        except Exception: pass

        self._agent = QComboBox()
        self._agent.setEditable(True)
        self._agent.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._agent.setFixedHeight(32)
        self._agent.addItem("")
        for a in dao.list_agents(actifs_uniquement=True):
            self._agent.addItem(a["nom"])
        self._agent.setCurrentText("Agent Principal")
        self._notes_int = QTextEdit(); self._notes_int.setFixedHeight(80)
        self._notes_int.setPlaceholderText("Notes internes…")

        for lbl,w in [("Préfixe",self._pfx),("N° dossier",self._num_dos),
                      ("Tribunal compétent",self._tribunal),
                      ("Taux intérêt",self._taux),("Boîte d'archive",self._cmb_boite),
                      ("Chemise",self._chemise),("Emplacement physique",self._emp_phys),
                      ("Agent responsable",self._agent),
                      ("Notes internes",self._notes_int)]:
            f2.addRow(lbl,w)
        tabs.addTab(tab_dos, "📁 Dossier")

        # ── Tab 3 : Chèques ───────────────────────────────────────────────
        tab_chq = QWidget(); tab_chq.setStyleSheet("background:white;")
        cl = QVBoxLayout(tab_chq); cl.setContentsMargins(16,14,16,14); cl.setSpacing(10)

        # Formulaire ajout chèque
        chq_form = QFrame(); chq_form.setStyleSheet(
            "background:#F5F6FA;border-radius:8px;border:1px solid #EEE;")
        cf = QFormLayout(chq_form); cf.setSpacing(8); cf.setContentsMargins(14,12,14,12)

        self._chq_type = QComboBox()
        self._chq_type.addItem("💳 Chèque (شيك)", "cheque")
        self._chq_type.addItem("📄 Traite / Lettre de change (كمبيالة)", "traite")
        self._chq_type.setFixedHeight(32)

        self._chq_num    = QLineEdit()
        self._chq_num.setPlaceholderText("N° du chèque (7 chiffres)")
        self._chq_num.setFixedHeight(32)
        self._chq_num.editingFinished.connect(
            lambda: self._chq_num.setText(
                dao.normalize_numero_cheque(self._chq_num.text(), type_effet=self._current_chq_type())
            )
        )
        self._chq_banque = QComboBox()
        configure_searchable_combobox(
            self._chq_banque,
            BANQUES,
            select_text=None,
            placeholder="Tapez pour rechercher une banque…",
        )
        self._chq_banque.setFixedHeight(32)
        self._chq_mt     = QDoubleSpinBox(); self._chq_mt.setRange(0.001, 9_999_999); self._chq_mt.setDecimals(3)
        self._chq_mt.setSuffix(" DT"); self._chq_mt.setSingleStep(50); self._chq_mt.setFixedHeight(32)
        self._chq_date   = QDateEdit(); self._chq_date.setCalendarPopup(True)
        self._chq_date.setDisplayFormat("dd/MM/yyyy"); self._chq_date.setDate(QDate.currentDate()); self._chq_date.setFixedHeight(32)
        self._chq_echeance = QDateEdit(); self._chq_echeance.setCalendarPopup(True)
        self._chq_echeance.setDisplayFormat("dd/MM/yyyy"); self._chq_echeance.setDate(QDate.currentDate()); self._chq_echeance.setFixedHeight(32)
        self._chq_acceptee = QCheckBox("Traite acceptée (prescription 3 ans — art. 335)")
        self._chq_acceptee.setChecked(True)
        self._chq_sans_protet = QCheckBox("Sans protêt")
        self._chq_protet = QCheckBox("Protêt dressé")
        tr_opts_row = QHBoxLayout()
        tr_opts_row.setContentsMargins(0, 0, 0, 0)
        tr_opts_row.setSpacing(10)
        tr_opts_row.addWidget(self._chq_acceptee)
        tr_opts_row.addWidget(self._chq_sans_protet)
        tr_opts_row.addWidget(self._chq_protet)
        self._chq_tr_opts_w = QWidget()
        self._chq_tr_opts_w.setLayout(tr_opts_row)
        self._chq_motif  = QComboBox(); self._chq_motif.addItems(MOTIFS); self._chq_motif.setFixedHeight(32)
        self._lbl_chq_rejet_doc = QLabel("")
        self._lbl_chq_rejet_doc.setWordWrap(True)
        self._lbl_chq_rejet_doc.setStyleSheet("font-size:8.5pt; padding:4px 8px; border-radius:5px;")
        self._chq_societe = QComboBox(); self._chq_societe.setFixedHeight(32)
        self._btn_edit_soc = SecondaryButton("✏️ Modifier")
        self._btn_edit_soc.setFixedHeight(32)
        self._btn_edit_soc.setToolTip("Modifier la société sélectionnée")
        self._btn_edit_soc.clicked.connect(self._edit_societe)
        btn_new_soc = SecondaryButton("+ Nouvelle")
        btn_new_soc.setFixedHeight(32)
        btn_new_soc.clicked.connect(self._create_societe)
        self._chq_societe.currentIndexChanged.connect(lambda _i=0: self._update_edit_soc_btn())
        self._chq_societe.currentTextChanged.connect(lambda _t="": self._update_edit_soc_btn())
        self._load_societes(use_default=True)
        soc_row = QHBoxLayout()
        soc_row.setContentsMargins(0, 0, 0, 0)
        soc_row.setSpacing(6)
        soc_row.addWidget(self._chq_societe, 1)
        soc_row.addWidget(self._btn_edit_soc)
        soc_row.addWidget(btn_new_soc)
        soc_w = QWidget()
        soc_w.setLayout(soc_row)
        self._chq_attest = QCheckBox("Attestation de refus (banque) reçue")
        self._chq_cert = QCheckBox("Certificat de paiement délivré (ce chèque)")
        self._chq_cert_date = QDateEdit()
        self._chq_cert_date.setCalendarPopup(True)
        self._chq_cert_date.setDisplayFormat("dd/MM/yyyy")
        self._chq_cert_date.setDate(QDate.currentDate())
        self._chq_cert_date.setFixedHeight(30)
        self._chq_cert_date.setEnabled(False)
        self._chq_cert_ref = QLineEdit()
        self._chq_cert_ref.setPlaceholderText("Réf. certificat (optionnel)")
        self._chq_cert_ref.setFixedHeight(30)
        self._chq_cert_ref.setEnabled(False)
        self._chq_cert.toggled.connect(self._chq_cert_date.setEnabled)
        self._chq_cert.toggled.connect(self._chq_cert_ref.setEnabled)
        chq_cert_row = QHBoxLayout()
        chq_cert_row.setContentsMargins(0, 0, 0, 0)
        chq_cert_row.setSpacing(6)
        chq_cert_row.addWidget(self._chq_cert)
        chq_cert_row.addWidget(self._chq_cert_date)
        chq_cert_row.addWidget(self._chq_cert_ref, 1)
        chq_cert_w = QWidget()
        chq_cert_w.setLayout(chq_cert_row)
        self._chq_bc     = QLineEdit(); self._chq_bc.setPlaceholderText("N° BC / notes"); self._chq_bc.setFixedHeight(32)

        self._chq_form = cf
        self._lbl_chq_num = QLabel("N° Chèque")
        cf.addRow("Type d'effet", self._chq_type)
        cf.addRow(self._lbl_chq_num, self._chq_num)
        cf.addRow("Banque", self._chq_banque)
        cf.addRow("Montant *", self._chq_mt)
        cf.addRow("Date émission *", self._chq_date)
        cf.addRow("Date échéance *", self._chq_echeance)
        cf.addRow("Options traite", self._chq_tr_opts_w)
        cf.addRow("Société (certificat)", soc_w)
        cf.addRow("Motif refus", self._chq_motif)
        cf.addRow("", self._lbl_chq_rejet_doc)
        cf.addRow("", self._chq_attest)
        cf.addRow("Certificat paie.", chq_cert_w)
        cf.addRow("N° BC", self._chq_bc)
        self._chq_type.currentIndexChanged.connect(lambda _i=0: self._on_chq_type_changed())
        self._chq_motif.currentTextChanged.connect(lambda _t="": self._update_chq_motif_doc())
        self._on_chq_type_changed()

        self._btn_add_chq = PrimaryButton("+ Ajouter ce chèque")
        self._btn_add_chq.clicked.connect(self._add_chq_temp)
        self._chq_num.returnPressed.connect(self._add_chq_temp)
        self._chq_mt.lineEdit().returnPressed.connect(self._add_chq_temp)
        cf.addRow("",self._btn_add_chq)
        cl.addWidget(chq_form)

        # Table chèques temporaires
        self._lbl_chq_count = QLabel("Aucun chèque ajouté")
        self._lbl_chq_count.setStyleSheet("color:#888;font-size:9pt;font-weight:600;")
        cl.addWidget(self._lbl_chq_count)

        self._tbl_chq_temp = QTableWidget(0,8)
        self._tbl_chq_temp.setHorizontalHeaderLabels(["Type","N° Effet","Banque","Montant","Date","Société","Cert. paie.","Motif"])
        self._tbl_chq_temp.setFixedHeight(160)
        self._tbl_chq_temp.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tbl_chq_temp.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tbl_chq_temp.verticalHeader().setVisible(False)
        self._tbl_chq_temp.horizontalHeader().setStretchLastSection(True)
        self._tbl_chq_temp.doubleClicked.connect(self._on_chq_double_click)
        self._tbl_chq_temp.setStyleSheet("""
            QTableWidget{border:1px solid #EEE;border-radius:6px;font-size:10pt;}
            QHeaderView::section{background:#F8F9FA;color:#666;font-size:9pt;font-weight:600;border:none;border-bottom:1px solid #EEE;padding:5px;}
        """)
        cl.addWidget(self._tbl_chq_temp)

        btn_del_chq = SecondaryButton("🗑 Supprimer chèque sélectionné")
        btn_del_chq.clicked.connect(self._del_chq_temp)
        cl.addWidget(btn_del_chq)

        self._lbl_total_temp = QLabel("")
        self._lbl_total_temp.setStyleSheet("color:#0F6E56;font-size:9pt;font-weight:600;")
        cl.addWidget(self._lbl_total_temp)
        tabs.addTab(tab_chq, "🗒 Chèques")

        lay.addWidget(tabs,1)

        # Boutons footer
        foot = QFrame(); foot.setFixedHeight(52); foot.setStyleSheet("background:white;border-top:1px solid #EEE;")
        fl = QHBoxLayout(foot); fl.setContentsMargins(20,0,20,0); fl.addStretch()
        ok = PrimaryButton("✓ Créer le dossier")
        cancel = SecondaryButton("Annuler")
        ok.clicked.connect(self._save); cancel.clicked.connect(self.reject)
        fl.addWidget(cancel); fl.addWidget(ok)
        lay.addWidget(foot)

        self._update_num()
        self._load_defaults()

    def _load_societes(self, select_id: int | None = None, use_default: bool = False):
        from ui.dialogs.societe_dialog import configure_societe_combobox
        configure_societe_combobox(
            self._chq_societe,
            include_empty=True,
            select_id=select_id,
            use_default=use_default,
        )
        self._update_edit_soc_btn()

    def _update_edit_soc_btn(self):
        from ui.dialogs.societe_dialog import resolve_societe_id
        if hasattr(self, "_btn_edit_soc"):
            self._btn_edit_soc.setEnabled(resolve_societe_id(self._chq_societe) is not None)

    def _edit_societe(self):
        from ui.dialogs.societe_dialog import SocieteDialog, resolve_societe_id
        sid = resolve_societe_id(self._chq_societe)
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
            self._load_societes(select_id=sid)
            new_nom = data.get("nom") or soc.get("nom") or ""
            updated = False
            for chq in self._cheques_temp:
                if chq.get("societe_id") == sid:
                    chq["societe_nom"] = new_nom
                    updated = True
            if updated:
                self._refresh_chq_table()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de modifier la société :\n{e}")

    def _create_societe(self):
        from ui.dialogs.societe_dialog import SocieteDialog, pending_societe_name
        dlg = SocieteDialog(parent=self, initial_nom=pending_societe_name(self._chq_societe))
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

    def _load_debiteurs(self):
        self._cmb_deb.clear()
        self._cmb_deb.addItem("— Choisir un débiteur —", None)
        for d in dao.list_debiteurs():
            self._cmb_deb.addItem(
                f"{d['raison_sociale']}  {d.get('telephone','')[:12]}",
                d["id"])

    def _update_num(self):
        try: num = dao.next_numero_dossier(self._pfx.currentText())
        except Exception: num = f"{self._pfx.currentText()}-XXXX-0001"
        self._num_dos.setText(num)

    def _load_defaults(self):
        try:
            p = dao.get_all_params()
            self._taux.setValue(float(p.get("taux_interet_legal",8)))
            pfx = p.get("prefix_dossier_defaut","CI")
            idx = self._pfx.findText(pfx)
            if idx >= 0: self._pfx.setCurrentIndex(idx)
        except Exception: pass

    def _create_debiteur(self):
        from ui.tabs.debiteurs_tab import DebiteurDialog
        dlg = DebiteurDialog(parent=self)
        if dlg.exec():
            data = dlg.get_data()
            if data["raison_sociale"]:
                did = dao.create_debiteur(data)
                self._load_debiteurs()
                for i in range(self._cmb_deb.count()):
                    if self._cmb_deb.itemData(i) == did:
                        self._cmb_deb.setCurrentIndex(i); break

    def _current_chq_type(self) -> str:
        val = self._chq_type.currentData()
        return str(val or "cheque")

    def _on_chq_type_changed(self):
        is_tr = self._current_chq_type() == "traite"
        self._lbl_chq_num.setText("N° Traite" if is_tr else "N° Chèque")
        self._chq_num.setPlaceholderText(
            "Référence de la traite" if is_tr else "N° du chèque (7 chiffres)"
        )
        if not is_tr:
            self._chq_num.setText(dao.normalize_numero_cheque(self._chq_num.text(), type_effet="cheque"))
        self._chq_form.setRowVisible(self._chq_echeance, is_tr)
        self._chq_form.setRowVisible(self._chq_tr_opts_w, is_tr)
        self._chq_form.setRowVisible(self._chq_attest, not is_tr)
        self._chq_form.setRowVisible(self._lbl_chq_rejet_doc, not is_tr)
        if not is_tr:
            self._update_chq_motif_doc()
        if self._editing_idx < 0 and hasattr(self, "_btn_add_chq"):
            self._btn_add_chq.setText("+ Ajouter cette traite" if is_tr else "+ Ajouter ce chèque")

    def _update_chq_motif_doc(self):
        if self._current_chq_type() == "traite":
            return
        info = dao.classify_motif_rejet(self._chq_motif.currentText())
        self._chq_attest.setText(info["checkbox_label"])
        if info["doc_type"] == "cnp":
            self._lbl_chq_rejet_doc.setText(f"📄 Pièce bancaire : {info['detail']}")
            self._lbl_chq_rejet_doc.setStyleSheet(
                f"background:{info['bg']}; color:{info['fg']}; font-size:8.5pt; padding:4px 8px; border-radius:5px; font-weight:600;"
            )
            self._chq_form.setRowVisible(self._lbl_chq_rejet_doc, True)
        elif info["doc_type"] == "papillon":
            self._lbl_chq_rejet_doc.setText(f"📎 Pièce bancaire : {info['detail']}")
            self._lbl_chq_rejet_doc.setStyleSheet(
                f"background:{info['bg']}; color:{info['fg']}; font-size:8.5pt; padding:4px 8px; border-radius:5px; font-weight:600;"
            )
            self._chq_form.setRowVisible(self._lbl_chq_rejet_doc, True)
        else:
            self._lbl_chq_rejet_doc.setText("")
            self._chq_form.setRowVisible(self._lbl_chq_rejet_doc, False)

    def _add_chq_temp(self):
        if self._chq_mt.value() == 0:
            QMessageBox.warning(self,"Erreur","Montant obligatoire."); return
        qd = self._chq_date.date()
        t_eff = self._current_chq_type()
        is_tr = t_eff == "traite"
        from PySide6.QtCore import QDate
        if not is_tr and qd > QDate.currentDate():
            ret = QMessageBox.warning(
                self, "Date future",
                f"La date {qd.toString('dd/MM/yyyy')} est dans le futur.\nSouhaitez-vous quand même ajouter ce chèque post-daté ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if ret == QMessageBox.StandardButton.No:
                return

        from ui.dialogs.societe_dialog import resolve_societe_id
        _soc_id = resolve_societe_id(self._chq_societe)
        _soc_nom = ""
        if _soc_id is not None:
            _soc_obj = dao.get_societe(_soc_id)
            _soc_nom = _soc_obj["nom"] if _soc_obj else ""
        date_str = f"{qd.year()}-{qd.month():02d}-{qd.day():02d}"
        ech_str = self._chq_echeance.date().toString("yyyy-MM-dd") if is_tr else ""
        num_norm = dao.normalize_numero_cheque(self._chq_num.text(), type_effet=t_eff)
        self._chq_num.setText(num_norm)
        banque_val = resolve_combobox_text(self._chq_banque)
        if num_norm:
            same_local = [
                i for i, c in enumerate(self._cheques_temp)
                if i != self._editing_idx
                and c.get("ncheque") == num_norm
                and (c.get("banque") or "").strip().lower() == banque_val.strip().lower()
            ]
            deb_id = self._cmb_deb.currentData()
            deb_txt = self._cmb_deb.currentText().strip()
            if deb_txt.startswith("—"):
                deb_txt = ""
            dups = (
                dao.find_duplicate_cheque(
                    num_norm, banque_val, type_effet=t_eff,
                    debiteur_id=deb_id, raison_sociale=deb_txt,
                )
                if (deb_id is not None or deb_txt)
                else []
            )
            if same_local or dups:
                parts = []
                if same_local:
                    parts.append("• Déjà présent dans la liste de ce nouveau dossier.")
                for d in dups:
                    parts.append(
                        f"• Dossier {d['numero_dossier']} ({d['raison_sociale']}) — "
                        f"{d['banque']} · {fmt_money(d['montant'])} · {d['statut_cheque']}"
                    )
                rep = QMessageBox.warning(
                    self,
                    "Doublon détecté",
                    f"Le titre N° {num_norm} ({banque_val or 'banque non précisée'}) existe déjà :\n\n"
                    + "\n".join(parts)
                    + "\n\nVoulez-vous quand même l'ajouter ?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if rep != QMessageBox.StandardButton.Yes:
                    return
        chq = {
            "type_effet": t_eff,
            "numero": num_norm,
            "ncheque": num_norm,
            "banque":  resolve_combobox_text(self._chq_banque),
            "montant": self._chq_mt.value(),
            "date_cheque": date_str,
            "date_echeance": ech_str,
            "acceptee": 1 if (is_tr and self._chq_acceptee.isChecked()) else 0,
            "sans_protet": 1 if (is_tr and self._chq_sans_protet.isChecked()) else 0,
            "protet_recu": 1 if (is_tr and self._chq_protet.isChecked()) else 0,
            "motif":   self._chq_motif.currentText(),
            "societe_id": _soc_id,
            "societe_nom": _soc_nom,
            "attestation": 1 if (not is_tr and self._chq_attest.isChecked()) else 0,
            "attest":  1 if (not is_tr and self._chq_attest.isChecked()) else 0,
            "certificat_paiement": 1 if self._chq_cert.isChecked() else 0,
            "certificat_paiement_date": self._chq_cert_date.date().toString("yyyy-MM-dd") if self._chq_cert.isChecked() else "",
            "certificat_paiement_ref": self._chq_cert_ref.text().strip() if self._chq_cert.isChecked() else "",
            "bc":      self._chq_bc.text().strip(),
            "notes":   self._chq_bc.text().strip()
        }
        
        if self._editing_idx >= 0:
            self._cheques_temp[self._editing_idx] = chq
            self._editing_idx = -1
            self._btn_add_chq.setText("+ Ajouter cette traite" if is_tr else "+ Ajouter ce chèque")
            self._btn_add_chq.setStyleSheet("")
        else:
            self._cheques_temp.append(chq)
            
        self._refresh_chq_table()
        self._chq_num.clear(); self._chq_mt.setValue(0); self._chq_bc.clear()
        self._chq_cert.setChecked(False); self._chq_cert_ref.clear()
        self._chq_protet.setChecked(False); self._chq_sans_protet.setChecked(False)

    def _on_chq_double_click(self, idx):
        row = idx.row()
        if 0 <= row < len(self._cheques_temp):
            self._editing_idx = row
            chq = self._cheques_temp[row]
            _tidx = self._chq_type.findData(chq.get("type_effet") or "cheque")
            self._chq_type.setCurrentIndex(_tidx if _tidx >= 0 else 0)
            self._chq_num.setText(chq["ncheque"])
            self._chq_banque.setCurrentText(chq["banque"])
            self._chq_mt.setValue(chq["montant"])
            from PySide6.QtCore import QDate
            try:
                y, m, d = map(int, chq["date_cheque"].split("-"))
                self._chq_date.setDate(QDate(y, m, d))
            except Exception: pass
            _qech = QDate.fromString(str(chq.get("date_echeance") or "")[:10], "yyyy-MM-dd")
            self._chq_echeance.setDate(_qech if _qech.isValid() else self._chq_date.date())
            self._chq_acceptee.setChecked(bool(chq.get("acceptee", 1)))
            self._chq_sans_protet.setChecked(bool(chq.get("sans_protet", 0)))
            self._chq_protet.setChecked(bool(chq.get("protet_recu", 0)))
            self._chq_motif.setCurrentText(chq["motif"])
            _sidx = self._chq_societe.findData(chq.get("societe_id"))
            if _sidx >= 0 and chq.get("societe_id") is not None:
                self._chq_societe.setCurrentIndex(_sidx)
            else:
                self._chq_societe.setCurrentIndex(-1)
                self._chq_societe.clearEditText()
            self._chq_attest.setChecked(bool(chq["attest"]))
            self._chq_cert.setChecked(bool(chq.get("certificat_paiement")))
            _qcdt = QDate.fromString(str(chq.get("certificat_paiement_date") or "")[:10], "yyyy-MM-dd")
            self._chq_cert_date.setDate(_qcdt if _qcdt.isValid() else QDate.currentDate())
            self._chq_cert_ref.setText(chq.get("certificat_paiement_ref") or "")
            self._chq_bc.setText(chq["bc"])
            self._btn_add_chq.setText("💾 Mettre à jour l'effet")
            self._btn_add_chq.setStyleSheet("background:#EF9F27; color:white; border-radius:6px; font-weight:bold; font-size:10pt;")

    def _del_chq_temp(self):
        rows = self._tbl_chq_temp.selectionModel().selectedRows()
        if not rows: return
        idx = rows[0].row()
        if 0 <= idx < len(self._cheques_temp):
            self._cheques_temp.pop(idx)
            self._refresh_chq_table()

    def _refresh_chq_table(self):
        self._tbl_chq_temp.setRowCount(0)
        total = 0.0
        for chq in self._cheques_temp:
            r = self._tbl_chq_temp.rowCount(); self._tbl_chq_temp.insertRow(r)
            is_tr = (chq.get("type_effet") or "cheque") == "traite"
            dt_disp = chq.get("date_echeance") or chq["date_cheque"] if is_tr else chq["date_cheque"]
            for ci,v in enumerate(["Traite" if is_tr else "Chèque",
                                    chq["ncheque"],chq["banque"],
                                    fmt_money(chq["montant"]),dt_disp,
                                    chq.get("societe_nom") or "—",
                                    "✓" if chq.get("certificat_paiement") else "—",
                                    chq["motif"]]):
                item = QTableWidgetItem(str(v)); item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                self._tbl_chq_temp.setItem(r,ci,item)
            total += chq["montant"]
        n = len(self._cheques_temp)
        self._lbl_chq_count.setText(f"{n} chèque{'s' if n>1 else ''} ajouté{'s' if n>1 else ''}")
        self._lbl_total_temp.setText(f"Total capital : {fmt_money(total)}" if n else "")

    def _save(self):
        if self._cmb_deb.currentData() is None:
            QMessageBox.warning(self,"Erreur","Sélectionnez un débiteur."); return
        if not self._cheques_temp:
            QMessageBox.warning(self,"Erreur","Ajoutez au moins un chèque."); return

        num = self._num_dos.text()
        data = {
            "numero_dossier":  num,
            "prefix":          self._pfx.currentText(),
            "debiteur_id":     self._cmb_deb.currentData(),
            "boite_id":        self._cmb_boite.currentData(),
            "statut":          "impaye",
            "taux_interet":    self._taux.value(),
            "chemise":         self._chemise.text().strip(),
            "emplacement_physique": self._emp_phys.text().strip(),
            "agent_responsable":    self._agent.currentText().strip(),
            "notes_internes":  self._notes_int.toPlainText().strip(),
            "tribunal":        self._tribunal.currentText().strip(),
        }
        try:
            dao.create_dossier_complet(data, self._cheques_temp)
            self.accept()
        except ValueError as ve:
            QMessageBox.warning(self, "Erreur Doublon", str(ve))
        except Exception as e:
            QMessageBox.critical(self,"Erreur DB", str(e))

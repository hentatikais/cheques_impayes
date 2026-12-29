"""
ui/dialogs/detail_dialog.py — Fiche complète d'un dossier (modèle 1 dossier N chèques)
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QTabWidget, QWidget, QFormLayout, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QSizePolicy,
    QMessageBox, QComboBox,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QBrush, QColor, QKeySequence, QShortcut

import core.dao as dao
from core.scoring import score_from_row
from ui.font_helper import sans as _F
from ui.widgets import (
    PrimaryButton, SecondaryButton, SectionTitle, SortItem,
    fmt_dt, fmt_money, STATUT_COLORS, C_RED, C_AMBER, C_GREEN, C_BLUE
)
from ui.dialogs.action_dialog import ActionDialog
from ui.dialogs.solder_dialog import SolderDialog


def open_sortie_signature_dialog(parent, cheque_id: int) -> bool:
    """Dialogue rapide pour sortir un chèque en vue de la signature/légalisation du certificat."""
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QLineEdit, QHBoxLayout, QMessageBox
    chq = dao.get_cheque(cheque_id)
    if not chq:
        return False
    dlg = QDialog(parent)
    dlg.setWindowTitle(f"✍️ Sortie pour signature certificat — Chèque N° {chq.get('numero_cheque','')}")
    dlg.setMinimumWidth(440)
    lay = QVBoxLayout(dlg)
    lay.setSpacing(12)
    lay.setContentsMargins(18, 16, 18, 16)

    form = QFormLayout()
    form.setSpacing(10)
    inp_porteur = QLineEdit()
    inp_porteur.setPlaceholderText("Ex: Gérant, Coursier, Municipalité, Notaire…")
    inp_porteur.setFixedHeight(32)
    inp_notes = QLineEdit()
    inp_notes.setPlaceholderText("Note / motif complémentaire (optionnel)")
    inp_notes.setFixedHeight(32)
    form.addRow("Empl. actuel :", QLabel(str(chq.get("emplacement_physique") or "Bureau")))
    form.addRow("Porteur / Dest. :", inp_porteur)
    form.addRow("Notes :", inp_notes)
    lay.addLayout(form)

    btns = QHBoxLayout()
    btns.addStretch()
    b_cancel = SecondaryButton("Annuler")
    b_cancel.clicked.connect(dlg.reject)
    b_ok = PrimaryButton("Enregistrer la sortie")
    btns.addWidget(b_cancel)
    btns.addWidget(b_ok)
    lay.addLayout(btns)

    def _save():
        try:
            dao.sortir_cheque_signature(cheque_id, porteur=inp_porteur.text(), notes=inp_notes.text())
            dlg.accept()
        except Exception as e:
            QMessageBox.warning(dlg, "Sortie signature", str(e))

    b_ok.clicked.connect(_save)
    return dlg.exec() == QDialog.DialogCode.Accepted


def open_retour_signature_dialog(parent, cheque_id: int) -> bool:
    """Dialogue rapide pour enregistrer le retour physique d'un chèque sorti pour signature."""
    from PySide6.QtWidgets import (
        QDialog, QVBoxLayout, QFormLayout, QComboBox, QCheckBox, QLineEdit, QHBoxLayout, QMessageBox
    )
    chq = dao.get_cheque(cheque_id)
    if not chq:
        return False
    active = dao.get_sortie_signature_active(cheque_id)
    orig = (active.get("emplacement_depart") if active else "") or "Bureau"

    dlg = QDialog(parent)
    dlg.setWindowTitle(f"↩️ Retour signature certificat — Chèque N° {chq.get('numero_cheque','')}")
    dlg.setMinimumWidth(440)
    lay = QVBoxLayout(dlg)
    lay.setSpacing(12)
    lay.setContentsMargins(18, 16, 18, 16)

    form = QFormLayout()
    form.setSpacing(10)
    if active:
        form.addRow(
            "Sorti le :",
            QLabel(f"{str(active.get('date_sortie',''))[:10]}  ·  Porteur : {active.get('porteur') or '—'}"),
        )
    cmb_dest = QComboBox()
    cmb_dest.setFixedHeight(32)
    empls = [e["nom"] for e in dao.list_emplacements(actifs_uniquement=True) if e["nom"] != dao.EMPL_SORTIE_SIGNATURE]
    if orig not in empls:
        empls.insert(0, orig)
    cmb_dest.addItems(empls)
    cmb_dest.setCurrentText(orig)

    chk_cert = QCheckBox("Marquer le certificat de paiement comme délivré")
    chk_cert.setChecked(True)
    inp_notes = QLineEdit()
    inp_notes.setPlaceholderText("Note retour (optionnel)")
    inp_notes.setFixedHeight(32)

    form.addRow("Replacer à :", cmb_dest)
    form.addRow("", chk_cert)
    form.addRow("Notes :", inp_notes)
    lay.addLayout(form)

    btns = QHBoxLayout()
    btns.addStretch()
    b_cancel = SecondaryButton("Annuler")
    b_cancel.clicked.connect(dlg.reject)
    b_ok = PrimaryButton("Enregistrer le retour")
    btns.addWidget(b_cancel)
    btns.addWidget(b_ok)
    lay.addLayout(btns)

    def _save():
        try:
            dao.retourner_cheque_signature(
                cheque_id,
                emplacement_retour=cmb_dest.currentText(),
                marquer_certificat=chk_cert.isChecked(),
                notes=inp_notes.text(),
            )
            dlg.accept()
        except Exception as e:
            QMessageBox.warning(dlg, "Retour signature", str(e))

    b_ok.clicked.connect(_save)
    return dlg.exec() == QDialog.DialogCode.Accepted


class DetailDialog(QDialog):
    def __init__(self, dossier_id: int, parent=None, dossier_ids: list[int] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Détail dossier")
        self.setMinimumSize(900, 700)
        self._did = dossier_id
        self._list_dids: list[int] = list(dossier_ids) if dossier_ids else []
        self._box_dids: list[int] = self._load_box_sibling_ids(dossier_id)
        # Si l'utilisateur ouvre depuis une recherche restreinte (<= 5 résultats) ou sans liste,
        # naviguer directement dans toute la boîte (ex. BOITE5-018 -> BOITE5-019)
        if len(self._list_dids) <= 5 and len(self._box_dids) > len(self._list_dids):
            self._dids = list(self._box_dids)
            self._nav_mode = "box"
        elif self._list_dids:
            self._dids = list(self._list_dids)
            self._nav_mode = "list"
        else:
            self._dids = list(self._box_dids) if self._box_dids else [dossier_id]
            self._nav_mode = "box"
        try:
            self._curr_idx = self._dids.index(dossier_id)
        except ValueError:
            self._dids.append(dossier_id)
            self._curr_idx = len(self._dids) - 1
        self._build_ui()
        QShortcut(QKeySequence("Alt+Left"), self, self._prev_dossier)
        QShortcut(QKeySequence("Alt+Right"), self, self._next_dossier)
        self._load()
        self._update_nav_buttons()

    def _load_box_sibling_ids(self, dossier_id: int) -> list[int]:
        cur_dos = dao.query("SELECT boite_id FROM dossiers WHERE id=?", (dossier_id,))
        boite_id = cur_dos[0].get("boite_id") if cur_dos else None
        if boite_id is not None:
            sibs = dao.query(
                "SELECT id FROM dossiers WHERE boite_id=? ORDER BY numero_dossier ASC, id ASC",
                (boite_id,),
            )
            if len(sibs) > 1:
                return [int(r["id"]) for r in sibs]
        all_d = dao.query("SELECT id FROM dossiers ORDER BY numero_dossier ASC, id ASC")
        return [int(r["id"]) for r in all_d]

    # ── Construction UI ───────────────────────────────────────────────────
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)

        # Header
        self._hdr = QFrame(); self._hdr.setFixedHeight(72)
        self._hdr.setStyleSheet("background:#1A1A2E;")
        hl = QHBoxLayout(self._hdr); hl.setContentsMargins(24,0,24,0)
        self._hdr_num    = QLabel("—"); self._hdr_num.setFont(_F(15,True))
        self._hdr_num.setStyleSheet("color:white;border:none;")
        self._hdr_name   = QLabel("—"); self._hdr_name.setFont(_F(13))
        self._hdr_name.setStyleSheet("color:#9FE1CB;border:none;")
        self._hdr_statut = QLabel("—")
        self._hdr_statut.setStyleSheet(
            "border-radius:10px;padding:3px 12px;font-size:9pt;font-weight:600;")
        hl.addWidget(self._hdr_num); hl.addWidget(QLabel("  —  ").setStyleSheet if False else QLabel("  —  "))
        hl.addWidget(self._hdr_name,1); hl.addWidget(self._hdr_statut)
        outer.addWidget(self._hdr)

        # KPI row
        kpi_row = QHBoxLayout(); kpi_row.setSpacing(10)
        kpi_row.setContentsMargins(20,12,20,0)
        self._k = {}
        for key, lbl, col in [
            ("nb_cheques",  "Nb chèques",     "#185FA5"),
            ("montant",     "Capital total",   C_RED),
            ("restant",     "Capital restant", C_RED),
            ("interets",    "Intérêts restants",C_AMBER),
            ("total",       "Total dû",        C_RED),
            ("verse",       "Déjà versé",      C_GREEN),
        ]:
            w = QFrame()
            w.setStyleSheet("background:white;border-radius:8px;border:1px solid #EEE;")
            w.setFixedHeight(72)
            wl = QVBoxLayout(w); wl.setContentsMargins(12,8,12,8); wl.setSpacing(2)
            lb = QLabel(lbl); lb.setStyleSheet("color:#888;font-size:8pt;border:none;")
            vl = QLabel("—"); vl.setFont(_F(12,True))
            vl.setStyleSheet(f"color:{col};border:none;")
            vl.setObjectName("kv")
            wl.addWidget(lb); wl.addWidget(vl)
            self._k[key] = w
            kpi_row.addWidget(w,1)
        outer.addLayout(kpi_row)

        # ── Barre de workflow guidé ──────────────────────────────────────
        self._wf_bar = QFrame()
        self._wf_bar.setStyleSheet(
            "QFrame{background:white;border-radius:8px;border:1px solid #DDE3ED;margin:8px 20px 0 20px;}"
        )
        wfl = QHBoxLayout(self._wf_bar)
        wfl.setContentsMargins(12, 6, 12, 6)
        wfl.setSpacing(8)
        self._wf_steps_lbl = QLabel("")
        self._wf_steps_lbl.setTextFormat(Qt.TextFormat.RichText)
        self._wf_steps_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self._wf_steps_lbl.setOpenExternalLinks(False)
        self._wf_steps_lbl.setToolTip("Cliquez sur n'importe quelle étape pour y passer directement")
        self._wf_steps_lbl.linkActivated.connect(self._on_workflow_step_clicked)
        self._wf_steps_lbl.setStyleSheet("font-size:8.5pt;border:none;background:transparent;")
        self._wf_rec_lbl = QLabel("")
        self._wf_rec_lbl.setWordWrap(True)
        self._wf_rec_lbl.setStyleSheet("font-size:8.5pt;color:#555;border:none;background:transparent;")
        self._btn_wf_next = PrimaryButton("▶️ Étape suivante")
        self._btn_wf_next.setFixedHeight(28)
        self._btn_wf_next.clicked.connect(self._execute_workflow_step)
        wfl.addWidget(self._wf_steps_lbl)
        wfl.addWidget(self._wf_rec_lbl, 1)
        wfl.addWidget(self._btn_wf_next)
        self._wf_rec: dict = {}
        outer.addWidget(self._wf_bar)

        # Onglets
        tabs = QTabWidget()
        tabs.setContentsMargins(16,8,16,8)
        tabs.setStyleSheet("""
            QTabWidget::pane{border:1px solid #EEE;border-radius:8px;background:white;margin:12px 16px 8px 16px;}
            QTabBar::tab{padding:8px 18px;font-size:10pt;background:#F5F6FA;
                         border:1px solid #EEE;margin-right:2px;}
            QTabBar::tab:selected{background:white;color:#0F6E56;
                                   border-bottom:2px solid #0F6E56;font-weight:600;}
        """)

        # ── Tab Chèques ────────────────────────────────────────────────────
        tab_chq = QWidget(); tab_chq.setStyleSheet("background:white;")
        chq_lay = QVBoxLayout(tab_chq); chq_lay.setContentsMargins(16,12,16,12)
        btn_row_chq = QHBoxLayout()
        self._btn_cert_badge = SecondaryButton("Certificat : Non délivré")
        self._btn_cert_badge.setFixedHeight(32)
        self._btn_cert_badge.clicked.connect(self._edit_certificat)
        btn_add = PrimaryButton("+ Ajouter un chèque"); btn_add.clicked.connect(self._add_cheque)
        self._btn_payer = PrimaryButton("💰 Enregistrer un paiement")
        self._btn_payer.setStyleSheet(
            "QPushButton{background:#1D9E75;color:white;font-weight:bold;"
            "border-radius:6px;font-size:10pt;padding:0 16px;}"
            "QPushButton:hover{background:#16805E;}"
            "QPushButton:pressed{background:#0F6048;}"
        )
        self._btn_payer.clicked.connect(self._solder_dossier)
        btn_row_chq.addWidget(self._btn_cert_badge)
        btn_row_chq.addStretch()
        btn_row_chq.addWidget(btn_add)
        btn_row_chq.addWidget(self._btn_payer)
        chq_lay.addLayout(btn_row_chq)
        self._tbl_chq = self._make_table(
            ["Statut","N° Chèque","Banque","Montant","Versé","Empl.","Date","Société","Motif","Refus","Cert.P.","ARP"],
            [70,100,90,85,85,80,82,110,120,78,55,75])
        self._tbl_chq.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tbl_chq.customContextMenuRequested.connect(self._chq_context_menu)
        self._tbl_chq.cellDoubleClicked.connect(self._on_chq_double_click)
        chq_lay.addWidget(self._tbl_chq,1)
        self._lbl_chq_total = QLabel(""); self._lbl_chq_total.setStyleSheet("color:#555;font-size:9pt;")
        chq_lay.addWidget(self._lbl_chq_total)
        tabs.addTab(tab_chq, "🗒 Chèques")

        # ── Tab Infos ─────────────────────────────────────────────────────
        tab_info = QWidget(); tab_info.setStyleSheet("background:white;")
        info_lay = QHBoxLayout(tab_info); info_lay.setContentsMargins(20,16,20,16); info_lay.setSpacing(24)
        self._form_dossier  = QFormLayout(); self._form_dossier.setSpacing(9)
        self._form_debiteur = QFormLayout(); self._form_debiteur.setSpacing(9)
        btn_edit_dos = SecondaryButton("✏️ Certificats (tous chèques)")
        btn_edit_dos.setFixedHeight(30)
        btn_edit_dos.clicked.connect(self._edit_certificat)
        btn_open_att = SecondaryButton("📜 Attestation (FR / AR)")
        btn_open_att.setFixedHeight(30)
        btn_open_att.clicked.connect(lambda: self._open_attestation_dossier())
        dos_btn_row = QHBoxLayout()
        dos_btn_row.addWidget(btn_edit_dos)
        dos_btn_row.addWidget(btn_open_att)
        dos_btn_row.addStretch()

        btn_edit_deb = SecondaryButton("✏️ Modifier débiteur (Gérant / CIN / …)")
        btn_edit_deb.setFixedHeight(30)
        btn_edit_deb.clicked.connect(self._edit_debiteur)
        lc = QVBoxLayout(); lc.addWidget(SectionTitle("Dossier & Archive")); lc.addLayout(self._form_dossier); lc.addSpacing(8); lc.addLayout(dos_btn_row); lc.addStretch()
        rc = QVBoxLayout(); rc.addWidget(SectionTitle("Débiteur")); rc.addLayout(self._form_debiteur); rc.addSpacing(8); rc.addWidget(btn_edit_deb); rc.addStretch()
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.VLine); sep.setStyleSheet("color:#EEE;")
        info_lay.addLayout(lc,1); info_lay.addWidget(sep); info_lay.addLayout(rc,1)
        tabs.addTab(tab_info, "ℹ️ Informations")

        # ── Tab Historique actions ─────────────────────────────────────────
        tab_hist = QWidget(); tab_hist.setStyleSheet("background:white;")
        hist_lay = QVBoxLayout(tab_hist); hist_lay.setContentsMargins(16,12,16,12)
        btn_act = PrimaryButton("+ Ajouter une action"); btn_act.clicked.connect(self._add_action)
        btn_ech = PrimaryButton("📅 Créer un échéancier")
        btn_ech.setStyleSheet(
            "QPushButton{background:#185FA5;color:white;font-weight:bold;"
            "border-radius:6px;font-size:10pt;padding:0 14px;}"
            "QPushButton:hover{background:#1249A0;}"
        )
        btn_ech.clicked.connect(self._create_echeancier)
        ar = QHBoxLayout(); ar.addStretch(); ar.addWidget(btn_ech); ar.addWidget(btn_act)
        hist_lay.addLayout(ar)
        self._timeline_lay = QVBoxLayout(); self._timeline_lay.setSpacing(6)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        cont = QWidget(); cont.setStyleSheet("background:white;")
        sl = QVBoxLayout(cont); sl.setContentsMargins(0,0,0,0)
        sl.addLayout(self._timeline_lay); sl.addStretch()
        scroll.setWidget(cont); hist_lay.addWidget(scroll,1)
        tabs.addTab(tab_hist, "📞 Actions / Relances")

        # ── Tab Trajectoire ────────────────────────────────────────────────
        tab_traj = QWidget(); tab_traj.setStyleSheet("background:white;")
        traj_lay = QVBoxLayout(tab_traj); traj_lay.setContentsMargins(16,12,16,12)
        self._traj_lay = QVBoxLayout(); self._traj_lay.setSpacing(6)
        scroll2 = QScrollArea(); scroll2.setWidgetResizable(True); scroll2.setFrameShape(QFrame.Shape.NoFrame)
        cont2 = QWidget(); cont2.setStyleSheet("background:white;")
        sl2 = QVBoxLayout(cont2); sl2.setContentsMargins(0,0,0,0)
        sl2.addLayout(self._traj_lay); sl2.addStretch()
        scroll2.setWidget(cont2); traj_lay.addWidget(scroll2,1)
        tabs.addTab(tab_traj, "🔄 Trajectoire")

        # ── Tab Calcul créance ────────────────────────────────────────────
        tab_calc = QWidget(); tab_calc.setStyleSheet("background:white;")
        tab_calc_outer = QVBoxLayout(tab_calc); tab_calc_outer.setContentsMargins(0,0,0,0)
        scroll3 = QScrollArea(); scroll3.setWidgetResizable(True); scroll3.setFrameShape(QFrame.Shape.NoFrame)
        scroll3.setStyleSheet("background:white;")
        cont3 = QWidget(); cont3.setStyleSheet("background:white;")
        self._calc_lay = QVBoxLayout(cont3)
        self._calc_lay.setContentsMargins(20,16,20,16)
        self._calc_lay.setSpacing(6)
        scroll3.setWidget(cont3)
        tab_calc_outer.addWidget(scroll3)
        tabs.addTab(tab_calc, "💰 Calcul créance")

        outer.addWidget(tabs,1)

        # Barre boutons
        foot = QFrame(); foot.setFixedHeight(52)
        foot.setStyleSheet("background:white;border-top:1px solid #EEE;")
        fl = QHBoxLayout(foot); fl.setContentsMargins(20,0,20,0)
        
        # Navigation boutons
        self._btn_prev_dossier = SecondaryButton("◀ Précédent")
        self._btn_prev_dossier.clicked.connect(self._prev_dossier)
        self._btn_next_dossier = SecondaryButton("Suivant ▶")
        self._btn_next_dossier.clicked.connect(self._next_dossier)
        
        self._lbl_nav_info = QLabel("")
        self._lbl_nav_info.setStyleSheet("color:#1A1A2E; font-size:10pt; font-weight:600; margin: 0 10px;")
        
        fl.addWidget(self._btn_prev_dossier)
        fl.addWidget(self._lbl_nav_info)
        fl.addWidget(self._btn_next_dossier)

        self._cmb_nav_scope = QComboBox()
        self._cmb_nav_scope.setFixedHeight(30)
        self._cmb_nav_scope.setStyleSheet(
            "QComboBox{border:1px solid #CDD5E0;border-radius:6px;padding:2px 8px;font-size:8.5pt;background:white;color:#1A1A2E;}"
        )
        self._cmb_nav_scope.addItem(f"📦 Toute la boîte ({len(self._box_dids)})", "box")
        if len(self._list_dids) > 1 and self._list_dids != self._box_dids:
            self._cmb_nav_scope.addItem(f"📋 Liste filtrée ({len(self._list_dids)})", "list")
        idx_scope = self._cmb_nav_scope.findData(self._nav_mode)
        if idx_scope >= 0:
            self._cmb_nav_scope.setCurrentIndex(idx_scope)
        self._cmb_nav_scope.currentIndexChanged.connect(self._on_nav_scope_changed)
        self._cmb_nav_scope.setVisible(self._cmb_nav_scope.count() > 1)
        fl.addSpacing(8)
        fl.addWidget(self._cmb_nav_scope)
        
        fl.addStretch()
        self._btn_courriers = SecondaryButton("📨 Courriers (Aperçu A4) ▾")
        self._btn_courriers.setStyleSheet(
            "QPushButton{background:#EBF5FB;border:1px solid #B5D4F4;border-radius:6px;"
            "padding:4px 12px;color:#185FA5;font-weight:600;}"
            "QPushButton:hover{background:#D6EAF8;}"
        )
        self._btn_courriers.clicked.connect(self._open_courriers_menu)
        fl.addWidget(self._btn_courriers)

        self._btn_wa = SecondaryButton("💬 WhatsApp / SMS")
        self._btn_wa.setStyleSheet(
            "QPushButton{background:#E8F8F0;border:1px solid #A3DFC1;border-radius:6px;"
            "padding:4px 12px;color:#0F6E56;font-weight:600;}"
            "QPushButton:hover{background:#D1F2E2;}"
        )
        self._btn_wa.clicked.connect(self._open_relance_whatsapp_menu)
        fl.addWidget(self._btn_wa)

        btn_close = SecondaryButton("Fermer"); btn_close.clicked.connect(self.accept)
        fl.addWidget(btn_close)
        outer.addWidget(foot)

    def _make_table(self, headers, widths) -> QTableWidget:
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.setAlternatingRowColors(True)
        t.verticalHeader().setVisible(False)
        t.setShowGrid(False)
        t.setStyleSheet("""
            QTableWidget{background:white;border:none;font-size:10pt;}
            QTableWidget::item{padding:5px 8px;}
            QTableWidget::item:selected{background:#E1F5EE;color:#0F6E56;}
            QHeaderView::section{background:#F8F9FA;color:#666;font-size:9pt;
                font-weight:600;border:none;border-bottom:1px solid #EEE;padding:6px;}
        """)
        for i,(w,col) in enumerate(zip(widths, range(len(headers)))):
            t.setColumnWidth(col, w)
        t.horizontalHeader().setStretchLastSection(True)
        t.setSortingEnabled(True)
        return t

    # ── Chargement des données ────────────────────────────────────────────
    def _load(self):
        dos = dao.get_dossier(self._did)
        if not dos: return

        statut = dos.get("statut","")
        fg,bg,stxt = STATUT_COLORS.get(statut, ("#555","#EEE",statut))
        self._hdr_num.setText(dos.get("numero_dossier",""))
        self._hdr_name.setText(dos.get("raison_sociale",""))
        self._hdr_statut.setText(stxt)
        self._hdr_statut.setStyleSheet(
            f"background:{bg};color:{fg};border-radius:10px;"
            f"padding:3px 12px;font-size:9pt;font-weight:600;")

        # KPI
        nb     = int(dos.get("nb_cheques") or 0)
        cap    = float(dos.get("montant_total") or 0)
        restant = float(dos.get("capital_restant") or 0)
        inter  = float(dos.get("interets_courus") or 0)
        total  = float(dos.get("total_creance") or 0)
        verse  = float(dos.get("total_verse") or 0)
        sc     = score_from_row(dos)

        nb_regle = int(dos.get("nb_cheques_regles") or 0)
        self._set_kpi("nb_cheques", f"{nb - nb_regle}/{nb}")
        self._set_kpi("montant",    fmt_money(cap))
        self._set_kpi("restant",    fmt_money(restant))
        self._set_kpi("interets",   fmt_money(inter))
        self._set_kpi("total",      fmt_money(total))
        self._set_kpi("verse",      fmt_money(verse))

        self._load_cheques(dos)
        self._load_infos(dos)
        self._load_actions()
        self._load_trajectoire()
        self._load_calcul(dos, cap, inter, nb, total, sc, verse, restant)

    def _set_kpi(self, key, text):
        v = self._k[key].findChild(QLabel, "kv")
        if v: v.setText(text)

    def _load_cheques(self, dos):
        cheques = dao.list_cheques(self._did)
        self._tbl_chq.setSortingEnabled(False)
        self._tbl_chq.setRowCount(0)
        self._cheque_ids = []   # pour retrouver l'ID par ligne
        total = 0.0
        for chq in cheques:
            r = self._tbl_chq.rowCount(); self._tbl_chq.insertRow(r)
            self._tbl_chq.setRowHeight(r, 30)
            statut = chq.get("statut_cheque", "impaye")
            is_regle = statut == "regle"
            is_irr = statut == "irrecouvrables"
            has_arp  = bool(chq.get("arp_recue"))
            statut_txt = "✓ Réglé" if is_regle else ("❌ Irrécouvrable" if is_irr else ("🏦 ARP" if has_arp else "● Impayé"))
            mt_val = float(chq.get("montant") or 0)
            verse_val = float(chq.get("montant_rembourse") or 0) if is_regle else 0.0
            verse_txt  = fmt_money(verse_val) if is_regle else "—"
            arp_txt = chq.get("arp_date", "") or "—"
            if has_arp and not is_regle:
                arp_txt = f"✓ {arp_txt[:10]}"
            elif is_regle and has_arp:
                arp_txt = "✓ Encaissé"
            elif is_regle:
                arp_txt = "—"
            else:
                arp_txt = "—"

            is_traite = (chq.get("type_effet") or "cheque") == "traite"
            num_raw = str(chq.get("numero_cheque") or "")
            num_disp = f"📄 {num_raw}" if is_traite else num_raw
            dt_raw = str((chq.get("date_echeance") or chq.get("date_cheque") or "") if is_traite else (chq.get("date_cheque") or ""))[:10]
            dt_disp = fmt_dt(dt_raw)
            rejet_info = dao.classify_motif_rejet(chq.get("motif_refus")) if not is_traite else {}
            if is_traite:
                refus_disp = "P" if chq.get("protet_recu") else ("SP" if chq.get("sans_protet") else "—")
            elif chq.get("attestation"):
                refus_disp = rejet_info.get("doc_short") or "✓"
            else:
                refus_disp = "—"
            cells = [
                (statut_txt, statut_txt),
                (num_disp, num_raw),
                (chq.get("banque") or "", (chq.get("banque") or "").lower()),
                (fmt_money(mt_val), mt_val),
                (verse_txt, verse_val),
                (chq.get("emplacement_physique") or "Bureau", (chq.get("emplacement_physique") or "Bureau").lower()),
                (dt_disp, dt_raw),
                (chq.get("societe_nom") or "—", (chq.get("societe_nom") or "").lower()),
                (chq.get("motif_refus") or "", (chq.get("motif_refus") or "").lower()),
                (refus_disp, refus_disp),
                ("✓" if chq.get("certificat_paiement") else "—", 1 if chq.get("certificat_paiement") else 0),
                (arp_txt, arp_txt),
            ]
            for ci, (disp, raw_v) in enumerate(cells):
                item = SortItem(str(disp), raw_v)
                item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                if ci == 0:
                    if is_regle:
                        item.setForeground(QBrush(QColor("#0F6E56")))
                        item.setBackground(QBrush(QColor("#E1F5EE")))
                    elif is_irr:
                        item.setForeground(QBrush(QColor("#5F5E5A")))
                        item.setBackground(QBrush(QColor("#F1EFE8")))
                    elif has_arp:
                        item.setForeground(QBrush(QColor("#1A5276")))
                        item.setBackground(QBrush(QColor("#D6EAF8")))
                    else:
                        item.setForeground(QBrush(QColor("#A32D2D")))
                        item.setBackground(QBrush(QColor("#FCEBEB")))
                if ci == 9 and not is_traite and chq.get("attestation") and rejet_info.get("doc_type"):
                    item.setForeground(QBrush(QColor(rejet_info["fg"])))
                    item.setBackground(QBrush(QColor(rejet_info["bg"])))
                if ci == 10 and chq.get("certificat_paiement"):
                    item.setForeground(QBrush(QColor("#0F6E56")))
                    item.setBackground(QBrush(QColor("#E1F5EE")))
                if ci == 11 and has_arp and not is_regle:
                    item.setForeground(QBrush(QColor("#1A5276")))
                self._tbl_chq.setItem(r, ci, item)
            # Stocker l'ID du chèque dans la ligne (données cachées)
            id_item = self._tbl_chq.item(r, 1)
            if id_item is not None:
                id_item.setData(Qt.ItemDataRole.UserRole, chq.get("id"))
            self._cheque_ids.append(chq.get("id"))
            if not is_regle:
                total += mt_val

        self._tbl_chq.setSortingEnabled(True)

        self._has_papillon = any(
            c.get("statut_cheque") not in ("regle", "irrecouvrables")
            and (c.get("type_effet") or "cheque").strip().lower() == "cheque"
            and dao.classify_motif_rejet(c.get("motif_refus"))["doc_type"] == "papillon"
            for c in cheques
        )
        self._load_workflow_bar()

        nb_impaye = sum(1 for c in cheques if c.get("statut_cheque") != "regle")
        nb_arp    = sum(1 for c in cheques if c.get("arp_recue") and c.get("statut_cheque") != "regle")
        inter = float(dos.get("interets_courus") or 0)
        total_creance = float(dos.get("total_creance") or 0)
        total_verse   = float(dos.get("total_verse") or 0)
        arp_txt = f"   ·   🏦 ARP reçues : {nb_arp}" if nb_arp else ""
        self._lbl_chq_total.setText(
            f"📌 Chèques impayés : {nb_impaye}/{len(cheques)}{arp_txt}   ·   "
            f"Capital restant : {fmt_money(total)}   ·   "
            f"Intérêts : {fmt_money(inter)}   ·   "
            f"Total dû : {fmt_money(total_creance)}   ·   "
            f"Déjà versé : {fmt_money(total_verse)}"
        )

    def _load_infos(self, dos):
        nb_chq = int(dos.get("nb_cheques") or 0)
        nb_cert = int(dos.get("nb_certificats_paiement") or 0)
        if nb_cert > 0 and nb_cert >= nb_chq and nb_chq > 0:
            cert_txt = f"✓ Délivrés ({nb_cert}/{nb_chq})"
            self._btn_cert_badge.setText(f"📜 Certificats : {nb_cert}/{nb_chq} délivrés")
            self._btn_cert_badge.setStyleSheet(
                "QPushButton{background:#E1F5EE;color:#0F6E56;border:1px solid #9FE1CB;"
                "border-radius:6px;font-size:9pt;font-weight:600;padding:0 12px;}"
                "QPushButton:hover{background:#C8EADF;}"
            )
        elif nb_cert > 0:
            cert_txt = f"Partiel ({nb_cert}/{nb_chq})"
            self._btn_cert_badge.setText(f"📜 Certificats : {nb_cert}/{nb_chq} délivrés")
            self._btn_cert_badge.setStyleSheet(
                "QPushButton{background:#FAEEDA;color:#854F0B;border:1px solid #F5CBA7;"
                "border-radius:6px;font-size:9pt;font-weight:600;padding:0 12px;}"
                "QPushButton:hover{background:#F5DEC0;}"
            )
        else:
            cert_txt = f"Non délivrés (0/{nb_chq})" if nb_chq else "Non délivré"
            self._btn_cert_badge.setText(f"📜 Certificats : 0/{nb_chq} délivrés")
            self._btn_cert_badge.setStyleSheet(
                "QPushButton{background:#F3F4F6;color:#555;border:1px solid #CDD5E0;"
                "border-radius:6px;font-size:9pt;font-weight:600;padding:0 12px;}"
                "QPushButton:hover{background:#E5E7EB;}"
            )
        self._fill_form(self._form_dossier, [
            ("N° Dossier",       dos.get("numero_dossier","")),
            ("Société(s) chèques", dos.get("societes_cheques","") or "—"),
            ("Certificat paiement", cert_txt),
            ("Tribunal compétent", dos.get("tribunal","") or "—"),
            ("N° SRC",           dos.get("src_ref","") or "—"),
            ("Statut",           dos.get("statut","").capitalize()),
            ("Boîte archive",    dos.get("boite_code","") or "—"),
            ("Chemise",          dos.get("chemise","") or "—"),
            ("Emplacement",      dos.get("emplacement_physique","") or "—"),
            ("Réf. bordereau",   dos.get("ref_bordereau","") or "—"),
            ("SRC",              dos.get("src_nom","") or "—"),
            ("Date mandat SRC",  fmt_dt(dos.get("src_date_mandat")) or "—"),
            ("Commission SRC",   f"{dos.get('src_commission_pct',0):.1f}%" if dos.get("src_commission_pct") else "—"),
            ("Taux intérêt",     f"{dos.get('taux_interet',8)} %/an"),
            ("Motif IRR",        dos.get("irr_motif","") or "—"),
            ("Agent",            dos.get("agent_responsable","") or "—"),
        ])
        self._fill_form(self._form_debiteur, [
            ("Raison sociale",   dos.get("raison_sociale","")),
            ("Téléphone",        dos.get("telephone","") or "—"),
            ("Téléphone 2",      dos.get("telephone2","") or "—"),
            ("Email",            dos.get("email","") or "—"),
            ("MF",               dos.get("matricule_fiscal","") or "—"),
            ("N° CIN",           dos.get("cin","") or "—"),
            ("Gérant",           dos.get("gerant","") or "—"),
            ("Banque princ.",    dos.get("banque_principale","") or "—"),
            ("Risque",           (dos.get("risque","") or "faible").upper()),
        ])

    def _fill_form(self, form, rows):
        while form.rowCount(): form.removeRow(0)
        for lbl, val in rows:
            lb = QLabel(lbl+" :"); lb.setStyleSheet("color:#888;font-size:9pt;")
            vl = QLabel(str(val) if val else "—"); vl.setStyleSheet("color:#333;font-size:9pt;")
            form.addRow(lb, vl)

    def _load_actions(self):
        # Vider
        while self._timeline_lay.count():
            item = self._timeline_lay.takeAt(0)
            if item is not None:
                w = item.widget()
                if w is not None:
                    w.deleteLater()

        actions = dao.list_actions(self._did)
        all_pays = dao.list_paiements(self._did)
        if not actions and not all_pays:
            lbl = QLabel("Aucune action enregistrée")
            lbl.setStyleSheet("color:#888;padding:12px;")
            self._timeline_lay.addWidget(lbl); return

        COLORS = {
            "Appel téléphonique":"#378ADD","SMS":"#378ADD","Email":"#378ADD",
            "Courrier RAR":"#EF9F27","Mise en demeure (MDM)":"#EF9F27",
            "Paiement reçu":"#1D9E75","Accord amiable":"#1D9E75",
            "Passage SRC":"#7F77DD","Jugement / Injonction":"#7F77DD",
            "Plainte pénale":"#E24B4A","Retour irrécouvrabilité":"#E24B4A",
            "ARP reçue":"#1A5276",
        }
        matched_pay_ids: set[int] = set()
        for a in actions:
            color = COLORS.get(a.get("type_action",""), "#888")
            row = QFrame()
            row.setStyleSheet(f"background:#FAFAFA;border-radius:8px;"
                              f"border-left:4px solid {color};")
            rl = QHBoxLayout(row); rl.setContentsMargins(12,8,12,8); rl.setSpacing(10)
            left = QVBoxLayout(); left.setSpacing(2)
            dl = QLabel(fmt_dt(a.get("date_action"))); dl.setStyleSheet(f"color:{color};font-size:8pt;font-weight:600;border:none;")
            tl = QLabel(a.get("type_action","")); tl.setFont(_F(11,True)); tl.setStyleSheet("color:#1A1A2E;border:none;")
            nl = QLabel(a.get("notes","") or a.get("resultat","")); nl.setStyleSheet("color:#888;font-size:8pt;border:none;"); nl.setWordWrap(True)
            left.addWidget(dl); left.addWidget(tl); left.addWidget(nl)
            rl.addLayout(left,1)
            if a.get("montant") and float(a["montant"]) > 0:
                ml = QLabel(fmt_money(a["montant"])); ml.setFont(_F(11,True))
                ml.setStyleSheet("color:#0F6E56;border:none;"); rl.addWidget(ml)
            if a.get("agent"):
                al = QLabel(f"👤 {a['agent']}"); al.setStyleSheet("color:#AAA;font-size:8pt;border:none;"); rl.addWidget(al)

            if a.get("type_action") == "Paiement reçu":
                action_date = a.get("date_action", "")[:10]
                action_montant = float(a.get("montant") or 0)
                r_pay = dao.query(
                    "SELECT id FROM paiements WHERE dossier_id=? AND date_paiement=? AND abs(montant_verse - ?) < 0.005",
                    (self._did, action_date, action_montant)
                )
                if r_pay:
                    pay_id = r_pay[0]["id"]
                    matched_pay_ids.add(pay_id)
                    btn_print = SecondaryButton("📄 Quittance")
                    btn_print.setFixedHeight(24)
                    btn_print.setStyleSheet(
                        "QPushButton{background:#E1F5EE;border:1px solid #CDD5E0;"
                        "border-radius:4px;font-size:8pt;padding:0 8px;color:#0F6E56;font-weight:600;}"
                        "QPushButton:hover{background:#C8EADF;}"
                    )
                    btn_print.clicked.connect(lambda checked=False, pid=pay_id: self._print_quittance_a_posteriori(pid))
                    rl.addWidget(btn_print)

                    btn_att = SecondaryButton("📜 Attestation")
                    btn_att.setFixedHeight(24)
                    btn_att.setStyleSheet(
                        "QPushButton{background:#EBF5FB;border:1px solid #B5D4F4;"
                        "border-radius:4px;font-size:8pt;padding:0 8px;color:#185FA5;font-weight:600;}"
                        "QPushButton:hover{background:#D6EAF8;}"
                    )
                    btn_att.clicked.connect(lambda checked=False, pid=pay_id: self._open_attestation_paiement(pid))
                    rl.addWidget(btn_att)

                    btn_del = SecondaryButton("🗑 Supprimer")
                    btn_del.setFixedHeight(24)
                    btn_del.setStyleSheet(
                        "QPushButton{background:#FCEBEB;border:1px solid #E24B4A;"
                        "border-radius:4px;font-size:8pt;padding:0 8px;color:#A32D2D;font-weight:600;}"
                        "QPushButton:hover{background:#FADBD8;}"
                    )
                    btn_del.clicked.connect(lambda checked=False, pid=pay_id, aid=a["id"]: self._delete_paiement(pid, aid))
                    rl.addWidget(btn_del)

            self._timeline_lay.addWidget(row)

        # Afficher aussi les paiements sans action associée (ex: import Excel reconstitué)
        orphan_pays = [p for p in dao.list_paiements(self._did) if p["id"] not in matched_pay_ids]
        for p in orphan_pays:
            pay_id = p["id"]
            row = QFrame()
            row.setStyleSheet("background:#F4FBF8;border-radius:8px;border-left:4px solid #1D9E75;")
            rl = QHBoxLayout(row); rl.setContentsMargins(12,8,12,8); rl.setSpacing(10)
            left = QVBoxLayout(); left.setSpacing(2)
            dl = QLabel(fmt_dt(p.get("date_paiement"))); dl.setStyleSheet("color:#1D9E75;font-size:8pt;font-weight:600;border:none;")
            mode = p.get("mode_paiement") or "Règlement"
            tl = QLabel(f"Règlement enregistré ({mode})"); tl.setFont(_F(11,True)); tl.setStyleSheet("color:#1A1A2E;border:none;")
            note_txt = p.get("notes") or p.get("ref_paiement") or ""
            nl = QLabel(note_txt); nl.setStyleSheet("color:#888;font-size:8pt;border:none;"); nl.setWordWrap(True)
            left.addWidget(dl); left.addWidget(tl); left.addWidget(nl)
            rl.addLayout(left, 1)
            if p.get("montant_verse") and float(p["montant_verse"]) > 0:
                ml = QLabel(fmt_money(p["montant_verse"])); ml.setFont(_F(11,True))
                ml.setStyleSheet("color:#0F6E56;border:none;"); rl.addWidget(ml)
            if p.get("agent_nom"):
                al = QLabel(f"👤 {p['agent_nom']}"); al.setStyleSheet("color:#AAA;font-size:8pt;border:none;"); rl.addWidget(al)

            btn_print = SecondaryButton("📄 Quittance")
            btn_print.setFixedHeight(24)
            btn_print.setStyleSheet(
                "QPushButton{background:#E1F5EE;border:1px solid #CDD5E0;"
                "border-radius:4px;font-size:8pt;padding:0 8px;color:#0F6E56;font-weight:600;}"
                "QPushButton:hover{background:#C8EADF;}"
            )
            btn_print.clicked.connect(lambda checked=False, pid=pay_id: self._print_quittance_a_posteriori(pid))
            rl.addWidget(btn_print)

            btn_att = SecondaryButton("📜 Attestation")
            btn_att.setFixedHeight(24)
            btn_att.setStyleSheet(
                "QPushButton{background:#EBF5FB;border:1px solid #B5D4F4;"
                "border-radius:4px;font-size:8pt;padding:0 8px;color:#185FA5;font-weight:600;}"
                "QPushButton:hover{background:#D6EAF8;}"
            )
            btn_att.clicked.connect(lambda checked=False, pid=pay_id: self._open_attestation_paiement(pid))
            rl.addWidget(btn_att)

            btn_del = SecondaryButton("🗑 Supprimer")
            btn_del.setFixedHeight(24)
            btn_del.setStyleSheet(
                "QPushButton{background:#FCEBEB;border:1px solid #E24B4A;"
                "border-radius:4px;font-size:8pt;padding:0 8px;color:#A32D2D;font-weight:600;}"
                "QPushButton:hover{background:#FADBD8;}"
            )
            btn_del.clicked.connect(lambda checked=False, pid=pay_id: self._delete_paiement(pid, 0))
            rl.addWidget(btn_del)
            self._timeline_lay.addWidget(row)

    def _load_trajectoire(self):
        while self._traj_lay.count():
            item = self._traj_lay.takeAt(0)
            if item is not None:
                w = item.widget()
                if w is not None:
                    w.deleteLater()

        historique = dao.list_historique_numeros(self._did)
        TYPE_COLORS = {
            "interne":        ("#185FA5","#E6F1FB","📁 Classement interne"),
            "src":            ("#854F0B","#FAEEDA","🏢 Société de recouvrement"),
            "irrecouvrables": ("#A32D2D","#FCEBEB","❌ Irrécouvrable"),
            "judiciaire":     ("#534AB7","#EEEDFE","⚖️ Judiciaire"),
            "ancien":         ("#5F5E5A","#F1EFE8","🕐 Ancien numéro"),
        }

        if not historique:
            lbl = QLabel("Aucun historique de numéros.")
            lbl.setStyleSheet("color:#888;padding:12px;")
            self._traj_lay.addWidget(lbl); return

        for h in historique:
            typ = h.get("type_numero","interne")
            fg,bg,tlbl = TYPE_COLORS.get(typ, ("#555","#F5F5F5","—"))
            card = QFrame()
            card.setStyleSheet(f"background:{bg};border-radius:8px;border-left:4px solid {fg};")
            cl = QVBoxLayout(card); cl.setContentsMargins(14,9,14,9); cl.setSpacing(3)
            th = QHBoxLayout()
            tl = QLabel(tlbl); tl.setFont(_F(10,True)); tl.setStyleSheet(f"color:{fg};border:none;")
            dl = QLabel(fmt_dt(h.get("date_affectation") or h.get("created_at",""))); dl.setStyleSheet("color:#AAA;font-size:8pt;border:none;")
            th.addWidget(tl); th.addStretch(); th.addWidget(dl)
            cl.addLayout(th)
            nl = QLabel(h.get("numero","")); nl.setFont(_F(13,True))
            nl.setStyleSheet(f"color:{fg};font-family:Consolas,monospace;border:none;")
            cl.addWidget(nl)
            if h.get("source"):
                sl = QLabel(f"Source : {h['source']}"); sl.setStyleSheet("color:#888;font-size:8pt;border:none;")
                cl.addWidget(sl)
            if h.get("notes"):
                nol = QLabel(h["notes"]); nol.setStyleSheet("color:#555;font-size:9pt;border:none;"); nol.setWordWrap(True)
                cl.addWidget(nol)
            self._traj_lay.addWidget(card)

    def _clear_layout_recursive(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item is None:
                continue
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            else:
                sub = item.layout()
                if sub is not None:
                    self._clear_layout_recursive(sub)

    def _load_calcul(self, dos, cap, inter, nb_chq, total, sc, verse=0.0, restant=None):
        self._clear_layout_recursive(self._calc_lay)

        if restant is None:
            restant = cap
        nb_restant = int(dos.get("nb_cheques_impaye") or nb_chq)
        remise_int = float(dos.get("total_remise_interets") or 0)
        remise_cap = float(dos.get("total_remise_principal") or 0)

        try:
            frais_chq = float(dao.get_param("frais_bancaires_defaut", 10.0) or 10.0)
        except Exception:
            frais_chq = 10.0

        j_presc = int(dos.get("jours_avant_prescription") or 0)
        nb_tr = int(dos.get("nb_traites") or 0)
        nb_civ = int(dos.get("nb_cheques_civils") or 0)
        nb_plaf = int(dos.get("nb_cheques_plafond_depasse") or 0)
        frais_protet_tot = float(dos.get("total_frais_protet") or 0)

        rows = [
            ("Capital total des effets",       fmt_money(cap),          "#1A1A2E"),
            ("Déjà encaissé (titres réglés)",   fmt_money(cap - restant), C_GREEN),
            ("Capital restant dû",              fmt_money(restant),       C_RED),
            (f"Intérêts légaux titre/titre ({dos.get('taux_interet',8)}%/an)",
             fmt_money(inter), C_AMBER),
            (f"Frais bancaires ({nb_restant} × {frais_chq:.3f} DT)", fmt_money(nb_restant*frais_chq), "#555"),
            ("Prescription min. restante (pénal / civil)", f"{j_presc} j", C_RED if j_presc <= 30 else "#555"),
        ]
        if frais_protet_tot > 0:
            rows.append(("Frais de protêt / huissier (art. 311 C.com)", fmt_money(frais_protet_tot), "#854F0B"))
        if nb_tr > 0:
            rows.append(("Traites / Lettres de change", f"{nb_tr} titre(s)", "#0F6E56"))
        if nb_civ > 0:
            rows.append(("Chèques ≤ 5 000 DT (civil — Loi 2024-41)", f"{nb_civ} chèque(s)", "#185FA5"))
        if nb_plaf > 0:
            rows.append(("⚠️ Chèques > 30 000 DT post-02/02/2025", f"{nb_plaf} chèque(s)", C_RED))
        if remise_int > 0:
            rows.append(("Remise intérêts accordée", f"- {fmt_money(remise_int)}", C_GREEN))
        if remise_cap > 0:
            rows.append(("Rabais capital accordé",   f"- {fmt_money(remise_cap)}", C_GREEN))
        for lbl,val,col in rows:
            r = QHBoxLayout()
            l = QLabel(lbl); l.setStyleSheet("color:#555;font-size:10pt;")
            v = QLabel(val); v.setFont(_F(12,True)); v.setStyleSheet(f"color:{col};")
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            r.addWidget(l); r.addStretch(); r.addWidget(v)
            self._calc_lay.addLayout(r)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine); sep.setStyleSheet("color:#EEE;")
        self._calc_lay.addWidget(sep)
        tr = QHBoxLayout()
        lt = QLabel("TOTAL DÛ"); lt.setFont(_F(13,True)); lt.setStyleSheet("color:#1A1A2E;")
        vt = QLabel(fmt_money(total)); vt.setFont(_F(16,True)); vt.setStyleSheet(f"color:{C_RED};")
        vt.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        tr.addWidget(lt); tr.addStretch(); tr.addWidget(vt)
        self._calc_lay.addLayout(tr)

        if verse > 0:
            tr2 = QHBoxLayout()
            lt2 = QLabel("Montant versé à ce jour"); lt2.setFont(_F(12,True)); lt2.setStyleSheet("color:#555;")
            vt2 = QLabel(fmt_money(verse)); vt2.setFont(_F(13,True)); vt2.setStyleSheet(f"color:{C_GREEN};")
            vt2.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            tr2.addWidget(lt2); tr2.addStretch(); tr2.addWidget(vt2)
            self._calc_lay.addLayout(tr2)

        self._calc_lay.addSpacing(10)
        if dos.get("statut") != "regle":
            btn_pay = PrimaryButton("💰 Enregistrer un paiement / Solder")
            btn_pay.setMinimumHeight(38)
            btn_pay.setStyleSheet(
                "QPushButton{background:#1D9E75;color:white;font-weight:bold;"
                "border-radius:8px;font-size:10pt;padding:8px 20px;}"
                "QPushButton:hover{background:#16805E;}"
            )
            btn_pay.clicked.connect(self._solder_dossier)
            self._calc_lay.addWidget(btn_pay)
            self._calc_lay.addSpacing(8)

        self._calc_lay.addWidget(SectionTitle("Décomposition score de priorité"))
        SCORE_COL = {
            # Financiers
            "Montant créance":C_GREEN, "Intérêts cumulés":C_AMBER,
            "Nb chèques (frais)":C_AMBER,
            # Temporels
            "Ancienneté":C_RED, "Risque prescription":C_RED,
            "Délai relance":C_BLUE,
            # Comportementaux
            "Incidents (refus…)":"#7F77DD", "Promesses rompues":"#9B59B6",
            "Accord rompu":C_RED,
            # Contextuels
            "Retard RDV planifié":"#E67E22", "Dossier peu relancé":"#E67E22",
            "Urgence statut":"#2C3E50",
        }
        for k,v in sc.breakdown.items():
            br = QHBoxLayout()
            color = SCORE_COL.get(k,"#888")
            lb = QLabel(k); lb.setStyleSheet("color:#555;font-size:9pt;")
            btrack = QFrame(); btrack.setFixedHeight(6); btrack.setFixedWidth(120)
            btrack.setStyleSheet("background:#EEE;border-radius:3px;")
            bfill = QFrame(btrack); bfill.setFixedHeight(6)
            bfill.setStyleSheet(f"background:{color};border-radius:3px;")
            bfill.setFixedWidth(max(int(120*v/15),2))
            vl = QLabel(f"+{v}"); vl.setStyleSheet(f"color:{color};font-size:9pt;font-weight:600;min-width:36px;")
            vl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            br.addWidget(lb,1); br.addWidget(btrack); br.addWidget(vl)
            self._calc_lay.addLayout(br)
        self._calc_lay.addStretch()

    # ── Actions ────────────────────────────────────────────────────────────
    def _edit_certificat(self, cheque_id: int | None = None):
        from PySide6.QtCore import QDate
        from PySide6.QtWidgets import QCheckBox, QDateEdit, QLineEdit
        if cheque_id is not None:
            chq = dao.get_cheque(cheque_id)
            if not chq:
                return
            init_ok = bool(chq.get("certificat_paiement"))
            raw_dt = str(chq.get("certificat_paiement_date") or "")[:10]
            init_ref = chq.get("certificat_paiement_ref") or ""
            title = f"Certificat de paiement — Chèque N° {chq.get('numero_cheque','')}"
            chk_lbl = "Certificat de paiement délivré pour ce chèque"
        else:
            dos = dao.get_dossier(self._did)
            if not dos:
                return
            chqs = dao.list_cheques(self._did)
            init_ok = bool(chqs) and all(c.get("certificat_paiement") for c in chqs)
            raw_dt = next((str(c.get("certificat_paiement_date") or "")[:10] for c in chqs if c.get("certificat_paiement")), "")
            init_ref = next((c.get("certificat_paiement_ref") or "" for c in chqs if c.get("certificat_paiement")), "")
            title = "Certificat de paiement — Tous les chèques du dossier"
            chk_lbl = "Marquer tous les chèques du dossier comme ayant un certificat"

        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.setMinimumWidth(420)
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        form.setSpacing(10)

        chk_cert = QCheckBox(chk_lbl)
        chk_cert.setChecked(init_ok)

        dt_cert = QDateEdit()
        dt_cert.setCalendarPopup(True)
        dt_cert.setDisplayFormat("dd/MM/yyyy")
        qd = QDate.fromString(raw_dt, "yyyy-MM-dd")
        dt_cert.setDate(qd if qd.isValid() else QDate.currentDate())
        dt_cert.setEnabled(chk_cert.isChecked())

        ed_ref = QLineEdit(init_ref)
        ed_ref.setPlaceholderText("Ex: ATT-2026-0042")
        ed_ref.setEnabled(chk_cert.isChecked())

        chk_cert.toggled.connect(dt_cert.setEnabled)
        chk_cert.toggled.connect(ed_ref.setEnabled)

        form.addRow("", chk_cert)
        form.addRow("Date délivrance :", dt_cert)
        form.addRow("Réf. certificat :", ed_ref)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = SecondaryButton("Annuler")
        btn_save = PrimaryButton("Enregistrer")
        btn_cancel.clicked.connect(dlg.reject)
        btn_save.clicked.connect(dlg.accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_save)
        lay.addLayout(btns)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            if cheque_id is not None:
                dao.set_certificat_paiement_cheque(
                    cheque_id=cheque_id,
                    existe=chk_cert.isChecked(),
                    date_cert=dt_cert.date().toString("yyyy-MM-dd"),
                    ref_cert=ed_ref.text().strip(),
                )
            else:
                dao.set_certificat_paiement(
                    dossier_id=self._did,
                    existe=chk_cert.isChecked(),
                    date_cert=dt_cert.date().toString("yyyy-MM-dd"),
                    ref_cert=ed_ref.text().strip(),
                )
            self._load()
            self._refresh_parent()

    def _open_attestation_dossier(self):
        from ui.dialogs.attestation_dialog import AttestationDialog
        dlg = AttestationDialog(dossier_id=self._did, parent=self)
        dlg.exec()
        self._load()
        self._refresh_parent()

    def _edit_debiteur(self):
        from ui.tabs.debiteurs_tab import DebiteurDialog
        dos = dao.get_dossier(self._did)
        if not dos or not dos.get("debiteur_id"):
            return
        deb = dao.get_debiteur(dos["debiteur_id"])
        if not deb:
            return
        dlg = DebiteurDialog(deb, self)
        if dlg.exec():
            dao.update_debiteur(deb["id"], dlg.get_data())
            self._load()
            self._refresh_parent()

    def _add_action(self):
        dos = dao.get_dossier(self._did)
        rs  = dos.get("raison_sociale","") if dos else ""
        dlg = ActionDialog(self._did, rs, self)
        if dlg.exec(): self._load_actions()

    def _add_cheque(self):
        from ui.dialogs.cheque_dialog import ChequeDialog
        dlg = ChequeDialog(self._did, parent=self)
        if dlg.exec(): self._load()

    def _chq_context_menu(self, pos):
        """Menu contextuel sur la table des chèques (clic droit)."""
        from PySide6.QtWidgets import QMenu
        idx = self._tbl_chq.indexAt(pos)
        if not idx.isValid():
            return
        row = idx.row()
        # Récupérer ID via UserRole sur colonne 1
        item = self._tbl_chq.item(row, 1)
        if not item:
            return
        cheque_id = item.data(Qt.ItemDataRole.UserRole)
        if cheque_id is None and row < len(self._cheque_ids):
            cheque_id = self._cheque_ids[row]
        if cheque_id is None:
            return

        # Lire le statut et le type du titre
        rows = dao.query(
            "SELECT statut_cheque, arp_recue, numero_cheque, is_src, emplacement_physique, COALESCE(type_effet,'cheque') AS type_effet "
            "FROM cheques WHERE id=?",
            (cheque_id,),
        )
        if not rows:
            return
        chq = rows[0]
        statut     = chq.get("statut_cheque", "impaye")
        has_arp    = bool(chq.get("arp_recue"))
        num        = chq.get("numero_cheque", f"#{cheque_id}")
        is_src     = bool(chq.get("is_src", 0))
        is_traite  = (chq.get("type_effet") or "cheque").strip().lower() == "traite"

        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:white;border:1px solid #DDD;border-radius:8px;padding:4px;}"
            "QMenu::item{padding:7px 20px;font-size:9pt;color:#222;border-radius:5px;}"
            "QMenu::item:selected{background:#EBF5FB;color:#1A5276;}"
        )

        if statut != "regle":
            if is_traite:
                act_prot = menu.addAction("⚖️  Protêt & Injonction de payer (traite)…")
                act_prot.triggered.connect(lambda: self._open_protet_injonction(cheque_id))
                act_mdm = menu.addAction("📄  Mise en demeure traite (PDF)…")
                act_mdm.triggered.connect(self._export_mdm_traite)
            else:
                if not has_arp:
                    act_arp = menu.addAction("🏦  Enregistrer une ARP")
                    act_arp.triggered.connect(lambda: self._open_arp(cheque_id))
                else:
                    act_enc = menu.addAction("✅  Encaisser le chèque (ARP déjà reçue)")
                    act_enc.triggered.connect(lambda: self._open_arp(cheque_id))
                    act_arp2 = menu.addAction("🔄  Modifier / Corriger l'ARP")
                    act_arp2.triggered.connect(lambda: self._open_arp(cheque_id))
            menu.addSeparator()

        if statut in ("regle", "partiellement"):
            act_unpay = menu.addAction(
                f"↩️  Annuler le règlement de la traite N° {num}"
                if is_traite else f"↩️  Annuler le règlement du chèque N° {num}"
            )
            act_unpay.triggered.connect(lambda: self._annuler_reglement_cheque(cheque_id, num))
            menu.addSeparator()

        act_edit = menu.addAction("✏️  Modifier la traite" if is_traite else "✏️  Modifier le chèque")
        act_edit.triggered.connect(lambda: self._edit_cheque(cheque_id))

        act_att = menu.addAction("📜  Attestation de paiement (FR / AR)")
        act_att.triggered.connect(lambda: self._open_attestation_cheque(cheque_id))

        act_cert = menu.addAction("✅  Certificat de paiement (cette traite)…" if is_traite else "✅  Certificat de paiement (ce chèque)…")
        act_cert.triggered.connect(lambda: self._edit_certificat(cheque_id))

        if not is_traite:
            sig_active = dao.get_sortie_signature_active(cheque_id)
            if sig_active or chq.get("emplacement_physique") == dao.EMPL_SORTIE_SIGNATURE:
                act_sig = menu.addAction("↩️  Enregistrer retour (signature certificat)…")
                act_sig.triggered.connect(lambda: self._retour_signature_cheque(cheque_id))
            else:
                act_sig = menu.addAction("✍️  Sortir pour signature certificat…")
                act_sig.triggered.connect(lambda: self._sortir_signature_cheque(cheque_id))

        act_del = menu.addAction(f"🗑  Supprimer la traite N° {num}" if is_traite else f"🗑  Supprimer le chèque N° {num}")
        act_del.triggered.connect(lambda: self._delete_cheque(cheque_id))

        menu.addSeparator()
        
        loc_menu = menu.addMenu("📍  Changer l'emplacement")
        for l_obj in dao.list_emplacements(actifs_uniquement=True):
            loc = l_obj["nom"]
            act = loc_menu.addAction(loc)
            act.triggered.connect(lambda checked=False, l=loc: self._change_location(cheque_id, l))

        soc_menu = menu.addMenu("🏢  Société du certificat")
        act_soc_none = soc_menu.addAction("— Non précisée —")
        act_soc_none.triggered.connect(lambda checked=False: self._set_cheque_societe(cheque_id, None))
        for s_obj in dao.list_societes(actifs_uniquement=True):
            sid = s_obj["id"]
            lbl = f"⭐ {s_obj['nom']}" if s_obj.get("est_defaut") else s_obj["nom"]
            act_s = soc_menu.addAction(lbl)
            act_s.triggered.connect(lambda checked=False, _sid=sid: self._set_cheque_societe(cheque_id, _sid))

        menu.addSeparator()
        if is_src:
            act_irr = menu.addAction("💀  Retourner irrécouvrable")
            act_irr.triggered.connect(lambda: self._mark_irr_from_detail(cheque_id))
        else:
            if statut not in ("regle", "irrecouvrables"):
                act_src = menu.addAction("📤  Envoyer à la SRC")
                act_src.triggered.connect(lambda: self._send_to_src(cheque_id))

        menu.exec(self._tbl_chq.viewport().mapToGlobal(pos))

    def _refresh_parent(self):
        refresh_fn = getattr(self.parent(), "refresh", None)
        if callable(refresh_fn):
            try:
                refresh_fn()
            except Exception:
                pass

    def _on_chq_double_click(self, row: int, _col: int = 0):
        item = self._tbl_chq.item(row, 1)
        cheque_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if cheque_id is None and 0 <= row < len(self._cheque_ids):
            cheque_id = self._cheque_ids[row]
        if cheque_id is None:
            return
        self._edit_cheque(int(cheque_id))

    def _edit_cheque(self, cheque_id: int):
        from ui.dialogs.cheque_dialog import ChequeDialog
        rows = dao.query("SELECT * FROM cheques WHERE id=?", (cheque_id,))
        if not rows: return
        dlg = ChequeDialog(self._did, rows[0], self)
        if dlg.exec():
            self._load()
            self._refresh_parent()

    def _open_arp(self, cheque_id: int):
        from ui.dialogs.arp_dialog import ArpDialog
        dlg = ArpDialog(cheque_id, self)
        if dlg.exec():
            self._load()
            self._refresh_parent()

    def _open_protet_injonction(self, cheque_id: int):
        """Dialogue dédié au protêt (huissier-notaire) et au suivi d'injonction de payer d'une traite."""
        from PySide6.QtCore import QDate
        from PySide6.QtWidgets import QCheckBox, QDateEdit, QDoubleSpinBox, QLineEdit, QTextEdit

        chq = dao.get_cheque(cheque_id)
        if not chq:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"⚖️ Protêt & Injonction de payer — Traite N° {chq.get('numero_cheque', '')}")
        dlg.setMinimumWidth(480)
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        form.setSpacing(10)

        chk_prot = QCheckBox("Protêt faute de paiement dressé (art. 308 C.com)")
        chk_prot.setChecked(bool(chq.get("protet_recu")))
        dt_prot = QDateEdit()
        dt_prot.setCalendarPopup(True)
        dt_prot.setDisplayFormat("dd/MM/yyyy")
        qpd = QDate.fromString(str(chq.get("protet_date") or "")[:10], "yyyy-MM-dd")
        dt_prot.setDate(qpd if qpd.isValid() else QDate.currentDate())
        dt_prot.setEnabled(chk_prot.isChecked())
        ed_huiss = QLineEdit(str(chq.get("huissier_nom") or ""))
        ed_huiss.setPlaceholderText("Nom de l'huissier-notaire")
        ed_huiss.setEnabled(chk_prot.isChecked())
        chk_prot.toggled.connect(dt_prot.setEnabled)
        chk_prot.toggled.connect(ed_huiss.setEnabled)

        sp_frais = QDoubleSpinBox()
        sp_frais.setRange(0, 99999)
        sp_frais.setDecimals(3)
        sp_frais.setSuffix(" DT")
        sp_frais.setValue(float(chq.get("frais_protet") or 0))

        cmb_inj = QComboBox()
        for code, lbl in dao.INJONCTION_STATUTS:
            cmb_inj.addItem(lbl, code)
        cur_inj = str(chq.get("injonction_statut") or "")
        idx_i = cmb_inj.findData(cur_inj)
        if idx_i >= 0:
            cmb_inj.setCurrentIndex(idx_i)

        dt_inj = QDateEdit()
        dt_inj.setCalendarPopup(True)
        dt_inj.setDisplayFormat("dd/MM/yyyy")
        qid = QDate.fromString(str(chq.get("injonction_date") or "")[:10], "yyyy-MM-dd")
        dt_inj.setDate(qid if qid.isValid() else QDate.currentDate())
        dt_inj.setEnabled(bool(cur_inj))

        ed_ref = QLineEdit(str(chq.get("injonction_ref") or ""))
        ed_ref.setPlaceholderText("N° affaire / ordonnance (art. 59 CPCC)")
        ed_ref.setEnabled(bool(cur_inj))
        cmb_inj.currentIndexChanged.connect(
            lambda _i=0: (
                dt_inj.setEnabled(bool(cmb_inj.currentData())),
                ed_ref.setEnabled(bool(cmb_inj.currentData())),
            )
        )

        ed_notes = QTextEdit()
        ed_notes.setPlaceholderText("Remarques sur la procédure (signification, tribunal, avaliseur…)")
        ed_notes.setFixedHeight(64)

        form.addRow("", chk_prot)
        form.addRow("Date du protêt :", dt_prot)
        form.addRow("Huissier-notaire :", ed_huiss)
        form.addRow("Frais protêt / huissier :", sp_frais)
        form.addRow("Étape injonction :", cmb_inj)
        form.addRow("Date étape :", dt_inj)
        form.addRow("N° affaire / ordonnance :", ed_ref)
        form.addRow("Notes :", ed_notes)
        lay.addLayout(form)

        brow = QHBoxLayout()
        brow.addStretch()
        b_cancel = SecondaryButton("Annuler")
        b_cancel.clicked.connect(dlg.reject)
        b_save = PrimaryButton("Enregistrer")
        brow.addWidget(b_cancel)
        brow.addWidget(b_save)
        lay.addLayout(brow)

        def _save():
            try:
                dao.enregistrer_protet_injonction(
                    cheque_id=cheque_id,
                    protet_recu=chk_prot.isChecked(),
                    protet_date=dt_prot.date().toString("yyyy-MM-dd") if chk_prot.isChecked() else "",
                    huissier_nom=ed_huiss.text().strip() if chk_prot.isChecked() else "",
                    frais_protet=sp_frais.value(),
                    injonction_statut=str(cmb_inj.currentData() or ""),
                    injonction_ref=ed_ref.text().strip(),
                    injonction_date=dt_inj.date().toString("yyyy-MM-dd") if cmb_inj.currentData() else "",
                    notes=ed_notes.toPlainText().strip(),
                )
                dlg.accept()
            except Exception as e:
                QMessageBox.critical(dlg, "Erreur", str(e))

        b_save.clicked.connect(_save)
        if dlg.exec():
            self._load()
            self._refresh_parent()

    def _export_mdm_traite(self):
        from PySide6.QtWidgets import QFileDialog
        from reports.pdf_generator import mise_en_demeure_traite
        dos = dao.get_dossier(self._did)
        num = dos.get("numero_dossier", f"dossier_{self._did}") if dos else f"dossier_{self._did}"
        path, _ = QFileDialog.getSaveFileName(
            self, "Enregistrer la mise en demeure traite (PDF)",
            f"MiseEnDemeure_Traite_{num}.pdf", "Fichiers PDF (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            mise_en_demeure_traite(self._did, path)
            QMessageBox.information(self, "PDF généré", f"✅ Mise en demeure enregistrée :\n{path}")
        except Exception as e:
            QMessageBox.critical(self, "Erreur PDF", f"Impossible de générer le PDF :\n{e}")

    def _open_attestation_cheque(self, cheque_id: int):
        from ui.dialogs.attestation_dialog import AttestationDialog
        dlg = AttestationDialog(cheque_id=cheque_id, dossier_id=self._did, parent=self)
        dlg.exec()
        self._load()
        self._refresh_parent()

    def _open_attestation_paiement(self, pay_id: int):
        from ui.dialogs.attestation_dialog import AttestationDialog
        dlg = AttestationDialog(paiement_id=pay_id, dossier_id=self._did, parent=self)
        dlg.exec()
        self._load()
        self._refresh_parent()

    def _delete_cheque(self, cheque_id: int):
        ret = QMessageBox.question(
            self, "Supprimer",
            "Supprimer ce chèque définitivement ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if ret == QMessageBox.StandardButton.Yes:
            dao.delete_cheque(cheque_id)
            self._load()

    def _solder_dossier(self):
        from ui.dialogs.solder_dialog import SolderDialog
        dlg = SolderDialog(self._did, self)
        if dlg.exec():
            self._load()
            self._refresh_parent()

    def _send_to_src(self, cheque_id: int):
        from ui.dialogs.src_dialog import SrcSendDialog
        dlg = SrcSendDialog([cheque_id], self)
        if dlg.exec():
            self._load()
            self._refresh_parent()

    def _mark_irr_from_detail(self, cheque_id: int):
        confirm = QMessageBox.question(
            self, "Confirmation",
            "Confirmer que ce chèque est IRRECOUVRABLE ?\n\nIl sera déplacé vers 'box-irr' et son statut passera à 'Irrécouvrable'.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                dao.marquer_retour_src([cheque_id], irrecouvrable=True)
                self._load()
                self._refresh_parent()
            except Exception as e:
                QMessageBox.critical(self, "Erreur", str(e))


    def _create_echeancier(self):
        from ui.dialogs.echeancier_dialog import EcheancierDialog
        dlg = EcheancierDialog(self._did, self)
        if dlg.exec():
            self._load()
            self._refresh_parent()

    def _change_location(self, cheque_id: int, location: str):
        dao.changer_emplacement_physique(cheque_id, location)
        self._load()

    def _set_cheque_societe(self, cheque_id: int, societe_id: int | None):
        dao.update_cheque(cheque_id, {"societe_id": societe_id})
        self._load()
        self._refresh_parent()

    def _print_quittance_a_posteriori(self, pay_id: int):
        doc = None
        try:
            from reports.pdf_generator import quittance_paiement
            from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtGui import QPainter
            from PySide6.QtCore import QSize
            import tempfile
            import os

            # 1. Générer la quittance dans un fichier PDF temporaire
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp_path = tmp.name

            try:
                quittance_paiement(pay_id, tmp_path)

                # 2. Configurer l'aperçu avant impression
                printer = QPrinter()
                dialog = QPrintPreviewDialog(printer, self)
                dialog.setWindowTitle("Aperçu de la quittance de paiement")
                dialog.resize(950, 750)
                
                doc = QPdfDocument()
                doc.load(tmp_path)

                def paint_doc(printer_to_paint):
                    painter = QPainter(printer_to_paint)
                    rect = painter.viewport()
                    
                    for page_idx in range(doc.pageCount()):
                        size_f = doc.pagePointSize(page_idx)
                        if size_f.width() <= 0 or size_f.height() <= 0:
                            continue
                            
                        # Calculer la taille de rendu optimale en conservant l'aspect ratio
                        aspect_ratio = size_f.width() / size_f.height()
                        target_width = rect.width()
                        target_height = rect.height()
                        
                        if target_width / target_height > aspect_ratio:
                            render_height = target_height
                            render_width = int(render_height * aspect_ratio)
                        else:
                            render_width = target_width
                            render_height = int(render_width / aspect_ratio)
                            
                        render_size = QSize(render_width, render_height)
                        page_image = doc.render(page_idx, render_size)
                        
                        # Centrer l'image sur le papier
                        x = (target_width - render_width) // 2
                        y = (target_height - render_height) // 2
                        
                        painter.drawImage(x, y, page_image)
                        
                        # Passer à la page suivante si nécessaire
                        if page_idx < doc.pageCount() - 1:
                            printer_to_paint.newPage()
                            
                    painter.end()

                dialog.paintRequested.connect(paint_doc)
                dialog.exec()
            finally:
                if doc is not None:
                    doc.close()
                # 5. Supprimer le fichier temporaire
                if os.path.exists(tmp_path):
                    try:
                        os.unlink(tmp_path)
                    except Exception:
                        pass
        except Exception as e:
            QMessageBox.critical(self, "Erreur Impression", f"Impossible de générer ou d'imprimer la quittance :\n{e}")

    def _load_workflow_bar(self):
        try:
            rec = dao.get_workflow_recommendation(self._did)
        except Exception:
            self._wf_bar.setVisible(False)
            return
        self._wf_rec = rec
        self._wf_bar.setVisible(True)
        cur_idx = int(rec.get("stage_index", 0))
        pills = []
        for idx, (code, label) in enumerate(dao.WORKFLOW_STEPS):
            if idx < cur_idx:
                pills.append(
                    f"<a href='{code}' style='color:#0F6E56;text-decoration:none;'>✓ {label}</a>"
                )
            elif idx == cur_idx:
                pills.append(
                    f"<span style='background:#0F6E56;color:white;padding:1px 6px;border-radius:4px;font-weight:700;'>{label}</span>"
                )
            else:
                pills.append(
                    f"<a href='{code}' style='color:#666;text-decoration:none;'>{label}</a>"
                )
        self._wf_steps_lbl.setText(" &rarr; ".join(pills))

        icon = "🚨" if rec.get("is_urgent") else "💡"
        self._wf_rec_lbl.setText(f"{icon} <b>{rec.get('title', '')}</b> — {rec.get('reason', '')}")
        btn_lbl = rec.get("button_label") or ""
        self._btn_wf_next.setVisible(bool(btn_lbl))
        if btn_lbl:
            self._btn_wf_next.setText(btn_lbl)

    def _on_workflow_step_clicked(self, code: str):
        """Permet de sauter directement vers n'importe quelle étape de la barre de workflow."""
        if code == "regle":
            self._solder_dossier()
            return

        if code == "amiable_src":
            from PySide6.QtWidgets import QMenu
            from PySide6.QtGui import QCursor
            menu = QMenu(self)
            menu.addAction("🤝  Passer en Accord amiable", lambda: self._jump_workflow_statut("amiable", "Accord amiable"))
            menu.addAction("💼  Passer en Recouvrement (SRC)", lambda: self._jump_workflow_statut("recouvrement", "Passage SRC"))
            menu.exec(QCursor.pos())
            return

        step_meta = {
            "impaye":     ("impaye",     "Retour impayé"),
            "relance1":   ("relance1",   "Appel téléphonique"),
            "mdm":        ("mdm",        "Mise en demeure (MDM)"),
            "judiciaire": ("judiciaire", "Jugement / Injonction"),
        }
        if code in step_meta:
            st, act = step_meta[code]
            self._jump_workflow_statut(st, act)

    def _jump_workflow_statut(self, target_statut: str, action_type: str):
        dos = dao.get_dossier(self._did)
        if not dos or dos.get("statut") == target_statut:
            return
        rep = QMessageBox.question(
            self, "Changer d'étape du workflow",
            f"Passer directement le dossier de « {dos.get('statut')} » à « {target_statut} » ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if rep != QMessageBox.StandardButton.Yes:
            return
        dao.advance_workflow_step(
            self._did,
            next_statut=target_statut,
            action_type=action_type,
            notes=f"Saut d'étape manuel → {target_statut}",
            next_days=7,
        )
        self._load()
        self._refresh_parent()

    def _execute_workflow_step(self):
        rec = self._wf_rec or {}
        code = rec.get("action_code") or ""
        if not code:
            return
        # 1. Ouvrir le courrier / outil associé à l'étape recommandée
        if code == "papillon":
            self._export_courrier_papillon()
        elif code == "whatsapp":
            self._open_relance_whatsapp_menu()
        elif code == "mdm_traite":
            self._export_mdm_traite()
        elif code in ("mdm_cheque", "protocole", "huissier", "avocat", "banque_cnp", "banque_arp"):
            self._preview_courrier(code, rec.get("title") or "Courrier")

        # 2. Proposer d'enregistrer l'avancement du workflow
        next_st = rec.get("next_statut") or ""
        act_type = rec.get("action_type") or ""
        if next_st or act_type:
            rep = QMessageBox.question(
                self, "Valider l'étape du workflow",
                f"Enregistrer cette étape dans le dossier ?\n\n"
                f"• Nouveau statut : {next_st or 'inchangé'}\n"
                f"• Action journalisée : {act_type or '—'}\n"
                f"• Prochaine relance planifiée dans {rec.get('next_days', 7)} jour(s)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if rep == QMessageBox.StandardButton.Yes:
                dao.advance_workflow_step(
                    self._did,
                    next_statut=next_st,
                    action_type=act_type,
                    notes=rec.get("title") or "",
                    next_days=int(rec.get("next_days") or 7),
                )
                self._load()
                self._refresh_parent()

    def _open_courriers_menu(self):
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        m_deb = menu.addMenu("👤  Débiteur")
        m_deb.addAction("⚠️  Mise en demeure — Chèque impayé (CNP)", lambda: self._preview_courrier("mdm_cheque", "Mise en demeure Chèque"))
        act_pap = m_deb.addAction("📎  Avis de régularisation — Papillon de rejet")
        act_pap.setEnabled(bool(getattr(self, "_has_papillon", False)))
        act_pap.triggered.connect(self._export_courrier_papillon)
        m_deb.addAction("🤝  Protocole d'accord amiable / Échéancier", lambda: self._preview_courrier("protocole", "Protocole d'accord amiable"))

        m_huis = menu.addMenu("⚖️  Huissier notaire")
        m_huis.addAction("📜  Réquisition : Signification / Sommation / Protêt", lambda: self._preview_courrier("huissier", "Réquisition Huissier Notaire"))

        m_avo = menu.addMenu("👨‍⚖️  Avocat")
        m_avo.addAction("📁  Transmission dossier & Bordereau de pièces", lambda: self._preview_courrier("avocat", "Transmission Avocat"))

        m_bq = menu.addMenu("🏦  Banque")
        m_bq.addAction("📄  Demande de délivrance CNP (ANR) — Préavis BCT", lambda: self._preview_courrier("banque_cnp", "Demande CNP Banque"))
        m_bq.addAction("🏦  Suivi ARP / Encaissement / Restitution", lambda: self._preview_courrier("banque_arp", "Courrier Banque ARP"))

        menu.exec(self._btn_courriers.mapToGlobal(self._btn_courriers.rect().bottomLeft()))

    def _preview_courrier(self, kind: str, label: str):
        from reports import courriers_generator as cg
        from reports.attestation_generator import print_preview_attestation
        builders = {
            "mdm_cheque": cg.build_mdm_cheque_html,
            "protocole":  cg.build_protocole_amiable_html,
            "huissier":   cg.build_demande_huissier_html,
            "avocat":     cg.build_transmission_avocat_html,
            "banque_cnp": cg.build_demande_banque_cnp_html,
            "banque_arp": cg.build_demande_banque_arp_html,
        }
        fn = builders.get(kind)
        if not fn:
            return
        dos = dao.get_dossier(self._did)
        num = (dos.get("numero_dossier") if dos else str(self._did)) or str(self._did)
        try:
            html = fn(self._did)
            print_preview_attestation(self, html, title=f"Aperçu — {label} ({num})")
        except Exception as e:
            QMessageBox.information(self, label, str(e))

    def _export_courrier_papillon(self):
        pap_chqs = [
            c for c in dao.list_cheques(self._did)
            if c.get("statut_cheque") not in ("regle", "irrecouvrables")
            and (c.get("type_effet") or "cheque").strip().lower() == "cheque"
            and dao.classify_motif_rejet(c.get("motif_refus"))["doc_type"] == "papillon"
        ]
        if not pap_chqs:
            QMessageBox.information(
                self, "Courrier Papillon",
                "Ce dossier ne contient aucun chèque impayé avec un motif « Papillon de rejet » (vice de forme)."
            )
            return
        dos = dao.get_dossier(self._did)
        num = (dos.get("numero_dossier") if dos else str(self._did)) or str(self._did)
        try:
            from reports.pdf_generator import build_courrier_papillon_html
            from reports.attestation_generator import print_preview_attestation
            html = build_courrier_papillon_html(self._did)
            print_preview_attestation(
                self, html, title=f"Aperçu — Avis de régularisation Papillon ({num})"
            )
        except Exception as e:
            QMessageBox.critical(self, "Erreur Aperçu", str(e))

    def _open_relance_whatsapp_menu(self):
        from PySide6.QtWidgets import QMenu, QApplication
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        from urllib.parse import quote

        def _send(lang: str, mode: str):
            try:
                phone, msg = dao.build_relance_message(self._did, lang=lang)
            except Exception as e:
                QMessageBox.warning(self, "Relance", str(e))
                return
            if mode == "copy":
                cb = QApplication.clipboard()
                if cb is not None:
                    cb.setText(msg)
                QMessageBox.information(
                    self, "Message copié",
                    f"✅ Message ({lang.upper()}) copié dans le presse-papiers :\n\n{msg}"
                )
            else:
                if not phone:
                    QMessageBox.warning(self, "Téléphone manquant", "Aucun numéro de téléphone enregistré pour ce débiteur.")
                    return
                url = f"https://wa.me/{phone}?text={quote(msg)}"
                QDesktopServices.openUrl(QUrl(url))

        menu = QMenu(self)
        menu.addAction("💬 Ouvrir WhatsApp (Français)", lambda: _send("fr", "wa"))
        menu.addAction("💬 Ouvrir WhatsApp (العربية)", lambda: _send("ar", "wa"))
        menu.addSeparator()
        menu.addAction("📋 Copier SMS / Message (Français)", lambda: _send("fr", "copy"))
        menu.addAction("📋 Copier SMS / Message (العربية)", lambda: _send("ar", "copy"))
        menu.exec(self._btn_wa.mapToGlobal(self._btn_wa.rect().bottomLeft()))

    def _sortir_signature_cheque(self, cheque_id: int):
        if open_sortie_signature_dialog(self, cheque_id):
            self._load()
            self._refresh_parent()

    def _retour_signature_cheque(self, cheque_id: int):
        if open_retour_signature_dialog(self, cheque_id):
            self._load()
            self._refresh_parent()

    def _annuler_reglement_cheque(self, cheque_id: int, num: str):
        ret = QMessageBox.question(
            self, "Annuler le règlement",
            f"Remettre le titre N° {num} en statut impayé ?\n"
            "Le paiement associé sera automatiquement ajusté (ou supprimé s'il ne concernait que ce titre).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ret != QMessageBox.StandardButton.Yes:
            return
        try:
            dao.annuler_reglement_cheque(cheque_id)
            QMessageBox.information(self, "Succès", f"Le règlement du titre N° {num} a été annulé.")
            self._load()
            self._refresh_parent()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'annuler le règlement :\n{e}")

    def _delete_paiement(self, pay_id: int, action_id: int):
        confirm = QMessageBox.question(
            self, "Confirmer la suppression",
            "Êtes-vous sûr de vouloir supprimer ce règlement ?\nCette opération annulera le remboursement sur les chèques et l'échéancier associés.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                dao.supprimer_paiement(pay_id, action_id)
                QMessageBox.information(self, "Succès", "Le règlement a été supprimé avec succès.")
                self._load()
                self._refresh_parent()
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Impossible de supprimer le règlement :\n{e}")

    def _prev_dossier(self):
        if self._curr_idx > 0:
            self._curr_idx -= 1
            self._did = self._dids[self._curr_idx]
            self._load()
            self._update_nav_buttons()
            if self.parent():
                try:
                    parent = self.parent()
                    if hasattr(parent, "_table"):
                        for r in range(parent._table.rowCount()):
                            item = parent._table.item(r, 0)
                            if item:
                                rdata = item.data(Qt.ItemDataRole.UserRole)
                                if rdata and rdata.get("id") == self._did:
                                    parent._table.selectRow(r)
                                    break
                except Exception:
                    pass

    def _next_dossier(self):
        if self._curr_idx < len(self._dids) - 1:
            self._curr_idx += 1
            self._did = self._dids[self._curr_idx]
            self._load()
            self._update_nav_buttons()
            if self.parent():
                try:
                    parent = self.parent()
                    if hasattr(parent, "_table"):
                        for r in range(parent._table.rowCount()):
                            item = parent._table.item(r, 0)
                            if item:
                                rdata = item.data(Qt.ItemDataRole.UserRole)
                                if rdata and rdata.get("id") == self._did:
                                    parent._table.selectRow(r)
                                    break
                except Exception:
                    pass

    def _on_nav_scope_changed(self):
        mode = self._cmb_nav_scope.currentData()
        self._nav_mode = str(mode or "box")
        if self._nav_mode == "list" and self._list_dids:
            self._dids = list(self._list_dids)
        else:
            self._box_dids = self._load_box_sibling_ids(self._did)
            self._dids = list(self._box_dids) if self._box_dids else [self._did]
        try:
            self._curr_idx = self._dids.index(self._did)
        except ValueError:
            self._dids.insert(0, self._did)
            self._curr_idx = 0
        self._update_nav_buttons()

    def _update_nav_buttons(self):
        if len(self._dids) <= 1:
            self._btn_prev_dossier.setVisible(False)
            self._btn_next_dossier.setVisible(False)
            self._lbl_nav_info.setVisible(False)
        else:
            self._btn_prev_dossier.setVisible(True)
            self._btn_next_dossier.setVisible(True)
            self._lbl_nav_info.setVisible(True)
            self._btn_prev_dossier.setEnabled(self._curr_idx > 0)
            self._btn_next_dossier.setEnabled(self._curr_idx < len(self._dids) - 1)
            self._lbl_nav_info.setText(f"Dossier {self._curr_idx + 1} / {len(self._dids)}")



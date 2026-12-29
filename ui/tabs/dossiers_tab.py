"""
ui/tabs/dossiers_tab.py — Liste dossiers + détail chèques (modèle 1 dossier N chèques)
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QFrame, QMessageBox, QMenu, QAbstractItemView, QSplitter,
    QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QBrush, QColor

import core.dao as dao
from ui.font_helper import sans as _F
from ui.widgets import (
    StyledTable, SearchBar, PrimaryButton, SecondaryButton, DangerButton,
    CardWithTitle, SectionTitle, fmt_dt, fmt_money, STATUT_COLORS,
    C_RED, C_AMBER, C_GREEN, C_BLUE
)
from ui.dialogs.dossier_dialog  import DossierDialog
from ui.dialogs.action_dialog   import ActionDialog
from ui.dialogs.detail_dialog   import DetailDialog

STATUTS = [
    ("tous","Tous"), ("impaye","Impayé"), ("relance1","1ère relance"),
    ("mdm","Mise en demeure"), ("recouvrement","Recouvrement SRC"),
    ("judiciaire","Judiciaire"), ("amiable","Accord amiable"),
    ("regle","Réglé"), ("irrecouvrables","Irrécouvrables"),
]

COLS_LABELS = ["N° Dossier","Débiteur","Société(s)","Nb Chèques","Total DT",
               "1er chèque","Ancienneté","Intérêts","Statut","Certificat","Score","Boîte"]
COLS_KEYS   = ["numero_dossier","raison_sociale","societes_cheques","nb_cheques","montant_total_fmt",
               "date_premier_cheque_fmt","anciennete_jours_fmt","interets_courus_fmt",
               "statut","certificat_fmt","priorite_score","boite_code"]

CMB_STYLE = """
    QComboBox{border:1px solid #DDD;border-radius:6px;
              padding:0 10px;font-size:10pt;background:white;}
    QComboBox:focus{border-color:#0F6E56;}
    QComboBox::drop-down{border:none;}
"""


class DossiersTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")
        self._offset = 0
        self._page   = 100

        root = QVBoxLayout(self)
        root.setContentsMargins(24,20,24,12)
        root.setSpacing(12)

        # ── Titre ──────────────────────────────────────────────────────────
        tr = QHBoxLayout()
        t  = QLabel("Dossiers chèques impayés")
        t.setFont(_F(18, True))
        t.setStyleSheet("color:#1A1A2E;")
        tr.addWidget(t); tr.addStretch()
        self._btn_new      = PrimaryButton("+ Nouveau dossier")
        self._btn_detail   = SecondaryButton("Voir détail")
        self._btn_action   = SecondaryButton("+ Action")
        self._btn_batch    = SecondaryButton("🛠 Actions Groupées")
        self._btn_batch.setVisible(False)
        self._btn_bordereau= SecondaryButton("📄 Bordereaux")
        self._btn_export   = SecondaryButton("📤 Exporter")
        self._btn_delete   = DangerButton("Supprimer")
        for b in [self._btn_batch,self._btn_detail,self._btn_action,
                  self._btn_bordereau,self._btn_export,self._btn_delete,self._btn_new]:
            tr.addWidget(b)
        root.addLayout(tr)

        # ── Filtres ────────────────────────────────────────────────────────
        fr = QHBoxLayout(); fr.setSpacing(10)
        self._search = SearchBar("Rechercher débiteur, N° dossier, N° chèque…")
        self._search.search_changed.connect(self._on_search)
        fr.addWidget(self._search, 1)

        self._cmb_stat = QComboBox()
        self._cmb_stat.setFixedHeight(34); self._cmb_stat.setMinimumWidth(160)
        self._cmb_stat.setStyleSheet(CMB_STYLE)
        for val,lbl in STATUTS: self._cmb_stat.addItem(lbl, val)
        self._cmb_stat.currentIndexChanged.connect(self._on_filter)
        fr.addWidget(QLabel("Statut:")); fr.addWidget(self._cmb_stat)

        self._cmb_boite = QComboBox()
        self._cmb_boite.setFixedHeight(34); self._cmb_boite.setMinimumWidth(160)
        self._cmb_boite.setStyleSheet(CMB_STYLE)
        self._cmb_boite.addItem("Toutes les boîtes", None)
        self._cmb_boite.currentIndexChanged.connect(self._on_filter)
        fr.addWidget(QLabel("Boîte:")); fr.addWidget(self._cmb_boite)

        self._cmb_loc = QComboBox()
        self._cmb_loc.setFixedHeight(34); self._cmb_loc.setMinimumWidth(145)
        self._cmb_loc.setStyleSheet(CMB_STYLE)
        self._cmb_loc.addItem("Tous emplacements", None)
        self._cmb_loc.currentIndexChanged.connect(self._on_filter)
        fr.addWidget(QLabel("📍 Empl:")); fr.addWidget(self._cmb_loc)
        root.addLayout(fr)

        # ── Filtres ligne 2 : Société (certificat) & Certificat ────────────
        fr2 = QHBoxLayout(); fr2.setSpacing(10)
        self._cmb_soc = QComboBox()
        self._cmb_soc.setFixedHeight(34); self._cmb_soc.setMinimumWidth(230)
        self._cmb_soc.setStyleSheet(CMB_STYLE)
        self._cmb_soc.addItem("Toutes les sociétés", None)
        self._cmb_soc.currentIndexChanged.connect(self._on_filter)
        fr2.addWidget(QLabel("🏢 Société (certificat):")); fr2.addWidget(self._cmb_soc)

        self._cmb_cert = QComboBox()
        self._cmb_cert.setFixedHeight(34); self._cmb_cert.setMinimumWidth(125)
        self._cmb_cert.setStyleSheet(CMB_STYLE)
        self._cmb_cert.addItem("Tous", None)
        self._cmb_cert.addItem("✓ Délivré", 1)
        self._cmb_cert.addItem("Non délivré", 0)
        self._cmb_cert.currentIndexChanged.connect(self._on_filter)
        fr2.addWidget(QLabel("Certificat:")); fr2.addWidget(self._cmb_cert)

        self._cmb_rejet = QComboBox()
        self._cmb_rejet.setFixedHeight(34); self._cmb_rejet.setMinimumWidth(145)
        self._cmb_rejet.setStyleSheet(CMB_STYLE)
        self._cmb_rejet.addItem("Toutes pièces", None)
        self._cmb_rejet.addItem("📄 CNP (ANR)", "cnp")
        self._cmb_rejet.addItem("📎 Papillon de rejet", "papillon")
        self._cmb_rejet.addItem("Autres / Non classés", "other")
        self._cmb_rejet.currentIndexChanged.connect(self._on_filter)
        fr2.addWidget(QLabel("Rejet:")); fr2.addWidget(self._cmb_rejet)

        self._btn_class_soc = SecondaryButton("📊 Classement par société")
        self._btn_class_soc.setFixedHeight(34)
        self._btn_class_soc.clicked.connect(self._open_classement_societes)
        fr2.addWidget(self._btn_class_soc)
        fr2.addStretch()

        self._lbl_count = QLabel("0 dossiers")
        self._lbl_count.setStyleSheet("color:#888;font-size:9pt;")
        fr2.addWidget(self._lbl_count)
        root.addLayout(fr2)

        # ── Splitter : liste (haut) + détail chèques (bas) ─────────────────
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setStyleSheet("QSplitter::handle{background:#EEE;}")

        # Table dossiers
        self._table = StyledTable(COLS_LABELS)
        self._table.set_col_keys(COLS_KEYS)
        self._table.setColumnWidth(0,120); self._table.setColumnWidth(1,160)
        self._table.setColumnWidth(2,120); self._table.setColumnWidth(3,70)
        self._table.setColumnWidth(4,105); self._table.setColumnWidth(5,85)
        self._table.setColumnWidth(6,75);  self._table.setColumnWidth(7,95)
        self._table.setColumnWidth(8,105); self._table.setColumnWidth(9,85)
        self._table.setColumnWidth(10,55); self._table.setColumnWidth(11,85)
        self._table.row_double_clicked.connect(self._open_detail)
        self._table.itemSelectionChanged.connect(self._on_row_selected)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._context_menu)
        self._table.horizontalHeader().sortIndicatorChanged.connect(self._on_header_clicked)
        splitter.addWidget(self._table)

        # Panneau détail chèques
        detail_w = QWidget()
        detail_w.setStyleSheet("background:white;border-top:1px solid #EEE;")
        dl = QVBoxLayout(detail_w); dl.setContentsMargins(16,10,16,10); dl.setSpacing(8)

        dh = QHBoxLayout()
        self._lbl_detail_title = QLabel("Sélectionnez un dossier pour voir ses chèques")
        self._lbl_detail_title.setFont(_F(11,True))
        self._lbl_detail_title.setStyleSheet("color:#1A1A2E;")
        self._btn_add_chq = PrimaryButton("+ Chèque")
        self._btn_add_chq.setVisible(False)
        self._btn_add_chq.clicked.connect(self._add_cheque)
        dh.addWidget(self._lbl_detail_title); dh.addStretch(); dh.addWidget(self._btn_add_chq)
        dl.addLayout(dh)

        # Table chèques
        self._tbl_chq = QTableWidget(0, 10)
        self._tbl_chq.setHorizontalHeaderLabels(
            ["Statut","N° Chèque","Banque","Montant","Versé","Date","Société","Motif","Refus","Cert.P."])
        self._tbl_chq.setFixedHeight(160)
        self._tbl_chq.setColumnWidth(0, 72)  # Statut
        self._tbl_chq.setColumnWidth(1, 98)  # N° Chèque
        self._tbl_chq.setColumnWidth(2, 92)  # Banque
        self._tbl_chq.setColumnWidth(3, 85)  # Montant
        self._tbl_chq.setColumnWidth(4, 85)  # Versé
        self._tbl_chq.setColumnWidth(5, 82)  # Date
        self._tbl_chq.setColumnWidth(6, 120) # Société
        self._tbl_chq.setColumnWidth(7, 130) # Motif
        self._tbl_chq.setColumnWidth(8, 78)  # Refus
        # Attest. will stretch
        self._tbl_chq.setAlternatingRowColors(True)
        self._tbl_chq.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tbl_chq.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tbl_chq.verticalHeader().setVisible(False)
        self._tbl_chq.horizontalHeader().setStretchLastSection(True)
        self._tbl_chq.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tbl_chq.customContextMenuRequested.connect(self._chq_context_menu)
        self._tbl_chq.cellDoubleClicked.connect(self._on_chq_double_click)
        self._tbl_chq.setStyleSheet("""
            QTableWidget{background:white;border:none;font-size:10pt;}
            QTableWidget::item{padding:4px 8px;}
            QTableWidget::item:selected{background:#E1F5EE;color:#0F6E56;}
            QHeaderView::section{background:#F8F9FA;color:#666;font-size:9pt;
                font-weight:600;border:none;border-bottom:1px solid #E8E8EC;padding:6px;}
        """)
        dl.addWidget(self._tbl_chq)

        # Résumé financier
        self._lbl_totaux = QLabel("")
        self._lbl_totaux.setStyleSheet("color:#555;font-size:9pt;")
        dl.addWidget(self._lbl_totaux)

        splitter.addWidget(detail_w)
        splitter.setSizes([450, 220])
        root.addWidget(splitter, 1)

        # ── Pagination ─────────────────────────────────────────────────────
        pg = QHBoxLayout()
        self._btn_prev = SecondaryButton("◀ Préc.")
        self._btn_next = SecondaryButton("Suiv. ▶")
        self._lbl_page = QLabel("Page 1")
        self._lbl_page.setStyleSheet("color:#888;font-size:9pt;")
        self._btn_prev.clicked.connect(self._prev)
        self._btn_next.clicked.connect(self._next)
        pg.addWidget(self._btn_prev); pg.addWidget(self._lbl_page)
        pg.addWidget(self._btn_next); pg.addStretch()
        root.addLayout(pg)

        # Connexions
        self._btn_new.clicked.connect(self._new_dossier)
        self._btn_detail.clicked.connect(self._open_detail_btn)
        self._btn_action.clicked.connect(self._add_action)
        self._btn_delete.clicked.connect(self._delete_dossier)
        self._btn_bordereau.clicked.connect(self._open_bordereaux)
        self._btn_export.clicked.connect(self._export_csv)
        self._btn_batch.clicked.connect(self._batch_actions)

        self._current_dossier_id: int | None = None
        self._load_boites()
        self.refresh()

    # ── Data ──────────────────────────────────────────────────────────────
    def refresh(self):
        self._load_boites()
        self._load_locations()
        self._load_societes()
        self._load_data()

    def apply_statut_filter(self, statut: str):
        """Applique un filtre de statut depuis le Tableau de bord."""
        self._cmb_stat.blockSignals(True)
        idx = self._cmb_stat.findData(statut or "tous")
        if idx >= 0:
            self._cmb_stat.setCurrentIndex(idx)
        self._cmb_stat.blockSignals(False)
        self._offset = 0
        self._load_data()

    def _load_societes(self):
        cur = self._cmb_soc.currentData()
        self._cmb_soc.blockSignals(True)
        self._cmb_soc.clear()
        self._cmb_soc.addItem("Toutes les sociétés", None)
        self._cmb_soc.addItem("— Non précisée —", -1)
        for s_obj in dao.list_societes(actifs_uniquement=True):
            lbl = f"⭐ {s_obj['nom']}" if s_obj.get("est_defaut") else s_obj["nom"]
            self._cmb_soc.addItem(lbl, s_obj["id"])
        idx = self._cmb_soc.findData(cur)
        if idx >= 0:
            self._cmb_soc.setCurrentIndex(idx)
        self._cmb_soc.blockSignals(False)

    def _open_classement_societes(self):
        from ui.dialogs.classement_societe_dialog import ClassementSocietesDialog
        dlg = ClassementSocietesDialog(self)
        if dlg.exec() and dlg.selected_societe_id is not None:
            idx = self._cmb_soc.findData(dlg.selected_societe_id)
            if idx >= 0:
                self._cmb_soc.setCurrentIndex(idx)

    def _load_locations(self):
        current = self._cmb_loc.currentData()
        self._cmb_loc.blockSignals(True)
        self._cmb_loc.clear()
        self._cmb_loc.addItem("Tous emplacements", None)
        for l_obj in dao.list_emplacements(actifs_uniquement=True):
            self._cmb_loc.addItem(l_obj["nom"], l_obj["nom"])
        
        idx = self._cmb_loc.findData(current)
        if idx >= 0: self._cmb_loc.setCurrentIndex(idx)
        self._cmb_loc.blockSignals(False)

    def _load_data(self):
        statut = self._cmb_stat.currentData()
        search = self._search.text().strip() or None
        boite  = self._cmb_boite.currentData()
        loc    = self._cmb_loc.currentData()
        soc_id = self._cmb_soc.currentData()
        cert   = self._cmb_cert.currentData()
        
        order_by = None
        header = self._table.horizontalHeader()
        if header.isSortIndicatorShown():
            col_idx = header.sortIndicatorSection()
            order = header.sortIndicatorOrder()
            if 0 <= col_idx < len(COLS_KEYS):
                key = COLS_KEYS[col_idx]
                db_col_map = {
                    "numero_dossier": "numero_dossier",
                    "raison_sociale": "raison_sociale",
                    "societes_cheques": "societes_cheques",
                    "nb_cheques": "nb_cheques",
                    "montant_total_fmt": "montant_total",
                    "date_premier_cheque_fmt": "date_premier_cheque",
                    "anciennete_jours_fmt": "anciennete_jours",
                    "interets_courus_fmt": "interets_courus",
                    "statut": "statut",
                    "certificat_fmt": "nb_certificats_paiement",
                    "priorite_score": "priorite_score",
                    "boite_code": "boite_code"
                }
                db_col = db_col_map.get(key)
                if db_col:
                    direction = "DESC" if order == Qt.SortOrder.DescendingOrder else "ASC"
                    order_by = f"{db_col} {direction}"
                    
        rejet_type = self._cmb_rejet.currentData() if hasattr(self, "_cmb_rejet") else None
        rows   = dao.list_dossiers(statut=statut, search=search,
                                   boite_id=boite, limit=self._page,
                                   offset=self._offset,
                                   emplacement_physique=loc,
                                   order_by=order_by,
                                   societe_id=soc_id,
                                   certificat_paiement=cert,
                                   rejet_type=rejet_type)
        # Formater
        for r in rows:
            r["montant_total_fmt"]      = fmt_money(r.get("montant_total",0))
            r["interets_courus_fmt"]    = fmt_money(r.get("interets_courus",0))
            r["date_premier_cheque_fmt"]= fmt_dt(r.get("date_premier_cheque"))
            r["anciennete_jours_fmt"]   = f"{r.get('anciennete_jours',0)} j"
            r["societes_cheques"]       = r.get("societes_cheques") or "—"
            _nb_chq = int(r.get("nb_cheques") or 0)
            _nb_crt = int(r.get("nb_certificats_paiement") or 0)
            if _nb_crt == 0:
                r["certificat_fmt"] = "—"
            elif _nb_crt >= _nb_chq and _nb_chq > 0:
                r["certificat_fmt"] = f"✓ {_nb_crt}/{_nb_chq}"
            else:
                r["certificat_fmt"] = f"{_nb_crt}/{_nb_chq}"

        self._table.load_rows(rows, COLS_KEYS)
        self._color_rows(rows)

        total = dao.count_dossiers(statut, certificat_paiement=cert, societe_id=soc_id, rejet_type=rejet_type)
        self._lbl_count.setText(f"{total} dossier(s)")
        page  = self._offset // self._page + 1
        pages = max((total-1)//self._page+1, 1)
        self._lbl_page.setText(f"Page {page}/{pages}")
        self._btn_prev.setEnabled(self._offset > 0)
        self._btn_next.setEnabled(self._offset + self._page < total)

    def _load_boites(self):
        cur = self._cmb_boite.currentData()
        self._cmb_boite.blockSignals(True)
        self._cmb_boite.clear()
        self._cmb_boite.addItem("Toutes les boîtes", None)
        for b in dao.list_boites():
            self._cmb_boite.addItem(f"{b['code']} — {b['label']}", b["id"])
            if b["id"] == cur:
                self._cmb_boite.setCurrentIndex(self._cmb_boite.count()-1)
        self._cmb_boite.blockSignals(False)

    def _color_rows(self, rows):
        sc = COLS_KEYS.index("statut")
        cc = COLS_KEYS.index("certificat_fmt")
        for ri in range(self._table.rowCount()):
            item0 = self._table.item(ri, 0)
            if not item0: continue
            row_data = item0.data(Qt.ItemDataRole.UserRole)
            if not row_data: continue
            
            st = row_data.get("statut","")
            fg, bg, txt = STATUT_COLORS.get(st, ("#555","#F0F0F0",st))
            item = self._table.item(ri, sc)
            if item:
                item.setText(txt)
                item.setForeground(QBrush(QColor(fg)))
                item.setBackground(QBrush(QColor(bg)))
            c_item = self._table.item(ri, cc)
            if c_item:
                _nb_chq = int(row_data.get("nb_cheques") or 0)
                _nb_crt = int(row_data.get("nb_certificats_paiement") or 0)
                if _nb_crt > 0 and _nb_crt >= _nb_chq and _nb_chq > 0:
                    c_item.setForeground(QBrush(QColor("#0F6E56")))
                    c_item.setBackground(QBrush(QColor("#E1F5EE")))
                elif _nb_crt > 0:
                    c_item.setForeground(QBrush(QColor("#854F0B")))
                    c_item.setBackground(QBrush(QColor("#FAEEDA")))
                else:
                    c_item.setForeground(QBrush(QColor("#999999")))

    def _on_row_selected(self):
        selected_rows = self._table.selectionModel().selectedRows()
        if len(selected_rows) > 1:
            self._btn_batch.setVisible(True)
            self._lbl_detail_title.setText(f"{len(selected_rows)} dossiers sélectionnés")
            self._tbl_chq.setRowCount(0)
            self._lbl_totaux.setText("")
            self._btn_add_chq.setVisible(False)
            return
        elif len(selected_rows) == 1:
            self._btn_batch.setVisible(False)
            r = selected_rows[0].row()
            item = self._table.item(r, 0)
            if not item: return
            row_data = item.data(Qt.ItemDataRole.UserRole)
            if not row_data: return
            did = row_data.get("id")
            if not did: return
            self._current_dossier_id = did
            self._load_cheques(did)
            self._btn_add_chq.setVisible(True)
        else:
            self._btn_batch.setVisible(False)
            self._btn_add_chq.setVisible(False)
            self._lbl_detail_title.setText("Sélectionnez un dossier pour voir ses chèques")
            self._tbl_chq.setRowCount(0)
            self._lbl_totaux.setText("")

    def _load_cheques(self, dossier_id: int):
        try:
            dos = dao.get_dossier(dossier_id)
            nom = dos.get("raison_sociale","") if dos else ""
            num = dos.get("numero_dossier","") if dos else ""
            cheques = dao.list_cheques(dossier_id)

            self._lbl_detail_title.setText(
                f"Chèques du dossier {num} — {nom}  "
                f"({len(cheques)} chèque{'s' if len(cheques)>1 else ''})"
            )

            self._tbl_chq.setRowCount(0)
            total = 0.0
            for chq in cheques:
                r = self._tbl_chq.rowCount()
                self._tbl_chq.insertRow(r)
                self._tbl_chq.setRowHeight(r, 34)

                st = chq.get("statut_cheque","impaye")
                if st == "regle":
                    st_col = C_GREEN
                    st_txt = "Réglé"
                elif st == "irrecouvrables":
                    st_col = "#7F8C8D"
                    st_txt = "Irrécouvrable"
                else:
                    st_col = C_RED
                    st_txt = "Impayé"
                st_lbl = QLabel(st_txt)
                st_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                st_lbl.setStyleSheet(f"background:{st_col};color:white;border-radius:10px;font-size:8pt;font-weight:600;margin:4px;")
                self._tbl_chq.setCellWidget(r, 0, st_lbl)

                is_tr = (chq.get("type_effet") or "cheque") == "traite"
                num_disp = f"📄 {chq.get('numero_cheque','')}" if is_tr else chq.get("numero_cheque","")
                dt_disp = fmt_dt(chq.get("date_echeance") or chq.get("date_cheque")) if is_tr else fmt_dt(chq.get("date_cheque"))
                rejet_info = dao.classify_motif_rejet(chq.get("motif_refus")) if not is_tr else {}
                if is_tr:
                    refus_disp = "P" if chq.get("protet_recu") else ("SP" if chq.get("sans_protet") else "—")
                elif chq.get("attestation"):
                    refus_disp = rejet_info.get("doc_short") or "✓"
                else:
                    refus_disp = "—"
                vals = [
                    num_disp,
                    chq.get("banque",""),
                    fmt_money(chq.get("montant",0)),
                    fmt_money(chq.get("montant_rembourse",0)),
                    dt_disp,
                    chq.get("societe_nom") or "—",
                    chq.get("motif_refus",""),
                    refus_disp,
                    "✓" if chq.get("certificat_paiement") else "—",
                ]
                for ci, v in enumerate(vals):
                    item = QTableWidgetItem(str(v))
                    item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                    if ci == 0: # N° Chèque
                        item.setData(Qt.ItemDataRole.UserRole, chq.get("id"))
                    if ci == 7 and not is_tr and chq.get("attestation") and rejet_info.get("doc_type"):
                        item.setForeground(QBrush(QColor(rejet_info["fg"])))
                        item.setBackground(QBrush(QColor(rejet_info["bg"])))
                    if ci == 8 and chq.get("certificat_paiement"):
                        item.setForeground(QBrush(QColor("#0F6E56")))
                        item.setBackground(QBrush(QColor("#E1F5EE")))
                    self._tbl_chq.setItem(r, ci + 1, item)
                total += float(chq.get("montant",0))

            # Intérêts
            if dos:
                interets = float(dos.get("interets_courus") or 0)
                total_creance = float(dos.get("total_creance") or 0)
                anc = dos.get("anciennete_jours", 0)
                try:
                    raw_frais = dao.get_param("frais_bancaires_defaut", 10.0)
                    frais_chq = float(raw_frais) if raw_frais is not None else 10.0
                except Exception:
                    frais_chq = 10.0
                self._lbl_totaux.setText(
                    f"Capital : {fmt_money(total)}   ·   "
                    f"Intérêts ({dos.get('taux_interet',8)}%/an · {anc}j) : {fmt_money(interets)}   ·   "
                    f"Frais : {fmt_money(len(cheques)*frais_chq)}   ·   "
                    f"Total créance : {fmt_money(total_creance)}"
                )
        except Exception as e:
            self._lbl_detail_title.setText(f"Erreur : {e}")

    def _chq_context_menu(self, pos):
        idx = self._tbl_chq.indexAt(pos)
        if not idx.isValid(): return
        row = idx.row()
        item = self._tbl_chq.item(row, 1) # N° Chèque
        if not item: return
        cheque_id = item.data(Qt.ItemDataRole.UserRole)
        num = item.text()
        if not cheque_id: return

        menu = QMenu(self)
        menu.setStyleSheet("QMenu{background:white;border:1px solid #DDD;border-radius:8px;padding:4px;}"
                           "QMenu::item{padding:7px 20px;font-size:9pt;color:#222;border-radius:5px;}"
                           "QMenu::item:selected{background:#EBF5FB;color:#1A5276;}")
        
        chq_obj = dao.get_cheque(cheque_id)
        if chq_obj and chq_obj.get("statut_cheque") in ("regle", "partiellement"):
            act_unpay = menu.addAction(f"↩️  Annuler le règlement du chèque N° {num}")
            act_unpay.triggered.connect(lambda: self._annuler_reglement_cheque(cheque_id, num))
            menu.addSeparator()

        act_edit = menu.addAction("✏️  Modifier le chèque")
        act_edit.triggered.connect(lambda: self._edit_cheque(cheque_id))

        act_att = menu.addAction("📜  Attestation de paiement (FR / AR)")
        act_att.triggered.connect(lambda: self._open_attestation_cheque(cheque_id))

        act_cert = menu.addAction("✅  Certificat de paiement (délivré / non)")
        act_cert.triggered.connect(lambda: self._toggle_cheque_certificat(cheque_id))
        if chq_obj and (chq_obj.get("type_effet") or "cheque") == "cheque":
            if dao.get_sortie_signature_active(cheque_id) or chq_obj.get("emplacement_physique") == dao.EMPL_SORTIE_SIGNATURE:
                menu.addAction("↩️  Enregistrer retour (signature certificat)…", lambda: self._retour_sig_chq(cheque_id))
            else:
                menu.addAction("✍️  Sortir pour signature certificat…", lambda: self._sortir_sig_chq(cheque_id))

        soc_menu = menu.addMenu("🏢  Société du certificat")
        act_soc_none = soc_menu.addAction("— Non précisée —")
        act_soc_none.triggered.connect(lambda checked=False: self._set_cheque_societe(cheque_id, None))
        for s_obj in dao.list_societes(actifs_uniquement=True):
            sid = s_obj["id"]
            lbl = f"⭐ {s_obj['nom']}" if s_obj.get("est_defaut") else s_obj["nom"]
            act_s = soc_menu.addAction(lbl)
            act_s.triggered.connect(lambda checked=False, _sid=sid: self._set_cheque_societe(cheque_id, _sid))
        
        act_del = menu.addAction(f"🗑  Supprimer le chèque N° {num}")
        act_del.triggered.connect(lambda: self._delete_cheque(cheque_id))
        menu.exec(self._tbl_chq.viewport().mapToGlobal(pos))

    def _on_chq_double_click(self, row: int, _col: int = 0):
        item = self._tbl_chq.item(row, 1) # N° Chèque
        if item is None:
            return
        cheque_id = item.data(Qt.ItemDataRole.UserRole)
        if cheque_id is None:
            return
        self._edit_cheque(int(cheque_id))

    def _edit_cheque(self, cheque_id: int):
        from ui.dialogs.cheque_dialog import ChequeDialog
        # Récupérer les données actuelles
        rows = dao.query("SELECT * FROM cheques WHERE id=?", (cheque_id,))
        if not rows: return
        did = self._current_dossier_id
        if did is None: return
        dlg = ChequeDialog(did, rows[0], self)
        if dlg.exec():
            self._load_cheques(did)
            self._load_data()

    def _sortir_sig_chq(self, cheque_id: int):
        from ui.dialogs.detail_dialog import open_sortie_signature_dialog
        if open_sortie_signature_dialog(self, cheque_id):
            did = getattr(self, "_current_dossier_id", None)
            if did is not None:
                self._load_cheques(did)
            self._load_data()

    def _retour_sig_chq(self, cheque_id: int):
        from ui.dialogs.detail_dialog import open_retour_signature_dialog
        if open_retour_signature_dialog(self, cheque_id):
            did = getattr(self, "_current_dossier_id", None)
            if did is not None:
                self._load_cheques(did)
            self._load_data()

    def _toggle_cheque_certificat(self, cheque_id: int):
        chq = dao.get_cheque(cheque_id)
        if not chq:
            return
        dao.set_certificat_paiement_cheque(cheque_id, not bool(chq.get("certificat_paiement")))
        did = getattr(self, "_current_dossier_id", None)
        if did is not None:
            self._load_cheques(did)
        self._load_data()

    def _set_cheque_societe(self, cheque_id: int, societe_id: int | None):
        dao.update_cheque(cheque_id, {"societe_id": societe_id})
        did = getattr(self, "_current_dossier_id", None)
        if did is not None:
            self._load_cheques(did)
        self._load_data()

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
            did = getattr(self, "_current_dossier_id", None)
            if did is not None:
                self._load_cheques(did)
            self._load_data()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'annuler le règlement :\n{e}")

    def _delete_cheque(self, cheque_id: int):
        ret = QMessageBox.question(
            self, "Supprimer",
            "Supprimer ce chèque définitivement ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if ret == QMessageBox.StandardButton.Yes:
            try:
                dao.delete_cheque(cheque_id)
                did = getattr(self, "_current_dossier_id", None)
                if did is not None:
                    self._load_cheques(did)
                self._load_data() # Refresh main table too
            except Exception as e:
                QMessageBox.critical(self, "Erreur", str(e))

    # ── Actions ────────────────────────────────────────────────────────────
    def _on_search(self, _): self._offset=0; self._load_data()
    def _on_filter(self, _): self._offset=0; self._load_data()
    def _on_header_clicked(self, col, order): self._offset=0; self._load_data()
    def _prev(self): self._offset=max(self._offset-self._page,0); self._load_data()
    def _next(self): self._offset+=self._page; self._load_data()

    def _new_dossier(self):
        dlg = DossierDialog(self)
        if dlg.exec(): self.refresh()

    def _open_detail(self, row_data: dict | None = None):
        row = row_data or self._table.selected_row_data()
        if not row: return
        did = row.get("id")
        if did is None: return
        
        # Récupérer la liste ordonnée des IDs des dossiers présents dans le tableau
        dids = []
        for r in range(self._table.rowCount()):
            item = self._table.item(r, 0)
            if item:
                rdata = item.data(Qt.ItemDataRole.UserRole)
                if rdata and "id" in rdata:
                    dids.append(rdata["id"])
                    
        dlg = DetailDialog(did, parent=self, dossier_ids=dids)
        dlg.exec(); self.refresh()

    def _open_detail_btn(self):
        row = self._table.selected_row_data()
        if not row:
            QMessageBox.information(self,"Sélection","Sélectionnez un dossier.")
            return
        self._open_detail(row)

    def _add_action(self):
        row = self._table.selected_row_data()
        if not row:
            QMessageBox.information(self,"Sélection","Sélectionnez un dossier.")
            return
        did = row.get("id")
        if did is None: return
        dlg = ActionDialog(did, row.get("raison_sociale",""), self)
        if dlg.exec(): self.refresh()

    def _add_cheque(self):
        if not self._current_dossier_id: return
        from ui.dialogs.cheque_dialog import ChequeDialog
        dlg = ChequeDialog(self._current_dossier_id, parent=self)
        if dlg.exec(): self._load_cheques(self._current_dossier_id)

    def _delete_dossier(self):
        row = self._table.selected_row_data()
        if not row: return
        did = row.get("id")
        if did is None: return
        rep = QMessageBox.question(
            self,"Confirmation",
            f"Supprimer le dossier {row.get('numero_dossier','')} et ses chèques ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if rep == QMessageBox.StandardButton.Yes:
            dao.delete_dossier(did); self.refresh()

    def _open_bordereaux(self):
        from ui.dialogs.bordereau_dialog import BordereauDialog
        dlg = BordereauDialog(self); dlg.exec(); self.refresh()

    def _context_menu(self, pos):
        row = self._table.selected_row_data()
        if not row: return
        menu = QMenu(self)
        menu.addAction("👁 Voir détail", lambda: self._open_detail(row))
        menu.addAction("+ Action", self._add_action)
        menu.addAction("📜 Attestation de paiement (FR / AR)", lambda: self._open_attestation_dossier(row))
        menu.addAction("📋 Historique N°", lambda: self._show_historique(row))
        menu.addSeparator()
        sm = menu.addMenu("Changer statut →")
        for val,lbl in STATUTS[1:]:
            sm.addAction(lbl, lambda checked=False, v=val: self._changer_statut(row,v))
        menu.addSeparator()
        menu.addAction("🗑 Supprimer", self._delete_dossier)
        menu.exec(self._table.mapToGlobal(pos))

    def _changer_statut(self, row, statut):
        dao.update_statut(row.get("id"), statut); self.refresh()

    def _open_attestation_cheque(self, cheque_id: int):
        from ui.dialogs.attestation_dialog import AttestationDialog
        dlg = AttestationDialog(cheque_id=cheque_id, dossier_id=getattr(self, "_current_dossier_id", None), parent=self)
        dlg.exec()
        did = getattr(self, "_current_dossier_id", None)
        if did is not None:
            self._load_cheques(did)
        self._load_data()

    def _open_attestation_dossier(self, row: dict):
        from ui.dialogs.attestation_dialog import AttestationDialog
        did = row.get("id")
        if not did:
            return
        dlg = AttestationDialog(dossier_id=did, parent=self)
        dlg.exec()
        self._load_data()

    def _show_historique(self, row):
        from ui.dialogs.historique_dialog import HistoriqueDialog
        dlg = HistoriqueDialog(row.get("id"), row.get("numero_dossier",""), self)
        dlg.exec()

    def _export_csv(self):
        """Exporte TOUS les dossiers correspondant aux filtres actifs (toutes pages) en Excel ou CSV."""
        from core.export import export_rows_to_excel
        statut = self._cmb_stat.currentData()
        search = self._search.text().strip() or None
        boite  = self._cmb_boite.currentData()
        loc    = self._cmb_loc.currentData()
        soc_id = self._cmb_soc.currentData()
        cert   = self._cmb_cert.currentData()

        rows = dao.list_dossiers(
            statut=statut,
            search=search,
            boite_id=boite,
            limit=100000,
            offset=0,
            emplacement_physique=loc,
            societe_id=soc_id,
            certificat_paiement=cert,
        )
        headers = [
            "N° Dossier", "Débiteur", "Société (Cert.)", "Nb Effets",
            "Montant total (DT)", "Remboursé (DT)", "Reste dû (DT)",
            "Intérêts courus (DT)", "1er effet", "Ancienneté (j)",
            "Statut", "Certificats", "Score", "Boîte",
        ]
        data = []
        for r in rows:
            nb_chq = int(r.get("nb_cheques") or 0)
            nb_cert = int(r.get("nb_certificats_paiement") or 0)
            data.append([
                r.get("numero_dossier") or "",
                r.get("raison_sociale") or "",
                r.get("societes_cheques") or "",
                nb_chq,
                round(float(r.get("montant_total") or 0), 3),
                round(float(r.get("montant_rembourse") or 0), 3),
                round(float(r.get("montant_restant") or 0), 3),
                round(float(r.get("interets_courus") or 0), 3),
                fmt_dt(r.get("date_premier_cheque")),
                int(r.get("anciennete_jours") or 0),
                r.get("statut") or "",
                f"{nb_cert}/{nb_chq}" if nb_chq else "0/0",
                int(r.get("priorite_score") or 0),
                r.get("boite_code") or "",
            ])
        export_rows_to_excel(
            self,
            headers,
            data,
            default_filename="dossiers_export.xlsx",
            sheet_title="Dossiers",
            money_cols={4, 5, 6, 7},
        )

    def _batch_actions(self):
        selected_rows = self._table.selectionModel().selectedRows()
        if len(selected_rows) < 2: return
        dids = []
        for idx in selected_rows:
            item = self._table.item(idx.row(), 0)
            if item is not None:
                row_data = item.data(Qt.ItemDataRole.UserRole)
                if isinstance(row_data, dict) and row_data.get("id") is not None:
                    dids.append(row_data["id"])
        
        from ui.dialogs.batch_action_dialog import BatchActionDialog
        dlg = BatchActionDialog(dids, self)
        if dlg.exec():
            self.refresh()

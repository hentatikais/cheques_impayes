"""
ui/tabs/cheques_tab.py — Liste plate de tous les chèques
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView,
    QMenu
)
from PySide6.QtCore import Qt
from ui.widgets import (
    StyledTable, SearchBar, SecondaryButton, fmt_money, fmt_dt,
    C_RED, C_AMBER, C_GREEN
)
import core.dao as dao

class ChequesTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")
        self._current_page = 0
        self._page_size = 100
        
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(16)

        # En-tête
        hdr = QHBoxLayout()
        t = QLabel("📂 Tous les chèques")
        t.setStyleSheet("font-size:18pt; font-weight:bold; color:#1A1A2E;")
        hdr.addWidget(t)
        hdr.addStretch()
        
        btn_export = SecondaryButton("📤 Exporter Excel")
        btn_export.clicked.connect(self._export_excel)
        hdr.addWidget(btn_export)

        btn_refresh = SecondaryButton("↻ Actualiser")
        btn_refresh.clicked.connect(self.refresh)
        hdr.addWidget(btn_refresh)
        lay.addLayout(hdr)

        # Filtres
        f_lay = QHBoxLayout()
        self._search = SearchBar("N° Chèque, Banque, Débiteur...")
        self._search.search_changed.connect(self._on_search_changed)
        f_lay.addWidget(self._search, 1)

        self._cmb_loc = QComboBox()
        self._cmb_loc.addItem("Tous les emplacements", None)
        self._cmb_loc.currentIndexChanged.connect(self._on_filter_changed)
        f_lay.addWidget(QLabel("📍 Emplacement:"))
        f_lay.addWidget(self._cmb_loc)

        self._cmb_type = QComboBox()
        self._cmb_type.addItem("Tous types", None)
        self._cmb_type.addItem("💳 Chèques", "cheque")
        self._cmb_type.addItem("📄 Traites", "traite")
        self._cmb_type.currentIndexChanged.connect(self._on_filter_changed)
        f_lay.addWidget(QLabel("Type:"))
        f_lay.addWidget(self._cmb_type)

        self._cmb_stat = QComboBox()
        self._cmb_stat.addItem("Tous les statuts", None)
        self._cmb_stat.addItem("Impayé", "impaye")
        self._cmb_stat.addItem("Réglé", "regle")
        self._cmb_stat.addItem("Irrécouvrable", "irrecouvrables")
        self._cmb_stat.currentIndexChanged.connect(self._on_filter_changed)
        f_lay.addWidget(QLabel("Statut:"))
        f_lay.addWidget(self._cmb_stat)
        lay.addLayout(f_lay)

        # Filtres ligne 2 : Société (certificat) & Classement
        f_lay2 = QHBoxLayout()
        self._cmb_soc = QComboBox()
        self._cmb_soc.setMinimumWidth(230)
        self._cmb_soc.addItem("Toutes les sociétés", None)
        self._cmb_soc.currentIndexChanged.connect(self._on_filter_changed)
        f_lay2.addWidget(QLabel("🏢 Société (certificat):"))
        f_lay2.addWidget(self._cmb_soc)

        self._cmb_order = QComboBox()
        self._cmb_order.addItem("Date (récent d'abord)", "date_desc")
        self._cmb_order.addItem("Société (A → Z)", "societe_asc")
        self._cmb_order.addItem("Montant (décroissant)", "montant_desc")
        self._cmb_order.currentIndexChanged.connect(self._on_filter_changed)
        f_lay2.addWidget(QLabel("Classement:"))
        f_lay2.addWidget(self._cmb_order)

        self._cmb_rejet = QComboBox()
        self._cmb_rejet.addItem("Toutes pièces", None)
        self._cmb_rejet.addItem("📄 CNP (ANR)", "cnp")
        self._cmb_rejet.addItem("📎 Papillon de rejet", "papillon")
        self._cmb_rejet.addItem("Autres / Non classés", "other")
        self._cmb_rejet.currentIndexChanged.connect(self._on_filter_changed)
        f_lay2.addWidget(QLabel("Rejet:"))
        f_lay2.addWidget(self._cmb_rejet)

        self._cmb_loi = QComboBox()
        self._cmb_loi.addItem("Tous régimes", None)
        self._cmb_loi.addItem("📜 Avant 02/02/2025", "pre_loi")
        self._cmb_loi.addItem("⚖️ Dès 02/02/2025 (Loi 2024-41)", "post_loi")
        self._cmb_loi.currentIndexChanged.connect(self._on_filter_changed)
        f_lay2.addWidget(QLabel("Régime:"))
        f_lay2.addWidget(self._cmb_loi)

        btn_class_soc = SecondaryButton("📊 Classement par société")
        btn_class_soc.clicked.connect(self._open_classement_societes)
        f_lay2.addWidget(btn_class_soc)
        f_lay2.addStretch()
        lay.addLayout(f_lay2)

        # Tableau
        self._tbl = StyledTable([
            "Type", "Date", "N° Effet", "Banque", "Débiteur",
            "Montant", "Société", "Cert. paie.", "Statut", "📍 Emplacement"
        ])
        self._tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tbl.customContextMenuRequested.connect(self._on_context_menu)
        self._tbl.row_double_clicked.connect(self._on_row_double_clicked)
        lay.addWidget(self._tbl)

        # Pagination + Totaux
        footer = QHBoxLayout()
        
        self._lbl_stats = QLabel("0 chèques · Total : 0.000 DT")
        self._lbl_stats.setStyleSheet("font-weight:bold; color:#1A1A2E;")
        footer.addWidget(self._lbl_stats)
        
        footer.addStretch()
        
        self._btn_prev = SecondaryButton("◀ Précédent")
        self._btn_prev.setFixedWidth(100)
        self._btn_prev.clicked.connect(self._prev_page)
        footer.addWidget(self._btn_prev)
        
        self._lbl_page = QLabel("Page 1")
        self._lbl_page.setStyleSheet("padding:0 10px; color:#555;")
        footer.addWidget(self._lbl_page)
        
        self._btn_next = SecondaryButton("Suivant ▶")
        self._btn_next.setFixedWidth(100)
        self._btn_next.clicked.connect(self._next_page)
        footer.addWidget(self._btn_next)
        
        lay.addLayout(footer)

        self.refresh()

    def _on_search_changed(self):
        self._current_page = 0
        self.refresh()

    def _on_filter_changed(self):
        self._current_page = 0
        self.refresh()

    def apply_quick_filter(self, type_effet: str = "", statut: str = "", rejet_type: str = ""):
        """Applique un filtre rapide (ex. depuis le Tableau de bord)."""
        self._cmb_type.blockSignals(True)
        self._cmb_stat.blockSignals(True)
        self._cmb_rejet.blockSignals(True)
        idx_t = self._cmb_type.findData(type_effet or None)
        if idx_t >= 0:
            self._cmb_type.setCurrentIndex(idx_t)
        idx_s = self._cmb_stat.findData(statut or None)
        if idx_s >= 0:
            self._cmb_stat.setCurrentIndex(idx_s)
        idx_r = self._cmb_rejet.findData(rejet_type or None)
        if idx_r >= 0:
            self._cmb_rejet.setCurrentIndex(idx_r)
        self._cmb_type.blockSignals(False)
        self._cmb_stat.blockSignals(False)
        self._cmb_rejet.blockSignals(False)
        self._current_page = 0
        self.refresh()

    def _prev_page(self):
        if self._current_page > 0:
            self._current_page -= 1
            self.refresh()

    def _next_page(self):
        self._current_page += 1
        self.refresh()

    def refresh(self):
        self._load_locations()
        self._load_societes()
        search = self._search.text().strip() or None
        loc    = self._cmb_loc.currentData()
        stat   = self._cmb_stat.currentData()
        t_eff  = self._cmb_type.currentData()
        soc_id = self._cmb_soc.currentData()
        order  = self._cmb_order.currentData()
        rejet_type = self._cmb_rejet.currentData()
        loi_regime = self._cmb_loi.currentData()

        # Construction de la clause WHERE
        where = "WHERE 1=1"
        params = []
        if search:
            where += " AND (c.numero_cheque LIKE ? OR c.banque LIKE ? OR de.raison_sociale LIKE ?)"
            p = f"%{search}%"
            params.extend([p, p, p])
        if loc:
            where += " AND c.emplacement_physique = ?"
            params.append(loc)
        if stat:
            where += " AND c.statut_cheque = ?"
            params.append(stat)
        if t_eff:
            where += " AND COALESCE(c.type_effet,'cheque') = ?"
            params.append(t_eff)
        if soc_id is not None:
            if soc_id == -1:
                where += " AND c.societe_id IS NULL"
            else:
                where += " AND c.societe_id = ?"
                params.append(soc_id)
        if rejet_type:
            where += f" AND {dao.sql_rejet_type_clause('c.motif_refus', rejet_type)}"
        if loi_regime in ("pre_loi", "post_loi"):
            loi_dt = str(dao.get_param("date_entree_loi_2024", "2025-02-02") or "2025-02-02")[:10]
            where += " AND COALESCE(c.type_effet,'cheque') = 'cheque'"
            if loi_regime == "pre_loi":
                where += " AND COALESCE(c.date_cheque, '') != '' AND c.date_cheque < ?"
            else:
                where += " AND c.date_cheque >= ?"
            params.append(loi_dt)

        order_map = {
            "societe_asc": "CASE WHEN sc.nom IS NULL THEN 1 ELSE 0 END, sc.nom ASC, c.date_cheque DESC",
            "montant_desc": "c.montant DESC, c.date_cheque DESC",
            "date_desc": "c.date_cheque DESC",
        }
        order_sql = order_map.get(str(order or "date_desc"), "c.date_cheque DESC")

        self._last_where = where
        self._last_params = list(params)
        self._last_order_sql = order_sql

        # 1. Récupérer les totaux (Count + Sum)
        sql_totals = f"""
            SELECT COUNT(*) AS nb, SUM(c.montant) AS tot
            FROM cheques c
            JOIN dossiers d ON c.dossier_id = d.id
            JOIN debiteurs de ON d.debiteur_id = de.id
            {where}
        """
        res_totals = dao.query(sql_totals, tuple(params))
        total_count = res_totals[0]['nb'] if res_totals else 0
        total_amount = res_totals[0]['tot'] if res_totals and res_totals[0]['tot'] else 0.0

        # 2. Récupérer les chèques de la page
        sql = f"""
            SELECT c.*, d.numero_dossier, de.raison_sociale, sc.nom AS societe_nom
            FROM cheques c
            JOIN dossiers d ON c.dossier_id = d.id
            JOIN debiteurs de ON d.debiteur_id = de.id
            LEFT JOIN societes sc ON c.societe_id = sc.id
            {where}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
        """
        page_params = params + [self._page_size, self._current_page * self._page_size]
        cheques = dao.query(sql, tuple(page_params))
        
        rows = []
        for c in cheques:
            st = c["statut_cheque"] or "impaye"
            st_txt = "Réglé" if st == "regle" else ("Irrécouvrable" if st == "irrecouvrables" else "Impayé")
            is_tr = (c.get("type_effet") or "cheque") == "traite"
            dt_disp = fmt_dt(c.get("date_echeance") or c["date_cheque"]) if is_tr else fmt_dt(c["date_cheque"])
            rows.append({
                "id": c["id"],
                "Type": "📄 Traite" if is_tr else "Chèque",
                "Date": dt_disp,
                "N° Effet": c["numero_cheque"],
                "Banque": c["banque"],
                "Débiteur": c["raison_sociale"],
                "Montant": fmt_money(c["montant"]),
                "Société": c.get("societe_nom") or "—",
                "Cert. paie.": "✓ Délivré" if c.get("certificat_paiement") else "—",
                "Statut": st_txt.upper(),
                "📍 Emplacement": c["emplacement_physique"]
            })
        
        self._tbl.load_rows(rows, ["Type", "Date", "N° Effet", "Banque", "Débiteur", "Montant", "Société", "Cert. paie.", "Statut", "📍 Emplacement"])
        
        # UI Update
        self._lbl_stats.setText(f"{total_count} chèques · Total : {fmt_money(total_amount)}")
        self._lbl_page.setText(f"Page {self._current_page + 1}")
        self._btn_prev.setEnabled(self._current_page > 0)
        self._btn_next.setEnabled(len(cheques) == self._page_size)

    def _on_context_menu(self, pos):
        row = self._tbl.rowAt(pos.y())
        if row < 0: return
        item = self._tbl.item(row, 0)
        if not item: return
        row_data = item.data(Qt.ItemDataRole.UserRole)
        c_id = row_data.get("id") if isinstance(row_data, dict) else row_data
        if not c_id: return

        chq_obj = dao.get_cheque(int(c_id))
        menu = QMenu(self)
        if chq_obj and chq_obj.get("statut_cheque") in ("regle", "partiellement"):
            num = chq_obj.get("numero_cheque") or f"#{c_id}"
            act_unpay = menu.addAction(f"↩️ Annuler le règlement (N° {num})")
            act_unpay.triggered.connect(lambda: self._annuler_reglement_cheque(int(c_id), str(num)))
            menu.addSeparator()
        act_edit = menu.addAction("✏️ Modifier le chèque")
        act_edit.triggered.connect(lambda: self._edit_cheque(c_id))
        act_att = menu.addAction("📜 Attestation de paiement (FR / AR)")
        act_att.triggered.connect(lambda: self._open_attestation(c_id))
        act_cert = menu.addAction("✅ Certificat de paiement (délivré / non)")
        act_cert.triggered.connect(lambda: self._toggle_certificat(c_id))
        if chq_obj and (chq_obj.get("type_effet") or "cheque") == "cheque":
            if dao.get_sortie_signature_active(int(c_id)) or chq_obj.get("emplacement_physique") == dao.EMPL_SORTIE_SIGNATURE:
                menu.addAction("↩️ Enregistrer retour (signature certificat)…", lambda: self._retour_sig(int(c_id)))
            else:
                menu.addAction("✍️ Sortir pour signature certificat…", lambda: self._sortir_sig(int(c_id)))
        soc_menu = menu.addMenu("🏢 Société du certificat")
        act_soc_none = soc_menu.addAction("— Non précisée —")
        act_soc_none.triggered.connect(lambda checked=False: self._set_societe(c_id, None))
        for s_obj in dao.list_societes(actifs_uniquement=True):
            sid = s_obj["id"]
            lbl = f"⭐ {s_obj['nom']}" if s_obj.get("est_defaut") else s_obj["nom"]
            act_s = soc_menu.addAction(lbl)
            act_s.triggered.connect(lambda checked=False, _sid=sid: self._set_societe(c_id, _sid))
        menu.exec(self._tbl.viewport().mapToGlobal(pos))

    def _on_row_double_clicked(self, row_data: dict):
        if not isinstance(row_data, dict):
            return
        c_id = row_data.get("id")
        if c_id is None:
            return
        self._edit_cheque(int(c_id))

    def _annuler_reglement_cheque(self, cheque_id: int, num: str):
        from PySide6.QtWidgets import QMessageBox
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
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'annuler le règlement :\n{e}")

    def _edit_cheque(self, cheque_id: int):
        from ui.dialogs.cheque_dialog import ChequeDialog
        chq = dao.get_cheque(cheque_id)
        if not chq:
            return
        dossier_id = chq.get("dossier_id")
        if dossier_id is None:
            return
        dlg = ChequeDialog(int(dossier_id), chq, self)
        if dlg.exec():
            self.refresh()

    def _sortir_sig(self, cheque_id: int):
        from ui.dialogs.detail_dialog import open_sortie_signature_dialog
        if open_sortie_signature_dialog(self, cheque_id):
            self.refresh()

    def _retour_sig(self, cheque_id: int):
        from ui.dialogs.detail_dialog import open_retour_signature_dialog
        if open_retour_signature_dialog(self, cheque_id):
            self.refresh()

    def _toggle_certificat(self, cheque_id: int):
        chq = dao.get_cheque(cheque_id)
        if not chq:
            return
        new_state = not bool(chq.get("certificat_paiement"))
        dao.set_certificat_paiement_cheque(cheque_id, new_state)
        self.refresh()

    def _set_societe(self, cheque_id: int, societe_id: int | None):
        dao.update_cheque(cheque_id, {"societe_id": societe_id})
        self.refresh()

    def _open_attestation(self, cheque_id: int):
        from ui.dialogs.attestation_dialog import AttestationDialog
        dlg = AttestationDialog(cheque_id=cheque_id, parent=self)
        dlg.exec()
        self.refresh()

    def _load_societes(self):
        current = self._cmb_soc.currentData()
        self._cmb_soc.blockSignals(True)
        self._cmb_soc.clear()
        self._cmb_soc.addItem("Toutes les sociétés", None)
        self._cmb_soc.addItem("— Non précisée —", -1)
        for s_obj in dao.list_societes(actifs_uniquement=True):
            lbl = f"⭐ {s_obj['nom']}" if s_obj.get("est_defaut") else s_obj["nom"]
            self._cmb_soc.addItem(lbl, s_obj["id"])
        idx = self._cmb_soc.findData(current)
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
        self._cmb_loc.addItem("Tous les emplacements", None)
        for l_obj in dao.list_emplacements(actifs_uniquement=True):
            self._cmb_loc.addItem(l_obj["nom"], l_obj["nom"])
        
        idx = self._cmb_loc.findData(current)
        if idx >= 0: self._cmb_loc.setCurrentIndex(idx)
        self._cmb_loc.blockSignals(False)

    def _export_excel(self):
        """Exporte TOUS les chèques/traites correspondant aux filtres actifs en Excel ou CSV."""
        from core.export import export_rows_to_excel
        where = getattr(self, "_last_where", "WHERE 1=1")
        params = getattr(self, "_last_params", [])
        order_sql = getattr(self, "_last_order_sql", "c.date_cheque DESC")

        sql = f"""
            SELECT c.*, d.numero_dossier, de.raison_sociale, sc.nom AS societe_nom
            FROM cheques c
            JOIN dossiers d ON c.dossier_id = d.id
            JOIN debiteurs de ON d.debiteur_id = de.id
            LEFT JOIN societes sc ON c.societe_id = sc.id
            {where}
            ORDER BY {order_sql}
        """
        cheques = dao.query(sql, tuple(params))
        headers = [
            "Type", "N° Dossier", "Date", "N° Effet", "Banque", "Débiteur",
            "Montant (DT)", "Remboursé (DT)", "Remise (DT)",
            "Société (Cert.)", "Cert. paiement", "Statut", "Emplacement",
        ]
        data = []
        for c in cheques:
            is_tr = (c.get("type_effet") or "cheque") == "traite"
            dt_disp = fmt_dt(c.get("date_echeance") or c["date_cheque"]) if is_tr else fmt_dt(c["date_cheque"])
            st = c.get("statut_cheque") or "impaye"
            st_txt = "Réglé" if st == "regle" else ("Irrécouvrable" if st == "irrecouvrables" else "Impayé")
            data.append([
                "Traite" if is_tr else "Chèque",
                c.get("numero_dossier") or "",
                dt_disp,
                c.get("numero_cheque") or "",
                c.get("banque") or "",
                c.get("raison_sociale") or "",
                round(float(c.get("montant") or 0), 3),
                round(float(c.get("montant_rembourse") or 0), 3),
                round(float(c.get("remise_principal") or 0), 3),
                c.get("societe_nom") or "",
                "Oui" if c.get("certificat_paiement") else "Non",
                st_txt,
                c.get("emplacement_physique") or "",
            ])
        export_rows_to_excel(
            self,
            headers,
            data,
            default_filename="cheques_export.xlsx",
            sheet_title="Chèques & Traites",
            money_cols={6, 7, 8},
        )

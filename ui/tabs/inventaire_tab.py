"""
ui/tabs/inventaire_tab.py — Inventaire physique des chèques (pointage boîte / emplacement)
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QLineEdit,
    QDialog, QFormLayout, QCheckBox, QMessageBox, QFrame, QMenu
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush
from ui.font_helper import sans as _F
from ui.widgets import (
    KpiCard, StyledTable, PrimaryButton, SecondaryButton, DangerButton,
    fmt_money, fmt_dt, C_GREEN, C_RED, C_AMBER, C_BLUE
)
import core.dao as dao


STATUT_BADGE = {
    "present":    ("✅ Présent",    "#0F6E56", "#E1F5EE"),
    "attendu":    ("❌ Manquant",   "#A32D2D", "#FCEBEB"),
    "mal_classe": ("🔀 Mal classé", "#854F0B", "#FAEEDA"),
    "inconnu":    ("🆕 Inconnu",    "#534AB7", "#EEEDFE"),
}


class NewInventaireDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("📋 Nouvel inventaire physique")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.setContentsMargins(18, 16, 18, 16)

        form = QFormLayout()
        form.setSpacing(10)

        self._cmb_scope = QComboBox()
        self._cmb_scope.setFixedHeight(32)
        self._cmb_scope.addItem("📍 Par emplacement physique", "emplacement")
        self._cmb_scope.addItem("🗄️ Par boîte d'archive", "boite")
        self._cmb_scope.addItem("🌐 Tous les chèques impayés", "tous")
        self._cmb_scope.currentIndexChanged.connect(self._reload_values)

        self._cmb_val = QComboBox()
        self._cmb_val.setFixedHeight(32)

        self._nom = QLineEdit()
        self._nom.setPlaceholderText("Laisser vide pour générer un nom automatique")
        self._nom.setFixedHeight(32)

        self._chk_regles = QCheckBox("Inclure aussi les chèques déjà réglés / irrécouvrables")

        form.addRow("Périmètre :", self._cmb_scope)
        form.addRow("Cible :", self._cmb_val)
        form.addRow("Nom session :", self._nom)
        form.addRow("", self._chk_regles)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = SecondaryButton("Annuler")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = PrimaryButton("Créer la session")
        btn_ok.clicked.connect(self._create)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        lay.addLayout(btns)

        self.created_id: int | None = None
        self._reload_values()

    def _reload_values(self):
        sc = self._cmb_scope.currentData()
        self._cmb_val.clear()
        if sc == "emplacement":
            self._cmb_val.setEnabled(True)
            rows = dao.query(
                "SELECT DISTINCT COALESCE(emplacement_physique,'') AS e FROM cheques "
                "WHERE TRIM(COALESCE(emplacement_physique,'')) != '' ORDER BY e"
            )
            seen: set[str] = set()
            for r in rows:
                e = r["e"]
                if e not in seen:
                    seen.add(e)
                    self._cmb_val.addItem(e, e)
            for l_obj in dao.list_emplacements(actifs_uniquement=True):
                e = l_obj["nom"]
                if e not in seen:
                    seen.add(e)
                    self._cmb_val.addItem(e, e)
        elif sc == "boite":
            self._cmb_val.setEnabled(True)
            for b in dao.list_boites():
                self._cmb_val.addItem(f"{b['code']} — {b.get('libelle') or ''}".strip(" —"), b["code"])
        else:
            self._cmb_val.setEnabled(False)
            self._cmb_val.addItem("Tous", "")

    def _create(self):
        sc = str(self._cmb_scope.currentData() or "emplacement")
        val = str(self._cmb_val.currentData() or "")
        try:
            self.created_id = dao.create_inventaire(
                scope_type=sc,
                scope_valeur=val,
                nom=self._nom.text().strip(),
                inclure_regles=self._chk_regles.isChecked(),
            )
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))


class InventaireTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")
        self._current_inv_id: int | None = None
        self._build()
        self.refresh()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        # ── En-tête ─────────────────────────────────────────────────────
        hdr = QHBoxLayout()
        t = QLabel("📦 Inventaire physique des chèques")
        t.setFont(_F(16, True))
        t.setStyleSheet("color:#1A1A2E;")
        hdr.addWidget(t)
        hdr.addStretch()

        self._cmb_inv = QComboBox()
        self._cmb_inv.setMinimumWidth(280)
        self._cmb_inv.setFixedHeight(34)
        self._cmb_inv.currentIndexChanged.connect(self._on_session_changed)
        hdr.addWidget(self._cmb_inv)

        btn_new = PrimaryButton("+ Nouvel inventaire")
        btn_new.clicked.connect(self._new_inventaire)
        hdr.addWidget(btn_new)

        self._btn_pv = SecondaryButton("🖨️ Aperçu PV")
        self._btn_pv.clicked.connect(self._preview_pv)
        hdr.addWidget(self._btn_pv)

        self._btn_close = SecondaryButton("✅ Clôturer")
        self._btn_close.clicked.connect(self._cloturer)
        hdr.addWidget(self._btn_close)

        self._btn_del = DangerButton("🗑")
        self._btn_del.setToolTip("Supprimer cette session d'inventaire")
        self._btn_del.setFixedWidth(38)
        self._btn_del.clicked.connect(self._delete_session)
        hdr.addWidget(self._btn_del)
        lay.addLayout(hdr)

        # ── Barre de pointage rapide (clavier / douchette) ──────────────
        scan_box = QFrame()
        scan_box.setStyleSheet("QFrame{background:white;border-radius:10px;border:1px solid #DDE3ED;}")
        sl = QVBoxLayout(scan_box)
        sl.setContentsMargins(14, 10, 14, 10)
        sl.setSpacing(6)

        srow = QHBoxLayout()
        lbl_s = QLabel("🔎 Pointage rapide (N° chèque) :")
        lbl_s.setStyleSheet("font-weight:600;color:#1A1A2E;border:none;")
        self._inp_scan = QLineEdit()
        self._inp_scan.setPlaceholderText("Saisissez ou scannez le N° de chèque (7 chiffres) puis Entrée…")
        self._inp_scan.setFixedHeight(36)
        self._inp_scan.setStyleSheet(
            "QLineEdit{border:2px solid #0F6E56;border-radius:7px;padding:0 12px;font-size:11pt;background:white;}"
        )
        self._inp_scan.returnPressed.connect(self._on_scan)
        self._btn_scan = PrimaryButton("Pointer ↵")
        self._btn_scan.setFixedHeight(36)
        self._btn_scan.clicked.connect(self._on_scan)
        srow.addWidget(lbl_s)
        srow.addWidget(self._inp_scan, 1)
        srow.addWidget(self._btn_scan)
        sl.addLayout(srow)

        self._lbl_feedback = QLabel("Créez ou sélectionnez une session d'inventaire pour commencer le pointage.")
        self._lbl_feedback.setWordWrap(True)
        self._lbl_feedback.setStyleSheet("color:#666;font-size:9pt;border:none;padding:2px 4px;")
        sl.addWidget(self._lbl_feedback)
        lay.addWidget(scan_box)

        # ── KPIs live ───────────────────────────────────────────────────
        krow = QHBoxLayout()
        krow.setSpacing(10)
        self._k_present  = KpiCard("✅ Présents (conformes)", "0", "", C_GREEN)
        self._k_manquant = KpiCard("❌ Manquants (restants)", "0", "", C_RED)
        self._k_mal      = KpiCard("🔀 Mal classés",          "0", "", C_AMBER)
        self._k_inconnu  = KpiCard("🆕 Inconnus en base",     "0", "", "#534AB7")
        for k in (self._k_present, self._k_manquant, self._k_mal, self._k_inconnu):
            krow.addWidget(k)
        lay.addLayout(krow)

        # ── Filtre & tableau ────────────────────────────────────────────
        frow = QHBoxLayout()
        self._cmb_filtre = QComboBox()
        self._cmb_filtre.setFixedHeight(32)
        self._cmb_filtre.addItem("Toutes les lignes", "tous")
        self._cmb_filtre.addItem("❌ Manquants uniquement", "attendu")
        self._cmb_filtre.addItem("✅ Présents uniquement", "present")
        self._cmb_filtre.addItem("🔀 Mal classés uniquement", "mal_classe")
        self._cmb_filtre.addItem("🆕 Inconnus uniquement", "inconnu")
        self._cmb_filtre.currentIndexChanged.connect(self._load_lignes)
        frow.addWidget(QLabel("Afficher :"))
        frow.addWidget(self._cmb_filtre)
        frow.addStretch()
        self._lbl_session_info = QLabel("")
        self._lbl_session_info.setStyleSheet("color:#666;font-size:9pt;")
        frow.addWidget(self._lbl_session_info)
        lay.addLayout(frow)

        self._tbl = StyledTable([
            "Statut", "N° Chèque", "Dossier", "Débiteur", "Banque",
            "Montant", "Empl. attendu", "Pointé le", "Observation"
        ])
        self._tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tbl.customContextMenuRequested.connect(self._on_context_menu)
        self._tbl.row_double_clicked.connect(self._on_double_click)
        lay.addWidget(self._tbl, 1)

    def refresh(self):
        cur = self._current_inv_id
        self._cmb_inv.blockSignals(True)
        self._cmb_inv.clear()
        invs = dao.list_inventaires(50)
        for inv in invs:
            badge = "🔒 " if inv.get("statut") == "cloture" else "🟢 "
            self._cmb_inv.addItem(f"{badge}INV-{inv['id']:04d} · {inv['nom']}", inv["id"])
        if cur is not None:
            idx = self._cmb_inv.findData(cur)
            if idx >= 0:
                self._cmb_inv.setCurrentIndex(idx)
        self._cmb_inv.blockSignals(False)
        self._on_session_changed()

    def _on_session_changed(self):
        inv_id = self._cmb_inv.currentData()
        self._current_inv_id = int(inv_id) if inv_id is not None else None
        has_inv = self._current_inv_id is not None
        inv = dao.get_inventaire(self._current_inv_id) if self._current_inv_id else None
        is_open = bool(inv and inv.get("statut") == "en_cours")

        self._inp_scan.setEnabled(is_open)
        self._btn_scan.setEnabled(is_open)
        self._btn_pv.setEnabled(has_inv)
        self._btn_close.setEnabled(is_open)
        self._btn_del.setEnabled(has_inv)

        if not inv:
            self._lbl_session_info.setText("Aucune session d'inventaire.")
            self._tbl.load_rows([], [])
            self._k_present.update_value("0", "")
            self._k_manquant.update_value("0", "")
            self._k_mal.update_value("0", "")
            self._k_inconnu.update_value("0", "")
            return

        self._lbl_session_info.setText(
            f"Périmètre : {inv.get('scope_type')} ({inv.get('scope_valeur') or 'Tous'}) · "
            f"Agent : {inv.get('agent_nom') or '—'} · "
            f"Statut : {'Clôturé' if inv.get('statut') == 'cloture' else 'En cours'}"
        )
        self._load_lignes()

    def _load_lignes(self):
        if self._current_inv_id is None:
            return
        st = dao.get_inventaire_stats(self._current_inv_id)
        self._k_present.update_value(
            f"{st['present_nb']} / {st['attendus']}",
            f"Conformité {st['taux_conformite']:.1f} % · {fmt_money(st['present_mt'])}",
        )
        self._k_manquant.update_value(str(st["manquant_nb"]), fmt_money(st["manquant_mt"]))
        self._k_mal.update_value(str(st["mal_classe_nb"]), fmt_money(st["mal_classe_mt"]))
        self._k_inconnu.update_value(str(st["inconnu_nb"]), "absents de la base")

        filtre = str(self._cmb_filtre.currentData() or "tous")
        lignes = dao.list_inventaire_lignes(self._current_inv_id, filtre=filtre)
        rows = []
        for l in lignes:
            lbl, _, _ = STATUT_BADGE.get(l["statut_ligne"], (l["statut_ligne"], "#555", "#FFF"))
            rows.append({
                **l,
                "statut_disp": lbl,
                "montant_fmt": fmt_money(l["montant"]) if l.get("montant") else "—",
                "scanned_fmt": fmt_dt(l.get("scanned_at")) if l.get("scanned_at") else "—",
            })
        keys = [
            "statut_disp", "numero_scanne", "numero_dossier", "raison_sociale",
            "banque", "montant_fmt", "emplacement_attendu", "scanned_fmt", "notes",
        ]
        self._tbl.load_rows(rows, keys)
        for r_idx, row in enumerate(rows):
            _, fg, bg = STATUT_BADGE.get(row["statut_ligne"], ("", "#555", "#FFF"))
            it = self._tbl.item(r_idx, 0)
            if it:
                it.setForeground(QBrush(QColor(fg)))
                it.setBackground(QBrush(QColor(bg)))

    def _new_inventaire(self):
        dlg = NewInventaireDialog(self)
        if dlg.exec() and dlg.created_id:
            self._current_inv_id = dlg.created_id
            self.refresh()
            self._inp_scan.setFocus()

    def _on_scan(self):
        if self._current_inv_id is None:
            return
        raw = self._inp_scan.text().strip()
        if not raw:
            return
        try:
            res = dao.scan_inventaire_cheque(self._current_inv_id, raw)
            colors = {
                "present":      ("#0F6E56", "#E1F5EE"),
                "deja_present": ("#185FA5", "#E6F1FB"),
                "mal_classe":   ("#854F0B", "#FAEEDA"),
                "inconnu":      ("#534AB7", "#EEEDFE"),
            }
            fg, bg = colors.get(res["status"], ("#333", "#F5F6FA"))
            self._lbl_feedback.setText(res["message"])
            self._lbl_feedback.setStyleSheet(
                f"background:{bg};color:{fg};font-weight:600;font-size:9.5pt;"
                "border-radius:6px;padding:6px 10px;border:none;"
            )
            self._inp_scan.clear()
            self._inp_scan.setFocus()
            self._load_lignes()
        except Exception as e:
            QMessageBox.warning(self, "Pointage", str(e))

    def _on_context_menu(self, pos):
        row = self._tbl.selected_row_data()
        if not isinstance(row, dict) or not row.get("id") or self._current_inv_id is None:
            return
        inv = dao.get_inventaire(self._current_inv_id)
        is_open = bool(inv and inv.get("statut") == "en_cours")
        menu = QMenu(self)
        if is_open and row.get("statut_ligne") == "attendu":
            menu.addAction("✅ Pointer manuellement PRÉSENT", lambda: self._mark_present(int(row["id"])))
        if is_open and row.get("statut_ligne") == "mal_classe" and inv and inv.get("scope_type") == "emplacement":
            menu.addAction(
                f"📍 Corriger l'emplacement en base → {inv.get('scope_valeur')}",
                lambda: self._fix_emplacement(int(row["id"])),
            )
        if row.get("dossier_id"):
            menu.addAction("📂 Ouvrir la fiche dossier", lambda: self._open_dossier(int(row["dossier_id"])))
        if menu.actions():
            menu.exec(self._tbl.viewport().mapToGlobal(pos))

    def _on_double_click(self, row: dict):
        if isinstance(row, dict) and row.get("dossier_id"):
            self._open_dossier(int(row["dossier_id"]))

    def _mark_present(self, ligne_id: int):
        dao.marquer_ligne_inventaire_present(ligne_id)
        self._load_lignes()

    def _fix_emplacement(self, ligne_id: int):
        if self._current_inv_id is None:
            return
        try:
            new_e = dao.corriger_emplacement_inventaire(self._current_inv_id, ligne_id)
            self._lbl_feedback.setText(f"✅ Emplacement mis à jour en base → {new_e}")
            self._load_lignes()
        except Exception as e:
            QMessageBox.warning(self, "Correction", str(e))

    def _open_dossier(self, dossier_id: int):
        from ui.dialogs.detail_dialog import DetailDialog
        dlg = DetailDialog(dossier_id, self)
        dlg.exec()
        self._load_lignes()

    def _preview_pv(self):
        if self._current_inv_id is None:
            return
        try:
            from reports.pdf_generator import build_pv_inventaire_html
            from reports.attestation_generator import print_preview_attestation
            html = build_pv_inventaire_html(self._current_inv_id)
            print_preview_attestation(
                self, html, title=f"Aperçu — PV d'inventaire INV-{self._current_inv_id:04d}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Erreur PV", str(e))

    def _cloturer(self):
        if self._current_inv_id is None:
            return
        st = dao.get_inventaire_stats(self._current_inv_id)
        rep = QMessageBox.question(
            self, "Clôturer l'inventaire",
            f"Clôturer cette session d'inventaire ?\n\n"
            f"• Présents : {st['present_nb']} / {st['attendus']} ({st['taux_conformite']:.1f} %)\n"
            f"• Manquants : {st['manquant_nb']}\n"
            f"• Mal classés : {st['mal_classe_nb']}\n"
            f"• Inconnus : {st['inconnu_nb']}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if rep == QMessageBox.StandardButton.Yes:
            dao.cloturer_inventaire(self._current_inv_id)
            self.refresh()

    def _delete_session(self):
        if self._current_inv_id is None:
            return
        rep = QMessageBox.question(
            self, "Supprimer l'inventaire",
            f"Supprimer définitivement la session INV-{self._current_inv_id:04d} ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if rep == QMessageBox.StandardButton.Yes:
            dao.delete_inventaire(self._current_inv_id)
            self._current_inv_id = None
            self.refresh()

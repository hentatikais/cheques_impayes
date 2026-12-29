"""
ui/tabs/parametres_tab.py
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QFormLayout, QLineEdit, QDoubleSpinBox, QSpinBox,
    QMessageBox, QTabWidget, QComboBox, QTextEdit
)
from PySide6.QtGui import QFont
from PySide6.QtCore import Qt
from ui.font_helper import sans as _F
import core.dao as dao
from ui.widgets import PrimaryButton, SecondaryButton, SectionTitle, CardWithTitle


class ParametresTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")
        
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        
        self._tabs = QTabWidget()
        self._tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #DDE3ED; background: white; border-radius: 8px; top: -1px; }
            QTabBar::tab { background: #E1E5ED; color: #555; padding: 10px 24px; 
                           border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 4px; }
            QTabBar::tab:selected { background: white; color: #1A1A2E; font-weight: bold; border: 1px solid #DDE3ED; border-bottom-color: white; }
        """)
        
        # 1. Général
        self._general = GeneralParamsTab()
        self._tabs.addTab(self._general, "⚙️ Général")
        
        # 2. Agents
        self._agents = AgentsTab()
        self._tabs.addTab(self._agents, "👥 Agents & Sécurité")
        
        # 3. Emplacements
        self._emplacements = EmplacementsTab()
        self._tabs.addTab(self._emplacements, "📍 Emplacements")
        
        # 4. Sauvegarde
        self._backup = SauvegardeTab()
        self._tabs.addTab(self._backup, "💾 Sauvegarde")

        # 5. Sociétés émettrices & En-têtes Attestations (FR / AR)
        self._attestation_hdr = AttestationHeaderTab()
        self._tabs.addTab(self._attestation_hdr, "🏢 Sociétés & En-têtes")

        # 6. Journal d'audit
        self._audit = AuditLogTab()
        self._tabs.addTab(self._audit, "📜 Journal d'audit")
        
        lay.addWidget(self._tabs)

    def refresh(self):
        self._general.refresh()
        self._agents.refresh()
        self._emplacements.refresh()
        self._backup._load_list()
        self._attestation_hdr.refresh()
        self._audit.refresh()


class GeneralParamsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        scroll.setWidget(container)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0,0,0,0)
        lay.addWidget(scroll)

        root = QVBoxLayout(container)
        root.setContentsMargins(24,20,24,20)
        root.setSpacing(16)

        # ── Société ──────────────────────────────────────────────────────
        card_soc = CardWithTitle("Informations société")
        soc_body = card_soc.body()
        form_soc = QFormLayout()
        form_soc.setSpacing(10)
        self._rs  = QLineEdit()
        self._mf  = QLineEdit()
        self._pfx = QLineEdit()
        self._pfx.setPlaceholderText("CI")
        for lbl, w in [("Raison sociale",self._rs),("Matricule fiscal",self._mf),("Préfixe dossier",self._pfx)]:
            form_soc.addRow(lbl, w)
        soc_body.addLayout(form_soc)
        root.addWidget(card_soc)

        # ── Taux BCT ─────────────────────────────────────────────────────
        card_taux = CardWithTitle("Taux légaux BCT")
        taux_body = card_taux.body()
        form_taux = QFormLayout()
        form_taux.setSpacing(10)
        self._taux     = QDoubleSpinBox(); self._taux.setRange(0,50); self._taux.setDecimals(2); self._taux.setSuffix(" %")
        self._frais_bq = QDoubleSpinBox(); self._frais_bq.setRange(0,500); self._frais_bq.setDecimals(3); self._frais_bq.setSuffix(" DT")
        self._frais_src = QDoubleSpinBox(); self._frais_src.setRange(0,1000); self._frais_src.setDecimals(3); self._frais_src.setSuffix(" DT")
        for lbl, w in [
            ("Taux intérêt légal", self._taux),
            ("Frais bancaires retour défaut", self._frais_bq),
            ("Frais dossier SRC par défaut", self._frais_src)
        ]:
            form_taux.addRow(lbl, w)
        taux_body.addLayout(form_taux)
        root.addWidget(card_taux)

        # ── Sociétés & Tribunaux ──────────────────────────────────────────
        card_lists = CardWithTitle("Sociétés & Tribunaux")
        lists_body = card_lists.body()
        form_lists = QFormLayout()
        form_lists.setSpacing(10)
        self._soc_rec = QTextEdit()
        self._soc_rec.setPlaceholderText("Une société par ligne...")
        self._soc_rec.setMaximumHeight(80)
        self._trib_comp = QTextEdit()
        self._trib_comp.setPlaceholderText("Un tribunal par ligne...")
        self._trib_comp.setMaximumHeight(80)
        for lbl, w in [
            ("Sociétés de recouvrement", self._soc_rec),
            ("Tribunaux compétents", self._trib_comp)
        ]:
            form_lists.addRow(lbl, w)
        lists_body.addLayout(form_lists)
        root.addWidget(card_lists)

        # ── Délais ───────────────────────────────────────────────────────
        card_del = CardWithTitle("Délais de relance (jours)")
        del_body = card_del.body()
        form_del = QFormLayout()
        form_del.setSpacing(10)
        self._d_rel1 = QSpinBox(); self._d_rel1.setRange(1,30)
        self._d_mdm1 = QSpinBox(); self._d_mdm1.setRange(1,60)
        self._d_mdm2 = QSpinBox(); self._d_mdm2.setRange(1,90)
        self._d_src  = QSpinBox(); self._d_src.setRange(1,180)
        self._d_jud  = QSpinBox(); self._d_jud.setRange(1,365)
        for lbl, w in [
            ("1ère relance",self._d_rel1),("1ère MDM",self._d_mdm1),
            ("2ème MDM",self._d_mdm2),("Passage SRC",self._d_src),
            ("Judiciaire",self._d_jud),
        ]:
            form_del.addRow(lbl, w)
        del_body.addLayout(form_del)
        root.addWidget(card_del)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_save = PrimaryButton("💾 Enregistrer")
        btn_save.clicked.connect(self._save)
        btn_row.addWidget(btn_save)
        root.addLayout(btn_row)
        root.addStretch()

    def refresh(self):
        try:
            p = dao.get_all_params()
            self._rs.setText(p.get("raison_sociale_societe",""))
            self._mf.setText(p.get("matricule_fiscal",""))
            self._pfx.setText(p.get("prefix_dossier_defaut","CI"))
            self._taux.setValue(float(p.get("taux_interet_legal",8)))
            self._frais_bq.setValue(float(p.get("frais_bancaires_defaut", 10)))
            
            try: self._frais_src.setValue(float(p.get("frais_src_defaut", 0)))
            except Exception: self._frais_src.setValue(0.0)
            
            self._soc_rec.setPlainText(p.get("societes_recouvrement",""))
            self._trib_comp.setPlainText(p.get("tribunaux_competents",""))
            
            self._d_rel1.setValue(int(p.get("delai_relance1",3)))
            self._d_mdm1.setValue(int(p.get("delai_mdm1",15)))
            self._d_mdm2.setValue(int(p.get("delai_mdm2",30)))
            self._d_src.setValue(int(p.get("delai_src",45)))
            self._d_jud.setValue(int(p.get("delai_judiciaire",90)))
        except Exception: pass

    def _save(self):
        try:
            vals = {
                "raison_sociale_societe": self._rs.text(),
                "matricule_fiscal":       self._mf.text(),
                "prefix_dossier_defaut":  self._pfx.text() or "CI",
                "taux_interet_legal":     str(self._taux.value()),
                "frais_bancaires_defaut": str(self._frais_bq.value()),
                "frais_src_defaut":       str(self._frais_src.value()),
                "societes_recouvrement":  self._soc_rec.toPlainText().strip(),
                "tribunaux_competents":   self._trib_comp.toPlainText().strip(),
                "delai_relance1":         str(self._d_rel1.value()),
                "delai_mdm1":             str(self._d_mdm1.value()),
                "delai_mdm2":             str(self._d_mdm2.value()),
                "delai_src":              str(self._d_src.value()),
                "delai_judiciaire":       str(self._d_jud.value()),
            }
            for k, v in vals.items(): dao.set_param(k, v)
            QMessageBox.information(self, "Succès", "Paramètres enregistrés.")
        except Exception as e: QMessageBox.critical(self, "Erreur", str(e))


class AgentsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(16)

        card = CardWithTitle("👥 Gestion des agents et sécurité")
        body = card.body()
        
        # Ajout
        add_lay = QHBoxLayout()
        self._new_name = QLineEdit()
        self._new_name.setPlaceholderText("Nom...")
        self._new_name.setFixedWidth(120)
        
        self._new_pass = QLineEdit()
        self._new_pass.setPlaceholderText("Mot de passe...")
        self._new_pass.setFixedWidth(120)
        
        self._new_role = QComboBox()
        self._new_role.addItems(["agent", "admin"])
        self._new_role.setFixedWidth(100)
        
        btn_add = PrimaryButton("+ Ajouter")
        btn_add.clicked.connect(self._add_agent)
        
        add_lay.addWidget(QLabel("Nouveau :"))
        add_lay.addWidget(self._new_name)
        add_lay.addWidget(self._new_pass)
        add_lay.addWidget(self._new_role)
        add_lay.addStretch()
        add_lay.addWidget(btn_add)
        body.addLayout(add_lay)

        from ui.widgets import StyledTable
        self._tbl = StyledTable(["Nom", "Rôle", "Statut", "Actions"])
        self._tbl.set_col_keys(["nom", "role", "actif_fmt", "id"])
        self._tbl.setFixedHeight(350)
        body.addWidget(self._tbl)
        
        btns = QHBoxLayout()
        btn_edit = SecondaryButton("✏️ Modifier / Mot de passe")
        btn_edit.clicked.connect(self._edit_agent)
        btn_del = SecondaryButton("🗑 Supprimer")
        btn_del.clicked.connect(self._delete_agent)
        btns.addWidget(btn_edit)
        btns.addStretch()
        btns.addWidget(btn_del)
        body.addLayout(btns)
        
        lay.addWidget(card)
        lay.addStretch()

    def refresh(self):
        agents = dao.list_agents()
        for a in agents:
            a["actif_fmt"] = "✅ Actif" if a["actif"] else "❌ Inactif"
        self._tbl.load_rows(agents, ["nom", "role", "actif_fmt"])

    def _add_agent(self):
        nom = self._new_name.text().strip()
        pwd = self._new_pass.text().strip()
        role = self._new_role.currentText()
        if not nom: return
        try:
            dao.create_agent(nom, pwd, role)
            self._new_name.clear()
            self._new_pass.clear()
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _edit_agent(self):
        row = self._tbl.selected_row_data()
        if not row: return
        
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QComboBox, QLineEdit
        dlg = QDialog(self); dlg.setWindowTitle(f"Modifier {row['nom']}")
        lay = QVBoxLayout(dlg); form = QFormLayout()
        
        txt_nom = QLineEdit(row["nom"])
        txt_pass = QLineEdit(row.get("password", ""))
        cmb_role = QComboBox(); cmb_role.addItems(["agent", "admin"]); cmb_role.setCurrentText(row["role"])
        cmb_stat = QComboBox(); cmb_stat.addItem("Actif", 1); cmb_stat.addItem("Inactif", 0); cmb_stat.setCurrentIndex(0 if row["actif"] else 1)
        
        form.addRow("Nom :", txt_nom)
        form.addRow("Mot de passe :", txt_pass)
        form.addRow("Rôle :", cmb_role)
        form.addRow("Statut :", cmb_stat)
        lay.addLayout(form)
        
        btn = PrimaryButton("Enregistrer")
        btn.clicked.connect(dlg.accept)
        lay.addWidget(btn)
        
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                dao.update_agent(row["id"], {
                    "nom": txt_nom.text().strip(),
                    "password": txt_pass.text().strip(),
                    "role": cmb_role.currentText(),
                    "actif": cmb_stat.currentData()
                })
                self.refresh()
            except Exception as e: QMessageBox.critical(self, "Erreur", str(e))

    def _delete_agent(self):
        row = self._tbl.selected_row_data()
        if not row: return
        if QMessageBox.question(self, "Confirmer", f"Supprimer l'agent '{row['nom']}' ?") == QMessageBox.StandardButton.Yes:
            dao.delete_agent(row["id"])
            self.refresh()


class EmplacementsTab(QWidget):
    """Section de paramétrage des emplacements physiques."""
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        card = CardWithTitle("📍 Gestion des emplacements physiques")
        body = card.body()

        top = QHBoxLayout()
        self._new_name = QLineEdit()
        self._new_name.setPlaceholderText("Nouveau nom (ex: Archives, Bureau 2...)")
        self._new_name.setFixedHeight(34)
        btn_add = PrimaryButton("+ Ajouter")
        btn_add.clicked.connect(self._add_loc)
        top.addWidget(self._new_name, 1)
        top.addWidget(btn_add)
        body.addLayout(top)

        from ui.widgets import StyledTable
        self._tbl = StyledTable(["ID", "Nom de l'emplacement"])
        self._tbl.set_col_keys(["id", "nom"])
        self._tbl.setFixedHeight(300)
        body.addWidget(self._tbl)

        btns = QHBoxLayout()
        btn_edit = SecondaryButton("✏️ Modifier")
        btn_edit.clicked.connect(self._edit_loc)
        btn_del = SecondaryButton("🗑 Supprimer")
        btn_del.clicked.connect(self._delete_loc)
        btns.addStretch()
        btns.addWidget(btn_edit)
        btns.addWidget(btn_del)
        body.addLayout(btns)

        lay.addWidget(card)
        lay.addStretch()
        self.refresh()

    def refresh(self):
        locs = dao.list_emplacements()
        self._tbl.load_rows(locs, ["id", "nom"])

    def _add_loc(self):
        nom = self._new_name.text().strip()
        if not nom: return
        try:
            dao.add_emplacement(nom)
            self._new_name.clear()
            self.refresh()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _delete_loc(self):
        row = self._tbl.selected_row_data()
        if not row: return
        if QMessageBox.question(self, "Confirmer", f"Supprimer l'emplacement '{row['nom']}' ?") == QMessageBox.StandardButton.Yes:
            dao.delete_emplacement(row["id"])
            self.refresh()

    def _edit_loc(self):
        row = self._tbl.selected_row_data()
        if not row: return
        from PySide6.QtWidgets import QInputDialog
        new_nom, ok = QInputDialog.getText(self, "Modifier l'emplacement", "Nom :", text=row['nom'])
        if ok and new_nom.strip():
            try:
                dao.update_emplacement(row["id"], new_nom.strip())
                self.refresh()
            except Exception as e:
                QMessageBox.critical(self, "Erreur", str(e))


class SauvegardeTab(QWidget):
    """Section sauvegarde intégrée dans les paramètres."""
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        card = CardWithTitle("💾 Sauvegardes de la base de données")
        body = card.body()

        # Info
        info = QLabel(
            "Les sauvegardes sont créées dans le dossier <b>backups/</b> "
            "à côté de cheques.db. Chaque sauvegarde est un fichier "
            "SQLite autonome restaurable en 1 clic."
        )
        info.setWordWrap(True)
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setStyleSheet("color:#555; font-size:9pt; border:none;")
        body.addWidget(info)

        # Boutons
        btn_row = QHBoxLayout()
        btn_now  = PrimaryButton("💾 Sauvegarder maintenant")
        btn_fts  = SecondaryButton("🔍 Reconstruire index FTS")
        btn_row.addWidget(btn_now)
        btn_row.addWidget(btn_fts)
        btn_row.addStretch()
        body.addLayout(btn_row)

        # Liste sauvegardes
        from ui.widgets import StyledTable
        self._tbl = StyledTable(["Nom", "Date", "Taille"])
        self._tbl.set_col_keys(["name","date","size_ko"])
        self._tbl.setColumnWidth(0, 280)
        self._tbl.setColumnWidth(1, 130)
        self._tbl.setFixedHeight(200)
        body.addWidget(self._tbl)

        btn_restore = SecondaryButton("↩ Restaurer sélection")
        body.addWidget(btn_restore)

        lay.addWidget(card)

        # ── Carte Audit de cohérence & Maintenance ───────────────────────
        card_audit = CardWithTitle("🔍 Audit de cohérence & Maintenance des données")
        ab = card_audit.body()
        a_btns = QHBoxLayout()
        btn_audit = PrimaryButton("🔍 Lancer l'audit de cohérence")
        btn_fix = SecondaryButton("🔧 Réparer statuts incohérents")
        btn_norm = SecondaryButton("🧹 Normaliser anciens motifs Excel")
        a_btns.addWidget(btn_audit)
        a_btns.addWidget(btn_fix)
        a_btns.addWidget(btn_norm)
        a_btns.addStretch()
        ab.addLayout(a_btns)

        self._lbl_audit_res = QLabel("Cliquez sur « Lancer l'audit de cohérence » pour vérifier l'intégrité de la base.")
        self._lbl_audit_res.setWordWrap(True)
        self._lbl_audit_res.setStyleSheet(
            "background:#F8F9FA; border:1px solid #E5E7EB; border-radius:6px; padding:10px; color:#333; font-size:9pt;"
        )
        ab.addWidget(self._lbl_audit_res)
        lay.addWidget(card_audit)
        lay.addStretch()

        btn_now.clicked.connect(self._backup_now)
        btn_fts.clicked.connect(self._rebuild_fts)
        btn_restore.clicked.connect(self._restore)
        btn_audit.clicked.connect(self._run_audit)
        btn_fix.clicked.connect(self._fix_inconsistencies)
        btn_norm.clicked.connect(self._normalize_motifs)
        self._load_list()

    def _load_list(self):
        from core.database import list_backups
        baks = list_backups()
        for b in baks:
            b["size_ko"] = f"{b['size_ko']} Ko"
        self._tbl.load_rows(baks, ["name","date","size_ko"])

    def _backup_now(self):
        from core.database import backup
        try:
            p = backup("manuel")
            QMessageBox.information(self, "Sauvegarde", f"✅ Sauvegarde créée :\n{p.name}")
            self._load_list()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _rebuild_fts(self):
        from core.database import fts_rebuild
        try:
            fts_rebuild()
            QMessageBox.information(self, "FTS", "✅ Index de recherche reconstruit.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _restore(self):
        row = self._tbl.selected_row_data()
        if not row:
            QMessageBox.information(self, "Sélection", "Sélectionnez une sauvegarde.")
            return
        rep = QMessageBox.question(
            self, "Confirmation",
            f"Restaurer '{row.get('name')}'?\n\n"
            "L'état actuel de la base sera remplacé.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if rep == QMessageBox.StandardButton.Yes:
            from core.database import restore
            try:
                restore(row.get("path",""))
                QMessageBox.information(self, "Restauré",
                    "✅ Base restaurée. Relancez l'application.")
            except Exception as e:
                QMessageBox.critical(self, "Erreur", str(e))

    def _run_audit(self):
        try:
            a = dao.run_db_audit()
            ok_str = "✅ OK" if a["integrity_ok"] else f"⚠️ {a['integrity']}"
            lines = [
                f"<b>Intégrité SQLite :</b> {ok_str} &nbsp;·&nbsp; <b>Clés étrangères :</b> {a['fk_violations']} violation(s)",
                f"<b>Dossiers réglés avec chèques impayés :</b> {len(a['dos_regle_avec_imp'])}",
                f"<b>Dossiers actifs sans chèque impayé :</b> {len(a['dos_actifs_sans_imp'])}",
                f"<b>Écarts paiements vs chèques remboursés :</b> {len(a['ecarts_paiements'])}",
                f"<b>Doublons (N° chèque + Banque + Débiteur) :</b> {a['nb_doublons']}",
                f"<b>Anciens motifs Excel non standards :</b> {a['nb_legacy_motifs']} chèque(s)",
            ]
            self._lbl_audit_res.setText("<br>".join(lines))
        except Exception as e:
            QMessageBox.critical(self, "Erreur Audit", str(e))

    def _fix_inconsistencies(self):
        try:
            a = dao.run_db_audit()
            nb = len(a["dos_regle_avec_imp"]) + len(a["dos_actifs_sans_imp"])
            if nb == 0:
                QMessageBox.information(self, "Audit", "✅ Aucune incohérence de statut détectée.")
                self._run_audit()
                return
            rep = QMessageBox.question(
                self, "Réparer les statuts",
                f"{nb} dossier(s) présentent un statut incohérent avec leurs chèques.\n"
                "Une sauvegarde automatique sera créée avant la correction. Continuer ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if rep != QMessageBox.StandardButton.Yes:
                return
            from core.database import backup
            backup("pre_audit_fix")
            res = dao.fix_db_inconsistencies()
            self._load_list()
            self._run_audit()
            QMessageBox.information(
                self, "Réparation terminée",
                f"✅ {res['fixed_to_regle']} dossier(s) passés en réglé, "
                f"{res['fixed_to_impaye']} dossier(s) repassés en impayé.",
            )
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _normalize_motifs(self):
        try:
            prev = dao.preview_legacy_motifs()
            total = sum(x["count"] for x in prev)
            if total == 0:
                QMessageBox.information(self, "Motifs", "✅ Tous les motifs de refus sont déjà normalisés.")
                return
            sample = "\n".join(f"• {x['motif']} ({x['count']})" for x in prev[:8])
            rep = QMessageBox.question(
                self, "Normaliser les anciens motifs",
                f"{total} chèque(s) portent d'anciens libellés Excel non standards :\n\n{sample}\n\n"
                "Ces libellés seront transférés dans le champ Notes (sans perte d'information) "
                "et une sauvegarde automatique sera créée avant l'opération. Continuer ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if rep != QMessageBox.StandardButton.Yes:
                return
            from core.database import backup
            backup("pre_norm_motifs")
            n = dao.normalize_legacy_motifs()
            self._load_list()
            self._run_audit()
            QMessageBox.information(self, "Normalisation terminée", f"✅ {n} chèque(s) normalisé(s).")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))


class AttestationHeaderTab(QWidget):
    """Gestion des sociétés émettrices (chèques / attestations) et de leurs en-têtes FR & AR."""
    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QSplitter, QListWidget
        from ui.dialogs.attestation_dialog import AttestationHeaderEditor

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(10)

        info = QLabel(
            "Gérez ici les différentes <b>sociétés ayant versé les chèques</b> et émettrices "
            "des attestations de paiement (FR / AR). Chaque société dispose de son propre en-tête, "
            "ville, pied de page et logo."
        )
        info.setWordWrap(True)
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setStyleSheet("color:#555; font-size:9pt; border:none;")
        lay.addWidget(info)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Colonne gauche : liste des sociétés
        left = QWidget()
        left.setMinimumWidth(260)
        left.setMaximumWidth(340)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.setSpacing(8)

        lbl_list = QLabel("Sociétés enregistrées")
        lbl_list.setStyleSheet("font-weight:bold; color:#1A1A2E; font-size:10pt;")
        ll.addWidget(lbl_list)

        self._list = QListWidget()
        self._list.setStyleSheet("""
            QListWidget { border: 1px solid #DDE3ED; border-radius: 6px; background: white; font-size: 9.5pt; }
            QListWidget::item { padding: 8px 10px; border-bottom: 1px solid #F0F2F5; }
            QListWidget::item:selected { background: #E1F5EE; color: #0F6E56; font-weight: bold; }
        """)
        self._list.currentRowChanged.connect(self._on_selected)
        ll.addWidget(self._list, 1)

        btn_add = PrimaryButton("+ Nouvelle société")
        btn_add.setFixedHeight(32)
        btn_add.clicked.connect(self._add_societe)
        ll.addWidget(btn_add)

        row_btns = QHBoxLayout()
        btn_ren = SecondaryButton("✏️ Modifier")
        btn_ren.setFixedHeight(30)
        btn_ren.clicked.connect(self._rename_societe)
        btn_def = SecondaryButton("⭐ Par défaut")
        btn_def.setFixedHeight(30)
        btn_def.clicked.connect(self._set_default)
        row_btns.addWidget(btn_ren)
        row_btns.addWidget(btn_def)
        ll.addLayout(row_btns)

        btn_del = SecondaryButton("🗑 Supprimer")
        btn_del.setFixedHeight(30)
        btn_del.clicked.connect(self._delete_societe)
        ll.addWidget(btn_del)

        splitter.addWidget(left)

        # Colonne droite : éditeur d'en-tête de la société sélectionnée
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._editor = AttestationHeaderEditor()
        scroll.setWidget(self._editor)
        splitter.addWidget(scroll)
        splitter.setSizes([280, 720])
        lay.addWidget(splitter, 1)

        self._societes: list[dict] = []
        self.refresh()

    def refresh(self, select_id: int | None = None):
        current_id = select_id
        if current_id is None and 0 <= self._list.currentRow() < len(self._societes):
            current_id = self._societes[self._list.currentRow()]["id"]

        self._societes = dao.list_societes()
        self._list.blockSignals(True)
        self._list.clear()
        sel_row = 0
        for i, s in enumerate(self._societes):
            label = f"⭐ {s['nom']} (par défaut)" if s.get("est_defaut") else s["nom"]
            self._list.addItem(label)
            if current_id is not None and s["id"] == current_id:
                sel_row = i
        if self._societes:
            self._list.setCurrentRow(sel_row)
        self._list.blockSignals(False)
        self._on_selected(sel_row if self._societes else -1)

    def _on_selected(self, row: int):
        if 0 <= row < len(self._societes):
            soc = self._societes[row]
            self._editor.setEnabled(True)
            self._editor.set_societe(soc["id"], soc["nom"])
        else:
            self._editor.setEnabled(False)
            self._editor.set_societe(None, "")

    def _add_societe(self):
        from PySide6.QtWidgets import QDialog
        from ui.dialogs.societe_dialog import SocieteDialog
        dlg = SocieteDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            data = dlg.get_data()
            if data.get("matricule_fiscal"):
                mf = data["matricule_fiscal"]
                data["entete_fr_details"] = f"Identifiant unique / MF : {mf}"
                data["entete_ar_details"] = f"المعرف الوحيد / الجبائي : {mf}"
            new_id = dao.create_societe(data)
            self.refresh(select_id=new_id)
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _rename_societe(self):
        row = self._list.currentRow()
        if not (0 <= row < len(self._societes)):
            return
        soc = self._societes[row]
        from PySide6.QtWidgets import QDialog
        from ui.dialogs.societe_dialog import SocieteDialog
        dlg = SocieteDialog(societe_data=soc, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            dao.update_societe(soc["id"], dlg.get_data())
            self.refresh(select_id=soc["id"])
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _set_default(self):
        row = self._list.currentRow()
        if not (0 <= row < len(self._societes)):
            return
        soc = self._societes[row]
        try:
            dao.set_default_societe(soc["id"])
            self.refresh(select_id=soc["id"])
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _delete_societe(self):
        row = self._list.currentRow()
        if not (0 <= row < len(self._societes)):
            return
        soc = self._societes[row]
        if len(self._societes) <= 1:
            QMessageBox.warning(self, "Action impossible", "Au moins une société doit être conservée.")
            return
        rep = QMessageBox.question(
            self, "Supprimer la société",
            f"Supprimer « {soc['nom']} » ?\n\nLes dossiers liés resteront conservés (société remise à vide).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if rep == QMessageBox.StandardButton.Yes:
            try:
                dao.delete_societe(soc["id"])
                self.refresh()
            except Exception as e:
                QMessageBox.critical(self, "Erreur", str(e))


class AuditLogTab(QWidget):
    """Consultation et export du journal d'audit des opérations sensibles."""
    def __init__(self, parent=None):
        super().__init__(parent)
        from ui.widgets import StyledTable

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(10)

        bar = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("Rechercher (agent, dossier, montant, action)...")
        self._search.textChanged.connect(self.refresh)
        bar.addWidget(self._search, 1)

        self._cmb_act = QComboBox()
        self._cmb_act.addItem("Toutes les actions", None)
        for act in ("PAIEMENT_AJOUT", "PAIEMENT_SUPPR", "REMISE_CAISSE", "CHEQUE_MODIF", "CERTIFICAT_DELIVRE", "TRAITE_PROCEDURE", "CHEQUE_SUPPR", "DOSSIER_SUPPR", "AUDIT_CORRECTION", "INVENTAIRE", "SORTIE_SIGNATURE", "WORKFLOW_ETAPE"):
            self._cmb_act.addItem(act, act)
        self._cmb_act.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self._cmb_act)

        btn_exp = SecondaryButton("📤 Exporter Excel")
        btn_exp.clicked.connect(self._export)
        bar.addWidget(btn_exp)

        btn_ref = SecondaryButton("↻ Actualiser")
        btn_ref.clicked.connect(self.refresh)
        bar.addWidget(btn_ref)
        lay.addLayout(bar)

        self._tbl = StyledTable(["Date / Heure", "Agent", "Action", "Entité", "ID", "Détails"])
        lay.addWidget(self._tbl, 1)
        self._rows: list[dict] = []
        self.refresh()

    def refresh(self):
        try:
            self._rows = dao.list_audit_logs(
                limit=300,
                search=self._search.text().strip() or None,
                action=self._cmb_act.currentData(),
            )
            self._tbl.load_rows(
                self._rows,
                ["created_at", "agent_nom", "action", "entity_type", "entity_id", "details"],
            )
        except Exception:
            self._rows = []

    def _export(self):
        from core.export import export_rows_to_excel
        headers = ["Date / Heure", "Agent", "Action", "Entité", "ID", "Détails"]
        data = [
            [
                r.get("created_at") or "",
                r.get("agent_nom") or "",
                r.get("action") or "",
                r.get("entity_type") or "",
                r.get("entity_id") if r.get("entity_id") is not None else "",
                r.get("details") or "",
            ]
            for r in self._rows
        ]
        export_rows_to_excel(
            self, headers, data,
            default_filename="journal_audit.xlsx",
            sheet_title="Journal Audit",
        )

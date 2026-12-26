"""
ui/dialogs/bordereau_dialog.py — Gestion des bordereaux (Premium Version - 4 Tabs)
"""
from __future__ import annotations
import os
from datetime import date

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget,
    QWidget, QFormLayout, QLineEdit, QDoubleSpinBox, QTextEdit,
    QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
    QFrame, QAbstractItemView, QComboBox, QRadioButton, QStackedWidget,
    QTreeWidget, QTreeWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QLinearGradient, QBrush

import core.dao as dao
from ui.font_helper import sans as _F
from ui.widgets import (
    PrimaryButton, SecondaryButton, DangerButton, StyledTable,
    SectionTitle, fmt_dt, fmt_money, C_RED, C_AMBER
)

# ── Sélecteur Hiérarchique (Dossiers > Chèques) ──────────────────────────────

class HierarchicalSelector(QWidget):
    selection_changed = Signal(list) # Liste des dictionnaires de chèques sélectionnés

    def __init__(self, mode: str = "impaye", parent=None):
        """
        mode: 'impaye' (remise SRC), 'src' (irrécouvrables), 'interne' (mouvements)
        """
        super().__init__(parent)
        self._mode = mode
        self._updating_checks = False
        
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        top = QHBoxLayout()
        
        # Filtre de statut (uniquement en mode impayé)
        self._cmb_stat = QComboBox()
        self._cmb_stat.setFixedHeight(40)
        self._cmb_stat.setMinimumWidth(160)
        self._cmb_stat.setStyleSheet("""
            QComboBox { border: 2px solid #E2E8F0; border-radius: 12px; padding: 0 10px; background: white; }
            QComboBox::drop-down { border: none; }
        """)
        if mode == "impaye":
            stats = [("Tous Impayés", None), ("Impayé", "impaye"), ("1ère Relance", "relance1"), ("Mise en demeure", "mdm")]
        elif mode == "interne":
            stats = [("Tous éligibles", None), ("Impayé", "impaye"), ("1ère Relance", "relance1"), ("Mise en demeure", "mdm"), ("Irrécouvrable", "irrecouvrables")]
        else:
            stats = [("Tous", None), ("Impayé", "impaye"), ("En Recouvrement", "recouvrement"), ("Irrécouvrables", "irrecouvrables")]
        
        for lbl, val in stats:
            self._cmb_stat.addItem(lbl, val)
        self._cmb_stat.currentIndexChanged.connect(lambda: self._load())
        
        self._search = QLineEdit()
        self._search.setPlaceholderText("🔍 Filtrer par N°, débiteur ou emplacement…")
        self._search.setFixedHeight(40)
        self._search.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 12px; padding: 0 15px; background:white;")
        self._search.textChanged.connect(self._apply_filter)

        top.addWidget(self._cmb_stat)
        top.addWidget(self._search, 1)
        lay.addLayout(top)

        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["Dossier / Chèque", "Détails", "Montant"])
        self._tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self._tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._tree.setColumnWidth(0, 220)
        self._tree.setColumnWidth(1, 350)
        self._tree.setAlternatingRowColors(True)
        self._tree.setAnimated(True)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection) # On utilise les cases à cocher
        self._tree.setStyleSheet("""
            QTreeWidget { border: 1px solid #E2E8F0; border-radius: 12px; background: white; outline: none; }
            QTreeWidget::item { padding: 8px; border-bottom: 1px solid #F7FAFC; }
            QTreeWidget::indicator:unchecked { border: 2px solid #CBD5E0; border-radius: 4px; background: white; width: 16px; height: 16px; }
            QTreeWidget::indicator:checked { background: #3182CE; border: 2px solid #3182CE; border-radius: 4px; image: url(check_white.png); }
        """)
        self._tree.itemChanged.connect(self._on_item_changed)
        self._tree.itemExpanded.connect(self._on_item_expanded)
        self._tree.itemClicked.connect(self._on_item_clicked)
        lay.addWidget(self._tree, 1)

        self._lbl = QLabel("✨ 0 chèque(s) sélectionné(s)")
        self._lbl.setStyleSheet("color:#718096; font-size:9pt; font-weight:500;")
        lay.addWidget(self._lbl)

        self._load()

    def _load(self):
        statut = self._cmb_stat.currentData()
        try: 
            dossiers = dao.list_dossiers(statut=statut, limit=10000)
        except Exception: dossiers = []
        
        # Charger les totaux de chèques éligibles et numéros de chèques par dossier
        self._eligible_stats = {}
        try:
            if self._mode == "impaye":
                rows = dao.query("SELECT dossier_id, montant, numero_cheque, emplacement_physique FROM cheques WHERE is_src = 0 AND statut_cheque = 'impaye'")
            elif self._mode == "src":
                # On identifie les dossiers ayant au moins un chèque avec is_src = 1
                src_rows = dao.query("SELECT DISTINCT dossier_id FROM cheques WHERE is_src = 1")
                src_dossier_ids = [r["dossier_id"] for r in src_rows]
                if src_dossier_ids:
                    placeholders = ",".join("?" * len(src_dossier_ids))
                    rows = dao.query(f"SELECT dossier_id, montant, numero_cheque, emplacement_physique FROM cheques WHERE dossier_id IN ({placeholders}) AND statut_cheque != 'regle'", tuple(src_dossier_ids))
                else:
                    rows = []
            elif self._mode == "interne":
                rows = dao.query("SELECT dossier_id, montant, numero_cheque, emplacement_physique FROM cheques WHERE is_src = 0 AND statut_cheque != 'regle'")
            else:
                rows = []
            
            for r in rows:
                d_id = r["dossier_id"]
                stats = self._eligible_stats.setdefault(d_id, {"total_eligible": 0.0, "cheque_nums": [], "emplacements": []})
                stats["total_eligible"] += float(r["montant"] or 0)
                if r["numero_cheque"]:
                    stats["cheque_nums"].append(str(r["numero_cheque"]).strip().lower())
                if r["emplacement_physique"]:
                    stats["emplacements"].append(str(r["emplacement_physique"]).strip().lower())
        except Exception as e:
            pass

        # Filtrer les dossiers selon s'ils contiennent des chèques éligibles pour ce mode
        if self._mode == "impaye":
            dossiers = [d for d in dossiers if d.get("id") in self._eligible_stats and d.get("statut") not in ("recouvrement", "regle", "irrecouvrables")]
        elif self._mode == "interne":
            dossiers = [d for d in dossiers if d.get("id") in self._eligible_stats and d.get("statut") in ("impaye", "relance1", "mdm", "irrecouvrables")]
        else:
            dossiers = [d for d in dossiers if d.get("id") in self._eligible_stats]

        self._tree.blockSignals(True)
        self._tree.clear()
        for d in dossiers:
            parent = QTreeWidgetItem(self._tree)
            parent.setText(0, f"Dossier {d.get('numero_dossier','—')}")
            parent.setText(1, d.get('raison_sociale','—'))
            font = parent.font(1)
            font.setBold(True)
            parent.setFont(1, font)
            
            d_id = d.get("id")
            eligible_amt = self._eligible_stats[d_id]["total_eligible"]
            parent.setText(2, fmt_money(eligible_amt))
            parent.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            parent.setData(0, Qt.ItemDataRole.UserRole, {"type": "dossier", "id": d_id})
            parent.setCheckState(0, Qt.CheckState.Unchecked)
            parent.setFlags(parent.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            
            # Ajout d'un item fictif pour permettre l'expansion
            dummy = QTreeWidgetItem(parent)
            dummy.setText(0, "Chargement...")
            
        self._tree.blockSignals(False)
        self._apply_filter(self._search.text())

    def _on_item_expanded(self, item):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data and data.get("type") == "dossier":
            # Si on a encore le dummy item, on charge les vrais chèques
            if item.childCount() == 1 and item.child(0).text(0) == "Chargement...":
                item.removeChild(item.child(0))
                self._load_cheques(item, data["id"])

    def _load_cheques(self, parent_item, dossier_id):
        try: cheques = dao.list_cheques(dossier_id)
        except Exception: cheques = []
        
        self._tree.blockSignals(True)
        parent_state = parent_item.checkState(0)
        for c in cheques:
            # En mode 'impaye' ou 'interne', on ne montre que les chèques non encore en SRC
            if self._mode in ("impaye", "interne"):
                if c.get("is_src") == 1: continue
                # En mode remise SRC pure, on s'assure que le chèque est bien impayé
                if self._mode == "impaye" and c.get("statut_cheque") != "impaye": continue
                # En mode interne, on exclut les chèques réglés
                if self._mode == "interne" and c.get("statut_cheque") == "regle": continue
            
            # En mode 'src', on montre tous les chèques non réglés (les chèques en SRC et ceux encore au bureau)
            if self._mode == "src":
                if c.get("statut_cheque") == "regle": continue

            child = QTreeWidgetItem(parent_item)
            child.setText(0, f"Chèque {c.get('numero_cheque','—')}")
            child.setText(1, f"{c.get('banque','—')} · {fmt_dt(c.get('date_cheque'))}")
            child.setText(2, fmt_money(c.get('montant', 0)))
            child.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            
            # On enrichit les données du chèque avec les infos du dossier pour le bordereau
            c_full = c.copy()
            c_full["numero_dossier"] = parent_item.text(0).replace("Dossier ", "")
            c_full["raison_sociale"] = parent_item.text(1).replace("<b>", "").replace("</b>", "")
            
            child.setData(0, Qt.ItemDataRole.UserRole, {"type": "cheque", "data": c_full})
            child.setCheckState(0, parent_state)
            child.setFlags(child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        self._tree.blockSignals(False)

    def _on_item_changed(self, item, column):
        if self._updating_checks: return
        
        if getattr(self, "_programmatic_change", False):
            self._programmatic_change = False
        else:
            self._checkbox_clicked = True

        self._updating_checks = True
        
        state = item.checkState(0)
        data = item.data(0, Qt.ItemDataRole.UserRole)
        
        # Si c'est un dossier, on synchronise les enfants
        if data and data.get("type") == "dossier":
            if state in (Qt.CheckState.Checked, Qt.CheckState.Unchecked):
                for i in range(item.childCount()):
                    item.child(i).setCheckState(0, state)
        
        # Si c'est un chèque, on recalcule le statut du dossier parent
        elif data and data.get("type") == "cheque":
            parent = item.parent()
            if parent:
                checked_count = 0
                unchecked_count = 0
                total_children = 0
                for i in range(parent.childCount()):
                    child = parent.child(i)
                    c_data = child.data(0, Qt.ItemDataRole.UserRole)
                    if c_data and c_data.get("type") == "cheque":
                        total_children += 1
                        if child.checkState(0) == Qt.CheckState.Checked:
                            checked_count += 1
                        elif child.checkState(0) == Qt.CheckState.Unchecked:
                            unchecked_count += 1
                
                parent_state = Qt.CheckState.Unchecked
                if checked_count == total_children:
                    parent_state = Qt.CheckState.Checked
                elif checked_count > 0:
                    parent_state = Qt.CheckState.PartiallyChecked
                
                parent.setCheckState(0, parent_state)
        
        self._updating_checks = False
        self._emit_selection()

    def _on_item_clicked(self, item, column):
        if getattr(self, "_checkbox_clicked", False):
            self._checkbox_clicked = False
            return
        if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            state = item.checkState(0)
            new_state = Qt.CheckState.Unchecked if state == Qt.CheckState.Checked else Qt.CheckState.Checked
            self._programmatic_change = True
            item.setCheckState(0, new_state)

    def _apply_filter(self, text):
        text = text.lower().strip()
        for i in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(i)
            if item is None:
                continue
            data = item.data(0, Qt.ItemDataRole.UserRole)
            d_id = data.get("id") if data else None
            
            match_dossier = text in item.text(0).lower()
            match_debtor = text in item.text(1).lower()
            match_cheque = False
            match_emplacement = False
            
            if d_id and hasattr(self, "_eligible_stats") and d_id in self._eligible_stats:
                cheque_nums = self._eligible_stats[d_id]["cheque_nums"]
                match_cheque = any(text in num for num in cheque_nums)
                emplacements = self._eligible_stats[d_id].get("emplacements", [])
                match_emplacement = any(text in emp for emp in emplacements)
                
            visible = match_dossier or match_debtor or match_cheque or match_emplacement
            item.setHidden(not visible)

    def _emit_selection(self):
        selected_chqs = []
        for i in range(self._tree.topLevelItemCount()):
            parent = self._tree.topLevelItem(i)
            if parent is None:
                continue
            first_child = parent.child(0) if parent.childCount() > 0 else None
            # Si le dossier est chargé, on prend les enfants cochés
            if first_child is not None and first_child.text(0) != "Chargement...":
                for j in range(parent.childCount()):
                    child = parent.child(j)
                    if child is not None and child.checkState(0) == Qt.CheckState.Checked:
                        c_data = child.data(0, Qt.ItemDataRole.UserRole)
                        if c_data and c_data.get("type") == "cheque":
                            selected_chqs.append(c_data["data"])
            elif parent.checkState(0) == Qt.CheckState.Checked:
                # Dossier coché mais non déployé -> on doit charger ses chèques pour les inclure
                p_data = parent.data(0, Qt.ItemDataRole.UserRole)
                d_id = p_data["id"] if isinstance(p_data, dict) else None
                if d_id is None:
                    continue
                try: 
                    chqs = dao.list_cheques(d_id)
                    for c in chqs:
                        if self._mode in ("impaye", "interne"):
                            if c.get("is_src") == 1: continue
                            if self._mode == "impaye" and c.get("statut_cheque") != "impaye": continue
                            if self._mode == "interne" and c.get("statut_cheque") == "regle": continue
                        if self._mode == "src":
                            if c.get("statut_cheque") == "regle": continue
                        c_full = c.copy()
                        c_full["numero_dossier"] = parent.text(0).replace("Dossier ", "")
                        c_full["raison_sociale"] = parent.text(1).replace("<b>", "").replace("</b>", "")
                        selected_chqs.append(c_full)
                except Exception: pass
                
        self._last_selected = selected_chqs
        self._lbl.setText(f"✨ {len(selected_chqs)} chèque(s) sélectionné(s)")
        self.selection_changed.emit(selected_chqs)

    def selected_items(self) -> list[dict]:
        return list(getattr(self, "_last_selected", []))

# ── Aperçu récapitulatif ─────────────────────────────────────────────────────

class RecapPanel(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("""
            RecapPanel {
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
            }
        """)
        lay = QVBoxLayout(self)
        lay.setSpacing(12); lay.setContentsMargins(15, 15, 15, 15)
        lay.addWidget(QLabel("<b>📊 RÉCAPITULATIF</b>"))
        self._total = self._add_row(lay, "Total Brut :", "0.000")
        self._frais = self._add_row(lay, "Frais déduits :", "0.000", color="#E53E3E")
        line = QFrame(); line.setFrameShape(QFrame.Shape.HLine); line.setStyleSheet("color:#E2E8F0;"); lay.addWidget(line)
        self._net = self._add_row(lay, "MONTANT NET :", "0.000", color="#38A169", bold=True)
        lay.addStretch()

    def _add_row(self, lay, label, val, color="#2D3748", bold=False):
        h = QHBoxLayout()
        l = QLabel(label); l.setStyleSheet("color:#718096; font-size:9pt;")
        v = QLabel(val); v.setStyleSheet(f"color:{color}; font-size:{'11pt' if bold else '10pt'}; font-weight:{'bold' if bold else '500'};")
        h.addWidget(l); h.addStretch(); h.addWidget(v)
        lay.addLayout(h)
        return v

    def update_from_dossiers(self, ids, commission_pct=0):
        try:
            dossiers = [dao.get_dossier(i) for i in ids]
            total = sum(float(d.get("montant_total") or 0) for d in dossiers if d)
            frais = total * commission_pct / 100
            self._total.setText(fmt_money(total))
            self._frais.setText(f"- {fmt_money(frais)}")
            self._net.setText(fmt_money(total - frais))
        except Exception: pass

    def update_from_cheques(self, cheques, frais=0, is_pct=False, unit_fee=0.0):
        total = sum(c["montant"] for c in cheques)
        if is_pct:
            unique_dossiers = len(set(c.get("dossier_id") for c in cheques if c.get("dossier_id") is not None))
            frais_val = (total * frais / 100.0) + (unique_dossiers * unit_fee)
        else:
            frais_val = frais
        self._total.setText(fmt_money(total))
        self._frais.setText(f"- {fmt_money(frais_val)}")
        self._net.setText(fmt_money(total - frais_val))

# ── Validation de la génération du bordereau ─────────────────────────────────

class ValidationBordereauDialog(QDialog):
    def __init__(self, cheques: list[dict], title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(800, 500)
        self.setStyleSheet("background-color: white;")
        
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.setContentsMargins(20, 20, 20, 20)
        
        hdr = QLabel(f"📄 Validation de la génération : {title}")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1A1A2E;")
        lay.addWidget(hdr)
        
        total = sum(float(c.get("montant") or 0) for c in cheques)
        nb = len(cheques)
        
        met_lay = QHBoxLayout()
        lbl_nb = QLabel(f"Nombre de chèques : <b>{nb}</b>")
        lbl_nb.setStyleSheet("font-size: 10pt; color: #4A5568;")
        lbl_tot = QLabel(f"Montant Total : <b>{fmt_money(total)}</b>")
        lbl_tot.setStyleSheet("font-size: 11pt; color: #2F855A; font-weight: bold;")
        met_lay.addWidget(lbl_nb)
        met_lay.addStretch()
        met_lay.addWidget(lbl_tot)
        lay.addLayout(met_lay)
        
        self._tbl = StyledTable(["N° Chèque", "Banque", "Débiteur", "Montant"])
        
        rows = []
        for c in cheques:
            rows.append({
                "N° Chèque": str(c.get("numero_cheque","—")),
                "Banque": str(c.get("banque","—")),
                "Débiteur": str(c.get("raison_sociale","—")),
                "Montant": fmt_money(c.get("montant", 0))
            })
        self._tbl.load_rows(rows, ["N° Chèque", "Banque", "Débiteur", "Montant"])
        self._tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self._tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self._tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self._tbl, 1)
        
        btn_lay = QHBoxLayout()
        btn_cancel = SecondaryButton("Annuler")
        btn_cancel.clicked.connect(self.reject)
        btn_confirm = PrimaryButton("Valider la génération")
        btn_confirm.clicked.connect(self.accept)
        
        btn_lay.addStretch()
        btn_lay.addWidget(btn_cancel)
        btn_lay.addWidget(btn_confirm)
        lay.addLayout(btn_lay)

# ── Dialogue principal ───────────────────────────────────────────────────────

class BordereauDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Génération de bordereaux")
        self.setMinimumSize(1100, 750)
        self._selected_cheques_src = []
        self._selected_cheques_irr = []
        self._selected_cheques_int = []
        self._selected_cheques_reg = []
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        
        hdr = QFrame(); hdr.setFixedHeight(80); hdr.setStyleSheet("background: #1A1A2E;")
        hlay = QHBoxLayout(hdr); hlay.setContentsMargins(30, 0, 30, 0)
        t = QLabel("📄  BORDEREAUX & MISSIONS"); t.setStyleSheet("color:white; font-size:16pt; font-weight:bold; letter-spacing:1px;")
        hlay.addWidget(t); hlay.addStretch(); root.addWidget(hdr)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: none; background: #F8FAFC; padding: 20px; }
            QTabBar::tab { background: transparent; border: none; padding: 12px 30px; font-weight: 600; color: #64748B; border-bottom: 2px solid transparent; min-width: 120px; }
            QTabBar::tab:selected { color: #1A1A2E; border-bottom: 2px solid #1A1A2E; background: white; }
        """)
        
        self.tabs.addTab(self._build_src_tab(), "📋 Remise SRC")
        self.tabs.addTab(self._build_irr_tab(), "❌ Irrécouvrables")
        self.tabs.addTab(self._build_reg_tab(), "💰 Règlement SRC")
        self.tabs.addTab(self._build_int_tab(), "🚚 Interne")
        self.tabs.addTab(self._build_history_tab(), "📚 Anciens Bordereaux")
        root.addWidget(self.tabs, 1)

        footer = QFrame(); footer.setFixedHeight(70); footer.setStyleSheet("background: white; border-top: 1px solid #E2E8F0;")
        flay = QHBoxLayout(footer); flay.setContentsMargins(30, 0, 30, 0)
        btn_close = SecondaryButton("Fermer la fenêtre"); btn_close.setFixedWidth(180); btn_close.clicked.connect(self.accept)
        flay.addStretch(); flay.addWidget(btn_close); root.addWidget(footer)

    def _build_src_tab(self):
        w = QWidget(); lay = QHBoxLayout(w); lay.setSpacing(20)
        
        self._sel_src = HierarchicalSelector(mode="impaye")
        self._sel_src.selection_changed.connect(self._on_sel_src)
        lay.addWidget(self._sel_src, 1)
        
        right_panel = QFrame()
        right_panel.setFixedWidth(320)
        right_panel.setStyleSheet("QFrame#RightPanelSrc { background: white; border: 1px solid #E2E8F0; border-radius: 16px; }")
        right_panel.setObjectName("RightPanelSrc")
        
        r_lay = QVBoxLayout(right_panel)
        r_lay.setContentsMargins(15, 15, 15, 15)
        r_lay.setSpacing(15)
        
        r_lay.addWidget(SectionTitle("REMISE EN RECOUVREMENT"))
        
        form = QFormLayout()
        form.setSpacing(8)
        self._src_nom = QComboBox()
        self._src_nom.setEditable(True)
        self._src_nom.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._src_nom.setFixedHeight(34)
        self._src_nom.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        self._src_nom.addItem("")
        try:
            soc_str = str(dao.get_param("societes_recouvrement", "") or "")
            soc_list = [s.strip() for s in soc_str.split("\n") if s.strip()]
            for s in soc_list:
                self._src_nom.addItem(s)
        except Exception: pass
        
        self._src_ref = QLineEdit()
        self._src_ref.setFixedHeight(34)
        self._src_ref.setText(f"BR-SRC-{date.today().strftime('%Y%m%d')}")
        self._src_ref.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        
        self._src_comm = QDoubleSpinBox()
        self._src_comm.setFixedHeight(34)
        self._src_comm.setRange(0, 100)
        self._src_comm.setValue(15.0)
        self._src_comm.setSuffix(" %")
        self._src_comm.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        
        self._src_frais_dos = QDoubleSpinBox()
        self._src_frais_dos.setFixedHeight(34)
        self._src_frais_dos.setRange(0, 1000)
        self._src_frais_dos.setDecimals(3)
        self._src_frais_dos.setSuffix(" DT")
        self._src_frais_dos.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        try:
            p_frais = float(dao.get_param("frais_src_defaut", 0.0) or 0.0)
            self._src_frais_dos.setValue(p_frais)
        except Exception:
            self._src_frais_dos.setValue(0.0)
            
        self._src_comm.valueChanged.connect(lambda: self._recap_src.update_from_cheques(self._selected_cheques_src, self._src_comm.value(), is_pct=True, unit_fee=self._src_frais_dos.value()))
        self._src_frais_dos.valueChanged.connect(lambda: self._recap_src.update_from_cheques(self._selected_cheques_src, self._src_comm.value(), is_pct=True, unit_fee=self._src_frais_dos.value()))
        
        form.addRow("Société :", self._src_nom)
        form.addRow("Référence :", self._src_ref)
        form.addRow("Com. :", self._src_comm)
        form.addRow("Frais/dos. :", self._src_frais_dos)
        r_lay.addLayout(form)
        
        # Séparateur
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color:#E2E8F0;")
        r_lay.addWidget(line)
        
        # Récapitulatif
        self._recap_src = RecapPanel()
        r_lay.addWidget(self._recap_src)
        
        btn_lay = QHBoxLayout()
        btn_print = PrimaryButton("📄 Imprimer")
        btn_print.setFixedHeight(40)
        btn_print.clicked.connect(self._print_src_direct)
        btn_pdf = SecondaryButton("💾 PDF")
        btn_pdf.setFixedHeight(40)
        btn_pdf.clicked.connect(self._generate_src)
        btn_lay.addWidget(btn_print)
        btn_lay.addWidget(btn_pdf)
        r_lay.addLayout(btn_lay)
        
        lay.addWidget(right_panel)
        return w

    def _on_sel_src(self, chqs): 
        self._selected_cheques_src = chqs
        self._recap_src.update_from_cheques(chqs, self._src_comm.value(), is_pct=True, unit_fee=self._src_frais_dos.value())

    def _build_irr_tab(self):
        w = QWidget(); lay = QHBoxLayout(w); lay.setSpacing(20)
        
        self._sel_irr = HierarchicalSelector(mode="src")
        self._sel_irr.selection_changed.connect(self._on_sel_irr)
        lay.addWidget(self._sel_irr, 1)
        
        right_panel = QFrame()
        right_panel.setFixedWidth(320)
        right_panel.setStyleSheet("QFrame#RightPanelIrr { background: white; border: 1px solid #E2E8F0; border-radius: 16px; }")
        right_panel.setObjectName("RightPanelIrr")
        
        r_lay = QVBoxLayout(right_panel)
        r_lay.setContentsMargins(15, 15, 15, 15)
        r_lay.setSpacing(15)
        
        r_lay.addWidget(SectionTitle("RESTITUTION IRRÉCOUVRABLE"))
        
        form = QFormLayout()
        form.setSpacing(8)
        self._irr_src = QComboBox()
        self._irr_src.setEditable(True)
        self._irr_src.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._irr_src.setFixedHeight(34)
        self._irr_src.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        self._irr_src.addItem("")
        try:
            soc_str = str(dao.get_param("societes_recouvrement", "") or "")
            soc_list = [s.strip() for s in soc_str.split("\n") if s.strip()]
            for s in soc_list:
                self._irr_src.addItem(s)
        except Exception: pass
        
        self._irr_ref = QLineEdit()
        self._irr_ref.setFixedHeight(34)
        self._irr_ref.setText(f"BR-IRR-{date.today().strftime('%Y%m%d')}")
        self._irr_ref.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        
        form.addRow("Provenance :", self._irr_src)
        form.addRow("Référence :", self._irr_ref)
        r_lay.addLayout(form)
        
        # Séparateur
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color:#E2E8F0;")
        r_lay.addWidget(line)
        
        # Récapitulatif
        self._recap_irr = RecapPanel()
        r_lay.addWidget(self._recap_irr)
        
        btn_lay = QHBoxLayout()
        btn_print = DangerButton("📄 Imprimer")
        btn_print.setFixedHeight(40)
        btn_print.clicked.connect(self._print_irr_direct)
        btn_pdf = SecondaryButton("💾 PDF")
        btn_pdf.setFixedHeight(40)
        btn_pdf.clicked.connect(self._generate_irr)
        btn_lay.addWidget(btn_print)
        btn_lay.addWidget(btn_pdf)
        r_lay.addLayout(btn_lay)
        
        lay.addWidget(right_panel)
        return w

    def _on_sel_irr(self, chqs):
        self._selected_cheques_irr = chqs
        self._recap_irr.update_from_cheques(chqs, 0, is_pct=False)

    def _build_reg_tab(self):
        w = QWidget(); lay = QHBoxLayout(w); lay.setSpacing(20)
        
        self._sel_reg = HierarchicalSelector(mode="src")
        self._sel_reg.selection_changed.connect(self._on_sel_reg)
        lay.addWidget(self._sel_reg, 1)
        
        right_panel = QFrame()
        right_panel.setFixedWidth(320)
        right_panel.setStyleSheet("QFrame#RightPanelReg { background: white; border: 1px solid #E2E8F0; border-radius: 16px; }")
        right_panel.setObjectName("RightPanelReg")
        
        r_lay = QVBoxLayout(right_panel)
        r_lay.setContentsMargins(15, 15, 15, 15)
        r_lay.setSpacing(15)
        
        r_lay.addWidget(SectionTitle("RÈGLEMENT REÇU (MULTI-CHÈQUES)"))
        
        form = QFormLayout()
        form.setSpacing(8)
        self._reg_src = QComboBox()
        self._reg_src.setEditable(True)
        self._reg_src.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._reg_src.setFixedHeight(34)
        self._reg_src.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        self._reg_src.addItem("")
        try:
            soc_str = str(dao.get_param("societes_recouvrement", "") or "")
            soc_list = [s.strip() for s in soc_str.split("\n") if s.strip()]
            for s in soc_list:
                self._reg_src.addItem(s)
        except Exception: pass
        
        self._reg_frais = QDoubleSpinBox()
        self._reg_frais.setFixedHeight(34)
        self._reg_frais.setRange(0, 10000)
        self._reg_frais.setSuffix(" DT")
        self._reg_frais.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        self._reg_frais.valueChanged.connect(lambda: self._recap_reg.update_from_cheques(self._selected_cheques_reg, self._reg_frais.value(), is_pct=False))
        
        form.addRow("SRC :", self._reg_src)
        form.addRow("Frais Totaux :", self._reg_frais)
        r_lay.addLayout(form)
        
        # Séparateur
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color:#E2E8F0;")
        r_lay.addWidget(line)
        
        # Récapitulatif
        self._recap_reg = RecapPanel()
        r_lay.addWidget(self._recap_reg)
        
        btn = PrimaryButton("Générer Règlement")
        btn.setFixedHeight(40)
        btn.clicked.connect(self._generate_reg)
        r_lay.addWidget(btn)
        
        lay.addWidget(right_panel)
        return w

    def _on_sel_reg(self, chqs): self._selected_cheques_reg = chqs; self._recap_reg.update_from_cheques(chqs, self._reg_frais.value(), is_pct=False)

    def _build_int_tab(self):
        w = QWidget(); lay = QHBoxLayout(w); lay.setSpacing(20)
        
        self._sel_int = HierarchicalSelector(mode="interne")
        self._sel_int.selection_changed.connect(self._on_sel_int)
        lay.addWidget(self._sel_int, 1)
        
        right_panel = QFrame()
        right_panel.setFixedWidth(320)
        right_panel.setStyleSheet("QFrame#RightPanelInt { background: white; border: 1px solid #E2E8F0; border-radius: 16px; }")
        right_panel.setObjectName("RightPanelInt")
        
        r_lay = QVBoxLayout(right_panel)
        r_lay.setContentsMargins(15, 15, 15, 15)
        r_lay.setSpacing(15)
        
        r_lay.addWidget(SectionTitle("MOUVEMENT INTERNE"))
        
        form = QFormLayout()
        form.setSpacing(8)
        self._int_dest = QComboBox()
        self._int_dest.setEditable(True)
        self._int_dest.addItems(["Direction", "Magasin", "Agent", "Caisse Centrale"])
        self._int_dest.setFixedHeight(34)
        self._int_dest.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        
        self._int_ref = QLineEdit()
        self._int_ref.setFixedHeight(34)
        self._int_ref.setText(f"INT-{date.today().strftime('%Y%m%d')}")
        self._int_ref.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 8px; padding: 0 10px; background: white;")
        
        form.addRow("Destinataire :", self._int_dest)
        form.addRow("Référence :", self._int_ref)
        r_lay.addLayout(form)
        
        # Séparateur
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color:#E2E8F0;")
        r_lay.addWidget(line)
        
        # Récapitulatif
        self._recap_int = RecapPanel()
        r_lay.addWidget(self._recap_int)
        
        btn_lay = QHBoxLayout()
        btn_print = PrimaryButton("📄 Imprimer")
        btn_print.setFixedHeight(40)
        btn_print.clicked.connect(self._print_int_direct)
        btn_pdf = SecondaryButton("💾 PDF")
        btn_pdf.setFixedHeight(40)
        btn_pdf.clicked.connect(self._generate_int)
        btn_lay.addWidget(btn_print)
        btn_lay.addWidget(btn_pdf)
        r_lay.addLayout(btn_lay)
        
        lay.addWidget(right_panel)
        return w

    def _on_sel_int(self, chqs):
        self._selected_cheques_int = chqs
        self._recap_int.update_from_cheques(chqs, 0, is_pct=False)

    def _confirm_generation(self, cheques, title) -> bool:
        if not cheques:
            return False
        dlg = ValidationBordereauDialog(cheques, title, self)
        return dlg.exec() == QDialog.DialogCode.Accepted

    def _generate_src(self):
        chqs = self._selected_cheques_src
        if not chqs: return
        if not self._confirm_generation(chqs, "Validation Bordereau Remise SRC"): return
        ids = [c["id"] for c in chqs]
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer", f"Bordereau_SRC_{date.today().strftime('%Y%m%d')}.pdf", "PDF (*.pdf)")
        if not path: return
        try:
            from reports.pdf_generator import bordereau_remise_src
            bordereau_remise_src(cheque_ids=ids, src_nom=self._src_nom.currentText(), src_adresse="", src_tel="", src_mf="", ref_bordereau=self._src_ref.text(), commission_pct=self._src_comm.value(), output_path=path, frais_dossier=self._src_frais_dos.value())
            dao.marquer_envoi_src(ids, self._src_nom.currentText())
            
            # JSON logging
            params = {
                "ref_bordereau": self._src_ref.text(),
                "src_nom": self._src_nom.currentText(),
                "commission_pct": self._src_comm.value(),
                "frais_dossier": self._src_frais_dos.value(),
                "cheque_ids": ids
            }
            self._log_bordereau_action("Bordereau Remise SRC", self._src_ref.text(), params)
            
            self._sel_src._load()
            if hasattr(self, "_load_history"): self._load_history()
            self._open_file(path)
        except Exception as e: QMessageBox.critical(self, "Erreur", str(e))

    def _print_src_direct(self):
        chqs = self._selected_cheques_src
        if not chqs: return
        if not self._confirm_generation(chqs, "Validation Bordereau Remise SRC"): return
        ids = [c["id"] for c in chqs]
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            from reports.pdf_generator import bordereau_remise_src
            bordereau_remise_src(cheque_ids=ids, src_nom=self._src_nom.currentText(), src_adresse="", src_tel="", src_mf="", ref_bordereau=self._src_ref.text(), commission_pct=self._src_comm.value(), output_path=tmp_path, frais_dossier=self._src_frais_dos.value())
            dao.marquer_envoi_src(ids, self._src_nom.currentText())
            
            # JSON logging
            params = {
                "ref_bordereau": self._src_ref.text(),
                "src_nom": self._src_nom.currentText(),
                "commission_pct": self._src_comm.value(),
                "frais_dossier": self._src_frais_dos.value(),
                "cheque_ids": ids
            }
            self._log_bordereau_action("Bordereau Remise SRC", self._src_ref.text(), params)
            
            self._sel_src._load()
            if hasattr(self, "_load_history"): self._load_history()
            from utils.print_helper import preview_pdf
            preview_pdf(self, tmp_path, "Bordereau Remise SRC")
        except Exception as e: QMessageBox.critical(self, "Erreur", str(e))

    def _generate_irr(self):
        chqs = self._selected_cheques_irr
        if not chqs: return
        if not self._confirm_generation(chqs, "Validation Bordereau Retour Irrécouvrables"): return
        ids = [c["id"] for c in chqs]
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer", f"Bordereau_IRR_{date.today().strftime('%Y%m%d')}.pdf", "PDF (*.pdf)")
        if not path: return
        try:
            from reports.pdf_generator import bordereau_irrecouvrable
            bordereau_irrecouvrable(cheque_ids=ids, src_nom=self._irr_src.currentText(), src_ref_retour="", ref_bordereau=self._irr_ref.text(), output_path=path)
            dao.marquer_retour_src(ids, irrecouvrable=True)
            
            # JSON logging
            params = {
                "ref_bordereau": self._irr_ref.text(),
                "src_nom": self._irr_src.currentText(),
                "cheque_ids": ids
            }
            self._log_bordereau_action("Bordereau Irrécouvrable", self._irr_ref.text(), params)
            
            self._sel_irr._load()
            if hasattr(self, "_load_history"): self._load_history()
            self._open_file(path)
        except Exception as e: QMessageBox.critical(self, "Erreur", str(e))

    def _print_irr_direct(self):
        chqs = self._selected_cheques_irr
        if not chqs: return
        if not self._confirm_generation(chqs, "Validation Bordereau Retour Irrécouvrables"): return
        ids = [c["id"] for c in chqs]
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            from reports.pdf_generator import bordereau_irrecouvrable
            bordereau_irrecouvrable(cheque_ids=ids, src_nom=self._irr_src.currentText(), src_ref_retour="", ref_bordereau=self._irr_ref.text(), output_path=tmp_path)
            dao.marquer_retour_src(ids, irrecouvrable=True)
            
            # JSON logging
            params = {
                "ref_bordereau": self._irr_ref.text(),
                "src_nom": self._irr_src.currentText(),
                "cheque_ids": ids
            }
            self._log_bordereau_action("Bordereau Irrécouvrable", self._irr_ref.text(), params)
            
            self._sel_irr._load()
            if hasattr(self, "_load_history"): self._load_history()
            from utils.print_helper import preview_pdf
            preview_pdf(self, tmp_path, "Bordereau Irrécouvrable")
        except Exception as e: QMessageBox.critical(self, "Erreur", str(e))

    def _generate_reg(self):
        chqs = self._selected_cheques_reg
        if not chqs: return
        from ui.dialogs.src_dialog import SrcSettlementDialog
        dlg = SrcSettlementDialog(chqs, self)
        # On pré-remplit les frais
        dlg._edit_frais.setText(f"{self._reg_frais.value():.3f}")
        dlg._recalc_from_frais()
        if dlg.exec():
            # Action déjà logguée par SrcSettlementDialog (via enregistrer_paiement)
            QMessageBox.information(self, "Succès", "Règlement enregistré avec succès.")
            self._sel_reg._load() # Rafraîchir
            if hasattr(self, "_load_history"): self._load_history()

    def _generate_int(self):
        chqs = self._selected_cheques_int
        if not chqs: return
        if not self._confirm_generation(chqs, "Validation Mouvement Interne"): return
        ids = [c["id"] for c in chqs]
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer", f"Bordereau_Interne_{date.today().strftime('%Y%m%d')}.pdf", "PDF (*.pdf)")
        if not path: return
        try:
            from reports.pdf_generator import bordereau_remise_src
            dest = self._int_dest.currentText()
            bordereau_remise_src(cheque_ids=ids, src_nom=dest, src_adresse="INTERNE", src_tel="", src_mf="", ref_bordereau=self._int_ref.text(), commission_pct=0, output_path=path)
            
            # JSON logging
            params = {
                "ref_bordereau": self._int_ref.text(),
                "dest": dest,
                "cheque_ids": ids
            }
            self._log_bordereau_action("Bordereau Interne", self._int_ref.text(), params)
            
            self._sel_int._load()
            if hasattr(self, "_load_history"): self._load_history()
            self._open_file(path)
        except Exception as e: QMessageBox.critical(self, "Erreur", str(e))

    def _print_int_direct(self):
        chqs = self._selected_cheques_int
        if not chqs: return
        if not self._confirm_generation(chqs, "Validation Mouvement Interne"): return
        ids = [c["id"] for c in chqs]
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            from reports.pdf_generator import bordereau_remise_src
            dest = self._int_dest.currentText()
            bordereau_remise_src(cheque_ids=ids, src_nom=dest, src_adresse="INTERNE", src_tel="", src_mf="", ref_bordereau=self._int_ref.text(), commission_pct=0, output_path=tmp_path)
            
            # JSON logging
            params = {
                "ref_bordereau": self._int_ref.text(),
                "dest": dest,
                "cheque_ids": ids
            }
            self._log_bordereau_action("Bordereau Interne", self._int_ref.text(), params)
            
            self._sel_int._load()
            if hasattr(self, "_load_history"): self._load_history()
            from utils.print_helper import preview_pdf
            preview_pdf(self, tmp_path, "Bordereau Interne")
        except Exception as e: QMessageBox.critical(self, "Erreur", str(e))

    def _log_bordereau_action(self, type_action: str, ref_bordereau: str, params: dict):
        import json
        cids = params.get("cheque_ids", [])
        if not cids: return
        
        # Get unique dossier IDs from cheques
        d_ids = set()
        for cid in cids:
            chq = dao.get_cheque(cid)
            if chq and chq.get("dossier_id"):
                d_ids.add(chq["dossier_id"])
                
        for did in d_ids:
            try:
                dao.add_action(
                    dossier_id=did,
                    type_action=type_action,
                    agent="",
                    resultat=f"Réf: {ref_bordereau}",
                    montant=0.0,
                    notes=json.dumps(params)
                )
            except Exception as e:
                print(f"Error logging history action: {e}")

    # ── Onglet Historique / Anciens Bordereaux ─────────────────────────────────
    def _build_history_tab(self):
        w = QWidget(); lay = QHBoxLayout(w); lay.setSpacing(20)
        
        left_layout = QVBoxLayout()
        left_layout.setSpacing(10)
        
        # Filtre
        self._hist_search = QLineEdit()
        self._hist_search.setPlaceholderText("🔍 Filtrer par référence, type, ou destinataire…")
        self._hist_search.setFixedHeight(40)
        self._hist_search.setStyleSheet("border: 2px solid #E2E8F0; border-radius: 12px; padding: 0 15px; background:white;")
        self._hist_search.textChanged.connect(self._filter_history)
        left_layout.addWidget(self._hist_search)
        
        # Table
        self._hist_tbl = StyledTable(["Référence", "Type", "Date", "Destinataire / SRC", "Nombre chèques", "Montant Total"])
        self._hist_tbl.set_col_keys(["ref_bordereau", "type_lbl", "date_fmt", "dest", "nb_cheques", "montant_total_fmt"])
        self._hist_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self._hist_tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self._hist_tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self._hist_tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self._hist_tbl.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        self._hist_tbl.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        self._hist_tbl.itemSelectionChanged.connect(self._on_hist_selection_changed)
        left_layout.addWidget(self._hist_tbl)
        
        lay.addLayout(left_layout, 1)
        
        # Right action panel
        right_panel = QFrame()
        right_panel.setFixedWidth(300)
        right_panel.setStyleSheet("QFrame { background: white; border: 1px solid #E2E8F0; border-radius: 16px; }")
        
        r_lay = QVBoxLayout(right_panel)
        r_lay.setContentsMargins(15, 15, 15, 15)
        r_lay.setSpacing(15)
        
        r_lay.addWidget(SectionTitle("DÉTAIL DU BORDEREAU"))
        
        self._hist_detail_lbl = QLabel("Sélectionnez un bordereau pour voir les détails et imprimer.")
        self._hist_detail_lbl.setWordWrap(True)
        self._hist_detail_lbl.setStyleSheet("color: #718096; font-size: 9.5pt;")
        r_lay.addWidget(self._hist_detail_lbl)
        
        r_lay.addStretch()
        
        # Actions
        self._btn_hist_print = PrimaryButton("📄 Imprimer Direct")
        self._btn_hist_print.setFixedHeight(40)
        self._btn_hist_print.setEnabled(False)
        self._btn_hist_print.clicked.connect(self._print_hist_direct)
        r_lay.addWidget(self._btn_hist_print)
        
        self._btn_hist_pdf = SecondaryButton("💾 Enregistrer PDF")
        self._btn_hist_pdf.setFixedHeight(40)
        self._btn_hist_pdf.setEnabled(False)
        self._btn_hist_pdf.clicked.connect(self._save_hist_pdf)
        r_lay.addWidget(self._btn_hist_pdf)
        
        lay.addWidget(right_panel)
        
        self._load_history()
        return w

    def _load_history(self):
        import json
        self._all_history = []
        
        # 1. Charger les bordereaux générés via les logs d'action
        try:
            sql = """
                SELECT id, type_action, notes, date_action, agent
                FROM actions
                WHERE type_action IN ('Bordereau Remise SRC', 'Bordereau Irrécouvrable', 'Bordereau Interne', 'Bordereau Règlement SRC')
                ORDER BY date_action DESC
            """
            actions = dao.query(sql)
            seen_refs = set()
            for act in actions:
                notes_str = act.get("notes") or ""
                if not notes_str.startswith("{"): continue
                try:
                    params = json.loads(notes_str)
                    ref = params.get("ref_bordereau")
                    if not ref or ref in seen_refs: continue
                    seen_refs.add(ref)
                    
                    cids = params.get("cheque_ids", [])
                    nb = len(cids)
                    
                    total_montant = 0.0
                    for cid in cids:
                        ch = dao.get_cheque(cid)
                        if ch: total_montant += float(ch.get("montant") or 0)
                    
                    dest = params.get("src_nom") or params.get("dest") or "—"
                    type_lbl = act.get("type_action")
                    date_val = str(act.get("date_action") or "")[:10]
                    try:
                        d_obj = date.fromisoformat(date_val)
                        date_fmt = d_obj.strftime("%d/%m/%Y")
                    except Exception:
                        date_fmt = date_val
                        
                    self._all_history.append({
                        "ref_bordereau": ref,
                        "type": type_lbl,
                        "type_lbl": type_lbl,
                        "date_val": date_val,
                        "date_fmt": date_fmt,
                        "dest": dest,
                        "nb_cheques": nb,
                        "montant_total": total_montant,
                        "montant_total_fmt": fmt_money(total_montant),
                        "params": params,
                        "source": "action"
                    })
                except Exception as e:
                    print("Error parsing action notes JSON:", e)
        except Exception as e:
            print("Error loading action history:", e)

        # 2. Reconstruire les anciens bordereaux importés (dossiers.ref_bordereau)
        try:
            sql = """
                SELECT DISTINCT ref_bordereau, src_nom, src_commission_pct, src_date_mandat
                FROM dossiers
                WHERE ref_bordereau != '' AND ref_bordereau IS NOT NULL
            """
            dossiers_b = dao.query(sql)
            for d in dossiers_b:
                ref = d.get("ref_bordereau")
                if any(h["ref_bordereau"] == ref for h in self._all_history): continue
                
                chq_sql = """
                    SELECT c.id, c.montant
                    FROM cheques c
                    JOIN dossiers d ON c.dossier_id = d.id
                    WHERE d.ref_bordereau = ?
                """
                cheques_in_b = dao.query(chq_sql, (ref,))
                cids = [c["id"] for c in cheques_in_b]
                nb = len(cids)
                total_montant = sum(float(c.get("montant") or 0) for c in cheques_in_b)
                
                dest = d.get("src_nom") or "Sté de Recouvrement"
                date_val = d.get("src_date_mandat") or ""
                date_fmt = "—"
                if date_val:
                    try:
                        d_obj = date.fromisoformat(date_val[:10])
                        date_fmt = d_obj.strftime("%d/%m/%Y")
                    except Exception:
                        date_fmt = date_val
                
                params = {
                    "ref_bordereau": ref,
                    "src_nom": dest,
                    "commission_pct": float(d.get("src_commission_pct") or 0),
                    "cheque_ids": cids
                }
                
                self._all_history.append({
                    "ref_bordereau": ref,
                    "type": "Bordereau Remise SRC",
                    "type_lbl": "Remise SRC (Importé)",
                    "date_val": date_val,
                    "date_fmt": date_fmt,
                    "dest": dest,
                    "nb_cheques": nb,
                    "montant_total": total_montant,
                    "montant_total_fmt": fmt_money(total_montant),
                    "params": params,
                    "source": "dossier"
                })
        except Exception as e:
            print("Error reconstructing dossier history:", e)
            
        self._filter_history()

    def _filter_history(self):
        text = self._hist_search.text().lower().strip()
        filtered = []
        for h in self._all_history:
            if not text or (
                text in h["ref_bordereau"].lower() or
                text in h["type_lbl"].lower() or
                text in h["dest"].lower()
            ):
                filtered.append(h)
        self._hist_tbl.load_rows(filtered)

    def _on_hist_selection_changed(self):
        data = self._hist_tbl.selected_row_data()
        if not data:
            self._btn_hist_print.setEnabled(False)
            self._btn_hist_pdf.setEnabled(False)
            self._hist_detail_lbl.setText("Sélectionnez un bordereau pour voir les détails et imprimer.")
            return
            
        self._btn_hist_print.setEnabled(True)
        self._btn_hist_pdf.setEnabled(True)
        
        detail_text = (
            f"<b>Référence :</b> {data['ref_bordereau']}<br/>"
            f"<b>Type :</b> {data['type_lbl']}<br/>"
            f"<b>Date :</b> {data['date_fmt']}<br/>"
            f"<b>Destinataire :</b> {data['dest']}<br/>"
            f"<b>Nombre de chèques :</b> {data['nb_cheques']}<br/>"
            f"<b>Montant Total :</b> {data['montant_total_fmt']}"
        )
        self._hist_detail_lbl.setText(detail_text)

    def _generate_pdf_for_history(self, data, output_path):
        from reports.pdf_generator import bordereau_remise_src, bordereau_irrecouvrable, bordereau_reglement_src
        params = data["params"]
        t = data["type"]
        
        if "Remise SRC" in t or "remise_src" in t:
            bordereau_remise_src(
                cheque_ids=params.get("cheque_ids", []),
                src_nom=params.get("src_nom"),
                src_adresse="",
                src_tel="",
                src_mf="",
                ref_bordereau=params.get("ref_bordereau"),
                commission_pct=params.get("commission_pct", 0),
                output_path=output_path,
                frais_dossier=params.get("frais_dossier", 0.0)
            )
        elif "Irrecouvrable" in t or "irrecouvrable" in t or "Irrécouvrable" in t:
            bordereau_irrecouvrable(
                cheque_ids=params.get("cheque_ids", []),
                src_nom=params.get("src_nom"),
                src_ref_retour="",
                ref_bordereau=params.get("ref_bordereau"),
                output_path=output_path
            )
        elif "Interne" in t or "interne" in t:
            bordereau_remise_src(
                cheque_ids=params.get("cheque_ids", []),
                src_nom=params.get("dest"),
                src_adresse="INTERNE",
                src_tel="",
                src_mf="",
                ref_bordereau=params.get("ref_bordereau"),
                commission_pct=0,
                output_path=output_path
            )
        elif "Reglement" in t or "reglement" in t or "Règlement" in t:
            bordereau_reglement_src(
                cheque_ids=params.get("cheque_ids", []),
                src_nom=params.get("src_nom"),
                montant_net=params.get("montant_net", 0),
                frais_total=params.get("frais_total", 0),
                output_path=output_path,
                ref_bordereau=params.get("ref_bordereau")
            )

    def _print_hist_direct(self):
        data = self._hist_tbl.selected_row_data()
        if not data: return
        import tempfile
        from utils.print_helper import preview_pdf
        
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            self._generate_pdf_for_history(data, tmp_path)
            preview_pdf(self, tmp_path, f"Impression - {data['ref_bordereau']}")
        except Exception as e:
            QMessageBox.critical(self, "Erreur Impression", str(e))
            
    def _save_hist_pdf(self):
        data = self._hist_tbl.selected_row_data()
        if not data: return
        
        path, _ = QFileDialog.getSaveFileName(
            self, "Enregistrer le bordereau",
            f"{data['ref_bordereau']}.pdf",
            "PDF (*.pdf)"
        )
        if not path: return
        try:
            self._generate_pdf_for_history(data, path)
            self._open_file(path)
        except Exception as e:
            QMessageBox.critical(self, "Erreur Enregistrement", str(e))

    @staticmethod
    def _open_file(path: str):
        try:
            import subprocess, sys
            if sys.platform == "win32": os.startfile(path)
            else: subprocess.Popen(["open" if sys.platform=="darwin" else "xdg-open", path])
        except Exception: pass

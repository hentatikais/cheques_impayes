"""
ui/tabs/archive_tab.py — Gestion des boîtes d'archive et classement
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QSizePolicy, QGridLayout, QDialog, QFormLayout,
    QLineEdit, QSpinBox, QColorDialog, QMessageBox, QComboBox,
    QTextEdit, QPushButton
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from ui.font_helper import sans as _F
from PySide6.QtGui import QColor

import core.dao as dao
from ui.widgets import (
    PrimaryButton, SecondaryButton, DangerButton, StyledTable,
    CardWithTitle, SectionTitle, SearchBar, fmt_dt, fmt_money,
    C_GREEN, C_AMBER, C_RED
)


class BoiteCard(QFrame):
    selected    = Signal(dict)
    add_dossier = Signal(dict)

    def __init__(self, boite: dict, is_selected: bool = False, parent=None):
        super().__init__(parent)
        self._boite = boite
        color  = boite.get("couleur", "#1D9E75")
        nb     = int(boite.get("nb_dossiers", 0))
        cap    = int(boite.get("capacite", 30))
        pct    = min(int(nb / max(cap, 1) * 100), 100)
        bar_color = C_RED if pct > 85 else C_AMBER if pct > 60 else C_GREEN

        border = f"3px solid {color}" if is_selected else f"1px solid #DDD"
        self.setStyleSheet(f"""
            QFrame {{
                background: white; border-radius: 10px;
                border: {border};
            }}
        """)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(130)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)

        # Icône + code
        top = QHBoxLayout()
        icon_lbl = QLabel("🗄️")
        icon_lbl.setFont(_F(18))
        icon_lbl.setStyleSheet("border:none;")
        code_lbl = QLabel(boite.get("code", ""))
        code_lbl.setFont(_F(11,True))
        code_lbl.setStyleSheet(f"color:{color}; border:none;")
        top.addWidget(icon_lbl)
        top.addWidget(code_lbl)
        top.addStretch()
        cnt_lbl = QLabel(f"{nb}/{cap}")
        cnt_lbl.setStyleSheet(f"color:{bar_color}; font-size:9pt; font-weight:600; border:none;")
        top.addWidget(cnt_lbl)
        lay.addLayout(top)

        label_lbl = QLabel(boite.get("label", ""))
        label_lbl.setFont(_F(10))
        label_lbl.setStyleSheet("color:#555; border:none;")
        label_lbl.setWordWrap(True)
        lay.addWidget(label_lbl)

        emp_lbl = QLabel(f"📍 {boite.get('emplacement','—')}")
        emp_lbl.setStyleSheet("color:#AAA; font-size:8pt; border:none;")
        lay.addWidget(emp_lbl)

        # Barre capacité
        track = QFrame()
        track.setFixedHeight(5)
        track.setStyleSheet("background:#EEE; border-radius:3px; border:none;")
        fill = QFrame(track)
        fill.setFixedHeight(5)
        fill.setStyleSheet(f"background:{bar_color}; border-radius:3px; border:none;")
        # Will be resized in paintEvent, set proportional
        fill.setFixedWidth(1)  # placeholder
        self._track = track
        self._fill  = fill
        self._pct   = pct
        self._bar_color = bar_color
        lay.addWidget(track)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = self._track.width()
        self._fill.setFixedWidth(max(int(w * self._pct / 100), 3))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self._boite)
        super().mousePressEvent(e)


class NewBoiteDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nouvelle boîte d'archive")
        self.setMinimumWidth(400)
        self._color = "#1D9E75"

        lay = QVBoxLayout(self)
        lay.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(10)

        self._code     = QLineEdit()
        self._code.setPlaceholderText("BOX-2024-A")
        self._label    = QLineEdit()
        self._label.setPlaceholderText("Impayés 2024 — Trimestre 1")
        self._periode  = QLineEdit()
        self._periode.setPlaceholderText("Jan–Mar 2024")
        self._cap      = QSpinBox()
        self._cap.setRange(1, 500)
        self._cap.setValue(30)
        self._emp      = QLineEdit()
        self._emp.setPlaceholderText("Étagère 1 · Rang A")

        self._btn_color = QPushButton("  Choisir couleur")
        self._btn_color.setFixedHeight(32)
        self._btn_color.setStyleSheet(
            f"background:{self._color}; color:white; border-radius:6px; border:none; font-size:9pt;"
        )
        self._btn_color.clicked.connect(self._pick_color)

        for lbl, w in [
            ("Code *", self._code), ("Intitulé *", self._label),
            ("Période", self._periode), ("Capacité max.", self._cap),
            ("Emplacement physique", self._emp), ("Couleur", self._btn_color),
        ]:
            form.addRow(lbl, w)

        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        ok  = PrimaryButton("Créer")
        cancel = SecondaryButton("Annuler")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self._color), self)
        if c.isValid():
            self._color = c.name()
            self._btn_color.setStyleSheet(
                f"background:{self._color}; color:white; border-radius:6px; border:none;"
            )

    def get_data(self) -> dict:
        return {
            "code":      self._code.text().strip(),
            "label":     self._label.text().strip(),
            "periode":   self._periode.text().strip(),
            "capacite":  self._cap.value(),
            "emplacement": self._emp.text().strip(),
            "couleur":   self._color,
        }


class ClasserDialog(QDialog):
    """Classer / déplacer un dossier vers une boîte."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Classer un dossier")
        self.setMinimumWidth(420)

        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self._cmb_dossier = QComboBox()
        self._cmb_dossier.setEditable(True)
        self._cmb_dossier.setMinimumWidth(250)
        try:
            rows = dao.list_dossiers(limit=10000)
            for r in rows:
                self._cmb_dossier.addItem(
                    f"{r['numero_dossier']} — {r['raison_sociale']}",
                    r["id"]
                )
        except Exception:
            pass

        self._cmb_boite = QComboBox()
        try:
            for b in dao.list_boites():
                self._cmb_boite.addItem(f"{b['code']} — {b['label']}", b["id"])
        except Exception:
            pass

        self._chemise = QLineEdit()
        self._chemise.setPlaceholderText("Chemise bleue n°3")
        self._emplacement = QLineEdit()
        self._emplacement.setPlaceholderText("Étagère 2 · Rang B · Position 4")

        for lbl, w in [
            ("Dossier *", self._cmb_dossier),
            ("Boîte destination *", self._cmb_boite),
            ("Chemise / sous-dossier", self._chemise),
            ("Emplacement précis", self._emplacement),
        ]:
            form.addRow(lbl, w)

        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        ok     = PrimaryButton("Classer")
        cancel = SecondaryButton("Annuler")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)

    def get_data(self) -> dict:
        return {
            "dossier_id":  self._cmb_dossier.currentData(),
            "boite_id":    self._cmb_boite.currentData(),
            "chemise":     self._chemise.text().strip(),
            "emplacement": self._emplacement.text().strip(),
        }


COLS_DOS = ["N° Dossier", "Débiteur", "Montant", "Date retour", "Statut", "Chemise"]
KEYS_DOS = ["numero_dossier", "raison_sociale", "montant_fmt", "date_retour_fmt", "statut", "chemise"]


class ArchiveTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")
        self._selected_boite: dict | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 12)
        root.setSpacing(14)

        # ── Titre ────────────────────────────────────────────────────────
        title_row = QHBoxLayout()
        t = QLabel("🗄️  Boîtes d'archive")
        t.setFont(_F(18,True))
        t.setStyleSheet("color:#1A1A2E;")
        title_row.addWidget(t)
        title_row.addStretch()
        self._btn_new_boite = PrimaryButton("+ Nouvelle boîte")
        self._btn_classer   = SecondaryButton("Classer un dossier")
        self._btn_new_boite.clicked.connect(self._new_boite)
        self._btn_classer.clicked.connect(self._classer_dossier)
        title_row.addWidget(self._btn_classer)
        title_row.addWidget(self._btn_new_boite)
        root.addLayout(title_row)

        # ── Grille boîtes ─────────────────────────────────────────────────
        boites_card = CardWithTitle("Boîtes d'archive")
        self._boites_body = boites_card.body()
        self._boites_scroll = QScrollArea()
        self._boites_scroll.setWidgetResizable(True)
        self._boites_scroll.setFixedHeight(200)
        self._boites_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._boites_container = QWidget()
        self._boites_grid      = QGridLayout(self._boites_container)
        self._boites_grid.setSpacing(10)
        self._boites_scroll.setWidget(self._boites_container)
        self._boites_body.addWidget(self._boites_scroll)
        root.addWidget(boites_card)

        # ── Bas : contenu boîte + recherche ──────────────────────────────
        bottom = QHBoxLayout()
        bottom.setSpacing(14)

        # Contenu boîte sélectionnée
        self._card_contenu = CardWithTitle("Contenu de la boîte sélectionnée")
        contenu_body = self._card_contenu.body()

        self._lbl_boite_titre = QLabel("Sélectionnez une boîte ci-dessus")
        self._lbl_boite_titre.setStyleSheet("color:#888; padding:8px;")
        contenu_body.addWidget(self._lbl_boite_titre)

        self._tbl_dos = StyledTable(COLS_DOS)
        self._tbl_dos.set_col_keys(KEYS_DOS)
        self._tbl_dos.setColumnWidth(0, 120)
        self._tbl_dos.setColumnWidth(1, 160)
        self._tbl_dos.setColumnWidth(2, 100)
        self._tbl_dos.setColumnWidth(3, 90)
        self._tbl_dos.setColumnWidth(4, 100)
        contenu_body.addWidget(self._tbl_dos, 1)
        bottom.addWidget(self._card_contenu, 6)

        # Recherche dans les archives
        search_card = CardWithTitle("🔍 Recherche archives")
        search_body = search_card.body()

        self._search = SearchBar("Nom, N° dossier, boîte…")
        self._search.search_changed.connect(self._on_search)
        search_body.addWidget(self._search)

        self._tbl_search = StyledTable(["N° Dossier", "Débiteur", "Boîte", "Statut"])
        self._tbl_search.set_col_keys(["numero_dossier", "raison_sociale", "boite_code", "statut"])
        self._tbl_search.setColumnWidth(0, 110)
        self._tbl_search.setColumnWidth(1, 150)
        self._tbl_search.setColumnWidth(2, 100)
        search_body.addWidget(self._tbl_search, 1)
        bottom.addWidget(search_card, 4)

        root.addLayout(bottom, 1)

        self.refresh()

    # ────────────────────────────────────────────────────────────────────
    def refresh(self):
        try:
            boites = dao.list_boites()
            self._render_boites(boites)
        except Exception:
            pass

    def _render_boites(self, boites: list[dict]):
        # Vider la grille
        while self._boites_grid.count():
            item = self._boites_grid.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()

        cols = 5
        for i, b in enumerate(boites):
            is_sel = bool(self._selected_boite is not None and self._selected_boite["id"] == b["id"])
            card = BoiteCard(b, is_sel)
            card.selected.connect(self._select_boite)
            self._boites_grid.addWidget(card, i // cols, i % cols)

        # Placeholder vide
        if not boites:
            lbl = QLabel("Aucune boîte — cliquez '+ Nouvelle boîte'")
            lbl.setStyleSheet("color:#888; padding:20px;")
            self._boites_grid.addWidget(lbl, 0, 0)

    def _select_boite(self, boite: dict):
        self._selected_boite = boite
        self._lbl_boite_titre.setText(
            f"<b>{boite['code']}</b> — {boite['label']}  "
            f"<span style='color:#888;font-size:8pt;'>"
            f"{boite.get('nb_dossiers',0)}/{boite.get('capacite',30)} dossiers · "
            f"{boite.get('emplacement','')}</span>"
        )
        self._lbl_boite_titre.setTextFormat(Qt.TextFormat.RichText)
        try:
            rows = dao.list_dossiers(boite_id=boite["id"], limit=200)
            for r in rows:
                r["montant_fmt"] = fmt_money(r.get("montant_total") or r.get("montant") or 0)
                r["date_retour_fmt"]= fmt_dt(r.get("date_retour"))
            self._tbl_dos.load_rows(rows, KEYS_DOS)
        except Exception:
            pass
        self.refresh()

    def _new_boite(self):
        dlg = NewBoiteDialog(self)
        if dlg.exec():
            data = dlg.get_data()
            if not data["code"] or not data["label"]:
                QMessageBox.warning(self, "Erreur", "Code et intitulé obligatoires.")
                return
            try:
                dao.create_boite(**data)
                self.refresh()
            except Exception as e:
                QMessageBox.critical(self, "Erreur DB", str(e))

    def _classer_dossier(self):
        dlg = ClasserDialog(self)
        if dlg.exec():
            data = dlg.get_data()
            if not data["dossier_id"] or not data["boite_id"]:
                QMessageBox.warning(self, "Erreur", "Dossier et boîte obligatoires.")
                return
            try:
                dao.assigner_boite(
                    data["dossier_id"], data["boite_id"],
                    data["chemise"], data["emplacement"]
                )
                QMessageBox.information(self, "Succès", "Dossier classé avec succès.")
                self.refresh()
                if self._selected_boite:
                    self._select_boite(self._selected_boite)
            except Exception as e:
                QMessageBox.critical(self, "Erreur DB", str(e))

    def _on_search(self, text: str):
        if len(text) < 2:
            self._tbl_search.setRowCount(0)
            return
        try:
            rows = dao.list_dossiers(search=text, limit=50)
            for r in rows:
                r["montant_total"] = fmt_money(r.get("montant_total") or r.get("montant") or 0)
                r["date_retour"]= fmt_dt(r.get("date_retour"))
            self._tbl_search.load_rows(
                rows, ["numero_dossier", "raison_sociale", "boite_code", "statut"]
            )
        except Exception:
            pass

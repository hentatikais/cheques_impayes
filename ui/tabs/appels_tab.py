"""
ui/tabs/appels_tab.py — File d'appels classée par algorithme de scoring
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QSizePolicy, QComboBox, QSlider, QGroupBox,
    QGridLayout, QSplitter, QProgressBar
)
from PySide6.QtCore import Qt, QThread, Signal, QObject
from PySide6.QtGui import QFont
from ui.font_helper import sans as _F
from PySide6.QtGui import QColor

import core.dao as dao
from core.scoring import score_from_row, ScoreDetail, PROFILES, DEFAULT_WEIGHTS
from ui.widgets import (
    PrimaryButton, SecondaryButton, CardWithTitle,
    SectionTitle, fmt_dt, fmt_money, C_RED, C_AMBER, C_BLUE, C_GRAY
)
from ui.dialogs.action_dialog import ActionDialog


class _Worker(QObject):
    done = Signal(list)

    def __init__(self, weights):
        super().__init__()
        self.weights = weights

    def run(self):
        rows = dao.liste_appels_prioritaires(limit=200)
        scored = []
        for r in rows:
            sc = score_from_row(r, self.weights)
            scored.append({**r, "score_detail": sc})
        scored.sort(key=lambda x: x["score_detail"].total, reverse=True)
        self.done.emit(scored)


class PriorityCard(QFrame):
    call_clicked    = Signal(dict)
    detail_clicked  = Signal(dict)

    def __init__(self, rank: int, row: dict, sc: ScoreDetail, parent=None):
        super().__init__(parent)
        self._row = row
        color = sc.couleur
        self.setStyleSheet(f"""
            QFrame {{
                background: white; border-radius: 10px;
                border-left: 5px solid {color};
                border-top: 1px solid #EEE;
                border-right: 1px solid #EEE;
                border-bottom: 1px solid #EEE;
            }}
        """)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.setSpacing(12)

        # Rang
        rank_lbl = QLabel(f"#{rank}")
        rank_lbl.setFont(_F(14,True))
        rank_lbl.setStyleSheet(f"color:{color}; min-width:32px; border:none;")
        rank_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(rank_lbl)

        # Infos débiteur
        info = QVBoxLayout()
        info.setSpacing(2)

        name = QLabel(row.get("raison_sociale", "—"))
        name.setFont(_F(12,True))
        name.setStyleSheet("color:#1A1A2E; border:none;")

        sub1 = QLabel(
            f"{row.get('numero_dossier','')}  ·  "
            f"{row.get('telephone','—')}  ·  "
            f"Retour : {fmt_dt(row.get('date_retour'))}"
        )
        sub1.setStyleSheet("color:#888; font-size:8pt; border:none;")

        last = row.get("derniere_action")
        last_txt = f"Dernière action : {fmt_dt(last)}" if last else "⚠️  Jamais relancé"
        sub2 = QLabel(last_txt)
        sub2.setStyleSheet(f"color:{'#A32D2D' if not last else '#888'}; font-size:8pt; border:none;")

        info.addWidget(name)
        info.addWidget(sub1)
        info.addWidget(sub2)
        outer.addLayout(info, 1)

        # Montant + ancienneté
        money = QVBoxLayout()
        money.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        amt = QLabel(fmt_money(row.get('montant_total', row.get('montant', 0))))
        amt.setFont(_F(12,True))
        amt.setStyleSheet(f"color:{color}; border:none;")
        anc = QLabel(f"{row.get('anciennete_jours', 0)} jours")
        anc.setStyleSheet("color:#AAA; font-size:8pt; border:none;")
        money.addWidget(amt)
        money.addWidget(anc)
        outer.addLayout(money)

        # Score visuel
        score_col = QVBoxLayout()
        score_col.setAlignment(Qt.AlignmentFlag.AlignCenter)
        score_col.setSpacing(4)

        score_num = QLabel(f"{sc.total}")
        score_num.setFont(_F(22,True))
        score_num.setStyleSheet(f"color:{color}; border:none;")
        score_num.setAlignment(Qt.AlignmentFlag.AlignCenter)

        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(sc.total)
        bar.setFixedWidth(80)
        bar.setFixedHeight(6)
        bar.setTextVisible(False)
        bar.setStyleSheet(f"""
            QProgressBar {{ background:#EEE; border-radius:3px; border:none; }}
            QProgressBar::chunk {{ background:{color}; border-radius:3px; }}
        """)

        niveau_lbl = QLabel(sc.label.split("—")[0].strip())
        niveau_lbl.setStyleSheet(f"color:{color}; font-size:8pt; font-weight:600; border:none;")
        niveau_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        score_col.addWidget(score_num)
        score_col.addWidget(bar)
        score_col.addWidget(niveau_lbl)
        outer.addLayout(score_col)

        # Boutons
        btn_col = QVBoxLayout()
        btn_col.setSpacing(6)
        btn_call   = PrimaryButton("📞 Appeler")
        btn_wa     = SecondaryButton("💬 WhatsApp")
        btn_detail = SecondaryButton("Détail →")
        btn_call.setFixedWidth(110)
        btn_wa.setFixedWidth(110)
        btn_wa.setStyleSheet(
            "QPushButton{background:#E8F8F0;border:1px solid #A3DFC1;border-radius:6px;"
            "color:#0F6E56;font-weight:600;padding:4px 8px;}"
            "QPushButton:hover{background:#D1F2E2;}"
        )
        btn_detail.setFixedWidth(110)
        btn_call.clicked.connect(lambda: self.call_clicked.emit(self._row))
        btn_wa.clicked.connect(lambda: self._open_whatsapp_menu(btn_wa))
        btn_detail.clicked.connect(lambda: self.detail_clicked.emit(self._row))
        btn_col.addWidget(btn_call)
        btn_col.addWidget(btn_wa)
        btn_col.addWidget(btn_detail)
        outer.addLayout(btn_col)

    def _open_whatsapp_menu(self, anchor):
        from PySide6.QtWidgets import QMenu, QApplication, QMessageBox
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        from urllib.parse import quote
        did = self._row.get("id")
        if not did:
            return

        def _send(lang: str, mode: str):
            try:
                phone, msg = dao.build_relance_message(int(did), lang=lang)
            except Exception as e:
                QMessageBox.warning(self, "Relance", str(e))
                return
            if mode == "copy":
                cb = QApplication.clipboard()
                if cb is not None:
                    cb.setText(msg)
                QMessageBox.information(self, "Message copié", f"✅ Message ({lang.upper()}) copié.")
            else:
                if not phone:
                    QMessageBox.warning(self, "Téléphone manquant", "Aucun numéro de téléphone enregistré.")
                    return
                QDesktopServices.openUrl(QUrl(f"https://wa.me/{phone}?text={quote(msg)}"))

        menu = QMenu(self)
        menu.addAction("💬 WhatsApp (Français)", lambda: _send("fr", "wa"))
        menu.addAction("💬 WhatsApp (العربية)", lambda: _send("ar", "wa"))
        menu.addSeparator()
        menu.addAction("📋 Copier SMS (Français)", lambda: _send("fr", "copy"))
        menu.addAction("📋 Copier SMS (العربية)", lambda: _send("ar", "copy"))
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))


class WeightSlider(QWidget):
    changed = Signal()

    def __init__(self, label: str, key: str, max_val: int, parent=None):
        super().__init__(parent)
        self.key = key
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        lbl = QLabel(label)
        lbl.setStyleSheet("font-size:9pt; color:#555;")
        lbl.setFixedWidth(170)
        lay.addWidget(lbl)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, max_val)
        self._slider.setValue(DEFAULT_WEIGHTS.get(key, 10))
        self._slider.setFixedWidth(120)
        self._slider.valueChanged.connect(self._on_change)
        lay.addWidget(self._slider)

        self._val_lbl = QLabel(str(self._slider.value()))
        self._val_lbl.setStyleSheet("font-size:9pt; font-weight:600; color:#1A1A2E; min-width:24px;")
        self._val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self._val_lbl)

    def _on_change(self, v):
        self._val_lbl.setText(str(v))
        self.changed.emit()

    def value(self) -> int:
        return self._slider.value()

    def set_value(self, v: int):
        self._slider.setValue(v)


class AppelsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#F5F6FA;")
        self._weights = dict(DEFAULT_WEIGHTS)
        self._scored_rows: list[dict] = []

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Panneau gauche : file d'appels ───────────────────────────────
        left = QWidget()
        left.setStyleSheet("background:#F5F6FA;")
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(24, 20, 12, 12)
        left_lay.setSpacing(12)

        # Titre
        title_row = QHBoxLayout()
        t = QLabel("📞 File d'appels prioritaires")
        t.setFont(_F(18,True))
        t.setStyleSheet("color:#1A1A2E;")
        title_row.addWidget(t)
        title_row.addStretch()
        btn_recalc = PrimaryButton("↻ Recalculer")
        btn_recalc.clicked.connect(self.refresh)
        title_row.addWidget(btn_recalc)
        left_lay.addLayout(title_row)

        # KPI niveaux
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self._kpi = {}
        for niveau, label, color in [
            ("critique",    "Critique",   C_RED),
            ("prioritaire", "Prioritaire",C_AMBER),
            ("surveiller",  "Surveiller", C_BLUE),
            ("pause",       "Pause",      C_GRAY),
        ]:
            w = QFrame()
            w.setStyleSheet(f"background:white; border-radius:8px; border:1px solid #EEE;")
            w.setFixedHeight(64)
            wl = QVBoxLayout(w)
            wl.setContentsMargins(12, 8, 12, 8)
            wl.setSpacing(2)
            cnt = QLabel("0")
            cnt.setFont(_F(18,True))
            cnt.setStyleSheet(f"color:{color}; border:none;")
            lbl = QLabel(label)
            lbl.setStyleSheet("color:#888; font-size:8pt; border:none;")
            wl.addWidget(cnt)
            wl.addWidget(lbl)
            self._kpi[niveau] = cnt
            kpi_row.addWidget(w, 1)
        left_lay.addLayout(kpi_row)

        # Filtre niveau
        filt_row = QHBoxLayout()
        filt_row.addWidget(QLabel("Afficher :"))
        self._cmb_niveau = QComboBox()
        self._cmb_niveau.setFixedHeight(32)
        self._cmb_niveau.setStyleSheet("""
            QComboBox { border:1px solid #DDD; border-radius:6px;
                        padding:0 10px; font-size:10pt; background:white; }
        """)
        for val, lbl in [
            ("tous", "Tous"), ("critique","Critique"),
            ("prioritaire","Prioritaire"), ("surveiller","À surveiller"),
        ]:
            self._cmb_niveau.addItem(lbl, val)
        self._cmb_niveau.currentIndexChanged.connect(self._apply_filter)
        filt_row.addWidget(self._cmb_niveau)
        filt_row.addStretch()
        self._lbl_total = QLabel("0 dossiers")
        self._lbl_total.setStyleSheet("color:#888; font-size:9pt;")
        filt_row.addWidget(self._lbl_total)
        left_lay.addLayout(filt_row)

        # Scroll liste
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background:#F5F6FA;")
        self._list_container = QWidget()
        self._list_lay = QVBoxLayout(self._list_container)
        self._list_lay.setContentsMargins(0, 0, 8, 0)
        self._list_lay.setSpacing(8)
        self._list_lay.addStretch()
        scroll.setWidget(self._list_container)
        left_lay.addWidget(scroll, 1)

        root.addWidget(left, 7)

        # ── Séparateur ───────────────────────────────────────────────────
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet("color:#EEE;")
        root.addWidget(sep)

        # ── Panneau droit : poids algo ────────────────────────────────────
        right = QWidget()
        right.setStyleSheet("background:white; border-left:1px solid #EEE;")
        right.setFixedWidth(310)
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(16, 20, 16, 16)
        right_lay.setSpacing(10)

        rt = QLabel("⚙️  Paramètres scoring")
        rt.setFont(_F(13,True))
        rt.setStyleSheet("color:#1A1A2E;")
        right_lay.addWidget(rt)

        # Profils
        prof_row = QHBoxLayout()
        prof_row.addWidget(QLabel("Profil :"))
        self._cmb_profile = QComboBox()
        self._cmb_profile.setStyleSheet("""
            QComboBox { border:1px solid #DDD; border-radius:6px;
                        padding:0 8px; font-size:9pt; background:white; }
        """)
        for k, v in [("custom","Personnalisé"),("agressif","Agressif"),
                     ("prescription","Prescription"),("amiable","Amiable")]:
            self._cmb_profile.addItem(v, k)
        self._cmb_profile.currentIndexChanged.connect(self._load_profile)
        prof_row.addWidget(self._cmb_profile)
        right_lay.addLayout(prof_row)

        right_lay.addWidget(SectionTitle("Critères financiers"))
        self._sliders: dict[str, WeightSlider] = {}
        slider_defs = [
            ("Montant créance",        "w_montant",      30),
            ("Intérêts cumulés",       "w_interets",     15),
            ("Nb chèques (frais)",     "w_frais",        10),
            ("Ancienneté (jours)",     "w_anciennete",   20),
            ("Risque prescription",    "w_prescription", 30),
            ("Délai depuis relance",   "w_relance",      15),
            ("Incidents (refus…)",     "w_incidents",    15),
            ("Promesses rompues",      "w_promesses",    15),
            ("Accord rompu",           "w_rupture",      10),
            ("Retard RDV planifié",    "w_retard_rdv",   10),
            ("Dossier peu relancé",    "w_inactivite",   10),
            ("Urgence statut",         "w_statut",       10),
        ]
        sections = [
            ("Critères financiers",       slice(0, 3)),
            ("Critères temporels",        slice(3, 6)),
            ("Critères comportementaux",  slice(6, 9)),
            ("Critères contextuels",      slice(9, 12)),
        ]
        for sec_title, slc in sections:
            right_lay.addWidget(SectionTitle(sec_title))
            for label, key, mx in slider_defs[slc]:
                sl = WeightSlider(label, key, mx)
                sl.changed.connect(self._weights_changed)
                self._sliders[key] = sl
                right_lay.addWidget(sl)

        # Total
        self._lbl_total_w = QLabel("Total : 100 pts")
        self._lbl_total_w.setStyleSheet(
            "color:#0F6E56; font-weight:700; font-size:10pt; padding:6px 0;"
        )
        right_lay.addWidget(self._lbl_total_w)

        btn_apply = PrimaryButton("✓ Appliquer & Recalculer")
        btn_apply.clicked.connect(self.refresh)
        right_lay.addWidget(btn_apply)

        right_lay.addStretch()
        root.addWidget(right)

        self.refresh()

    # ────────────────────────────────────────────────────────────────────
    def refresh(self):
        self._collect_weights()
        try:
            rows = dao.liste_appels_prioritaires(limit=300)
        except Exception:
            return
        scored = []
        for r in rows:
            sc = score_from_row(r, self._weights)
            # Mettre à jour score en DB (async serait mieux, ok pour <1000)
            dao.update_score(r["id"], sc.total)
            scored.append({**r, "_sc": sc})
        scored.sort(key=lambda x: x["_sc"].total, reverse=True)
        self._scored_rows = scored
        self._update_kpi(scored)
        self._apply_filter()

    def _collect_weights(self):
        total = 0
        for key, sl in self._sliders.items():
            v = sl.value()
            self._weights[key] = v
            total += v
        self._lbl_total_w.setText(f"Total : {total} pts")
        color = "#0F6E56" if total == 100 else "#A32D2D"
        self._lbl_total_w.setStyleSheet(
            f"color:{color}; font-weight:700; font-size:10pt; padding:6px 0;"
        )

    def _update_kpi(self, scored: list):
        counts = {"critique": 0, "prioritaire": 0, "surveiller": 0, "pause": 0}
        for r in scored:
            counts[r["_sc"].niveau] = counts.get(r["_sc"].niveau, 0) + 1
        for k, lbl in self._kpi.items():
            lbl.setText(str(counts.get(k, 0)))

    def _apply_filter(self):
        niveau = self._cmb_niveau.currentData()
        # Vider la liste
        while self._list_lay.count() > 1:
            item = self._list_lay.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()

        filtered = [r for r in self._scored_rows
                    if niveau == "tous" or r["_sc"].niveau == niveau]
        self._lbl_total.setText(f"{len(filtered)} dossiers")

        for i, row in enumerate(filtered[:100]):
            card = PriorityCard(i + 1, row, row["_sc"])
            card.call_clicked.connect(self._on_call)
            card.detail_clicked.connect(self._on_detail)
            self._list_lay.insertWidget(self._list_lay.count() - 1, card)

    def _weights_changed(self):
        self._collect_weights()

    def _load_profile(self, _):
        key = self._cmb_profile.currentData()
        if key == "custom":
            return
        profile = PROFILES.get(key, {})
        for k, sl in self._sliders.items():
            if k in profile:
                sl.set_value(profile[k])
        self._collect_weights()

    def _on_call(self, row: dict):
        dlg = ActionDialog(row["id"], row.get("raison_sociale", ""), self)
        if dlg.exec():
            self.refresh()

    def _on_detail(self, row: dict):
        from ui.dialogs.detail_dialog import DetailDialog
        
        # Récupérer la liste filtrée des IDs des dossiers (limité à 100 comme dans l'affichage)
        niveau = self._cmb_niveau.currentData()
        filtered_ids = [
            r["id"] for r in self._scored_rows
            if niveau == "tous" or r["_sc"].niveau == niveau
        ]
        
        dlg = DetailDialog(row["id"], parent=self, dossier_ids=filtered_ids[:100])
        dlg.exec()
        self.refresh()

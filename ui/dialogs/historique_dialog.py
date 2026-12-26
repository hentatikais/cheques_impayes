"""
ui/dialogs/historique_dialog.py — Historique des numéros et transitions d'un dossier
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QScrollArea, QWidget
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

import core.dao as dao
from ui.font_helper import sans as _F
from ui.widgets import SecondaryButton, fmt_dt, fmt_money

TYPE_COLORS = {
    "interne":        ("#185FA5", "#E6F1FB", "📁 Classement interne"),
    "src":            ("#854F0B", "#FAEEDA", "🏢 Société de recouvrement"),
    "irrecouvrables": ("#A32D2D", "#FCEBEB", "❌ Irrécouvrable"),
    "judiciaire":     ("#534AB7", "#EEEDFE", "⚖️ Judiciaire"),
    "ancien":         ("#5F5E5A", "#F1EFE8", "🕐 Ancien numéro"),
}


class HistoriqueDialog(QDialog):
    def __init__(self, dossier_id: int, numero_dossier: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Historique des numéros — {numero_dossier}")
        self.setMinimumWidth(620)
        self.setMinimumHeight(480)
        self._did = dossier_id
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)

        # Header
        hdr = QFrame()
        hdr.setFixedHeight(64)
        hdr.setStyleSheet("background:#1A1A2E;")
        hl = QHBoxLayout(hdr); hl.setContentsMargins(20,0,20,0)
        t = QLabel("📋  Trajectoire du dossier")
        t.setFont(_F(14,True)); t.setStyleSheet("color:#9FE1CB;border:none;")
        hl.addWidget(t)
        outer.addWidget(hdr)

        # Info dossier
        dos = dao.get_dossier(self._did)
        if dos:
            info_w = QLabel(
                f"<b>{dos.get('raison_sociale','')}</b>  ·  "
                f"{dos.get('nb_cheques',0)} chèque(s)  ·  "
                f"Capital : {fmt_money(dos.get('montant_total',0))}  ·  "
                f"Ancienneté : {dos.get('anciennete_jours',0)} jours"
            )
            info_w.setTextFormat(Qt.TextFormat.RichText)
            info_w.setStyleSheet(
                "background:#F5F6FA;border-bottom:1px solid #EEE;"
                "padding:10px 20px;font-size:10pt;"
            )
            outer.addWidget(info_w)

        # Timeline scrollable
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget(); container.setStyleSheet("background:white;")
        scroll.setWidget(container)
        cl = QVBoxLayout(container); cl.setContentsMargins(24,20,24,20); cl.setSpacing(0)

        historique = dao.list_historique_numeros(self._did)

        if not historique:
            lbl = QLabel("Aucun historique de numéros.")
            lbl.setStyleSheet("color:#888;padding:20px;")
            cl.addWidget(lbl)
        else:
            for i, h in enumerate(historique):
                cl.addWidget(self._make_step(h, i, len(historique)))

        cl.addStretch()
        outer.addWidget(scroll, 1)

        # Bouton fermer
        foot = QFrame(); foot.setFixedHeight(52)
        foot.setStyleSheet("background:white;border-top:1px solid #EEE;")
        fl = QHBoxLayout(foot); fl.setContentsMargins(20,0,20,0)
        fl.addStretch()
        btn = SecondaryButton("Fermer"); btn.clicked.connect(self.accept)
        fl.addWidget(btn)
        outer.addWidget(foot)

    def _make_step(self, h: dict, idx: int, total: int) -> QWidget:
        typ = h.get("type_numero","interne")
        fg, bg, type_lbl = TYPE_COLORS.get(typ, ("#555","#F5F5F5","—"))
        is_last = (idx == total - 1)

        w = QWidget()
        lay = QHBoxLayout(w); lay.setContentsMargins(0,0,0,0); lay.setSpacing(0)

        # Ligne verticale + point
        timeline_w = QWidget(); timeline_w.setFixedWidth(40)
        tl = QVBoxLayout(timeline_w); tl.setContentsMargins(0,0,0,0); tl.setSpacing(0)

        # Trait supérieur
        if idx > 0:
            top_line = QFrame(); top_line.setFixedHeight(12)
            top_line.setStyleSheet("background:#DDD;margin:0 19px;")
            tl.addWidget(top_line)

        # Point coloré
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{fg};font-size:12pt;")
        dot.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        dot.setFixedHeight(20)
        tl.addWidget(dot)

        # Trait inférieur
        if not is_last:
            bot_line = QFrame(); bot_line.setFixedHeight(12)
            bot_line.setStyleSheet("background:#DDD;margin:0 19px;")
            tl.addWidget(bot_line)

        lay.addWidget(timeline_w)

        # Contenu
        card = QFrame()
        margin_bottom = 4 if not is_last else 0
        card.setStyleSheet(f"""
            QFrame{{
                background:{bg};border-radius:8px;
                border-left:4px solid {fg};
                margin:4px 0 {margin_bottom}px 0;
            }}
        """)
        cl = QVBoxLayout(card); cl.setContentsMargins(14,10,14,10); cl.setSpacing(4)

        # Ligne 1 : type + numéro
        top = QHBoxLayout()
        type_lbl_w = QLabel(type_lbl)
        type_lbl_w.setFont(_F(10,True))
        type_lbl_w.setStyleSheet(f"color:{fg};border:none;")
        top.addWidget(type_lbl_w)
        top.addStretch()
        date_lbl = QLabel(fmt_dt(h.get("date_affectation") or h.get("created_at","")))
        date_lbl.setStyleSheet("color:#AAA;font-size:8pt;border:none;")
        top.addWidget(date_lbl)
        cl.addLayout(top)

        # Numéro principal
        num_lbl = QLabel(h.get("numero",""))
        num_lbl.setFont(_F(13,True))
        num_lbl.setStyleSheet(f"color:{fg};font-family:Consolas,monospace;border:none;")
        cl.addWidget(num_lbl)

        # Source
        if h.get("source"):
            src_lbl = QLabel(f"Source : {h['source']}")
            src_lbl.setStyleSheet("color:#888;font-size:8pt;border:none;")
            cl.addWidget(src_lbl)

        # Notes
        if h.get("notes"):
            notes_lbl = QLabel(h["notes"])
            notes_lbl.setStyleSheet("color:#555;font-size:9pt;border:none;")
            notes_lbl.setWordWrap(True)
            cl.addWidget(notes_lbl)

        lay.addWidget(card, 1)
        return w

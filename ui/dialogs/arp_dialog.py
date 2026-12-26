"""
ui/dialogs/arp_dialog.py — Enregistrement d'une ARP sur un chèque impayé
=========================================================================
ARP = Attestation de Reconstitution de Provision
Ce dialog permet :
  • de saisir la date et la référence bancaire de l'ARP
  • de choisir entre :
      - "ARP reçue uniquement" (représentation en attente)
      - "ARP + encaissement immédiat" (solde le chèque)
"""
from __future__ import annotations
from datetime import date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QLineEdit, QDateEdit, QCheckBox, QMessageBox, QComboBox
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QFont

import core.dao as dao
from ui.font_helper import sans as _F
from ui.widgets import PrimaryButton, SecondaryButton, fmt_money


class ArpDialog(QDialog):
    """Dialog de saisie d'une ARP sur un chèque impayé."""

    def __init__(self, cheque_id: int, parent=None):
        super().__init__(parent)
        self._cheque_id = cheque_id

        # Charger les infos du chèque et l'agent du dossier
        rows = dao.query("""
            SELECT c.*, d.agent_responsable 
            FROM cheques c 
            JOIN dossiers d ON c.dossier_id = d.id 
            WHERE c.id=?
        """, (cheque_id,))
        self._chq = rows[0] if rows else {}

        self.setWindowTitle("🏦 ARP — Attestation de Reconstitution de Provision")
        self.setMinimumWidth(520)
        self.setMaximumWidth(560)
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Header ────────────────────────────────────────────────────────────
        hdr = QFrame()
        hdr.setFixedHeight(80)
        hdr.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 #1A5276,stop:1 #2E86C1);"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(24, 0, 24, 0)

        icon = QLabel("🏦")
        icon.setStyleSheet("font-size:21pt;border:none;background:transparent;")
        title_col = QVBoxLayout()
        title_col.setSpacing(2)

        t1 = QLabel("Attestation de Reconstitution de Provision")
        t1.setFont(_F(13, True))
        t1.setStyleSheet("color:white;border:none;background:transparent;")

        num = self._chq.get("numero_cheque", "—")
        mnt = float(self._chq.get("montant", 0))
        banque = self._chq.get("banque", "—")
        t2 = QLabel(f"Chèque N° {num}  ·  {fmt_money(mnt)}  ·  {banque}")
        t2.setStyleSheet("color:#AED6F1;font-size:8pt;border:none;background:transparent;")

        title_col.addWidget(t1)
        title_col.addWidget(t2)
        hl.addWidget(icon)
        hl.addSpacing(12)
        hl.addLayout(title_col, 1)
        outer.addWidget(hdr)

        # ── Corps ─────────────────────────────────────────────────────────────
        body = QFrame()
        body.setStyleSheet("background:#F8F9FA;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(28, 24, 28, 16)
        bl.setSpacing(16)

        # Info context
        info = QFrame()
        info.setStyleSheet(
            "background:#EBF5FB;border-radius:8px;"
            "border-left:4px solid #2E86C1;"
        )
        il = QVBoxLayout(info)
        il.setContentsMargins(14, 10, 14, 10)
        il.setSpacing(3)

        motif = self._chq.get("motif_refus", "") or "Provision insuffisante"
        il.addWidget(self._mk_label(
            f"Motif retour initial : <b>{motif}</b>", "#1A5276", 12))
        il.addWidget(self._mk_label(
            "La reconstitution de provision autorise la représentation du chèque "
            "ou son encaissement direct.", "#2471A3", 11))
        bl.addWidget(info)

        # Date ARP
        bl.addWidget(self._section("Date de l'ARP"))
        self._date_arp = QDateEdit()
        self._date_arp.setCalendarPopup(True)
        self._date_arp.setDate(QDate.currentDate())
        self._date_arp.setDisplayFormat("dd/MM/yyyy")
        self._date_arp.setStyleSheet(self._input_style())
        self._date_arp.setFixedHeight(38)
        bl.addWidget(self._date_arp)

        # Référence bancaire
        bl.addWidget(self._section("Référence bancaire / N° ARP"))
        self._ref = QLineEdit()
        self._ref.setPlaceholderText("ex: ARP-2026-04512  ou  BC-12345")
        self._ref.setStyleSheet(self._input_style())
        self._ref.setFixedHeight(38)
        bl.addWidget(self._ref)

        # Agent
        bl.addWidget(self._section("Agent responsable (optionnel)"))
        self._agent = QComboBox()
        self._agent.setEditable(True)
        self._agent.setStyleSheet(self._input_style())
        self._agent.setFixedHeight(38)
        self._agent.addItem("")
        for a in dao.list_agents(actifs_uniquement=True):
            self._agent.addItem(a["nom"])
            
        # Par défaut : Agent du dossier ou Agent Principal
        def_agent = self._chq.get("agent_responsable") or "Agent Principal"
        self._agent.setCurrentText(def_agent)
        bl.addWidget(self._agent)

        # Choix encaissement
        enc_frame = QFrame()
        enc_frame.setStyleSheet(
            "background:white;border-radius:10px;"
            "border:1px solid #D5E8D4;"
        )
        enc_lay = QVBoxLayout(enc_frame)
        enc_lay.setContentsMargins(16, 14, 16, 14)
        enc_lay.setSpacing(8)

        self._chk_encaisser = QCheckBox(
            "  Encaisser immédiatement le chèque"
        )
        self._chk_encaisser.setFont(_F(12, True))
        self._chk_encaisser.setStyleSheet(
            "color:#1D6A39;"
            "QCheckBox::indicator{width:18px;height:18px;}"
            "QCheckBox::indicator:unchecked{border:2px solid #AAA;border-radius:3px;}"
            "QCheckBox::indicator:checked{background:#1D9E75;border:2px solid #1D9E75;border-radius:3px;}"
        )
        enc_note = QLabel(
            "✓ Coché = ARP reçue ET chèque encaissé — le chèque sera marqué « Réglé ».\n"
            "✗ Non coché = ARP reçue mais représentation encore en attente."
        )
        enc_note.setStyleSheet("color:#555;font-size:8pt;border:none;background:transparent;")
        enc_note.setWordWrap(True)

        enc_lay.addWidget(self._chk_encaisser)
        enc_lay.addWidget(enc_note)
        bl.addWidget(enc_frame)

        outer.addWidget(body, 1)

        # ── Footer ────────────────────────────────────────────────────────────
        foot = QFrame()
        foot.setFixedHeight(60)
        foot.setStyleSheet("background:white;border-top:1px solid #EEE;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(20, 0, 20, 0)
        fl.setSpacing(10)
        fl.addStretch()

        btn_cancel = SecondaryButton("Annuler")
        btn_cancel.clicked.connect(self.reject)

        btn_ok = PrimaryButton("✅ Enregistrer l'ARP")
        btn_ok.setStyleSheet(
            "QPushButton{background:#1A5276;color:white;font-weight:bold;"
            "border-radius:8px;font-size:10pt;padding:0 20px;}"
            "QPushButton:hover{background:#154360;}"
        )
        btn_ok.clicked.connect(self._save)

        fl.addWidget(btn_cancel)
        fl.addWidget(btn_ok)
        outer.addWidget(foot)

    # ── Helpers ───────────────────────────────────────────────────────────────
    def _section(self, text: str) -> QLabel:
        lb = QLabel(text)
        lb.setFont(_F(11, True))
        lb.setStyleSheet("color:#555;margin-top:4px;")
        return lb

    def _mk_label(self, html: str, color: str, size: int) -> QLabel:
        lb = QLabel()
        lb.setText(html)
        lb.setStyleSheet(f"color:{color};font-size:{size}px;border:none;background:transparent;")
        lb.setWordWrap(True)
        return lb

    def _input_style(self) -> str:
        return (
            "QLineEdit,QDateEdit,QComboBox{background:white;border:1px solid #D0D6E0;"
            "border-radius:6px;padding:0 10px;font-size:10pt;color:#222;}"
            "QLineEdit:focus,QDateEdit:focus,QComboBox:focus{border-color:#2E86C1;}"
        )

    # ── Sauvegarde ────────────────────────────────────────────────────────────
    def _save(self):
        arp_date = self._date_arp.date().toString("yyyy-MM-dd")
        arp_ref  = self._ref.text().strip()
        agent    = self._agent.currentText().strip()
        encaisser = self._chk_encaisser.isChecked()

        if not arp_ref:
            QMessageBox.warning(
                self, "Champ requis",
                "Veuillez saisir la référence bancaire de l'ARP."
            )
            return

        try:
            dao.marquer_arp(
                cheque_id=self._cheque_id,
                arp_date=arp_date,
                arp_ref=arp_ref,
                encaisser=encaisser,
                agent=agent,
            )
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

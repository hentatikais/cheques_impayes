"""
ui/dialogs/echeancier_dialog.py — Création d'un échéancier de paiement pour un dossier
Permet de définir N versements avec date et montant, générés automatiquement
ou saisis manuellement.
"""
from __future__ import annotations
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QDoubleSpinBox, QSpinBox, QFormLayout, QMessageBox, QFrame,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView,
    QDateEdit, QGroupBox, QPushButton, QCheckBox
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QBrush, QColor
from ui.font_helper import sans as _F
from ui.widgets import PrimaryButton, SecondaryButton, DangerButton, fmt_money
import core.dao as dao


class EcheancierDialog(QDialog):
    """Dialogue de création d'un échéancier de paiement par versements."""

    def __init__(self, dossier_id: int, parent=None):
        super().__init__(parent)
        self._did = dossier_id
        self.setWindowTitle("Créer un échéancier de paiement")
        self.setMinimumSize(700, 640)
        self.setModal(True)

        dos = dao.get_dossier(dossier_id)
        if not dos:
            self._dos: dict = {}
            QMessageBox.critical(self, "Erreur", "Dossier introuvable.")
            self.reject()
            return
        self._dos = dos

        self._total_du = float(self._dos.get("total_creance") or 0)
        self._versements: list[dict] = []  # {numero, montant, date}

        self._build_ui()

    # ── Construction UI ──────────────────────────────────────────────────────
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setSpacing(12)
        outer.setContentsMargins(20, 20, 20, 16)

        # ── En-tête ──────────────────────────────────────────────────────
        hdr = QFrame()
        hdr.setStyleSheet("background:#1A1A2E; border-radius:8px;")
        hl = QVBoxLayout(hdr)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(4)
        hn = QLabel(f"Dossier : <b>{self._dos.get('numero_dossier','')}</b>  —  "
                    f"{self._dos.get('raison_sociale','')}")
        hn.setStyleSheet("color:#9FE1CB; font-size:10pt; border:none;")
        hn.setTextFormat(Qt.TextFormat.RichText)
        total_lbl = QLabel(f"Total dû : <b>{fmt_money(self._total_du)}</b>")
        total_lbl.setStyleSheet("color:#F9A825; font-size:9pt; border:none;")
        total_lbl.setTextFormat(Qt.TextFormat.RichText)
        hl.addWidget(hn)
        hl.addWidget(total_lbl)
        outer.addWidget(hdr)

        # ── Section 1 : Génération automatique ───────────────────────────
        grp_gen = QGroupBox("① Génération automatique")
        grp_gen.setStyleSheet(
            "QGroupBox{font-weight:bold;font-size:9pt;border:1px solid #DDD;"
            "border-radius:8px;margin-top:8px;padding-top:12px;}"
            "QGroupBox::title{subcontrol-origin:margin;left:12px;padding:0 4px;}"
        )
        gen_l = QFormLayout(grp_gen)
        gen_l.setSpacing(10)

        self._spin_nb = QSpinBox()
        self._spin_nb.setRange(1, 60)
        self._spin_nb.setValue(3)
        self._spin_nb.setFixedHeight(34)
        gen_l.addRow("Nombre de versements :", self._spin_nb)

        self._spin_montant_gen = QDoubleSpinBox()
        self._spin_montant_gen.setRange(0, 9999999)
        self._spin_montant_gen.setDecimals(3)
        self._spin_montant_gen.setSuffix(" DT")
        self._spin_montant_gen.setValue(
            round(self._total_du / 3, 3) if self._total_du > 0 else 0
        )
        self._spin_montant_gen.setFixedHeight(34)
        gen_l.addRow("Montant par versement :", self._spin_montant_gen)

        self._date_debut = QDateEdit()
        self._date_debut.setCalendarPopup(True)
        self._date_debut.setDisplayFormat("dd/MM/yyyy")
        # Par défaut : 1er du mois prochain
        today = date.today()
        debut = date(today.year, today.month, 1) + relativedelta(months=1)
        self._date_debut.setDate(QDate(debut.year, debut.month, debut.day))
        self._date_debut.setFixedHeight(34)
        gen_l.addRow("Première échéance :", self._date_debut)

        self._cmb_freq = QComboBox()
        self._cmb_freq.addItems(["Mensuel", "Bimensuel (2x/mois)", "Trimestriel"])
        self._cmb_freq.setFixedHeight(34)
        gen_l.addRow("Fréquence :", self._cmb_freq)

        # Lier nb versements → recalcule montant
        self._spin_nb.valueChanged.connect(self._on_nb_changed)

        btn_gen = PrimaryButton("⚡ Générer automatiquement")
        btn_gen.clicked.connect(self._generate)
        gen_l.addRow("", btn_gen)

        outer.addWidget(grp_gen)

        # ── Section 2 : Tableau des versements ───────────────────────────
        grp_tbl = QGroupBox("② Versements (modifiables)")
        grp_tbl.setStyleSheet(
            "QGroupBox{font-weight:bold;font-size:9pt;border:1px solid #DDD;"
            "border-radius:8px;margin-top:8px;padding-top:12px;}"
            "QGroupBox::title{subcontrol-origin:margin;left:12px;padding:0 4px;}"
        )
        tbl_lay = QVBoxLayout(grp_tbl)

        self._tbl = QTableWidget(0, 3)
        self._tbl.setHorizontalHeaderLabels(["N°", "Montant (DT)", "Date échéance"])
        self._tbl.verticalHeader().setVisible(False)
        self._tbl.setColumnWidth(0, 40)
        self._tbl.setColumnWidth(1, 150)
        self._tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tbl.setFixedHeight(200)
        self._tbl.setStyleSheet("""
            QTableWidget{border:1px solid #EEE;border-radius:6px;font-size:10pt;}
            QHeaderView::section{background:#F8F9FA;color:#666;font-size:9pt;
                font-weight:600;border:none;border-bottom:1px solid #EEE;padding:6px;}
        """)
        tbl_lay.addWidget(self._tbl)

        tbl_btns = QHBoxLayout()
        btn_add_line = SecondaryButton("+ Ajouter une ligne")
        btn_del_line = SecondaryButton("🗑 Supprimer sélection")
        btn_add_line.clicked.connect(self._add_line)
        btn_del_line.clicked.connect(self._del_line)
        tbl_btns.addWidget(btn_add_line)
        tbl_btns.addWidget(btn_del_line)
        tbl_btns.addStretch()
        self._lbl_total_ech = QLabel("")
        self._lbl_total_ech.setStyleSheet("color:#555;font-size:9pt;")
        tbl_btns.addWidget(self._lbl_total_ech)
        tbl_lay.addLayout(tbl_btns)

        self._tbl.itemChanged.connect(self._update_total_label)
        outer.addWidget(grp_tbl)

        # ── Option clôture ────────────────────────────────────────────────
        self._chk_accord = QCheckBox(
            "Marquer le dossier comme 'Accord amiable' (statut amiable)"
        )
        self._chk_accord.setChecked(True)
        outer.addWidget(self._chk_accord)

        # ── Boutons ───────────────────────────────────────────────────────
        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = SecondaryButton("Annuler")
        self._btn_ok = PrimaryButton("✓ Enregistrer l'échéancier")
        btn_cancel.clicked.connect(self.reject)
        self._btn_ok.clicked.connect(self._on_save)
        self._btn_ok.setEnabled(False)
        btns.addWidget(btn_cancel)
        btns.addWidget(self._btn_ok)
        outer.addLayout(btns)

    # ── Logique ──────────────────────────────────────────────────────────────
    def _on_nb_changed(self, nb: int):
        if self._total_du > 0 and nb > 0:
            self._spin_montant_gen.setValue(round(self._total_du / nb, 3))

    def _generate(self):
        """Génère automatiquement les lignes selon les paramètres."""
        nb = self._spin_nb.value()
        montant = self._spin_montant_gen.value()
        freq = self._cmb_freq.currentText()

        qd = self._date_debut.date()
        d = date(qd.year(), qd.month(), qd.day())

        # Vider le tableau
        self._tbl.blockSignals(True)
        self._tbl.setRowCount(0)

        for i in range(nb):
            r = self._tbl.rowCount()
            self._tbl.insertRow(r)
            self._tbl.setRowHeight(r, 34)

            # Montant : dernier versement = ajustement
            if i == nb - 1 and nb > 1:
                m_adj = round(self._total_du - montant * (nb - 1), 3)
                m_adj = max(m_adj, montant)  # pas négatif
                m = m_adj
            else:
                m = montant

            num_item = QTableWidgetItem(str(i + 1))
            num_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._tbl.setItem(r, 0, num_item)

            mt_item = QTableWidgetItem(f"{m:.3f}")
            mt_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._tbl.setItem(r, 1, mt_item)

            dt_item = QTableWidgetItem(d.strftime("%Y-%m-%d"))
            dt_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._tbl.setItem(r, 2, dt_item)

            # Avancer la date selon fréquence
            if freq == "Mensuel":
                d = d + relativedelta(months=1)
            elif freq == "Bimensuel (2x/mois)":
                d = d + timedelta(days=15)
            else:  # Trimestriel
                d = d + relativedelta(months=3)

        self._tbl.blockSignals(False)
        self._update_total_label()
        self._btn_ok.setEnabled(self._tbl.rowCount() > 0)

    def _add_line(self):
        r = self._tbl.rowCount()
        self._tbl.insertRow(r)
        self._tbl.setRowHeight(r, 34)
        num_item = QTableWidgetItem(str(r + 1))
        num_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tbl.setItem(r, 0, num_item)
        self._tbl.setItem(r, 1, QTableWidgetItem("0.000"))
        today = date.today()
        self._tbl.setItem(r, 2, QTableWidgetItem(today.strftime("%Y-%m-%d")))
        self._update_total_label()
        self._btn_ok.setEnabled(True)

    def _del_line(self):
        rows = sorted(set(i.row() for i in self._tbl.selectedItems()), reverse=True)
        for r in rows:
            self._tbl.removeRow(r)
        self._update_total_label()
        self._btn_ok.setEnabled(self._tbl.rowCount() > 0)

    def _update_total_label(self):
        total = 0.0
        for r in range(self._tbl.rowCount()):
            it = self._tbl.item(r, 1)
            if it:
                try: total += float(it.text().replace(",", "."))
                except Exception: pass
        diff = total - self._total_du
        color = "#0F6E56" if abs(diff) < 0.01 else "#A32D2D"
        self._lbl_total_ech.setStyleSheet(f"color:{color};font-size:9pt;font-weight:600;")
        self._lbl_total_ech.setText(
            f"Total versements : {fmt_money(total)}  "
            f"({'✓ OK' if abs(diff) < 0.01 else f'Écart : {fmt_money(diff)}'})"
        )

    def _collect_versements(self) -> list[dict]:
        result = []
        for r in range(self._tbl.rowCount()):
            it_m = self._tbl.item(r, 1)
            it_d = self._tbl.item(r, 2)
            if not it_m or not it_d:
                continue
            try:
                m = float(it_m.text().replace(",", "."))
                d = it_d.text().strip()
                result.append({"numero": r + 1, "montant": m, "date": d})
            except Exception:
                pass
        return result

    def _on_save(self):
        versements = self._collect_versements()
        if not versements:
            QMessageBox.warning(self, "Vide", "Aucun versement à enregistrer.")
            return

        # Validation basique
        for v in versements:
            if v["montant"] <= 0:
                QMessageBox.warning(self, "Montant invalide",
                    f"Le versement {v['numero']} a un montant nul ou négatif.")
                return

        try:
            dao.create_echeancier(self._did, versements)

            # Enregistrement d'une action "Accord amiable"
            if self._chk_accord.isChecked():
                dao.update_dossier(self._did, {"statut": "amiable"})
                dao.add_action(
                    dossier_id  = self._did,
                    type_action = "Accord amiable",
                    resultat    = "Échéancier créé",
                    notes       = f"Échéancier de {len(versements)} versements enregistré."
                )

            QMessageBox.information(
                self, "Succès",
                f"✅ Échéancier créé : {len(versements)} versement(s) planifié(s)."
            )
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de créer l'échéancier :\n{e}")

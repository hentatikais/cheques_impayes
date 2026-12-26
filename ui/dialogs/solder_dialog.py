"""
ui/dialogs/solder_dialog.py — Enregistrement d'un paiement lié aux chèques
Layout 2 colonnes :
  Gauche  : ① Sélection des chèques  +  ② Situation financière
  Droite  : ③ Conditions de règlement  +  ④ Paiement encaissé
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QDoubleSpinBox, QCheckBox, QFormLayout, QMessageBox, QFrame,
    QLineEdit, QTableWidget, QTableWidgetItem, QAbstractItemView,
    QHeaderView, QGroupBox, QSizePolicy
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QBrush, QColor
from ui.font_helper import sans as _F
from ui.widgets import PrimaryButton, SecondaryButton, fmt_money
import core.dao as dao

_GRP_STYLE = (
    "QGroupBox{font-weight:700;font-size:9pt;color:#1A1A2E;"
    "border:1px solid #DDE3ED;border-radius:10px;"
    "margin-top:10px;padding-top:14px;background:white;}"
    "QGroupBox::title{subcontrol-origin:margin;left:14px;"
    "padding:0 6px;background:white;}"
)
_INPUT_STYLE = (
    "QDoubleSpinBox,QLineEdit,QComboBox{"
    "border:1px solid #CDD5E0;border-radius:6px;"
    "padding:0 8px;font-size:9pt;color:#222;background:white;}"
    "QDoubleSpinBox:focus,QLineEdit:focus,QComboBox:focus{"
    "border-color:#185FA5;}"
    "QDoubleSpinBox:disabled{background:#F3F4F6;color:#AAA;}"
)


class SolderDialog(QDialog):
    """
    Dialogue de règlement : sélection des chèques payés, saisie du montant,
    remise sur intérêts et/ou capital, clôture optionnelle du dossier.
    """
    def __init__(self, dossier_id: int, parent=None):
        super().__init__(parent)
        self._did = dossier_id
        self.setWindowTitle("Enregistrer un paiement")
        self.setMinimumSize(900, 740)
        self.setModal(True)

        dos = dao.get_dossier(dossier_id)
        if dos is None:
            QMessageBox.critical(self, "Erreur", "Dossier introuvable.")
            self.reject()
            return
        self._dos: dict = dos

        self._cheques = dao.list_cheques(dossier_id)
        self._cheques_impaye = [c for c in self._cheques if c.get("statut_cheque") != "regle"]

        self._build_ui()
        self._recalculate()

    # ────────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setSpacing(0)
        outer.setContentsMargins(0, 0, 0, 0)

        # ── En-tête ──────────────────────────────────────────────────────────
        hdr = QFrame()
        hdr.setFixedHeight(68)
        hdr.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 #1A1A2E,stop:1 #16213E);"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(24, 0, 24, 0)
        hl.setSpacing(16)
        icon = QLabel("💳")
        icon.setStyleSheet("font-size:18pt;border:none;background:transparent;")
        col = QVBoxLayout()
        col.setSpacing(2)
        hn = QLabel(f"Dossier : <b>{self._dos.get('numero_dossier','')}</b>")
        hn.setStyleSheet("color:#9FE1CB;font-size:10pt;border:none;background:transparent;")
        hn.setTextFormat(Qt.TextFormat.RichText)
        hd = QLabel(self._dos.get("raison_sociale", ""))
        hd.setStyleSheet("color:#8899AA;font-size:8pt;border:none;background:transparent;")
        col.addWidget(hn); col.addWidget(hd)
        hl.addWidget(icon); hl.addLayout(col, 1)
        outer.addWidget(hdr)

        # ── Corps 2 colonnes ─────────────────────────────────────────────────
        body = QFrame()
        body.setStyleSheet("background:#F4F6FB;")
        bl = QHBoxLayout(body)
        bl.setContentsMargins(18, 18, 18, 14)
        bl.setSpacing(18)

        # ═══════════════ COLONNE GAUCHE ═══════════════
        left = QVBoxLayout()
        left.setSpacing(14)

        # ① Sélection des chèques
        grp_chq = QGroupBox("① Chèques à régler")
        grp_chq.setStyleSheet(_GRP_STYLE)
        gl = QVBoxLayout(grp_chq)
        gl.setSpacing(8)
        gl.setContentsMargins(14, 8, 14, 12)

        if not self._cheques_impaye:
            ok_lbl = QLabel("✓ Tous les chèques sont déjà réglés.")
            ok_lbl.setStyleSheet("color:#1D9E75;font-size:9pt;padding:8px;")
            gl.addWidget(ok_lbl)
        else:
            hint = QLabel("Cochez les chèques encaissés par votre société :")
            hint.setStyleSheet("color:#888;font-size:8pt;")
            gl.addWidget(hint)

            self._tbl = QTableWidget(0, 4)
            self._tbl.setHorizontalHeaderLabels(["✓", "N° Chèque", "Montant", "Date"])
            self._tbl.verticalHeader().setVisible(False)
            self._tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            self._tbl.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
            self._tbl.setColumnWidth(0, 36)
            self._tbl.setColumnWidth(1, 130)
            self._tbl.setColumnWidth(2, 100)
            self._tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
            self._tbl.setFixedHeight(min(36 + len(self._cheques_impaye) * 32, 200))
            self._tbl.setStyleSheet("""
                QTableWidget{border:1px solid #DDE3ED;border-radius:6px;
                             font-size:10pt;background:white;}
                QHeaderView::section{background:#F8F9FA;color:#666;font-size:9pt;
                    font-weight:600;border:none;border-bottom:1px solid #EEE;padding:5px;}
                QTableWidget::item{padding:4px 6px;}
            """)
            self._checks: list[QCheckBox] = []

            for i, chq in enumerate(self._cheques_impaye):
                self._tbl.insertRow(i)
                self._tbl.setRowHeight(i, 32)
                chk = QCheckBox()
                chk.toggled.connect(self._recalculate)
                self._checks.append(chk)
                chk_w = QFrame()
                chk_l = QHBoxLayout(chk_w)
                chk_l.addWidget(chk)
                chk_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
                chk_l.setContentsMargins(0, 0, 0, 0)
                self._tbl.setCellWidget(i, 0, chk_w)
                for col_idx, val in enumerate([
                    chq.get("numero_cheque", "—"),
                    fmt_money(chq.get("montant", 0)),
                    chq.get("date_cheque", "")[:10],
                ], start=1):
                    it = QTableWidgetItem(val)
                    it.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                    self._tbl.setItem(i, col_idx, it)

            gl.addWidget(self._tbl)
            btn_row = QHBoxLayout()
            btn_all  = SecondaryButton("Tout sélectionner")
            btn_none = SecondaryButton("Tout désélectionner")
            btn_all.setFixedHeight(28)
            btn_none.setFixedHeight(28)
            btn_all.clicked.connect(lambda: self._select_all(True))
            btn_none.clicked.connect(lambda: self._select_all(False))
            btn_row.addWidget(btn_all)
            btn_row.addWidget(btn_none)
            btn_row.addStretch()
            gl.addLayout(btn_row)

        left.addWidget(grp_chq)

        # ② Situation financière
        grp_calc = QGroupBox("② Situation financière")
        grp_calc.setStyleSheet(_GRP_STYLE)
        calc_l = QVBoxLayout(grp_calc)
        calc_l.setContentsMargins(14, 8, 14, 12)
        calc_l.setSpacing(0)

        def _row(label: str, bold=False, big=False):
            f = QFrame()
            f.setStyleSheet("border:none;")
            rl = QHBoxLayout(f)
            rl.setContentsMargins(0, 5, 0, 5)
            lb = QLabel(label)
            lb.setStyleSheet("color:#666;font-size:9pt;border:none;")
            vl = QLabel("—")
            if bold:
                vl.setFont(_F(12 if not big else 14, True))
            if big:
                vl.setStyleSheet("color:#A32D2D;font-size:10pt;font-weight:700;border:none;")
            else:
                vl.setStyleSheet("color:#222;font-size:9pt;border:none;")
            vl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            rl.addWidget(lb, 1)
            rl.addWidget(vl)
            calc_l.addWidget(f)
            return vl

        self._lbl_capital  = _row("Capital sélectionné :")
        self._lbl_interets = _row("Intérêts courus :")
        self._lbl_frais    = _row("Frais bancaires :")

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color:#DDE3ED;margin:4px 0;")
        calc_l.addWidget(sep)

        self._lbl_total_du = _row("Total dû :", bold=True, big=True)

        left.addWidget(grp_calc)
        left.addStretch()

        # ═══════════════ COLONNE DROITE ═══════════════
        right = QVBoxLayout()
        right.setSpacing(14)

        # ③ Conditions de règlement
        grp_reg = QGroupBox("③ Conditions de règlement")
        grp_reg.setStyleSheet(_GRP_STYLE)
        reg_l = QVBoxLayout(grp_reg)
        reg_l.setContentsMargins(14, 8, 14, 14)
        reg_l.setSpacing(10)

        # Option principale: Ne payer que le principal
        self._chk_only_principal = QCheckBox("Ne payer que le principal")
        self._chk_only_principal.setStyleSheet("font-size:9.5pt;color:#185FA5;font-weight:bold;")
        self._chk_only_principal.toggled.connect(self._on_only_principal_toggled)
        reg_l.addWidget(self._chk_only_principal)

        only_p_desc = QLabel("(Intérêts annulés, frais de retour déduits du principal)")
        only_p_desc.setStyleSheet("color:#666;font-size:8pt;margin-left:20px;margin-top:-6px;margin-bottom:4px;")
        reg_l.addWidget(only_p_desc)

        sep_only_p = QFrame(); sep_only_p.setFrameShape(QFrame.Shape.HLine)
        sep_only_p.setStyleSheet("color:#DDD;")
        reg_l.addWidget(sep_only_p)

        # Remise intérêts
        self._chk_remise_int = QCheckBox("Accorder une remise sur les intérêts")
        self._chk_remise_int.setStyleSheet("font-size:9pt;color:#333;")
        self._chk_remise_int.toggled.connect(self._on_remise_changed)
        reg_l.addWidget(self._chk_remise_int)

        ri_row = QHBoxLayout()
        ri_row.setContentsMargins(20, 0, 0, 0)
        ri_lbl = QLabel("Montant remise intérêts :")
        ri_lbl.setStyleSheet("color:#888;font-size:8pt;min-width:170px;")
        self._spin_remise_int = QDoubleSpinBox()
        self._spin_remise_int.setRange(0, 999999)
        self._spin_remise_int.setDecimals(3)
        self._spin_remise_int.setSuffix(" DT")
        self._spin_remise_int.setEnabled(False)
        self._spin_remise_int.setFixedHeight(32)
        self._spin_remise_int.setStyleSheet(_INPUT_STYLE)
        self._spin_remise_int.valueChanged.connect(self._recalculate)
        ri_row.addWidget(ri_lbl); ri_row.addWidget(self._spin_remise_int, 1)
        reg_l.addLayout(ri_row)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet("color:#EEE;")
        reg_l.addWidget(sep2)

        # Rabais capital
        self._chk_rabais = QCheckBox("Accorder un rabais sur le capital")
        self._chk_rabais.setStyleSheet("font-size:9pt;color:#333;")
        self._chk_rabais.toggled.connect(self._on_remise_changed)
        reg_l.addWidget(self._chk_rabais)

        rb_row = QHBoxLayout()
        rb_row.setContentsMargins(20, 0, 0, 0)
        rb_lbl = QLabel("Montant rabais capital :")
        rb_lbl.setStyleSheet("color:#888;font-size:8pt;min-width:170px;")
        self._spin_rabais = QDoubleSpinBox()
        self._spin_rabais.setRange(0, 999999)
        self._spin_rabais.setDecimals(3)
        self._spin_rabais.setSuffix(" DT")
        self._spin_rabais.setEnabled(False)
        self._spin_rabais.setFixedHeight(32)
        self._spin_rabais.setStyleSheet(_INPUT_STYLE)
        self._spin_rabais.valueChanged.connect(self._recalculate)
        rb_row.addWidget(rb_lbl); rb_row.addWidget(self._spin_rabais, 1)
        reg_l.addLayout(rb_row)

        right.addWidget(grp_reg)

        # ④ Paiement encaissé
        grp_pay = QGroupBox("④ Paiement encaissé")
        grp_pay.setStyleSheet(_GRP_STYLE)
        pay_l = QVBoxLayout(grp_pay)
        pay_l.setContentsMargins(14, 8, 14, 14)
        pay_l.setSpacing(10)

        def _field(label_txt: str, widget):
            row = QHBoxLayout()
            lb = QLabel(label_txt)
            lb.setStyleSheet("color:#555;font-size:9pt;min-width:160px;")
            lb.setFixedWidth(160)
            row.addWidget(lb)
            row.addWidget(widget, 1)
            pay_l.addLayout(row)

        # Montant à encaisser (lecture seule — calculé)
        a_payer_frame = QFrame()
        a_payer_frame.setStyleSheet(
            "background:#EBF5FB;border-radius:8px;border:1px solid #AED6F1;"
        )
        afl = QHBoxLayout(a_payer_frame)
        afl.setContentsMargins(12, 8, 12, 8)
        afl.setSpacing(8)
        ap_lbl = QLabel("Montant à encaisser :")
        ap_lbl.setStyleSheet("color:#1A5276;font-size:9pt;font-weight:600;border:none;")
        self._lbl_a_payer = QLabel("—")
        self._lbl_a_payer.setFont(_F(13, True))
        self._lbl_a_payer.setStyleSheet("color:#0F6E56;font-weight:700;border:none;")
        self._lbl_a_payer.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        afl.addWidget(ap_lbl, 1)
        afl.addWidget(self._lbl_a_payer)
        pay_l.addWidget(a_payer_frame)

        self._spin_verse = QDoubleSpinBox()
        self._spin_verse.setRange(0, 9999999)
        self._spin_verse.setDecimals(3)
        self._spin_verse.setSuffix(" DT")
        self._spin_verse.setFixedHeight(36)
        self._spin_verse.setFont(_F(12, True))
        self._spin_verse.setStyleSheet(_INPUT_STYLE)
        _field("Montant versé * :", self._spin_verse)

        self._cmb_mode = QComboBox()
        self._cmb_mode.addItems([
            "Espèces", "Virement bancaire", "Chèque de remplacement",
            "Traite", "Versement en agence", "Compensation"
        ])
        self._cmb_mode.setFixedHeight(34)
        self._cmb_mode.setStyleSheet(_INPUT_STYLE)
        _field("Mode de règlement :", self._cmb_mode)

        self._edit_ref = QLineEdit()
        self._edit_ref.setPlaceholderText("N° chèque / Réf virement…")
        self._edit_ref.setFixedHeight(34)
        self._edit_ref.setStyleSheet(_INPUT_STYLE)
        _field("Référence :", self._edit_ref)
 
        self._cmb_agent = QComboBox()
        self._cmb_agent.setEditable(True)
        self._cmb_agent.setFixedHeight(34)
        self._cmb_agent.setStyleSheet(_INPUT_STYLE)
        self._cmb_agent.addItem("")
        for a in dao.list_agents(actifs_uniquement=True):
            self._cmb_agent.addItem(a["nom"])
        
        # Par défaut, prendre l'agent du dossier (sinon Agent Principal)
        default_agent = self._dos.get("agent_responsable") or "Agent Principal"
        self._cmb_agent.setCurrentText(default_agent)
            
        _field("Agent ayant encaissé :", self._cmb_agent)

        self._edit_notes = QLineEdit()
        self._edit_notes.setPlaceholderText("Notes libres…")
        self._edit_notes.setFixedHeight(34)
        self._edit_notes.setStyleSheet(_INPUT_STYLE)
        _field("Notes :", self._edit_notes)

        sep3 = QFrame(); sep3.setFrameShape(QFrame.Shape.HLine)
        sep3.setStyleSheet("color:#EEE;margin:2px 0;")
        pay_l.addWidget(sep3)

        self._chk_solder = QCheckBox("Clôturer le dossier (passer en statut RÉGLÉ)")
        self._chk_solder.setStyleSheet(
            "font-size:9pt;color:#1D6A39;font-weight:600;"
            "QCheckBox::indicator{width:16px;height:16px;}"
        )
        self._chk_solder.setChecked(False)
        pay_l.addWidget(self._chk_solder)

        right.addWidget(grp_pay)
        right.addStretch()

        # Assembler les colonnes
        bl.addLayout(left, 1)
        bl.addLayout(right, 1)
        outer.addWidget(body, 1)
        # ── Pied de page ─────────────────────────────────────────────────────
        foot = QFrame()
        foot.setFixedHeight(56)
        foot.setStyleSheet("background:white;border-top:1px solid #DDE3ED;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(20, 0, 20, 0)
        fl.setSpacing(10)
        fl.addStretch()

        btn_cancel = SecondaryButton("Annuler")
        self._btn_ok = PrimaryButton("✓ Enregistrer le paiement")
        self._btn_ok.setStyleSheet(
            "QPushButton{background:#1D9E75;color:white;font-weight:bold;"
            "border-radius:8px;font-size:10pt;padding:0 20px;}"
            "QPushButton:hover{background:#16805E;}"
            "QPushButton:disabled{background:#B0C4BC;color:#FFF;}"
        )
        btn_cancel.clicked.connect(self.reject)
        self._btn_ok.clicked.connect(self._on_save)
        fl.addWidget(btn_cancel)
        fl.addWidget(self._btn_ok)
        outer.addWidget(foot)

    # ── Logique ──────────────────────────────────────────────────────────────
    def _select_all(self, checked: bool):
        for chk in self._checks:
            chk.setChecked(checked)

    def _on_remise_changed(self):
        self._spin_remise_int.setEnabled(self._chk_remise_int.isChecked())
        if not self._chk_remise_int.isChecked():
            self._spin_remise_int.setValue(0)
        self._spin_rabais.setEnabled(self._chk_rabais.isChecked())
        if not self._chk_rabais.isChecked():
            self._spin_rabais.setValue(0)
        self._recalculate()

    def _on_only_principal_toggled(self):
        is_only_principal = self._chk_only_principal.isChecked()
        
        self._chk_remise_int.setEnabled(not is_only_principal)
        self._chk_rabais.setEnabled(not is_only_principal)
        
        if is_only_principal:
            self._chk_remise_int.setChecked(True)
            self._chk_rabais.setChecked(False)
            self._spin_remise_int.setEnabled(False)
            self._spin_rabais.setEnabled(False)
            self._spin_rabais.setValue(0.0)
        else:
            self._chk_remise_int.setChecked(False)
            self._chk_rabais.setChecked(False)
            self._spin_remise_int.setEnabled(False)
            self._spin_rabais.setEnabled(False)
            self._spin_remise_int.setValue(0.0)
            self._spin_rabais.setValue(0.0)
            
        self._recalculate()

    def _selected_cheque_ids(self) -> list[int]:
        if not self._cheques_impaye:
            return []
        return [
            self._cheques_impaye[i]["id"]
            for i, chk in enumerate(self._checks)
            if chk.isChecked()
        ]

    def _recalculate(self):
        """Recalcule la dette des chèques sélectionnés et met à jour les labels."""
        ids = set(self._selected_cheque_ids())
        selected = [c for c in self._cheques_impaye if c["id"] in ids]

        def _reste_du(c: dict) -> float:
            return max(
                0.0,
                round(
                    float(c.get("montant") or 0)
                    - float(c.get("montant_rembourse") or 0)
                    - float(c.get("remise_principal") or 0),
                    3,
                ),
            )

        capital = round(sum(_reste_du(c) for c in selected), 3)
        taux    = float(self._dos.get("taux_interet", 8) or 0)
        try:
            raw_frais = dao.get_param("frais_bancaires_defaut", 10.0)
            frais_chq = float(raw_frais) if raw_frais is not None else 10.0
        except Exception:
            frais_chq = 10.0
        frais_protet_tot = round(sum(float(c.get("frais_protet") or 0) for c in selected), 3)
        frais   = round(len(selected) * frais_chq + frais_protet_tot, 3)

        # Calcul des intérêts TITRE PAR TITRE sur le reste dû (art. 391 chèque / art. 311 traite)
        interets = 0.0
        if selected and taux > 0:
            from datetime import date, datetime
            today = date.today()
            for c in selected:
                du_c = _reste_du(c)
                if du_c <= 0:
                    continue
                is_tr = (c.get("type_effet") or "cheque").strip().lower() == "traite"
                dt_ref = (
                    (c.get("date_echeance") or c.get("date_cheque") or "")
                    if is_tr
                    else (c.get("date_presentation") or c.get("date_cheque") or "")
                )[:10]
                if len(dt_ref) == 10:
                    try:
                        d0 = datetime.strptime(dt_ref, "%Y-%m-%d").date()
                        jours = max(0, (today - d0).days)
                        interets += du_c * taux / 100.0 * jours / 365.0
                    except Exception:
                        pass
            interets = round(interets, 3)

        only_principal = hasattr(self, "_chk_only_principal") and self._chk_only_principal.isChecked()
        if only_principal:
            remise_int = interets
            rabais_cap = 0.0
            frais_net  = 0.0

            self._spin_remise_int.blockSignals(True)
            self._spin_remise_int.setValue(interets)
            self._spin_remise_int.blockSignals(False)

            self._spin_rabais.blockSignals(True)
            self._spin_rabais.setValue(0.0)
            self._spin_rabais.blockSignals(False)
        else:
            remise_int = self._spin_remise_int.value() if self._chk_remise_int.isChecked() else 0.0
            rabais_cap = self._spin_rabais.value()      if self._chk_rabais.isChecked()    else 0.0
            frais_net  = frais

        interets_net = max(interets - remise_int, 0.0)
        capital_net  = max(capital  - rabais_cap, 0.0)
        total_du     = round(capital_net + interets_net + frais_net, 3)
        self._last_frais_remis = frais if only_principal else 0.0

        self._lbl_capital.setText(fmt_money(capital))
        inter_txt = fmt_money(interets)
        if remise_int > 0:
            inter_txt += f"  →  {fmt_money(interets_net)}"
        self._lbl_interets.setText(inter_txt)
        frais_txt = f"{fmt_money(frais)}  →  {fmt_money(0.0)}" if only_principal and frais > 0 else fmt_money(frais)
        self._lbl_frais.setText(frais_txt)
        # On récupère l'ancien total pour voir si l'utilisateur a modifié manuellement le montant versé
        raw_text = self._lbl_total_du.text()
        clean_text = raw_text.replace(" ", "").replace("DT", "").replace("\xa0", "").replace("\u2009", "").replace(",", ".").replace("—", "").strip()
        try:
            old_total = float(clean_text) if clean_text else 0.0
        except ValueError:
            old_total = 0.0

        self._lbl_total_du.setText(fmt_money(total_du))
        self._lbl_a_payer.setText(fmt_money(total_du))
        
        # On ne met à jour le montant versé que s'il suivait le total précédent
        current_verse = self._spin_verse.value()
        if abs(current_verse - old_total) < 0.01 or current_verse == 0:
            self._spin_verse.setValue(total_du)

        all_selected = (len(ids) == len(self._cheques_impaye) and len(ids) > 0)
        if all_selected and not self._chk_solder.isChecked():
            self._chk_solder.setChecked(True)
        elif not all_selected and self._chk_solder.isChecked():
            self._chk_solder.setChecked(False)

        self._btn_ok.setEnabled(bool(selected))

    def _on_save(self):
        ids = self._selected_cheque_ids()
        if not ids:
            QMessageBox.warning(self, "Sélection", "Sélectionnez au moins un chèque.")
            return

        verse = self._spin_verse.value()
        if verse < 0:
            QMessageBox.warning(self, "Montant", "Le montant versé ne peut pas être négatif.")
            return

        only_principal = hasattr(self, "_chk_only_principal") and self._chk_only_principal.isChecked()
        remise_int = self._spin_remise_int.value() if self._chk_remise_int.isChecked() else 0.0
        rabais_cap = 0.0 if only_principal else (self._spin_rabais.value() if self._chk_rabais.isChecked() else 0.0)
        solder     = self._chk_solder.isChecked()
        mode       = self._cmb_mode.currentText()
        ref        = self._edit_ref.text().strip()
        agent      = self._cmb_agent.currentText().strip()
        notes      = self._edit_notes.text().strip()
        frais_remis = float(getattr(self, "_last_frais_remis", 0.0) or 0.0)
        if only_principal and frais_remis > 0:
            frais_note = f"Remise frais bancaires : {frais_remis:.3f} DT"
            notes = f"{notes} | {frais_note}" if notes else frais_note

        if not agent:
            QMessageBox.warning(self, "Agent requis", "Veuillez sélectionner ou saisir le nom de l'agent ayant effectué l'encaissement.")
            return

        try:
            pay_id = dao.enregistrer_paiement(
                dossier_id       = self._did,
                cheque_ids       = ids,
                montant_verse    = verse,
                remise_interets  = remise_int,
                remise_principal = rabais_cap,
                mode_paiement    = mode,
                ref_paiement     = ref,
                notes            = notes,
                solder_dossier   = solder,
                agent_nom        = agent,
            )
            n   = len(ids)
            msg = f"✅ Paiement enregistré.\n\n{n} chèque(s) marqué(s) comme réglé(s)."
            if solder:
                msg += "\n\nLe dossier est maintenant RÉGLÉ."
            
            box = QMessageBox(self)
            box.setWindowTitle("Impression")
            box.setText("Paiement enregistré.\n\nSouhaitez-vous imprimer un justificatif ?")
            btn_quit = box.addButton("📄 Quittance", QMessageBox.ButtonRole.AcceptRole)
            btn_att = box.addButton("📜 Attestation (FR / AR)", QMessageBox.ButtonRole.ActionRole)
            box.addButton("Fermer", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked == btn_quit:
                self._print_quittance(pay_id)
            elif clicked == btn_att:
                from ui.dialogs.attestation_dialog import AttestationDialog
                dlg_att = AttestationDialog(paiement_id=pay_id, dossier_id=self._did, parent=self)
                dlg_att.exec()

            QMessageBox.information(self, "Succès", msg)
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'enregistrer le paiement :\n{e}")

    def _print_quittance(self, pay_id: int):
        doc = None
        try:
            from reports.pdf_generator import quittance_paiement
            from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtGui import QPainter
            from PySide6.QtCore import QSize
            import tempfile
            import os

            # 1. Générer la quittance dans un fichier PDF temporaire
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp_path = tmp.name

            try:
                quittance_paiement(pay_id, tmp_path)

                # 2. Configurer l'aperçu avant impression
                printer = QPrinter()
                dialog = QPrintPreviewDialog(printer, self)
                dialog.setWindowTitle("Aperçu de la quittance de paiement")
                dialog.resize(950, 750)
                
                doc = QPdfDocument()
                doc.load(tmp_path)

                def paint_doc(printer_to_paint):
                    painter = QPainter(printer_to_paint)
                    rect = painter.viewport()
                    
                    for page_idx in range(doc.pageCount()):
                        size_f = doc.pagePointSize(page_idx)
                        if size_f.width() <= 0 or size_f.height() <= 0:
                            continue
                            
                        # Calculer la taille de rendu optimale en conservant l'aspect ratio
                        aspect_ratio = size_f.width() / size_f.height()
                        target_width = rect.width()
                        target_height = rect.height()
                        
                        if target_width / target_height > aspect_ratio:
                            render_height = target_height
                            render_width = int(render_height * aspect_ratio)
                        else:
                            render_width = target_width
                            render_height = int(render_width / aspect_ratio)
                            
                        render_size = QSize(render_width, render_height)
                        page_image = doc.render(page_idx, render_size)
                        
                        # Centrer l'image sur le papier
                        x = (target_width - render_width) // 2
                        y = (target_height - render_height) // 2
                        
                        painter.drawImage(x, y, page_image)
                        
                        # Passer à la page suivante si nécessaire
                        if page_idx < doc.pageCount() - 1:
                            printer_to_paint.newPage()
                            
                    painter.end()

                dialog.paintRequested.connect(paint_doc)
                dialog.exec()
            finally:
                if doc is not None:
                    doc.close()
                # 3. Supprimer le fichier temporaire
                if os.path.exists(tmp_path):
                    try:
                        os.unlink(tmp_path)
                    except Exception:
                        pass
        except Exception as e:
            QMessageBox.critical(self, "Erreur Impression", f"Impossible de générer ou d'imprimer la quittance :\n{e}")

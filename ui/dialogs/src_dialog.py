"""
ui/dialogs/src_dialog.py — Envoi de chèques à une société de recouvrement (Restored)
"""
from __future__ import annotations
from datetime import date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QLineEdit, QDateEdit, QMessageBox, QFrame, QFileDialog
)
from PySide6.QtCore import Qt, QDate
from ui.widgets import PrimaryButton, SecondaryButton, fmt_money
from ui.font_helper import sans as _F
import core.dao as dao

class SrcSettlementDialog(QDialog):
    """Dialogue pour enregistrer un versement reçu de la SRC (avec déduction de frais)."""
    def __init__(self, cheques: list[dict], parent=None):
        super().__init__(parent)
        self._cheques = cheques
        self._total_brut = sum(c["montant"] for c in cheques)
        self.setWindowTitle("💰 Règlement reçu de la SRC")
        self.setFixedWidth(450)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(15)
        lay.setContentsMargins(25, 20, 25, 20)

        lay.addWidget(QLabel(f"<b>Règlement pour {len(self._cheques)} chèque(s)</b>"))
        
        # Résumé financier
        res = QFrame()
        res.setStyleSheet("background:#EBF5FB; border-radius:8px; padding:10px;")
        rl = QVBoxLayout(res)
        rl.addWidget(QLabel(f"Total Brut des chèques : <b>{fmt_money(self._total_brut)}</b>"))
        lay.addWidget(res)

        # Saisie
        grid = QVBoxLayout()
        grid.setSpacing(10)
        
        grid.addWidget(QLabel("Montant NET reçu (Virement/Chèque SRC) :"))
        self._edit_net = QLineEdit()
        self._edit_net.setPlaceholderText("0.000")
        self._edit_net.setStyleSheet("font-size:14pt; font-weight:bold; color:#27AE60;")
        self._edit_net.setText(str(self._total_brut))
        self._edit_net.textChanged.connect(self._recalc)
        grid.addWidget(self._edit_net)

        grid.addWidget(QLabel("Frais déduits (Dossier + Honoraires) :"))
        self._edit_frais = QLineEdit()
        self._edit_frais.setPlaceholderText("0.000")
        self._edit_frais.setStyleSheet("color:#C0392B;")
        self._edit_frais.setText("0.000")
        self._edit_frais.textChanged.connect(self._recalc_from_frais)
        grid.addWidget(self._edit_frais)
        
        lay.addLayout(grid)

        self._lbl_diff = QLabel("Le total doit correspondre au montant brut.")
        self._lbl_diff.setStyleSheet("color:#7F8C8D; font-style:italic;")
        lay.addWidget(self._lbl_diff)

        lay.addSpacing(10)
        
        btns = QHBoxLayout()
        btn_can = SecondaryButton("Annuler")
        btn_can.clicked.connect(self.reject)
        
        self._btn_print = PrimaryButton("📄 Imprimer")
        self._btn_print.clicked.connect(self._on_print_direct)
        
        self._btn_save_pdf = SecondaryButton("💾 PDF")
        self._btn_save_pdf.clicked.connect(self._on_print)
        
        self._btn_ok = PrimaryButton("Confirmer")
        self._btn_ok.clicked.connect(self._on_save)
        
        btns.addStretch()
        btns.addWidget(btn_can)
        btns.addWidget(self._btn_print)
        btns.addWidget(self._btn_save_pdf)
        btns.addWidget(self._btn_ok)
        lay.addLayout(btns)
        
        self._recalc()

    def _recalc(self):
        try:
            net = float(self._edit_net.text().replace(",",".").strip() or 0)
            frais = round(self._total_brut - net, 3)
            self._edit_frais.blockSignals(True)
            self._edit_frais.setText(f"{max(0, frais):.3f}")
            self._edit_frais.blockSignals(False)
            self._validate()
        except Exception: pass

    def _recalc_from_frais(self):
        try:
            frais = float(self._edit_frais.text().replace(",",".").strip() or 0)
            net = round(self._total_brut - frais, 3)
            self._edit_net.blockSignals(True)
            self._edit_net.setText(f"{max(0, net):.3f}")
            self._edit_net.blockSignals(False)
            self._validate()
        except Exception: pass

    def _validate(self):
        try:
            net = float(self._edit_net.text().replace(",",".").strip() or 0)
            frais = float(self._edit_frais.text().replace(",",".").strip() or 0)
            valid = abs((net + frais) - self._total_brut) < 0.002
            self._btn_ok.setEnabled(valid)
            if valid:
                self._lbl_diff.setText("✅ Équilibre parfait.")
                self._lbl_diff.setStyleSheet("color:#27AE60;")
            else:
                self._lbl_diff.setText(f"❌ Écart de {fmt_money(self._total_brut - (net+frais))}")
                self._lbl_diff.setStyleSheet("color:#C0392B;")
        except Exception:
            self._btn_ok.setEnabled(False)

    def _on_save(self):
        try:
            net = float(self._edit_net.text().replace(",",".").strip())
            frais = float(self._edit_frais.text().replace(",",".").strip())
            
            from collections import defaultdict
            dos_groups = defaultdict(list)
            for c in self._cheques:
                dos_groups[c["dossier_id"]].append(c)
            
            dos_items = list(dos_groups.items())
            total_brut = round(sum(float(c["montant"]) for c in self._cheques), 3)
            frais_left = round(frais, 3)

            src_nom = self._cheques[0]["src_nom"] or "SRC"
            ref_b = f"REG-{src_nom}-{date.today().strftime('%Y%m%d')}"
            cids_all = [c["id"] for c in self._cheques]

            for idx_d, (did, chqs) in enumerate(dos_items):
                cids = [c["id"] for c in chqs]
                brut_dos = round(sum(float(c["montant"]) for c in chqs), 3)
                if idx_d == len(dos_items) - 1:
                    frais_par_dos = min(brut_dos, max(0.0, round(frais_left, 3)))
                else:
                    prop = (brut_dos / total_brut) if total_brut > 0 else 0.0
                    frais_par_dos = min(brut_dos, round(frais * prop, 3))
                frais_left = round(max(0.0, frais_left - frais_par_dos), 3)
                net_dos = max(0.0, round(brut_dos - frais_par_dos, 3))

                dao.enregistrer_paiement(
                    dossier_id=did,
                    cheque_ids=cids,
                    montant_verse=net_dos,
                    remise_interets=0.0,
                    remise_principal=frais_par_dos,
                    mode_paiement="Virement SRC",
                    ref_paiement=ref_b,
                    notes=f"Règlement via {src_nom} (frais retenus : {frais_par_dos:.3f} DT)",
                    solder_dossier=False,
                    agent_nom="SRC",
                    frais_src=frais_par_dos
                )
                
                # Also log action with JSON for our history tab
                import json
                params = {
                    "ref_bordereau": ref_b,
                    "src_nom": src_nom,
                    "montant_net": net,
                    "frais_total": frais,
                    "cheque_ids": cids_all
                }
                dao.add_action(
                    dossier_id=did,
                    type_action="Bordereau Règlement SRC",
                    agent="",
                    resultat=f"Réf: {ref_b}",
                    montant=net,
                    notes=json.dumps(params)
                )
            
            if QMessageBox.question(self, "Bordereau", "Souhaitez-vous imprimer le bordereau de règlement ?") == QMessageBox.StandardButton.Yes:
                self._on_print_direct()
                
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _on_print_direct(self):
        try:
            from reports.pdf_generator import bordereau_reglement_src
            import tempfile
            from utils.print_helper import preview_pdf
            
            net = float(self._edit_net.text().replace(",",".").strip())
            frais = float(self._edit_frais.text().replace(",",".").strip())
            cids = [c["id"] for c in self._cheques]
            src_nom = self._cheques[0]["src_nom"] or "SRC"
            ref_b = f"REG-{src_nom}-{date.today().strftime('%Y%m%d')}"
            
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp_path = tmp.name
                
            bordereau_reglement_src(
                cheque_ids=cids,
                src_nom=src_nom,
                montant_net=net,
                frais_total=frais,
                output_path=tmp_path,
                ref_bordereau=ref_b
            )
            
            preview_pdf(self, tmp_path, "Bordereau Règlement SRC")
        except Exception as e:
            QMessageBox.critical(self, "Erreur Impression", str(e))

    def _on_print(self):
        try:
            from reports.pdf_generator import bordereau_reglement_src
            import os, sys, subprocess
            
            net = float(self._edit_net.text().replace(",",".").strip())
            frais = float(self._edit_frais.text().replace(",",".").strip())
            cids = [c["id"] for c in self._cheques]
            src_nom = self._cheques[0]["src_nom"] or "SRC"
            ref_b = f"REG-{src_nom}-{date.today().strftime('%Y%m%d')}"
            
            path, _ = QFileDialog.getSaveFileName(
                self, "Enregistrer le bordereau",
                f"Bordereau_Reglement_{src_nom}_{date.today().strftime('%Y%m%d')}.pdf",
                "PDF (*.pdf)"
            )
            if not path: return
            
            bordereau_reglement_src(
                cheque_ids=cids,
                src_nom=src_nom,
                montant_net=net,
                frais_total=frais,
                output_path=path,
                ref_bordereau=ref_b
            )
            
            if sys.platform == "win32": os.startfile(path)
            else: subprocess.Popen(["open" if sys.platform=="darwin" else "xdg-open", path])
                
        except Exception as e:
            QMessageBox.critical(self, "Erreur Impression", str(e))

class SrcSendDialog(QDialog):
    def __init__(self, cheque_ids: list[int], parent=None):
        super().__init__(parent)
        self._cheque_ids = cheque_ids
        self.setWindowTitle("📤 Envoi en recouvrement (SRC)")
        self.setFixedWidth(400)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(15)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.addWidget(QLabel(f"<b>{len(self._cheque_ids)}</b> chèque(s) à envoyer."))
        lay.addWidget(QLabel("Nom de la Société de Recouvrement (SRC) :"))
        self._cmb_src = QComboBox()
        self._cmb_src.setEditable(True)
        self._cmb_src.addItem("")
        try:
            soc_str = str(dao.get_param("societes_recouvrement", "") or "")
            soc_list = [s.strip() for s in soc_str.split("\n") if s.strip()]
            for s in soc_list:
                self._cmb_src.addItem(s)
        except Exception: pass
        srcs = dao.query("SELECT DISTINCT src_nom FROM cheques WHERE src_nom != ''")
        for s in srcs:
            name = s["src_nom"]
            if self._cmb_src.findText(name) < 0:
                self._cmb_src.addItem(name)
        lay.addWidget(self._cmb_src)
        lay.addWidget(QLabel("Date d'envoi :"))
        self._date = QDateEdit()
        self._date.setCalendarPopup(True)
        self._date.setDate(QDate.currentDate())
        self._date.setDisplayFormat("dd/MM/yyyy")
        lay.addWidget(self._date)
        btns = QHBoxLayout()
        btn_can = SecondaryButton("Annuler")
        btn_can.clicked.connect(self.reject)
        btn_ok = PrimaryButton("Confirmer l'envoi")
        btn_ok.clicked.connect(self._on_save)
        btns.addStretch()
        btns.addWidget(btn_can)
        btns.addWidget(btn_ok)
        lay.addLayout(btns)

    def _on_save(self):
        src_nom = self._cmb_src.currentText().strip()
        if not src_nom:
            QMessageBox.warning(self, "Erreur", "Veuillez saisir le nom de la société de recouvrement.")
            return
        d_iso = self._date.date().toString("yyyy-MM-dd")
        try:
            dao.marquer_envoi_src(self._cheque_ids, src_nom, d_iso)
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

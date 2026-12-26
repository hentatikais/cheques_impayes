from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QMessageBox, QFrame
)
from PySide6.QtCore import Qt
import core.dao as dao
from ui.widgets import PrimaryButton, SecondaryButton

STATUTS = [
    ("impaye","Impayé"), ("relance1","1ère relance"),
    ("mdm","Mise en demeure"), ("recouvrement","Recouvrement SRC"),
    ("judiciaire","Judiciaire"), ("amiable","Accord amiable"),
    ("irrecouvrables","Irrécouvrables"),
]

class BatchActionDialog(QDialog):
    def __init__(self, dossier_ids: list[int], parent=None):
        super().__init__(parent)
        self.dossier_ids = dossier_ids
        self.setWindowTitle(f"Actions Groupées ({len(dossier_ids)} dossiers)")
        self.resize(400, 250)
        
        self.setStyleSheet("""
            QDialog { background: white; }
            QLabel { font-size: 10pt; color: #333; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        title = QLabel(f"<b>Appliquer une action sur {len(dossier_ids)} dossiers</b>")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # Cadre pour les actions
        frame = QFrame()
        frame.setStyleSheet("background:#F8F9FA; border-radius:8px; border:1px solid #EEE;")
        fl = QVBoxLayout(frame)

        # 1. Changer de statut
        sl = QHBoxLayout()
        sl.addWidget(QLabel("Nouveau Statut :"))
        self._cmb_statut = QComboBox()
        self._cmb_statut.setStyleSheet("QComboBox{padding:4px; border:1px solid #CCC; border-radius:4px;}")
        self._cmb_statut.addItem("— Ne pas modifier —", None)
        for val, lbl in STATUTS:
            self._cmb_statut.addItem(lbl, val)
        sl.addWidget(self._cmb_statut)
        fl.addLayout(sl)

        # 2. Changer d'agent
        al = QHBoxLayout()
        al.addWidget(QLabel("Assigner à :"))
        self._cmb_agent = QComboBox()
        self._cmb_agent.setStyleSheet("QComboBox{padding:4px; border:1px solid #CCC; border-radius:4px;}")
        self._cmb_agent.addItem("— Ne pas modifier —", None)
        try:
            for a in dao.list_agents(actifs_uniquement=True):
                nom_a = (a.get("nom") or "").strip()
                if nom_a:
                    self._cmb_agent.addItem(nom_a, nom_a)
        except Exception:
            pass
        al.addWidget(self._cmb_agent)
        fl.addLayout(al)

        layout.addWidget(frame)
        layout.addStretch()

        # Boutons
        btns = QHBoxLayout()
        btn_cancel = SecondaryButton("Annuler")
        btn_save = PrimaryButton("Appliquer")
        btn_cancel.clicked.connect(self.reject)
        btn_save.clicked.connect(self._apply)
        btns.addStretch()
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_save)
        layout.addLayout(btns)

    def _apply(self):
        statut = self._cmb_statut.currentData()
        agent = self._cmb_agent.currentData()

        if not statut and not agent:
            QMessageBox.information(self, "Info", "Aucune modification sélectionnée.")
            return

        rep = QMessageBox.question(
            self, "Confirmation",
            f"Voulez-vous vraiment appliquer ces modifications à {len(self.dossier_ids)} dossiers ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if rep == QMessageBox.StandardButton.No: return

        try:
            for did in self.dossier_ids:
                if statut:
                    dao.update_statut(did, statut)
                if agent:
                    # On utilise update_dossier pour mettre à jour l'agent
                    dao.update_dossier(did, {"agent_responsable": agent})
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la modification : {str(e)}")

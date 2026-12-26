"""
ui/dialogs/login_dialog.py — Boîte de connexion par agent
"""
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, 
    QPushButton, QFrame, QApplication, QGraphicsDropShadowEffect,
    QLineEdit
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon
from ui.widgets import PrimaryButton, SectionTitle
from ui.font_helper import sans
from core import dao, session

_PASS_STYLE_NORMAL = """
    QLineEdit {
        border: 2px solid #E2E8F0;
        border-radius: 12px;
        padding-left: 15px;
        background-color: #F7FAFC;
        color: #2D3748;
    }
    QLineEdit:focus {
        border-color: #3182CE;
        background-color: white;
    }
"""

_PASS_STYLE_ERROR = """
    QLineEdit {
        border: 2px solid #E53E3E;
        border-radius: 12px;
        padding-left: 15px;
        background-color: #FFF5F5;
        color: #2D3748;
    }
    QLineEdit:focus {
        border-color: #E53E3E;
        background-color: white;
    }
"""


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Connexion")
        self.setFixedSize(460, 385)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        # Container principal avec arrondi et ombre
        self.container = QFrame(self)
        self.container.setGeometry(10, 10, 440, 365)
        self.container.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 20px;
                border: 1px solid #E2E8F0;
            }
        """)
        
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        shadow.setColor(QColor(0, 0, 0, 60))
        self.container.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)

        # Header
        header = QHBoxLayout()
        title_icon = QLabel("👤")
        title_icon.setStyleSheet("font-size: 24pt; background: transparent; border: none;")
        header.addWidget(title_icon)
        
        title_text = QVBoxLayout()
        lbl_main = QLabel("Bienvenue")
        lbl_main.setFont(sans(18, bold=True))
        lbl_main.setStyleSheet("color: #1A202C; background: transparent; border: none;")
        
        lbl_sub = QLabel("Veuillez sélectionner votre profil agent")
        lbl_sub.setFont(sans(10))
        lbl_sub.setStyleSheet("color: #718096; background: transparent; border: none;")
        
        title_text.addWidget(lbl_main)
        title_text.addWidget(lbl_sub)
        header.addLayout(title_text)
        header.addStretch()
        layout.addLayout(header)

        # Sélecteur d'agent
        self.cmb_agents = QComboBox()
        self.cmb_agents.setFixedHeight(50)
        self.cmb_agents.setFont(sans(11))
        self.cmb_agents.setStyleSheet("""
            QComboBox {
                border: 2px solid #E2E8F0;
                border-radius: 12px;
                padding-left: 15px;
                background-color: #F7FAFC;
                color: #2D3748;
            }
            QComboBox:focus {
                border-color: #3182CE;
                background-color: white;
            }
            QComboBox::drop-down {
                border: none;
                width: 30px;
            }
            QComboBox QAbstractItemView {
                border: 1px solid #E2E8F0;
                border-radius: 8px;
                selection-background-color: #EBF8FF;
                selection-color: #2B6CB0;
                outline: none;
            }
        """)
        layout.addWidget(self.cmb_agents)

        self.txt_pass = QLineEdit()
        self.txt_pass.setPlaceholderText("Mot de passe")
        self.txt_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_pass.setFixedHeight(50)
        self.txt_pass.setFont(sans(11))
        self.txt_pass.setStyleSheet(_PASS_STYLE_NORMAL)
        self.txt_pass.textChanged.connect(self._clear_error)
        layout.addWidget(self.txt_pass)

        self.lbl_error = QLabel("")
        self.lbl_error.setFont(sans(9, bold=True))
        self.lbl_error.setStyleSheet("color: #E53E3E; background: transparent; border: none;")
        self.lbl_error.setVisible(False)
        layout.addWidget(self.lbl_error)

        layout.addSpacing(4)

        # Boutons
        btn_layout = QHBoxLayout()
        
        self.btn_cancel = QPushButton("Quitter")
        self.btn_cancel.setAutoDefault(False)
        self.btn_cancel.setDefault(False)
        self.btn_cancel.setFixedHeight(45)
        self.btn_cancel.setFont(sans(10, bold=True))
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #A0AEC0;
                border: none;
            }
            QPushButton:hover {
                color: #E53E3E;
            }
        """)
        self.btn_cancel.clicked.connect(self.reject)
        
        self.btn_login = PrimaryButton("Se connecter")
        self.btn_login.setFixedHeight(50)
        self.btn_login.setMinimumWidth(180)
        self.btn_login.setAutoDefault(True)
        self.btn_login.setDefault(True)
        self.btn_login.clicked.connect(self._on_login)
        
        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_login)
        layout.addLayout(btn_layout)

        self._load_agents()
        self.txt_pass.setFocus()

    def _clear_error(self, text: str = ""):
        if text and self.lbl_error.isVisible():
            self.lbl_error.setVisible(False)
            self.lbl_error.setText("")
            self.txt_pass.setStyleSheet(_PASS_STYLE_NORMAL)

    def _load_agents(self):
        try:
            agents = dao.list_agents(actifs_uniquement=True)
            for a in agents:
                self.cmb_agents.addItem(a["nom"])
        except Exception:
            self.cmb_agents.addItem("Agent Principal")

    def _on_login(self):
        agent_name = self.cmb_agents.currentText()
        password = self.txt_pass.text()
        
        agent_data = dao.verify_agent(agent_name, password)
        if agent_data:
            session.login(agent_data["nom"], agent_data["role"])
            self.accept()
        else:
            self.txt_pass.clear()
            self.lbl_error.setText("⚠ Mot de passe incorrect. Veuillez réessayer.")
            self.lbl_error.setVisible(True)
            self.txt_pass.setStyleSheet(_PASS_STYLE_ERROR)
            self.txt_pass.setPlaceholderText("Mot de passe incorrect")
            self.txt_pass.setFocus()

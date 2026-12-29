"""
ui/main_window.py — Fenêtre principale avec navigation latérale
"""
from __future__ import annotations
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QPushButton, QLabel, QStackedWidget, QFrame, QSizePolicy,
    QStatusBar, QMenuBar, QMenu, QToolBar, QMessageBox
)
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QColor, QPalette, QIcon, QKeySequence
from ui.font_helper import sans as _F
from core import session

from ui.tabs.dashboard_tab   import DashboardTab
from ui.tabs.dossiers_tab    import DossiersTab
from ui.tabs.appels_tab      import AppelsTab
from ui.tabs.archive_tab     import ArchiveTab
from ui.tabs.debiteurs_tab   import DebiteursTab
from ui.tabs.echeances_tab   import EcheancesTab
from ui.tabs.parametres_tab  import ParametresTab
from ui.tabs.src_tab         import SrcTab
from ui.tabs.cheques_tab     import ChequesTab
from ui.tabs.inventaire_tab  import InventaireTab


NAV_ITEMS = [
    ("dashboard",   "🏠",  "Tableau de bord"),
    ("dossiers",    "📋",  "Dossiers"),
    ("appels",      "📞",  "Appels prioritaires"),
    ("echeances",   "📅",  "Échéanciers"),
    ("archive",     "🗄️",  "Boîtes d'archive"),
    ("inventaire",  "📦",  "Inventaire"),
    ("src",         "💼",  "Portefeuille SRC"),
    ("cheques",     "🎫",  "Liste Chèques"),
    ("debiteurs",   "👤",  "Débiteurs"),
    ("parametres",  "⚙️",  "Paramètres"),
]


class NavButton(QPushButton):
    def __init__(self, icon: str, label: str, parent=None):
        super().__init__(parent)
        self.setText(f"  {icon}  {label}")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(42)
        self.setFont(_F(10))
        self._apply_style(False)

    def _apply_style(self, checked: bool):
        if checked:
            self.setStyleSheet("""
                QPushButton {
                    background: #0F6E56; color: #E1F5EE;
                    border: none; border-radius: 8px;
                    text-align: left; padding-left: 12px; font-weight: 600;
                }
            """)
        else:
            self.setStyleSheet("""
                QPushButton {
                    background: transparent; color: #CCCCCC;
                    border: none; border-radius: 8px;
                    text-align: left; padding-left: 12px;
                }
                QPushButton:hover { background: #2A2A3A; color: #FFFFFF; }
            """)

    def setChecked(self, val: bool):
        super().setChecked(val)
        self._apply_style(val)


class Sidebar(QWidget):
    tab_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(210)
        self.setStyleSheet("background: #1A1A2E;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 16, 10, 16)
        lay.setSpacing(4)

        # Logo
        logo = QLabel("  ✓  Chèques Impayés")
        logo.setFont(_F(12,True))
        logo.setStyleSheet("color: #9FE1CB; padding: 8px 4px 16px 4px;")
        lay.addWidget(logo)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #2A2A3A;")
        lay.addWidget(sep)
        lay.addSpacing(8)

        self._buttons: dict[str, NavButton] = {}
        for key, icon, label in NAV_ITEMS:
            # Droits d'accès : Seul l'admin voit les paramètres
            if key == "parametres" and not session.is_admin():
                continue
                
            btn = NavButton(icon, label)
            btn.clicked.connect(lambda _, k=key: self._select(k))
            lay.addWidget(btn)
            self._buttons[key] = btn

        lay.addStretch()

        # Agent
        self.lbl_agent = QLabel(f"  👤  {session.get_agent()}")
        self.lbl_agent.setFont(_F(9, bold=True))
        self.lbl_agent.setStyleSheet("color: #9FE1CB; padding: 12px 4px; border-top: 1px solid #2A2A3A;")
        lay.addWidget(self.lbl_agent)

        # Version
        ver = QLabel("  v1.0 · BCT 2024")
        ver.setStyleSheet("color: #555577; font-size:8pt; padding-top: 4px;")
        lay.addWidget(ver)

        self._select("dashboard")

    def _select(self, key: str):
        for k, btn in self._buttons.items():
            btn.setChecked(k == key)
        self.tab_changed.emit(key)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Gestion Chèques Impayés — Tunisie")
        self.setMinimumSize(1280, 780)
        self.resize(1440, 900)

        # ── Menu bar ────────────────────────────────────────────────────────
        self._build_menubar()

        # ── Toolbar ─────────────────────────────────────────────────────────
        self._build_toolbar()

        # ── Central widget ──────────────────────────────────────────────────
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sidebar
        self.sidebar = Sidebar()
        root.addWidget(self.sidebar)

        # Séparateur vertical
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet("color: #EEEEEE;")
        root.addWidget(sep)

        # Stack
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: #F5F6FA;")
        root.addWidget(self.stack, 1)

        # ── Onglets ─────────────────────────────────────────────────────────
        self._tabs: dict[str, QWidget] = {}
        tab_classes = {
            "dashboard":  DashboardTab,
            "dossiers":   DossiersTab,
            "appels":     AppelsTab,
            "echeances":  EcheancesTab,
            "archive":    ArchiveTab,
            "inventaire": InventaireTab,
            "src":        SrcTab,
            "cheques":    ChequesTab,
            "debiteurs":  DebiteursTab,
            "parametres": ParametresTab,
        }
        for key, cls in tab_classes.items():
            w = cls()
            self.stack.addWidget(w)
            self._tabs[key] = w

        # ── Status bar ──────────────────────────────────────────────────────
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        # Indicateur agent (côté droit)
        self._lbl_agent_status = QLabel(f"  👤 {session.get_agent()}  ")
        self._lbl_agent_status.setStyleSheet("color:#1A1A2E; font-weight:bold; font-size:9pt;")
        self.status.addPermanentWidget(self._lbl_agent_status)
        self.status.showMessage("Prêt — Application démarrée avec succès")

        # ── Connexions ──────────────────────────────────────────────────────
        self.sidebar.tab_changed.connect(self._switch_tab)
        dash = self._tabs.get("dashboard")
        if isinstance(dash, DashboardTab):
            dash.open_cheques_filter.connect(self._open_cheques_filtered)
            dash.open_dossiers_filter.connect(self._open_dossiers_filtered)
            dash.open_cheques_rejet_filter.connect(self._open_cheques_rejet_filtered)
            dash.open_dossier_id.connect(self._open_dossier_detail)

        # Refresh auto toutes les 5 min
        self._timer = QTimer(self)
        self._timer.setInterval(300_000)
        self._timer.timeout.connect(self._auto_refresh)
        self._timer.start()

    # ── Construction de la barre de menus ────────────────────────────────────
    def _build_menubar(self):
        mb = self.menuBar()
        mb.setStyleSheet("""
            QMenuBar {
                background: #1A1A2E;
                color: #E0E0F0;
                font-size: 10pt;
                padding: 2px 4px;
                border-bottom: 1px solid #0F6E56;
            }
            QMenuBar::item:selected {
                background: #0F6E56;
                border-radius: 4px;
            }
            QMenu {
                background: #FFFFFF;
                color: #1A1A2E;
                border: 1px solid #D0D0D8;
                border-radius: 4px;
                font-size: 10pt;
            }
            QMenu::item:selected { background: #0F6E56; color: white; }
            QMenu::separator { height: 1px; background: #E0E0E8; margin: 4px 8px; }
        """)

        # ── Fichier ────────────────────────────────────────────────────────
        m_fichier = mb.addMenu("📁  &Fichier")

        a = m_fichier.addAction("🏠  &Tableau de bord")
        a.setShortcut(QKeySequence("Ctrl+D"))
        a.triggered.connect(lambda: self._go("dashboard"))

        a = m_fichier.addAction("🔍  &Recherche rapide (dossier / chèque / débiteur)")
        a.setShortcut(QKeySequence("Ctrl+K"))
        a.triggered.connect(self._open_quick_search)

        m_fichier.addSeparator()

        a = m_fichier.addAction("📥  &Importer Excel / CSV")
        a.setShortcut(QKeySequence("Ctrl+I"))
        a.triggered.connect(self._import_excel)

        a = m_fichier.addAction("💾  &Sauvegarder la base")
        a.setShortcut(QKeySequence("Ctrl+S"))
        a.triggered.connect(self._backup_db)

        a = m_fichier.addAction("🔄  Vérifier les &mises à jour…")
        a.triggered.connect(self._check_updates)

        m_fichier.addSeparator()

        a = m_fichier.addAction("🔓  &Déconnexion")
        a.triggered.connect(self._deconnexion)

        a = m_fichier.addAction("❌  &Quitter")
        a.setShortcut(QKeySequence("Alt+F4"))
        a.triggered.connect(self.close)

        # ── Dossiers ───────────────────────────────────────────────────────
        m_dos = mb.addMenu("📋  &Dossiers")

        a = m_dos.addAction("📋  Tous les &dossiers")
        a.setShortcut(QKeySequence("Ctrl+1"))
        a.triggered.connect(lambda: self._go("dossiers"))

        a = m_dos.addAction("➕  &Nouveau dossier")
        a.setShortcut(QKeySequence("Ctrl+N"))
        a.triggered.connect(self._nouveau_dossier)

        m_dos.addSeparator()

        a = m_dos.addAction("🔍  Recherche &avancée")
        a.setShortcut(QKeySequence("Ctrl+F"))
        a.triggered.connect(lambda: self._go("dossiers"))

        a = m_dos.addAction("👤  &Débiteurs")
        a.setShortcut(QKeySequence("Ctrl+2"))
        a.triggered.connect(lambda: self._go("debiteurs"))

        a = m_dos.addAction("🎫  Liste &chèques")
        a.setShortcut(QKeySequence("Ctrl+3"))
        a.triggered.connect(lambda: self._go("cheques"))

        a = m_dos.addAction("🗄️  Boîtes d'&archive")
        a.setShortcut(QKeySequence("Ctrl+4"))
        a.triggered.connect(lambda: self._go("archive"))

        # ── Recouvrement ───────────────────────────────────────────────────
        m_rec = mb.addMenu("💼  &Recouvrement")

        a = m_rec.addAction("📞  Appels &prioritaires")
        a.setShortcut(QKeySequence("Ctrl+5"))
        a.triggered.connect(lambda: self._go("appels"))

        a = m_rec.addAction("💼  &Portefeuille SRC")
        a.setShortcut(QKeySequence("Ctrl+6"))
        a.triggered.connect(lambda: self._go("src"))

        m_rec.addSeparator()

        a = m_rec.addAction("📤  &Envoyer à la SRC")
        a.triggered.connect(self._envoi_src)

        a = m_rec.addAction("📥  Enregistrer un &retour SRC")
        a.triggered.connect(self._retour_src)

        m_rec.addSeparator()

        a = m_rec.addAction("🗄️  Dossiers &irrécouvrables (BOX-IRR)")
        a.triggered.connect(self._aller_irrecouvrable)

        # ── Trésorerie ──────────────────────────────────────────────────────
        m_tres = mb.addMenu("💰  &Trésorerie")

        a = m_tres.addAction("📅  &Échéanciers en cours")
        a.setShortcut(QKeySequence("Ctrl+7"))
        a.triggered.connect(lambda: self._go("echeances"))

        a = m_tres.addAction("💵  &Encaisser un règlement")
        a.setShortcut(QKeySequence("Ctrl+R"))
        a.triggered.connect(self._encaisser)

        m_tres.addSeparator()

        a = m_tres.addAction("📥  &Remise en caisse / banque")
        a.triggered.connect(self._remise_caisse)

        # ── Analyses ────────────────────────────────────────────────────────
        m_ana = mb.addMenu("📊  &Analyses")

        a = m_ana.addAction("📊  &Tableau de bord KPIs")
        a.triggered.connect(lambda: self._go("dashboard"))

        a = m_ana.addAction("📤  &Exporter vers Excel / PDF")
        a.triggered.connect(self._exporter)

        m_ana.addSeparator()

        a = m_ana.addAction("🔄  &Recalculer les scores")
        a.triggered.connect(self._recalculer_scores)

        # ── Outils ──────────────────────────────────────────────────────────
        if session.is_admin():
            m_out = mb.addMenu("⚙️  &Outils")

            a = m_out.addAction("⚙️  &Paramètres légaux")
            a.setShortcut(QKeySequence("Ctrl+P"))
            a.triggered.connect(lambda: self._go("parametres"))

            a = m_out.addAction("👥  Gestion des &agents")
            a.triggered.connect(lambda: self._go("parametres"))

            m_out.addSeparator()

            a = m_out.addAction("💾  Historique des &sauvegardes")
            a.triggered.connect(self._voir_sauvegardes)

            a = m_out.addAction("🔄  &Actualiser l'affichage")
            a.setShortcut(QKeySequence("F5"))
            a.triggered.connect(self._actualiser)

        # ── Aide ────────────────────────────────────────────────────────────
        m_aide = mb.addMenu("❓  &Aide")

        a = m_aide.addAction("📖  Guide des &procédures")
        a.setShortcut(QKeySequence("F1"))
        a.triggered.connect(self._guide)

        m_aide.addSeparator()

        a = m_aide.addAction("ℹ️  À &propos")
        a.triggered.connect(self._a_propos)

    # ── Construction de la barre d'outils ────────────────────────────────────
    def _build_toolbar(self):
        tb = QToolBar("Actions rapides")
        tb.setMovable(False)
        tb.setStyleSheet("""
            QToolBar {
                background: #F0F1F8;
                border-bottom: 1px solid #D8D9E0;
                padding: 3px 8px;
                spacing: 6px;
            }
            QToolButton {
                border: 1px solid #D0D0D8;
                border-radius: 5px;
                padding: 4px 10px;
                background: white;
                font-size: 9pt;
                color: #1A1A2E;
            }
            QToolButton:hover {
                background: #E8F5F0;
                border-color: #0F6E56;
                color: #0F6E56;
            }
            QToolButton:pressed {
                background: #D0EDE5;
            }
        """)
        self.addToolBar(tb)

        def _add(label: str, slot, tip: str = ""):
            a = tb.addAction(label)
            a.triggered.connect(slot)
            if tip:
                a.setToolTip(tip)
            return a

        _add("🏠 Accueil",      lambda: self._go("dashboard"),     "Tableau de bord (Ctrl+D)")
        tb.addSeparator()
        _add("➕ Nouveau",      self._nouveau_dossier,              "Nouveau dossier (Ctrl+N)")
        _add("📋 Dossiers",     lambda: self._go("dossiers"),      "Liste des dossiers (Ctrl+1)")
        _add("📞 Appels",       lambda: self._go("appels"),        "Appels prioritaires (Ctrl+5)")
        _add("📅 Échéanciers",  lambda: self._go("echeances"),     "Échéanciers (Ctrl+7)")
        tb.addSeparator()
        _add("💼 SRC",          lambda: self._go("src"),           "Portefeuille SRC (Ctrl+6)")
        _add("💵 Encaisser",    self._encaisser,                    "Enregistrer un règlement (Ctrl+R)")
        _add("📥 Caisse",       self._remise_caisse,                "Remise en caisse / banque")
        tb.addSeparator()
        _add("💾 Sauvegarder",  self._backup_db,                    "Sauvegarder la base (Ctrl+S)")
        _add("🔄 Actualiser",   self._actualiser,                   "Actualiser l'affichage (F5)")

    # ── Navigation ───────────────────────────────────────────────────────────
    def _go(self, key: str):
        """Naviguer vers un onglet via sidebar et stack."""
        self.sidebar._select(key)
        self._switch_tab(key)

    def _open_cheques_filtered(self, type_effet: str, statut: str):
        self._go("cheques")
        tab = self._tabs.get("cheques")
        if isinstance(tab, ChequesTab):
            tab.apply_quick_filter(type_effet=type_effet, statut=statut)

    def _open_cheques_rejet_filtered(self, rejet_type: str):
        self._go("cheques")
        tab = self._tabs.get("cheques")
        if isinstance(tab, ChequesTab):
            tab.apply_quick_filter(type_effet="cheque", statut="impaye", rejet_type=rejet_type)

    def _open_dossiers_filtered(self, statut: str):
        self._go("dossiers")
        tab = self._tabs.get("dossiers")
        if isinstance(tab, DossiersTab):
            tab.apply_statut_filter(statut)

    def _open_dossier_detail(self, dossier_id: int):
        from ui.dialogs.detail_dialog import DetailDialog
        dlg = DetailDialog(dossier_id, self)
        dlg.exec()
        self._auto_refresh()

    def _open_quick_search(self):
        from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QListWidgetItem
        from ui.widgets import fmt_money
        import core.dao as dao

        dlg = QDialog(self)
        dlg.setWindowTitle("🔍 Recherche globale rapide (Ctrl+K)")
        dlg.setMinimumSize(620, 420)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        inp = QLineEdit()
        inp.setPlaceholderText("Tapez un nom de débiteur, N° dossier, téléphone ou N° chèque…")
        inp.setFixedHeight(36)
        inp.setStyleSheet(
            "QLineEdit{border:2px solid #0F6E56;border-radius:8px;padding:0 12px;font-size:10.5pt;background:white;}"
        )
        lay.addWidget(inp)

        lst = QListWidget()
        lst.setStyleSheet(
            "QListWidget{border:1px solid #DDD;border-radius:6px;font-size:9.5pt;background:white;}"
            "QListWidget::item{padding:8px 10px;border-bottom:1px solid #F0F0F0;}"
            "QListWidget::item:selected{background:#E1F5EE;color:#0F6E56;}"
        )
        lay.addWidget(lst, 1)

        hint = QLabel("Entrée ou double-clic pour ouvrir la fiche dossier · Échap pour fermer")
        hint.setStyleSheet("color:#888;font-size:8.5pt;")
        lay.addWidget(hint)

        def _do_search(txt: str):
            lst.clear()
            if len(txt.strip()) < 2:
                return
            for r in dao.global_quick_search(txt, limit=30):
                chq_m = f" · Chèque(s): {r['matched_cheques']}" if r.get("matched_cheques") else ""
                label = (
                    f"{r['numero_dossier']}  —  {r['raison_sociale']}  "
                    f"[{r['statut']}]  ·  {fmt_money(r.get('montant_total') or 0)} ({r.get('nb_cheques', 0)} chq){chq_m}"
                )
                it = QListWidgetItem(label)
                it.setData(Qt.ItemDataRole.UserRole, int(r["dossier_id"]))
                lst.addItem(it)
            if lst.count() > 0:
                lst.setCurrentRow(0)

        def _open_selected():
            it = lst.currentItem()
            if not it:
                return
            did = it.data(Qt.ItemDataRole.UserRole)
            if did:
                dlg.accept()
                self._open_dossier_detail(int(did))

        inp.textChanged.connect(_do_search)
        inp.returnPressed.connect(_open_selected)
        lst.itemDoubleClicked.connect(lambda _it: _open_selected())
        inp.setFocus()
        dlg.exec()

    def _switch_tab(self, key: str):
        w = self._tabs.get(key)
        if w:
            self.stack.setCurrentWidget(w)
            if hasattr(w, "refresh"):
                w.refresh()
            labels = {k: lbl for k, _, lbl in NAV_ITEMS}
            self.status.showMessage(f"Module ouvert : {labels.get(key, key)}")

    def _auto_refresh(self):
        current = self.stack.currentWidget()
        if hasattr(current, "refresh"):
            current.refresh()

    # ── Actions Fichier ──────────────────────────────────────────────────────
    def _backup_db(self):
        try:
            from core.database import backup
            p = backup("manuel")
            self.status.showMessage(f"✅ Sauvegarde créée : {p.name}")
            QMessageBox.information(self, "Sauvegarde", f"Sauvegarde créée avec succès :\n{p}")
        except Exception as e:
            QMessageBox.critical(self, "Erreur sauvegarde", str(e))

    def _check_updates(self):
        from core.updater import check_for_updates, download_and_restart, get_installed_version
        self.status.showMessage("Recherche de mises à jour…")
        mgr, info, msg = check_for_updates()
        if info is None:
            self.status.showMessage(f"Version actuelle : v{get_installed_version()}")
            QMessageBox.information(self, "Mises à jour", msg)
            return
        rep = QMessageBox.question(
            self,
            "Mise à jour disponible",
            f"{msg}\n\nSouhaitez-vous télécharger et installer la mise à jour maintenant ?\n"
            "(L'application redémarrera automatiquement ; votre base cheques.db est préservée.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if rep == QMessageBox.StandardButton.Yes:
            try:
                self.status.showMessage("Téléchargement de la mise à jour…")
                download_and_restart(mgr, info)
            except Exception as e:
                QMessageBox.critical(self, "Erreur mise à jour", f"Échec de l'installation :\n{e}")

    def _import_excel(self):
        self._go("dossiers")
        self.status.showMessage("Utilisez le menu de la page Dossiers pour importer un fichier Excel")

    def _deconnexion(self):
        rep = QMessageBox.question(self, "Déconnexion",
            "Voulez-vous vous déconnecter et revenir à l'écran de connexion ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if rep == QMessageBox.StandardButton.Yes:
            self.close()

    # ── Actions Dossiers ─────────────────────────────────────────────────────
    def _nouveau_dossier(self):
        self._go("dossiers")
        tab = self._tabs.get("dossiers")
        if tab and hasattr(tab, "_btn_new"):
            tab._btn_new.click()

    # ── Actions Recouvrement ─────────────────────────────────────────────────
    def _envoi_src(self):
        self._go("src")
        self.status.showMessage("Sélectionnez des chèques dans le Portefeuille SRC pour les envoyer")

    def _retour_src(self):
        self._go("src")
        self.status.showMessage("Utilisez les actions de la page SRC pour enregistrer un retour")

    def _aller_irrecouvrable(self):
        self._go("dossiers")
        tab = self._tabs.get("dossiers")
        if tab and hasattr(tab, "_cmb_stat"):
            idx = tab._cmb_stat.findData("irrecouvrables")
            if idx >= 0:
                tab._cmb_stat.setCurrentIndex(idx)

    # ── Actions Trésorerie ───────────────────────────────────────────────────
    def _encaisser(self):
        self._go("dossiers")
        self.status.showMessage("Ouvrez un dossier et utilisez 'Encaisser' dans le détail")

    def _remise_caisse(self):
        try:
            from ui.dialogs.remise_caisse_dialog import RemiseCaisseDialog
            dlg = RemiseCaisseDialog(self)
            if dlg.exec():
                self._go("dashboard")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    # ── Actions Analyses ─────────────────────────────────────────────────────
    def _exporter(self):
        self._go("dossiers")
        tab = self._tabs.get("dossiers")
        if tab and hasattr(tab, "_btn_export"):
            tab._btn_export.click()

    def _recalculer_scores(self):
        try:
            import core.dao as dao
            from core.scoring import DEFAULT_WEIGHTS
            params = dao.get_all_params()
            w = {}
            for k, default_val in DEFAULT_WEIGHTS.items():
                try:
                    w[k] = int(float(params.get(k, default_val)))
                except (TypeError, ValueError):
                    w[k] = default_val
            dao.recalculate_all_scores(w)
            self._actualiser()
            QMessageBox.information(self, "Scores recalculés",
                "Les scores de priorité ont été recalculés avec succès.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    # ── Actions Outils ───────────────────────────────────────────────────────
    def _voir_sauvegardes(self):
        try:
            from core.database import list_backups
            baks = list_backups()
            if not baks:
                QMessageBox.information(self, "Sauvegardes", "Aucune sauvegarde trouvée.")
                return
            lines = [f"• {b['name']}  ({b['size_ko']} Ko)  —  {b['date']}" for b in baks[:15]]
            QMessageBox.information(self, f"Sauvegardes ({len(baks)} fichiers)",
                "\n".join(lines))
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def _actualiser(self):
        current = self.stack.currentWidget()
        if hasattr(current, "refresh"):
            current.refresh()
        self.status.showMessage("Affichage actualisé")

    # ── Actions Aide ─────────────────────────────────────────────────────────
    def _guide(self):
        from PySide6.QtWidgets import QDialog, QTabWidget, QTextBrowser
        from ui.widgets import PrimaryButton

        dlg = QDialog(self)
        dlg.setWindowTitle("📖 Guide d'utilisation & Procédures légales (Tunisie)")
        dlg.setMinimumSize(740, 540)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        tabs = QTabWidget()

        def _make_browser(html: str) -> QTextBrowser:
            tb = QTextBrowser()
            tb.setOpenExternalLinks(False)
            tb.setStyleSheet(
                "QTextBrowser{background:white;border:1px solid #E5E7EB;border-radius:6px;"
                "padding:12px;font-size:9.5pt;color:#1A1A2E;}"
            )
            tb.setHtml(html)
            return tb

        html_legal = """
        <h3 style="color:#0F6E56;margin-top:0;">⚖️ Procédures légales — Chèques &amp; Traites (Tunisie)</h3>
        <ul>
          <li><b>Délai de présentation (chèque)</b> : 8 jours calendaires en Tunisie (art. 372 C.com).</li>
          <li><b>Loi n° 2024-41 (entrée en vigueur le 02/02/2025)</b> :
            <ul>
              <li>Chèques <b>&le; 5 000 DT</b> : recours civil uniquement (dépénalisation).</li>
              <li>Chèques <b>&gt; 5 000 DT</b> : régime pénal et conciliation possibles.</li>
              <li>Plafond légal unitaire post-réforme : <b>30 000 DT</b>.</li>
            </ul>
          </li>
          <li><b>Préavis de régularisation BCT (7 jours ouvrables)</b> : après présentation impayée pour défaut de provision, la banque accorde 7 jours ouvrables (lundi–vendredi). À l'expiration, le <b>CNP (ANR)</b> peut être réclamé à la banque (alerte automatique dans le Tableau de bord).</li>
          <li><b>Prescriptions</b> :
            <ul>
              <li>Chèque non encore versé : <b>6 mois</b> cambiaire (art. 398 C.com).</li>
              <li>Chèque rejeté : <b>3 ans</b> pénal (art. 5 CPP) / <b>15 ans</b> civil (art. 402 COC).</li>
              <li>Traite / Lettre de change : <b>3 ans</b> si acceptée, <b>1 an</b> sinon (art. 335 C.com).</li>
            </ul>
          </li>
          <li><b>Intérêts légaux</b> : calculés titre par titre au taux BCT configurable (8 %/an par défaut).</li>
        </ul>
        <p style="color:#666;font-size:8.5pt;"><i>Ces repères sont informatifs ; pour tout contentieux complexe, consultez votre conseil juridique.</i></p>
        """

        html_rejet = """
        <h3 style="color:#A32D2D;margin-top:0;">📄 CNP (ANR) vs 📎 Papillon de rejet</h3>
        <p>L'application distingue automatiquement la pièce bancaire générée selon le motif de refus :</p>
        <h4 style="color:#A32D2D;">📄 CNP (ANR) — Certificat de Non-Paiement (art. 410 ter C.com / BCT)</h4>
        <ul>
          <li><b>Motifs concernés</b> : Absence de provision, Provision insuffisante, Provision indisponible, Compte clôturé, Opposition du tireur.</li>
          <li><b>Effet</b> : acte officiel de poursuite (recouvrement civil/pénal, interdiction bancaire, ARP).</li>
        </ul>
        <h4 style="color:#534AB7;">📎 Papillon de rejet — Vice de forme (art. 410 bis C.com / SIBTEL)</h4>
        <ul>
          <li><b>Motifs concernés</b> : Signature non conforme, Absence de signature, Chèque barré/irrégulier, Surcharge/rature, Discordance chiffres/lettres, Endossement irrégulier, Mention manquante, Décès du tireur, Chèque prescrit, Valeur contrefaite.</li>
          <li><b>Effet</b> : rejet technique/formel. Si le compte est provisionné, la banque réserve la provision jusqu'à régularisation. Utilisez le bouton <b>« 📎 Courrier Papillon (PDF) »</b> dans la fiche dossier pour demander le remplacement au tireur.</li>
        </ul>
        """

        html_usage = """
        <h3 style="color:#185FA5;margin-top:0;">💡 Mode d'emploi rapide &amp; Raccourcis</h3>
        <ul>
          <li><b>Recherche globale rapide (<code>Ctrl+K</code>)</b> : cherchez instantanément un débiteur, N° dossier, téléphone ou N° chèque depuis n'importe quel onglet.</li>
          <li><b>Tableau de bord interactif</b> : cliquez sur une carte KPI ou sur <b>CNP (ANR) / Papillon</b> pour filtrer directement ; double-cliquez sur une relance ou une échéance pour ouvrir le dossier.</li>
          <li><b>Annuler un règlement par erreur</b> : clic-droit sur un chèque réglé → <b>« ↩️ Annuler le règlement »</b> (ajuste automatiquement le paiement groupé et le statut du dossier), ou supprimez le règlement dans <i>Actions / Relances</i>.</li>
          <li><b>Relances WhatsApp / SMS (FR &amp; AR)</b> : bouton <b>« 💬 WhatsApp »</b> dans la fiche dossier et dans l'onglet <i>Appels</i>.</li>
          <li><b>Remises en caisse</b> : validez et consultez l'historique + réimprimez les bordereaux PDF depuis le Tableau de bord.</li>
          <li><b>Audit &amp; maintenance</b> : <i>Paramètres → Sauvegarde</i> → lancez l'<b>Audit de cohérence</b> ou normalisez les anciens motifs Excel avec sauvegarde automatique.</li>
        </ul>
        <h4>⌨️ Raccourcis clavier</h4>
        <ul>
          <li><code>Ctrl+K</code> : Recherche globale rapide</li>
          <li><code>Ctrl+D</code> : Tableau de bord</li>
          <li><code>Ctrl+I</code> : Importer Excel / CSV</li>
          <li><code>Ctrl+S</code> : Sauvegarder la base</li>
          <li><code>Alt+←</code> / <code>Alt+→</code> : Dossier précédent / suivant dans la fiche détail</li>
        </ul>
        """

        tabs.addTab(_make_browser(html_legal), "⚖️ Procédures légales")
        tabs.addTab(_make_browser(html_rejet), "📄 CNP vs Papillon")
        tabs.addTab(_make_browser(html_usage), "💡 Mode d'emploi & Raccourcis")
        lay.addWidget(tabs, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_ok = PrimaryButton("Fermer")
        btn_ok.clicked.connect(dlg.accept)
        btn_row.addWidget(btn_ok)
        lay.addLayout(btn_row)
        dlg.exec()

    def _a_propos(self):
        from version import APP_VERSION
        QMessageBox.about(self, "À propos",
            "Gestion des Chèques & Traites Impayés — Tunisie\n\n"
            f"Agent connecté : {session.get_agent()}\n"
            f"Version : {APP_VERSION}\n"
            "Base légale : Code de Commerce Tunisien · Loi n° 2024-41 · Circulaires BCT\n\n"
            "Développé avec PySide6 / SQLite")


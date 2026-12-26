"""
main.py — Point d'entrée — Base SQLite embarquée (aucune installation requise)
"""
import sys
import os
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from core.paths import data_dir, resource_dir

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(data_dir() / "app.log", encoding="utf-8"),
    ]
)

from PySide6.QtWidgets import QApplication, QSplashScreen, QLabel
from PySide6.QtGui import QFont, QPixmap, QColor, QPainter
from PySide6.QtCore import Qt, QTimer

from core.database import init_db
from ui.main_window import MainWindow
from ui.dialogs.login_dialog import LoginDialog


def make_splash() -> QSplashScreen:
    """Crée un splash screen simple."""
    from ui.font_helper import sans
    px = QPixmap(520, 200)
    px.fill(QColor("#1A1A2E"))
    painter = QPainter(px)
    painter.setPen(QColor("#9FE1CB"))
    painter.setFont(sans(22, bold=True))
    painter.drawText(px.rect(), Qt.AlignmentFlag.AlignCenter, "✓  Gestion Chèques Impayés")
    painter.setPen(QColor("#7A7A9A"))
    painter.setFont(sans(11))
    painter.drawText(px.rect().adjusted(0, 60, 0, 0), Qt.AlignmentFlag.AlignCenter,
                     "Initialisation de la base de données…")
    painter.end()
    splash = QSplashScreen(px)
    splash.setWindowFlags(Qt.WindowType.SplashScreen | Qt.WindowType.WindowStaysOnTopHint)
    return splash


def main():
    # Bootstrap Velopack (doit être appelé le plus tôt possible avant QApplication)
    try:
        import velopack
        velopack.App().run()
    except ImportError:
        pass
    except Exception as e:
        logging.warning(f"Velopack startup hook ignoré : {e}")

    app = QApplication(sys.argv)
    app.setApplicationName("Gestion Chèques Impayés")
    app.setOrganizationName("TN-Finance")

    # Initialiser les polices AVANT tout widget
    from ui.font_helper import init_fonts, app_font
    init_fonts()
    app.setFont(app_font())

    check_svg = (resource_dir() / "assets" / "check_white.svg").as_posix()
    app.setStyleSheet(f"""
        QToolTip {{
            background:#1A1A2E; color:white; border:none;
            border-radius:4px; padding:4px 8px; font-size:9pt;
        }}
        QScrollBar:vertical {{
            background:#F5F6FA; width:8px; border-radius:4px;
        }}
        QScrollBar::handle:vertical {{
            background:#CCC; border-radius:4px; min-height:30px;
        }}
        QScrollBar::handle:vertical:hover {{ background:#AAA; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
        QScrollBar:horizontal {{
            background:#F5F6FA; height:8px; border-radius:4px;
        }}
        QScrollBar::handle:horizontal {{
            background:#CCC; border-radius:4px; min-width:30px;
        }}
        QScrollBar::handle:horizontal:hover {{ background:#AAA; }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width:0; }}
        QMessageBox {{ background:white; }}
        QMessageBox QLabel {{ color:#1A1A2E; font-size:13px; }}
        QDialog {{ background:#F5F6FA; }}
        QCheckBox {{ spacing:7px; color:#1A1A2E; }}
        QCheckBox::indicator {{
            width:16px; height:16px;
            border:1.5px solid #8D99AE;
            border-radius:4px;
            background:#FFFFFF;
        }}
        QCheckBox::indicator:hover {{
            border-color:#0F6E56;
        }}
        QCheckBox::indicator:checked {{
            background:#0F6E56;
            border-color:#0F6E56;
            image:url("{check_svg}");
        }}
        QCheckBox::indicator:disabled {{
            background:#EDF2F7;
            border-color:#CBD5E0;
        }}
        QCheckBox::indicator:checked:disabled {{
            background:#9FE1CB;
            border-color:#9FE1CB;
            image:url("{check_svg}");
        }}
    """)

    # ── Splash ───────────────────────────────────────────────────────────
    splash = make_splash()
    splash.show()
    app.processEvents()

    # ── Init SQLite (crée cheques.db si absent) ───────────────────────────
    try:
        init_db()
        # Sauvegarde automatique quotidienne
        _auto_backup()
        # Recalculer scores si nécessaire
        _recalc_scores_startup()
        splash.showMessage("Base de données prête.", Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter,
                           QColor("#9FE1CB"))
        app.processEvents()
    except Exception as e:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(None, "Erreur base de données",
                             f"Impossible d'initialiser cheques.db :\n{e}")
        sys.exit(1)

    # ── Fenêtre principale ────────────────────────────────────────────────
    main_window = None # Persistance

    def show_main():
        nonlocal main_window
        # Masquer splash avant login pour éviter superposition
        splash.hide()
        
        login = LoginDialog()
        if login.exec() == LoginDialog.DialogCode.Accepted:
            main_window = MainWindow()
            main_window.show()
            # Proposer l'import Excel si la base est vide
            _check_first_run(main_window)
        else:
            sys.exit(0)

    QTimer.singleShot(1200, show_main)
    sys.exit(app.exec())


def _auto_backup():
    """Sauvegarde automatique si aucune sauvegarde aujourd'hui."""
    from core.database import backup, list_backups
    from datetime import date
    today = date.today().strftime("%Y%m%d")
    existing = [b for b in list_backups() if today in b["name"]]
    if not existing:
        try:
            backup("auto")
        except Exception as e:
            logging.warning(f"Sauvegarde auto échouée : {e}")


def _recalc_scores_startup():
    """Recalcule les scores au démarrage si nécessaire."""
    try:
        from core.database import query, DB
        from core.scoring import score_from_row
        # Vérifier si scores déjà calculés
        r = query("SELECT COUNT(*) AS n FROM dossiers WHERE priorite_score > 0")
        if r[0]["n"] == 0:
            rows = query("SELECT * FROM v_appels")
            with DB() as conn:
                for row in rows:
                    sc = score_from_row(row)
                    conn.execute("UPDATE dossiers SET priorite_score=? WHERE id=?",
                                 (sc.total, row["id"]))
    except Exception as e:
        logging.warning(f"Recalcul scores: {e}")


def _check_first_run(win):
    """Si la base est vide, propose d'importer le fichier Excel."""
    from core.database import query
    n = query("SELECT COUNT(*) AS n FROM dossiers")[0]["n"]
    if n == 0:
        from PySide6.QtWidgets import QMessageBox, QFileDialog
        rep = QMessageBox.question(
            win,
            "Base de données vide",
            "La base est vide.\n\n"
            "Voulez-vous importer le fichier Excel (Cheques_Imp_n.xlsx) ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if rep == QMessageBox.StandardButton.Yes:
            path, _ = QFileDialog.getOpenFileName(
                win, "Sélectionner le fichier Excel",
                "", "Fichiers Excel (*.xlsx *.xlsm *.xls)"
            )
            if path:
                _run_import(win, path)


def _run_import(win, path: str):
    """Lance l'import Excel avec une boîte de progression."""
    from PySide6.QtWidgets import (
        QDialog, QVBoxLayout, QLabel, QProgressBar,
        QTextEdit, QPushButton, QHBoxLayout
    )
    from PySide6.QtCore import QThread, Signal, QObject
    from ui.widgets import PrimaryButton
    from ui.font_helper import sans as _F

    class Worker(QObject):
        progress  = Signal(int, int, str)
        finished  = Signal(dict)
        error     = Signal(str)

        def __init__(self, xlsx_path):
            super().__init__()
            self.xlsx_path = xlsx_path

        def run(self):
            try:
                from utils.importer_excel import import_excel
                stats = import_excel(
                    self.xlsx_path,
                    progress_cb=lambda c, t, m: self.progress.emit(c, t, m)
                )
                from utils.importer_excel import post_import_cleanup
                cleanup = post_import_cleanup()
                stats["chq_dédupliqués"] = cleanup.get("chq_dédupliqués", 0)
                stats["scores_calculés"] = cleanup.get("scores_calculés", 0)
                self.finished.emit(stats)
            except Exception as e:
                self.error.emit(str(e))

    dlg = QDialog(win)
    dlg.setWindowTitle("Import Excel en cours…")
    dlg.setMinimumWidth(600)
    dlg.setMinimumHeight(380)

    lay = QVBoxLayout(dlg)
    lay.setSpacing(12)
    lay.setContentsMargins(20, 20, 20, 20)

    lbl_title = QLabel("📥  Importation du fichier Excel")
    lbl_title.setFont(_F(14,True))
    lbl_title.setStyleSheet("color:#1A1A2E;")
    lay.addWidget(lbl_title)

    lbl_file = QLabel(f"Fichier : {Path(path).name}")
    lbl_file.setStyleSheet("color:#888; font-size:12px;")
    lay.addWidget(lbl_file)

    lbl_msg = QLabel("Initialisation…")
    lbl_msg.setStyleSheet("color:#555; font-size:12px;")
    lay.addWidget(lbl_msg)

    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setFixedHeight(12)
    bar.setStyleSheet("""
        QProgressBar { background:#EEE; border-radius:6px; border:none; }
        QProgressBar::chunk { background:#0F6E56; border-radius:6px; }
    """)
    lay.addWidget(bar)

    log_box = QTextEdit()
    log_box.setReadOnly(True)
    log_box.setFixedHeight(160)
    log_box.setStyleSheet(
        "QTextEdit{background:#1A1A2E;color:#9FE1CB;"
        "font-family:Consolas,monospace;font-size:11px;"
        "border-radius:6px;padding:6px;}"
    )
    lay.addWidget(log_box)

    btn_row = QHBoxLayout()
    btn_row.addStretch()
    btn_ok = PrimaryButton("Fermer")
    btn_ok.setEnabled(False)
    btn_ok.clicked.connect(dlg.accept)
    btn_row.addWidget(btn_ok)
    lay.addLayout(btn_row)

    thread = QThread()
    worker = Worker(path)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)

    def on_progress(cur, tot, msg):
        pct = int(cur / max(tot, 1) * 100)
        bar.setValue(pct)
        lbl_msg.setText(msg)
        log_box.append(f"[{cur}/{tot}] {msg}")

    def on_finished(stats):
        bar.setValue(100)
        lbl_msg.setText(f"✅  Import terminé — {stats['dossiers_crees']} dossiers")
        log_box.append("")
        log_box.append(f"✅  Dossiers importés  : {stats['dossiers_crees']}")
        log_box.append(f"✅  Boîtes créées      : {stats['boites_crees']}")
        log_box.append(f"⚠️  Erreurs ignorées   : {stats['erreurs']}")
        log_box.append(f"🔗  Fusions inter-boites: {stats.get('dossiers_fusionnés', 0)}")
        log_box.append(f"🎯  Scores calculés    : {stats.get('scores_calculés', 0)}")
        for d in stats.get("detail", []):
            log_box.append(f"   {d}")
        btn_ok.setEnabled(True)
        thread.quit()
        # Rafraîchir la fenêtre principale
        if hasattr(win, "_switch_tab"):
            win._switch_tab("dashboard")
        elif hasattr(win, "sidebar"):
            win.sidebar.tab_changed.emit("dashboard")

    def on_error(msg):
        lbl_msg.setText(f"❌  Erreur : {msg}")
        log_box.append(f"❌  {msg}")
        btn_ok.setEnabled(True)
        thread.quit()

    worker.progress.connect(on_progress)
    worker.finished.connect(on_finished)
    worker.error.connect(on_error)

    thread.start()
    dlg.exec()

    # Rafraîchir après fermeture
    current = win.stack.currentWidget()
    if hasattr(current, "refresh"):
        current.refresh()


if __name__ == "__main__":
    main()

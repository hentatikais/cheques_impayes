"""
ui/widgets.py — Widgets réutilisables (version complète)
"""
from __future__ import annotations
from typing import Any
from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame,
    QPushButton, QLineEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QSizePolicy, QComboBox, QCompleter,
)
from PySide6.QtCore import Qt, Signal, QEvent, QObject, QTimer
from PySide6.QtGui import QFont
from ui.font_helper import sans as _F
from PySide6.QtGui import QColor, QBrush

C_GREEN    = "#0F6E56";  C_GREEN_BG = "#E1F5EE"
C_RED      = "#A32D2D";  C_RED_BG   = "#FCEBEB"
C_AMBER    = "#854F0B";  C_AMBER_BG = "#FAEEDA"
C_BLUE     = "#185FA5";  C_BLUE_BG  = "#E6F1FB"
C_PURPLE   = "#534AB7"
C_GRAY     = "#5F5E5A";  C_GRAY_BG  = "#F1EFE8"

STATUT_COLORS: dict[str, tuple[str, str, str]] = {
    "impaye":         (C_RED,    C_RED_BG,    "Impayé"),
    "relance1":       (C_AMBER,  C_AMBER_BG,  "1ère relance"),
    "mdm":            (C_AMBER,  C_AMBER_BG,  "Mise en demeure"),
    "recouvrement":   (C_PURPLE, "#EEEDFE",   "Recouvrement SRC"),
    "judiciaire":     (C_BLUE,   C_BLUE_BG,   "Judiciaire"),
    "amiable":        (C_GREEN,  C_GREEN_BG,  "Accord amiable"),
    "regle":          (C_GREEN,  C_GREEN_BG,  "Réglé"),
    "irrecouvrables": (C_GRAY,   C_GRAY_BG,   "Irrécouvrable"),
}

_BTN = ("QPushButton{{background:{bg};color:{fg};border:{bd};"
        "border-radius:6px;font-size:10pt;font-weight:{fw};padding:0 {px}px;}}"
        "QPushButton:hover{{background:{hv};}}"
        "QPushButton:pressed{{background:{pr};}}"
        "QPushButton:disabled{{background:#CCC;color:#888;border:none;}}")


def badge(text: str, fg: str, bg: str) -> QLabel:
    lb = QLabel(text)
    lb.setStyleSheet(f"background:{bg};color:{fg};border-radius:10px;"
                     f"padding:2px 9px;font-size:8pt;font-weight:600;")
    lb.setFixedHeight(20)
    return lb

def statut_badge(statut: str) -> QLabel:
    fg, bg, txt = STATUT_COLORS.get(statut, (C_GRAY, C_GRAY_BG, statut.capitalize()))
    return badge(txt, fg, bg)

StatutBadge = statut_badge   # alias


class SectionTitle(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text.upper(), parent)
        self.setFont(_F(9,True))
        self.setStyleSheet("color:#888;letter-spacing:1px;padding:4px 0;")


class KpiCard(QWidget):
    clicked = Signal()

    def __init__(self, label: str, value: str = "—", sub: str = "",
                 color: str = "#1A1A2E", parent=None):
        super().__init__(parent)
        self._clickable = False
        self.setStyleSheet("background:white;border-radius:10px;border:1px solid #E8E8EC;")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(145)
        self.setFixedHeight(82)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(2)
        self._lbl = QLabel(label)
        self._lbl.setFont(_F(8))
        self._lbl.setStyleSheet("color:#888;border:none;")
        self._lbl.setMinimumWidth(0)
        self._val = QLabel(value)
        self._val.setFont(_F(15, True))
        self._val.setStyleSheet(f"color:{color};border:none;")
        self._val.setMinimumWidth(0)
        self._sub = QLabel(sub)
        self._sub.setFont(_F(8))
        self._sub.setStyleSheet("color:#999;border:none;")
        self._sub.setMinimumWidth(0)
        for w in (self._lbl, self._val, self._sub):
            lay.addWidget(w)

    def set_clickable(self, enabled: bool = True, tooltip: str = ""):
        self._clickable = enabled
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)
        if tooltip:
            self.setToolTip(tooltip)

    def mousePressEvent(self, event):
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def update_value(self, value: str, sub: str = ""):
        self._val.setText(value)
        self._val.setToolTip(value)
        if sub:
            self._sub.setText(sub)
            self._sub.setToolTip(sub)


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("QFrame{background:white;border-radius:10px;border:1px solid #E8E8EC;}")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)


class CardWithTitle(Card):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(16, 14, 16, 14)
        self._outer.setSpacing(10)
        hdr = QHBoxLayout()
        self._title_lbl = QLabel(title)
        self._title_lbl.setFont(_F(11,True))
        self._title_lbl.setStyleSheet("color:#1A1A2E;border:none;")
        hdr.addWidget(self._title_lbl)
        hdr.addStretch()
        self._hdr = hdr
        self._outer.addLayout(hdr)

    def add_header_widget(self, w: QWidget):
        self._hdr.addWidget(w)

    def body(self) -> QVBoxLayout:
        return self._outer


class SortItem(QTableWidgetItem):
    def __init__(self, text: str, raw_val: Any):
        super().__init__(text)
        self.raw_val = raw_val

    def __lt__(self, other):
        if not isinstance(other, SortItem):
            return super().__lt__(other)
        v1, v2 = self.raw_val, other.raw_val
        if v1 is None and v2 is None: return False
        if v1 is None: return True
        if v2 is None: return False
        try:
            return float(v1) < float(v2)
        except (ValueError, TypeError):
            return str(v1) < str(v2)


class StyledTable(QTableWidget):
    row_double_clicked = Signal(dict)

    def __init__(self, columns: list[str], parent=None):
        super().__init__(0, len(columns), parent)
        self._col_keys: list[str] = []
        self._row_data: list[dict] = []
        self._user_sorted = False
        self._sort_col = -1
        self._sort_order = Qt.SortOrder.AscendingOrder

        self.setHorizontalHeaderLabels(columns)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setShowGrid(False)
        self.setStyleSheet("""
            QTableWidget{background:white;border:none;font-size:10pt;}
            QTableWidget::item{padding:6px 8px;border-bottom:1px solid #F5F5F5;}
            QTableWidget::item:selected{background:#E1F5EE;color:#0F6E56;}
            QHeaderView::section{background:#F8F9FA;color:#666;font-size:9pt;
                font-weight:600;letter-spacing:0.5px;border:none;
                border-bottom:1px solid #E8E8EC;padding:8px;}
            QTableWidget::item:alternate{background:#FAFBFC;}
        """)
        self.setSortingEnabled(True)
        self.horizontalHeader().sortIndicatorChanged.connect(self._on_sort_changed)
        self.doubleClicked.connect(self._on_double_click)

    def _on_sort_changed(self, col, order):
        if self.horizontalHeader().isSortIndicatorShown():
            self._user_sorted = True
            self._sort_col = col
            self._sort_order = order

    def set_col_keys(self, keys: list[str]):
        self._col_keys = keys

    def load_rows(self, rows: list[dict], col_keys: list[str] | None = None):
        self.horizontalHeader().blockSignals(True)
        self.setSortingEnabled(False)
        if col_keys:
            self._col_keys = col_keys
        self.setRowCount(0)
        for r_idx, row in enumerate(rows):
            r = self.rowCount()
            self.insertRow(r)
            self.setRowHeight(r, 36)
            for c, key in enumerate(self._col_keys):
                raw_key = key.replace("_fmt", "")
                raw_val = row.get(raw_key)
                val = row.get(key, "")
                
                item = SortItem(str(val) if val is not None else "", raw_val)
                item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                
                if c == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row)
                self.setItem(r, c, item)
        self.setSortingEnabled(True)
        self.horizontalHeader().blockSignals(False)

        if self._user_sorted and self._sort_col >= 0 and self._sort_col < len(self._col_keys):
            self.horizontalHeader().blockSignals(True)
            self.sortByColumn(self._sort_col, self._sort_order)
            self.horizontalHeader().blockSignals(False)

    def _on_double_click(self, idx):
        r = idx.row()
        item = self.item(r, 0)
        if item:
            data = item.data(Qt.ItemDataRole.UserRole)
            if data:
                self.row_double_clicked.emit(data)

    def selected_row_data(self) -> dict | None:
        rows = self.selectionModel().selectedRows()
        if rows:
            r = rows[0].row()
            item = self.item(r, 0)
            if item:
                return item.data(Qt.ItemDataRole.UserRole)
        return None


class SearchBar(QWidget):
    search_changed = Signal(str)

    def __init__(self, placeholder: str = "Rechercher…", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(QLabel("🔍"))
        self._edit = QLineEdit()
        self._edit.setPlaceholderText(placeholder)
        self._edit.setFixedHeight(34)
        self._edit.setStyleSheet(
            "QLineEdit{border:1px solid #DDD;border-radius:6px;"
            "padding:0 10px;font-size:10pt;background:white;}"
            "QLineEdit:focus{border-color:#0F6E56;}")
        self._edit.textChanged.connect(self.search_changed)
        lay.addWidget(self._edit)

    def text(self) -> str:
        return self._edit.text()

    def clear(self):
        self._edit.clear()


class PrimaryButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(_BTN.format(bg="#0F6E56", fg="white", bd="none",
                                       fw=600, px=16, hv="#0A5240", pr="#083D30"))


class SecondaryButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(_BTN.format(bg="white", fg="#333", bd="1px solid #DDD",
                                       fw=400, px=14, hv="#F5F5F5", pr="#EBEBEB"))


class DangerButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(_BTN.format(bg="#A32D2D", fg="white", bd="none",
                                       fw=600, px=14, hv="#7A1F1F", pr="#5C1515"))


def fmt_dt(val) -> str:
    if val is None:
        return ""
    if hasattr(val, "strftime"):
        return val.strftime("%d/%m/%Y")
    s = str(val)
    return s[:10] if len(s) >= 10 else s


def fmt_money(val) -> str:
    try:
        return f"{float(val):,.3f} DT".replace(",", " ")
    except Exception:
        return str(val) if val else "—"


class SelectAllOnFocusFilter(QObject):
    """Sélectionne tout le texte à la prise de focus afin que la saisie remplace l'existant."""

    def __init__(self, line_edit: QLineEdit):
        super().__init__(line_edit)
        self._le = line_edit
        self._select_on_mouse_release = False

    def eventFilter(self, obj, event):
        if obj is self._le:
            et = event.type()
            if et == QEvent.Type.FocusIn:
                self._select_on_mouse_release = True
                QTimer.singleShot(0, self._le.selectAll)
            elif et == QEvent.Type.MouseButtonRelease and self._select_on_mouse_release:
                self._select_on_mouse_release = False
                if not self._le.hasSelectedText():
                    self._le.selectAll()
            elif et == QEvent.Type.FocusOut:
                self._select_on_mouse_release = False
        return super().eventFilter(obj, event)


def _sync_combo_from_completer(combo: QComboBox, text: str):
    needle = text.strip().lower()
    for i in range(combo.count()):
        if combo.itemText(i).strip().lower() == needle:
            combo.setCurrentIndex(i)
            return


def configure_searchable_combobox(
    combo: QComboBox,
    items: list[str] | None = None,
    select_text: str | None = None,
    placeholder: str = "Tapez pour rechercher…",
):
    """Configure un QComboBox éditable avec recherche par sous-chaîne, popup et remplacement au focus."""
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    completer = combo.completer()
    if completer is not None:
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        if not getattr(combo, "_searchable_completer_wired", False):
            completer.activated.connect(
                lambda txt, _c=combo: _sync_combo_from_completer(_c, txt)
            )
            setattr(combo, "_searchable_completer_wired", True)

    line_edit = combo.lineEdit()
    if line_edit is not None:
        line_edit.setPlaceholderText(placeholder)
        line_edit.setClearButtonEnabled(True)
        if not getattr(line_edit, "_select_all_filter", None):
            flt = SelectAllOnFocusFilter(line_edit)
            line_edit.installEventFilter(flt)
            setattr(line_edit, "_select_all_filter", flt)

    if items is not None:
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        target = (select_text or "").strip()
        if target:
            needle = target.lower()
            found = -1
            for i in range(combo.count()):
                if combo.itemText(i).strip().lower() == needle:
                    found = i
                    break
            if found >= 0:
                combo.setCurrentIndex(found)
            else:
                combo.setCurrentIndex(-1)
                combo.setEditText(target)
        else:
            combo.setCurrentIndex(-1)
            combo.clearEditText()
        if line_edit is not None:
            line_edit.setCursorPosition(0)
        combo.blockSignals(False)


def resolve_combobox_text(combo: QComboBox) -> str:
    """Retourne le libellé canonique (correspondance exacte ou sous-chaîne unique), sinon la saisie brute."""
    text = combo.currentText().strip()
    if not text:
        return ""
    needle = text.lower()
    items = [combo.itemText(i).strip() for i in range(combo.count()) if combo.itemText(i).strip()]
    for it in items:
        if it.lower() == needle:
            return it
    if len(needle) >= 2:
        matches = [it for it in items if needle in it.lower()]
        if len(matches) == 1:
            return matches[0]
    return text

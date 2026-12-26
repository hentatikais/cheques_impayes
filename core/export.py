import csv
from collections.abc import Sequence
from PySide6.QtWidgets import QTableWidget, QMessageBox, QFileDialog
import os

def _safe_csv_cell(val: object) -> object:
    """Protège contre l'injection de formules CSV/Excel."""
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + val
    return val


def write_rows_to_excel(
    path: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    sheet_title: str = "Export",
    money_cols: set[int] | None = None,
) -> None:
    """Écrit directement headers + rows dans un fichier .xlsx (sans dialogue Qt)."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = (sheet_title or "Export")[:31]

    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    hdr_fill = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
    hdr_align = Alignment(horizontal="center", vertical="center")

    ws.append([_safe_csv_cell(h) for h in headers])
    for ci in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=ci)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = hdr_align
    ws.row_dimensions[1].height = 22
    ws.freeze_panes = "A2"

    m_cols = money_cols or set()
    col_widths = [len(h) + 4 for h in headers]

    for r_idx, row in enumerate(rows, start=2):
        safe_row = [_safe_csv_cell(v) for v in row]
        ws.append(safe_row)
        for ci, val in enumerate(safe_row):
            if ci in m_cols and isinstance(val, (int, float)):
                ws.cell(row=r_idx, column=ci + 1).number_format = "#,##0.000"
            s_len = len(str(val if val is not None else ""))
            if ci < len(col_widths) and s_len + 3 > col_widths[ci]:
                col_widths[ci] = min(s_len + 3, 45)

    for ci, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(ci)].width = max(10, w)

    wb.save(path)


def export_rows_to_excel(
    parent,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    default_filename: str = "export.xlsx",
    sheet_title: str = "Export",
    money_cols: set[int] | None = None,
) -> None:
    """Exporte une liste complète de lignes en Excel (.xlsx) ou CSV (.csv)."""
    if not rows:
        QMessageBox.information(parent, "Export", "Aucune donnée à exporter.")
        return

    path, _ = QFileDialog.getSaveFileName(
        parent,
        "Exporter les données",
        default_filename,
        "Classeur Excel (*.xlsx);;Fichiers CSV (*.csv)",
    )
    if not path:
        return

    try:
        if path.lower().endswith(".csv"):
            with open(path, mode="w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f, delimiter=";")
                writer.writerow([_safe_csv_cell(h) for h in headers])
                for r in rows:
                    writer.writerow([_safe_csv_cell("" if v is None else v) for v in r])
        else:
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            write_rows_to_excel(path, headers, rows, sheet_title=sheet_title, money_cols=money_cols)
        QMessageBox.information(
            parent, "Export réussi",
            f"Exporté avec succès ({len(rows)} lignes) vers :\n{os.path.basename(path)}",
        )
    except Exception as e:
        QMessageBox.critical(parent, "Erreur d'export", f"Impossible d'exporter :\n{e}")


def export_table_to_csv(parent, table: QTableWidget, default_filename: str = "export.csv"):
    """
    Exporte le contenu d'un QTableWidget vers un fichier CSV.
    Demande à l'utilisateur où sauvegarder le fichier.
    """
    if table.rowCount() == 0:
        QMessageBox.information(parent, "Export", "Aucune donnée à exporter.")
        return

    path, _ = QFileDialog.getSaveFileName(
        parent, "Exporter en CSV", default_filename, "Fichiers CSV (*.csv)"
    )
    if not path:
        return

    try:
        with open(path, mode='w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f, delimiter=';')

            # En-têtes
            headers = []
            for col in range(table.columnCount()):
                item = table.horizontalHeaderItem(col)
                headers.append(_safe_csv_cell(item.text() if item else f"Col{col}"))
            writer.writerow(headers)

            # Lignes
            for row in range(table.rowCount()):
                row_data = []
                for col in range(table.columnCount()):
                    item = table.item(row, col)
                    row_data.append(_safe_csv_cell(item.text() if item else ""))
                writer.writerow(row_data)

        QMessageBox.information(parent, "Succès", f"Données exportées avec succès vers :\n{os.path.basename(path)}")
    except Exception as e:
        QMessageBox.critical(parent, "Erreur d'exportation", f"Impossible d'exporter le fichier :\n{str(e)}")

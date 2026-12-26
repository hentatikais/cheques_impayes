"""
utils/print_helper.py — Shared direct printing utility for generated PDFs.
"""
from __future__ import annotations
import os
import tempfile
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtPdf import QPdfDocument
from PySide6.QtGui import QPainter
from PySide6.QtCore import QSize, QObject

def preview_pdf(parent, pdf_path: str, title: str):
    """
    Opens a print preview dialog for the PDF at the given path.
    Once the dialog is closed, deletes the temporary PDF file.
    """
    doc = QPdfDocument()
    try:
        doc.load(pdf_path)
        if doc.status() != QPdfDocument.Status.Ready:
            raise RuntimeError("Impossible de charger le document PDF généré.")
            
        printer = QPrinter()
        dialog = QPrintPreviewDialog(printer, parent)
        dialog.setWindowTitle(title)
        dialog.resize(950, 750)

        def paint_doc(printer_to_paint):
            painter = QPainter(printer_to_paint)
            rect = painter.viewport()
            for page_idx in range(doc.pageCount()):
                size_f = doc.pagePointSize(page_idx)
                if size_f.width() <= 0 or size_f.height() <= 0:
                    continue
                # Calculate optimal size keeping aspect ratio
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
                x = (target_width - render_width) // 2
                y = (target_height - render_height) // 2
                painter.drawImage(x, y, page_image)
                if page_idx < doc.pageCount() - 1:
                    printer_to_paint.newPage()
            painter.end()

        dialog.paintRequested.connect(paint_doc)
        dialog.exec()
    finally:
        doc.close()
        if os.path.exists(pdf_path):
            try:
                os.unlink(pdf_path)
            except Exception:
                pass

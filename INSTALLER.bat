@echo off
echo Installation des dependances Python...
pip install PySide6 reportlab openpyxl msoffcrypto-tool
echo.
echo Lancement de l'application...
python main.py
pause

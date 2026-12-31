@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   Manor Arcade - Compilar y empaquetar
echo ============================================
echo.

python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo [ERROR] Falta PyInstaller. Instala todo con:
    echo   pip install -r requirements.txt pyinstaller
    pause
    exit /b 1
)

echo [1/2] Compilando...
python -m PyInstaller manor.spec --clean --noconfirm --distpath release\app --workpath build
if errorlevel 1 (
    echo.
    echo [ERROR] No se pudo compilar. Revisa los mensajes de arriba.
    pause
    exit /b 1
)

echo.
echo [2/2] Empaquetando...
python empaquetar.py
if errorlevel 1 (
    pause
    exit /b 1
)

echo.
echo Para publicar: crea un Release en GitHub con la etiqueta vX.Y
echo (la misma VERSION de version.py) y sube los dos ZIP de release\
echo.
pause

@echo off
chcp 65001 >nul
setlocal

echo ========================================================================
echo   CAI DAT VA KHOI CHAY HE THONG TRICH XUAT DAC TRUNG CAU TRUC DIEU KIEN C
echo ========================================================================
echo.

set "PROJECT_DIR=%~dp0..\src\c-conditional-feature-extractor-starter"

if not exist "%PROJECT_DIR%\app.py" (
    echo [LOI] Khong tim thay thu muc ma nguon tai:
    echo       %PROJECT_DIR%
    pause
    exit /b 1
)

cd /d "%PROJECT_DIR%"
echo [1/5] Thu muc du an: %CD%

python --version >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay Python trong PATH. Vui long cai dat Python 3.12+ truoc.
    pause
    exit /b 1
)
python --version

if not exist ".venv\Scripts\python.exe" (
    echo.
    echo [2/5] Dang tao moi truong ao .venv...
    python -m venv .venv
    if errorlevel 1 (
        echo [LOI] Tao moi truong ao that bai.
        pause
        exit /b 1
    )
) else (
    echo.
    echo [2/5] Da phat hien moi truong ao .venv san co.
)

echo.
echo [3/5] Dang cai dat cac thu vien phu thuoc (requirements.txt)...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [LOI] Cai dat thu vien that bai. Kiem tra ket noi mang va thu lai.
    pause
    exit /b 1
)

echo.
echo [4/5] Kiem tra toan ven du lieu va chay bo kiem thu 44 ca (Expected - Actual)...
".venv\Scripts\python.exe" scripts\verify_dataset.py
".venv\Scripts\python.exe" -m src.cli --mode test
if errorlevel 1 (
    echo [CANH BAO] Co ca kiem thu chua dat. Vui long kiem tra log phia tren.
)

echo.
echo [5/5] Khoi chay giao dien web Streamlit (http://localhost:8501)...
echo       Nhan Ctrl+C trong cua so nay de dung ung dung.
echo.
".venv\Scripts\streamlit.exe" run app.py

endlocal

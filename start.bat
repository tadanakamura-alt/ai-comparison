@echo off
chcp 65001 > nul
setlocal

set PORT=3000
set DIR=%~dp0

echo.
echo  ================================================
echo    AI Model Comparison  起動中...
echo  ================================================
echo.

:: ── Python の確認 ────────────────────────────────────────────────────────────
set PYTHON=
where python > nul 2>&1
if %ERRORLEVEL% EQU 0 set PYTHON=python

if "%PYTHON%"=="" (
    where python3 > nul 2>&1
    if %ERRORLEVEL% EQU 0 set PYTHON=python3
)

if "%PYTHON%"=="" (
    echo  [ERROR] Python が見つかりません。
    echo.
    echo  インストール手順:
    echo    1. https://www.python.org/downloads/ を開く
    echo    2. Download Python ボタンをクリック
    echo    3. インストーラーを実行
    echo    4. 必ず「Add Python to PATH」にチェックを入れる ← 重要！
    echo    5. Install Now をクリック
    echo    6. このファイルを再度ダブルクリック
    echo.
    pause
    exit /b 1
)

:: ── server.py の確認 ─────────────────────────────────────────────────────────
if not exist "%DIR%server.py" (
    echo  [ERROR] server.py が見つかりません
    echo  場所を確認してください: %DIR%server.py
    pause
    exit /b 1
)

cd /d "%DIR%"

:: ── サーバーを別ウィンドウで起動（cmd /c ではなく直接起動） ─────────────────
echo  サーバーを起動します (port %PORT%)...
start "AI Comparison Server" %PYTHON% server.py

:: ── ブラウザが開く前に少し待つ ────────────────────────────────────────────
echo  起動待ち...
timeout /t 3 /nobreak > nul

:: ── ブラウザを開く ────────────────────────────────────────────────────────
echo  ブラウザを開きます: http://localhost:%PORT%
start http://localhost:%PORT%

echo.
echo  ================================================
echo    起動完了！
echo    ブラウザで http://localhost:%PORT% を開いてください
echo.
echo    終了方法:
echo      タスクバーの「AI Comparison Server」
echo      ウィンドウを閉じてください
echo  ================================================
echo.
pause

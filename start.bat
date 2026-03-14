@echo off
chcp 65001 > nul
setlocal EnableDelayedExpansion

set PORT=3000
set DIR=%~dp0

echo.
echo  ================================================
echo    AI Model Comparison  ^|  起動中...
echo  ================================================
echo.

:: ── Python の確認 ────────────────────────────────────────────────────────────
set PYTHON=
where python > nul 2>&1
if %ERRORLEVEL% EQU 0 (
    for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PY_VER=%%v
    echo  Python: !PY_VER!
    set PYTHON=python
)

if "!PYTHON!"=="" (
    where python3 > nul 2>&1
    if %ERRORLEVEL% EQU 0 (
        set PYTHON=python3
    )
)

if "!PYTHON!"=="" (
    echo  [ERROR] Python が見つかりません。
    echo.
    echo  以下からインストールしてください:
    echo    https://www.python.org/downloads/
    echo.
    echo  ※ インストール時に「Add Python to PATH」に必ずチェックを入れてください
    echo.
    pause
    exit /b 1
)

:: ── server.py の確認 ─────────────────────────────────────────────────────────
if not exist "%DIR%server.py" (
    echo  [ERROR] server.py が見つかりません: %DIR%server.py
    pause
    exit /b 1
)

cd /d "%DIR%"

:: ── すでにサーバーが起動中か確認 ─────────────────────────────────────────────
netstat -ano | findstr ":%PORT% " | findstr "LISTENING" > nul 2>&1
if %ERRORLEVEL% EQU 0 (
    echo  サーバーはすでに起動中です (port %PORT%)
    goto OPEN_BROWSER
)

:: ── サーバーをバックグラウンドで起動 ─────────────────────────────────────────
echo  サーバーを起動します (port %PORT%)...
start "AI Comparison Server" /min cmd /c "set PORT=%PORT% && %PYTHON% server.py"

:: ── 起動確認（最大10秒待機）────────────────────────────────────────────────
set READY=0
for /l %%i in (1,1,10) do (
    if !READY! EQU 0 (
        timeout /t 1 /nobreak > nul
        netstat -ano | findstr ":%PORT% " | findstr "LISTENING" > nul 2>&1
        if !ERRORLEVEL! EQU 0 (
            set READY=1
        ) else (
            echo  起動待ち... (%%i/10^)
        )
    )
)

if !READY! EQU 0 (
    echo.
    echo  [ERROR] サーバーの起動に失敗しました。
    echo  タスクバーの「AI Comparison Server」ウィンドウを確認してください。
    pause
    exit /b 1
)

:OPEN_BROWSER
echo.
echo  起動完了！
echo.
echo  ブラウザを開きます: http://localhost:%PORT%
echo.
start http://localhost:%PORT%

echo  ─────────────────────────────────────────────────
echo   ブラウザで http://localhost:%PORT% が開きます
echo.
echo   終了するには:
echo     タスクバーの「AI Comparison Server」を右クリック
echo     → 「ウィンドウを閉じる」を選択
echo  ─────────────────────────────────────────────────
echo.
pause

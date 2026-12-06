@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo       BIGOWNLOADER - COMPILADOR
echo ==========================================
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo ERRO: Python nao foi encontrado.
    echo Instale Python 3.11+ e marque a opcao do launcher py.
    pause
    exit /b 1
)

if not exist "assets\bigownloader.ico.b64" (
    echo ERRO: assets\bigownloader.ico.b64 nao foi encontrado.
    pause
    exit /b 1
)

if not exist "bin\yt-dlp.exe" (
    echo ERRO: bin\yt-dlp.exe nao foi encontrado.
    pause
    exit /b 1
)

if not exist "bin\ffmpeg.exe" (
    echo ERRO: bin\ffmpeg.exe nao foi encontrado.
    pause
    exit /b 1
)

if not exist "bin\ffprobe.exe" (
    echo ERRO: bin\ffprobe.exe nao foi encontrado.
    pause
    exit /b 1
)

echo [1/3] Preparando o icone...
py -c "import base64; from pathlib import Path; p=Path(r'assets\bigownloader.ico.b64'); Path(r'assets\bigownloader.ico').write_bytes(base64.b64decode(p.read_text(encoding='ascii'), validate=True))"
if errorlevel 1 (
    echo ERRO: nao foi possivel reconstruir o icone.
    pause
    exit /b 1
)

echo.
echo [2/3] Instalando/atualizando dependencias...
py -m pip install --upgrade customtkinter pillow psutil pyinstaller
if errorlevel 1 (
    echo ERRO: falha ao instalar dependencias.
    pause
    exit /b 1
)

echo.
echo [3/3] Compilando Bigownloader.exe...
py -m PyInstaller --noconfirm --clean --onefile --noconsole --name Bigownloader --icon "assets\bigownloader.ico" --add-data "assets\bigownloader.ico.b64;assets" --add-binary "bin\yt-dlp.exe;bin" --add-binary "bin\ffmpeg.exe;bin" --add-binary "bin\ffprobe.exe;bin" bigownloader.py
if errorlevel 1 (
    echo ERRO: a compilacao falhou.
    pause
    exit /b 1
)

echo.
echo ==========================================
echo BUILD CONCLUIDO!
echo Executavel: dist\Bigownloader.exe
echo Ao abrir o programa, ele cria o atalho na Area de Trabalho.
echo ==========================================
pause

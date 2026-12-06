@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ==========================================
echo       BIGOWNLOADER - COMPILADOR
echo ==========================================
echo.

rem Procura um Python real no PATH. Ignora atalhos quebrados da Microsoft Store
rem e launchers py que apontem para ambientes portateis removidos.
set "PYTHON_EXE="
set "PYTHON_ARGS="

for /f "delims=" %%P in ('where python.exe 2^>nul') do (
    if not defined PYTHON_EXE (
        "%%P" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
        if not errorlevel 1 set "PYTHON_EXE=%%P"
    )
)

if not defined PYTHON_EXE (
    where py.exe >nul 2>nul
    if not errorlevel 1 (
        py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
        if not errorlevel 1 (
            set "PYTHON_EXE=py"
            set "PYTHON_ARGS=-3"
        )
    )
)

if not defined PYTHON_EXE (
    echo ERRO: nao foi encontrado um Python 3.11 ou superior funcionando.
    echo.
    echo O pacote antigo estava procurando um runtime\python\python.exe
    echo que nao existe nesta pasta.
    echo.
    echo Para apenas usar o aplicativo, baixe Bigownloader.exe em:
    echo https://github.com/AdrianFBig/Bigownloader/releases/latest
    echo.
    echo Para compilar o codigo-fonte, instale Python 3.11+ e execute este arquivo novamente.
    pause
    exit /b 1
)

echo Python detectado: %PYTHON_EXE% %PYTHON_ARGS%
echo.

if not exist "assets\bigownloader.ico.b64" (
    echo ERRO: assets\bigownloader.ico.b64 nao foi encontrado.
    pause
    exit /b 1
)

if not exist "bin" mkdir "bin"

echo [1/5] Preparando o icone...
"%PYTHON_EXE%" %PYTHON_ARGS% -c "import base64; from pathlib import Path; p=Path(r'assets\bigownloader.ico.b64'); Path(r'assets\bigownloader.ico').write_bytes(base64.b64decode(p.read_text(encoding='ascii'), validate=True))"
if errorlevel 1 (
    echo ERRO: nao foi possivel reconstruir o icone usando o Python detectado.
    pause
    exit /b 1
)

echo.
echo [2/5] Obtendo yt-dlp...
if not exist "bin\yt-dlp.exe" (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe' -OutFile 'bin\yt-dlp.exe'"
    if errorlevel 1 (
        echo ERRO: nao foi possivel baixar yt-dlp.exe.
        pause
        exit /b 1
    )
)

echo.
echo [3/5] Obtendo FFmpeg...
if not exist "bin\ffmpeg.exe" set "NEED_FFMPEG=1"
if not exist "bin\ffprobe.exe" set "NEED_FFMPEG=1"
if defined NEED_FFMPEG (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $archive=Join-Path $env:TEMP 'Bigownloader_ffmpeg_essentials.zip'; $extract=Join-Path $env:TEMP 'Bigownloader_ffmpeg_essentials'; if(Test-Path $extract){Remove-Item -LiteralPath $extract -Recurse -Force}; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile $archive; Expand-Archive -LiteralPath $archive -DestinationPath $extract -Force; $ff=Get-ChildItem -Path $extract -Filter ffmpeg.exe -Recurse | Select-Object -First 1; $probe=Get-ChildItem -Path $extract -Filter ffprobe.exe -Recurse | Select-Object -First 1; if($null -eq $ff -or $null -eq $probe){throw 'FFmpeg ou FFprobe nao foi encontrado no pacote baixado.'}; Copy-Item -LiteralPath $ff.FullName -Destination 'bin\ffmpeg.exe' -Force; Copy-Item -LiteralPath $probe.FullName -Destination 'bin\ffprobe.exe' -Force; Remove-Item -LiteralPath $archive -Force; Remove-Item -LiteralPath $extract -Recurse -Force"
    if errorlevel 1 (
        echo ERRO: nao foi possivel baixar ou preparar FFmpeg.
        pause
        exit /b 1
    )
)

echo.
echo [4/5] Instalando/atualizando dependencias...
"%PYTHON_EXE%" %PYTHON_ARGS% -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
    echo ERRO: falha ao instalar dependencias.
    pause
    exit /b 1
)

echo.
echo [5/5] Compilando Bigownloader.exe...
"%PYTHON_EXE%" %PYTHON_ARGS% -m PyInstaller --noconfirm --clean --onefile --noconsole --name Bigownloader --collect-all customtkinter --icon "assets\bigownloader.ico" --add-data "assets\bigownloader.ico.b64;assets" --add-binary "bin\yt-dlp.exe;bin" --add-binary "bin\ffmpeg.exe;bin" --add-binary "bin\ffprobe.exe;bin" bigownloader.py
if errorlevel 1 (
    echo ERRO: a compilacao falhou.
    pause
    exit /b 1
)

echo.
echo ==========================================
echo BUILD CONCLUIDO!
echo Executavel: dist\Bigownloader.exe
echo O novo icone sera exibido no executavel e no cabecalho do app.
echo Ao abrir o programa, ele cria o atalho na Area de Trabalho.
echo ==========================================
pause

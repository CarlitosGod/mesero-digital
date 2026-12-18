@echo off
REM Arranca Mesero Digital para que los equipos de la red local entren por la IP de este PC.
REM Uso: doble clic, o desde la terminal: backend\iniciar_servidor.bat
setlocal
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo No encuentro el entorno virtual. Crea el venv e instala requirements.txt primero.
    pause
    exit /b 1
)

REM --- Modo servidor ---
set DJANGO_DEBUG=0
set DJANGO_ALLOWED_HOSTS=*
set PUERTO=8000

REM Clave secreta propia de este servidor. Se crea la primera vez y no se sube a GitHub.
if not exist ".secret_key" (
    venv\Scripts\python.exe -c "import secrets; open('.secret_key','w').write(secrets.token_urlsafe(50))"
)
set /p DJANGO_SECRET_KEY=<.secret_key

echo.
echo [1/3] Compilando el frontend de Angular...
pushd ..\frontend
call npm run build
if errorlevel 1 (
    popd
    echo El build de Angular fallo. Revisa el error de arriba.
    pause
    exit /b 1
)
popd

echo.
echo [2/3] Preparando la base de datos y los archivos estaticos...
venv\Scripts\python.exe manage.py migrate --noinput
if errorlevel 1 (
    echo Fallaron las migraciones. Revisa el error de arriba.
    pause
    exit /b 1
)
venv\Scripts\python.exe manage.py collectstatic --noinput >nul

REM IP de este PC en la red local
for /f "delims=" %%i in ('powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.InterfaceAlias -notmatch 'vEthernet|Loopback|VirtualBox|VMware' } | Select-Object -First 1).IPAddress"') do set IP=%%i

echo.
echo [3/3] Mesero Digital esta corriendo.
echo.
echo    Desde cualquier equipo de la red:  http://%IP%:%PUERTO%
echo    Cocina:                            http://%IP%:%PUERTO%/cocina
echo    Salon y QR de las mesas:           http://%IP%:%PUERTO%/salon
echo    Admin de Django:                   http://%IP%:%PUERTO%/admin
echo.
echo    Para apagarlo cierra esta ventana o presiona Ctrl+C.
echo.
venv\Scripts\waitress-serve.exe --listen=0.0.0.0:%PUERTO% --threads=8 config.wsgi:application

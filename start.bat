@echo off
setlocal
title Xiaoxiaozhi Campus Assistant
cd /d "%~dp0backend"

if not exist "%~dp0backend\app\main.py" goto nobackend
if not exist "%~dp0frontend\dist\index.html" goto nobuild

rem If Xiaoxiaozhi is already running on 8080, just open it.
python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=2).status==200 else 1)" >nul 2>nul
if not errorlevel 1 goto already

set PORT=8080
:findport
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if errorlevel 1 goto start
set /a PORT=PORT+1
if %PORT% GTR 8095 goto noport
goto findport

:start
echo.
echo   Xiaoxiaozhi - Campus Assistant
echo   Starting at http://127.0.0.1:%PORT%
echo.
start "Xiaoxiaozhi" /min cmd /c "python -m uvicorn app.main:app --host 127.0.0.1 --port %PORT%"
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:%PORT%"
echo   Browser opened. Close the "Xiaoxiaozhi" window to stop the server.
echo.
pause
exit /b 0

:already
echo.
echo   Xiaoxiaozhi is already running at http://127.0.0.1:8080
echo   Opening the browser...
start "" "http://127.0.0.1:8080"
timeout /t 2 /nobreak >nul
exit /b 0

:noport
echo   Ports 8080-8095 are all in use. Close something and try again.
pause
exit /b 1

:nobuild
echo   Frontend is not built yet. Run these first:
echo       cd frontend
echo       npm install
echo       npm run build
pause
exit /b 1

:nobackend
echo   backend\app\main.py not found.
echo   Keep this file in the project root and run it from there.
pause
exit /b 1

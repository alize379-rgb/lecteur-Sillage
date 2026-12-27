@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 goto python
py -3 Lancer.py %*
goto end
:python
python Lancer.py %*
:end
set "rc=%errorlevel%"
if not "%rc%"=="0" (
  echo.
  echo Echec du lancement de Sillage. Garde le message ci-dessus pour le diagnostic.
  pause
)
exit /b %rc%

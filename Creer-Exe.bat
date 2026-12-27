@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
where py.exe >nul 2>nul && set "PY=py -3"
if not exist sillage.py echo Place ce fichier a cote de sillage.py. & goto erreur
if not exist Sillage.ico echo Sillage.ico est absent. & goto erreur

%PY% -m venv .venv-build || goto erreur
set "VPY=.venv-build\Scripts\python.exe"
%VPY% -m pip install -r requirements.txt pyinstaller || goto erreur
%VPY% -m PyInstaller --noconfirm --clean --onefile --windowed --icon Sillage.ico --name Sillage --add-data "assets;assets" --hidden-import _cffi_backend sillage.py || goto erreur

set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" echo Exe cree : dist\Sillage.exe - Inno Setup 6 absent, pas d'installateur. & goto fin
"%ISCC%" Sillage.iss || goto erreur
echo Termine : dist\Sillage.exe et dist\Sillage-Setup.exe
:fin
pause
exit /b 0
:erreur
echo Echec. Garde le message ci-dessus.
pause
exit /b 1

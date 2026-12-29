@echo off
rem Vuelve a generar FotosRepetidas.exe despues de cambiar el codigo.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv || goto error
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller || goto error
.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --name FotosRepetidas --collect-all pillow_heif --distpath . --workpath build --specpath build app.py || goto error
echo.
echo Listo: FotosRepetidas.exe
pause
exit /b 0
:error
echo.
echo No se pudo crear el programa.
pause

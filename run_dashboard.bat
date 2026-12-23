@echo off
rem First run: creates a Python environment and installs packages. Later runs just start the dashboard.
cd /d "%~dp0"
set "ENVDIR=%LOCALAPPDATA%\tsg-venv"
if not exist "%ENVDIR%\ready.txt" (
  py -3.12 -m venv "%ENVDIR%" || goto fail
  "%ENVDIR%\Scripts\python.exe" -m pip install --use-feature=truststore -r requirements.txt || goto fail
  echo ok> "%ENVDIR%\ready.txt"
)
"%ENVDIR%\Scripts\python.exe" -m streamlit run app.py
goto :eof
:fail
echo Setup failed. See the message above.
pause

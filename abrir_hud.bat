@echo off
rem Abre o HUD do Coisinha numa janela propria (sem barra nem separadores).
rem O Coisinha tem de estar a correr (python main.py). Muda a pagina se quiseres.
set URL=http://127.0.0.1:8765/hud2.html
set FLAGS=--app=%URL% --start-fullscreen
where msedge >nul 2>nul && (start "" msedge %FLAGS% & exit /b)
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" %FLAGS% & exit /b)
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" (start "" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" %FLAGS% & exit /b)
start "" %URL%

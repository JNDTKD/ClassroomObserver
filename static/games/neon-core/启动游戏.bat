@echo off
rem Neon Core - open the game in the default browser.
setlocal
set "GAME_DIR=%~dp0"
if not exist "%GAME_DIR%index.html" (
  echo index.html was not found next to this launcher.
  pause
  exit /b 1
)
start "" "%GAME_DIR%index.html"
endlocal

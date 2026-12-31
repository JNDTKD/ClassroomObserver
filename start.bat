@echo off
chcp 65001 >nul
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import cv2, mediapipe, PIL, imageio_ffmpeg" >nul 2>nul
if errorlevel 1 (
  echo.
  echo [!] 还没有安装运行依赖。
  echo     请先双击运行 install.bat，安装完成后再运行 start.bat。
  echo.
  pause
  exit /b 1
)
echo 正在启动课堂观察助手...
echo 浏览器会自动打开；如果没打开，请访问 http://127.0.0.1:8765/
"%PY%" run.py %*
if errorlevel 1 (
  echo.
  echo [!] 启动失败，请截图上面的报错信息。
  pause
)
endlocal

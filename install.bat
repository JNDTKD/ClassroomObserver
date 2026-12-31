@echo off
chcp 65001 >nul
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"
echo ============================================
echo  课堂观察助手 - 首次安装
echo ============================================
echo.
where python >nul 2>nul
if errorlevel 1 goto :no_python
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 goto :old_python
if not exist ".venv\Scripts\python.exe" goto :create_venv
goto :install_deps
:create_venv
echo [1/4] 创建虚拟环境 .venv ...
python -m venv .venv
if errorlevel 1 goto :venv_fail
:install_deps
echo [2/4] 安装依赖（首次可能需要几分钟，取决于网速）...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :pip_fail
echo [3/4] 检查模型文件...
if not exist "models\pose_landmarker_lite.task" echo [!] 缺少 models\pose_landmarker_lite.task，请确认下载的是完整发布包。
if not exist "models\face_landmarker.task" echo [!] 缺少 models\face_landmarker.task，请确认下载的是完整发布包。
echo [4/4] 自检依赖...
".venv\Scripts\python.exe" -c "import numpy, cv2, mediapipe, PIL, imageio_ffmpeg; print('numpy', numpy.__version__, '| opencv', cv2.__version__, '| mediapipe', mediapipe.__version__)"
if errorlevel 1 goto :check_fail
echo.
echo 安装完成！以后双击 start.bat 即可启动。
echo 使用前请阅读 README.md 与 docs\PRIVACY_AND_LIMITS.md。
echo.
pause
endlocal
exit /b 0

:no_python
echo [!] 未找到 Python。请先安装 Python 3.11 或 3.12（64 位）：
echo     https://www.python.org/downloads/windows/
echo     安装时请勾选 "Add python.exe to PATH"。
goto :fail

:old_python
echo [!] Python 版本过旧，需要 3.11 或 3.12（64 位）。
python --version
goto :fail

:venv_fail
echo [!] 创建虚拟环境失败。请确认当前目录可写，或手动执行：
echo     python -m venv .venv
echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
goto :fail

:pip_fail
echo.
echo [!] 依赖安装失败。请检查网络；如果使用代理，请先在命令行设置好再运行。
echo     也可手动执行：.venv\Scripts\python.exe -m pip install -r requirements.txt
echo     然后把完整的报错信息发给我。
goto :fail

:check_fail
echo.
echo [!] 依赖已安装但自检失败；请把上面的报错信息发给我。
goto :fail

:fail
echo.
pause
endlocal
exit /b 1

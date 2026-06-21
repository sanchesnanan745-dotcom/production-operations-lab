@echo off
setlocal

cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] 未找到 .venv 虚拟环境。
    echo 请先运行:
    echo   py -3.11 -m venv .venv
    echo   .venv\Scripts\activate
    echo   python -m pip install -r requirements.txt
    pause
    exit /b 1
)

call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [ERROR] 虚拟环境激活失败。
    pause
    exit /b 1
)

python -m streamlit --version >nul 2>nul
if errorlevel 1 (
    echo [ERROR] 当前虚拟环境中未安装 Streamlit。
    echo 请运行:
    echo   python -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo 正在启动《生产运作与控制教学实验平台》...
echo 浏览器地址: http://localhost:8501
python -m streamlit run app.py

if errorlevel 1 (
    echo [ERROR] Streamlit 启动失败，请检查上方错误信息。
    pause
    exit /b 1
)

endlocal

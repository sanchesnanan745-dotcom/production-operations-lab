@echo off
setlocal

cd /d "%~dp0"

echo 此操作将删除本地数据库:
echo   data\production_operations_lab.db
echo 删除后，所有已创建的实验方案和正式结果都会丢失。
set /p CONFIRM=请输入 RESET 确认重置:

if /I not "%CONFIRM%"=="RESET" (
    echo 已取消重置。
    exit /b 0
)

if exist "data\production_operations_lab.db" (
    del /f "data\production_operations_lab.db"
    if errorlevel 1 (
        echo [ERROR] 数据库删除失败，请确认应用已关闭。
        pause
        exit /b 1
    )
    echo 数据库已删除。下次启动应用时会自动重新初始化。
) else (
    echo 数据库文件不存在，无需删除。
)

pause
endlocal

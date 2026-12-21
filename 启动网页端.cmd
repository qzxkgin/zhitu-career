@echo off
cd /d "%~dp0"
title 职途智伴 · 本地演示界面

set PY=python
where python >nul 2>nul || set PY=py

netstat -ano | findstr ":8765" | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo 本地界面已经在运行，正在打开浏览器...
    start "" http://127.0.0.1:8765
    timeout /t 2 >nul
    exit /b
)

echo ============================================================
echo   职途智伴 · 就业能力提升智能体（本地演示界面）
echo ------------------------------------------------------------
echo   服务地址：http://127.0.0.1:8765
echo   浏览器将在 3 秒后自动打开
echo   关闭本窗口即停止服务
echo ============================================================
echo.

start "" cmd /c "timeout /t 3 /nobreak >nul && start "" http://127.0.0.1:8765"
%PY% -u run_web.py

echo.
echo 服务已停止。若提示端口被占用，请先关闭占用 8765 的其他窗口。
pause

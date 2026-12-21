@echo off
cd /d "%~dp0"
title 职途智伴 · 局域网模式

set PY=python
where python >nul 2>nul || set PY=py
where %PY% >nul 2>nul
if errorlevel 1 (
    echo [错误] 没有找到 Python。请先安装 Python，并在安装时勾选 Add Python to PATH。
    echo.
    pause
    exit /b 1
)

echo ============================================================
echo   职途智伴 · 局域网访问模式
echo ------------------------------------------------------------
echo   局域网可用：简历诊断、模拟面试
echo   仅本机可用：数据看板、记忆分片、清空记忆
echo ============================================================
echo.

rem ---------- 1. 把监听地址切到 0.0.0.0 ----------
if not exist .env copy .env.example .env >nul
findstr /b /c:"WEB_HOST=0.0.0.0" .env >nul
if errorlevel 1 (
    powershell -NoProfile -Command "(Get-Content .env -Encoding UTF8) -replace '^WEB_HOST=.*','WEB_HOST=0.0.0.0' | Set-Content .env -Encoding UTF8"
    echo   [完成] 监听地址已切换为 0.0.0.0
) else (
    echo   [跳过] 监听地址已经是 0.0.0.0
)

rem ---------- 2. 检查端口占用 ----------
netstat -ano | findstr ":8765" | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo.
    echo   [注意] 8765 端口已被占用，说明已经有一个服务在运行。
    echo          请先关闭那个服务窗口，再运行本脚本；
    echo          否则新服务会因端口冲突启动失败，局域网仍然访问不了。
    echo.
    pause
    exit /b 0
)

rem ---------- 3. 列出可用地址 ----------
echo.
echo   把下面任意一条地址发给同学（同一局域网内可访问）：
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do (
    for /f "tokens=* delims= " %%b in ("%%a") do echo      http://%%b:8765
)
echo   （本机自己仍然可以用 http://127.0.0.1:8765）
echo.
echo   同学连不上时，用管理员身份执行一次下面这条命令：
echo     netsh advfirewall firewall add rule name="ZhiTuWeb" dir=in action=allow protocol=TCP localport=8765
echo.
echo ------------------------------------------------------------
echo   正在启动服务，本窗口必须保持开着（关闭即停止服务）
echo ------------------------------------------------------------
echo.

%PY% -u run_web.py

echo.
echo 服务已停止（退出码 %errorlevel%）。
echo 若上方有 Traceback 或 [错误] 字样，请把那段内容保留下来。
pause

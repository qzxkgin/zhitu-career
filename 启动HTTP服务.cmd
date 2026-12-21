@echo off
cd /d "%~dp0"
title 职途智伴 · MCP HTTP 服务（扣子接入用）

echo ============================================================
echo   环境自检
echo ------------------------------------------------------------
echo   工作目录：%CD%

set PY=python
where python >nul 2>nul
if errorlevel 1 (
    set PY=py
    where py >nul 2>nul
    if errorlevel 1 (
        echo   [错误] 没有找到 Python。
        echo          请确认已安装 Python，并在安装时勾选 Add Python to PATH。
        echo.
        pause
        exit /b 1
    )
)

for /f "delims=" %%v in ('%PY% --version 2^>^&1') do echo   Python ：%%v
echo   启动命令：%PY% -u mcp_http_server.py
echo ============================================================
echo.
echo   接下来会显示启动横幅，看到「工具数量：9」即为成功。
echo   本窗口必须保持打开，关闭即停止服务，
echo   服务一停，natapp 隧道与扣子都会立刻失效。
echo.

%PY% -u mcp_http_server.py

echo.
echo ------------------------------------------------------------
echo 服务已退出（退出码 %errorlevel%）。
echo 若上方有 [错误] 或 Traceback 字样，请把那段内容原样保存下来。
echo ------------------------------------------------------------
pause

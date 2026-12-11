@echo off
setlocal EnableExtensions
title Hospital Registration System - One-Click Start

set "MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 8.4\bin"
set "MYSQL_HOME=C:\Program Files\MySQL\MySQL Server 8.4"
set "MYSQL_DATA=C:\Users\Liuqsh21\mysql-data"
set "REDIS_DIR=C:\Users\Liuqsh21\redis"
set "JAVA_HOME=C:\Program Files\Eclipse Adoptium\jdk-17.0.20.101-hotspot"
set "ROOT=%~dp0"

echo ============================================================
echo   One-click start: MySQL + Redis + Backend + Frontend
echo ============================================================

echo [1/5] Checking MySQL (port 3306) ...
"%MYSQL_BIN%\mysql.exe" -uroot -p123456 -e "SELECT 1" >nul 2>&1
if errorlevel 1 (
    echo        MySQL is not running. Starting MySQL ...
    start "MySQL" "%MYSQL_BIN%\mysqld.exe" --basedir="%MYSQL_HOME%" --datadir="%MYSQL_DATA%" --port=3306
) else (
    echo        MySQL already running.
)

echo [2/5] Checking Redis (port 6379) ...
"%REDIS_DIR%\redis-cli.exe" ping >nul 2>&1
if errorlevel 1 (
    echo        Redis is not running. Starting Redis ...
    start "Redis" "%REDIS_DIR%\redis-server.exe" --port 6379
) else (
    echo        Redis already running.
)

echo [3/5] Waiting for MySQL and Redis to be ready ...
:wait_db
"%MYSQL_BIN%\mysql.exe" -uroot -p123456 -e "SELECT 1" >nul 2>&1
if errorlevel 1 goto retry_db
"%REDIS_DIR%\redis-cli.exe" ping >nul 2>&1
if errorlevel 1 goto retry_db
goto db_ready
:retry_db
timeout /t 2 /nobreak >nul
goto wait_db
:db_ready
echo        MySQL and Redis are ready.

echo [4/5] Starting Backend (port 8081). Takes about 15s ...
if not exist "C:\Users\Liuqsh21\order-reg-run" mkdir "C:\Users\Liuqsh21\order-reg-run"
copy /y "%ROOT%back\target\order-register-1.0.0.jar" "C:\Users\Liuqsh21\order-reg-run\" >nul
start "Backend" /D "C:\Users\Liuqsh21\order-reg-run" "%JAVA_HOME%\bin\java.exe" -jar order-register-1.0.0.jar --server.port=8081
set /a tries=0
:wait_backend
curl -s -o nul http://127.0.0.1:8081/zwz/common/captcha/init
if not errorlevel 1 goto backend_ready
set /a tries+=1
if %tries% GEQ 40 goto backend_fail
timeout /t 3 /nobreak >nul
goto wait_backend
:backend_ready
echo        Backend is ready.

echo [5/5] Starting Frontend (port 8080) ...
set "NODE_OPTIONS=--openssl-legacy-provider"
start "Frontend" /D "%ROOT%front" cmd /k "npm run dev"
echo        Waiting for frontend, then opening browser ...
timeout /t 10 /nobreak >nul
start "" http://localhost:8080

echo ============================================================
echo   DONE. Browser opened: http://localhost:8080
echo   Admin: admin / 123456     Patient: user4 / 123456
echo   Close each service window to stop that service.
echo ============================================================
pause
exit /b 0

:backend_fail
echo ============================================================
echo   ERROR: Backend did not become ready within 120s.
echo   Open the "Backend" window to see the error log.
echo ============================================================
pause
exit /b 1

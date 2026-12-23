@echo off
REM mcp_yt_transcript: start with the images already built (first time: _build.bat).
REM Works from anywhere (double-click): changes to this folder first.
cd /d "%~dp0"

if not exist .env (
  echo .env fehlt: .env.example nach .env kopieren und ausfuellen, siehe README.md
  goto :error
)
if not exist cloudflared\credentials.json (
  echo cloudflared\credentials.json fehlt, siehe README.md
  goto :error
)

docker compose up -d || goto :error
docker compose ps
exit /b 0

:error
echo.
echo FEHLER - siehe Ausgabe oben.
pause
exit /b 1

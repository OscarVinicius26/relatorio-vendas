@echo off
rem Abre o relatorio de vendas. Deixe a janela preta aberta enquanto usar.
cd /d "%~dp0"
where python >nul 2>nul && (python servidor.py & pause & exit /b)
where py >nul 2>nul && (py servidor.py & pause & exit /b)
echo Para abrir, instale o Python: https://www.python.org/downloads
pause

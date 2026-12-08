@echo off
chcp 65001 >nul
title Painel 1Doc - controle
cd /d "%~dp0"
set PORTA=8000
set URL=http://localhost:%PORTA%

:menu
cls
call :status
echo.
echo   ==========================================
echo     PAINEL 1DOC - CONTROLE
echo   ==========================================
echo.
echo     [1] Subir o painel
echo     [2] Abrir no navegador
echo     [3] Parar o painel (fecha o servidor)
echo     [4] Reiniciar o painel
echo     [5] Coletar agora (atualiza os dados do 1Doc)
echo     [0] Sair deste menu (o painel continua rodando)
echo.
set OPCAO=
set /p OPCAO=  Escolha uma opcao:

if "%OPCAO%"=="1" goto acao_subir
if "%OPCAO%"=="2" goto acao_abrir
if "%OPCAO%"=="3" goto acao_parar
if "%OPCAO%"=="4" goto acao_reiniciar
if "%OPCAO%"=="5" goto acao_coletar
if "%OPCAO%"=="0" exit /b 0
goto menu

:acao_subir
call :subir
goto pausa

:acao_abrir
call :status
start "" "%URL%"
goto pausa

:acao_parar
call :parar
goto pausa

:acao_reiniciar
call :parar
call :subir
goto pausa

:acao_coletar
echo   Coletando em uma nova janela (pode levar alguns minutos)...
start "Painel 1Doc - coleta manual" cmd /c "call coletar.bat & echo. & echo   Coleta terminada. Ultimas linhas de coleta.log: & powershell -NoProfile -Command Get-Content coleta.log -Tail 15 -Encoding UTF8 & echo. & pause"
goto pausa

:pausa
echo.
pause >nul
goto menu

:: ---------------------------------------------------------------
:: Mostra se o servidor esta respondendo na porta
:status
set PID=
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":%PORTA% .*LISTENING"') do set PID=%%p
if defined PID (
    echo   Situacao: ATIVO em %URL%  ^(PID %PID%^)
) else (
    echo   Situacao: PARADO
)
exit /b

:: ---------------------------------------------------------------
:: Sobe o uvicorn numa janela propria (fechar a janela tambem para o servidor)
:subir
set PID=
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":%PORTA% .*LISTENING"') do set PID=%%p
if defined PID (
    echo   O painel ja esta ativo. Nada a fazer.
    exit /b
)
if "%CHAVE_SESSAO%"=="" echo   AVISO: CHAVE_SESSAO nao definida. Quem estiver logado sera deslogado ao reiniciar.
echo   Subindo o painel em uma nova janela...
start "Painel 1Doc - servidor (feche esta janela para parar)" cmd /k python -m uvicorn api.main:app --host 0.0.0.0 --port %PORTA%
timeout /t 4 /nobreak >nul
call :status
exit /b

:: ---------------------------------------------------------------
:: Encerra apenas o processo que escuta na porta do painel (nao mexe em outros node/python)
:parar
set PID=
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":%PORTA% .*LISTENING"') do set PID=%%p
if not defined PID (
    echo   O painel ja estava parado.
    exit /b
)
echo   Parando o painel (PID %PID%)...
taskkill /PID %PID% /T /F >nul 2>&1
timeout /t 2 /nobreak >nul
call :status
exit /b

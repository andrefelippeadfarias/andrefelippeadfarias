@echo off
rem Abre o painel do Guardiao do Servidor pelo tunel SSH (Windows).
rem Guia completo: docs/painel-acesso.md
rem 1. Troque COLOQUE_O_IP_AQUI pelo IP do seu servidor.
rem 2. Copie a chave do tunel para a pasta .ssh do seu usuario (veja CHAVE).
rem 3. De dois cliques neste arquivo e deixe a janela aberta.
rem Se a porta 8787 do seu computador estiver ocupada, troque so PORTA (ex.: 8790).
rem PORTA_SERVIDOR e a porta do painel no servidor: nao mude.
setlocal
set "SERVIDOR=COLOQUE_O_IP_AQUI"
set "PORTA=8787"
set "PORTA_SERVIDOR=8787"
set "CHAVE=%USERPROFILE%\.ssh\guardiao-painel-chave"

if "%SERVIDOR%"=="COLOQUE_O_IP_AQUI" (
    echo Falta o IP do servidor.
    echo Abra este arquivo no Bloco de Notas e troque COLOQUE_O_IP_AQUI pelo IP do servidor.
    pause
    exit /b 1
)

where ssh >nul 2>nul
if errorlevel 1 (
    echo Nao achei o programa ssh neste computador.
    echo No Windows 10 e 11 ele vem junto: Configuracoes, Aplicativos, Recursos opcionais,
    echo "Cliente OpenSSH". Instale e rode este arquivo de novo.
    pause
    exit /b 1
)

if not exist "%CHAVE%" (
    echo Nao achei a chave do tunel em:
    echo   %CHAVE%
    echo Copie o arquivo guardiao-painel-chave do servidor para essa pasta.
    pause
    exit /b 1
)

echo Abrindo o tunel para o painel em %SERVIDOR%...
echo Deixe esta janela aberta enquanto usa o painel. Para sair, feche a janela.
echo Se o navegador abrir com erro, volte a janela preta, digite yes se ela perguntar,
echo e recarregue a pagina com F5.
start "" /b cmd /c "timeout /t 3 /nobreak >nul & start "" http://localhost:%PORTA%/"
ssh -N -L %PORTA%:127.0.0.1:%PORTA_SERVIDOR% -i "%CHAVE%" -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 painel-tunel@%SERVIDOR%
if errorlevel 1 (
    echo.
    echo O tunel nao abriu ou caiu. Confira:
    echo  - a porta %PORTA% deste computador pode estar ocupada: troque PORTA=8787 por PORTA=8790;
    echo  - a chave esta em %CHAVE% e e a mesma criada pelo instalador;
    echo  - o IP do servidor esta certo: %SERVIDOR%;
    echo  - o servidor esta ligado e o SSH responde;
    echo  - se aparecer UNPROTECTED PRIVATE KEY FILE ou bad permissions, a chave esta aberta demais.
    echo    Rode no Prompt de Comando e tente de novo:
    echo    icacls "%%USERPROFILE%%\.ssh\guardiao-painel-chave" /inheritance:r /grant:r "%%USERNAME%%":R
    pause
    exit /b 1
)
endlocal

@echo off
rem Atualiza os dados (FIRMS, UCDP, GDELT, ...), refaz o modelo e os niveis do MCE.
rem Demora: o pipeline uns minutos; a validacao 2022-2025 pode levar 20-40 minutos.
setlocal
cd /d "%~dp0"

echo === 1/3 Pipeline (etapas 1-5) ===
py -3.11 pipeline\run_pipeline.py
if errorlevel 1 goto erro

echo === 2/3 Validacao 2022-2025 e calibracao do modelo ===
py -3.11 pipeline\validate_signature.py
if errorlevel 1 goto erro

echo === 3/3 Niveis de risco do MCE ===
py -3.11 pipeline\calibrate_mce_levels.py
if errorlevel 1 goto erro

echo.
echo Concluido. Se a app estiver aberta, feche a janela "Ucrania OSINT app" e volte a correr iniciar_app.bat.
pause
exit /b 0

:erro
echo.
echo *** Ocorreu um erro (ver mensagens acima). ***
pause
exit /b 1

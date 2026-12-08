@echo off
REM Coleta incremental do 1Doc. Chamado pelo Agendador de Tarefas do Windows.
REM Roda fora do processo web de proposito: se a API do 1Doc cair de madrugada,
REM o sistema continua no ar mostrando o dado de ontem, em vez de morrer junto.
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python 1doc_cadeia_licitacao.py ingerir >> coleta.log 2>&1

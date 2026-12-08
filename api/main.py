# -*- coding: utf-8 -*-
"""Aplicação do painel do Secretário de Administração.

    uvicorn api.main:app --host 0.0.0.0 --port 8000

Um processo, uma porta: serve o JSON em /api e a SPA compilada no resto.
"""
import os
import sqlite3

from fastapi import Depends, FastAPI

import acompanhamento
import coleta_manual
import espelho
from api.auth import rotas as rotas_auth
from api.auth import usuario_admin, usuario_logado
from api.rotas_admin import rotas as rotas_admin
from api.rotas_anotacoes import rotas as rotas_anotacoes
from api.rotas_contratacoes import rotas as rotas_contratacoes

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESPELHO_PADRAO = os.path.join(BASE_DIR, "cadeias.db")
ACOMPANHAMENTO_PADRAO = os.path.join(BASE_DIR, "acompanhamento.db")


def criar_app(caminho_espelho=None, caminho_acompanhamento=None, chave_sessao=None,
              coletor=None):
    caminho = caminho_espelho or ESPELHO_PADRAO
    # Documentação desligada de propósito: /docs, /openapi.json e /redoc
    # expõem a topologia da API (inclusive os campos de anotação) sem exigir
    # sessão. Ninguém na rede interna usa essas rotas hoje, e fechar é
    # barato; docs_url sozinho não desativa openapi_url nem redoc_url, os
    # três precisam ser None (isso também remove /docs/oauth2-redirect, que
    # o FastAPI só registra quando docs_url existe).
    app = FastAPI(title="Gargalos, Secretaria de Administração",
                 docs_url=None, openapi_url=None, redoc_url=None)

    # A chave assina o cookie de sessão. Fixá-la no ambiente mantém a sessão
    # válida entre reinícios do servidor; sem ela, todo mundo é deslogado a
    # cada reinício.
    from starlette.middleware.sessions import SessionMiddleware
    chave = chave_sessao or os.environ.get("CHAVE_SESSAO")
    if not chave:
        print("AVISO: CHAVE_SESSAO não definida; todos serão deslogados no próximo "
              "reinício do servidor. Ver OPERACAO.md.", flush=True)
    app.add_middleware(
        SessionMiddleware,
        secret_key=chave or os.urandom(32).hex(),
        session_cookie="sessao", same_site="lax", https_only=False, max_age=8 * 3600)

    # /api/compras manda todas as compras numa resposta (~500 KB na base de
    # 2026-10-15); comprimida cai para uma fração disso.
    from starlette.middleware.gzip import GZipMiddleware
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    if os.path.exists(caminho):
        espelho.garantir_wal(caminho)
    app.state.espelho = espelho.Espelho(caminho)

    con = sqlite3.connect(caminho_acompanhamento or ACOMPANHAMENTO_PADRAO,
                          check_same_thread=False)
    con.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(con)
    app.state.acompanhamento = con
    app.state.coletor = coletor or coleta_manual.Coletor()

    # A leitura também exige sessão: o detalhe de uma contratação carrega o
    # texto das anotações (quem cobrou, o que disse, o setor cobrado), e a
    # lista expõe `cobrado_ha` — ambos dado que a autenticação existe
    # justamente para proteger. Só /api/login, /api/logout e /api/eu (que
    # é como o frontend descobre se há sessão) ficam de fora.
    #
    # A dependência entra nos dois routers, não só em quem lê: proteção que
    # depende de cada rota nova lembrar de declarar `Depends(usuario_logado)`
    # é exatamente o padrão que produziu o vazamento original. `rotas_anotacoes`
    # mantém o `Depends` também na assinatura da função porque usa o `usuario`
    # retornado para gravar a autoria; aqui, redundante de propósito.
    app.include_router(rotas_contratacoes, dependencies=[Depends(usuario_logado)])
    app.include_router(rotas_auth)
    app.include_router(rotas_anotacoes, dependencies=[Depends(usuario_logado)])
    app.include_router(rotas_admin, dependencies=[Depends(usuario_admin)])
    _montar_spa(app)
    return app


DIST = os.path.join(BASE_DIR, "web", "dist")


def _montar_spa(app):
    """Serve a SPA compilada. /assets vem do StaticFiles; um arquivo solto na
    raiz do dist (favicon.svg, icons.svg — o que o Vite copia de public/) é
    servido direto se existir; só o que sobra cai no index.html, porque o
    roteamento dessas rotas é do lado do navegador. As rotas de /api escapam
    deste catch-all por já estarem registradas antes dele. Documentação
    desligada (`docs_url`/`openapi_url`/`redoc_url` em None): /api/docs cai
    no 404 do prefixo "api/" como qualquer rota de API inexistente; já
    /openapi.json e /redoc, que o FastAPI registra na raiz (fora de /api),
    caem neste catch-all como qualquer caminho desconhecido do lado do
    cliente e recebem a SPA — nunca o schema ou a UI de documentação.

    O 503 com instrução existe para o caso de alguém subir o servidor sem ter
    rodado o build: uma tela em branco não diz o que fazer, esta mensagem diz.
    """
    from fastapi import HTTPException
    from fastapi.responses import FileResponse, HTMLResponse
    from fastapi.staticfiles import StaticFiles

    assets = os.path.join(DIST, "assets")
    if os.path.isdir(assets):
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{caminho:path}", include_in_schema=False)
    def spa(caminho: str):
        if caminho.startswith("api/"):
            raise HTTPException(404)

        dist_norm = os.path.normpath(DIST)
        # normpath resolve qualquer "../" antes da comparação: caminho não
        # sai do dist mesmo que alguém tente escapar com ../../ na URL.
        candidato = os.path.normpath(os.path.join(dist_norm, caminho))
        dentro_do_dist = candidato == dist_norm or candidato.startswith(dist_norm + os.sep)
        if dentro_do_dist and os.path.isfile(candidato):
            return FileResponse(candidato)

        indice = os.path.join(DIST, "index.html")
        if not os.path.exists(indice):
            return HTMLResponse(
                "<h1>Interface não compilada</h1>"
                "<p>Rode <code>cd web &amp;&amp; npm install &amp;&amp; npm run build</code>.</p>",
                status_code=503)
        return FileResponse(indice)


app = criar_app()

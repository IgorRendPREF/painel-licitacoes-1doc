import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import api.main as api_main
from api.main import criar_app


def test_raiz_serve_a_spa():
    # O build agora é versionado (web/dist entra no commit), então este
    # ramo roda sempre num checkout normal, sem "if" decidindo o quê afirmar.
    c = TestClient(criar_app())
    r = c.get("/")
    assert r.status_code == 200
    assert "<div id=\"root\">" in r.text


def test_rota_desconhecida_cai_na_spa():
    c = TestClient(criar_app())
    assert c.get("/contratacao/123").status_code == 200


def test_api_inexistente_continua_dando_404():
    c = TestClient(criar_app())
    assert c.get("/api/nao_existe").status_code == 404


def test_documentacao_da_api_esta_desligada():
    # /docs, /openapi.json e /redoc expõem a topologia da API (inclusive os
    # campos de anotação) sem exigir sessão. docs_url=None sozinho não
    # desativa openapi_url nem redoc_url: os três têm que virar None.
    c = TestClient(criar_app())
    # /api/docs está sob o prefixo /api: some, e o catch-all devolve 404
    # (mesmo tratamento de qualquer rota de API inexistente).
    assert c.get("/api/docs").status_code == 404
    # /openapi.json, /redoc e /docs/oauth2-redirect eram registrados na raiz,
    # fora do prefixo /api. Sem a rota, o catch-all da SPA os trata como
    # qualquer caminho desconhecido do lado do cliente: 200, mas com o shell
    # da SPA, nunca o schema ou a UI de documentação.
    for caminho in ("/openapi.json", "/redoc", "/docs/oauth2-redirect"):
        r = c.get(caminho)
        assert r.status_code == 200
        assert "<div id=\"root\">" in r.text
        assert "openapi" not in r.text.lower()
        assert "swagger" not in r.text.lower()


def test_arquivo_solto_na_raiz_do_dist_e_servido_de_verdade(tmp_path, monkeypatch):
    # O Vite copia o conteúdo de public/ (favicon.svg, icons.svg) para a raiz
    # do dist, fora de /assets. Se o catch-all não souber disso, ele devolve
    # o index.html no lugar do ícone: 200 sozinho não prova nada aqui, por
    # isso a asserção olha o content-type e o corpo, não só o status.
    (tmp_path / "index.html").write_text("<div id=\"root\"></div>", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg></svg>", encoding="utf-8")
    monkeypatch.setattr(api_main, "DIST", str(tmp_path))

    c = TestClient(criar_app())
    r = c.get("/favicon.svg")
    assert r.status_code == 200
    assert "text/html" not in r.headers["content-type"]
    assert "<div id=\"root\">" not in r.text


def test_sem_build_devolve_503_com_instrucao(tmp_path, monkeypatch):
    # Determinístico: aponta DIST para um diretório vazio em vez de confiar
    # em o checkout ter ou não web/dist/index.html. Como o build agora é
    # versionado, esse arquivo existe sempre num checkout normal, e o ramo
    # do 503 nunca rodaria sozinho se o teste dependesse disso.
    monkeypatch.setattr(api_main, "DIST", str(tmp_path))
    c = TestClient(criar_app())
    r = c.get("/")
    assert r.status_code == 503
    assert "npm run build" in r.text

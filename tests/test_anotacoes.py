import os
import sqlite3
import sys

import pytest
from datetime import date, timedelta
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento
from api.main import criar_app
from test_cadeias import DDL_TESTE

# Datas relativas a hoje: fixas, o PA sai da janela de 90 dias e a lista fica
# vazia — o teste de cobrança quebra e o de vazamento passa sem conferir nada.
PAROU = str(date.today() - timedelta(days=30))
COBRADO = str(date.today() - timedelta(days=23))


@pytest.fixture
def cliente(tmp_path):
    esp = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(esp)
    con.executescript(DDL_TESTE)
    con.execute(
        "INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,"
        " assunto_nome, elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES ('H1',1,NULL,1,2026,43208,'Pregão Eletrônico','licitacao','Merenda',"
        " '2026-01-01','PMM-SMS - Saúde','PMM-ADV-ADM - Procuradoria','Recebido',0,"
        " 'Publicação',?,?)", (PAROU + " 10:00:00", PAROU + " 00:00:00"))
    con.commit()
    con.close()

    aco = str(tmp_path / "acompanhamento.db")
    c2 = sqlite3.connect(aco)
    c2.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(c2)
    acompanhamento.criar_usuario(c2, "igor", "Igor", "senha-boa")
    c2.close()

    return TestClient(criar_app(caminho_espelho=esp, caminho_acompanhamento=aco,
                                chave_sessao="teste"))


def test_registrar_sem_login_devolve_401(cliente):
    r = cliente.post("/api/contratacoes/1/anotacoes",
                     json={"tipo": "cobranca", "texto": "cobrei"})
    assert r.status_code == 401


def test_registrar_com_login_grava_e_aparece_no_detalhe(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    r = cliente.post("/api/contratacoes/1/anotacoes",
                     json={"tipo": "cobranca", "texto": "liguei", "quando": COBRADO})
    assert r.status_code == 201
    assert r.json()["autor"] == "Igor"
    # O setor cobrado é copiado no momento: daqui a um mês o processo terá
    # mudado de setor e o registro precisa dizer quem foi cobrado então.
    assert "Procuradoria" in r.json()["destino"]

    d = cliente.get("/api/contratacoes/1").json()
    assert len(d["anotacoes"]) == 1


def test_tipo_invalido_devolve_422(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    r = cliente.post("/api/contratacoes/1/anotacoes", json={"tipo": "bilhete"})
    assert r.status_code == 422


def test_anotar_pa_fora_do_espelho_devolve_404(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    r = cliente.post("/api/contratacoes/99999/anotacoes",
                     json={"tipo": "observacao", "texto": "x"})
    assert r.status_code == 404


def test_linha_marca_cobrado_e_parado(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    cliente.post("/api/contratacoes/1/anotacoes",
                 json={"tipo": "cobranca", "texto": "cobrei", "quando": COBRADO})
    linhas = cliente.get("/api/contratacoes").json()["linhas"]
    # O PA não se moveu há 30 dias e foi cobrado há 23: é caso grave.
    assert linhas[0]["cobrado_ha"] is not None


def test_arquivar_a_caixa_depois_da_cobranca_nao_apaga_o_sinal(cliente, tmp_path):
    # Arquivamento mexe em `ultima_movimentacao`, mas não é o processo andar.
    con = sqlite3.connect(str(tmp_path / "cadeias.db"))
    con.execute("UPDATE pa SET ultima_tramitacao=?, ultima_movimentacao=?",
                (PAROU + " 10:00:00", str(date.today()) + " 09:00:00"))
    con.commit()
    con.close()
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    cliente.post("/api/contratacoes/1/anotacoes",
                 json={"tipo": "cobranca", "texto": "cobrei", "quando": COBRADO})
    linhas = cliente.get("/api/contratacoes").json()["linhas"]
    assert linhas[0]["cobrado_ha"] == 23


def test_anonimo_nao_ve_anotacao_nem_sinal_de_cobranca(cliente):
    """Regressão do Critical da revisão de segurança: uma requisição sem
    cookie contra /api/contratacoes/1 devolvia o texto integral de uma
    cobrança, o nome de quem cobrou e o setor cobrado; /api/contratacoes
    devolvia `cobrado_ha`, revelando que existe cobrança e há quantos dias.

    Reproduz o achado passo a passo: entra, grava a cobrança, sai, limpa os
    cookies (simula uma aba nova, sem sessão) e confere que nem o detalhe nem
    a lista vazam o que só quem tem sessão pode ver.
    """
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    cliente.post("/api/contratacoes/1/anotacoes",
                 json={"tipo": "cobranca", "texto": "cobrei", "quando": COBRADO})
    cliente.post("/api/logout")
    cliente.cookies.clear()

    r_detalhe = cliente.get("/api/contratacoes/1")
    assert r_detalhe.status_code == 401
    assert "anotacoes" not in r_detalhe.json()
    assert "cobrei" not in r_detalhe.text

    r_lista = cliente.get("/api/contratacoes")
    assert r_lista.status_code == 401
    assert "cobrado_ha" not in r_lista.text


def test_cobranca_grava_o_setor_onde_o_processo_esta(cliente, tmp_path):
    # O setor cobrado é copiado no momento do registro e nunca mais muda: se
    # saísse do destinatário original, a cobrança ficaria registrada contra o
    # setor errado para sempre.
    con = sqlite3.connect(str(tmp_path / "cadeias.db"))
    con.execute("UPDATE pa SET setor_atual='PMM-SADM-DGA-SCL-DC - Divisão de Contratos'")
    con.commit()
    con.close()
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    r = cliente.post("/api/contratacoes/1/anotacoes",
                     json={"tipo": "cobranca", "texto": "liguei", "quando": COBRADO})
    assert r.json()["destino"] == "PMM-SADM-DGA-SCL-DC - Divisão de Contratos"

import os
import sqlite3
import sys
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento
from api.main import criar_app
from test_cadeias import DDL_TESTE

PAROU = str(date.today() - timedelta(days=30))


@pytest.fixture
def ambiente(tmp_path):
    esp = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(esp)
    con.executescript(DDL_TESTE)
    con.execute(
        "INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,"
        " assunto_nome, elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, ultima_tramitacao,"
        " coletado_em)"
        " VALUES ('H1',1,NULL,1,2026,43208,'Pregão Eletrônico','licitacao','Merenda',"
        " ?,'PMM-SMS - Saúde','PMM-ADV-ADM - Procuradoria','Recebido',0,"
        " 'Publicação',?,?,?)",
        (str(date.today() - timedelta(days=60)), PAROU + " 10:00:00",
         PAROU + " 10:00:00", PAROU + " 00:00:00"))
    con.commit()
    con.close()

    aco = str(tmp_path / "acompanhamento.db")
    c2 = sqlite3.connect(aco)
    c2.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(c2)
    acompanhamento.criar_usuario(c2, "igor", "Igor", "senha-boa")
    c2.close()

    cli = TestClient(criar_app(caminho_espelho=esp, caminho_acompanhamento=aco,
                               chave_sessao="teste"))
    cli.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    return cli, esp


def _ids(cli):
    return [l["id"] for l in cli.get("/api/compras").json()["linhas"]]


def test_arquivar_tira_das_listas_e_dos_numeros(ambiente):
    cli, _ = ambiente
    assert _ids(cli) == [1]
    r = cli.post("/api/contratacoes/1/arquivar", json={"motivo": "concluida"})
    assert r.status_code == 201

    compras = cli.get("/api/compras").json()
    assert compras["linhas"] == [] and compras["arquivadas"] == 1
    assert cli.get("/api/contratacoes").json()["resumo"]["em_andamento"] == 0

    arq = cli.get("/api/arquivadas").json()
    assert arq[0]["linha"]["id"] == 1
    assert arq[0]["arquivamento"]["motivo"] == "concluida"
    assert arq[0]["arquivamento"]["autor"] == "Igor"

    d = cli.get("/api/contratacoes/1").json()
    assert d["arquivada"]["motivo"] == "concluida"


def test_outro_exige_texto_e_motivo_fora_da_lista_recusa(ambiente):
    cli, _ = ambiente
    assert cli.post("/api/contratacoes/1/arquivar",
                    json={"motivo": "outro", "texto": "  "}).status_code == 422
    assert cli.post("/api/contratacoes/1/arquivar",
                    json={"motivo": "porque sim"}).status_code == 422
    assert cli.post("/api/contratacoes/1/arquivar",
                    json={"motivo": "outro", "texto": "PA em papel"}).status_code == 201


def test_arquivar_duas_vezes_e_desarquivar_sem_arquivo_dao_409(ambiente):
    cli, _ = ambiente
    assert cli.post("/api/contratacoes/1/desarquivar").status_code == 409
    cli.post("/api/contratacoes/1/arquivar", json={"motivo": "duplicada"})
    assert cli.post("/api/contratacoes/1/arquivar",
                    json={"motivo": "duplicada"}).status_code == 409


def test_desarquivar_devolve_a_lista_e_guarda_historico(ambiente):
    cli, _ = ambiente
    cli.post("/api/contratacoes/1/arquivar", json={"motivo": "cancelada"})
    assert cli.post("/api/contratacoes/1/desarquivar").status_code == 204
    assert _ids(cli) == [1]
    d = cli.get("/api/contratacoes/1").json()
    assert d["arquivada"] is None
    assert [e["acao"] for e in d["historico_arquivo"]] == ["desarquivar", "arquivar"]


def test_tramitacao_depois_do_arquivo_volta_sozinha(ambiente):
    cli, esp = ambiente
    cli.post("/api/contratacoes/1/arquivar", json={"motivo": "concluida"})
    assert _ids(cli) == []

    depois = (datetime.now() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    con = sqlite3.connect(esp)
    con.execute("UPDATE pa SET ultima_tramitacao=?, ultima_movimentacao=?",
                (depois, depois))
    con.commit()
    con.close()

    assert _ids(cli) == [1]
    d = cli.get("/api/contratacoes/1").json()
    assert d["arquivada"] is None
    assert d["voltou_em"] == depois


def test_arquivar_a_caixa_nao_desarquiva(ambiente):
    """`ultima_movimentacao` muda quando um setor arquiva a própria caixa: não
    é o processo andando."""
    cli, esp = ambiente
    cli.post("/api/contratacoes/1/arquivar", json={"motivo": "concluida"})
    depois = (datetime.now() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    con = sqlite3.connect(esp)
    con.execute("UPDATE pa SET ultima_movimentacao=?", (depois,))
    con.commit()
    con.close()
    assert _ids(cli) == []

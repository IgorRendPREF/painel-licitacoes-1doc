import os
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento
from api.main import criar_app
from test_arquivamento import ambiente  # noqa: F401  (fixture: PA 1, usuário igor logado)


def _entrar(cli, login, senha):
    assert cli.post("/api/login", json={"login": login, "senha": senha}).status_code == 200


@pytest.fixture
def adm(ambiente, tmp_path):
    cli, _ = ambiente
    con = sqlite3.connect(str(tmp_path / "acompanhamento.db"))
    con.row_factory = sqlite3.Row
    acompanhamento.criar_usuario(con, "chefe", "Chefe", "senha-chefe", admin=True)
    con.close()
    return cli


def test_quem_nao_e_admin_leva_403(adm):
    # `ambiente` deixa logado o igor, que não é admin.
    assert adm.get("/api/eu").json()["admin"] is False
    assert adm.get("/api/admin/usuarios").status_code == 403
    assert adm.post("/api/admin/usuarios", json={
        "login": "x1", "nome": "X", "senha": "12345678"}).status_code == 403


def test_admin_cadastra_desativa_e_tudo_fica_registrado(adm):
    adm.post("/api/contratacoes/1/anotacoes", json={"tipo": "cobranca", "texto": "liguei"})
    adm.post("/api/contratacoes/1/arquivar", json={"motivo": "concluida"})
    _entrar(adm, "chefe", "senha-chefe")
    assert adm.get("/api/eu").json()["admin"] is True

    r = adm.post("/api/admin/usuarios", json={"login": "maria", "nome": "Maria", "senha": "curta"})
    assert r.status_code == 422
    r = adm.post("/api/admin/usuarios", json={"login": "maria", "nome": "Maria",
                                              "senha": "senha-maria"})
    assert r.status_code == 201 and r.json()["ativo"] is True
    maria = r.json()["id"]
    assert adm.post("/api/admin/usuarios", json={"login": "maria", "nome": "Outra Maria",
                                                 "senha": "senha-maria"}).status_code == 409
    assert adm.post(f"/api/admin/usuarios/{maria}/senha",
                    json={"senha": "outra-senha"}).status_code == 204
    assert adm.post(f"/api/admin/usuarios/{maria}/ativo",
                    json={"ativo": False}).status_code == 204
    eu = adm.get("/api/eu").json()["id"]
    assert adm.post(f"/api/admin/usuarios/{eu}/ativo", json={"ativo": False}).status_code == 409

    ativ = adm.get("/api/admin/atividades").json()
    resumo = [(a["acao"], a["autor"]) for a in ativ]
    assert resumo == [("usuario_desativado", "Chefe"), ("senha_redefinida", "Chefe"),
                      ("usuario_criado", "Chefe"), ("arquivar", "Igor"), ("cobranca", "Igor")]
    assert ativ[-1]["pa"] == "1/2026" and ativ[-1]["detalhe"] == "liguei"
    igor = ativ[-1]["usuario_id"]
    assert {a["acao"] for a in adm.get(f"/api/admin/atividades?usuario_id={igor}").json()} \
        == {"arquivar", "cobranca"}


def test_migracao_marca_o_login_admin_e_traz_o_historico(tmp_path):
    con = sqlite3.connect(str(tmp_path / "a.db"))
    con.row_factory = sqlite3.Row
    con.executescript(
        "CREATE TABLE usuario (id INTEGER PRIMARY KEY, login TEXT UNIQUE NOT NULL,"
        " nome TEXT NOT NULL, senha_hash TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1,"
        " criado_em TEXT NOT NULL);"
        "INSERT INTO usuario VALUES (1,'admin','Adm','x',1,'2026'),(2,'ana','Ana','x',1,'2026');"
        "CREATE TABLE anotacao (id INTEGER PRIMARY KEY, id_emissao INTEGER NOT NULL,"
        " tipo TEXT NOT NULL, texto TEXT, quando TEXT NOT NULL, registrado_em TEXT NOT NULL,"
        " usuario_id INTEGER NOT NULL, destino TEXT);"
        "INSERT INTO anotacao VALUES (1,7,'observacao','oi','2026-10-01','2026-10-01T09:00:00',2,NULL);")
    acompanhamento.criar_esquema(con)
    assert [(u["login"], u["admin"]) for u in acompanhamento.usuarios(con)] == [
        ("admin", 1), ("ana", 0)]
    assert [(a["acao"], a["autor"]) for a in acompanhamento.atividades(con)] == [("observacao", "Ana")]
    acompanhamento.criar_esquema(con)   # segunda vez não duplica
    assert len(acompanhamento.atividades(con)) == 1

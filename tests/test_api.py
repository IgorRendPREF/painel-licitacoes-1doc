import os
import sqlite3
import sys
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento
from api.main import criar_app
from test_cadeias import DDL_TESTE


def _cliente_logado(caminho_espelho, caminho_acompanhamento):
    """A leitura agora exige sessão: todo teste deste arquivo bate em
    /api/contratacoes ou /api/coleta como o Secretário logado, não como
    visitante anônimo."""
    con = sqlite3.connect(caminho_acompanhamento)
    con.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(con)
    acompanhamento.criar_usuario(con, "igor", "Igor", "senha-boa")
    con.close()

    c = TestClient(criar_app(caminho_espelho=caminho_espelho,
                             caminho_acompanhamento=caminho_acompanhamento,
                             chave_sessao="teste"))
    c.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    return c


def _pa(con, id_emissao, destino, objeto="Merenda escolar", elo="licitacao",
        etapa="Publicação", base=None, origem="PMM-SMS - Secretaria de Saúde"):
    con.execute(
        "INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,"
        " assunto_nome, elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (f"H{id_emissao}", id_emissao, base, id_emissao, 2026, 43208,
         "Pregão Eletrônico", elo, objeto, "2026-01-01",
         origem, destino, "Recebido", 0, etapa,
         # Relativo a hoje: fixo em 2026-07-26, saía da janela de 90 dias
         # em 2026-10-24 e as listas ficavam vazias.
         str(datetime.now() - timedelta(days=2))[:19], "2026-07-28 00:00:00"))


@pytest.fixture
def cliente(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    _pa(con, 2, "PMM-ADV-ADM - Procuradoria de Licitações", objeto="Asfalto",
        origem="PMM-SEDUC-C - Compras Educação")
    # Dormente no funil desde 2024: mais de 180 dias sem tramitar, então cai
    # na fila de faxina ("a_conferir"), não em "esquecidas" (Tarefa 3).
    con.execute(
        "INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,"
        " assunto_nome, elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("H3", 3, None, 3, 2024, 43208, "Pregão Eletrônico", "instrucao",
         "Antiga", "2024-01-01", "PMM-SMS - Secretaria de Saúde",
         "PMM-SADM-DGA-SCL-SAC - Central de Análise", "Recebido", 0,
         "Publicação", "2024-02-01 10:00:00", "2026-07-28 00:00:00"))
    _pa(con, 4, "PMM-SADM-DGA-SCL-SAC - Central de Análise", objeto="Esquecida",
        origem="PMM-SMS - Secretaria de Saúde")
    # Dormente há 120 dias, dentro da janela 90-180: esta é quem alimenta
    # "esquecidas" de verdade. Relativo a agora, não uma data fixa, para o
    # teste não vencer sozinho com a passagem do tempo (mesmo raciocínio do
    # `entrou` relativo em test_detalhe_colore_a_passagem_pela_mediana_da_etapa).
    con.execute(
        "UPDATE pa SET ultima_movimentacao=? WHERE id_emissao=4",
        ((datetime.now() - timedelta(days=120)).strftime("%Y-%m-%d %H:%M:%S"),))
    con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
                " VALUES ('H1',0,'Publicação','entrou','2026-06-01 10:00:00','X','Y')")
    con.commit()
    con.close()
    return _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))


def test_coleta_informa_o_espelho(cliente):
    r = cliente.get("/api/coleta")
    assert r.status_code == 200
    assert r.json()["pronto"] is True
    assert r.json()["cadeias"] == 4


def test_lista_devolve_resumo_com_as_quatro_contagens(cliente):
    # Duas cadeias ativas (PA1, PA2), uma dormente dentro da janela de 90-180
    # dias (PA4, "esquecidas") e uma dormente há mais de 180 (PA3, "a_conferir")
    # — as duas faixas que a Tarefa 3 separou.
    d = cliente.get("/api/contratacoes").json()
    assert d["resumo"]["em_andamento"] == 2
    assert d["resumo"]["esquecidas"] == 1
    assert d["resumo"]["a_conferir"] == 1
    assert {l["secretaria"] for l in d["linhas"]} == {
        "Secretaria Municipal de Saúde", "Secretaria de Educação"}


def test_lista_esquecidas_devolve_universo_diferente(cliente):
    d = cliente.get("/api/contratacoes", params={"lista": "esquecidas"}).json()
    assert [l["objeto"] for l in d["linhas"]] == ["Esquecida"]


def test_lista_a_conferir_devolve_universo_diferente(cliente):
    # A dormente há mais de 180 dias (PA3) não aparece em "esquecidas"
    # (fixada acima): ela vive só na fila de faxina.
    d = cliente.get("/api/contratacoes", params={"lista": "a_conferir"}).json()
    assert [l["objeto"] for l in d["linhas"]] == ["Antiga"]


def test_lista_a_conferir_devolve_so_a_faxina(cliente):
    r = cliente.get("/api/contratacoes?lista=a_conferir")
    assert r.status_code == 200
    assert "a_conferir" in r.json()["resumo"]


def test_filtro_de_ano_reduz_as_linhas_sem_mexer_no_resumo(cliente):
    todas = cliente.get("/api/contratacoes").json()
    de_2026 = cliente.get("/api/contratacoes?ano=2026").json()
    assert len(de_2026["linhas"]) <= len(todas["linhas"])
    assert all(l["ano"] == 2026 for l in de_2026["linhas"])
    # O resumo conta o universo, não o filtrado: é o que mantém o cabeçalho
    # honesto enquanto a pessoa estreita a busca.
    assert de_2026["resumo"] == todas["resumo"]


def test_ano_invalido_nao_derruba_a_rota(cliente):
    r = cliente.get("/api/contratacoes?ano=abacaxi")
    assert r.status_code == 200
    assert r.json()["linhas"] == []


def test_lista_rejeita_valor_invalido_em_vez_de_cair_no_padrao(cliente):
    # Era `str`: "?lista=esquecidass" (erro de digitação) devolvia a lista
    # operacional em silêncio, sem indicar que o parâmetro não bateu com nada.
    r = cliente.get("/api/contratacoes", params={"lista": "esquecidass"})
    assert r.status_code == 422


def test_linha_traz_excesso_no_lugar_da_razao(cliente):
    l = cliente.get("/api/contratacoes").json()["linhas"][0]
    assert "excesso" in l
    assert "razao" not in l


def test_lista_filtra_por_secretaria(cliente):
    d = cliente.get("/api/contratacoes",
                    params={"secretaria": "Secretaria de Educação"}).json()
    assert [l["objeto"] for l in d["linhas"]] == ["Asfalto"]


def test_lista_filtra_por_busca_sem_acento(cliente):
    d = cliente.get("/api/contratacoes?q=MERENDA").json()
    assert len(d["linhas"]) == 1


def test_detalhe_traz_a_cadeia_com_as_passagens(cliente):
    d = cliente.get("/api/contratacoes/1").json()
    assert d["linha"]["id"] == 1
    assert len(d["membros"]) == 1
    p = d["membros"][0]["passagens"][0]
    assert p["etapa"] == "Publicação"
    assert p["inicio"] == "2026-06-01 10:00:00"
    assert p["fim"] is None            # etapa atual: ainda está nela
    assert p["dias"] > 0


def test_detalhe_colore_a_passagem_pela_mediana_da_etapa(tmp_path):
    # A rota tem que entregar as medianas do espelho a consulta.passagens.
    # Sem elas, normal/excesso/faixa voltam nulos e a tela não colore nada —
    # e nenhum outro teste percebe, porque o banco de teste comum não tem
    # passagem fechada suficiente (min_amostras=4) para haver mediana.
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central")
    # `entrou` relativo a agora, não uma data fixa: a passagem está aberta, e
    # `excesso` = dias desde `entrou` até agora - normal cresce com o relógio.
    # Com uma data fixa (era "2026-06-01") o excesso passava a crescer sem
    # teto e cruzava a fronteira age-2/age-3 (120 dias) em 2026-09-30 — o
    # teste "nunca" expirava só porque ninguém tinha calculado até quando.
    # 60 dias atrás mantém o excesso em ~59 (banda age-2) para sempre.
    entrou = (datetime.now() - timedelta(days=60)).strftime("%Y-%m-%d %H:%M:%S")
    con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
                " VALUES ('H1',0,'Publicação','entrou',?,'X','Y')", (entrou,))
    for i in range(10, 14):  # quatro passagens fechadas de 1 dia -> mediana 1.0
        _pa(con, i, "PMM-SADM-DGA-SCL-SAC - Central")
        con.executemany(
            "INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
            " VALUES (?,?,'Publicação',?,?,'X','Y')",
            [(f"H{i}", 0, "entrou", "2026-05-01 10:00:00"),
             (f"H{i}", 1, "saiu", "2026-05-02 10:00:00")])
    con.commit()
    con.close()
    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))

    p = c.get("/api/contratacoes/1").json()["membros"][0]["passagens"][0]
    assert p["normal"] == 1.0
    assert p["excesso"] == p["dias"] - p["normal"]      # excesso = dias - normal
    assert p["faixa"] == "age-2"        # ~59 dias de excesso: banda 45-120


def test_detalhe_diz_quem_gerou_cada_pa(tmp_path):
    # A tela desenha a hierarquia com este campo. O PA 3 nasceu do PA 1.
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central", elo="instrucao")
    _pa(con, 3, "PMM-SADM-DGA-SCL-SAC - Central", elo="licitacao", base=1)
    con.commit()
    con.close()
    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))

    d = c.get("/api/contratacoes/3").json()
    por_id = {m["id_emissao"]: m for m in d["membros"]}
    assert por_id[1]["id_emissao_base"] is None
    assert por_id[3]["id_emissao_base"] == 1


def test_detalhe_de_pa_sem_etapa_devolve_lista_vazia(cliente):
    d = cliente.get("/api/contratacoes/2").json()
    assert d["membros"][0]["passagens"] == []


def test_detalhe_de_pa_inexistente_devolve_404(cliente):
    assert cliente.get("/api/contratacoes/99999").status_code == 404


def test_detalhe_de_contratacao_dormente_continua_acessivel(tmp_path):
    """Regressão do Critical 1 da revisão final: o detalhe buscava só nas
    cadeias ativas do ciclo (`consulta.ativas_do_ciclo`), então uma
    contratação parada há mais de 90 dias (dormente) devolvia 404 e levava o
    histórico de anotações junto, inalcançável. A anotação tem que sobreviver
    à contratação saindo do recorte; e a escrita passou a aceitar toda
    contratação do ciclo desde 2026-08-04."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.execute("UPDATE pa SET ultima_movimentacao='2020-01-01 10:00:00'"
                " WHERE id_emissao=1")
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.get("/api/contratacoes/1")
    assert r.status_code == 200
    assert r.json()["ativa_no_ciclo"] is False

    r2 = c.post("/api/contratacoes/1/anotacoes",
               json={"tipo": "observacao", "texto": "x"})
    assert r2.status_code == 201


def test_detalhe_de_contrato_em_execucao_continua_acessivel(tmp_path):
    """Mesmo Critical 1, outro gatilho: o contrato que chegou em Execução (o
    caminho feliz, a compra que deu certo) sai do funil de compra
    (`ciclo_compra=False`) mesmo com movimentação recente, e também sumia."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise",
        objeto="Contrato de merenda")
    con.execute(
        "UPDATE pa SET elo='contrato', assunto_nome='Gestão de Contratos e Atas',"
        " etapa_atual='Execução' WHERE id_emissao=1")
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.get("/api/contratacoes/1")
    assert r.status_code == 200
    assert r.json()["ativa_no_ciclo"] is False


def test_detalhe_de_ativa_sem_etapa_nao_diz_que_saiu_do_acompanhamento(tmp_path):
    """Regressão: `ativa_no_ciclo` era `alvo in consulta.ativas_do_ciclo(todas)`,
    que também exige etapa registrada (Tarefa 2). Uma cadeia ativa (mexeu nos
    últimos 90 dias) sem etapa registrada caía em `ativa_no_ciclo=False`, e a
    tela dizia "parada há muito tempo, ou já em Execução" — as duas causas
    falsas para quem só está sem etapa. O campo tem que refletir só o que a
    tela realmente afirma: estado e ciclo de compra."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise", etapa=None)
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.get("/api/contratacoes/1")
    assert r.status_code == 200
    assert r.json()["ativa_no_ciclo"] is True


def test_espelho_ausente_nao_derruba_a_api(tmp_path):
    c = _cliente_logado(str(tmp_path / "nao_existe.db"), str(tmp_path / "acompanhamento.db"))
    assert c.get("/api/coleta").json()["pronto"] is False
    assert c.get("/api/contratacoes").json()["linhas"] == []


def test_registra_anotacao_numa_esquecida(cliente):
    # A aba "Esquecidas" existe para decidir se revive ou encerra, e a decisão
    # precisa poder ser registrada. Antes devolvia 404 dizendo "não encontrada
    # no período coletado" sobre uma contratação que está na tela.
    r = cliente.post("/api/contratacoes/3/anotacoes",
                     json={"tipo": "observacao", "texto": "decidido encerrar"})
    assert r.status_code == 201
    assert r.json()["texto"] == "decidido encerrar"


def test_anotacao_na_esquecida_aparece_no_detalhe_dela(cliente):
    cliente.post("/api/contratacoes/3/anotacoes",
                 json={"tipo": "cobranca", "texto": "cobrado o setor"})
    d = cliente.get("/api/contratacoes/3").json()
    assert [a["texto"] for a in d["anotacoes"]] == ["cobrado o setor"]


def test_registra_anotacao_em_ativa_sem_etapa(tmp_path):
    """Regressão: a cadeia ativa sem etapa registrada aceitava anotação até
    2026-08-04, e parou de aceitar quando `ativas_do_ciclo` ganhou o corte de
    etapa — a mesma função servia leitura e escrita."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise", etapa=None)
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.post("/api/contratacoes/1/anotacoes",
               json={"tipo": "observacao", "texto": "sem etapa, mas viva"})
    assert r.status_code == 201


def test_registro_em_contrato_fora_do_ciclo_devolve_409_e_nao_404(tmp_path):
    """404 diria "não encontrada", e ela existe: está na tela, alcançável pelo
    detalhe. O motivo real é outro, e a tela mostra esse texto ao usuário."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.execute(
        "UPDATE pa SET elo='contrato', assunto_nome='Gestão de Contratos e Atas',"
        " etapa_atual='Execução' WHERE id_emissao=1")
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.post("/api/contratacoes/1/anotacoes",
               json={"tipo": "observacao", "texto": "x"})
    assert r.status_code == 409
    assert "ciclo de compra" in r.json()["detail"]


def test_registro_em_contratacao_encerrada_devolve_409(tmp_path):
    """Cadeia com todos os PAs finalizados não tem ponta viva: não há
    acompanhamento a registrar, que é o que a restrição sempre quis proteger."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.execute("UPDATE pa SET situacao='Finalizado' WHERE id_emissao=1")
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.post("/api/contratacoes/1/anotacoes",
               json={"tipo": "observacao", "texto": "x"})
    assert r.status_code == 409


def test_registro_em_id_inexistente_continua_404(cliente):
    r = cliente.post("/api/contratacoes/99999/anotacoes",
                     json={"tipo": "observacao", "texto": "x"})
    assert r.status_code == 404


# `aceita_registro` no detalhe é o que decide, na tela, se o formulário de
# acompanhamento aparece e qual aviso é mostrado. Tem que ser o mesmo veredito
# que o POST dá: a tela oferecer uma ação que o servidor recusa foi exatamente
# o defeito desta rodada, e um segundo predicado no cliente o traria de volta.
def test_detalhe_de_esquecida_aceita_registro(cliente):
    d = cliente.get("/api/contratacoes/3").json()
    assert d["ativa_no_ciclo"] is False      # é dormente
    assert d["aceita_registro"] is True      # mas ainda no ciclo: dá para registrar


def test_detalhe_de_ativa_sem_etapa_aceita_registro(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise", etapa=None)
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    assert c.get("/api/contratacoes/1").json()["aceita_registro"] is True


def test_detalhe_de_contrato_em_execucao_nao_aceita_registro(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.execute(
        "UPDATE pa SET elo='contrato', assunto_nome='Gestão de Contratos e Atas',"
        " etapa_atual='Execução' WHERE id_emissao=1")
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    assert c.get("/api/contratacoes/1").json()["aceita_registro"] is False


# O caso da cadeia encerrada: hoje `GET /api/contratacoes/<id>` nela estoura
# 500 antes de chegar em `aceita_registro`, porque `consulta.para_linha`
# desreferencia a ponta e a encerrada não tem nenhuma (DIVIDA.md, "Detalhe de
# contratação encerrada estoura 500"). Defeito anterior a esta rodada,
# deliberadamente não corrigido aqui — corrigir exige decidir o que a tela
# mostra sem ponta viva, e `para_linha` é compartilhada pelas duas listas.
#
# `strict=True` faz a suíte falhar no dia em que alguém corrigir `para_linha`
# sem atualizar este teste: é o gatilho para apagar a entrada do DIVIDA.md.
def test_detalhe_de_contratacao_encerrada_nao_aceita_registro(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.execute("UPDATE pa SET situacao='Finalizado' WHERE id_emissao=1")
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.get("/api/contratacoes/1")
    assert r.status_code == 200
    assert r.json()["aceita_registro"] is False


def test_leitura_sem_sessao_devolve_401(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.commit()
    con.close()
    c = TestClient(criar_app(caminho_espelho=caminho,
                             caminho_acompanhamento=str(tmp_path / "acompanhamento.db")))
    assert c.get("/api/coleta").status_code == 401
    assert c.get("/api/contratacoes").status_code == 401
    assert c.get("/api/contratacoes/1").status_code == 401


def test_compras_exige_login(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho); con.executescript(DDL_TESTE); con.close()
    aco = str(tmp_path / "a.db")
    c2 = sqlite3.connect(aco); c2.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(c2); c2.close()
    c = TestClient(criar_app(caminho_espelho=caminho, caminho_acompanhamento=aco,
                             chave_sessao="teste"))
    assert c.get("/api/compras").status_code == 401


def test_compras_devolve_linhas_com_situacao_e_conferir(cliente):
    d = cliente.get("/api/compras").json()
    assert {l["situacao"] for l in d["linhas"]} == {"andamento"}
    assert {l["objeto"] for l in d["linhas"]} >= {"Merenda escolar", "Asfalto"}
    assert all(l["aberta_em"] for l in d["linhas"])
    assert d["conferir"] == 1                      # a "Antiga", parada desde 2024


def test_compras_marca_cobrado_e_parado(cliente):
    cliente.post("/api/contratacoes/1/anotacoes",
                 json={"tipo": "cobranca", "texto": "liguei",
                       "quando": str(datetime.now().date())})
    l = next(x for x in cliente.get("/api/compras").json()["linhas"] if x["id"] == 1)
    assert l["cobrado_ha"] == 0


def test_detalhe_de_compra_encerrada_nao_estoura(tmp_path):
    # Era 500 (DIVIDA.md): `para_linha` desreferenciava a ponta, e cadeia com
    # todos os PAs finalizados não tem ponta. A tela nova linka para elas.
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.execute("UPDATE pa SET situacao='Finalizado'")
    con.commit(); con.close()
    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.get("/api/contratacoes/1")
    assert r.status_code == 200
    assert r.json()["linha"]["situacao"] == "encerrada"
    assert r.json()["com_quem"] is None


def test_detalhe_traz_com_quem_esta(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-ADV-ADM - Procuradoria")
    con.execute("UPDATE pa SET setor_atual='PMM-SADM-DGA-SCL-DC - Divisão de Contratos',"
                " usuario_atual='Amanda', ultima_tramitacao='2026-06-19 18:19:49',"
                " despacho_texto='Segue para confecção do contrato.',"
                " despacho_autor='Luiz', despacho_em='2026-06-19 18:19:49', despacho_privado=0")
    con.commit(); con.close()
    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    q = c.get("/api/contratacoes/1").json()["com_quem"]
    assert q["setor"] == "Divisão de Contratos" and q["pessoa"] == "Amanda"
    assert q["desde"] == "2026-06-19 18:19:49"
    assert q["despacho_texto"] == "Segue para confecção do contrato."
    assert q["despacho_privado"] is False
    # O cabeçalho de cada PA no detalhe também diz onde ele está agora.
    m = c.get("/api/contratacoes/1").json()["membros"][0]
    assert m["setor"] == "PMM-SADM-DGA-SCL-DC - Divisão de Contratos"


def test_respostas_grandes_saem_comprimidas(cliente):
    # /api/compras manda todas as compras de uma vez (~500 KB na base real de
    # 2026-10-15): sem gzip, cada abertura da tela baixaria isso inteiro.
    r = cliente.get("/api/compras", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip"

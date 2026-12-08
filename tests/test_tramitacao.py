# -*- coding: utf-8 -*-
"""Extração da última tramitação real a partir das movimentações do 1Doc."""
import importlib
import sqlite3

col = importlib.import_module("1doc_cadeia_licitacao")


def mov(data_hora, destino=None, evento=None, arquivamento=None):
    return {"data_hora_gmt": data_hora, "destino_setor": destino,
            "evento": evento, "arquivamento": arquivamento}


def test_ultima_tramitacao_ignora_arquivamento_de_caixa():
    # Caso real do PA 4163/2024: última tramitação em 2024, e um arquivamento
    # de 2026 que fazia o painel lê-lo como "mexeu há 33 dias".
    movs = [
        mov("2024-08-22 10:00:00", destino="PMM-SADM-DGA-SCL-SC - Setor de Compras"),
        mov("2024-12-20 16:28:56", evento="Arquivado", arquivamento="1"),
        mov("2026-07-14 14:36:09", evento="Arquivado", arquivamento="1"),
    ]
    assert col.ultima_tramitacao(movs) == "2024-08-22 10:00:00"


def test_ultima_tramitacao_pega_a_mais_recente():
    movs = [
        mov("2026-08-12 09:00:00", destino="Secretaria de Assistência Social"),
        mov("2026-08-14 11:00:00", destino="CREAS (Coordenação)"),
    ]
    assert col.ultima_tramitacao(movs) == "2026-08-14 11:00:00"


def test_ultima_tramitacao_sem_tramitacao_nenhuma():
    # PA 13340/2026: criado e arquivado pela origem no mesmo minuto.
    movs = [mov("2026-08-10 15:01:36", evento="Arquivado", arquivamento="1")]
    assert col.ultima_tramitacao(movs) is None


def test_ultima_tramitacao_lista_vazia():
    assert col.ultima_tramitacao([]) is None


def test_ultima_tramitacao_cai_para_data_e_hora_sem_gmt():
    # O 1Doc já entregou evento sem `data_hora_gmt`; não pode devolver None
    # nem quebrar quando os campos soltos existem.
    movs = [{"data": "2026-05-04", "hora": "08:30:00",
             "destino_setor": "Setor de Compras", "data_hora_gmt": None}]
    assert col.ultima_tramitacao(movs) == "2026-05-04 08:30:00"


def test_gravar_pa_nao_grava_quando_despachos_falhou():
    # Um 500 no /despachos não é "PA sem movimentação": gravar mesmo assim
    # apagaria a trilha de etapas e carimbaria ultima_tramitacao com a data
    # de criação, trocando o estado vivo/dormente da cadeia por causa de um
    # erro transitório (ver Finding 3 da revisão de 2026-08-17).
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(col.DDL)
    det = {"data": [{"hash": "abc123", "id_emissao": 1, "num": 1, "ano": 2026,
                      "id_assunto": 44068, "assunto": "Requisição de Compra",
                      "data": "2026-01-01"}]}
    despachos = {"_erro": 500, "_body": "erro"}
    assert col.gravar_pa(con, det, despachos) is None
    assert con.execute("SELECT COUNT(*) FROM pa").fetchone()[0] == 0


def tram(data_hora, destino, sigla="PMM-SADM-DGA-SCL-DC", usuario="Amanda Wosniak",
         conteudo="<p>Segue para confec&ccedil;&atilde;o do contrato.</p>",
         autor="Luiz Ceccon", privado="0"):
    return {"data_hora_gmt": data_hora, "destino_setor": destino,
            "v_destino_id_setor": ({"id_setor": "25", "setor": destino, "sigla": sigla}
                                   if sigla else None),
            "destino_usuario": usuario, "conteudo": conteudo,
            "origem_usuario": autor, "privado": privado}


def test_onde_esta_usa_a_ultima_tramitacao_e_ignora_arquivamento():
    # PA 9310/2026: destino original na Procuradoria, tramitado para a
    # Divisão de Contratos em 19/06 — e depois só arquivamento de caixa.
    movs = [tram("2026-06-01 10:00:00", "Procuradoria de Licitações", sigla="PMM-ADV-ADM"),
            tram("2026-06-19 18:19:49", "Divisão de Contratos"),
            mov("2026-07-01 09:00:00", evento="Arquivado", arquivamento="1")]
    o = col.onde_esta(movs, "PMM-ADV-ADM - Procuradoria de Licitações")
    assert o["setor_atual"] == "PMM-SADM-DGA-SCL-DC - Divisão de Contratos"
    assert o["usuario_atual"] == "Amanda Wosniak"
    assert o["despacho_texto"] == "Segue para confecção do contrato."
    assert o["despacho_autor"] == "Luiz Ceccon"
    assert o["despacho_em"] == "2026-06-19 18:19:49"
    assert o["despacho_privado"] == 0


def test_onde_esta_sem_tramitacao_fica_no_destino_original():
    o = col.onde_esta([mov("2026-08-10 15:01:36", evento="Arquivado", arquivamento="1")],
                      "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    assert o["setor_atual"] == "PMM-SADM-DGA-SCL-SAC - Central de Análise"
    assert o["usuario_atual"] is None and o["despacho_texto"] is None


def test_onde_esta_sem_sigla():
    o = col.onde_esta([tram("2026-06-19 10:00:00", "Setor X", sigla=None)], None)
    assert o["setor_atual"] == "Setor X"


def test_onde_esta_despacho_privado_nao_guarda_texto():
    o = col.onde_esta([tram("2026-06-19 10:00:00", "Setor X", privado="1")], None)
    assert o["despacho_texto"] is None
    assert o["despacho_privado"] == 1
    assert o["despacho_autor"] == "Luiz Ceccon"


def test_onde_esta_corta_texto_longo_e_colapsa_espacos():
    o = col.onde_esta([tram("2026-06-19 10:00:00", "S",
                            conteudo="<p>a   b</p>\n<div>" + "x" * 900 + "</div>")], None)
    assert o["despacho_texto"].startswith("a b x")
    assert len(o["despacho_texto"]) == 600


def test_gravar_pa_grava_setor_atual():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(col.DDL)
    det = {"data": [{"hash": "HX", "id_emissao": "7", "num": "9310", "ano": "2026",
                     "id_assunto": "44068", "data": "2026-05-01",
                     "destino_setor": "PMM-ADV-ADM - Procuradoria",
                     "situacao_atual_str": "Recebido"}]}
    dsp = {"data": [{"movimentacoes": [tram("2026-06-19 18:19:49", "Divisão de Contratos")]}]}
    assert col.gravar_pa(con, det, dsp) == "HX"
    r = con.execute("SELECT setor_atual, usuario_atual, despacho_texto FROM pa").fetchone()
    assert r["setor_atual"] == "PMM-SADM-DGA-SCL-DC - Divisão de Contratos"
    assert r["usuario_atual"] == "Amanda Wosniak"
    assert r["despacho_texto"] == "Segue para confecção do contrato."


def test_conectar_acrescenta_as_colunas_novas_em_banco_antigo(tmp_path, monkeypatch):
    caminho = tmp_path / "velho.db"
    v = sqlite3.connect(caminho)
    # O schema de antes de 2026-08-17: sem nenhuma das colunas tardias.
    v.execute("CREATE TABLE pa (hash TEXT PRIMARY KEY, id_emissao INTEGER UNIQUE,"
              " id_emissao_base INTEGER, num INTEGER, ano INTEGER, id_assunto INTEGER,"
              " assunto_nome TEXT, elo TEXT, objeto TEXT, data TEXT, origem_setor TEXT,"
              " destino_setor TEXT, situacao TEXT, total_despachos INTEGER,"
              " etapa_atual TEXT, ultima_movimentacao TEXT, coletado_em TEXT)")
    v.commit(); v.close()
    monkeypatch.setattr(col, "DB_PATH", str(caminho))
    con = col.conectar()
    colunas = {r[1] for r in con.execute("PRAGMA table_info(pa)")}
    assert {"ultima_tramitacao", "setor_atual", "usuario_atual", "despacho_texto",
            "despacho_autor", "despacho_em", "despacho_privado"} <= colunas


def test_onde_esta_nao_repete_sigla_que_ja_esta_no_nome():
    # Caso real (PA 17276/2026): sigla "CIMU", nome "CIMU - Consorcio ...".
    o = col.onde_esta([tram("2026-10-14 10:00:00", "CIMU - Consorcio Intermunicipal",
                            sigla="CIMU")], None)
    assert o["setor_atual"] == "CIMU - Consorcio Intermunicipal"


def test_onde_esta_trata_valor_desconhecido_de_privado_como_sigiloso():
    # Na API real só vimos "0" e None; o valor que marca sigilo nunca
    # apareceu numa amostra. Falha fechada: o que não é explicitamente
    # público não tem o texto gravado.
    for valor in ("1", 1, True, "S", "sim", "2"):
        o = col.onde_esta([tram("2026-06-19 10:00:00", "S", privado=valor)], None)
        assert o["despacho_texto"] is None and o["despacho_privado"] == 1, valor
    for valor in ("0", 0, None, ""):
        o = col.onde_esta([tram("2026-06-19 10:00:00", "S", privado=valor)], None)
        assert o["despacho_texto"] is not None and o["despacho_privado"] == 0, valor

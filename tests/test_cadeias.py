import os
import sqlite3
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cadeias

HOJE = datetime(2026, 7, 28, 12, 0, 0)

DDL_TESTE = """
CREATE TABLE pa (
    hash TEXT PRIMARY KEY, id_emissao INTEGER UNIQUE, id_emissao_base INTEGER,
    num INTEGER, ano INTEGER, id_assunto INTEGER, assunto_nome TEXT, elo TEXT,
    objeto TEXT, data TEXT, origem_setor TEXT, destino_setor TEXT,
    situacao TEXT, total_despachos INTEGER, etapa_atual TEXT,
    ultima_movimentacao TEXT, ultima_tramitacao TEXT,
    setor_atual TEXT, usuario_atual TEXT, despacho_texto TEXT,
    despacho_autor TEXT, despacho_em TEXT, despacho_privado INTEGER,
    coletado_em TEXT
);
CREATE TABLE etapa (
    hash TEXT, seq INTEGER, etapa TEXT, tipo TEXT,
    data_hora TEXT, setor TEXT, usuario TEXT, PRIMARY KEY (hash, seq)
);
"""


def banco(pas=(), etapas=()):
    """Banco em memória com o mesmo schema de cadeias.db."""
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(DDL_TESTE)
    for p in pas:
        campos = {
            "hash": p["hash"], "id_emissao": p["id_emissao"],
            "id_emissao_base": p.get("id_emissao_base"),
            "num": p.get("num", 0), "ano": p.get("ano", 2026),
            "id_assunto": p.get("id_assunto", 44068),
            "assunto_nome": p.get("assunto_nome", "Requisição de Compra"),
            "elo": p.get("elo", "instrucao"), "objeto": p.get("objeto", "obj"),
            "data": p.get("data", "2026-01-01"),
            "origem_setor": p.get("origem_setor", "SEC - Secretaria"),
            "destino_setor": p.get("destino_setor", "SET - Setor"),
            "situacao": p.get("situacao", "Recebido"),
            "total_despachos": 0, "etapa_atual": p.get("etapa_atual"),
            "ultima_movimentacao": p.get("ultima_movimentacao", "2026-07-01 10:00:00"),
            "ultima_tramitacao": p.get("ultima_tramitacao"),
            "coletado_em": "2026-07-28 00:00:00",
        }
        con.execute(
            "INSERT INTO pa ({}) VALUES ({})".format(
                ",".join(campos), ",".join("?" * len(campos))),
            list(campos.values()))
    for i, et in enumerate(etapas):
        con.execute(
            "INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
            " VALUES (?,?,?,?,?,?,?)",
            (et["hash"], et.get("seq", i), et["etapa"], et["tipo"],
             et["data_hora"], et.get("setor", ""), et.get("usuario", "")))
    con.commit()
    return con


def test_monta_cadeia_de_tres_pas_na_ordem():
    con = banco([
        {"hash": "A", "id_emissao": 100, "elo": "instrucao"},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100, "elo": "licitacao"},
        {"hash": "C", "id_emissao": 300, "id_emissao_base": 200, "elo": "contrato"},
    ])
    resultado = cadeias.montar_cadeias(con)
    assert len(resultado) == 1
    assert [p["hash"] for p in resultado[0]] == ["A", "B", "C"]


def test_pa_orfao_vira_raiz_da_propria_cadeia():
    # o pai 999 não está no banco (anterior à janela coletada)
    con = banco([{"hash": "B", "id_emissao": 200, "id_emissao_base": 999}])
    resultado = cadeias.montar_cadeias(con)
    assert len(resultado) == 1
    assert resultado[0][0]["hash"] == "B"


def test_grafo_com_ciclo_termina_e_nao_duplica_pa():
    con = banco([
        {"hash": "A", "id_emissao": 100, "id_emissao_base": 200},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100},
    ])
    resultado = cadeias.montar_cadeias(con)
    hashes = [p["hash"] for c in resultado for p in c]
    assert sorted(hashes) == ["A", "B"]      # cada PA aparece exatamente uma vez


def test_nenhum_pa_se_perde_na_montagem():
    con = banco([
        {"hash": "A", "id_emissao": 100},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100},
        {"hash": "C", "id_emissao": 300, "id_emissao_base": 999},   # órfão
        {"hash": "D", "id_emissao": 400, "id_emissao_base": 500},   # ciclo
        {"hash": "E", "id_emissao": 500, "id_emissao_base": 400},
    ])
    resultado = cadeias.montar_cadeias(con)
    hashes = [p["hash"] for c in resultado for p in c]
    assert sorted(hashes) == ["A", "B", "C", "D", "E"]


def test_ponta_e_o_pa_mais_avancado_ainda_aberto():
    membros = [
        {"hash": "A", "elo": "instrucao", "situacao": "Recebido",
         "ultima_movimentacao": "2026-01-01 10:00:00"},
        {"hash": "B", "elo": "licitacao", "situacao": "Recebido",
         "ultima_movimentacao": "2026-07-01 10:00:00"},
    ]
    assert cadeias.escolher_ponta(membros)["hash"] == "B"


def test_ponta_ignora_pa_finalizado_e_pega_o_irmao_aberto():
    membros = [
        {"hash": "A", "elo": "instrucao", "situacao": "Recebido",
         "ultima_movimentacao": "2026-07-20 10:00:00"},
        {"hash": "B", "elo": "licitacao", "situacao": "Finalizado",
         "ultima_movimentacao": "2026-07-01 10:00:00"},
    ]
    assert cadeias.escolher_ponta(membros)["hash"] == "A"


def test_empate_no_mesmo_elo_resolve_pela_movimentacao_mais_recente():
    membros = [
        {"hash": "A", "elo": "contrato", "situacao": "Recebido",
         "ultima_movimentacao": "2026-03-01 10:00:00"},
        {"hash": "B", "elo": "contrato", "situacao": "Recebido",
         "ultima_movimentacao": "2026-07-10 10:00:00"},
    ]
    assert cadeias.escolher_ponta(membros)["hash"] == "B"


def test_cadeia_toda_finalizada_nao_tem_ponta():
    membros = [{"hash": "A", "elo": "instrucao", "situacao": "Finalizado",
                "ultima_movimentacao": "2026-01-01 10:00:00"}]
    assert cadeias.escolher_ponta(membros) is None


def test_ciclo_de_compra_aceita_instrucao_e_licitacao():
    assert cadeias.no_ciclo_de_compra(
        {"elo": "instrucao", "assunto_nome": "Requisição de Compra", "etapa_atual": "Revisão/Correção"})
    assert cadeias.no_ciclo_de_compra(
        {"elo": "licitacao", "assunto_nome": "Pregão Eletrônico", "etapa_atual": "Publicação"})


def test_ciclo_de_compra_aceita_contrato_em_confeccao_mas_nao_em_execucao():
    em_confeccao = {"elo": "contrato", "assunto_nome": "Gestão de Contratos e Atas",
                    "etapa_atual": "Formalização e Assinaturas"}
    vigente = {"elo": "contrato", "assunto_nome": "Gestão de Contratos e Atas",
               "etapa_atual": "Execução"}
    assert cadeias.no_ciclo_de_compra(em_confeccao)
    assert not cadeias.no_ciclo_de_compra(vigente)


def test_ciclo_de_compra_recusa_aditivo_e_execucao():
    assert not cadeias.no_ciclo_de_compra(
        {"elo": "contrato", "assunto_nome": "Aditivo de Contrato", "etapa_atual": "Publicação"})
    assert not cadeias.no_ciclo_de_compra(
        {"elo": "execucao", "assunto_nome": "Autorização de Fornecimento", "etapa_atual": "Assinaturas"})


def test_dias_desde_aceita_data_com_e_sem_hora():
    assert cadeias.dias_desde("2026-07-18 12:00:00", HOJE) == 10
    assert cadeias.dias_desde("2026-07-18", HOJE) == 10
    assert cadeias.dias_desde(None, HOJE) is None
    assert cadeias.dias_desde("lixo", HOJE) is None


def test_quando_le_os_dois_formatos_e_devolve_none_no_ilegivel():
    assert cadeias.quando("2026-07-26 10:00:00").hour == 10
    assert cadeias.quando("2026-07-26").day == 26
    assert cadeias.quando("26/07/2026") is None
    assert cadeias.quando(None) is None


def test_carregar_marca_ativa_e_dormente_na_fronteira_da_janela():
    con = banco([
        {"hash": "A", "id_emissao": 1, "elo": "instrucao",
         "ultima_movimentacao": "2026-04-29 12:00:00"},   # 90 dias
        {"hash": "B", "id_emissao": 2, "elo": "instrucao",
         "ultima_movimentacao": "2026-04-28 12:00:00"},   # 91 dias
    ])
    por_hash = {c["ponta"]["hash"]: c for c in cadeias.carregar(con, hoje=HOJE)}
    assert por_hash["A"]["estado"] == "ativa"
    assert por_hash["B"]["estado"] == "dormente"


def test_estado_usa_tramitacao_e_nao_arquivamento():
    # PA 4163/2024: tramitou pela última vez em 2024, e um arquivamento de
    # 2026-07-14 o mantinha "ativo" no topo da lista operacional.
    con = banco([{"hash": "A", "id_emissao": 1, "num": 4163, "ano": 2024,
                  "elo": "instrucao", "etapa_atual": "Revisão / Correção",
                  "ultima_movimentacao": "2026-07-14 14:36:09",
                  "ultima_tramitacao": "2024-08-22 10:00:00"}])
    # Meio-dia, como o `HOJE` que o arquivo já usa: `dias_desde` conta dias
    # inteiros, e à meia-noite estes dois casos dariam 724 e 6.
    c = cadeias.carregar(con, hoje=datetime(2026, 8, 17, 12, 0, 0))[0]
    assert c["estado"] == "dormente"
    assert c["dias_sem_mover"] == 725


def test_estado_cai_para_movimentacao_quando_a_coluna_esta_vazia():
    # Entre subir o código e rodar a primeira coleta a coluna está nula em
    # todas as linhas: o comportamento tem que ser o de antes, não "tudo
    # dormente de uma vez".
    con = banco([{"hash": "A", "id_emissao": 1, "num": 1, "ano": 2026,
                  "elo": "instrucao", "etapa_atual": "Revisão/Correção",
                  "ultima_movimentacao": "2026-08-10 09:00:00",
                  "ultima_tramitacao": None}])
    # Meio-dia, como o `HOJE` que o arquivo já usa: `dias_desde` conta dias
    # inteiros, e à meia-noite estes dois casos dariam 724 e 6.
    c = cadeias.carregar(con, hoje=datetime(2026, 8, 17, 12, 0, 0))[0]
    assert c["estado"] == "ativa"
    assert c["dias_sem_mover"] == 7


def test_fronteira_de_90_dias_separa_ativa_de_dormente():
    # A janela de 90 dias mora aqui, não em consulta.py: é `janela_ativa` que
    # decide, e é este o único arquivo onde o valor pode ser exercitado de
    # verdade (em consulta o estado já chega pronto pela fixture).
    def com(tramitou_em):
        con = banco([{"hash": "A", "id_emissao": 1, "num": 1, "ano": 2026,
                      "elo": "instrucao", "etapa_atual": "Revisão/Correção",
                      "ultima_tramitacao": tramitou_em}])
        return cadeias.carregar(con, hoje=datetime(2026, 8, 17, 12, 0, 0))[0]

    assert com("2026-05-19 12:00:00")["dias_sem_mover"] == 90
    assert com("2026-05-19 12:00:00")["estado"] == "ativa"
    assert com("2026-05-18 12:00:00")["dias_sem_mover"] == 91
    assert com("2026-05-18 12:00:00")["estado"] == "dormente"


def test_carregar_marca_cadeia_parcial_quando_falta_o_pai():
    con = banco([{"hash": "B", "id_emissao": 200, "id_emissao_base": 999}])
    (c,) = cadeias.carregar(con, hoje=HOJE)
    assert c["parcial"] is True


def test_carregar_nao_marca_parcial_quando_a_raiz_esta_no_banco():
    con = banco([
        {"hash": "A", "id_emissao": 100},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100},
    ])
    (c,) = cadeias.carregar(con, hoje=HOJE)
    assert c["parcial"] is False


def test_ponta_sem_etapa_nao_quebra_e_fica_sem_atraso():
    con = banco([{"hash": "A", "id_emissao": 1, "etapa_atual": None,
                  "ultima_movimentacao": "2026-07-20 12:00:00"}])
    (c,) = cadeias.carregar(con, hoje=HOJE)
    assert c["dias_na_etapa"] is None
    assert c["razao"] is None
    assert c["dias_sem_mover"] == 8


def test_razao_usa_a_mediana_da_etapa_com_piso_de_meio_dia():
    # 6 passagens fechadas de 2h em "Assinatura" -> mediana bem abaixo do piso
    etapas = []
    pas = []
    for i in range(6):
        h = f"F{i}"
        pas.append({"hash": h, "id_emissao": 500 + i, "situacao": "Finalizado",
                    "etapa_atual": "Assinatura"})
        etapas.append({"hash": h, "seq": 0, "etapa": "Assinatura", "tipo": "entrou",
                       "data_hora": "2026-05-01 08:00:00"})
        etapas.append({"hash": h, "seq": 1, "etapa": "Assinatura", "tipo": "saiu",
                       "data_hora": "2026-05-01 10:00:00"})
    pas.append({"hash": "X", "id_emissao": 1, "etapa_atual": "Assinatura",
                "ultima_movimentacao": "2026-07-20 12:00:00"})
    etapas.append({"hash": "X", "seq": 0, "etapa": "Assinatura", "tipo": "entrou",
                   "data_hora": "2026-07-18 12:00:00"})
    con = banco(pas, etapas)
    # As 6 amostras são cadeias próprias e finalizadas, logo sem ponta.
    alvo = [c for c in cadeias.carregar(con, hoje=HOJE)
            if c["ponta"] and c["ponta"]["hash"] == "X"][0]
    assert alvo["dias_na_etapa"] == 10
    assert alvo["razao"] == pytest.approx(20.0)   # 10 dias / piso de 0,5


def test_irmaos_no_elo_conta_os_outros_abertos_no_mesmo_nivel():
    con = banco([
        {"hash": "A", "id_emissao": 100, "elo": "instrucao"},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100, "elo": "contrato",
         "ultima_movimentacao": "2026-07-01 10:00:00"},
        {"hash": "C", "id_emissao": 300, "id_emissao_base": 100, "elo": "contrato",
         "ultima_movimentacao": "2026-07-20 10:00:00"},
    ])
    (c,) = cadeias.carregar(con, hoje=HOJE)
    assert c["ponta"]["hash"] == "C"
    assert c["irmaos_no_elo"] == 1


def _dispensa(etapa_atual, etapas, situacao="Recebido"):
    """Dispensa por valor com a AF dentro do próprio PA (caso do PA 5.508/2026)."""
    return banco(
        [{"hash": "R", "id_emissao": 1, "elo": "instrucao", "situacao": "Finalizado"},
         {"hash": "D", "id_emissao": 2, "id_emissao_base": 1, "elo": "licitacao",
          "assunto_nome": "Dispensa por valor - CD", "etapa_atual": etapa_atual,
          "situacao": situacao}],
        [{"hash": "D", "etapa": e, "tipo": t, "data_hora": dh} for e, t, dh in etapas])


AF_ASSINADA = [("Emissão de Empenho", "entrou", "2026-04-10 10:57:53"),
               ("Emissão de Empenho", "saiu", "2026-04-10 14:56:45"),
               ("Assinatura da AF", "entrou", "2026-04-10 14:56:45"),
               ("Assinatura da AF", "saiu", "2026-04-13 18:03:46"),
               ("Publicação do Aviso de Dispensa", "entrou", "2026-04-13 18:03:46")]


def test_af_assinada_dentro_da_dispensa_tira_do_ciclo_e_data_a_contratacao():
    c, = cadeias.carregar(_dispensa("Publicação do Aviso de Dispensa", AF_ASSINADA), hoje=HOJE)
    assert c["af_assinada_em"] == "2026-04-13"
    assert not c["ciclo_compra"]


def test_af_ainda_em_assinatura_continua_no_ciclo():
    c, = cadeias.carregar(_dispensa("Assinatura da AF", AF_ASSINADA[:3]), hoje=HOJE)
    assert c["af_assinada_em"] is None and c["ciclo_compra"]


def test_segunda_af_pendente_mantem_no_ciclo():
    # Dispensa com mais de um fornecedor: uma AF assinada, a outra entrando
    # agora. Ainda há o que cobrar.
    etapas = AF_ASSINADA[:4] + [("Assinatura da AF", "entrou", "2026-04-20 09:00:00")]
    c, = cadeias.carregar(_dispensa("Assinatura da AF", etapas), hoje=HOJE)
    assert c["ciclo_compra"]


def test_af_assinada_em_dispensa_finalizada_tambem_conta():
    c, = cadeias.carregar(_dispensa("Publicação do Aviso de Dispensa", AF_ASSINADA,
                                    situacao="Finalizado"), hoje=HOJE)
    assert c["ponta"] is None and c["af_assinada_em"] == "2026-04-13"

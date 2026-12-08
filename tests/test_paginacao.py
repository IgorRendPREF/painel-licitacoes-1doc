import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import importlib.util

spec = importlib.util.spec_from_file_location(
    "painel", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "1doc_painel.py"))
painel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(painel)


def cadeia_falsa(hash_, razao, dias, quieto=1, ciclo=True, estado="ativa"):
    return {
        "raiz": {"objeto": f"objeto {hash_}", "origem_setor": "PMM-SEC - Secretaria X"},
        "ponta": {"hash": hash_, "num": 1, "ano": 2026, "elo": "licitacao",
                  "assunto_nome": "Pregão Eletrônico", "etapa_atual": "Publicação"},
        "parcial": False, "estado": estado, "ciclo_compra": ciclo,
        "dias_sem_mover": quieto, "dias_na_etapa": dias, "normal": 2.0,
        "razao": razao, "irmaos_no_elo": 0,
    }


def test_so_entram_cadeias_ativas_do_ciclo_de_compra():
    entrada = [
        cadeia_falsa("A", 10.0, 30),
        cadeia_falsa("B", 10.0, 30, estado="dormente"),
        cadeia_falsa("C", 10.0, 30, ciclo=False),
    ]
    paginas = painel.paginas_contratacao(entrada, 16)
    assert [l["pa"] for p in paginas for l in p] == ["1/2026"]


def test_ordena_por_faixa_e_depois_por_dias():
    entrada = [
        cadeia_falsa("A", 2.0, 500),    # faixa 1,5-3
        cadeia_falsa("B", 10.0, 10),    # faixa 6+
        cadeia_falsa("C", 10.0, 40),    # faixa 6+, mais dias
    ]
    (pagina,) = painel.paginas_contratacao(entrada, 16)
    assert [l["dias"] for l in pagina] == [40, 10, 500]


def test_sem_referencia_vai_para_o_fim():
    sem_ref = cadeia_falsa("S", None, None)
    sem_ref["normal"] = None
    entrada = [sem_ref, cadeia_falsa("A", 2.0, 5)]
    (pagina,) = painel.paginas_contratacao(entrada, 16)
    assert pagina[-1]["razao"] is None


def test_sem_referencia_ordena_pela_movimentacao_mais_recente():
    """Spec: quem não tem faixa vai para o fim, mas ordenado por quem mexeu por último.

    Sem isto as 30 cadeias sem mediana (ponta sem etapa, etapa nova) empilham em
    ordem arbitrária e ocupam duas páginas inteiras sem critério nenhum.
    """
    entrada = []
    for h, quieto in (("velha", 80), ("nova", 3), ("meio", 40)):
        c = cadeia_falsa(h, None, None, quieto=quieto)
        c["normal"] = None
        entrada.append(c)
    (pagina,) = painel.paginas_contratacao(entrada, 16)
    assert [l["quieto"] for l in pagina] == [3, 40, 80]


def test_quebra_em_paginas_do_tamanho_pedido():
    entrada = [cadeia_falsa(str(i), 10.0, 100 - i) for i in range(35)]
    paginas = painel.paginas_contratacao(entrada, 16)
    assert [len(p) for p in paginas] == [16, 16, 3]


def test_lista_vazia_devolve_uma_pagina_vazia():
    assert painel.paginas_contratacao([], 16) == [[]]


def test_resumo_dormentes_conta_so_o_ciclo_de_compra_parado():
    entrada = [
        cadeia_falsa("A", 10.0, 30, quieto=200, estado="dormente"),
        cadeia_falsa("B", 10.0, 30, quieto=400, estado="dormente"),
        cadeia_falsa("C", 10.0, 30, quieto=500, estado="dormente", ciclo=False),
        cadeia_falsa("D", 10.0, 30, quieto=2),
    ]
    r = painel.resumo_dormentes(entrada, limite=5)
    assert r["total"] == 2
    assert [p["quieto"] for p in r["piores"]] == [400, 200]


def test_resumo_dormentes_respeita_o_limite():
    entrada = [cadeia_falsa(str(i), 10.0, 30, quieto=100 + i, estado="dormente")
               for i in range(9)]
    assert len(painel.resumo_dormentes(entrada, limite=5)["piores"]) == 5


def test_resumo_dormentes_sem_nenhuma_dormente():
    r = painel.resumo_dormentes([cadeia_falsa("A", 10.0, 30)], limite=5)
    assert r["total"] == 0
    assert r["piores"] == []


def test_etapas_das_ativas_agrupa_por_elo_e_etapa():
    entrada = [cadeia_falsa("A", 10.0, 30), cadeia_falsa("B", 10.0, 30),
               cadeia_falsa("C", 10.0, 30, estado="dormente")]
    entrada[1]["ponta"] = dict(entrada[1]["ponta"], etapa_atual="Homologação")
    saida = painel.etapas_das_ativas(entrada)
    assert {x["rotulo"]: x["n"] for x in saida} == {
        "Licitação · Publicação": 1, "Licitação · Homologação": 1}


def test_etapas_das_ativas_nomeia_a_ponta_sem_etapa():
    c = cadeia_falsa("A", None, None)
    c["ponta"] = dict(c["ponta"], etapa_atual=None)
    assert painel.etapas_das_ativas([c])[0]["rotulo"].endswith("sem etapa registrada")


def test_resumo_dormentes_prefere_quem_tem_etapa_registrada():
    """Cadeia sem etapa passa no ciclo de compra (None != "Execução") e, sem este
    desempate, o bloco vira uma lista de contratos de 2023 sem trava identificável.
    O contador continua contando todas: quem sumiu da lista não sumiu da conta.
    """
    velha_sem_etapa = cadeia_falsa("A", None, None, quieto=900, estado="dormente")
    velha_sem_etapa["ponta"] = dict(velha_sem_etapa["ponta"], etapa_atual=None)
    com_etapa = cadeia_falsa("B", 10.0, 30, quieto=300, estado="dormente")
    r = painel.resumo_dormentes([velha_sem_etapa, com_etapa], limite=1)
    assert r["total"] == 2
    assert [p["quieto"] for p in r["piores"]] == [300]


def test_resumo_dormentes_cai_para_as_sem_etapa_quando_nao_ha_outra():
    so_sem_etapa = cadeia_falsa("A", None, None, quieto=900, estado="dormente")
    so_sem_etapa["ponta"] = dict(so_sem_etapa["ponta"], etapa_atual=None)
    r = painel.resumo_dormentes([so_sem_etapa], limite=5)
    assert r["total"] == 1
    assert [p["quieto"] for p in r["piores"]] == [900]

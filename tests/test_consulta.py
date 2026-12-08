import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import consulta


def test_secretaria_de_prefixo_geral():
    assert consulta.secretaria_de(
        "PMM-SMS-DS-SS-CC - Contratos - Saúde") == "Secretaria Municipal de Saúde"
    assert consulta.secretaria_de(
        "PMM-SEDUC-C - Compras (Educação)") == "Secretaria de Educação"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC - Divisão de Contratos") == "Secretaria de Administração"


def test_secretaria_de_mesa_hospedada_pela_sadm_usa_o_nome_nao_o_codigo():
    # PMM-SADM-DGA-SCL-DC-CE é, pelo código, uma divisão da SADM — mas a mesa
    # atende só a Educação, então tem que aparecer como Educação, não SADM.
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CE - Compras Educação") == "Secretaria de Educação"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CS - Compras Saúde") == "Secretaria Municipal de Saúde"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CGAB - Compras Gabinete") == "Gabinete do Prefeito"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CMADU - Compras Meio Ambiente e Des. Urbano"
    ) == "Secretaria de Meio Ambiente e Desenvolvimento Urbano"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-COSP - Compras Obras e Serviços Públicos"
    ) == "Secretaria de Obras e Serviços Públicos"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CADM - Compras Administração") == "Secretaria de Administração"


def test_secretaria_de_setor_sem_prefixo_reconhecido_cai_em_outros():
    assert consulta.secretaria_de(
        "CCSS - Comissão de Credenciamento da Secretaria Municipal de Saúde") == "Outros"
    assert consulta.secretaria_de("PA - Parecer Controle Interno") == "Outros"


def test_secretaria_de_espaco_solto_apos_o_prefixo():
    # O dado bruto do 1Doc tem "PMM- SC" (espaço depois do hífen) para
    # Compliance — não pode cair em "Outros" por causa de um espaço a mais.
    assert consulta.secretaria_de(
        "PMM- SC - Secretaria de Compliance") == "Secretaria de Compliance"


def test_secretaria_de_setor_ausente_cai_em_outros():
    assert consulta.secretaria_de(None) == "Outros"
    assert consulta.secretaria_de("") == "Outros"


def test_secretaria_de_prefixo_exige_limite_de_segmento():
    # "PMM-SCI" não é um prefixo real de nada — mas startswith("PMM-SC")
    # bateria nele silenciosamente e devolveria Compliance por engano.
    assert consulta.secretaria_de("PMM-SCI - Setor Inventado") == "Outros"
    # Mesma armadilha em "PMM-PM" (Polícia Militar) vs. um código futuro
    # "PMM-PMA".
    assert consulta.secretaria_de("PMM-PMA - Outro Setor Inventado") == "Outros"


def cadeia(id_emissao=1, destino="PMM-SADM-DGA-SCL-SAC - Central de Análise",
           origem="PMM-SMS - Secretaria de Saúde", objeto="Merenda escolar",
           etapa="Publicação", elo="licitacao", razao=4.0, dias=30, quieto=3,
           estado="ativa", ciclo=True, parcial=False, irmaos=0, normal=7.5):
    ponta = {"id_emissao": id_emissao, "num": id_emissao, "ano": 2026,
             "elo": elo, "etapa_atual": etapa, "destino_setor": destino,
             "assunto_nome": "Pregão Eletrônico", "hash": f"H{id_emissao}"}
    return {"membros": [ponta], "raiz": {"objeto": objeto, "origem_setor": origem},
            "ponta": ponta, "parcial": parcial, "estado": estado,
            "ciclo_compra": ciclo, "dias_sem_mover": quieto, "dias_na_etapa": dias,
            "normal": normal, "razao": razao, "irmaos_no_elo": irmaos}


def test_ativas_do_ciclo_descarta_dormente_e_fora_do_ciclo():
    lista = [cadeia(1), cadeia(2, estado="dormente"), cadeia(3, ciclo=False)]
    assert [c["ponta"]["id_emissao"] for c in consulta.ativas_do_ciclo(lista)] == [1]


def test_ativas_do_ciclo_exige_etapa_registrada_fora_do_funil():
    # Contrato sem etapa entra pela borda de `no_ciclo_de_compra`
    # (None != "Execução" é verdadeiro) e é um quarto da tela sem sinal
    # nenhum de urgência. A lista operacional existe para cobrar, e não há
    # o que cobrar num contrato já assinado sem etapa registrada.
    com = cadeia(1, elo="contrato", etapa="Formalização")
    sem = cadeia(2, elo="contrato", etapa=None)
    assert [c["ponta"]["id_emissao"] for c in consulta.ativas_do_ciclo([com, sem])] == [1]


def test_ativas_do_ciclo_inclui_o_funil_sem_etapa():
    # O oposto do caso acima, e o motivo de o corte não ser só por etapa: em
    # instrução ou licitação, não ter etapa é o próprio gargalo — o PA chegou
    # no setor e ninguém deu início. Caso real: 13340/2026, "Recebido" na
    # Central de Análise desde 10/08/2026, zero despachos, invisível nas duas
    # listas até esta mudança.
    lista = [cadeia(1, elo="instrucao", etapa=None),
             cadeia(2, elo="licitacao", etapa=None),
             cadeia(3, elo="contrato", etapa=None)]   # fora: sem rastreio
    assert [c["ponta"]["id_emissao"] for c in consulta.ativas_do_ciclo(lista)] == [1, 2]


def test_esquecidas_no_funil_pega_dormente_de_instrucao_e_licitacao():
    lista = [cadeia(1, estado="dormente", elo="instrucao"),
             cadeia(2, estado="dormente", elo="licitacao"),
             cadeia(3, estado="dormente", elo="contrato"),   # fora: sem rastreio
             cadeia(4, estado="ativa", elo="instrucao")]     # fora: não está parada
    ids = [c["ponta"]["id_emissao"] for c in consulta.esquecidas_no_funil(lista)]
    assert ids == [1, 2]


def test_esquecidas_inclui_quem_nao_tem_etapa_registrada():
    # Ao contrário da lista operacional: aqui a pergunta é "há quanto tempo
    # ninguém toca nisto", que não depende de etapa.
    lista = [cadeia(1, estado="dormente", elo="instrucao", etapa=None)]
    assert len(consulta.esquecidas_no_funil(lista)) == 1


def test_esquecidas_agora_e_faixa_de_90_a_180():
    lista = [cadeia(1, estado="dormente", elo="instrucao", quieto=120),
             cadeia(2, estado="dormente", elo="instrucao", quieto=400)]   # vai para faxina
    assert [c["ponta"]["id_emissao"] for c in consulta.esquecidas_no_funil(lista)] == [1]


def test_a_conferir_pega_o_que_nao_tramita_ha_mais_de_180_dias():
    lista = [cadeia(1, estado="dormente", elo="licitacao", quieto=400),
             cadeia(2, estado="dormente", elo="instrucao", quieto=120),   # esquecidas
             cadeia(3, estado="dormente", elo="contrato", quieto=900)]    # sem rastreio
    assert [c["ponta"]["id_emissao"] for c in consulta.a_conferir(lista)] == [1]


def test_fronteira_de_180_fica_na_lista_menos_grave():
    # Fixa o operador: 180 é esquecida, 181 é faxina. Sem isto, trocar <= por
    # < move a fronteira sem quebrar nenhum outro teste.
    #
    # A fronteira de 90 NÃO é testada aqui: quem decide ativa vs dormente é
    # `cadeias.carregar` (janela_ativa), e o helper `cadeia()` deste arquivo
    # recebe `estado` pronto. Testá-la aqui seria afirmar o que a fixture já
    # entregou. Ela é coberta em tests/test_cadeias.py.
    assert len(consulta.esquecidas_no_funil([cadeia(1, estado="dormente", quieto=180)])) == 1
    assert len(consulta.a_conferir([cadeia(1, estado="dormente", quieto=180)])) == 0
    assert len(consulta.esquecidas_no_funil([cadeia(1, estado="dormente", quieto=181)])) == 0
    assert len(consulta.a_conferir([cadeia(1, estado="dormente", quieto=181)])) == 1


def test_sem_rastreio_conta_o_dormente_fora_do_funil():
    lista = [cadeia(1, estado="dormente", elo="contrato"),
             cadeia(2, estado="dormente", elo="instrucao"),
             cadeia(3, estado="ativa", elo="contrato")]
    assert consulta.sem_rastreio(lista) == 1


def test_as_tres_contagens_particionam_o_universo_do_ciclo():
    # Bug real: 31 cadeias ativas sem etapa registrada não entravam em
    # `ativas_do_ciclo` (Tarefa 2 exige etapa) nem em `sem_rastreio` (só
    # contava dormente), então saíam da soma inteira — o painel via 782 de
    # 813. `sem_rastreio` definido por complemento fecha o universo por
    # construção; este teste é o que teria pego o furo.
    lista = [
        cadeia(1, estado="ativa", ciclo=True, etapa="Publicação"),   # em_andamento
        cadeia(2, estado="ativa", ciclo=True, elo="contrato",
               etapa=None),                                          # sem_rastreio (o furo)
        cadeia(3, estado="dormente", ciclo=True, elo="instrucao"),   # esquecidas
        cadeia(4, estado="dormente", ciclo=True, elo="contrato"),    # sem_rastreio
        cadeia(5, estado="ativa", ciclo=False),                      # fora do ciclo: não conta
    ]
    r = consulta.resumo(lista)
    total_no_ciclo = sum(1 for c in lista if c["ciclo_compra"])
    assert (r["em_andamento"] + r["esquecidas"] + r["a_conferir"]
            + r["sem_rastreio"] == total_no_ciclo)
    assert r == {"em_andamento": 1, "esquecidas": 1, "a_conferir": 0, "sem_rastreio": 2}


def test_as_quatro_contagens_particionam_o_universo_do_ciclo():
    lista = [
        cadeia(1, estado="ativa", ciclo=True, etapa="Publicação", quieto=10),
        cadeia(2, estado="dormente", ciclo=True, elo="instrucao", quieto=120),
        cadeia(3, estado="dormente", ciclo=True, elo="licitacao", quieto=400),
        cadeia(4, estado="dormente", ciclo=True, elo="contrato", quieto=900),
        cadeia(5, estado="ativa", ciclo=False, quieto=1),
    ]
    r = consulta.resumo(lista)
    total = sum(1 for c in lista if c["ciclo_compra"])
    assert r["em_andamento"] + r["esquecidas"] + r["a_conferir"] + r["sem_rastreio"] == total
    assert r == {"em_andamento": 1, "esquecidas": 1, "a_conferir": 1, "sem_rastreio": 1}


def test_ordenar_por_abandono_usa_tempo_parado_nao_banda():
    lista = [cadeia(1, quieto=100, dias=200, normal=0.0),
             cadeia(2, quieto=900, dias=5, normal=0.0),
             cadeia(3, quieto=400, dias=None, normal=None)]
    assert [c["id"] for c in consulta.ordenar_por_abandono(lista)] == [2, 3, 1]


def test_resumo_conta_as_duas_listas_e_o_que_fica_de_fora():
    lista = [cadeia(1, estado="ativa", etapa="Publicação"),
             cadeia(2, estado="dormente", elo="instrucao"),
             cadeia(3, estado="dormente", elo="licitacao"),
             cadeia(4, estado="dormente", elo="contrato")]
    assert consulta.resumo(lista) == {
        "em_andamento": 1, "esquecidas": 2, "a_conferir": 0, "sem_rastreio": 1}


def test_para_linha_projeta_os_campos_da_tela():
    l = consulta.para_linha(cadeia(7))
    assert l["id"] == 7
    assert l["objeto"] == "Merenda escolar"
    assert l["demandante"] == "Secretaria de Saúde"
    assert l["onde"] == "Licitação · Publicação"
    assert l["secretaria"] == "Secretaria Municipal de Saúde"
    assert l["faixa"] == "age-1"          # dias=30, normal=7.5 -> excesso 22,5


def test_para_linha_nomeia_a_ponta_sem_etapa():
    l = consulta.para_linha(cadeia(8, etapa=None, razao=None, dias=None))
    assert l["onde"] == "Licitação · sem etapa registrada"
    assert l["faixa"] is None


def test_para_linha_traz_a_posicao_do_elo_no_fluxo():
    # O navegador ordena "Onde está" por este número: sem ele, o TypeScript
    # precisaria saber que Instrução vem antes de Licitação, e viraria a
    # quarta cópia de conhecimento de domínio duplicado.
    assert consulta.para_linha(cadeia(1, elo="instrucao"))["ordem_elo"] == 0
    assert consulta.para_linha(cadeia(2, elo="licitacao"))["ordem_elo"] == 1
    assert consulta.para_linha(cadeia(3, elo="contrato"))["ordem_elo"] == 2


def test_para_linha_manda_elo_desconhecido_para_o_fim_da_ordem():
    c = cadeia(4)
    c["ponta"]["elo"] = None
    assert consulta.para_linha(c)["ordem_elo"] == 9


def test_para_linha_traz_o_ano_do_pa_inicial():
    c = cadeia(1)
    c["raiz"]["ano"] = 2025
    assert consulta.para_linha(c)["ano"] == 2025


def test_excesso_e_dias_alem_do_normal_da_etapa():
    l = consulta.para_linha(cadeia(1, dias=30, normal=7.5))
    assert l["excesso"] == 22.5


def test_excesso_tem_piso_em_zero_quando_o_processo_e_mais_rapido_que_a_mediana():
    # Mais rápido que o normal não é atraso negativo, é zero atraso.
    l = consulta.para_linha(cadeia(1, dias=3, normal=7.5))
    assert l["excesso"] == 0.0
    assert l["faixa"] == "age-0"


def test_excesso_e_nulo_sem_dias_ou_sem_mediana():
    assert consulta.para_linha(cadeia(1, dias=None, normal=7.5))["excesso"] is None
    assert consulta.para_linha(cadeia(1, dias=30, normal=None))["excesso"] is None
    assert consulta.para_linha(cadeia(1, dias=30, normal=None))["faixa"] is None


def test_faixa_usa_intervalo_semiaberto_nas_tres_fronteiras():
    # Exatamente na fronteira cai na banda de cima; um décimo abaixo, na de baixo.
    def faixa_de(excesso):
        return consulta.para_linha(cadeia(1, dias=excesso, normal=0.0))["faixa"]

    assert faixa_de(14.9) == "age-0"
    assert faixa_de(15.0) == "age-1"
    assert faixa_de(44.9) == "age-1"
    assert faixa_de(45.0) == "age-2"
    assert faixa_de(119.9) == "age-2"
    assert faixa_de(120.0) == "age-3"


def test_faixa_de_etapa_rapida_nao_estoura_mais_para_o_topo():
    # A armadilha que motivou a troca: "Publicação do Aviso de Dispensa" tem
    # mediana de 0,04 dia. Pela razão, 10 dias parado ali dava 20x — topo da
    # escala. Por excesso são 10 dias além do normal: atenção, não crítico.
    l = consulta.para_linha(cadeia(1, dias=10, normal=0.04))
    assert l["faixa"] == "age-0"


def test_filtrar_por_busca_acha_no_objeto_e_no_numero_do_pa():
    lista = [cadeia(1, objeto="Merenda escolar"), cadeia(2, objeto="Asfalto")]
    assert [c["id"] for c in consulta.filtrar(lista, q="merenda")] == [1]
    assert [c["id"] for c in consulta.filtrar(lista, q="2/2026")] == [2]


def test_filtrar_ignora_acento_e_caixa_na_busca():
    lista = [cadeia(1, objeto="Aquisição de LUMINÁRIAS")]
    assert len(consulta.filtrar(lista, q="luminarias")) == 1
    assert len(consulta.filtrar(lista, q="AQUISICAO")) == 1


def test_filtrar_por_secretaria():
    lista = [cadeia(1, origem="PMM-SMS-DS-SS-CC - Contratos - Saúde"),
             cadeia(2, origem="PMM-SEDUC-C - Compras Educação")]
    assert [c["id"] for c in consulta.filtrar(
        lista, secretaria="Secretaria Municipal de Saúde")] == [1]
    assert [c["id"] for c in consulta.filtrar(
        lista, secretaria="Secretaria de Educação")] == [2]


def test_filtrar_por_setor_demandante():
    lista = [cadeia(1, origem="PMM-SMS - Secretaria de Saúde"),
             cadeia(2, origem="PMM-SEDUC - Secretaria de Educação")]
    assert [c["id"] for c in consulta.filtrar(
        lista, setor_demandante="Secretaria de Saúde")] == [1]


def test_filtrar_so_atrasadas_corta_abaixo_de_quinze_dias_de_excesso():
    lista = [cadeia(1, dias=60, normal=0.0),    # 60d de excesso
             cadeia(2, dias=10, normal=0.0),    # 10d, abaixo do limite
             cadeia(3, dias=None, normal=None)] # sem sinal
    assert [c["id"] for c in consulta.filtrar(lista, so_atrasadas=True)] == [1]


def test_filtrar_por_ano_usa_o_pa_inicial():
    a, b = cadeia(1), cadeia(2)
    a["raiz"]["ano"], b["raiz"]["ano"] = 2026, 2025
    assert [l["id"] for l in consulta.filtrar([a, b], ano="2026")] == [1]
    assert [l["id"] for l in consulta.filtrar([a, b], ano="")] == [1, 2]


def test_ordenar_por_excesso_decrescente_com_nulos_no_fim():
    lista = [cadeia(1, dias=20, normal=0.0),    # age-1
             cadeia(2, dias=200, normal=0.0),   # age-3
             cadeia(3, dias=130, normal=0.0)]   # age-3, menor excesso
    assert [c["id"] for c in consulta.ordenar(lista)] == [2, 3, 1]


def test_ordenar_manda_quem_nao_tem_excesso_para_o_fim_pela_movimentacao():
    lista = [cadeia(1, dias=None, normal=None, quieto=80),
             cadeia(2, dias=20, normal=0.0),
             cadeia(3, dias=None, normal=None, quieto=3)]
    assert [c["id"] for c in consulta.ordenar(lista)] == [2, 3, 1]


def ev(etapa, tipo, data_hora, setor="Setor", usuario="Fulano"):
    return {"etapa": etapa, "tipo": tipo, "data_hora": data_hora,
            "setor": setor, "usuario": usuario}


HOJE = datetime(2026, 7, 31, 12, 0, 0)


def test_passagens_emparelha_entrou_e_saiu_numa_linha_so():
    # O 1Doc grava dois eventos por transição, com o mesmo horário. Quem lê a
    # tela quer saber onde o tempo foi, e isso é o par, não o evento.
    p = consulta.passagens([
        ev("Análise", "entrou", "2026-07-01 10:00:00"),
        ev("Análise", "saiu", "2026-07-04 10:00:00"),
        ev("Dotação", "entrou", "2026-07-04 10:00:00"),
        ev("Dotação", "saiu", "2026-07-05 10:00:00"),
    ], hoje=HOJE)
    assert [x["etapa"] for x in p] == ["Análise", "Dotação"]
    assert p[0]["inicio"] == "2026-07-01 10:00:00"
    assert p[0]["fim"] == "2026-07-04 10:00:00"
    assert p[0]["dias"] == 3.0
    assert p[1]["dias"] == 1.0


def test_passagens_conta_a_etapa_atual_ate_agora():
    p = consulta.passagens([ev("Assinatura", "entrou", "2026-07-21 12:00:00")],
                           hoje=HOJE)
    assert p[0]["fim"] is None
    assert p[0]["dias"] == 10.0


def test_passagens_com_data_ilegivel_aparece_sem_duracao():
    # Some da tela seria pior: o processo passou por ali, e o registro ruim é
    # do 1Doc. A tela mostra a passagem e cala sobre o tempo.
    p = consulta.passagens([ev("Análise", "entrou", "26/07/2026"),
                            ev("Análise", "saiu", "2026-07-28 10:00:00")],
                           hoje=HOJE)
    assert len(p) == 1
    assert p[0]["dias"] is None
    assert p[0]["excesso"] is None
    assert p[0]["faixa"] is None


def test_passagens_colore_pelo_excesso_sobre_a_mediana_da_propria_etapa():
    # 10 dias numa etapa cuja mediana é 1 pesa 9 dias de excesso; 10 dias
    # numa de mediana 8 pesam só 2. A escala é a mesma da lista.
    eventos = [ev("Assinatura", "entrou", "2026-07-01 12:00:00"),
               ev("Assinatura", "saiu", "2026-07-11 12:00:00")]
    grave = consulta.passagens(eventos, id_assunto=44068,
                               por_par={(44068, "Assinatura"): 1.0}, hoje=HOJE)
    assert grave[0]["normal"] == 1.0
    assert grave[0]["excesso"] == 9.0
    assert grave[0]["faixa"] == "age-0"

    normal = consulta.passagens(eventos, id_assunto=44068,
                                por_par={(44068, "Assinatura"): 8.0}, hoje=HOJE)
    assert normal[0]["excesso"] == 2.0
    assert normal[0]["faixa"] == "age-0"


def test_passagens_nao_trunca_passagem_de_seis_horas_para_zero_dias():
    # A armadilha de métrica que já custou retrabalho no projeto: medir em dias
    # inteiros faz a maioria das passagens (que fecham no mesmo dia) colapsar
    # para zero, escondendo exatamente o que a tela existe para mostrar.
    p = consulta.passagens([ev("Análise", "entrou", "2026-07-01 10:00:00"),
                            ev("Análise", "saiu", "2026-07-01 16:00:00")],
                           hoje=HOJE)
    assert p[0]["dias"] == 0.25


def test_passagens_de_poucas_horas_numa_etapa_rapida_nao_vira_gargalo():
    # Sem divisão não há denominador para estourar: 6h numa etapa de 2,4min
    # são 0,25 dia de excesso, não 150x.
    eventos = [ev("X", "entrou", "2026-07-01 10:00:00"),
               ev("X", "saiu", "2026-07-01 16:00:00")]
    p = consulta.passagens(eventos, por_nome={"X": 0.0017}, hoje=HOJE)
    assert p[0]["dias"] == 0.25
    assert round(p[0]["excesso"], 4) == 0.2483
    assert p[0]["faixa"] == "age-0"


def test_passagens_cai_para_a_mediana_do_nome_quando_o_par_nao_tem_amostra():
    eventos = [ev("Assinatura", "entrou", "2026-07-01 12:00:00"),
               ev("Assinatura", "saiu", "2026-07-03 12:00:00")]
    p = consulta.passagens(eventos, id_assunto=99, por_par={},
                           por_nome={"Assinatura": 2.0}, hoje=HOJE)
    assert p[0]["normal"] == 2.0


def test_passagens_sem_mediana_de_referencia_fica_sem_cor():
    p = consulta.passagens([ev("Etapa nova", "entrou", "2026-07-01 12:00:00"),
                            ev("Etapa nova", "saiu", "2026-07-30 12:00:00")],
                           hoje=HOJE)
    assert p[0]["dias"] == 29.0
    assert p[0]["normal"] is None
    assert p[0]["excesso"] is None
    assert p[0]["faixa"] is None       # sem referência não se inventa cor


def test_passagens_reentrar_sem_saiu_no_meio_fecha_a_anterior_em_vez_de_deixar_aberta_para_sempre():
    # Achado no banco real: 25 dos 2.552 PAs reentram na mesma etapa sem `saiu`
    # no meio. Sem fechar aqui, a passagem antiga ficaria "aberta" para sempre
    # e a tela mostraria "ainda nela" com uma barra de centenas de dias num
    # processo que já saiu dali havia muito — um gargalo inventado.
    p = consulta.passagens([
        ev("Análise", "entrou", "2026-07-01 10:00:00"),
        ev("Análise", "entrou", "2026-07-05 10:00:00"),
    ], hoje=HOJE)
    assert len(p) == 2
    assert p[0]["fim"] == "2026-07-05 10:00:00"   # teto: reentrar prova que saiu até aqui
    assert p[0]["dias"] == 4.0
    assert p[1]["fim"] is None                    # só a etapa em que está agora fica aberta


def test_passagens_ignora_saida_sem_entrada_correspondente():
    p = consulta.passagens([ev("Órfã", "saiu", "2026-07-01 12:00:00"),
                            ev("Análise", "entrou", "2026-07-01 12:00:00")],
                           hoje=HOJE)
    assert [x["etapa"] for x in p] == ["Análise"]


def test_passagens_de_pa_sem_evento_e_lista_vazia():
    assert consulta.passagens([], hoje=HOJE) == []


def test_para_linha_usa_o_setor_atual():
    # O destinatário original (`destino_setor`) não é onde o processo está.
    c = cadeia(1, destino="PMM-ADV-ADM - Procuradoria de Licitações")
    c["ponta"].update(setor_atual="PMM-SADM-DGA-SCL-DC - Divisão de Contratos",
                      usuario_atual="Amanda Wosniak")
    l = consulta.para_linha(c)
    assert l["setor"] == "Divisão de Contratos"
    assert l["pessoa"] == "Amanda Wosniak"


def test_para_linha_sem_setor_atual_usa_destino():
    # Linha ainda não recoletada depois da migração: a tela segue funcionando.
    l = consulta.para_linha(cadeia(1, destino="PMM-ADV-ADM - Procuradoria"))
    assert l["setor"] == "Procuradoria" and l["pessoa"] == ""


def test_para_linha_traz_data_de_abertura_da_raiz():
    c = cadeia(1)
    c["raiz"]["data"] = "2026-05-04 09:12:00"
    assert consulta.para_linha(c)["aberta_em"] == "2026-05-04"
    assert consulta.para_linha(cadeia(2))["aberta_em"] is None


def test_com_requisitante_quando_o_setor_atual_e_da_secretaria_que_pediu():
    c = cadeia(1, origem="PMM-SMS - Secretaria de Saúde")
    c["ponta"]["setor_atual"] = "PMM-SMS-DAF - Compras Saúde"
    assert consulta.para_linha(c)["com_requisitante"] is True
    assert consulta.para_linha(cadeia(2))["com_requisitante"] is False


def test_com_requisitante_nunca_para_a_administracao():
    # A Administração é a casa do Secretário: processo lá não "voltou para
    # quem pediu", está com a própria equipe.
    c = cadeia(1, origem="PMM-SADM-Y - Apoio")
    c["ponta"]["setor_atual"] = "PMM-SADM-X - Central"
    assert consulta.para_linha(c)["com_requisitante"] is False


def test_regua_de_inicio_mede_ate_a_primeira_etapa_por_elo():
    med, com = consulta.regua_de_inicio([
        ("A", "instrucao", "2026-01-01 00:00:00", "2026-01-03 00:00:00"),
        ("B", "instrucao", "2026-01-01 00:00:00", "2026-01-05 00:00:00"),
        ("C", "licitacao", "2026-01-01 00:00:00", None),
    ])
    assert med == {"instrucao": 3.0}
    assert com == {"A", "B"}


def test_ponta_sem_etapa_nenhuma_ganha_regua_de_aguardando_inicio():
    # No funil, não ter começado é o gargalo: sem régua a linha caía no fim
    # da ordem e ninguém via (DIVIDA.md, "Ativa sem etapa não tem régua").
    hoje = datetime.now()
    c = cadeia(1, etapa=None, elo="instrucao", dias=None, normal=None)
    c["ponta"]["data"] = (hoje - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
    l = consulta.para_linha(c, inicio=({"instrucao": 2.5}, set()), hoje=hoje)
    assert l["etapa"] == consulta.ROTULO_AGUARDANDO
    assert l["onde"] == "Instrução · aguardando início"
    assert l["dias"] == 10 and l["normal"] == 2.5 and l["excesso"] == 7.5


def test_ponta_que_ja_teve_etapa_continua_sem_regua():
    # Saiu da última etapa e não entrou em outra: não é "não começou".
    c = cadeia(1, etapa=None, dias=None, normal=None)
    l = consulta.para_linha(c, inicio=({"licitacao": 4.5}, {"H1"}))
    assert l["etapa"] == "sem etapa registrada" and l["excesso"] is None


def _compra(id_emissao=2, aberta="2026-05-04"):
    """Cadeia de compra: raiz de instrução (id 1) e ponta de licitação."""
    c = cadeia(id_emissao)
    raiz = {"id_emissao": 1, "elo": "instrucao", "objeto": "Merenda escolar",
            "origem_setor": "PMM-SMS - Secretaria de Saúde", "data": aberta, "ano": 2026}
    c["raiz"] = raiz
    c["membros"] = [raiz, c["ponta"]]
    return c


def _contratada(c, quando="2026-07-13"):
    c["ciclo_compra"] = False
    c["membros"].append({"id_emissao": 3, "elo": "contrato", "data": quando, "hash": "H3",
                         "num": 3, "ano": 2026, "etapa_atual": "Execução"})
    return c


def test_situacao_andamento_contratada_encerrada():
    assert consulta.situacao(_compra()) == "andamento"
    assert consulta.situacao(_contratada(_compra())) == "contratada"
    e = _compra()
    e["ponta"], e["ciclo_compra"] = None, False
    assert consulta.situacao(e) == "encerrada"


def test_e_compra_pela_raiz():
    # Cadeia que nasce em contrato (Gestão de Contratos, aditivo) é gestão de
    # contrato, não compra nova.
    assert consulta.e_compra(_compra())
    g = _compra()
    g["raiz"]["elo"] = "contrato"
    assert not consulta.e_compra(g)


def test_projetar_andamento_e_a_linha_de_sempre_com_situacao():
    l = consulta.projetar(_compra())
    assert l["situacao"] == "andamento" and l["excesso"] == 22.5
    assert l["concluida_em"] is None and l["lead"] is None


def test_projetar_contratada_traz_data_e_lead():
    l = consulta.projetar(_contratada(_compra()))
    assert l["situacao"] == "contratada"
    assert l["concluida_em"] == "2026-07-13"
    assert l["lead"] == 70                         # 04/05 -> 13/07
    assert l["onde"] == "contratada em 13/07/26"
    assert l["excesso"] is None and l["dias"] is None and l["faixa"] is None


def test_projetar_encerrada_sem_ponta_nao_estoura():
    e = _compra()
    e["ponta"], e["ciclo_compra"] = None, False
    l = consulta.projetar(e)
    assert l["situacao"] == "encerrada" and l["id"] == 2
    assert l["onde"] == "encerrada sem contrato"


def test_ordenar_compras_poe_andamento_por_gravidade_e_concluidas_por_data():
    a1 = consulta.projetar(_compra(2))
    a2 = consulta.projetar(cadeia(5, dias=200))          # excesso maior
    a2["situacao"] = "andamento"; a2["concluida_em"] = None
    c1 = consulta.projetar(_contratada(_compra(6), "2026-06-01"))
    c2 = consulta.projetar(_contratada(_compra(7), "2026-08-01"))
    ordem = [l["id"] for l in consulta.ordenar_compras([c1, a1, c2, a2])]
    assert ordem == [5, 2, 7, 6]


def test_concluida_nunca_esta_com_a_requisitante():
    # Contrato vigente mora na mesa de contratos da própria secretaria: o selo
    # diria "voltou para quem pediu" de uma compra que terminou.
    c = _contratada(_compra())
    c["membros"][-1]["setor_atual"] = "PMM-SMS-DC - Contratos Saúde"
    c["ponta"] = c["membros"][-1]          # a ponta viva é o contrato em Execução
    assert consulta.projetar(c)["com_requisitante"] is False


def test_af_assinada_na_dispensa_e_contratada_na_data_da_af():
    # PA 5.508/2026: a dispensa assinou a AF no próprio PA e nunca gerou PA
    # de contrato. Antes saía "em andamento" (ou "encerrada sem contrato").
    c = _compra()
    c["ciclo_compra"], c["af_assinada_em"] = False, "2026-07-01"
    l = consulta.projetar(c)
    assert l["situacao"] == "contratada"
    assert l["concluida_em"] == "2026-07-01" and l["onde"] == "contratada em 01/07/26"
    c["ponta"] = None
    assert consulta.situacao(c) == "contratada"

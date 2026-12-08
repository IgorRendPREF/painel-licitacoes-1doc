# -*- coding: utf-8 -*-
"""Consulta sobre as cadeias, do ponto de vista de qualquer secretário.

A pergunta que este módulo responde é "quem pediu", não "quem está segurando":
`secretaria_de` deriva a secretaria demandante (institucional) a partir do
setor de origem, e é por ela que `para_linha`, `filtrar` e `resumo` organizam
a tela — cada secretário vê o que a própria secretaria pediu, esteja a cadeia
com quem for. O setor onde a cadeia está agora ("onde") continua disponível,
mas como dimensão secundária, não o eixo principal de navegação.

Não sabe o que é HTTP nem SQL. Recebe a lista que `cadeias.carregar()` devolve.
"""
import re
import statistics
import unicodedata
from datetime import datetime

from cadeias import ORDEM_ELO, dias_desde, quando

# Bandas de atraso, em DIAS além do normal da própria etapa. Intervalo
# semiaberto (lo <= v < hi): excesso de exatamente 15 dias cai em age-1.
#
# Era razão (múltiplos do normal) até 2026-08-03, e saturava: 58% das linhas
# caíam na faixa mais grave, com razão mediana de 35x contra um topo que
# começa em 6x. A causa é que muitas etapas têm mediana sub-diária (0,04 dia
# em "Publicação do Aviso de Dispensa"), e o divisor pequeno faz a razão
# explodir. Em dias além do normal o topo cai para 13% e o número vira frase
# de cobrança: "87 dias além do normal" se diz, "194x o normal" não.
#
# `1doc_painel.py` continua na escala de razão, com FAIXAS próprias: é outro
# contexto de uso (TV a quatro metros) e não foi verificado nesta rodada.
# Ver spec 2026-08-03-ranqueamento-por-excesso-design.md, Decisão 3.
FAIXAS = [(0.0, 15.0, "age-0"), (15.0, 45.0, "age-1"),
          (45.0, 120.0, "age-2"), (120.0, float("inf"), "age-3")]

# "só as atrasadas" começa na segunda banda.
LIMITE_ATRASO = 15.0

# Mais específico primeiro: as mesas que a SADM hospeda para outras secretarias
# dentro da própria Divisão de Contratos, identificadas pelo nome da mesa, não
# pelo código (que é todo SADM). Ver spec 2026-08-03, seção "Derivação de
# Secretaria a partir do setor".
_SECRETARIA_ESPECIAL = [
    ("PMM-SADM-DGA-SCL-DC-CE", "Secretaria de Educação"),
    ("PMM-SADM-DGA-SCL-DC-CGAB", "Gabinete do Prefeito"),
    ("PMM-SADM-DGA-SCL-DC-CMADU", "Secretaria de Meio Ambiente e Desenvolvimento Urbano"),
    ("PMM-SADM-DGA-SCL-DC-COSP", "Secretaria de Obras e Serviços Públicos"),
    ("PMM-SADM-DGA-SCL-DC-CS", "Secretaria Municipal de Saúde"),
]

# Regra geral: segundo segmento do código do setor.
_SECRETARIA_POR_PREFIXO = [
    ("PMM-SADM", "Secretaria de Administração"),
    ("PMM-SMS", "Secretaria Municipal de Saúde"),
    ("PMM-SEDUC", "Secretaria de Educação"),
    ("PMM-SASH", "Secretaria de Assistência Social e Habitação"),
    ("PMM-SMASH", "Secretaria de Assistência Social e Habitação"),
    ("PMM-SMADU", "Secretaria de Meio Ambiente e Desenvolvimento Urbano"),
    ("PMM-SOSP", "Secretaria de Obras e Serviços Públicos"),
    ("PMM-SGDETC", "Secretaria de Governo, Desenvolvimento Econômico, Turismo e Cidadania"),
    ("PMM-SFP", "Secretaria de Fazenda e Planejamento"),
    ("PMM-SAI", "Secretaria de Agricultura e Interior"),
    ("PMM-CBM", "Corpo de Bombeiros Militar"),
    ("PMM-PM", "Polícia Militar"),
    ("PMM-PC", "Polícia Civil"),
    ("PMM-CG", "Gabinete do Prefeito"),
    ("PMM-AC", "Assessoria de Comunicação"),
    ("PMM-SC", "Secretaria de Compliance"),
]

OUTROS = "Outros"
# A casa do Secretário: processo parado aqui está com a própria equipe dele.
ADMINISTRACAO = "Secretaria de Administração"


def _bate_prefixo(t, prefixo):
    """t.startswith(prefixo), mas exigindo que o prefixo termine num limite de
    segmento (fim da string, "-" ou " "). Sem isso um código futuro como
    "PMM-SCI-..." bateria silenciosamente em "PMM-SC" (Compliance) — a
    resposta errada sem erro nenhum, justo o que o fallback pra "Outros"
    existe para evitar.
    """
    if not t.startswith(prefixo):
        return False
    resto = t[len(prefixo):len(prefixo) + 1]
    return resto in ("", "-", " ")


def secretaria_de(setor):
    """Deriva a secretaria institucional a partir do código do setor.

    Checa as mesas hospedadas pela SADM primeiro (mais específico), depois o
    prefixo geral. Setor sem prefixo reconhecido cai em "Outros" em vez de
    quebrar — a tabela é curada e incompleta de propósito, ver spec.
    """
    t = re.sub(r"^PMM-\s+", "PMM-", (setor or "").strip())
    for prefixo, nome in _SECRETARIA_ESPECIAL:
        if _bate_prefixo(t, prefixo):
            return nome
    for prefixo, nome in _SECRETARIA_POR_PREFIXO:
        if _bate_prefixo(t, prefixo):
            return nome
    return OUTROS

ROTULO_ELO = {"instrucao": "Instrução", "licitacao": "Licitação",
              "contrato": "Contrato", "execucao": "Execução"}


def _sem_acento(t):
    """Busca em português tem que achar "luminarias" quando o texto diz
    "LUMINÁRIAS": ninguém digita acento numa caixa de busca."""
    t = unicodedata.normalize("NFKD", str(t or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).casefold()


def _faixa(excesso):
    if excesso is None:
        return None
    for lo, hi, token in FAIXAS:
        if lo <= excesso < hi:
            return token
    return "age-3"


def _excesso(dias, normal):
    """Dias além do normal da etapa, com piso em zero.

    Piso porque processo mais rápido que a mediana não tem atraso negativo,
    tem atraso zero. Sem `dias` ou sem `normal` devolve None: sem referência
    não se inventa urgência.
    """
    if dias is None or normal is None:
        return None
    return max(dias - normal, 0.0)


def _curto(setor):
    """'PMM-SADM-DGA-SCL-SAC - Central de Análise' -> 'Central de Análise'."""
    t = (setor or "").strip()
    return t.split(" - ", 1)[1] if " - " in t else t


# Os elos em que ainda há compra a destravar. Contrato já assinado é outra
# conversa, e execução está fora do escopo da coleta.
ELOS_DO_FUNIL = ("instrucao", "licitacao")

# Faixas de tempo sem tramitar, em dias. O corte é só por tempo: etapa terminal
# ("Deserta, Fracassada, Revogada ou Anulada") e handoff sem filho são sinais
# levantados em docs/SUSPEITA_PROCESSOS_NAO_FINALIZADOS.md, e aquele documento
# condiciona o uso deles a uma conferência manual no 1Doc que não foi feita.
LIMITE_ESQUECIDA = 90    # até aqui, ainda se cobra
LIMITE_CONFERIR = 180    # daqui em diante, provavelmente já acabou


def ativas_do_ciclo(cadeias):
    """A lista operacional: no ciclo de compra, movimentada nos últimos 90
    dias, e com etapa registrada — ou ainda no funil, mesmo sem etapa.

    O corte de etapa é o que mantém a lista acionável. `no_ciclo_de_compra`
    testa `etapa_atual != "Execução"`, e `None != "Execução"` é verdadeiro,
    então contrato sem etapa registrada entrava pela borda: 31 das 135 linhas,
    um quarto da tela sem sinal de urgência e sem nada a cobrar. Corrigido
    aqui, não no predicado de `cadeias.py`, porque aquele módulo é
    compartilhado com o painel de parede (spec, Decisão 3).

    Mas o corte não pode ser só por etapa: em instrução ou licitação, *não ter
    etapa é o gargalo*. O PA chegou no setor (situação "Recebido") e ninguém
    deu início — 17 casos na coleta de 2026-08-17, entre eles o 13340/2026,
    parado na Central de Análise desde 10/08 sem um despacho sequer. Some com
    contrato sem etapa, que continua fora: lá o registro é só um cadastro sem
    rastreio, aqui é trabalho que ninguém começou. Sem etapa não há mediana,
    então `excesso` é None e `ordenar` manda essas linhas para o fim, ordenadas
    pelo tempo parado; a coluna mostra "sem etapa registrada" (`para_linha`).
    """
    return [c for c in cadeias
            if c["estado"] == "ativa" and c["ciclo_compra"]
            and ((c["ponta"] or {}).get("etapa_atual")
                 or (c["ponta"] or {}).get("elo") in ELOS_DO_FUNIL)]


def esquecidas_no_funil(cadeias):
    """Compras paradas no funil entre 90 e 180 dias sem tramitar.

    Lista própria, e não uma seção da operacional, porque a ação é outra: aqui
    não se cobra andamento, se decide se revive ou encerra. O teto de 180 dias
    entrou em 2026-08-17: acima dele a chance de o processo já ter acabado sem
    ninguém fechar no 1Doc é alta demais para chamar de esquecida, e a ação
    passa a ser conferir, não reviver (`a_conferir`).
    """
    return [c for c in cadeias
            if c["ciclo_compra"] and c["estado"] == "dormente"
            and (c["ponta"] or {}).get("elo") in ELOS_DO_FUNIL
            and (c["dias_sem_mover"] or 0) <= LIMITE_CONFERIR]


def a_conferir(cadeias):
    """A fila de faxina: no funil e sem tramitar há mais de 180 dias.

    Não se cobra, se fecha no 1Doc — a tela leva ao processo pelo link. Herda o
    recorte do funil de propósito: com contrato dentro, a lista nasceria com os
    426 contratos dormentes sem etapa registrada, e faxina de 400 itens não é
    feita por ninguém. Contrato continua contado em `sem_rastreio`.
    """
    return [c for c in cadeias
            if c["ciclo_compra"] and c["estado"] == "dormente"
            and (c["ponta"] or {}).get("elo") in ELOS_DO_FUNIL
            and (c["dias_sem_mover"] or 0) > LIMITE_CONFERIR]


def aceita_registro(cadeia):
    """Uma cadeia aceita registro de acompanhamento enquanto estiver no ciclo
    de compra com ponta viva. Predicado único: a tela pergunta ao servidor em
    vez de reimplementar a regra, que foi como a aba "Esquecidas" acabou
    recusando registro sem ninguém notar.

    `cadeia["ponta"] is not None` nunca decide nada sozinho aqui: `cadeias.
    carregar` já zera `ciclo_compra` sempre que a ponta é None (cadeia
    encerrada). A checagem fica porque é ela que torna seguro o
    `cadeia["ponta"].get(...)` de quem chama depois — não porque exista um
    caso real em que `ciclo_compra` seja verdadeiro com `ponta` nula.

    Mora aqui, ao lado de `ativas_do_ciclo` e `esquecidas_no_funil`, e não em
    `api/rotas_anotacoes.py` (endpoints de escrita) nem `api/rotas_
    contratacoes.py` (leitura): é regra de domínio sobre uma cadeia, os dois
    módulos HTTP só a chamam. Mesma razão de existir de `api/cadeia_busca.py`
    — evitar que a mesma regra seja definida duas vezes e divirja de novo.
    """
    return bool(cadeia["ciclo_compra"]) and cadeia["ponta"] is not None


def sem_rastreio(cadeias):
    """Quantas cadeias do ciclo não entram em nenhuma das três listas.

    Definido por complemento, não por um quarto predicado: além do contrato
    dormente sem rastreio, cai aqui a cadeia ativa cujo PA não tem etapa
    registrada, que o corte de `ativas_do_ciclo` tirou da lista operacional.
    Somar predicados independentes foi o que deixou 31 cadeias fora de toda
    lista e de todo contador — e o contador existe justamente para que o painel
    não esconda a própria lacuna (PRODUCT.md, princípio 2).
    """
    no_ciclo = sum(1 for c in cadeias if c["ciclo_compra"])
    return (no_ciclo - len(ativas_do_ciclo(cadeias))
            - len(esquecidas_no_funil(cadeias)) - len(a_conferir(cadeias)))


# Rótulo nosso, não nome de etapa do 1Doc: a tela o mostra em itálico para não
# passar por vocabulário do sistema (PRODUCT.md, princípio 4).
ROTULO_AGUARDANDO = "aguardando início"


def regua_de_inicio(linhas):
    """Mediana, por elo, de quanto um PA leva da criação até a primeira etapa.

    Recebe (hash, elo, criado_em, primeira_entrada) — `primeira_entrada` nula
    para PA que nunca entrou em etapa. Devolve também o conjunto de hashes que
    já tiveram etapa, que é o que separa "não começou" de "saiu da última
    etapa e não entrou em outra": só o primeiro caso ganha esta régua.
    """
    por_elo, com_etapa = {}, set()
    for h, elo, criado, primeira in linhas:
        if primeira is None:
            continue
        com_etapa.add(h)
        d = _dias_entre(criado, primeira)
        if d is not None and elo:
            por_elo.setdefault(elo, []).append(d)
    return {e: statistics.median(v) for e, v in por_elo.items()}, com_etapa


def para_linha(cadeia, inicio=None, hoje=None):
    """A projeção que a tela consome. Decide o que o Secretário vê.

    `inicio` é o par de `regua_de_inicio`. Com ele, ponta que nunca entrou em
    etapa ganha a régua de "aguardando início": dias desde a criação contra a
    mediana do mesmo elo até a primeira etapa. Sem ele, a projeção é a de
    antes (quem chama sem régua continua sem ela).
    """
    p = cadeia["ponta"]
    elo = ROTULO_ELO.get(p.get("elo") or "", "?")
    etapa = p.get("etapa_atual") or "sem etapa registrada"
    dias, normal = cadeia["dias_na_etapa"], cadeia["normal"]
    if not p.get("etapa_atual") and inicio and p.get("hash") not in inicio[1]:
        etapa = ROTULO_AGUARDANDO
        dias = dias_desde(p.get("data"), hoje or datetime.now())
        normal = inicio[0].get(p.get("elo"))
    origem = cadeia["raiz"].get("origem_setor")
    excesso = _excesso(dias, normal)
    # O `or` cobre linha ainda não recoletada depois da migração de 2026-10-15.
    setor_atual = p.get("setor_atual") or p.get("destino_setor")
    sec_req = secretaria_de(origem)
    return {
        "id": p["id_emissao"],
        "objeto": cadeia["raiz"].get("objeto") or "",
        "demandante": _curto(origem),
        "secretaria": secretaria_de(origem),
        "onde": f"{elo} · {etapa}",
        "elo": p.get("elo") or "",
        "ordem_elo": ORDEM_ELO.get(p.get("elo") or "", 9),
        "etapa": etapa,
        "setor": _curto(setor_atual),
        "pessoa": p.get("usuario_atual") or "",
        "aberta_em": (cadeia["raiz"].get("data") or "")[:10] or None,
        # Voltou para quem pediu (ajuste de termo, documento): a cobrança é com
        # outra secretaria, não com a equipe do Secretário.
        "com_requisitante": (sec_req not in (OUTROS, ADMINISTRACAO)
                             and secretaria_de(setor_atual) == sec_req),
        "pa": f"{p.get('num')}/{p.get('ano')}",
        "ano": cadeia["raiz"].get("ano"),
        # Identidade do 1Doc, não do nosso banco: é o que monta o link "abrir
        # no 1Doc" na aba de faxina, onde a ação é fechar o processo lá.
        "hash": p.get("hash") or "",
        "dias": dias,
        "normal": normal,
        "quieto": cadeia["dias_sem_mover"],
        "excesso": excesso,
        "faixa": _faixa(excesso),
        "parcial": cadeia["parcial"],
        "irmaos": cadeia["irmaos_no_elo"],
    }


# Elos em que a compra já virou contrato: chegar aqui é o fim do funil.
ELOS_CONTRATO = ("contrato", "execucao")


def e_compra(cadeia):
    """Compra nova é a cadeia que nasceu no funil (Requisição de Compra ou
    modalidade). Cadeia que nasce em contrato — Gestão de Contratos, aditivo,
    AF — é gestão de contrato vigente, outra conversa."""
    return (cadeia["raiz"].get("elo") or "") in ELOS_DO_FUNIL


def situacao(cadeia):
    """andamento: ainda no ciclo de compra (inclusive parada — é aí que o
    gargalo aparece); contratada: algum PA da cadeia chegou a contrato, ou a
    dispensa assinou a AF no próprio PA;
    encerrada: tudo finalizado sem nunca chegar a contrato."""
    if cadeia["ponta"] is not None and cadeia["ciclo_compra"]:
        return "andamento"
    if (cadeia.get("af_assinada_em")
            or any((m.get("elo") or "") in ELOS_CONTRATO for m in cadeia["membros"])):
        return "contratada"
    return "encerrada"


def _primeiro_contrato(cadeia):
    datas = sorted((m.get("data") or "")[:10] for m in cadeia["membros"]
                   if (m.get("elo") or "") in ELOS_CONTRATO and m.get("data"))
    datas += [cadeia["af_assinada_em"]] if cadeia.get("af_assinada_em") else []
    return min(datas) if datas else None


def projetar(cadeia, inicio=None, hoje=None):
    """`para_linha` para qualquer cadeia, inclusive sem ponta viva.

    A compra concluída não tem etapa a cumprir: "onde está" vira o fato de ter
    terminado, e as colunas de atraso ficam vazias. Sem ponta (tudo
    finalizado), projeta pelo último PA da cadeia — era o 500 do detalhe de
    cadeia encerrada.
    """
    sit = situacao(cadeia)
    if sit == "andamento":
        return {**para_linha(cadeia, inicio, hoje), "situacao": sit,
                "concluida_em": None, "lead": None}
    base = dict(cadeia, ponta=cadeia["ponta"] or cadeia["membros"][-1],
                dias_na_etapa=None, normal=None)
    l = para_linha(base, None, hoje)
    fim = _primeiro_contrato(cadeia) if sit == "contratada" else None
    aberta = quando(l["aberta_em"]) if l["aberta_em"] else None
    lead = (quando(fim) - aberta).days if (fim and aberta) else None
    if fim:
        rotulo = f"contratada em {fim[8:10]}/{fim[5:7]}/{fim[2:4]}"
    else:
        rotulo = "contratada" if sit == "contratada" else "encerrada sem contrato"
    # `com_requisitante` sai falso: o contrato vigente mora na mesa de
    # contratos da própria secretaria, e o selo diria "voltou para quem pediu"
    # de uma compra que terminou.
    return {**l, "situacao": sit, "onde": rotulo, "etapa": rotulo, "dias": None,
            "excesso": None, "faixa": None, "concluida_em": fim, "lead": lead,
            "com_requisitante": False}


def ordenar_compras(linhas):
    """Andamento na ordem de gravidade; concluídas da mais recente para trás."""
    andamento = ordenar([l for l in linhas if l["situacao"] == "andamento"])
    resto = sorted((l for l in linhas if l["situacao"] != "andamento"),
                   key=lambda l: l["concluida_em"] or l["aberta_em"] or "", reverse=True)
    return andamento + resto


def filtrar(lista, q="", secretaria="", setor_demandante="", setor="",
            so_atrasadas=False, ano=""):
    """Filtra linhas já projetadas por `para_linha`, ou cadeias cruas.

    Aceita os dois para o chamador não precisar projetar duas vezes: se o item
    não tem a chave `id`, ele é projetado aqui.
    """
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    alvo = _sem_acento(q)
    saida = []
    for l in linhas:
        if secretaria and l["secretaria"] != secretaria:
            continue
        if setor_demandante and l["demandante"] != setor_demandante:
            continue
        if setor and l["setor"] != setor:
            continue
        if so_atrasadas and (l["excesso"] is None or l["excesso"] < LIMITE_ATRASO):
            continue
        # `ano` chega como texto da querystring; comparar como texto evita um
        # int() que quebraria com valor inválido vindo da URL.
        if ano and str(l["ano"] or "") != str(ano):
            continue
        if alvo and alvo not in _sem_acento(l["objeto"]) and alvo not in _sem_acento(l["pa"]):
            continue
        saida.append(l)
    return saida


def ordenar(lista):
    """Por excesso, do maior para o menor; quem não tem vai para o fim.

    A banda (`faixa`) é um corte em limiares desse mesmo número, então ordenar
    por banda e depois por excesso dá a mesma ordem que ordenar só por
    excesso — não é mais dois critérios, é um só disfarçado de dois. Antes da
    troca de razão para excesso o desempate era por `dias`, que não é
    monotônico na banda (que vinha de `razao`), e aí os dois critérios
    importavam de verdade. Quem não tem mediana de referência não tem
    excesso e vai para o fim, ordenado pela movimentação mais recente.
    """
    linhas = [x if "id" in x else para_linha(x) for x in lista]

    def chave(l):
        if l["excesso"] is None:
            return (99, l["quieto"] if l["quieto"] is not None else 10 ** 6)
        return (0, -l["excesso"])

    return sorted(linhas, key=chave)


def ordenar_por_abandono(lista):
    """A ordem da lista de esquecidas: quem está parado há mais tempo primeiro.

    Não usa banda de excesso porque a pergunta é outra. Na lista operacional
    interessa quanto o processo passou do normal daquela etapa; aqui interessa
    há quanto tempo ninguém toca nele, e uma cadeia parada há três anos importa
    mais que uma parada há quatro meses mesmo que a etapa da segunda seja mais
    rápida.
    """
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    return sorted(linhas, key=lambda l: -(l["quieto"] or 0))


def eventos_de_arquivo(cadeia, por_pa):
    """Eventos de arquivamento de todos os PAs da cadeia, mais recente primeiro.
    Pela cadeia, não só pela ponta: a ponta muda quando nasce um PA filho."""
    ev = [e for m in cadeia["membros"] for e in por_pa.get(m.get("id_emissao"), [])]
    return sorted(ev, key=lambda e: (e["em"], e["id"]), reverse=True)


def _tramitou_em(cadeia):
    # Tramitação, não movimentação: arquivar a caixa mexe em
    # `ultima_movimentacao` sem o processo andar.
    p = cadeia["ponta"] or {}
    return p.get("ultima_tramitacao") or p.get("ultima_movimentacao")


def arquivo_vigente(cadeia, eventos):
    """O evento de arquivamento que vale agora, ou None.

    Vale se o último evento é "arquivar" e o processo não tramitou depois dele:
    tramitar depois devolve a compra à lista sozinha, sem gravar nada.
    """
    if not eventos or eventos[0]["acao"] != "arquivar":
        return None
    tram, em = quando(_tramitou_em(cadeia)), quando(eventos[0]["em"])
    if tram is not None and em is not None and tram > em:
        return None
    return eventos[0]


def voltou_em(cadeia, eventos):
    """Data da tramitação que desfez sozinha o último arquivamento, ou None."""
    if eventos and eventos[0]["acao"] == "arquivar" and not arquivo_vigente(cadeia, eventos):
        return _tramitou_em(cadeia)
    return None


def separar_arquivadas(cadeias, por_pa):
    """(fora do arquivo, [(cadeia, evento vigente)]). Quem chama passa só a
    primeira parte adiante: arquivada não entra em lista nem em contador."""
    vivas, arquivadas = [], []
    for c in cadeias:
        e = arquivo_vigente(c, eventos_de_arquivo(c, por_pa))
        (arquivadas.append((c, e)) if e else vivas.append(c))
    return vivas, arquivadas


def resumo(cadeias):
    """Contadores das abas e da linha de honestidade.

    Recebe cadeias cruas, não linhas projetadas: as quatro contagens são sobre o
    universo inteiro, independentes da lista aberta e de qualquer filtro, para
    o cabeçalho continuar dizendo quanto existe enquanto o usuário estreita a
    busca. O agrupamento por secretaria e por setor demandante segue no
    cliente, a partir do universo sem filtro que a tela já busca.
    """
    return {
        "em_andamento": len(ativas_do_ciclo(cadeias)),
        "esquecidas": len(esquecidas_no_funil(cadeias)),
        "a_conferir": len(a_conferir(cadeias)),
        "sem_rastreio": sem_rastreio(cadeias),
    }


def _dias_entre(inicio, fim):
    """Dias fracionários entre duas datas do banco. None se alguma não lê.

    Fracionário porque a maioria das passagens fecha no mesmo dia: em dias
    inteiros, quase tudo viraria zero.
    """
    a, b = quando(inicio), quando(fim)
    if a is None or b is None:
        return None
    return max((b - a).total_seconds() / 86400.0, 0.0)


def passagens(eventos, id_assunto=None, por_par=None, por_nome=None, hoje=None):
    """Emparelha os eventos de etapa de um PA em passagens, com duração e faixa.

    O 1Doc grava evento, não permanência: uma linha `entrou` numa etapa e uma
    `saiu` da anterior, com o mesmo horário. Lido cru, o leitor tem que fazer a
    subtração de cabeça para saber onde o processo ficou preso — que é
    exatamente a pergunta da tela.

    A passagem ainda aberta é a etapa atual: conta até agora, e é a única sem
    `fim` no caso comum. Mas o 1Doc às vezes grava um `entrou` repetido na
    mesma etapa sem `saiu` no meio (25 dos 2.552 PAs do banco real têm esse
    padrão) — sem tratar, a passagem antiga ficava aberta para sempre, contada
    até hoje e colorida como gargalo num processo que já tinha saído dali.
    Reentrar prova que saiu; não sabemos quando, mas sabemos que foi até a
    reentrada, então o novo `entrou` fecha o anterior como teto: superestima
    o tempo na etapa, nunca subestima, e numa tela que busca gargalo errar
    para menos é o erro grave. Uma `saiu` sem `entrou` correspondente é
    ignorada: não dá para dizer quanto tempo durou algo cujo começo não foi
    registrado.
    """
    hoje = hoje or datetime.now()
    por_par = por_par or {}
    por_nome = por_nome or {}

    abertas, saida = {}, []
    for e in eventos:
        nome = e["etapa"]
        if e["tipo"] == "entrou":
            if nome in abertas:
                abertas[nome]["fim"] = e["data_hora"]
            p = {"etapa": nome, "setor": e["setor"] or "",
                 "usuario": e["usuario"] or "", "inicio": e["data_hora"],
                 "fim": None}
            abertas[nome] = p
            saida.append(p)
        elif e["tipo"] == "saiu" and nome in abertas:
            abertas.pop(nome)["fim"] = e["data_hora"]

    for p in saida:
        normal = por_par.get((id_assunto, p["etapa"]), por_nome.get(p["etapa"]))
        d = _dias_entre(p["inicio"], p["fim"] or hoje)
        excesso = _excesso(d, normal)
        p.update(dias=d, normal=normal, excesso=excesso, faixa=_faixa(excesso))
    return saida

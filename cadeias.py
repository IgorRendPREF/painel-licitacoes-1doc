# -*- coding: utf-8 -*-
"""Domínio das cadeias de contratação do 1Doc.

Uma contratação em Mafra não é um documento: é uma sequência de Processos
Administrativos com números próprios, ligados pelo campo `id_emissao_base`.
Este módulo monta essas cadeias e as classifica. Não sabe o que é HTML.
"""
import collections
import statistics
from datetime import datetime

# Ordem dos elos da cadeia. O `""` cobre PA de assunto fora da taxonomia.
ORDEM_ELO = {"instrucao": 0, "licitacao": 1, "contrato": 2, "execucao": 3, "": 9}

# Assuntos de contrato que ainda contam como ciclo de compra enquanto o contrato
# não entrou em vigência. Aditivo, apostilamento e rescisão são outro trabalho.
ASSUNTOS_CONTRATO_INICIAL = {"Gestão de Contratos e Atas", "Termo de Credenciamento"}

# "Execução" é estado permanente: contrato vigente, não fila parada.
ETAPA_CONTRATO_VIGENTE = "Execução"

# Na dispensa por valor a AF é emitida e assinada dentro do próprio PA, sem PA
# de contrato depois (caso do 5.508/2026): sair desta etapa é a compra feita.
# Voltar a uma das etapas de AF é outra AF pendente (vários fornecedores).
ETAPA_AF_ASSINADA = "Assinatura da AF"
ETAPAS_DE_AF = {"Emissão de Pré-Empenho", "Emissão de Empenho", ETAPA_AF_ASSINADA}

JANELA_ATIVA_PADRAO = 90


def quando(texto):
    """Data do banco -> datetime, ou None se ilegível.

    Um `datetime` já pronto passa direto (é o ramo de que `consulta.passagens`
    depende ao repassar `hoje`). O 1Doc já entregou data fora do formato, e
    nenhuma tela pode cair por isso. Regra de leitura de data deste módulo e de
    `consulta.py`; `1doc_painel.py` ainda tem cópia própria, não unificada aqui.
    """
    if isinstance(texto, datetime):
        return texto
    t = str(texto or "").strip()
    for fmt, corte in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(t[:corte], fmt)
        except ValueError:
            continue
    return None


def dias_desde(texto, hoje):
    """Dias inteiros entre `texto` e `hoje`. None se a data não for legível."""
    d = quando(texto)
    return max((hoje - d).days, 0) if d is not None else None


def escolher_ponta(membros):
    """O PA não finalizado mais avançado da cadeia, ou None se todos fecharam.

    Ordena por elo e desempata pela movimentação mais recente: uma cadeia pode ter
    dois PAs abertos no mesmo elo (credenciamento com vários termos, por exemplo).
    """
    abertos = [p for p in membros if (p.get("situacao") or "") != "Finalizado"]
    if not abertos:
        return None
    return sorted(
        abertos,
        key=lambda p: (ORDEM_ELO.get(p.get("elo") or "", 9),
                       p.get("ultima_movimentacao") or ""),
    )[-1]


def no_ciclo_de_compra(ponta):
    """A contratação ainda está no funil de compra (até assinar o contrato)?"""
    if ponta is None:
        return False
    if (ponta.get("elo") or "") in ("instrucao", "licitacao"):
        return True
    return (ponta.get("assunto_nome") in ASSUNTOS_CONTRATO_INICIAL
            and (ponta.get("etapa_atual") or "") != ETAPA_CONTRATO_VIGENTE)


def montar_cadeias(con):
    """Agrupa os PAs do banco em cadeias, seguindo id_emissao_base.

    Devolve uma lista de listas de dicts; a raiz de cada cadeia vem na posição 0.
    Um PA cujo pai não está no banco (23% dos casos, porque a raiz é anterior à
    janela coletada) vira raiz da própria cadeia.
    """
    pas = {}
    for r in con.execute("SELECT * FROM pa"):
        d = dict(r)
        if d.get("id_emissao"):
            pas[d["id_emissao"]] = d

    filhos = collections.defaultdict(list)
    for p in pas.values():
        base = p.get("id_emissao_base")
        if base and base in pas and base != p["id_emissao"]:
            filhos[base].append(p["id_emissao"])

    raizes = [p for p in pas.values()
              if not p.get("id_emissao_base") or p["id_emissao_base"] not in pas]

    vistos_global = set()
    resultado = []
    for raiz in sorted(raizes, key=lambda p: p["id_emissao"]):
        membros, fila, vistos = [], [raiz["id_emissao"]], set()
        while fila:
            i = fila.pop(0)
            if i in vistos:
                continue
            vistos.add(i)
            membros.append(pas[i])
            fila.extend(sorted(filhos.get(i, [])))
        vistos_global |= vistos
        resultado.append(membros)

    # Um ciclo puro (A->B->A) não tem raiz e ficaria de fora; recolhe o resto
    # para que nenhum PA suma da contagem.
    sobra = [i for i in sorted(pas) if i not in vistos_global]
    for i in sobra:
        if i in vistos_global:
            continue
        membros, fila, vistos = [], [i], set()
        while fila:
            j = fila.pop(0)
            if j in vistos:
                continue
            vistos.add(j)
            membros.append(pas[j])
            fila.extend(sorted(filhos.get(j, [])))
        vistos_global |= vistos
        resultado.append(membros)
    return resultado


def medianas_por_etapa(con, min_amostras=4, retornar_brutos=False):
    """Mediana de dias por (id_assunto, etapa), medida em passagens já encerradas.

    É a referência do que é "normal" naquela etapa. Só conta par entrou/saiu fechado;
    passagem ainda aberta não entra, senão a própria demora que queremos detectar
    contaminaria a referência. Em dias fracionários: medida em dias inteiros, a
    mediana viraria 0, porque a maioria das passagens fecha no mesmo dia.
    """
    duracoes = {}
    for r in con.execute("SELECT hash, id_assunto FROM pa"):
        abertas = {}
        for e in con.execute(
                "SELECT etapa, tipo, data_hora FROM etapa WHERE hash=? ORDER BY seq",
                (r["hash"],)):
            nome = e["etapa"]
            if e["tipo"] == "entrou":
                abertas[nome] = e["data_hora"]
            elif nome in abertas:
                ini, fim = abertas.pop(nome), e["data_hora"]
                try:
                    d0 = datetime.strptime(str(ini).strip()[:19], "%Y-%m-%d %H:%M:%S")
                    d1 = datetime.strptime(str(fim).strip()[:19], "%Y-%m-%d %H:%M:%S")
                except (ValueError, AttributeError):
                    continue
                duracoes.setdefault((r["id_assunto"], nome), []).append(
                    max((d1 - d0).total_seconds() / 86400.0, 0.0))

    por_par = {k: statistics.median(v) for k, v in duracoes.items()
               if len(v) >= min_amostras}
    por_nome = {}
    for (_, nome), v in duracoes.items():
        por_nome.setdefault(nome, []).extend(v)
    por_nome = {k: statistics.median(v) for k, v in por_nome.items()
                if len(v) >= min_amostras}
    if retornar_brutos:
        return por_par, por_nome, duracoes
    return por_par, por_nome


def _entradas_de_etapa(con):
    """(hash, etapa) -> data_hora da última entrada naquela etapa."""
    saida = {}
    for r in con.execute(
            "SELECT hash, etapa, MAX(data_hora) AS dh FROM etapa"
            " WHERE tipo='entrou' GROUP BY hash, etapa"):
        saida[(r["hash"], r["etapa"])] = r["dh"]
    return saida


def _afs_assinadas(con):
    """hash -> data (AAAA-MM-DD) da primeira saída de "Assinatura da AF"."""
    return {r["hash"]: r["dh"][:10] for r in con.execute(
        "SELECT hash, MIN(data_hora) AS dh FROM etapa WHERE tipo='saiu' AND etapa=?"
        " GROUP BY hash", (ETAPA_AF_ASSINADA,))}


def carregar(con, janela_ativa=JANELA_ATIVA_PADRAO, hoje=None):
    """Cadeias do banco, já com ponta, estado e atraso.

    É a única função que o painel precisa chamar.
    """
    hoje = hoje or datetime.now()
    por_par, por_nome = medianas_por_etapa(con)
    entradas = _entradas_de_etapa(con)
    afs = _afs_assinadas(con)
    ids_no_banco = {r["id_emissao"] for r in con.execute(
        "SELECT id_emissao FROM pa WHERE id_emissao IS NOT NULL")}

    saida = []
    for membros in montar_cadeias(con):
        raiz = membros[0]
        ponta = escolher_ponta(membros)
        af_em = min((afs[p["hash"]] for p in membros
                     if p.get("elo") in ("instrucao", "licitacao") and p.get("hash") in afs),
                    default=None)
        # Parcial: a raiz que montamos aponta para um pai que não temos, logo o
        # objeto e a secretaria exibidos vêm do meio da cadeia e podem enganar.
        base_raiz = raiz.get("id_emissao_base")
        parcial = bool(base_raiz) and base_raiz not in ids_no_banco

        if ponta is None:
            saida.append({
                "membros": membros, "raiz": raiz, "ponta": None, "parcial": parcial,
                "estado": "encerrada", "ciclo_compra": False, "af_assinada_em": af_em,
                "dias_sem_mover": None,
                "dias_na_etapa": None, "normal": None, "razao": None,
                "irmaos_no_elo": 0,
            })
            continue

        # A tramitação (evento com destino de setor) é o único sinal de vida
        # confiável: `ultima_movimentacao` inclui arquivamento de caixa, e
        # arquivar no 1Doc é ação do setor, não do processo — em 2026-08-17,
        # 25 das 116 linhas da lista operacional estavam ali por causa disso.
        # O `or` cobre o banco ainda não recoletado, em que a coluna é nula:
        # PA que nunca tramitou já grava a data de criação (ver `gravar_pa`),
        # então nulo significa só "linha velha". Ver spec 2026-08-17.
        quieto = dias_desde(ponta.get("ultima_tramitacao")
                            or ponta.get("ultima_movimentacao"), hoje)
        estado = "ativa" if (quieto is not None and quieto <= janela_ativa) else "dormente"

        etapa = ponta.get("etapa_atual")
        dias_na_etapa = dias_desde(entradas.get((ponta["hash"], etapa)), hoje) if etapa else None
        normal = None
        if etapa:
            normal = por_par.get((ponta.get("id_assunto"), etapa), por_nome.get(etapa))
        razao = (dias_na_etapa / max(normal, 0.5)
                 if dias_na_etapa is not None and normal is not None else None)

        elo_ponta = ponta.get("elo") or ""
        irmaos = sum(1 for p in membros
                     if p is not ponta
                     and (p.get("situacao") or "") != "Finalizado"
                     and (p.get("elo") or "") == elo_ponta)

        saida.append({
            "membros": membros, "raiz": raiz, "ponta": ponta, "parcial": parcial,
            "estado": estado, "af_assinada_em": af_em,
            "ciclo_compra": no_ciclo_de_compra(ponta) and not (
                ponta.get("hash") in afs and etapa not in ETAPAS_DE_AF),
            "dias_sem_mover": quieto, "dias_na_etapa": dias_na_etapa,
            "normal": normal, "razao": razao, "irmaos_no_elo": irmaos,
        })
    return saida

# -*- coding: utf-8 -*-
"""Endpoints de leitura. Traduzem HTTP; a regra está em consulta.py."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request

import acompanhamento
import consulta
from api import esquemas
from api.cadeia_busca import localizar

rotas = APIRouter(prefix="/api")


def _espelho(request: Request):
    return request.app.state.espelho


def _fora_do_arquivo(request, cadeias):
    """(vivas, arquivadas). Toda lista e todo contador partem de `vivas`:
    compra arquivada no painel não conta em número nenhum."""
    return consulta.separar_arquivadas(
        cadeias, acompanhamento.arquivos_por_pa(request.app.state.acompanhamento))


def _com_sinal(request, cadeias_ativas, linhas):
    """Marca as linhas cobradas que não andaram desde a cobrança.

    Uma consulta só para todas as linhas: por linha seriam 146 idas ao banco
    para trazer, quase sempre, nada.
    """
    por_pa = acompanhamento.anotacoes_por_pa(request.app.state.acompanhamento)
    hoje = datetime.now()
    por_id = {c["ponta"]["id_emissao"]: c for c in cadeias_ativas}
    for l in linhas:
        c = por_id.get(l["id"])
        if c is None:
            continue
        anot = [a for p in c["membros"]
                for a in por_pa.get(p.get("id_emissao"), [])]
        # Tramitação, não movimentação: arquivar a caixa depois da cobrança
        # não é o processo andar (mesmo critério de `cadeias.carregar`).
        ponta = c["ponta"]
        l["cobrado_ha"] = acompanhamento.cobrado_e_parado(
            anot, ponta.get("ultima_tramitacao") or ponta.get("ultima_movimentacao"), hoje)
    return linhas


@rotas.get("/coleta", response_model=esquemas.Coleta)
def coleta(request: Request):
    e = _espelho(request)
    info = e.info()
    return esquemas.Coleta(pronto=e.pronto(), coletado_em=info["coletado_em"],
                           cadeias=info["cadeias"],
                           manual=request.app.state.coletor.estado())


@rotas.get("/compras", response_model=esquemas.ListaCompras)
def compras(request: Request):
    """Todas as compras, já classificadas. O navegador recorta por período,
    fase, setor e o resto: os agregados da tela (régua, onde está parado,
    barra lateral) são cada um "o recorte menos um filtro", e no servidor
    isso viraria uma chamada por agregado."""
    e = _espelho(request)
    inicio = e.inicio()
    todas, arquivadas = _fora_do_arquivo(request, e.cadeias())
    alvo = [c for c in todas if consulta.e_compra(c)]
    linhas = [consulta.projetar(c, inicio) for c in alvo]
    _com_sinal(request, [c for c in alvo if consulta.situacao(c) == "andamento"], linhas)
    return esquemas.ListaCompras(linhas=consulta.ordenar_compras(linhas),
                                 conferir=len(consulta.a_conferir(todas)),
                                 arquivadas=len(arquivadas))


@rotas.get("/arquivadas", response_model=list[esquemas.LinhaArquivada])
def arquivadas(request: Request):
    """Compras arquivadas no painel, a mais recente primeiro."""
    e = _espelho(request)
    _, arq = _fora_do_arquivo(request, e.cadeias())
    arq.sort(key=lambda x: x[1]["em"], reverse=True)
    return [esquemas.LinhaArquivada(linha=consulta.projetar(c, e.inicio()), arquivamento=ev)
            for c, ev in arq]


def _com_quem(ponta):
    if ponta is None:
        return None
    return esquemas.ComQuem(
        setor=consulta._curto(ponta.get("setor_atual") or ponta.get("destino_setor")),
        pessoa=ponta.get("usuario_atual"), desde=ponta.get("ultima_tramitacao"),
        despacho_texto=ponta.get("despacho_texto"),
        despacho_autor=ponta.get("despacho_autor"), despacho_em=ponta.get("despacho_em"),
        despacho_privado=bool(ponta.get("despacho_privado")))


@rotas.get("/contratacoes", response_model=esquemas.ListaContratacoes)
def listar(request: Request, q: str = "", secretaria: str = "",
           setor_demandante: str = "", setor: str = "", so_atrasadas: bool = False,
           ano: str = "",
           lista: Literal["andamento", "esquecidas", "a_conferir"] = "andamento"):
    todas, _ = _fora_do_arquivo(request, _espelho(request).cadeias())
    universo = {"esquecidas": consulta.esquecidas_no_funil,
                "a_conferir": consulta.a_conferir}.get(
                    lista, consulta.ativas_do_ciclo)(todas)
    linhas = _com_sinal(request, universo, [consulta.para_linha(c) for c in universo])
    filtradas = consulta.filtrar(
        linhas, q=q, secretaria=secretaria, setor_demandante=setor_demandante,
        setor=setor, so_atrasadas=so_atrasadas, ano=ano)
    # O resumo conta o universo inteiro, não o filtrado nem a lista aberta: o
    # cabeçalho tem que continuar dizendo quanto existe dos três lados enquanto
    # o usuário estreita a busca.
    return esquemas.ListaContratacoes(
        resumo=consulta.resumo(todas),
        linhas=(consulta.ordenar(filtradas) if lista == "andamento"
                else consulta.ordenar_por_abandono(filtradas)),
    )


@rotas.get("/contratacoes/{id_emissao}", response_model=esquemas.Detalhe)
def detalhe(request: Request, id_emissao: int):
    e = _espelho(request)
    todas = e.cadeias()
    # Busca na cadeia inteira, não só nas ativas do ciclo: uma contratação
    # dormente (90 dias sem mexer) ou que chegou em Execução (o caminho
    # feliz) precisa continuar alcançável aqui, senão a anotação some da tela
    # junto com ela. `ativa_no_ciclo` abaixo é o que deixa a tela avisar.
    alvo = localizar(todas, id_emissao)
    if alvo is None:
        raise HTTPException(404, "Contratação não encontrada no período coletado.")
    # Não usa `consulta.ativas_do_ciclo`: aquele predicado também exige etapa
    # registrada (Tarefa 2), e o texto que a tela mostra quando este campo é
    # falso ("parada há muito tempo, ou já em Execução") não fala de etapa. A
    # cadeia ativa sem etapa é exatamente o caso que motivou o predicado por
    # complemento em `sem_rastreio` — aqui teria a mesma mentira: sairia do
    # acompanhamento ativo por um motivo que não é nenhum dos dois citados.
    ativa_no_ciclo = alvo["estado"] == "ativa" and alvo["ciclo_compra"]

    por_par, por_nome = e.medianas()
    membros = []
    for p in alvo["membros"]:
        # A consulta mora no espelho e o emparelhamento em consulta.py: esta
        # camada não conhece o schema do banco nem a regra de domínio.
        passagens = [esquemas.Passagem(**x) for x in consulta.passagens(
            e.etapas_de(p["hash"]), id_assunto=p.get("id_assunto"),
            por_par=por_par, por_nome=por_nome)]
        membros.append(esquemas.Membro(
            id_emissao=p.get("id_emissao"),
            id_emissao_base=p.get("id_emissao_base"),
            hash=p["hash"],
            pa=f"{p.get('num')}/{p.get('ano')}",
            assunto=p.get("assunto_nome") or "", elo=p.get("elo") or "",
            # Onde está agora; `destino_setor` é o destinatário original.
            situacao=p.get("situacao") or "",
            setor=p.get("setor_atual") or p.get("destino_setor") or "",
            etapa_atual=p.get("etapa_atual"),
            ultima_movimentacao=p.get("ultima_movimentacao"),
            passagens=passagens))

    eventos = consulta.eventos_de_arquivo(
        alvo, acompanhamento.arquivos_por_pa(request.app.state.acompanhamento))
    return esquemas.Detalhe(
        arquivada=consulta.arquivo_vigente(alvo, eventos),
        historico_arquivo=eventos,
        voltou_em=consulta.voltou_em(alvo, eventos),
        linha=consulta.projetar(alvo, e.inicio()),
        com_quem=_com_quem(alvo["ponta"]),
        membros=membros,
        parcial=alvo["parcial"],
        ativa_no_ciclo=ativa_no_ciclo,
        # Mesmo predicado do POST (consulta.aceita_registro), chamado, não
        # reimplementado: é o que permite a tela decidir se mostra o
        # formulário sem manter uma segunda cópia da regra.
        aceita_registro=consulta.aceita_registro(alvo),
        anotacoes=acompanhamento.anotacoes_de(
            request.app.state.acompanhamento,
            [p.get("id_emissao") for p in alvo["membros"]]),
    )

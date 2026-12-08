# -*- coding: utf-8 -*-
"""Endpoints de escrita. Só chega aqui quem tem sessão."""
from fastapi import APIRouter, Depends, HTTPException, Request

import acompanhamento
import consulta
from api import esquemas
from api.auth import usuario_logado
from api.cadeia_busca import localizar

rotas = APIRouter(prefix="/api")


def _cadeia_para_registro(request, id_emissao):
    """A cadeia de `id_emissao`, se ela aceita registro de acompanhamento.

    Busca no universo inteiro e aplica o predicado depois. Procurar dentro de
    uma lista já filtrada colapsa "não existe" e "não aceita" no mesmo 404 —
    era o que fazia a aba "Esquecidas" recusar registro alegando "não
    encontrada" sobre uma contratação que o usuário tinha acabado de abrir.
    """
    alvo = localizar(request.app.state.espelho.cadeias(), id_emissao)
    if alvo is None:
        raise HTTPException(404, "Contratação não encontrada no período coletado.")
    # Dormente não cai aqui: é uma "Esquecida", e decidir sobre ela é
    # justamente o que a aba pede.
    if not consulta.aceita_registro(alvo):
        raise HTTPException(409, "Esta contratação saiu do ciclo de compra: "
                                 "não há acompanhamento a registrar.")
    return alvo


def _vigente(request, cadeia):
    eventos = consulta.eventos_de_arquivo(
        cadeia, acompanhamento.arquivos_por_pa(request.app.state.acompanhamento))
    return consulta.arquivo_vigente(cadeia, eventos)


@rotas.post("/coleta/executar", status_code=202)
def executar_coleta(request: Request, usuario=Depends(usuario_logado)):
    recusa = request.app.state.coletor.iniciar()
    if recusa:
        raise HTTPException(409, recusa)
    acompanhamento.registrar_atividade(request.app.state.acompanhamento, usuario["id"], "coleta")


@rotas.post("/contratacoes/{id_emissao}/arquivar", status_code=201)
def arquivar(request: Request, id_emissao: int, dados: esquemas.NovoArquivo,
             usuario=Depends(usuario_logado)):
    cadeia = _cadeia_para_registro(request, id_emissao)
    if _vigente(request, cadeia):
        raise HTTPException(409, "Esta compra já está arquivada.")
    acompanhamento.registrar_arquivo(
        request.app.state.acompanhamento, cadeia["ponta"]["id_emissao"], "arquivar",
        usuario["id"], motivo=dados.motivo, texto=dados.texto)


@rotas.post("/contratacoes/{id_emissao}/desarquivar", status_code=204)
def desarquivar(request: Request, id_emissao: int, usuario=Depends(usuario_logado)):
    alvo = localizar(request.app.state.espelho.cadeias(), id_emissao)
    if alvo is None:
        raise HTTPException(404, "Contratação não encontrada no período coletado.")
    vigente = _vigente(request, alvo)
    if not vigente:
        raise HTTPException(409, "Esta compra não está arquivada.")
    # No mesmo PA do arquivamento: o histórico fica junto.
    acompanhamento.registrar_arquivo(
        request.app.state.acompanhamento, vigente["id_emissao"], "desarquivar", usuario["id"])


@rotas.post("/contratacoes/{id_emissao}/anotacoes",
            response_model=esquemas.Anotacao, status_code=201)
def anotar(request: Request, id_emissao: int, dados: esquemas.NovaAnotacao,
           usuario=Depends(usuario_logado)):
    cadeia = _cadeia_para_registro(request, id_emissao)

    con = request.app.state.acompanhamento
    novo_id = acompanhamento.registrar(
        con, id_emissao, dados.tipo, dados.texto, usuario["id"],
        quando=dados.quando,
        # Copiado agora de propósito: o registro tem que dizer quem foi cobrado
        # naquele momento, não quem está com o processo hoje.
        # Onde o processo está agora (última tramitação), não o destinatário
        # original do PA: é esse o setor que foi cobrado.
        destino=(cadeia["ponta"].get("setor_atual") or cadeia["ponta"].get("destino_setor")
                 if dados.tipo == "cobranca" else None))
    for a in acompanhamento.anotacoes_de(con, [id_emissao]):
        if a["id"] == novo_id:
            return a
    # A tela mostra este texto em vermelho (Decisão 3 da spec): não pode soar
    # como falha do registro, ou a reação óbvia é apertar "Gravar" de novo e
    # duplicar a anotação que já foi salva.
    raise HTTPException(500, "Anotação gravada. Recarregue a página para vê-la.")

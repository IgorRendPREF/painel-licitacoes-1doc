# -*- coding: utf-8 -*-
"""Administração: cadastro de usuários e registro de atividades. Só admin."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request

import acompanhamento
from api import esquemas
from api.auth import usuario_admin

rotas = APIRouter(prefix="/api/admin")


def _con(request):
    return request.app.state.acompanhamento


@rotas.get("/usuarios", response_model=list[esquemas.UsuarioAdmin])
def listar(request: Request):
    return acompanhamento.usuarios(_con(request))


@rotas.post("/usuarios", response_model=esquemas.UsuarioAdmin, status_code=201)
def criar(request: Request, dados: esquemas.NovoUsuario, admin=Depends(usuario_admin)):
    try:
        novo = acompanhamento.criar_usuario(_con(request), dados.login, dados.nome.strip(),
                                            dados.senha, admin=dados.admin, por=admin["id"])
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Já existe um usuário com o login '{dados.login}'.")
    return next(u for u in acompanhamento.usuarios(_con(request)) if u["id"] == novo)


@rotas.post("/usuarios/{usuario_id}/ativo", status_code=204)
def ativar(request: Request, usuario_id: int, dados: esquemas.Ativo,
           admin=Depends(usuario_admin)):
    if usuario_id == admin["id"] and not dados.ativo:
        raise HTTPException(409, "Você não pode desativar o próprio usuário.")
    if not acompanhamento.definir_ativo(_con(request), usuario_id, dados.ativo, admin["id"]):
        raise HTTPException(404, "Usuário não encontrado.")


@rotas.post("/usuarios/{usuario_id}/senha", status_code=204)
def senha(request: Request, usuario_id: int, dados: esquemas.NovaSenha,
          admin=Depends(usuario_admin)):
    u = next((u for u in acompanhamento.usuarios(_con(request)) if u["id"] == usuario_id), None)
    if u is None:
        raise HTTPException(404, "Usuário não encontrado.")
    acompanhamento.redefinir_senha(_con(request), u["login"], dados.senha, por=admin["id"])


@rotas.get("/atividades", response_model=list[esquemas.Atividade])
def atividades(request: Request, usuario_id: int | None = None):
    # PA e objeto vêm do espelho: o registro guarda só o id, que nunca muda.
    pas = {}
    for c in request.app.state.espelho.cadeias():
        for m in c["membros"]:
            pas[m.get("id_emissao")] = (f"{m.get('num')}/{m.get('ano')}",
                                       c["raiz"].get("objeto") or "")
    saida = []
    for a in acompanhamento.atividades(_con(request), usuario_id):
        pa, objeto = pas.get(a["id_emissao"], (None, None))
        saida.append({**a, "pa": pa, "objeto": objeto})
    return saida

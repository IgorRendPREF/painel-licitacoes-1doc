# -*- coding: utf-8 -*-
"""Sessão e login.

Numa rede interna de prefeitura qualquer máquina alcança o servidor. Sem senha,
qualquer pessoa registraria cobrança no nome do Secretário, e essa anotação pode
virar assunto político. Toda a API exige sessão, leitura inclusive: o detalhe
de uma contratação carrega o texto de anotações (quem cobrou, o que disse, o
setor cobrado), que é justamente o dado que a autenticação existe para
proteger. Só ficam fora `/api/login`, `/api/logout` e `/api/eu`.
"""
import threading
import time

from fastapi import APIRouter, HTTPException, Request, Response

import acompanhamento
from api import esquemas

rotas = APIRouter(prefix="/api")

# Limite de tentativas por IP: senha fraca em rede interna cai em força bruta
# em minutos. Cinco erros fecham a porta por quinze minutos.
_MAX_ERROS = 5
_JANELA = 900
_erros: dict[str, list[float]] = {}
_lock = threading.Lock()


def _bloqueado_e_registra_tentativa(ip):
    """Atômico de propósito: `hashlib.scrypt` libera o GIL pelos ~450ms que
    `acompanhamento.autenticar` leva, então a rota (síncrona, no pool de
    threads do FastAPI) pode ter várias tentativas do mesmo IP em voo ao
    mesmo tempo. Se o registro da tentativa só acontecesse depois da
    verificação (como era antes), todas essas tentativas concorrentes leriam
    a mesma contagem antiga antes de qualquer uma escrever a sua — o limite
    de 5 por 15 minutos virava, na prática, "tamanho do pool de threads" por
    15 minutos, exatamente o que o limite existe para evitar.

    Por isso o registro é otimista e acontece aqui, ANTES da verificação de
    senha: sob o lock, lê a contagem vigente e já grava esta tentativa como
    ocupando uma vaga, tudo como uma operação só. A quinta tentativa
    concorrente enxerga as quatro anteriores mesmo que nenhuma delas tenha
    terminado de verificar a senha ainda. Login bem-sucedido limpa o
    histórico do IP depois (`_erros.pop`), então tentativas legítimas
    concorrentes (ex.: rede com NAT) não ficam penalizadas depois do sucesso.
    """
    with _lock:
        agora = time.time()
        tentativas = [t for t in _erros.get(ip, []) if agora - t < _JANELA]
        if len(tentativas) >= _MAX_ERROS:
            _erros[ip] = tentativas
            return True
        tentativas.append(agora)
        _erros[ip] = tentativas
        return False


def _limpar(ip):
    with _lock:
        _erros.pop(ip, None)


def usuario_logado(request: Request):
    """Dependência das rotas de leitura e escrita. Levanta 401 sem sessão.

    Reconsulta o banco a cada requisição (chave primária, custo desprezível)
    em vez de confiar cegamente no que o cookie assinado guarda. Sem isso,
    `UPDATE usuario SET ativo=0` — o jeito documentado de tirar acesso de
    alguém — não surtia efeito enquanto a sessão de 8h durasse, e reiniciar o
    servidor também não ajudava, porque `CHAVE_SESSAO` é fixa de propósito.
    """
    u = request.session.get("usuario")
    if not u:
        raise HTTPException(401, "Faça login para registrar.")
    atual = acompanhamento.usuario_ativo(request.app.state.acompanhamento, u["id"])
    if atual is None:
        raise HTTPException(401, "Sessão inválida. Faça login novamente.")
    return atual


def usuario_admin(request: Request):
    """Como `usuario_logado`, e 403 para quem não é administrador. Relê o
    banco a cada requisição: tirar o admin de alguém vale na hora."""
    u = usuario_logado(request)
    if not u["admin"]:
        raise HTTPException(403, "Só administradores.")
    return u


@rotas.post("/login", response_model=esquemas.Usuario)
def login(request: Request, dados: esquemas.Credenciais):
    # request.client é None em alguns testes e clientes sem transporte de
    # rede (ex.: TestClient in-process); "?" agrupa esses casos num balde só
    # em vez de deixá-los passar sem limite de tentativas.
    ip = request.client.host if request.client else "?"
    if _bloqueado_e_registra_tentativa(ip):
        raise HTTPException(429, "Tentativas demais. Aguarde quinze minutos.")
    u = acompanhamento.autenticar(request.app.state.acompanhamento,
                                  dados.login, dados.senha)
    if u is None:
        # Mensagem única de propósito: distinguir "não existe" de "errada"
        # entregaria quais logins são válidos. (`acompanhamento.autenticar`
        # também gasta o mesmo tempo nos dois casos, pelo mesmo motivo.)
        raise HTTPException(401, "Credenciais inválidas.")
    _limpar(ip)
    request.session["usuario"] = u
    # Com `admin`, que a tela usa para mostrar a Administração.
    return acompanhamento.usuario_ativo(request.app.state.acompanhamento, u["id"])


@rotas.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()
    return Response(status_code=204)


@rotas.get("/eu", response_model=esquemas.Usuario)
def eu(request: Request):
    return usuario_logado(request)

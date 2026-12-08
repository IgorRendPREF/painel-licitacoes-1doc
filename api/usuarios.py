# -*- coding: utf-8 -*-
"""Cria e lista usuários pela linha de comando.

    python -m api.usuarios criar igor "Igor Macedo" [--admin]
    python -m api.usuarios senha igor
    python -m api.usuarios listar

Não há auto-cadastro: são poucas pessoas conhecidas, e um formulário de
cadastro aberto numa rede interna é porta de entrada, não conveniência.
"""
import argparse
import getpass
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAMINHO = os.path.join(BASE_DIR, "acompanhamento.db")


def _ler_senha_confirmada():
    senha = getpass.getpass("Senha: ")
    if len(senha) < 8:
        raise SystemExit("Senha curta demais: mínimo de 8 caracteres.")
    if senha != getpass.getpass("Confirme: "):
        raise SystemExit("As senhas não conferem.")
    return senha


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("criar")
    c.add_argument("login")
    c.add_argument("nome")
    c.add_argument("--admin", action="store_true", help="cria como administrador")
    s = sub.add_parser("senha")
    s.add_argument("login")
    sub.add_parser("listar")
    a = p.parse_args()

    con = sqlite3.connect(CAMINHO)
    con.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(con)

    if a.cmd == "criar":
        senha = _ler_senha_confirmada()
        try:
            acompanhamento.criar_usuario(con, a.login, a.nome, senha, admin=a.admin)
        except sqlite3.IntegrityError:
            raise SystemExit(f"Já existe um usuário com o login '{a.login}'.")
        print(f"Usuário {a.login} criado.")
    elif a.cmd == "senha":
        senha = _ler_senha_confirmada()
        if not acompanhamento.redefinir_senha(con, a.login, senha):
            raise SystemExit(f"Não existe usuário com o login '{a.login}'.")
        print(f"Senha de {a.login} redefinida.")
    else:
        for r in con.execute("SELECT login, nome, ativo, criado_em FROM usuario"):
            estado = "ativo" if r["ativo"] else "inativo"
            print(f"{r['login']:20s} {r['nome']:30s} {estado}  {r['criado_em']}")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""Gera o pacote do painel para subir num servidor Linux.

    python deploy/empacotar.py               # primeira instalação: já configurado
    python deploy/empacotar.py --sem-dados   # só o programa (atualização)

O pacote de primeira instalação leva, além do programa: o .env pronto (chave
do 1Doc copiada do env.txt e uma CHAVE_SESSAO nova), o cadeias.db e um
acompanhamento.db só com o usuário admin (hash copiado do banco local).
**Tem credencial dentro: trate o arquivo como senha.** Extrair por cima de uma
instalação em uso sobrescreve .env e usuários; para atualizar use --sem-dados.

Rode `npm run build` em web/ antes: o pacote leva o web/dist como está.
Nunca entram: testes, código-fonte da tela, estudos e a TV (1doc_painel.py).
"""
import argparse
import glob
import io
import os
import re
import secrets
import sqlite3
import sys
import tarfile
import tempfile
import time
from datetime import date

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA = "painel-1doc"
PROGRAMA = ["acompanhamento.py", "cadeias.py", "consulta.py", "espelho.py",
            "coleta_manual.py", "1doc_cadeia_licitacao.py", "requirements.txt", "coletar.sh"]
# Texto que vai para Linux com fim de linha LF, seja qual for o do Windows.
TEXTO = (".sh", ".py", ".md", ".txt", ".example")


def adicionar_bytes(tar, dados, destino, mode=0o644, mtime=None):
    info = tarfile.TarInfo(f"{PASTA}/{destino}")
    info.size, info.mode = len(dados), mode
    info.mtime = int(mtime or time.time())
    tar.addfile(info, io.BytesIO(dados))


def adicionar(tar, origem, destino, executavel=False):
    with open(origem, "rb") as f:
        dados = f.read()
    if destino.endswith(TEXTO):
        dados = dados.replace(b"\r\n", b"\n")
    adicionar_bytes(tar, dados, destino, 0o755 if executavel else 0o644,
                    os.path.getmtime(origem))


def chave_do_1doc():
    """A mesma regra de `carregar_env` da coleta: a primeira ONEDOC_API_KEY
    que não esteja comentada."""
    with open(os.path.join(RAIZ, "env.txt"), encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if not linha.startswith("#") and linha.partition("=")[0].strip() == "ONEDOC_API_KEY":
                return linha.partition("=")[2].strip()
    sys.exit("ONEDOC_API_KEY não encontrada no env.txt.")


def env_pronto():
    """O .env de deploy/.env.example com a chave do 1Doc e uma sessão nova."""
    with open(os.path.join(RAIZ, "deploy", ".env.example"), encoding="utf-8") as f:
        texto = f.read().replace("\r\n", "\n")
    for nome, valor in (("CHAVE_SESSAO", secrets.token_hex(32)),
                        ("ONEDOC_API_KEY", chave_do_1doc())):
        texto = re.sub(rf"^{nome}=.*$", lambda _: f"{nome}={valor}", texto, flags=re.M)
    return texto.encode("utf-8")


def banco_so_com_admin(destino):
    """acompanhamento.db novo com apenas o admin do banco local (mesmo hash de
    senha), sem anotações nem atividades."""
    sys.path.insert(0, RAIZ)
    import acompanhamento
    real = sqlite3.connect(os.path.join(RAIZ, "acompanhamento.db"))
    admin = real.execute("SELECT login, nome, senha_hash, ativo, criado_em FROM usuario"
                         " WHERE login='admin'").fetchone()
    real.close()
    if admin is None:
        sys.exit("O acompanhamento.db local não tem o usuário admin.")
    con = sqlite3.connect(destino)
    con.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(con)
    con.execute("INSERT INTO usuario (login, nome, senha_hash, ativo, criado_em, admin)"
                " VALUES (?,?,?,?,?,1)", admin)
    con.commit()
    con.close()


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-dados", action="store_true",
                   help="só o programa: sem .env, bancos nem credenciais")
    p.add_argument("--saida", default=os.path.join(RAIZ, "dist-linux"))
    a = p.parse_args()

    if not os.path.isfile(os.path.join(RAIZ, "web", "dist", "index.html")):
        sys.exit("web/dist não existe. Rode `npm run build` dentro de web/.")
    os.makedirs(a.saida, exist_ok=True)
    caminho = os.path.join(a.saida, f"painel-1doc-{date.today():%Y%m%d}"
                           f"{'-sem-dados' if a.sem_dados else ''}.tar.gz")

    with tarfile.open(caminho, "w:gz") as tar:
        for nome in PROGRAMA:
            adicionar(tar, os.path.join(RAIZ, nome), nome, executavel=nome.endswith(".sh"))
        for f in sorted(glob.glob(os.path.join(RAIZ, "api", "*.py"))):
            adicionar(tar, f, f"api/{os.path.basename(f)}")
        for pasta, _, arquivos in os.walk(os.path.join(RAIZ, "web", "dist")):
            for nome in sorted(arquivos):
                f = os.path.join(pasta, nome)
                adicionar(tar, f, os.path.relpath(f, RAIZ).replace(os.sep, "/"))
        for f in sorted(glob.glob(os.path.join(RAIZ, "deploy", "*"), recursive=False)
                        + [os.path.join(RAIZ, "deploy", ".env.example")]):
            n = os.path.basename(f)
            if n != "empacotar.py" and os.path.isfile(f):
                adicionar(tar, f, n, executavel=n.endswith(".sh"))
        if not a.sem_dados:
            adicionar_bytes(tar, env_pronto(), ".env", mode=0o600)
            with tempfile.TemporaryDirectory() as tmp:
                # Cópia pela API do SQLite: consistente mesmo com o painel no ar (WAL).
                copia = os.path.join(tmp, "cadeias.db")
                origem = sqlite3.connect(os.path.join(RAIZ, "cadeias.db"))
                destino = sqlite3.connect(copia)
                origem.backup(destino)
                destino.close(), origem.close()
                adicionar(tar, copia, "cadeias.db")
                novo = os.path.join(tmp, "acompanhamento.db")
                banco_so_com_admin(novo)
                adicionar(tar, novo, "acompanhamento.db")

    print(f"{caminho}  ({os.path.getsize(caminho) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()

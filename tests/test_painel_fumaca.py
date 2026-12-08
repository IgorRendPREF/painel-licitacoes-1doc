"""Gera o painel a partir do banco real e confere invariantes do HTML.

`1doc_painel.py` começa com dígito e não é importável; por subprocesso também se
testa o caminho de verdade, incluindo os argumentos de linha de comando.
"""
import os
import re
import subprocess
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(RAIZ, "cadeias.db")

pytestmark = pytest.mark.skipif(
    not os.path.exists(DB), reason="cadeias.db não existe neste checkout")


def gerar(tmp_path, *extra):
    saida = tmp_path / "painel.html"
    # O relatório do painel tem acento e o console do Windows é cp1252: sem forçar
    # UTF-8 no filho, a leitura do pipe estoura em UnicodeDecodeError.
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run(
        [sys.executable, "1doc_painel.py", "--saida", str(saida), "--linhas", "16",
         *extra],
        cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr
    return saida.read_text(encoding="utf-8")


def test_painel_e_autocontido(tmp_path):
    html = gerar(tmp_path)
    externos = re.findall(r'(?:src|href)="(https?://[^"]+)"', html)
    assert externos == []


def test_painel_tem_a_tela_de_compras_e_a_de_fluxo(tmp_path):
    html = gerar(tmp_path)
    assert 'data-nome="Compras em andamento"' in html
    assert 'data-nome="Visão do fluxo"' in html


def test_nenhuma_pagina_passa_do_limite_de_linhas(tmp_path):
    html = gerar(tmp_path)
    for corpo in re.findall(r"<tbody>(.*?)</tbody>", html, re.S):
        assert corpo.count("<tr>") <= 16


def test_respeita_movimento_reduzido(tmp_path):
    assert "prefers-reduced-motion" in gerar(tmp_path)


def test_o_relogio_existe_em_todas_as_telas(tmp_path):
    """Com id em vez de classe, só a primeira página marcaria a hora."""
    html = gerar(tmp_path)
    assert html.count('id="relogio"') == 0
    assert html.count('class="relogio"') == html.count('<section class="tela"')


def test_cada_tela_declara_a_propria_duracao(tmp_path):
    html = gerar(tmp_path)
    duracoes = re.findall(r'data-dura="(\d+)"', html)
    assert len(duracoes) == html.count('<section class="tela"')
    assert duracoes[-1] != duracoes[0]   # o fluxo fica mais tempo que uma página


def test_janela_ativa_menor_produz_menos_paginas(tmp_path):
    """A flag existe para ajustar o recorte sem editar código."""
    def n_paginas(*extra):
        return gerar(tmp_path, *extra).count('data-nome="Compras em andamento"')

    assert n_paginas("--janela-ativa", "30") < n_paginas("--janela-ativa", "90")

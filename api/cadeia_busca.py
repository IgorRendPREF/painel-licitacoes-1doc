# -*- coding: utf-8 -*-
"""Achar a cadeia que contém um `id_emissao`, num escopo escolhido pelo chamador.

Existia duplicado em rotas_contratacoes.py e rotas_anotacoes.py. Consolidado
aqui porque o Critical 1 da revisão final precisa que a leitura procure em
`e.cadeias()` inteiro (a anotação não pode sumir quando a contratação sai do
ciclo ativo). A escrita também procura no mesmo universo inteiro e aplica seu
próprio predicado depois (em `_cadeia_para_registro`, rotas_anotacoes.py): só
assim dá pra distinguir "não existe" (404) de "existe mas não aceita" (409) —
anotar cobrança em contratação encerrada ou fora do ciclo continua sem
sentido, mas dizer isso com 404 escondia a contratação da tela onde ela
estava sendo mostrada.
"""


def localizar(cadeias, id_emissao):
    for c in cadeias:
        if any(p.get("id_emissao") == id_emissao for p in c["membros"]):
            return c
    return None

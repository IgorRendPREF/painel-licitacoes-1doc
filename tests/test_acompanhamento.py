import os
import sqlite3
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento

HOJE = datetime(2026, 7, 28, 12, 0, 0)


@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(c)
    return c


def test_usuario_autentica_com_a_senha_certa(con):
    acompanhamento.criar_usuario(con, "igor", "Igor Macedo", "senha-boa")
    u = acompanhamento.autenticar(con, "igor", "senha-boa")
    assert u["nome"] == "Igor Macedo"


def test_usuario_nao_autentica_com_a_senha_errada(con):
    acompanhamento.criar_usuario(con, "igor", "Igor", "senha-boa")
    assert acompanhamento.autenticar(con, "igor", "senha-ruim") is None
    assert acompanhamento.autenticar(con, "ninguem", "senha-boa") is None


def test_senha_nao_fica_em_texto_puro(con):
    acompanhamento.criar_usuario(con, "igor", "Igor", "senha-boa")
    guardado = con.execute("SELECT senha_hash FROM usuario").fetchone()[0]
    assert "senha-boa" not in guardado


def test_formato_do_hash_guarda_os_parametros_do_scrypt(con):
    acompanhamento.criar_usuario(con, "igor", "Igor", "senha-boa")
    guardado = con.execute("SELECT senha_hash FROM usuario").fetchone()[0]
    partes = guardado.split("$")
    assert partes[0] == "scrypt"
    assert len(partes) == 6
    n, r, p, sal_hex, dk_hex = partes[1:]
    assert (int(n), int(r), int(p)) == (acompanhamento._N, acompanhamento._R,
                                         acompanhamento._P)
    bytes.fromhex(sal_hex)
    bytes.fromhex(dk_hex)


def test_confere_recusa_formatos_malformados_em_vez_de_estourar():
    for guardado in (
        "",
        "sem-cifrao-nenhum",
        "scrypt$so$quatro$campos",
        "scrypt$16384$8$1$sal-nao-hexadecimal$" + "aa" * 32,
        "scrypt$16384$8$1$" + "aa" * 16 + "$derivado-nao-hexadecimal",
        None,
    ):
        assert acompanhamento._confere("qualquer-senha", guardado) is False


def test_confere_recusa_n_r_p_que_sao_inteiros_mas_o_scrypt_rejeita():
    # Estes N/r/p passam no `int(...)`, mas o hashlib.scrypt levanta em cima
    # deles: ValueError (N que nao e potencia de 2, N ou r zero), TypeError
    # (N negativo) ou OverflowError (N grande demais para C long). E a mesma
    # falha do Important 1, reaberta pela chamada nova a `_derivar` que a
    # correcao do Important 3 introduziu dentro de `_confere`.
    sal = "aa" * 16
    dk = "bb" * 32
    for n, r, p in (
        (3, 8, 1),          # N nao e potencia de 2
        (0, 8, 1),          # N zero
        (-16384, 8, 1),     # N negativo
        (16384, 0, 1),      # r zero
        (16384, 8, 0),      # p zero
        (2 ** 40, 8, 1),    # N grande demais
    ):
        guardado = f"scrypt${n}${r}${p}${sal}${dk}"
        assert acompanhamento._confere("qualquer-senha", guardado) is False


def test_login_repetido_e_recusado(con):
    acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    with pytest.raises(sqlite3.IntegrityError):
        acompanhamento.criar_usuario(con, "igor", "Outro", "y")


def test_usuario_inativo_nao_autentica(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    con.execute("UPDATE usuario SET ativo=0 WHERE id=?", (uid,))
    assert acompanhamento.autenticar(con, "igor", "x") is None


def test_registrar_e_listar_anotacao_do_pa(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 4163, "cobranca", "liguei para a Procuradoria",
                             uid, quando="2026-07-20", destino="PMM-ADV-ADM - Proc")
    acompanhamento.registrar(con, 4163, "observacao", "esperando parecer", uid)
    a = acompanhamento.anotacoes_de(con, [4163])
    assert len(a) == 2
    assert a[0]["autor"] == "Igor"
    assert {x["tipo"] for x in a} == {"cobranca", "observacao"}


def test_anotacao_e_por_pa_e_agrega_a_cadeia_inteira(con):
    # A cadeia tem três PAs; a anotação foi feita em dois deles. Prender a
    # anotação à cadeia a prenderia a um objeto que muda quando o pai é coletado.
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 100, "observacao", "na instrução", uid)
    acompanhamento.registrar(con, 300, "cobranca", "cobrei", uid)
    assert len(acompanhamento.anotacoes_de(con, [100, 200, 300])) == 2


def test_tipo_invalido_e_recusado(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    with pytest.raises(sqlite3.IntegrityError):
        acompanhamento.registrar(con, 1, "bilhete", "x", uid)


def test_ultima_cobranca_ignora_observacao(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "cobranca", "primeira", uid, quando="2026-07-01")
    acompanhamento.registrar(con, 1, "observacao", "nota", uid, quando="2026-07-25")
    acompanhamento.registrar(con, 1, "cobranca", "segunda", uid, quando="2026-07-10")
    assert acompanhamento.ultima_cobranca(con, [1])["quando"] == "2026-07-10"


def test_anotacoes_por_pa_agrupa_tudo_numa_consulta_so(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 100, "observacao", "a", uid)
    acompanhamento.registrar(con, 100, "cobranca", "b", uid)
    acompanhamento.registrar(con, 300, "cobranca", "c", uid)
    por_pa = acompanhamento.anotacoes_por_pa(con)
    assert sorted(por_pa) == [100, 300]
    assert len(por_pa[100]) == 2
    assert por_pa[100][0]["autor"] == "Igor"


def test_anotacao_sobrevive_ao_autor_ser_apagado(con):
    """Regressão do Important 3 da revisão final: sem senha esquecida
    resolvida por `redefinir_senha`, o caminho natural era apagar e recriar
    o usuário; com `PRAGMA foreign_keys` desligado, o INNER JOIN antigo fazia
    as anotações desse autor sumirem de toda tela em silêncio."""
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "observacao", "nota", uid)
    con.execute("DELETE FROM usuario WHERE id=?", (uid,))
    con.commit()
    a = acompanhamento.anotacoes_de(con, [1])
    assert len(a) == 1
    assert a[0]["autor"] == "Usuário removido"
    assert acompanhamento.anotacoes_por_pa(con)[1][0]["autor"] == "Usuário removido"


def test_redefinir_senha_troca_o_hash_e_preserva_o_login(con):
    acompanhamento.criar_usuario(con, "igor", "Igor", "senha-velha")
    assert acompanhamento.redefinir_senha(con, "igor", "senha-nova")
    assert acompanhamento.autenticar(con, "igor", "senha-velha") is None
    assert acompanhamento.autenticar(con, "igor", "senha-nova")["login"] == "igor"


def test_redefinir_senha_de_login_inexistente_devolve_false(con):
    assert acompanhamento.redefinir_senha(con, "ninguem", "qualquer-coisa") is False


def test_usuario_ativo_devolve_none_para_desativado_ou_inexistente(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    assert acompanhamento.usuario_ativo(con, uid)["login"] == "igor"
    con.execute("UPDATE usuario SET ativo=0 WHERE id=?", (uid,))
    assert acompanhamento.usuario_ativo(con, uid) is None
    assert acompanhamento.usuario_ativo(con, uid + 999) is None


def test_anotacoes_por_pa_com_banco_vazio(con):
    assert acompanhamento.anotacoes_por_pa(con) == {}


def test_cobrado_e_parado_conta_os_dias_desde_a_cobranca(con):
    """O caso grave: cobrado e, ainda assim, sem se mexer desde então."""
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "cobranca", "cobrei", uid, quando="2026-07-08")
    a = acompanhamento.anotacoes_de(con, [1])
    assert acompanhamento.cobrado_e_parado(a, "2026-07-01 10:00:00", HOJE) == 20


def test_cobrado_mas_andou_depois_nao_e_caso_grave(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "cobranca", "cobrei", uid, quando="2026-07-08")
    a = acompanhamento.anotacoes_de(con, [1])
    assert acompanhamento.cobrado_e_parado(a, "2026-07-20 10:00:00", HOJE) is None


def test_sem_cobranca_nao_e_caso_grave(con):
    assert acompanhamento.cobrado_e_parado([], "2026-07-01 10:00:00", HOJE) is None


def test_cobrado_e_parado_usa_a_cobranca_mais_recente(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "cobranca", "primeira", uid, quando="2026-07-01")
    acompanhamento.registrar(con, 1, "cobranca", "segunda", uid, quando="2026-07-15")
    a = acompanhamento.anotacoes_de(con, [1])
    # Se usasse a primeira cobrança (07-01), o processo teria andado depois
    # dela (movimentação em 07-10) e o resultado seria None.
    assert acompanhamento.cobrado_e_parado(a, "2026-07-10 10:00:00", HOJE) == 13


def test_cobrado_e_parado_com_cobranca_e_movimentacao_no_mesmo_dia(con):
    """Limitação de granularidade documentada no docstring: a comparação
    trunca em dia, então cobrança e movimentação no mesmo dia contam como
    parado, mesmo que a movimentação tenha vindo depois, na mesma data."""
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "cobranca", "cobrei", uid, quando="2026-07-10")
    a = acompanhamento.anotacoes_de(con, [1])
    assert acompanhamento.cobrado_e_parado(a, "2026-07-10 23:59:00", HOJE) == 18

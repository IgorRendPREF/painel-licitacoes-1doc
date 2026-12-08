import os
import sqlite3
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import espelho
from test_cadeias import DDL_TESTE


def banco_em_arquivo(tmp_path, n=2):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    for i in range(1, n + 1):
        con.execute(
            "INSERT INTO pa (hash, id_emissao, num, ano, id_assunto, assunto_nome,"
            " elo, objeto, data, origem_setor, destino_setor, situacao,"
            " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"H{i}", i, i, 2026, 44068, "Requisição de Compra", "instrucao",
             "obj", "2026-01-01", "SEC - Secretaria", "PMM-SADM-X - Setor",
             "Recebido", 0, "Análise", "2026-07-20 10:00:00", "2026-07-28 00:00:00"))
    con.commit()
    con.close()
    return caminho


def test_garantir_wal_liga_o_modo_wal(tmp_path):
    caminho = banco_em_arquivo(tmp_path)
    assert espelho.garantir_wal(caminho) == "wal"


def test_espelho_le_as_cadeias(tmp_path):
    e = espelho.Espelho(banco_em_arquivo(tmp_path, n=3))
    assert len(e.cadeias()) == 3


def test_espelho_nao_relê_enquanto_o_arquivo_nao_muda(tmp_path):
    e = espelho.Espelho(banco_em_arquivo(tmp_path))
    e.cadeias()
    primeira = e.info()["recarregado_em"]
    e.cadeias()
    assert e.info()["recarregado_em"] == primeira


def test_garantir_wal_nao_cria_banco_fantasma(tmp_path):
    """sqlite3.connect criaria o arquivo vazio, e aí pronto() mentiria: diria que
    está tudo bem enquanto a primeira consulta estoura com "no such table: pa".
    É o que aconteceria em todo primeiro deploy."""
    caminho = str(tmp_path / "ainda_nao_existe.db")
    assert espelho.garantir_wal(caminho) == "ausente"
    assert not os.path.exists(caminho)
    assert espelho.Espelho(caminho).pronto() is False


def test_espelho_relê_quando_o_coletor_mexe_no_arquivo(tmp_path):
    """Em WAL, que é o modo que a aplicação liga: a escrita vai para o arquivo
    -wal e o mtime do principal não muda. Se a invalidação olhasse o mtime, este
    teste falharia, e em produção o cache serviria dado velho em silêncio."""
    caminho = banco_em_arquivo(tmp_path, n=1)
    assert espelho.garantir_wal(caminho) == "wal"
    e = espelho.Espelho(caminho)
    assert len(e.cadeias()) == 1

    time.sleep(0.01)
    con = sqlite3.connect(caminho)
    con.execute(
        "INSERT INTO pa (hash, id_emissao, num, ano, id_assunto, assunto_nome,"
        " elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES ('H9',9,9,2026,44068,'Requisição de Compra','instrucao','obj',"
        " '2026-01-01','SEC - S','PMM-SADM-X - S','Recebido',0,'Análise',"
        " '2026-07-20 10:00:00','2026-07-28 00:00:00')")
    con.commit()
    con.close()

    assert len(e.cadeias()) == 2


def test_espelho_nao_escreve_no_banco(tmp_path):
    e = espelho.Espelho(banco_em_arquivo(tmp_path))
    e.cadeias()
    with pytest.raises(sqlite3.OperationalError):
        e.conexao().execute("DELETE FROM pa")


def test_espelho_sem_arquivo_nao_estoura(tmp_path):
    e = espelho.Espelho(str(tmp_path / "nao_existe.db"))
    assert e.pronto() is False
    assert e.cadeias() == []


def test_etapas_de_devolve_a_trilha_na_ordem(tmp_path):
    caminho = banco_em_arquivo(tmp_path, n=1)
    con = sqlite3.connect(caminho)
    con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
                " VALUES ('H1',1,'Análise','saiu','2026-07-21 10:00:00','X','Y')")
    con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
                " VALUES ('H1',0,'Análise','entrou','2026-07-20 10:00:00','X','Y')")
    con.commit()
    con.close()

    e = espelho.Espelho(caminho)
    etapas = e.etapas_de("H1")
    assert [r["seq"] for r in etapas] == [0, 1]
    assert etapas[0]["etapa"] == "Análise"


def test_etapas_de_pa_sem_etapa_devolve_lista_vazia(tmp_path):
    # 644 dos 3196 PAs do banco real não têm nenhuma linha de etapa: não é
    # borda exótica, é caso comum que não pode estourar.
    e = espelho.Espelho(banco_em_arquivo(tmp_path, n=1))
    assert e.etapas_de("H1") == []


def test_cadeias_sob_threads_simultaneas_nao_corrompe_a_conexao(tmp_path):
    """O navegador pede /api/coleta e /api/contratacoes juntos no primeiro
    carregamento. As duas caem em threads diferentes do pool do servidor, veem o
    cache frio, e chamam carregar() na MESMA conexao sqlite. Sem lock, a conexao
    estoura com "bad parameter or other API misuse" e a tela mostra que nao foi
    possivel saber da coleta. Acontecia em toda subida, e nenhum teste pegava
    porque testes rodam em sequencia.
    """
    import threading

    e = espelho.Espelho(banco_em_arquivo(tmp_path, n=3))
    erros = []
    barreira = threading.Barrier(8)

    def alvo():
        barreira.wait()
        try:
            assert len(e.cadeias()) == 3
        except Exception as exc:
            erros.append(f"{type(exc).__name__}: {exc}")

    fios = [threading.Thread(target=alvo) for _ in range(8)]
    for f in fios:
        f.start()
    for f in fios:
        f.join()
    assert erros == []


def test_medianas_ficam_em_cache(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    for i in range(4):
        con.execute("INSERT INTO pa (hash, id_emissao, num, ano, id_assunto,"
                    " assunto_nome, elo, situacao) VALUES (?,?,?,?,?,?,?,?)",
                    (f"H{i}", i + 1, i + 1, 2026, 44068, "Requisição de Compra",
                     "instrucao", "Recebido"))
        con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                    " VALUES (?,0,'Análise','entrou','2026-07-01 10:00:00')", (f"H{i}",))
        con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                    " VALUES (?,1,'Análise','saiu','2026-07-03 10:00:00')", (f"H{i}",))
    con.commit()
    con.close()

    e = espelho.Espelho(caminho)
    por_par, por_nome = e.medianas()
    assert por_nome["Análise"] == 2.0
    # Mesmo objeto na segunda chamada: sem cache, cada abertura de detalhe
    # varreria a tabela etapa inteira.
    assert e.medianas()[0] is por_par


def test_medianas_invalida_quando_o_coletor_escreve(tmp_path):
    # Mesmo mecanismo de test_espelho_relê_quando_o_coletor_mexe_no_arquivo:
    # o cache de medianas usa a mesma data_version, e sem este teste o ramo
    # de invalidação em medianas() nunca é exercitado.
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    for i in range(4):
        con.execute("INSERT INTO pa (hash, id_emissao, num, ano, id_assunto,"
                    " assunto_nome, elo, situacao) VALUES (?,?,?,?,?,?,?,?)",
                    (f"H{i}", i + 1, i + 1, 2026, 44068, "Requisição de Compra",
                     "instrucao", "Recebido"))
        con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                    " VALUES (?,0,'Análise','entrou','2026-07-01 10:00:00')", (f"H{i}",))
        con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                    " VALUES (?,1,'Análise','saiu','2026-07-03 10:00:00')", (f"H{i}",))
    con.commit()
    con.close()

    e = espelho.Espelho(caminho)
    assert e.medianas()[1]["Análise"] == 2.0

    time.sleep(0.01)
    con = sqlite3.connect(caminho)
    for i in range(4, 8):
        con.execute("INSERT INTO pa (hash, id_emissao, num, ano, id_assunto,"
                    " assunto_nome, elo, situacao) VALUES (?,?,?,?,?,?,?,?)",
                    (f"H{i}", i + 1, i + 1, 2026, 44068, "Requisição de Compra",
                     "instrucao", "Recebido"))
        con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                    " VALUES (?,0,'Análise','entrou','2026-07-01 10:00:00')", (f"H{i}",))
        con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                    " VALUES (?,1,'Análise','saiu','2026-07-11 10:00:00')", (f"H{i}",))
    con.commit()
    con.close()

    # 4 amostras de 2 dias + 4 de 10 dias: mediana passa de 2.0 para 6.0.
    # Se o cache não invalidasse, este assert veria o valor velho.
    assert e.medianas()[1]["Análise"] == 6.0


def test_medianas_sob_threads_simultaneas(tmp_path):
    # medianas() não pode chamar cadeias(): o lock é comum, não reentrante, e
    # travaria o servidor na primeira abertura de detalhe.
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    con.commit()
    con.close()

    e = espelho.Espelho(caminho)
    erros = []

    def bate():
        try:
            for _ in range(20):
                e.medianas()
                e.cadeias()
        except Exception as exc:      # noqa: BLE001 - o teste existe para vê-la
            erros.append(exc)

    # daemon=True: se o assert abaixo disparar, as threads ficam bloqueadas no
    # lock para sempre. Sem isso, threading._shutdown trava o processo do
    # pytest na saída do interpretador, e a falha reportada nunca termina o
    # runner.
    ts = [threading.Thread(target=bate, daemon=True) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=10)
    assert not any(t.is_alive() for t in ts), "deadlock entre medianas() e cadeias()"
    assert erros == []


def test_etapas_de_sob_threads_simultaneas(tmp_path):
    """Mesma conexao compartilhada, mesmo risco: o detalhe de uma contratacao
    consulta as etapas de cada PA da cadeia."""
    import threading

    caminho = banco_em_arquivo(tmp_path, n=2)
    con = sqlite3.connect(caminho)
    con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
                " VALUES ('H1',0,'Analise','entrou','2026-06-01 10:00:00','X','Y')")
    con.commit()
    con.close()

    e = espelho.Espelho(caminho)
    erros = []
    barreira = threading.Barrier(8)

    def alvo():
        barreira.wait()
        try:
            assert len(e.etapas_de("H1")) == 1
        except Exception as exc:
            erros.append(f"{type(exc).__name__}: {exc}")

    fios = [threading.Thread(target=alvo) for _ in range(8)]
    for f in fios:
        f.start()
    for f in fios:
        f.join()
    assert erros == []


def test_inicio_le_do_banco(tmp_path):
    caminho = banco_em_arquivo(tmp_path, n=2)
    con = sqlite3.connect(caminho)
    con.execute("UPDATE pa SET data='2026-01-01 00:00:00'")
    con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                " VALUES ('H1',0,'Análise','entrou','2026-01-03 00:00:00')")
    con.commit()
    con.close()
    e = espelho.Espelho(caminho)
    assert e.inicio() == ({"instrucao": 2.0}, {"H1"})
    assert e.inicio()[1] is e.inicio()[1]          # em cache


def test_inicio_sem_banco(tmp_path):
    assert espelho.Espelho(str(tmp_path / "nada.db")).inicio() == ({}, set())

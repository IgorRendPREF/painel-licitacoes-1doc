import os
import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import coleta_manual
from coleta_manual import Coletor, progresso

LOG_FALSO = ("  pág 10: 20 emissões, 0 de licitação (total do período: 979)\n"
             "\nAtualizando 250 PAs abertos (50 ativos)...\n    ... 100 atualizados\n")


def test_progresso_nas_duas_fases():
    assert progresso("") == (0, "Iniciando")
    assert progresso(LOG_FALSO.split("\nAtualizando")[0]) == (
        10, "Buscando PAs novos (página 10 de 49)")
    assert progresso(LOG_FALSO) == (70, "Atualizando PAs abertos (100 de 250)")


def _esperar(c):
    for _ in range(100):
        if not c.estado()["rodando"]:
            return
        time.sleep(0.1)


def test_coleta_roda_e_bloqueia_por_30_minutos(tmp_path):
    log = tmp_path / "coleta.log"
    log.write_text("linha antiga: pág 99: x (total do período: 20)\n", encoding="utf-8")
    c = Coletor(comando=[sys.executable, "-c", f"print({LOG_FALSO!r})"], log=str(log))
    assert c.estado()["iniciada_em"] is None
    t0 = datetime.now()
    assert c.iniciar(t0) is None
    assert "andamento" in (c.iniciar(t0) or "") or "30 minutos" in c.iniciar(t0)
    _esperar(c)
    e = c.estado(t0)
    assert (e["rodando"], e["percentual"], e["fase"], e["falhou"]) == (False, 100, "Concluída", False)
    assert "30 minutos" in c.iniciar(t0 + timedelta(minutes=29))
    assert c.estado(t0 + timedelta(minutes=31))["liberada_em"] is None
    assert c.iniciar(t0 + timedelta(minutes=31)) is None
    _esperar(c)


def test_falha_aparece_como_falha(tmp_path):
    c = Coletor(comando=[sys.executable, "-c", "raise SystemExit(3)"], log=str(tmp_path / "l.log"))
    c.iniciar()
    _esperar(c)
    assert c.estado()["falhou"] and c.estado()["fase"].startswith("Falhou")

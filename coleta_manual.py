# -*- coding: utf-8 -*-
"""Coleta disparada pelo painel, com progresso e intervalo mínimo entre pedidos.

Roda a mesma coleta do `coletar.bat` num processo separado: se a API do 1Doc
travar, quem trava é o filho, não o servidor web. O progresso sai do próprio
log que a coleta já escreve ("pág N ... (total do período: T)" e "... K
atualizados"), lido a partir do ponto em que esta execução começou.

Estado em memória, de propósito: reiniciar o servidor zera o intervalo, e o
pior caso disso é uma coleta a mais.
"""
import math
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timedelta

INTERVALO = timedelta(minutes=30)
BASE = os.path.dirname(os.path.abspath(__file__))

_PAGINA = re.compile(r"pág (\d+): .*\(total do período: (\d+)\)")
_ATUALIZANDO = re.compile(r"Atualizando (\d+) PAs abertos")
_ATUALIZADOS = re.compile(r"\.\.\. (\d+) atualizados")


def progresso(texto):
    """(percentual 0-100, fase legível) a partir do log de uma execução.

    Metade para buscar PAs novos, metade para atualizar os abertos: as duas
    fases demoram parecido na base de 2026-11.
    """
    pag = tot_pag = 0
    abertos = feitos = None
    for linha in texto.splitlines():
        if m := _PAGINA.search(linha):
            pag, tot_pag = int(m[1]), max(math.ceil(int(m[2]) / 20), 1)
        elif m := _ATUALIZANDO.search(linha):
            abertos, feitos = int(m[1]), 0
        elif (m := _ATUALIZADOS.search(linha)) and abertos:
            feitos = int(m[1])
    if abertos:
        return 50 + round(50 * min(feitos / abertos, 1)), \
            f"Atualizando PAs abertos ({feitos} de {abertos})"
    if tot_pag:
        return round(50 * min(pag / tot_pag, 1)), \
            f"Buscando PAs novos (página {pag} de {tot_pag})"
    return 0, "Iniciando"


class Coletor:
    def __init__(self, comando=None, log=None, intervalo=INTERVALO):
        self.comando = comando or [sys.executable, os.path.join(BASE, "1doc_cadeia_licitacao.py"),
                                   "ingerir"]
        self.log = log or os.path.join(BASE, "coleta.log")
        self.intervalo = intervalo
        self._lock = threading.Lock()
        self._proc = None
        self._inicio = None
        self._offset = 0

    def iniciar(self, agora=None):
        """Dispara a coleta. Devolve None, ou o motivo da recusa."""
        agora = agora or datetime.now()
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return "Já existe uma coleta em andamento."
            if self._inicio and agora < self._inicio + self.intervalo:
                return ("A última coleta foi pedida há menos de 30 minutos. "
                        f"Liberado às {(self._inicio + self.intervalo):%H:%M}.")
            self._offset = os.path.getsize(self.log) if os.path.exists(self.log) else 0
            saida = open(self.log, "a", encoding="utf-8")
            saida.write(f"\n===== coleta pedida pelo painel em {agora:%Y-%m-%d %H:%M:%S} =====\n")
            saida.flush()
            self._proc = subprocess.Popen(
                self.comando, cwd=BASE, stdout=saida, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            saida.close()   # o filho tem a própria cópia do descritor
            self._inicio = agora
            return None

    def estado(self, agora=None):
        agora = agora or datetime.now()
        if self._inicio is None:
            return {"rodando": False, "iniciada_em": None, "percentual": None,
                    "fase": None, "falhou": False, "liberada_em": None}
        codigo = self._proc.poll()
        try:
            with open(self.log, encoding="utf-8", errors="replace") as f:
                f.seek(self._offset)
                texto = f.read()
        except OSError:
            texto = ""
        pct, fase = progresso(texto)
        if codigo is not None:
            pct, fase = (100, "Concluída") if codigo == 0 else (pct, "Falhou; veja coleta.log")
        libera = self._inicio + self.intervalo
        return {"rodando": codigo is None,
                "iniciada_em": f"{self._inicio:%Y-%m-%d %H:%M:%S}",
                "percentual": pct, "fase": fase, "falhou": codigo not in (None, 0),
                "liberada_em": f"{libera:%Y-%m-%d %H:%M:%S}" if agora < libera else None}

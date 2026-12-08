# -*- coding: utf-8 -*-
"""
1doc_cadeia_licitacao.py — base do dashboard de etapas de licitação (Mafra).

Reconstrói a cadeia completa de uma contratação no 1Doc:
    Requisição de Compra (44068) -> modalidade (44389) -> Termo/Contrato (44388) -> Execução (44391)
usando o campo `id_emissao_base`, que liga cada PA filho ao PA que o gerou.

Modos:
    python 1doc_cadeia_licitacao.py ingerir --de 2026-01-01 --ate 2026-07-27
    python 1doc_cadeia_licitacao.py cadeia --pa 6324/2026
    python 1doc_cadeia_licitacao.py reguas
    python 1doc_cadeia_licitacao.py painel

Os dados ficam em cadeias.db (SQLite) — é o armazenamento do dashboard.
"""
import argparse
import html as html_mod
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

import cadeias as dominio_cadeias

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "cadeias.db")
MODULO = "processos-administrativos"

# --------------------------------------------------------------------------
# Taxonomia (ver memoria 1doc-taxonomia-assuntos-licitacao)
# --------------------------------------------------------------------------
RAIZ = {44068: "Requisição de Compra", 43144: "Solicitação de Compra - Saúde"}

MODALIDADES = {
    44123: "Pregão Eletrônico",
    44124: "Concorrência Eletrônica",
    44385: "Credenciamento",
    44403: "Chamada Pública",
    45186: "Dispensa Eletrônica",
    45187: "Dispensa por Justificativa",
    45188: "Dispensa por valor - CD",
    45762: "Leilão Eletrônico",
    45812: "Inexigibilidade",
}

CONTRATOS = {
    43209: "Gestão de Contratos e Atas",
    44386: "Termo de Credenciamento",
    45836: "Aditivo de Contrato",
    44765: "Apostilamento contratual",
    44402: "Rescisão de Contratos e Atas",
    45835: "Inabilitação de Credenciado",
    46455: "Errata",
}

EXECUCAO = {
    43210: "Autorização de Fornecimento",
    44093: "Autorização de Fornecimento Primária",
    47188: "Autorização de Fornecimento - FUNSAB",
    44764: "Anulação de Empenho/AF",
}

ELO = {}
for _d, _nome in ((RAIZ, "instrucao"), (MODALIDADES, "licitacao"),
                  (CONTRATOS, "contrato"), (EXECUCAO, "execucao")):
    for _id in _d:
        ELO[_id] = _nome

NOMES = {}
for _d in (RAIZ, MODALIDADES, CONTRATOS, EXECUCAO):
    NOMES.update(_d)

# Escopo padrão do dashboard (decidido 2026-07-27): da Requisição de Compra até o
# contrato assinado. A Execução (AF/empenho) é ~73% do volume e fica de fora; use
# --com-execucao para incluí-la.
ASSUNTOS_INTERESSE = set(RAIZ) | set(MODALIDADES) | set(CONTRATOS)

ORDEM_ELO = {"instrucao": 0, "licitacao": 1, "contrato": 2, "execucao": 3}


# --------------------------------------------------------------------------
# Cliente HTTP
# --------------------------------------------------------------------------
def carregar_env():
    base, chave = "https://integracoes.1doc.link", None
    caminho = os.path.join(BASE_DIR, "env.txt")
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            for linha in f:
                linha = linha.strip()
                if linha.startswith("#") or "=" not in linha:
                    continue
                k, v = linha.split("=", 1)
                if k.strip() == "ONEDOC_BASE_URL":
                    base = v.strip()
                elif k.strip() == "ONEDOC_API_KEY" and not chave:
                    chave = v.strip()
    chave = os.environ.get("ONEDOC_API_KEY", chave)
    if not chave:
        sys.exit("ONEDOC_API_KEY não encontrada (env.txt ou variável de ambiente).")
    return base, chave


BASE_URL, API_KEY = carregar_env()


def get(path, params=None, tentativas=4):
    url = BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "X-Auth-Hash": API_KEY,
        "Accept": "application/json",
        "User-Agent": "mafra-dashboard-licitacao/1.0",
    })
    for t in range(tentativas):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            corpo = e.read().decode("utf-8", "replace")[:200]
            if e.code in (429, 500, 502, 503, 504) and t < tentativas - 1:
                time.sleep(3 * (t + 1))
                continue
            return {"_erro": e.code, "_body": corpo}
        except Exception as e:  # timeout, rede
            if t < tentativas - 1:
                time.sleep(3 * (t + 1))
                continue
            return {"_erro": "exc", "_body": str(e)}
    return {"_erro": "esgotado"}


def registro(resp):
    """Normaliza o `data` do detalhe (lista de 1 dict) para dict."""
    d = (resp or {}).get("data")
    if isinstance(d, list) and d:
        return d[0] if isinstance(d[0], dict) else {}
    return d if isinstance(d, dict) else {}


# --------------------------------------------------------------------------
# Banco
# --------------------------------------------------------------------------
DDL = """
CREATE TABLE IF NOT EXISTS pa (
    hash TEXT PRIMARY KEY,
    id_emissao INTEGER UNIQUE,
    id_emissao_base INTEGER,
    num INTEGER, ano INTEGER,
    id_assunto INTEGER, assunto_nome TEXT, elo TEXT,
    objeto TEXT, data TEXT,
    origem_setor TEXT, destino_setor TEXT,
    situacao TEXT, total_despachos INTEGER,
    etapa_atual TEXT, ultima_movimentacao TEXT, ultima_tramitacao TEXT,
    setor_atual TEXT, usuario_atual TEXT, despacho_texto TEXT,
    despacho_autor TEXT, despacho_em TEXT, despacho_privado INTEGER,
    coletado_em TEXT
);
CREATE INDEX IF NOT EXISTS ix_pa_base ON pa(id_emissao_base);
CREATE INDEX IF NOT EXISTS ix_pa_assunto ON pa(id_assunto);
CREATE INDEX IF NOT EXISTS ix_pa_num ON pa(num, ano);

CREATE TABLE IF NOT EXISTS etapa (
    hash TEXT, seq INTEGER, etapa TEXT, tipo TEXT,
    data_hora TEXT, setor TEXT, usuario TEXT,
    PRIMARY KEY (hash, seq)
);

CREATE TABLE IF NOT EXISTS ingestao (
    dia TEXT PRIMARY KEY, paginas INTEGER, achados INTEGER, executado_em TEXT
);
"""


# Colunas acrescentadas depois da primeira versão do banco, na ordem em que
# vieram: `ultima_tramitacao` em 2026-08-17, o resto em 2026-10-15.
COLUNAS_TARDIAS = (("ultima_tramitacao", "TEXT"), ("setor_atual", "TEXT"),
                   ("usuario_atual", "TEXT"), ("despacho_texto", "TEXT"),
                   ("despacho_autor", "TEXT"), ("despacho_em", "TEXT"),
                   ("despacho_privado", "INTEGER"))


def conectar():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    # Liga aqui, não só na subida do servidor: todo escritor passa por esta
    # função, e o coletor pode rodar antes do primeiro uvicorn (nascendo o
    # banco em journal_mode=delete, que só um reinício do servidor corrigiria).
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(DDL)
    # `CREATE TABLE IF NOT EXISTS` não acrescenta coluna em tabela que já
    # existe: sem este ALTER, um cadeias.db antigo continuaria sem as colunas
    # que vieram depois e a coleta gravaria num campo inexistente.
    existentes = {r[1] for r in con.execute("PRAGMA table_info(pa)")}
    for coluna, tipo in COLUNAS_TARDIAS:
        if coluna not in existentes:
            con.execute(f"ALTER TABLE pa ADD COLUMN {coluna} {tipo}")
    return con


# --------------------------------------------------------------------------
# Etapas a partir de movimentacoes[]
# --------------------------------------------------------------------------
RE_ENTROU = re.compile(r"^Entrou na etapa\s+(.*)$", re.I)
RE_SAIU = re.compile(r"^Sa[ií]u da etapa\s+(.*)$", re.I)


def movimentacoes(resp_despachos):
    d = (resp_despachos or {}).get("data")
    itens = d if isinstance(d, list) else ([d] if isinstance(d, dict) else [])
    movs = []
    for it in itens:
        if not isinstance(it, dict):
            continue
        m = it.get("movimentacoes") or []
        if isinstance(m, str):
            try:
                m = json.loads(m)
            except Exception:
                m = []
        if isinstance(m, list):
            movs.extend(x for x in m if isinstance(x, dict))
    movs.sort(key=lambda x: x.get("data_hora_gmt") or "")
    return movs


def extrair_etapas(movs):
    """Devolve (lista_de_eventos_de_etapa, etapa_atual)."""
    eventos, abertas = [], []
    for m in movs:
        texto = (m.get("evento") or "").strip()
        g = RE_ENTROU.match(texto)
        tipo = None
        if g:
            nome, tipo = g.group(1).strip(), "entrou"
            abertas.append(nome)
        else:
            g = RE_SAIU.match(texto)
            if g:
                nome, tipo = g.group(1).strip(), "saiu"
                if nome in abertas:
                    abertas.remove(nome)
        if tipo:
            eventos.append({
                "etapa": nome, "tipo": tipo,
                "data_hora": m.get("data_hora_gmt") or f"{m.get('data','')} {m.get('hora','')}".strip(),
                "setor": m.get("origem_setor") or "",
                "usuario": m.get("origem_usuario") or "",
            })
    return eventos, (abertas[-1] if abertas else None)


def ultima_tramitacao(movs):
    """Data do último evento que passou o processo de um setor para outro.

    Arquivar, no 1Doc, é ação da caixa de cada setor, não do processo: o evento
    "Arquivado" vem com `destino_setor` nulo e `arquivamento` preenchido, e o
    processo segue aberto no destino. Contar arquivamento como movimento faz
    processo morto parecer vivo — o PA 4163/2024 teve a última tramitação em
    2024-08-22 e aparecia no topo da tela como "mexeu há 33 dias", por causa de
    um arquivamento de 2026-07-14 feito pela Diretoria de Engenharia.

    `movs` chega ordenada por `data_hora_gmt` (ver `movimentacoes`), então a
    última tramitação é a última da lista que tem destino.
    """
    for m in reversed(movs):
        if (m.get("destino_setor") or "").strip():
            return (m.get("data_hora_gmt")
                    or f"{m.get('data', '')} {m.get('hora', '')}".strip())
    return None


TEXTO_DESPACHO_MAX = 600


def _texto_despacho(conteudo):
    """HTML do despacho -> texto corrido. O 1Doc entrega com entidades
    (`confec&ccedil;&atilde;o`): desfaz antes de juntar os espaços."""
    t = re.sub(r"<[^>]+>", " ", conteudo or "")
    t = re.sub(r"\s+", " ", html_mod.unescape(t)).strip()
    return t[:TEXTO_DESPACHO_MAX] or None


def onde_esta(movs, destino_original):
    """Onde o PA está agora, com quem, e o último despacho.

    `destino_setor` do detalhe é o destinatário da emissão ORIGINAL, não onde o
    processo está: em 2026-10-15, 5 de 6 PAs sorteados do funil estavam em
    outro setor (o 9310/2026 dizia "Procuradoria" e estava na Divisão de
    Contratos desde 19/06). Onde está é o destino da última tramitação — o
    mesmo evento que `ultima_tramitacao` data; arquivamento de caixa vem sem
    destino e não conta. PA que nunca tramitou continua no destinatário
    original, que aí é a resposta certa.

    `setor_atual` sai no formato "SIGLA - nome", o mesmo de `destino_setor`,
    para `_curto` e `secretaria_de` (consulta.py) funcionarem sem mudança.
    Despacho privado não tem o texto gravado.
    """
    for m in reversed(movs):
        nome = (m.get("destino_setor") or "").strip()
        if not nome:
            continue
        v = m.get("v_destino_id_setor")
        sigla = (v.get("sigla") or "").strip() if isinstance(v, dict) else ""
        # Falha fechada: na API só se viu "0" e None, e o valor que marca
        # sigilo nunca apareceu — qualquer coisa além de "0"/vazio bloqueia o texto.
        privado = 0 if str(m.get("privado") or "0").strip() == "0" else 1
        return {
            # Alguns setores já trazem a sigla no nome ("CIMU - Consorcio ...").
            "setor_atual": (f"{sigla} - {nome}"
                            if sigla and not nome.startswith(f"{sigla} - ") else nome),
            "usuario_atual": (m.get("destino_usuario") or "").strip() or None,
            "despacho_texto": None if privado else _texto_despacho(m.get("conteudo")),
            "despacho_autor": (m.get("origem_usuario") or "").strip() or None,
            "despacho_em": (m.get("data_hora_gmt")
                            or f"{m.get('data', '')} {m.get('hora', '')}".strip() or None),
            "despacho_privado": privado,
        }
    return {"setor_atual": destino_original, "usuario_atual": None,
            "despacho_texto": None, "despacho_autor": None, "despacho_em": None,
            "despacho_privado": 0}


# --------------------------------------------------------------------------
# Ingestão
# --------------------------------------------------------------------------
def gravar_pa(con, det, despachos):
    it = registro(det)
    if not it.get("hash"):
        return None
    # Despachos em erro não são "PA sem movimentação": gravar assim apagaria a
    # trilha de etapas e carimbaria ultima_tramitacao com a data de criação,
    # trocando o estado da cadeia por causa de um 500 transitório.
    if (despachos or {}).get("_erro"):
        return None
    movs = movimentacoes(despachos)
    # `or it.get("data")`: PA que nunca tramitou não pode gravar nulo, senão
    # nulo passaria a significar duas coisas incompatíveis — "nunca tramitou" e
    # "linha ainda não recoletada" — e o fallback de `cadeias.carregar` não teria
    # como escolher entre elas. Com a data de criação, nulo quer dizer só "ainda
    # não recoletada". Ver spec 2026-08-17, Decisão 2.
    tramitou_em = ultima_tramitacao(movs) or it.get("data")
    eventos, atual = extrair_etapas(movs)
    onde = onde_esta(movs, it.get("destino_setor"))
    id_assunto = int(it.get("id_assunto") or 0)
    con.execute("""
        INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,
                        assunto_nome, elo, objeto, data, origem_setor, destino_setor,
                        situacao, total_despachos, etapa_atual, ultima_movimentacao,
                        ultima_tramitacao, setor_atual, usuario_atual,
                        despacho_texto, despacho_autor, despacho_em,
                        despacho_privado, coletado_em)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))
        ON CONFLICT(hash) DO UPDATE SET
            id_emissao_base=excluded.id_emissao_base, situacao=excluded.situacao,
            destino_setor=excluded.destino_setor, total_despachos=excluded.total_despachos,
            etapa_atual=excluded.etapa_atual, ultima_movimentacao=excluded.ultima_movimentacao,
            ultima_tramitacao=excluded.ultima_tramitacao,
            setor_atual=excluded.setor_atual, usuario_atual=excluded.usuario_atual,
            despacho_texto=excluded.despacho_texto, despacho_autor=excluded.despacho_autor,
            despacho_em=excluded.despacho_em, despacho_privado=excluded.despacho_privado,
            coletado_em=excluded.coletado_em
    """, (
        it["hash"],
        int(it.get("id_emissao") or 0) or None,
        int(it.get("id_emissao_base") or 0) or None,
        int(it.get("num") or 0), int(it.get("ano") or 0),
        id_assunto, NOMES.get(id_assunto, ""), ELO.get(id_assunto, ""),
        (it.get("assunto") or "").strip(), it.get("data"),
        it.get("origem_setor"), it.get("destino_setor"),
        it.get("situacao_atual_str"), int(it.get("total_despachos") or 0),
        atual, it.get("data_hora_ultima_movimentacao_gmt"), tramitou_em,
        onde["setor_atual"], onde["usuario_atual"], onde["despacho_texto"],
        onde["despacho_autor"], onde["despacho_em"], onde["despacho_privado"],
    ))
    con.execute("DELETE FROM etapa WHERE hash=?", (it["hash"],))
    con.executemany(
        "INSERT OR REPLACE INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario) VALUES (?,?,?,?,?,?,?)",
        [(it["hash"], i, e["etapa"], e["tipo"], e["data_hora"], e["setor"], e["usuario"])
         for i, e in enumerate(eventos)])
    return it["hash"]


JANELA_MARGEM_DIAS = 5  # folga sobre a última coleta, para atraso de movimentação no 1Doc


def de_padrao():
    """`--de` inteligente: desde a última coleta (com folga), ou 90 dias se for a primeira vez.

    Só serve para achar PA NOVO — o filtro data_de/data_ate do 1Doc é pela data de
    CRIAÇÃO do processo (ver docs/integracao-1doc-api.md §2.6c), então estreitar aqui não
    arrisca perder atualização de PA aberto antigo: isso é papel de `atualizar_abertos`.
    """
    con = conectar()
    r = con.execute("SELECT MAX(executado_em) FROM ingestao").fetchone()
    con.close()
    if r and r[0]:
        ultima = datetime.strptime(r[0][:10], "%Y-%m-%d").date()
        return str(ultima - timedelta(days=JANELA_MARGEM_DIAS))
    return str(date.today() - timedelta(days=90))


def ingerir(de, ate, pausa=1.0, so_novos=True):
    con = conectar()
    ja = {r["hash"] for r in con.execute("SELECT hash FROM pa")}
    pagina, achados, novos = 1, 0, 0
    while True:
        resp = get(f"/{MODULO}", {"pagina": pagina, "data_de": de, "data_ate": ate})
        if resp.get("_erro"):
            print(f"  ! erro na página {pagina}: {resp['_erro']} {resp.get('_body','')[:120]}")
            break
        d = resp.get("data")
        bloco = d[0] if isinstance(d, list) and d else (d if isinstance(d, dict) else {})
        emissoes = bloco.get("emissoes") or []
        total = bloco.get("total")
        if not emissoes:
            break
        alvos = [e for e in emissoes if int(e.get("id_assunto") or 0) in ASSUNTOS_INTERESSE]
        achados += len(alvos)
        print(f"  pág {pagina}: {len(emissoes)} emissões, {len(alvos)} de licitação "
              f"(total do período: {total})", flush=True)
        for e in alvos:
            h = e.get("hash")
            if not h or (so_novos and h in ja):
                continue
            det = get(f"/{MODULO}/{h}")
            time.sleep(pausa)
            dsp = get(f"/{MODULO}/{h}/despachos")
            time.sleep(pausa)
            if gravar_pa(con, det, dsp):
                novos += 1
                if novos % 10 == 0:
                    con.commit()
                    print(f"    ... {novos} PAs gravados", flush=True)
        con.commit()
        pagina += 1
        time.sleep(pausa)
    con.execute("INSERT OR REPLACE INTO ingestao (dia, paginas, achados, executado_em) "
                "VALUES (?,?,?,datetime('now'))", (f"{de}..{ate}", pagina - 1, achados))
    con.commit()
    print(f"\nIngestão concluída: {achados} PAs de licitação no período, {novos} novos gravados.")
    con.close()


JANELA_ATIVA_DIAS = 7  # abertos com movimento neste raio: sempre atualizados
LIMITE_DORMENTES_POR_RODADA = 200  # dormentes mais atrasados: só este tanto por rodada
# ponytail: contrato em "Execução" fica com situacao aberta por anos — na base de
# 2026-08, 2.864 dos 3.218 PAs contam como "aberto", refazer todos por rodada levaria
# ~2h (inviável de hora em hora). O limite acima faz o backlog de dormentes girar por
# coletado_em (mais atrasado primeiro), plena volta em ~14 rodadas. Se o backlog crescer
# mais rápido que isso dá conta, subir o limite ou tirar o refresh de dormente do cron
# horário e rodar à parte, mais devagar.


def atualizar_abertos(pausa=1.0):
    """Refaz o detalhe de PA ainda não 'Finalizado' — ativos sempre, dormentes em rodízio.

    `ingerir` com so_novos=True nunca reabre um hash já gravado, então sem isso a
    etapa/movimentação de um PA aberto congelaria na primeira captura. Vai direto por
    hash, sem paginar listagem: o custo é o nº de PAs escolhidos aqui, não o tamanho
    da janela de `ingerir`.
    """
    con = conectar()
    ativos = {r["hash"] for r in con.execute("""
        SELECT hash FROM pa
        WHERE (situacao IS NULL OR situacao != 'Finalizado')
          AND (ultima_movimentacao IS NULL
               OR julianday('now') - julianday(ultima_movimentacao) <= ?)
    """, (JANELA_ATIVA_DIAS,))}
    dormentes = [r["hash"] for r in con.execute("""
        SELECT hash FROM pa
        WHERE (situacao IS NULL OR situacao != 'Finalizado')
          AND NOT (ultima_movimentacao IS NULL
                   OR julianday('now') - julianday(ultima_movimentacao) <= ?)
        ORDER BY coletado_em ASC
        LIMIT ?
    """, (JANELA_ATIVA_DIAS, LIMITE_DORMENTES_POR_RODADA))]
    abertos = list(ativos) + dormentes
    print(f"\nAtualizando {len(abertos)} PAs abertos "
          f"({len(ativos)} ativos, {len(dormentes)} dormentes mais atrasados)...", flush=True)
    atualizados = 0
    for h in abertos:
        det = get(f"/{MODULO}/{h}")
        time.sleep(pausa)
        dsp = get(f"/{MODULO}/{h}/despachos")
        time.sleep(pausa)
        if gravar_pa(con, det, dsp):
            atualizados += 1
            if atualizados % 10 == 0:
                con.commit()
                print(f"    ... {atualizados} atualizados", flush=True)
    con.commit()
    print(f"Atualização concluída: {atualizados}/{len(abertos)} PAs abertos atualizados.")
    con.close()


def backfill(meses, pausa=0.7):
    """Carga histórica em blocos mensais, do mais recente para o mais antigo.

    Uma cadeia leva 4-6 meses da Requisição de Compra ao contrato, então uma janela
    curta deixa a maioria dos PAs órfãos (sem o pai no banco). Rodar com meses>=18.
    É resumível: PAs já gravados são pulados, basta reexecutar se cair.
    """
    fim = date.today()
    for i in range(meses):
        inicio = fim.replace(day=1)
        print(f"\n===== bloco {i + 1}/{meses}: {inicio} .. {fim} =====", flush=True)
        ingerir(str(inicio), str(fim), pausa)
        fim = inicio - timedelta(days=1)
    orfaos(mostrar=False)


def orfaos(mostrar=True):
    """Quantos filhos ainda estão sem o pai no banco (indica backfill insuficiente)."""
    con = conectar()
    total = con.execute("SELECT COUNT(*) c FROM pa WHERE id_emissao_base IS NOT NULL").fetchone()["c"]
    orf = con.execute("""
        SELECT p.* FROM pa p WHERE p.id_emissao_base IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM pa q WHERE q.id_emissao = p.id_emissao_base)
        ORDER BY p.data
    """).fetchall()
    pct = 100 * len(orf) / max(total, 1)
    print(f"\nCadeias incompletas: {len(orf)} de {total} PAs filhos ({pct:.0f}%) "
          f"ainda não têm o PA pai no banco.")
    if pct > 20:
        mais_antigo = min((r["data"] for r in orf if r["data"]), default="?")
        print(f"  → estenda o backfill; o filho órfão mais antigo é de {mais_antigo}.")
    if mostrar:
        for r in orf[:30]:
            print(f"   PA {r['num']}/{r['ano']} [{r['elo']}] {r['assunto_nome']} "
                  f"— pai id_emissao={r['id_emissao_base']} ausente")
    con.close()


# --------------------------------------------------------------------------
# Cadeia
# --------------------------------------------------------------------------
def buscar_pa(con, texto):
    """texto = '6324/2026' ou hash."""
    if "/" in texto:
        num, ano = texto.split("/", 1)
        r = con.execute("SELECT * FROM pa WHERE num=? AND ano=?", (int(num), int(ano))).fetchone()
    else:
        r = con.execute("SELECT * FROM pa WHERE hash=?", (texto.strip(),)).fetchone()
    return r


def imprimir_cadeia(con, texto):
    pa = buscar_pa(con, texto)
    if not pa:
        print(f"PA {texto} não está no banco. Rode `ingerir` cobrindo a data dele.")
        return
    # Mesmo encadeamento que o painel usa; antes havia uma segunda implementação
    # aqui, que podia divergir daquela sem ninguém notar.
    todas = dominio_cadeias.montar_cadeias(con)
    cadeia = next((c for c in todas
                   if any(p["hash"] == pa["hash"] for p in c)), [dict(pa)])
    mod = next((n["assunto_nome"] for n in cadeia if n["elo"] == "licitacao"), None)

    print("=" * 78)
    print(f"CADEIA DA CONTRATAÇÃO — {len(cadeia)} processo(s)")
    print(f"Modalidade: {mod or '(sem PA de licitação — provável adesão a ata/carona)'}")
    raiz = cadeia[0]
    print(f"Objeto: {(raiz['objeto'] or '')[:150]}")
    print(f"Demandante: {raiz['origem_setor']}")
    print("=" * 78)

    for i, no in enumerate(cadeia):
        seta = "   └─> " if i else "   "
        marca = "»" if no["hash"] == pa["hash"] else " "
        print(f"\n{seta}{marca} PA {no['num']}/{no['ano']}  [{no['elo'] or '?'}] "
              f"{no['assunto_nome'] or no['id_assunto']}")
        print(f"        situação: {no['situacao']}   etapa atual: {no['etapa_atual'] or '—'}")
        print(f"        setor atual: {no['destino_setor']}")
        eventos = con.execute(
            "SELECT * FROM etapa WHERE hash=? ORDER BY seq", (no["hash"],)).fetchall()
        percorridas, abertas = [], []
        for e in eventos:
            if e["tipo"] == "entrou":
                if e["etapa"] not in percorridas:
                    percorridas.append(e["etapa"])
                abertas.append(e["etapa"])
            elif e["etapa"] in abertas:
                abertas.remove(e["etapa"])
        if percorridas:
            print("        trilha: " + " › ".join(
                f"[{n}]" if n in abertas else n for n in percorridas))

    print("\n" + "-" * 78)
    print("Linha do tempo consolidada (entradas de etapa):")
    linhas = []
    for no in cadeia:
        for e in con.execute("SELECT * FROM etapa WHERE hash=? AND tipo='entrou' ORDER BY seq",
                             (no["hash"],)):
            linhas.append((e["data_hora"], f"PA {no['num']}/{no['ano']}", e["etapa"], e["setor"]))
    for dh, pa_txt, etapa, setor in sorted(linhas):
        print(f"  {dh:<20} {pa_txt:<14} {etapa[:38]:<40} {(setor or '')[:32]}")


# --------------------------------------------------------------------------
# Réguas canônicas derivadas
# --------------------------------------------------------------------------
def trilha(con, hash_pa):
    """Sequência de etapas distintas pelas quais o PA passou, na ordem de entrada."""
    seq = []
    for e in con.execute(
            "SELECT etapa FROM etapa WHERE hash=? AND tipo='entrou' ORDER BY seq", (hash_pa,)):
        if e["etapa"] not in seq:
            seq.append(e["etapa"])
    return seq


def ordenar_por_precedencia(trilhas):
    """Ordena as etapas por precedência observada (contagem tipo Condorcet).

    Para cada par (a,b) conta em quantos PAs `a` apareceu antes de `b`. A etapa fica
    ordenada por (vitórias - derrotas). Isso é robusto a trilhas de tamanhos diferentes
    — que é o caso, porque cada PA está num ponto distinto do fluxo. Ordenar por posição
    média normalizada não funciona: um PA que só andou 3 etapas dá posição "final" à sua
    3ª etapa e empurra etapas iniciais para o fim da régua.
    """
    antes = {}
    etapas = set()
    for seq in trilhas:
        etapas.update(seq)
        for i, a in enumerate(seq):
            for b in seq[i + 1:]:
                if a != b:
                    antes[(a, b)] = antes.get((a, b), 0) + 1
    saldo = {}
    for e in etapas:
        ganhos = sum(v for (a, b), v in antes.items() if a == e)
        perdas = sum(v for (a, b), v in antes.items() if b == e)
        saldo[e] = ganhos - perdas
    return sorted(etapas, key=lambda e: -saldo[e])


def reguas(con, min_pas=1):
    """Deriva a régua canônica de cada assunto a partir das trilhas observadas."""
    print("RÉGUAS DERIVADAS (união das etapas observadas, ordenadas por precedência)\n")
    for (id_assunto,) in con.execute(
            "SELECT DISTINCT id_assunto FROM pa WHERE elo!='' ORDER BY id_assunto"):
        trilhas, contagem = [], {}
        for r in con.execute("SELECT hash FROM pa WHERE id_assunto=?", (id_assunto,)):
            seq = trilha(con, r["hash"])
            if not seq:
                continue
            trilhas.append(seq)
            for nome in seq:
                contagem[nome] = contagem.get(nome, 0) + 1
        usados = len(trilhas)
        if usados < min_pas or not contagem:
            continue
        # Etapas raras (<25% dos PAs) são eventos de exceção — Suspensão, Deserta,
        # Recurso, Amostra. Não são passos da régua e, com poucas ocorrências, a
        # precedência delas não é confiável. Listadas à parte, sem posição.
        corte = 0.25 if usados >= 8 else 0.0
        principais = [n for n in contagem if contagem[n] / usados >= corte]
        excecoes = [n for n in contagem if n not in principais]
        trilhas_p = [[e for e in s if e in principais] for s in trilhas]

        ordem = ordenar_por_precedencia(trilhas_p)
        rank = {n: i for i, n in enumerate(ordem)}

        print(f"[{id_assunto}] {NOMES.get(id_assunto, '?')}  — {usados} PA(s) observado(s)")
        for i, nome in enumerate(ordem, 1):
            # "Opcional" só faz sentido entre os PAs que já passaram desse ponto do fluxo.
            # Sem isso, uma etapa final parece opcional só porque a maioria dos processos
            # ainda não chegou nela.
            alcancaram = [s for s in trilhas_p
                          if any(rank.get(e, -1) >= rank[nome] for e in s)]
            pularam = [s for s in alcancaram if nome not in s]
            if not alcancaram or not pularam:
                flag = ""
            else:
                flag = (f"   (pulada por {len(pularam)} de {len(alcancaram)} "
                        f"PAs que chegaram até aqui)")
            print(f"   {i:>2}. {nome}{flag}")
        if excecoes:
            print("   eventos de exceção (fora da régua): " + ", ".join(
                f"{n} ({contagem[n]})" for n in sorted(excecoes, key=lambda x: -contagem[x])))
        print()


# --------------------------------------------------------------------------
# Painel
# --------------------------------------------------------------------------
def painel(con):
    print("PAINEL — processos de licitação em andamento\n")
    linhas = con.execute("""
        SELECT elo, assunto_nome, COUNT(*) n,
               SUM(CASE WHEN situacao='Finalizado' THEN 1 ELSE 0 END) fin
        FROM pa WHERE elo!='' GROUP BY elo, assunto_nome ORDER BY elo, n DESC
    """).fetchall()
    if not linhas:
        print("Banco vazio — rode `ingerir` primeiro.")
        return
    elo_atual = None
    for r in linhas:
        if r["elo"] != elo_atual:
            elo_atual = r["elo"]
            print(f"\n{elo_atual.upper()}")
        print(f"   {r['assunto_nome']:<34} {r['n']:>4} PAs   ({r['fin']} finalizados)")

    print("\n\nGARGALOS — etapa atual mais comum (processos não finalizados)\n")
    for r in con.execute("""
        SELECT assunto_nome, etapa_atual, COUNT(*) n FROM pa
        WHERE elo!='' AND situacao!='Finalizado' AND etapa_atual IS NOT NULL
        GROUP BY assunto_nome, etapa_atual ORDER BY n DESC LIMIT 20
    """):
        print(f"   {r['n']:>4}  {r['assunto_nome']:<30} → {r['etapa_atual']}")


# --------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("ingerir", help="varre a listagem e grava os PAs de licitação")
    pi.add_argument("--de", default=None,
                     help="padrão: desde a última coleta com folga, ou 90 dias se for a primeira vez")
    pi.add_argument("--ate", default=str(date.today()))
    pi.add_argument("--pausa", type=float, default=1.0)
    pi.add_argument("--reprocessar", action="store_true", help="reabre PAs já gravados")

    pb = sub.add_parser("backfill", help="carga histórica em blocos mensais (resumível)")
    pb.add_argument("--meses", type=int, default=18)
    pb.add_argument("--pausa", type=float, default=0.7)
    pb.add_argument("--com-execucao", action="store_true",
                    help="inclui Autorização de Fornecimento/empenho (~4x mais volume)")
    pi.add_argument("--com-execucao", action="store_true",
                    help="inclui Autorização de Fornecimento/empenho (~4x mais volume)")

    pc = sub.add_parser("cadeia", help="mostra a cadeia completa de um PA")
    pc.add_argument("--pa", required=True, help="ex: 6324/2026 ou o hash")

    sub.add_parser("reguas", help="deriva a régua de etapas de cada assunto")
    sub.add_parser("painel", help="visão agregada do que está em cada etapa")
    sub.add_parser("orfaos", help="mede quantas cadeias estão incompletas")

    a = p.parse_args()
    if getattr(a, "com_execucao", False):
        ASSUNTOS_INTERESSE.update(EXECUCAO)

    if a.cmd == "ingerir":
        de = a.de or de_padrao()
        print(f"Ingerindo {de} .. {a.ate}  →  {DB_PATH}")
        ingerir(de, a.ate, a.pausa, so_novos=not a.reprocessar)
        atualizar_abertos(a.pausa)
    elif a.cmd == "backfill":
        backfill(a.meses, a.pausa)
    elif a.cmd == "orfaos":
        orfaos()
    else:
        con = conectar()
        if a.cmd == "cadeia":
            imprimir_cadeia(con, a.pa)
        elif a.cmd == "reguas":
            reguas(con)
        elif a.cmd == "painel":
            painel(con)
        con.close()


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
1doc_painel.py — gera o painel de parede (HTML self-contained) a partir de cadeias.db.

    python 1doc_painel.py              # escreve painel.html
    python 1doc_painel.py --saida X.html --linhas 14

Sem servidor, sem rede, sem CDN: o arquivo abre com duplo clique e roda offline.
Ver PRODUCT.md (contexto de uso: TV de parede) e DESIGN.md (tokens verificados).
"""
import argparse
import html
import os
import sqlite3
import statistics
from datetime import datetime

import cadeias
from cadeias import medianas_por_etapa

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "cadeias.db")

# Faixas de atraso — múltiplos da mediana da própria etapa, não dias brutos.
# Um contrato em "Execução" há 300 dias está rodando normal; uma "Assinatura" parada
# há 40 dias, numa etapa que costuma levar 3, é o problema real. Ranquear por dias
# brutos enche a tela de contrato em execução e esconde o que de fato travou.
FAIXAS = [(0.0, 1.5, "age-0", "dentro do normal"),
          (1.5, 3.0, "age-1", "1,5× a 3× o normal"),
          (3.0, 6.0, "age-2", "3× a 6× o normal"),
          (6.0, 10 ** 6, "age-3", "6× o normal ou mais")]

# Faixas de dias, usadas só onde não há mediana (ex: barras de etapas lentas).
# Limite superior aberto: as medianas são fracionárias e, com intervalos fechados,
# 7,5 dias não casava com nenhuma faixa e caía no recuo vermelho.
FAIXAS_DIAS = [(0, 8, "age-0"), (8, 21, "age-1"), (21, 46, "age-2"),
               (46, float("inf"), "age-3")]

FASES = [("instrucao", "Instrução"), ("licitacao", "Licitação"),
         ("contrato", "Contrato"), ("execucao", "Execução")]

# O elo no banco é slug sem acento. `capitalize()` nele imprimiria "Instrucao" e
# "Licitacao" na parede; o rótulo de tela sai daqui.
ROTULO_ELO = dict(FASES)

# Etapas de estado permanente: o processo fica nelas por projeto, não por espera.
# Um contrato em "Execução" há 500 dias é um contrato vigente, não uma fila parada.
# Elas ficam fora do ranking de travados porque a mediana das passagens ENCERRADAS
# é uma referência enviesada para estado longo (só fecham cedo os casos atípicos,
# como rescisão) e faria 298 contratos vigentes ocuparem a tela.
ETAPAS_ESTADO_PERMANENTE = {"Execução"}


def faixa(razao):
    for lo, hi, token, _ in FAIXAS:
        if lo <= razao < hi:
            return token
    return "age-3"


def faixa_dias(dias):
    for lo, hi, token in FAIXAS_DIAS:
        if lo <= dias < hi:
            return token
    return "age-3"


def dias_desde(texto):
    if not texto:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            d = datetime.strptime(texto.strip()[:19], fmt)
            return max((datetime.now() - d).days, 0)
        except ValueError:
            continue
    return None


# --------------------------------------------------------------------------
# Consultas
# --------------------------------------------------------------------------
def paginas_contratacao(lista, por_pagina):
    """Linhas da tela 1, ordenadas e quebradas em páginas.

    Só entram cadeias ativas do ciclo de compra. Ordena pela faixa de atraso e,
    dentro dela, por dias parado: ordenar pela razão crua deixaria a coluna de dias
    visualmente fora de ordem, o que a 4 metros lê como tabela quebrada. Quem não
    tem mediana de referência não tem faixa e vai para o fim, ordenado pela
    movimentação mais recente — são 30 das 146, e sem esse desempate ocupariam duas
    páginas em ordem arbitrária.
    """
    ordem_faixa = {tok: i for i, (_, _, tok, _) in enumerate(reversed(FAIXAS))}
    alvo = [c for c in lista if c["estado"] == "ativa" and c["ciclo_compra"]]

    def chave(c):
        if c["razao"] is None:
            return (99, c["dias_sem_mover"] if c["dias_sem_mover"] is not None else 10 ** 6)
        return (ordem_faixa[faixa(c["razao"])], -(c["dias_na_etapa"] or 0))

    alvo.sort(key=chave)

    linhas = []
    for c in alvo:
        p = c["ponta"]
        elo = ROTULO_ELO.get(p.get("elo") or "", "?")
        etapa = p.get("etapa_atual") or "sem etapa registrada"
        linhas.append({
            "objeto": c["raiz"].get("objeto") or "",
            "demandante": setor_curto(c["raiz"].get("origem_setor")),
            "onde": f"{elo} · {etapa}",
            "pa": f"{p.get('num')}/{p.get('ano')}",
            "dias": c["dias_na_etapa"],
            "normal": c["normal"],
            "quieto": c["dias_sem_mover"],
            "razao": c["razao"],
            "parcial": c["parcial"],
            "irmaos": c["irmaos_no_elo"],
        })

    if not linhas:
        return [[]]
    return [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]


def resumo_dormentes(lista, limite=5):
    """Compras do ciclo que pararam de andar.

    Saem da lista principal porque não são trâmite atual, mas continuam no painel:
    são compras que travaram sem ninguém perceber, e esconder zeraria a chance de
    alguém retomar.
    """
    dorm = [c for c in lista if c["estado"] == "dormente" and c["ciclo_compra"]]
    # Quem tem etapa registrada vem primeiro. `no_ciclo_de_compra` aceita etapa nula
    # (None != "Execução"), e 439 das 659 dormentes são contratos e atas de 2023 que
    # nunca receberam etapa: sem este desempate elas tomam as cinco vagas e o bloco
    # deixa de mostrar compra travada. O contador continua contando todas.
    dorm.sort(key=lambda c: (not (c["ponta"] or {}).get("etapa_atual"),
                             -(c["dias_sem_mover"] or 0)))
    return {
        "total": len(dorm),
        "sem_etapa": sum(1 for c in dorm if not (c["ponta"] or {}).get("etapa_atual")),
        "piores": [{
            "objeto": c["raiz"].get("objeto") or "",
            # Onde está = última tramitação; `destino_setor` é o destinatário
            # original e fica só para linha ainda não recoletada.
            "setor": setor_curto((c["ponta"] or {}).get("setor_atual")
                                 or (c["ponta"] or {}).get("destino_setor")),
            "quieto": c["dias_sem_mover"],
        } for c in dorm[:limite]],
    }


def etapas_das_ativas(lista, limite=8):
    """Onde as contratações ativas do ciclo estão empilhando, por etapa da ponta."""
    contagem = {}
    for c in lista:
        if c["estado"] != "ativa" or not c["ciclo_compra"]:
            continue
        p = c["ponta"]
        elo = ROTULO_ELO.get(p.get("elo") or "", "?")
        etapa = p.get("etapa_atual") or "sem etapa registrada"
        contagem[f"{elo} · {etapa}"] = contagem.get(f"{elo} · {etapa}", 0) + 1
    ordenado = sorted(contagem.items(), key=lambda kv: -kv[1])[:limite]
    return [{"rotulo": k, "n": n} for k, n in ordenado]


def etapas_lentas(con, limite=8, min_amostras=6):
    """Etapas com maior tempo mediano de permanência (passagens já encerradas)."""
    _, _, duracoes = medianas_por_etapa(con, retornar_brutos=True)
    por_nome = {}
    for (_, nome), v in duracoes.items():
        por_nome.setdefault(nome, []).extend(v)
    saida = [{"etapa": k, "mediana": statistics.median(v), "n": len(v)}
             for k, v in por_nome.items() if len(v) >= min_amostras]
    saida.sort(key=lambda x: -x["mediana"])
    return saida[:limite]


def cobertura(con):
    total = con.execute("SELECT COUNT(*) c FROM pa").fetchone()["c"]
    filhos = con.execute(
        "SELECT COUNT(*) c FROM pa WHERE id_emissao_base IS NOT NULL").fetchone()["c"]
    orfaos = con.execute("""
        SELECT COUNT(*) c FROM pa p WHERE p.id_emissao_base IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM pa q WHERE q.id_emissao = p.id_emissao_base)
    """).fetchone()["c"]
    coleta = con.execute("SELECT MAX(coletado_em) m FROM pa").fetchone()["m"]
    periodo = con.execute("SELECT MIN(data) a, MAX(data) b FROM pa").fetchone()
    return {"total": total, "filhos": filhos, "orfaos": orfaos,
            "pct_orfaos": round(100 * orfaos / max(filhos, 1)),
            "coleta": coleta, "de": periodo["a"], "ate": periodo["b"]}


# --------------------------------------------------------------------------
# Renderização
# --------------------------------------------------------------------------
def e(t):
    # O 1Doc devolve o texto já com entidades HTML ("C&amp;F"). Sem o unescape antes,
    # o escape daqui gera "C&amp;amp;F" e a tela mostra "C&amp;F".
    return html.escape(html.unescape(str(t if t is not None else "")))


def corta(t, n):
    t = html.unescape((t or "").strip())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def dur(dias):
    """Duração legível: 0,3 dia vira '7 h'; 12 dias vira '12 d'."""
    if dias < 1:
        h = max(round(dias * 24), 1)
        return f'{h}<span class="u">h</span>'
    return f'{dias:.0f}<span class="u">d</span>'


def setor_curto(t):
    """'PMM-SADM-DGA-SCL-SAC - Central de Análise de Compras' -> 'Central de Análise…'"""
    t = (t or "").strip()
    if " - " in t:
        t = t.split(" - ", 1)[1]
    return corta(t, 34)


CSS = """
:root{
  --bg:oklch(0.175 0.008 43); --surface:oklch(0.232 0.010 43);
  --line:oklch(0.450 0.014 43); --ink:oklch(0.970 0.004 43);
  --ink-muted:oklch(0.760 0.012 43);
  --age-0:oklch(0.720 0.020 43); --age-1:oklch(0.800 0.130 68);
  --age-2:oklch(0.720 0.195 43); --age-3:oklch(0.655 0.205 22);
  --z-tela:1; --z-rodape:10;
  --troca:400ms cubic-bezier(0.165,0.84,0.44,1);
}
*{box-sizing:border-box;margin:0;padding:0}
/* Escala proporcional à tela, pela dimensão que limita. A altura manda (o painel
   não rola); a largura só entra em telas anormalmente estreitas. Sem constante em
   px: uma parcela fixa faria o texto encolher em termos físicos num painel 4K, que
   é o oposto do que uma TV de parede precisa. Os dois termos dão ~17px em 1920x1080
   e escalam juntos em qualquer 16:9. */
html{font-size:max(11px, min(1.57vh, 0.88vw))}
body{
  background:var(--bg); color:var(--ink);
  font-family:"Segoe UI Variable Display","Segoe UI",system-ui,-apple-system,sans-serif;
  font-variant-numeric:tabular-nums; height:100vh; overflow:hidden;
  -webkit-font-smoothing:antialiased;
}
.tela{
  position:absolute; inset:0; z-index:var(--z-tela);
  display:grid; grid-template-rows:auto 1fr; gap:1.1rem;
  padding:1.5rem 1.9rem 4.2rem;
  opacity:0; visibility:hidden; transition:opacity var(--troca),visibility var(--troca);
}
.tela[data-ativa]{opacity:1;visibility:visible}

/* cabeçalho */
.topo{display:flex;align-items:baseline;justify-content:space-between;gap:2rem;
  border-bottom:1px solid var(--line);padding-bottom:0.85rem}
.titulo{font-size:1.55rem;font-weight:700;letter-spacing:-0.015em}
.titulo span{color:var(--ink-muted);font-weight:400}
.meta{display:flex;gap:1.9rem;font-size:0.95rem;color:var(--ink-muted);text-align:right}
.meta b{color:var(--ink);font-weight:600}

/* tabela operacional */
table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:1.12rem;line-height:1.25}
thead th{
  font-size:0.86rem;font-weight:600;color:var(--ink-muted);text-align:left;
  text-transform:uppercase;letter-spacing:0.06em;padding:0 0.7rem 0.55rem;
  border-bottom:1px solid var(--line);white-space:nowrap;
}
tbody td{padding:0.62rem 0.7rem;border-bottom:1px solid color-mix(in oklch,var(--line) 55%,transparent);vertical-align:baseline}
tbody tr:nth-child(even){background:var(--surface)}
.pa{font-weight:700;white-space:nowrap}
.modalidade{color:var(--ink-muted);white-space:nowrap}
/* objeto nunca quebra em duas linhas: quebra desalinha o ritmo das linhas e empurra
   a última para fora da tela, que não rola */
.objeto{color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
}
/* com table-layout:fixed, nowrap sem overflow faz a célula transbordar por cima
   da coluna vizinha; as três precisam recortar */
.setor,.etapa{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.etapa{font-weight:600;color:var(--cor)}
col.c-obj{width:30%} col.c-set{width:14%} col.c-eta{width:23%}
col.c-pa{width:11%} col.c-dia{width:8%} col.c-nor{width:7%}
th.num,td.dias,td.normal,td.razao{text-align:right;white-space:nowrap}
td.dias{font-weight:700;font-size:1.3rem;color:var(--cor);padding-right:0.15rem}
td.normal{color:var(--ink-muted)}
td.razao{font-weight:700;font-size:1.3rem;color:var(--cor);padding-right:0.15rem}
.mais{display:inline-block;margin-left:0.5rem;padding:0.05rem 0.4rem;border-radius:3px;
  background:var(--line);color:var(--ink);font-size:0.72rem;font-weight:600;vertical-align:0.1em}
.u{font-size:0.72em;font-weight:600;color:var(--ink-muted);margin-left:0.15rem}

/* faixa de distribuição — dá alcance à escala de cor, que na tabela é sempre crítica */
.corpo{display:grid;grid-template-rows:auto 1fr;gap:0.9rem;min-height:0;overflow:hidden}
.dist{display:flex;flex-direction:column;gap:0.5rem}
.dist-barra{display:flex;height:0.55rem;border-radius:2px;overflow:hidden;background:var(--surface)}
.dist-barra .seg{background:var(--cor)}
.dist-rot{display:flex;gap:1.5rem;align-items:center;font-size:0.9rem;color:var(--ink-muted);flex-wrap:wrap}
.dist-rot .item i{display:inline-block;width:0.8rem;height:0.8rem;border-radius:2px;
  margin-right:0.42rem;vertical-align:-0.04em;background:var(--cor)}
.dist-rot .item b{color:var(--ink);font-weight:700}
.dist-rot .obs{margin-left:auto;font-style:italic}

/* tela gerencial */
.blocos{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;
  gap:1.6rem 3rem;min-height:0}
/* São três blocos: os dois de cima dividem a linha, o de baixo ocupa a largura
   inteira e distribui suas barras em duas colunas. */
.bloco.largo{grid-column:span 2}
.bloco.largo .barras{display:grid;grid-template-columns:1fr 1fr;
  gap:0.62rem 3rem;align-content:space-evenly}
/* overflow:hidden é obrigatório: sem ele, um bloco com barras demais transborda
   para dentro do bloco de baixo e a nota de um cobre o título do outro. */
.bloco{display:flex;flex-direction:column;gap:0.7rem;min-height:0;overflow:hidden}
.bloco .barras{flex:1;justify-content:space-evenly}
.bloco h2{font-size:1.05rem;font-weight:600;letter-spacing:-0.01em}
.bloco h2 em{font-style:normal;color:var(--ink-muted);font-weight:400}
.barras{display:flex;flex-direction:column;gap:0.62rem}
.barra{display:grid;grid-template-columns:1fr auto;gap:0.35rem 0.8rem;align-items:baseline}
.barra .rot{font-size:1rem;line-height:1.2}
.barra .val{font-size:1.15rem;font-weight:700}
.barra .trilho{grid-column:1/-1;display:block;height:0.62rem;background:var(--surface);border-radius:2px;overflow:hidden}
/* display:block é obrigatório: span inline ignora width/height e a barra some */
.barra .preenche{display:block;height:100%;background:var(--cor,var(--age-0));border-radius:2px}
.nota{font-size:0.86rem;color:var(--ink-muted);line-height:1.4;margin-top:auto}

/* rodapé / rotação */
.rodape{position:fixed;left:0;right:0;bottom:0;z-index:var(--z-rodape);
  display:flex;align-items:center;gap:1.2rem;
  padding:0.75rem 1.9rem;background:var(--bg);border-top:1px solid var(--line)}
.rodape .qual{font-size:0.92rem;color:var(--ink-muted)}
.rodape .qual b{color:var(--ink);font-weight:600}
.progresso{flex:1;height:0.28rem;background:var(--surface);border-radius:2px;overflow:hidden}
.progresso i{display:block;height:100%;width:0;background:var(--ink-muted)}
.progresso i.correndo{animation:enche var(--intervalo) linear forwards}
@keyframes enche{from{width:0}to{width:100%}}

@media (prefers-reduced-motion:reduce){
  .tela{transition:none}
  .progresso i.correndo{animation:none;width:100%}
}
"""

JS = """
(function(){
  var telas=[].slice.call(document.querySelectorAll('.tela'));
  var rotulo=document.getElementById('qual');
  var barra=document.getElementById('prog');
  var i=0;
  // Cada tela declara sua própria duração: as páginas de compras passam rápido
  // (são muitas e o conteúdo é homogêneo), a do fluxo fica mais tempo porque tem
  // quatro blocos para ler. Um intervalo único deixaria uma das duas errada.
  function dura(n){ return parseInt(telas[n].dataset.dura, 10); }
  var timer=null;
  function mostra(n){
    telas.forEach(function(t,k){
      if(k===n){t.setAttribute('data-ativa','');}else{t.removeAttribute('data-ativa');}
    });
    rotulo.innerHTML='<b>'+telas[n].dataset.nome+'</b> · '+(n+1)+' de '+telas.length;
    barra.style.setProperty('--intervalo', dura(n)+'ms');
    barra.classList.remove('correndo'); void barra.offsetWidth; barra.classList.add('correndo');
    clearTimeout(timer);
    timer=setTimeout(function(){ i=(i+1)%telas.length; mostra(i); }, dura(n));
  }
  mostra(0);

  // Uma classe, não um id: o relógio existe em todas as páginas, e getElementById
  // só acharia o da primeira — as demais ficariam em "--:--" para sempre.
  var rels=document.querySelectorAll('.relogio');
  function tic(){
    var d=new Date();
    var t=String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');
    for(var k=0;k<rels.length;k++){ rels[k].textContent=t; }
  }
  tic(); setInterval(tic,20000);
})();
"""


def render(dados):
    cob = dados["cobertura"]
    coleta = (cob["coleta"] or "")[:16].replace("-", "/")

    # --- tela 1: uma página por lote de contratações -------------------------
    telas_html = []
    paginas = dados["paginas"]
    for i, pagina in enumerate(paginas, 1):
        linhas = []
        for r in pagina:
            cor = f"var(--{faixa(r['razao'])})" if r["razao"] is not None else "var(--age-0)"
            selos = ""
            if r["parcial"]:
                selos += '<span class="mais">parcial</span>'
            if r["irmaos"]:
                selos += f'<span class="mais">+{r["irmaos"]} no mesmo nível</span>'
            dias = f'{r["dias"]}<span class="u">d</span>' if r["dias"] is not None else "—"
            normal = dur(r["normal"]) if r["normal"] is not None else "—"
            quieto = f'{r["quieto"]}<span class="u">d</span>' if r["quieto"] is not None else "—"
            linhas.append(f"""<tr>
        <td class="objeto">{e(corta(r['objeto'], 46))}{selos}</td>
        <td class="setor">{e(r['demandante'])}</td>
        <td class="etapa" style="--cor:{cor}">{e(corta(r['onde'], 40))}</td>
        <td class="pa">{e(r['pa'])}</td>
        <td class="dias" style="--cor:{cor}">{dias}</td>
        <td class="normal">{normal}</td>
        <td class="normal">{quieto}</td>
      </tr>""")

        telas_html.append(f"""<section class="tela" data-nome="Compras em andamento"
        data-dura="{dados['intervalo_pagina']}">
      <header class="topo">
        <h1 class="titulo">Compras em andamento
          <span>· {dados['n_ativas']} contratações no ciclo de compra</span></h1>
        <div class="meta">
          <div>página<br><b>{i} de {len(paginas)}</b></div>
          <div>cadeias parciais<br><b>{dados['parciais']}</b></div>
          <div>coleta<br><b>{e(coleta)}</b></div>
          <div>agora<br><b class="relogio">--:--</b></div>
        </div>
      </header>
      <div class="corpo">
        <table>
          <colgroup><col class="c-obj"><col class="c-set"><col class="c-eta">
            <col class="c-pa"><col class="c-dia"><col class="c-nor"><col class="c-nor"></colgroup>
          <thead><tr>
            <th>Contratação</th><th>Demandante</th><th>Onde está</th><th>PA atual</th>
            <th class="num">Parado há</th><th class="num">Normal</th><th class="num">Tramitou há</th>
          </tr></thead>
          <tbody>{''.join(linhas)}</tbody>
        </table>
      </div>
    </section>""")
    tela1 = "".join(telas_html)

    # --- tela 2: gerencial ---------------------------------------------------
    fases = dados["etapas_ativas"]
    max_fase = max((f["n"] for f in fases), default=1)
    b_fases = "".join(f"""<div class="barra" style="--cor:var(--age-0)">
        <span class="rot">{e(corta(f['rotulo'], 38))}</span><span class="val">{f['n']}</span>
        <span class="trilho"><span class="preenche" style="width:{100 * f['n'] / max_fase:.0f}%"></span></span>
      </div>""" for f in fases)

    dorm = dados["dormentes"]
    if dorm["total"]:
        pior = max(dorm["piores"][0]["quieto"] or 1, 1)
        b_dorm = "".join(f"""<div class="barra" style="--cor:var(--age-3)">
            <span class="rot">{e(corta(d['objeto'], 40))}</span>
            <span class="val">{d['quieto']}<span class="u">d</span></span>
            <span class="trilho"><span class="preenche" style="width:{100 * (d['quieto'] or 0) / pior:.0f}%"></span></span>
          </div>""" for d in dorm["piores"])
    else:
        b_dorm = '<p class="nota">Nenhuma compra parada há mais de 3 meses.</p>'

    lentas = dados["etapas_lentas"]
    max_med = max((x["mediana"] for x in lentas), default=1)
    b_lentas = "".join(f"""<div class="barra" style="--cor:var(--{faixa_dias(x['mediana'])})">
        <span class="rot">{e(corta(x['etapa'], 30))}</span>
        <span class="val">{x['mediana']:.0f}<span class="u">d</span></span>
        <span class="trilho"><span class="preenche" style="width:{100 * x['mediana'] / max_med:.0f}%"></span></span>
      </div>""" for x in lentas)

    tela2 = f"""<section class="tela" data-nome="Visão do fluxo"
        data-dura="{dados['intervalo_fluxo']}">
      <header class="topo">
        <h1 class="titulo">Visão do fluxo <span>· {cob['total']} processos coletados</span></h1>
        <div class="meta">
          <div>período<br><b>{e(cob['de'])} a {e(cob['ate'])}</b></div>
          <div>cadeias incompletas<br><b>{cob['pct_orfaos']}%</b></div>
          <div>agora<br><b class="relogio">--:--</b></div>
        </div>
      </header>
      <div class="blocos">
        <div class="bloco">
          <h2>Onde as compras ativas estão</h2>
          <div class="barras">{b_fases}</div>
          <p class="nota">Contratações em andamento, pela etapa da ponta da cadeia.</p>
        </div>
        <div class="bloco">
          <h2>Paradas há mais de {dados['janela_ativa']} dias
            <em>({dorm['total']} compras)</em></h2>
          <div class="barras">{b_dorm}</div>
          <p class="nota">Saíram da lista principal por não terem movimentação recente.
             Acima, as cinco mais antigas com etapa registrada; outras
             {dados['dormentes']['sem_etapa']} estão paradas sem etapa no 1Doc.</p>
        </div>
        <div class="bloco largo">
          <h2>Etapas que mais seguram <em>(mediana)</em></h2>
          <div class="barras">{b_lentas}</div>
          <p class="nota">Tempo mediano de permanência, só de passagens encerradas.
             {cob['orfaos']} de {cob['filhos']} processos ainda estão sem o processo que os gerou.</p>
        </div>
      </div>
    </section>"""

    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="data:,">
<title>Painel de Licitações · Mafra</title>
<style>{CSS}</style>
</head>
<body>
{tela1}
{tela2}
<footer class="rodape">
  <span class="qual" id="qual"></span>
  <span class="progresso"><i id="prog"></i></span>
  <span class="qual">Prefeitura de Mafra · Central de Análise de Compras</span>
</footer>
<script>{JS}</script>
</body>
</html>"""


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--saida", default=os.path.join(BASE_DIR, "painel.html"))
    p.add_argument("--linhas", type=int, default=16, help="contratações por página")
    p.add_argument("--intervalo", type=int, default=12,
                   help="segundos por página de compras")
    p.add_argument("--intervalo-fluxo", type=int, default=25, dest="intervalo_fluxo",
                   help="segundos na tela do fluxo, que tem mais para ler")
    p.add_argument("--janela-ativa", type=int, default=cadeias.JANELA_ATIVA_PADRAO,
                   dest="janela_ativa",
                   help="dias sem movimentação para considerar a compra dormente")
    a = p.parse_args()

    if not os.path.exists(DB_PATH):
        raise SystemExit(f"{DB_PATH} não existe — rode 1doc_cadeia_licitacao.py ingerir antes.")
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    lista = cadeias.carregar(con, janela_ativa=a.janela_ativa)
    paginas = paginas_contratacao(lista, a.linhas)
    ativas = [c for c in lista if c["estado"] == "ativa" and c["ciclo_compra"]]
    dados = {
        "paginas": paginas,
        "n_ativas": len(ativas),
        "dormentes": resumo_dormentes(lista),
        "janela_ativa": a.janela_ativa,
        "parciais": sum(1 for c in ativas if c["parcial"]),
        # 6, não 8: com 8 barras o bloco estoura a altura da linha do grid.
        "etapas_ativas": etapas_das_ativas(lista, limite=6),
        "etapas_lentas": etapas_lentas(con, limite=6),
        "cobertura": cobertura(con),
        "intervalo_pagina": a.intervalo * 1000,
        "intervalo_fluxo": a.intervalo_fluxo * 1000,
    }
    con.close()

    with open(a.saida, "w", encoding="utf-8") as f:
        f.write(render(dados))
    ciclo = (len(paginas) * a.intervalo + a.intervalo_fluxo) / 60
    print(f"Painel gerado: {a.saida}")
    print(f"  {len(ativas)} contratações ativas no ciclo de compra em "
          f"{len(paginas)} página(s) de {a.linhas}")
    print(f"  {dados['dormentes']['total']} dormentes (+{a.janela_ativa}d), "
          f"{dados['parciais']} cadeias parciais")
    print(f"  rotação completa em {ciclo:.1f} min")


if __name__ == "__main__":
    main()

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { listarCompras, lerColeta, ErroApi } from "../api";
import { AtualizarDados } from "../componentes/AtualizarDados";
import { BarraSecretarias } from "../componentes/BarraSecretarias";
import { Faixa } from "../componentes/Faixa";
import { Filtros } from "../componentes/Filtros";
import { OndeParado } from "../componentes/OndeParado";
import { Periodo } from "../componentes/Periodo";
import { Regua } from "../componentes/Regua";
import { data, dias, dur, desdeColeta } from "../formato";
import { DECRESCENTE_PRIMEIRO, ordenar } from "../ordenacao";
import type { Coluna } from "../ordenacao";
import {
  filtrar, leadTime, PERIODOS, porFase, porSetor, proximoPeriodo, RECORTE_INICIAL,
} from "../recorte";
import type { Recorte } from "../recorte";
import { gravarFaixas, lerFaixas, piorou } from "../visita";
import type { Coleta, Linha } from "../tipos";
import { Arquivadas } from "./Arquivadas";
import { Conferir } from "./Conferir";

interface Props { aoAbrir: (id: number) => void; aoPedirLogin: () => void; versao: number; }

// Sessão pode cair a qualquer momento (dura 8h, a aba fica aberta o dia
// todo): 401 não é "falha ao consultar", é "reabra o login", nunca um
// código cru na tela.
function seExpirouReabreLogin(e: unknown, aoPedirLogin: () => void): boolean {
  if (e instanceof ErroApi && e.status === 401) { aoPedirLogin(); return true; }
  return false;
}

const rotuloPeriodo = (p: number | null) =>
  PERIODOS.find((x) => x.dias === p)?.rotulo ?? "tudo";

// Rótulo nosso, não etapa do 1Doc (consulta.ROTULO_AGUARDANDO): vai em tinta
// fraca para não passar por vocabulário do sistema.
const AGUARDANDO = "aguardando início";

export function Gargalos({ aoAbrir, aoPedirLogin, versao }: Props) {
  const [todas, setTodas] = useState<Linha[] | null>(null);
  const [conferir, setConferir] = useState(0);
  const [arquivadas, setArquivadas] = useState(0);
  const [vendoArquivadas, setVendoArquivadas] = useState(false);
  const [coleta, setColeta] = useState<Coleta | null>(null);
  const [erroColeta, setErroColeta] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [r, setR] = useState<Recorte>(RECORTE_INICIAL);
  const [vendoConferir, setVendoConferir] = useState(false);
  const [pioraram, setPioraram] = useState<Set<number>>(new Set());
  const [coluna, setColuna] = useState<Coluna | null>(null);
  const [desc, setDesc] = useState(false);
  // Compara-e-grava as faixas da visita anterior uma vez por carga da página:
  // uma segunda leitura já pegaria o que a primeira gravou e não marcaria nada.
  const comparouFaixas = useRef(false);

  const mudar = (p: Partial<Recorte>) => setR((atual) => ({ ...atual, ...p }));
  const limparTudo = () => mudar({
    tramitou: "", secretaria: "", setorDemandante: "", setor: "", busca: "", soAtrasadas: false,
  });

  // Falha ao consultar não é a mesma coisa que "ainda carregando" nem que
  // "nunca coletou": os três estados têm que se distinguir na tela.
  // Relê a cada minuto (o "coleta há X" e a liberação do botão envelhecem) e
  // a cada 3 segundos enquanto uma coleta pedida pela tela está rodando.
  // Quando ela termina, `recarga` sobe e a lista de compras é buscada de novo.
  const [recarga, setRecarga] = useState(0);
  const rodando = !!coleta?.manual?.rodando;
  const lerEstadoColeta = useCallback(() => {
    lerColeta().then((n) => {
      setColeta((antes) => {
        if (antes?.manual?.rodando && !n.manual.rodando) setRecarga((x) => x + 1);
        return n;
      });
      setErroColeta(false);
    }).catch((e) => { if (!seExpirouReabreLogin(e, aoPedirLogin)) setErroColeta(true); });
  }, [aoPedirLogin]);
  useEffect(() => {
    lerEstadoColeta();
    const t = setInterval(lerEstadoColeta, rodando ? 3000 : 60000);
    return () => clearInterval(t);
  }, [lerEstadoColeta, rodando]);

  // Uma chamada só: todo recorte e agregado sai desta lista, no navegador.
  useEffect(() => {
    listarCompras().then((d) => {
      setTodas(d.linhas);
      setConferir(d.conferir);
      setArquivadas(d.arquivadas);
      setErro(null);
      if (!comparouFaixas.current) {
        comparouFaixas.current = true;
        const andamento = d.linhas.filter((l) => l.situacao === "andamento");
        setPioraram(piorou(andamento, lerFaixas()));
        gravarFaixas(andamento);
      }
    }).catch((e) => { if (!seExpirouReabreLogin(e, aoPedirLogin)) setErro(String(e)); });
  }, [aoPedirLogin, versao, recarga]);

  const v = useMemo(() => {
    const t = todas ?? [];
    const semFase = filtrar(t, r, ["fase"]);
    return {
      linhas: filtrar(t, r),
      fases: porFase(semFase),
      lead: leadTime(semFase),
      setores: porSetor(filtrar(t, r, ["setor"])),
      // A barra lateral e os chips contam o recorte sem o próprio filtro,
      // senão escolher uma secretaria apagaria as outras da barra.
      barra: filtrar(t, r, ["secretaria", "setorDemandante"]),
      daSecretaria: filtrar(t, r, ["setorDemandante"]),
    };
  }, [todas, r]);

  if (coleta && !coleta.pronto) {
    return (
      <div className="pagina">
        <h1 className="titulo">A coleta ainda não rodou</h1>
        <p style={{ marginTop: "1rem" }}>
          Rode <code>python 1doc_cadeia_licitacao.py ingerir</code> e recarregue.
        </p>
      </div>
    );
  }

  if (vendoArquivadas) {
    return <Arquivadas key={versao} aoVoltar={() => { setVendoArquivadas(false); setRecarga((x) => x + 1); }}
                       aoAbrir={aoAbrir} aoPedirLogin={aoPedirLogin} />;
  }

  if (vendoConferir) {
    return <Conferir aoVoltar={() => { setVendoConferir(false); setRecarga((x) => x + 1); }} aoPedirLogin={aoPedirLogin} />;
  }

  let textoColeta: string;
  let alertaColeta: boolean;
  if (erroColeta) {
    textoColeta = "não foi possível saber quando a coleta rodou";
    alertaColeta = true;
  } else if (!coleta) {
    textoColeta = "verificando coleta…";
    alertaColeta = false;
  } else {
    textoColeta = `coleta ${desdeColeta(coleta.coletado_em)}`;
    alertaColeta = coleta.coletado_em
      ? Date.now() - new Date(coleta.coletado_em.replace(" ", "T")).getTime() > 86_400_000
      : true;
  }

  // Três cliques: escolhe a coluna no sentido útil, inverte, volta à ordem de
  // gravidade do servidor.
  function clicar(c: Coluna) {
    const padrao = DECRESCENTE_PRIMEIRO.includes(c);
    if (coluna !== c) { setColuna(c); setDesc(padrao); return; }
    if (desc === padrao) { setDesc(!padrao); return; }
    setColuna(null);
  }

  const linhas = ordenar(v.linhas, coluna, desc);
  const emAndamento = v.fases.instrucao + v.fases.licitacao + v.fases.contrato;
  const ampliar = proximoPeriodo(r.periodo);
  const concluidas = r.fase === "contratada" || r.fase === "encerrada";

  return (
    <div className="pagina">
      <header className="topo">
        <div>
          <div className="eyebrow">1Doc · acompanhamento</div>
          <h1 className="titulo">Compras abertas no período</h1>
          <span className="total-contratacoes">
            {todas ? `${emAndamento} em andamento, abertas nos últimos ${rotuloPeriodo(r.periodo)}`
              : "carregando…"}
          </span>
        </div>
        <div className="topo-meta">
          <Periodo valor={r.periodo} aoMudar={(p) => mudar({ periodo: p })} />
          <span className="faixa-coleta" data-velho={alertaColeta ? "" : undefined}>
            {textoColeta}
          </span>
          {/* Sempre visível: no rodapé só aparecia com arquivadas, e com zero
              ninguém achava onde ficava. */}
          <AtualizarDados manual={coleta?.manual} aoPedir={lerEstadoColeta}
                          aoPedirLogin={aoPedirLogin} />
          <button type="button" className="btn btn-fantasma" onClick={() => setVendoArquivadas(true)}>
            Arquivadas manualmente{todas ? ` (${arquivadas})` : ""} →
          </button>
        </div>
      </header>

      <div className="corpo">
        {/* Antes de a lista chegar, "0" afirmaria que não há compra nenhuma:
            os contadores só aparecem com dado. */}
        {todas ? (
          <BarraSecretarias
            todasAsLinhas={v.barra}
            ativa={r.secretaria}
            aoSelecionar={(s) => mudar({ secretaria: s, setorDemandante: "" })}
          />
        ) : <nav className="barra-secretarias" aria-busy="true" />}

        <div className="conteudo">
          {todas ? (
            <Regua contagem={v.fases} ativa={r.fase} lead={v.lead}
                   aoSelecionar={(f) => mudar({ fase: f })} />
          ) : (
            <span className="esqueleto" style={{ width: "100%", height: "3.6rem", marginBottom: "1.2rem" }} />
          )}

          {!concluidas && (
            <OndeParado setores={v.setores} ativo={r.setor}
                        aoSelecionar={(s) => mudar({ setor: s })} />
          )}

          <Filtros recorte={r} linhasDaSecretaria={v.daSecretaria}
                   aoMudar={mudar} aoLimparTudo={limparTudo} />

          {!concluidas && <Faixa />}

          {erro && <p style={{ color: "var(--age-3)" }}>Falha ao carregar: {erro}</p>}

          <table>
            <thead>
              <tr>
                {([
                  ["objeto", "Compra", ""],
                  ["onde", concluidas ? "Desfecho" : "Onde está", ""],
                  ["aberta", "Aberta em", "num"],
                  ["dias", "Na etapa há", "num"],
                  ["excesso", "Além do normal", "num"],
                  ["quieto", "Tramitou há", "num"],
                ] as [Coluna, string, string][]).map(([c, rotulo, classe]) => (
                  <th key={c} className={classe}
                      aria-sort={coluna === c ? (desc ? "descending" : "ascending") : "none"}>
                    <button type="button" className="ordenar" onClick={() => clicar(c)}>
                      {rotulo}
                      {/* A seta é o único sinal de por que a tabela está nesta
                          ordem; sem ela parece que a lista mudou sozinha. */}
                      <span aria-hidden="true">{coluna === c ? (desc ? " ↓" : " ↑") : ""}</span>
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="tabela-corpo" key={`${r.periodo}-${r.fase}`}>
              {!todas
                ? Array.from({ length: 6 }, (_, i) => (
                    <tr key={i} style={{ cursor: "default" }}>
                      {[75, 80].map((w) => (
                        <td key={w}><span className="esqueleto" style={{ width: `${w}%`, height: "1rem" }} /></td>
                      ))}
                      {[0, 1, 2, 3].map((k) => (
                        <td key={k} className="num"><span className="esqueleto" style={{ width: "2rem", height: "1rem" }} /></td>
                      ))}
                    </tr>
                  ))
                : linhas.map((l) => {
                    const cor = l.faixa ? `var(--${l.faixa})` : "var(--age-0)";
                    return (
                      <tr key={l.id} onClick={() => aoAbrir(l.id)}>
                        <td>
                          {l.parcial && (
                            <span className="selo" title="O pedido original é anterior ao período coletado: a compra foi aberta antes desta data.">
                              parcial
                            </span>
                          )}
                          <button type="button" className="link-objeto"
                                  onClick={(e) => { e.stopPropagation(); aoAbrir(l.id); }}>
                            {l.objeto}
                          </button>
                          {pioraram.has(l.id) && <span className="selo selo-piorou">piorou</span>}
                          {l.irmaos > 0 && <span className="selo">+{l.irmaos} no mesmo nível</span>}
                          {l.cobrado_ha !== null && (
                            <span className="selo" style={{ background: "var(--age-3)", color: "var(--bg)" }}>
                              cobrado há {l.cobrado_ha}d, sem andar
                            </span>
                          )}
                          <div className="sub">PA {l.pa} · {l.demandante}</div>
                        </td>
                        <td>
                          {l.situacao !== "andamento" ? (
                            <span>{l.onde}</span>
                          ) : l.etapa === AGUARDANDO ? (
                            <span className="etapa">
                              {l.onde.split(" · ")[0]} · <span className="rotulo-nosso">{AGUARDANDO}</span>
                            </span>
                          ) : (
                            <span className="etapa" style={{ ["--cor" as string]: cor }}>{l.onde}</span>
                          )}
                          <div className="sub">
                            {l.situacao === "contratada" && l.lead !== null
                              ? `${l.lead} dias da abertura ao contrato`
                              : <>{l.setor}{l.pessoa && ` · ${l.pessoa}`}</>}
                            {l.com_requisitante && <span className="selo">com a requisitante</span>}
                          </div>
                        </td>
                        <td className="num">{data(l.aberta_em)}</td>
                        <td className="num dias" style={{ ["--cor" as string]: cor }}>{dias(l.dias)}</td>
                        <td className="num dias" style={{ ["--cor" as string]: cor }}>{dur(l.excesso)}</td>
                        <td className="num">{dias(l.quieto)}</td>
                      </tr>
                    );
                  })}
            </tbody>
          </table>

          {todas && linhas.length === 0 && (
            <div className="vazio">
              <p>Nenhuma compra com esses filtros entre as abertas nos últimos {rotuloPeriodo(r.periodo)}.</p>
              {/* `ampliar` nulo é "tudo": de 12 meses ainda dá para ampliar. */}
              {r.periodo !== null && (
                <button type="button" className="btn" onClick={() => mudar({ periodo: ampliar })}>
                  Ampliar para {rotuloPeriodo(ampliar)}
                </button>
              )}
            </div>
          )}

          {conferir > 0 && (
            <p className="rodape-cobertura">
              <button type="button" className="limpar" onClick={() => setVendoConferir(true)}>
                {conferir} compras paradas há mais de 180 dias aguardam conferência →
              </button>
            </p>
          )}

        </div>
      </div>
    </div>
  );
}

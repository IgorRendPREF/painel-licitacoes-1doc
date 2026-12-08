import { useCallback, useEffect, useState } from "react";
import { ErroApi, lerDetalhe } from "../api";
import { Anotacoes } from "../componentes/Anotacoes";
import { Arquivo } from "../componentes/Arquivo";
import { data, dias, dur } from "../formato";
import { comNivel } from "../ordenacao";
import type { Detalhe } from "../tipos";

interface Props { id: number; aoVoltar: () => void; aoPedirLogin: () => void; }

// Os rótulos vêm do slug sem acento que o banco guarda; `capitalize()`
// escreveria "Instrucao" na tela.
const ROTULO_ELO: Record<string, string> = {
  instrucao: "Instrução", licitacao: "Licitação",
  contrato: "Contrato", execucao: "Execução",
};

// URL pública do 1Doc pra ver o documento — não confundir com a API de
// integração (integracoes.1doc.link), que é outro domínio e não abre no
// navegador. Fixo em mafra.1doc.com.br: este painel é de um tenant só.
const linkNo1Doc = (hash: string) => `https://mafra.1doc.com.br/?pg=doc/ver&hash=${hash}`;

export function Contratacao({ id, aoVoltar, aoPedirLogin }: Props) {
  const [d, setD] = useState<Detalhe | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(() => {
    lerDetalhe(id)
      .then((json) => { setD(json); setErro(null); })
      .catch((e) => {
        // 401 é sessão caída, não "contratação não existe": a diferença
        // importa, a segunda é permanente e a primeira se resolve entrando
        // de novo. E nenhuma falha técnica (500, rede caída, JSON inválido)
        // pode virar a afirmação de negócio "não encontrada" — só um 404
        // real da API significa isso.
        if (e instanceof ErroApi && e.status === 401) { aoPedirLogin(); return; }
        if (e instanceof ErroApi && e.status === 404) {
          setErro("Contratação não encontrada no período coletado.");
          return;
        }
        setErro("Falha ao consultar o servidor. Tente novamente.");
      });
  }, [id, aoPedirLogin]);

  useEffect(() => { carregar(); }, [carregar]);

  if (erro) {
    return (
      <div className="pagina">
        <button type="button" className="btn btn-fantasma" onClick={aoVoltar} style={{ marginBottom: "1rem" }}>
          ← Voltar
        </button>
        <p>{erro}</p>
      </div>
    );
  }
  if (!d) {
    return (
      <div className="pagina">
        <button type="button" className="btn btn-fantasma" disabled style={{ marginBottom: "1rem" }}>
          ← Voltar
        </button>
        <span className="esqueleto" style={{ width: "55%", height: "1.6rem", marginBottom: "0.7rem" }} />
        <span className="esqueleto" style={{ width: "30%", height: "1rem" }} />
        <span className="esqueleto" style={{ width: "100%", height: "9rem", marginTop: "2rem" }} />
      </div>
    );
  }

  return (
    <div className="pagina">
      <button type="button" className="btn btn-fantasma" onClick={aoVoltar} style={{ marginBottom: "1rem" }}>
        ← Voltar
      </button>
      <header className="topo">
        <h1 className="titulo">{d.linha.objeto}</h1>
        <span className="faixa-coleta">
          {d.linha.situacao === "andamento"
            ? <>{d.linha.demandante} · {d.linha.onde} há {dias(d.linha.dias)} · normal {dur(d.linha.normal)}</>
            : <>{d.linha.demandante} · {d.linha.onde}</>}
        </span>
      </header>

      {/* "Por que está parado?" sem abrir o 1Doc: onde a compra está, com
          quem, e o que disse o último despacho. Sai da última tramitação —
          não do destinatário original do PA, que é outro setor na maioria
          dos casos. */}
      {d.com_quem && (
        <section className="com-quem" aria-label="Com quem está">
          <p>
            <span className="secao-titulo">Com quem está</span>{" "}
            <b>{d.com_quem.setor}</b>
            {d.com_quem.pessoa && <> · {d.com_quem.pessoa}</>}
            {d.com_quem.desde && <span className="pa-meta"> · desde {data(d.com_quem.desde)}</span>}
          </p>
          {d.com_quem.despacho_privado ? (
            <p className="pa-meta">O último despacho é sigiloso.</p>
          ) : (d.com_quem.despacho_autor || d.com_quem.despacho_texto) && (
            <>
              <p className="pa-meta" style={{ marginTop: "0.5rem" }}>
                Último despacho{d.com_quem.despacho_autor && <> — {d.com_quem.despacho_autor}</>}
                {d.com_quem.despacho_em && <>, {data(d.com_quem.despacho_em)}</>}:
              </p>
              {d.com_quem.despacho_texto && (
                <blockquote className="despacho">
                  {d.com_quem.despacho_texto}
                  {/* O texto é cortado em 600 caracteres na coleta. */}
                  {d.com_quem.despacho_texto.length >= 600 && <>… </>}
                </blockquote>
              )}
            </>
          )}
        </section>
      )}

      {/* Três estados, não dois: ativa no ciclo (sem aviso), dormente mas
          ainda no ciclo (aceita registro), e fora do ciclo de vez (não
          aceita). Cada aviso usa `aceita_registro`, o mesmo campo que decide
          o formulário abaixo, em vez de um segundo texto que possa dizer
          outra coisa. Nenhum dos dois textos nomeia uma lista: nem toda
          cadeia dormente que aceita registro está em "Esquecidas" (só quem
          tem elo instrução/licitação — 254 das 678), e nomear a lista aqui
          seria um terceiro predicado a manter sincronizado com ela.

          O motivo "saiu do ciclo de compra" não se repete aqui: ele já
          aparece no bloco de Acompanhamento logo abaixo, que é onde quem lê
          este aviso vai procurar a ação bloqueada. */}
      {!d.ativa_no_ciclo && (
        d.aceita_registro ? (
          <p style={{ marginTop: "1rem", color: "var(--tinta-fraca)" }}>
            Esta contratação está parada há muito tempo sem movimentação.
            O acompanhamento abaixo continua aberto para registro.
          </p>
        ) : (
          <p style={{ marginTop: "1rem", color: "var(--tinta-fraca)" }}>
            Esta contratação não aparece na lista de gargalos; o histórico
            abaixo continua disponível.
          </p>
        )
      )}

      {comNivel(d.membros).map(({ membro: m, nivel }, i) => (
        <section
          key={m.pa}
          className={nivel > 0 ? "pa pa-filho" : "pa"}
          style={{ marginLeft: `${nivel * 1.6}rem` }}
        >
          <h2 className="pa-titulo">
            PA {m.pa}
            <span className="pa-meta"> · {m.assunto} · {m.situacao}</span>
            {/* "processo originário" só faz sentido quando há mais de um PA:
                nas 43% de cadeia com um PA só, seria moldura sem quadro. Já o
                aviso de cadeia parcial vale sempre — 104 das 121 cadeias
                parciais do banco têm um PA só, e é justamente nelas que o
                objeto do cabeçalho pode ter vindo do meio da cadeia. */}
            {i === 0 && (d.parcial || d.membros.length > 1) && (
              <span className="selo">
                {d.parcial ? "origem anterior ao período coletado" : "processo originário"}
              </span>
            )}
          </h2>
          <p className="pa-meta">
            {ROTULO_ELO[m.elo] ?? m.elo} · {m.setor}
            {" · "}
            <a
              className="link-externo"
              href={linkNo1Doc(m.hash)}
              target="_blank"
              rel="noopener noreferrer"
            >
              abrir no 1Doc ↗
            </a>
          </p>
          {m.passagens.length === 0 ? (
            <p className="pa-meta" style={{ marginTop: "0.5rem" }}>
              Sem etapas registradas no 1Doc para este processo.
            </p>
          ) : (
            <table style={{ marginTop: "0.6rem" }}>
              <thead>
                <tr>
                  <th>Etapa</th><th>Entrou</th><th>Saiu</th>
                  <th className="num">Levou</th><th className="num">Normal</th>
                  <th>Setor</th>
                </tr>
              </thead>
              <tbody>
                {m.passagens.map((p) => (
                  <tr key={p.inicio + p.etapa} style={{ cursor: "default" }}>
                    <td>{p.etapa}</td>
                    <td>{data(p.inicio)}</td>
                    <td>{p.fim ? data(p.fim) : <span className="pa-meta">ainda nela</span>}</td>
                    {/* Sem mediana de referência não há cor: a escala é razão
                        sobre o normal da própria etapa, não dias brutos. */}
                    <td
                      className="num dias"
                      style={{ ["--cor" as string]: p.faixa ? `var(--${p.faixa})` : "var(--tinta)" }}
                    >
                      {dur(p.dias)}
                    </td>
                    <td className="num">{dur(p.normal)}</td>
                    <td>{p.setor}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      ))}

      <Arquivo id={id} arquivada={d.arquivada} historico={d.historico_arquivo}
               voltouEm={d.voltou_em} podeArquivar={d.aceita_registro}
               aoMudar={carregar} aoPedirLogin={aoPedirLogin} />

      <Anotacoes id={id} anotacoes={d.anotacoes} aoGravar={carregar}
                 aoPedirLogin={aoPedirLogin} bloqueado={!d.aceita_registro} />
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";
import { arquivar, ErroApi, listarContratacoes } from "../api";
import { MOTIVOS } from "../componentes/Arquivo";
import { dias } from "../formato";
import type { Linha, MotivoArquivo } from "../tipos";

interface Props { aoVoltar: () => void; aoPedirLogin: () => void; }

const linkNo1Doc = (hash: string) => `https://mafra.1doc.com.br/?pg=doc/ver&hash=${hash}`;

// A fila de faxina, como era a aba "A conferir": compras no funil sem
// tramitar há mais de 180 dias, provavelmente já acabadas e nunca fechadas no
// 1Doc. Não é tarefa do Secretário; fica a um clique, fora da tela principal,
// até a decisão sobre como higienizar.
export function Conferir({ aoVoltar, aoPedirLogin }: Props) {
  const [linhas, setLinhas] = useState<Linha[] | null>(null);
  const [erro, setErro] = useState(false);
  // Faxina em lote: marca várias, um motivo para todas.
  const [marcadas, setMarcadas] = useState<Set<number>>(new Set());
  const [motivo, setMotivo] = useState<MotivoArquivo | "">("");
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    listarContratacoes({ lista: "a_conferir" })
      .then((d) => { setLinhas(d.linhas); setMarcadas(new Set()); })
      .catch((e) => {
        if (e instanceof ErroApi && e.status === 401) aoPedirLogin();
        else setErro(true);
      });
  }, [aoPedirLogin]);

  useEffect(() => { carregar(); }, [carregar]);

  function alternar(id: number) {
    setMarcadas((m) => {
      const n = new Set(m);
      if (n.has(id)) n.delete(id); else n.add(id);
      return n;
    });
  }

  async function arquivarMarcadas(e: React.FormEvent) {
    e.preventDefault();
    if (!motivo) return;
    setEnviando(true);
    let falhas = 0;
    // Uma por vez: são poucas dezenas por lote, e assim um 401 no meio para
    // tudo em vez de disparar o resto contra uma sessão caída.
    for (const id of marcadas) {
      try {
        await arquivar(id, motivo, texto);
      } catch (erro) {
        if (erro instanceof ErroApi && erro.status === 401) { aoPedirLogin(); return; }
        falhas++;
      }
    }
    setEnviando(false);
    setAviso(falhas
      ? `${marcadas.size - falhas} arquivadas; ${falhas} não puderam ser arquivadas.`
      : `${marcadas.size} arquivadas.`);
    setTexto("");
    carregar();
  }

  return (
    <div className="pagina">
      <button type="button" className="btn btn-fantasma" onClick={aoVoltar}
              style={{ marginBottom: "1rem" }}>
        ← Voltar às compras
      </button>
      <header className="topo">
        <div>
          <div className="eyebrow">Higienização</div>
          <h1 className="titulo">Paradas há mais de 180 dias</h1>
        </div>
        <span className="total-contratacoes">
          {linhas ? `${linhas.length} compras a conferir` : "carregando…"}
        </span>
      </header>
      <p className="regua-nota" style={{ marginTop: "0.8rem" }}>
        Provavelmente já acabaram ou foram abandonadas, mas continuam abertas no 1Doc.
        A ação aqui não é cobrar: é conferir e encerrar lá, ou arquivar aqui no painel.
      </p>
      {erro && <p style={{ color: "var(--age-3)" }}>Falha ao carregar a lista.</p>}
      {linhas && linhas.length > 0 && (
        <form onSubmit={arquivarMarcadas} className="lote-arquivo">
          <span><b>{marcadas.size}</b> marcadas</span>
          <select className="campo" value={motivo} required aria-label="Motivo"
                  onChange={(e) => setMotivo(e.target.value as MotivoArquivo)}>
            <option value="" disabled>Motivo…</option>
            {Object.entries(MOTIVOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <input className="campo" value={texto} maxLength={4000} required={motivo === "outro"}
                 onChange={(e) => setTexto(e.target.value)}
                 placeholder={motivo === "outro" ? "Descreva o motivo (obrigatório)" : "Observação (opcional)"} />
          <button type="submit" className="btn" disabled={enviando || !motivo || marcadas.size === 0}>
            {enviando ? "Arquivando…" : "Arquivar marcadas"}
          </button>
          {aviso && <span>{aviso}</span>}
        </form>
      )}
      {linhas && (
        <table style={{ marginTop: "1rem" }}>
          <thead>
            <tr>
              <th>
                <input type="checkbox" aria-label="Marcar todas"
                       checked={linhas.length > 0 && marcadas.size === linhas.length}
                       onChange={(e) => setMarcadas(e.target.checked
                         ? new Set(linhas.map((l) => l.id)) : new Set())} />
              </th>
              <th>Compra</th><th>Onde está</th><th>PA</th>
              <th className="num">Tramitou há</th><th className="num">1Doc</th>
            </tr>
          </thead>
          <tbody>
            {linhas.map((l) => (
              <tr key={l.id} style={{ cursor: "default" }}>
                <td>
                  <input type="checkbox" aria-label={`Marcar PA ${l.pa}`}
                         checked={marcadas.has(l.id)} onChange={() => alternar(l.id)} />
                </td>
                <td>{l.objeto}<div className="sub">{l.demandante}</div></td>
                <td>{l.onde}<div className="sub">{l.setor}</div></td>
                <td>{l.pa}</td>
                <td className="num">{dias(l.quieto)}</td>
                <td className="num">
                  <a className="link-externo" target="_blank" rel="noopener noreferrer"
                     href={linkNo1Doc(l.hash)}>abrir ↗</a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

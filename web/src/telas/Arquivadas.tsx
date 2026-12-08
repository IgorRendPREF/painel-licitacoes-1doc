import { useEffect, useState } from "react";
import { ErroApi, listarArquivadas } from "../api";
import { MOTIVOS } from "../componentes/Arquivo";
import { data } from "../formato";
import type { LinhaArquivada, MotivoArquivo } from "../tipos";

interface Props { aoVoltar: () => void; aoAbrir: (id: number) => void; aoPedirLogin: () => void; }

// Compras que alguém deu por encerradas no painel, sem o 1Doc finalizar. Não
// contam em número nenhum da tela principal.
export function Arquivadas({ aoVoltar, aoAbrir, aoPedirLogin }: Props) {
  const [itens, setItens] = useState<LinhaArquivada[] | null>(null);
  const [motivo, setMotivo] = useState<MotivoArquivo | "">("");
  const [erro, setErro] = useState(false);

  useEffect(() => {
    listarArquivadas().then(setItens).catch((e) => {
      if (e instanceof ErroApi && e.status === 401) aoPedirLogin();
      else setErro(true);
    });
  }, [aoPedirLogin]);

  const visiveis = (itens ?? []).filter((i) => !motivo || i.arquivamento.motivo === motivo);

  return (
    <div className="pagina">
      <button type="button" className="btn btn-fantasma" onClick={aoVoltar}
              style={{ marginBottom: "1rem" }}>
        ← Voltar às compras
      </button>
      <header className="topo">
        <div>
          <div className="eyebrow">Arquivo do painel</div>
          <h1 className="titulo">Arquivadas manualmente</h1>
        </div>
        <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
          Motivo
          <select className="campo" value={motivo}
                  onChange={(e) => setMotivo(e.target.value as MotivoArquivo | "")}>
            <option value="">Todos</option>
            {Object.entries(MOTIVOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
      </header>
      <p className="regua-nota" style={{ marginTop: "0.8rem" }}>
        {itens ? `${visiveis.length} ${visiveis.length === 1 ? "compra" : "compras"}. ` : "carregando… "}
        Continuam abertas no 1Doc; se tramitarem de novo, voltam sozinhas para a lista.
      </p>
      {erro && <p style={{ color: "var(--age-3)" }}>Falha ao carregar a lista.</p>}
      {itens && (
        <table style={{ marginTop: "1rem" }}>
          <thead>
            <tr><th>Compra</th><th>Motivo</th><th>Arquivada por</th><th className="num">Em</th></tr>
          </thead>
          <tbody>
            {visiveis.map(({ linha: l, arquivamento: a }) => (
              <tr key={l.id} onClick={() => aoAbrir(l.id)}>
                <td>
                  <button type="button" className="link-objeto"
                          onClick={(e) => { e.stopPropagation(); aoAbrir(l.id); }}>
                    {l.objeto}
                  </button>
                  <div className="sub">PA {l.pa} · {l.demandante}</div>
                </td>
                <td>{MOTIVOS[a.motivo ?? "outro"]}{a.texto && <div className="sub">{a.texto}</div>}</td>
                <td>{a.autor}</td>
                <td className="num">{data(a.em)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

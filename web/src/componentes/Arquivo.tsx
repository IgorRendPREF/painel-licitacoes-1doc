import { useState } from "react";
import { arquivar, desarquivar, ErroApi } from "../api";
import { data } from "../formato";
import type { EventoArquivo, MotivoArquivo } from "../tipos";

export const MOTIVOS: Record<MotivoArquivo, string> = {
  concluida: "Concluída",
  cancelada: "Cancelada ou desistência",
  duplicada: "Duplicada",
  substituida: "Substituída",
  outro: "Outro",
};

interface Props {
  id: number;
  arquivada: EventoArquivo | null;
  historico: EventoArquivo[];
  voltouEm: string | null;
  podeArquivar: boolean;
  aoMudar: () => void;
  aoPedirLogin: () => void;
}

// Arquivar aqui não mexe no 1Doc: só tira a compra das listas e dos números
// do painel. Tramitar depois do arquivo devolve a compra sozinha.
export function Arquivo({ id, arquivada, historico, voltouEm, podeArquivar, aoMudar, aoPedirLogin }: Props) {
  const [motivo, setMotivo] = useState<MotivoArquivo | "">("");
  const [texto, setTexto] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  async function rodar(acao: () => Promise<void>) {
    setEnviando(true);
    try {
      await acao();
      setMotivo(""); setTexto(""); setErro(null); aoMudar();
    } catch (e) {
      if (e instanceof ErroApi && e.status === 401) { aoPedirLogin(); return; }
      setErro(e instanceof ErroApi && e.detalhe ? e.detalhe
        : "Não foi possível gravar. Confira a conexão e tente de novo.");
    } finally {
      setEnviando(false);
    }
  }

  // O vigente já aparece no topo; o histórico mostra só o que veio antes.
  const anteriores = historico.filter((h) => h.id !== arquivada?.id);
  if (!arquivada && !podeArquivar && anteriores.length === 0) return null;

  return (
    <section style={{ marginTop: "2rem" }}>
      <h2 style={{ fontSize: "1.05rem" }}>Arquivo do painel</h2>

      {voltouEm && (
        <p className="pa-meta">
          Voltou sozinha para a lista: tramitou no 1Doc em {data(voltouEm)}, depois do arquivamento.
        </p>
      )}

      {arquivada ? (
        <div style={{ margin: "0.8rem 0" }}>
          <p>
            <b>Arquivada manualmente</b> · {MOTIVOS[arquivada.motivo ?? "outro"]}
            <span className="pa-meta"> · {arquivada.autor}, {data(arquivada.em)}</span>
          </p>
          {arquivada.texto && <p>{arquivada.texto}</p>}
          <button type="button" className="btn" disabled={enviando} style={{ marginTop: "0.6rem" }}
                  onClick={() => rodar(() => desarquivar(id))}>
            {enviando ? "Gravando…" : "Desarquivar"}
          </button>
        </div>
      ) : podeArquivar && (
        <form style={{ display: "grid", gap: "0.6rem", margin: "0.8rem 0" }}
              onSubmit={(e) => { e.preventDefault(); if (motivo) rodar(() => arquivar(id, motivo, texto)); }}>
          <p className="pa-meta">
            Para compra que já acabou mas continua aberta no 1Doc. Sai das listas e dos
            números do painel; nada muda no 1Doc. Se tramitar de novo, volta sozinha.
          </p>
          <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
            Motivo
            <select className="campo" value={motivo} required
                    onChange={(e) => setMotivo(e.target.value as MotivoArquivo)}>
              <option value="" disabled>Escolha…</option>
              {Object.entries(MOTIVOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <textarea className="campo" rows={2} maxLength={4000} value={texto}
                    required={motivo === "outro"} onChange={(e) => setTexto(e.target.value)}
                    placeholder={motivo === "outro" ? "Descreva o motivo (obrigatório)"
                      : "Observação (opcional), ex.: PA que substituiu"} />
          <button type="submit" className="btn" disabled={enviando || !motivo}
                  style={{ justifySelf: "start" }}>
            {enviando ? "Gravando…" : "Arquivar"}
          </button>
        </form>
      )}
      {erro && <p style={{ color: "var(--age-3)" }}>{erro}</p>}

      {anteriores.length > 0 && (
        <div style={{ marginTop: "0.8rem" }}>
          {anteriores.map((h) => (
            <div key={h.id} className="anotacao">
              <div className="anotacao-meta">
                {h.acao === "arquivar" ? `Arquivada · ${MOTIVOS[h.motivo ?? "outro"]}` : "Desarquivada"}
                {" · "}{data(h.em)} · {h.autor}
              </div>
              {h.texto && <div>{h.texto}</div>}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

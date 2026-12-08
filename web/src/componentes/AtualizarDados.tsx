import { useState } from "react";
import { ErroApi, executarColeta } from "../api";
import type { ColetaManual } from "../tipos";

interface Props {
  manual: ColetaManual | undefined;
  aoPedir: () => void;          // relê o estado da coleta logo depois do pedido
  aoPedirLogin: () => void;
}

const hora = (s: string) => s.slice(11, 16);

// Coleta pedida pela tela. O servidor decide se pode (uma por vez, 30 minutos
// entre pedidos); aqui só se mostra o estado e o motivo de uma recusa.
export function AtualizarDados({ manual, aoPedir, aoPedirLogin }: Props) {
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  if (manual?.rodando) {
    return (
      <div className="coleta-manual" role="status">
        <progress max={100} value={manual.percentual ?? 0} />
        <span>{manual.fase} · {manual.percentual ?? 0}%</span>
      </div>
    );
  }

  const bloqueada = manual?.liberada_em
    && new Date(manual.liberada_em.replace(" ", "T")).getTime() > Date.now();

  async function pedir() {
    setEnviando(true);
    try {
      await executarColeta();
      setErro(null);
    } catch (e) {
      if (e instanceof ErroApi && e.status === 401) { aoPedirLogin(); return; }
      setErro(e instanceof ErroApi && e.detalhe ? e.detalhe : "Não foi possível pedir a coleta.");
    } finally {
      setEnviando(false);
      aoPedir();
    }
  }

  return (
    <div className="coleta-manual">
      <button type="button" className="btn btn-fantasma" onClick={pedir}
              disabled={!manual || enviando || !!bloqueada}>
        Atualizar dados agora
      </button>
      {manual?.falhou && <span style={{ color: "var(--age-3)" }}>{manual.fase}</span>}
      {!manual?.falhou && manual?.fase === "Concluída" && <span>Atualização concluída.</span>}
      {bloqueada && <span>Nova atualização liberada às {hora(manual!.liberada_em!)}</span>}
      {erro && <span style={{ color: "var(--age-3)" }}>{erro}</span>}
    </div>
  );
}

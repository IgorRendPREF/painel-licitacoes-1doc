import { secretariasOrdenadas } from "../agrupar";
import type { Linha } from "../tipos";

interface Props {
  todasAsLinhas: Linha[];
  ativa: string;
  aoSelecionar: (secretaria: string) => void;
}

export function BarraSecretarias(p: Props) {
  const itens = secretariasOrdenadas(p.todasAsLinhas);

  return (
    <nav className="barra-secretarias" aria-label="Secretaria demandante">
      <button
        type="button"
        className="barra-item"
        aria-pressed={p.ativa === ""}
        onClick={() => p.aoSelecionar("")}
      >
        <span>Todas as secretarias</span>
        <b>{p.todasAsLinhas.length}</b>
      </button>
      {itens.map((it) => (
        <button
          key={it.secretaria}
          type="button"
          className="barra-item"
          aria-pressed={p.ativa === it.secretaria}
          // Clicar na secretaria ativa desliga: mesmo padrão das fichas de
          // setor em Filtros.tsx.
          onClick={() => p.aoSelecionar(p.ativa === it.secretaria ? "" : it.secretaria)}
        >
          <span>{it.secretaria}</span>
          <b>{it.n}</b>
        </button>
      ))}
    </nav>
  );
}

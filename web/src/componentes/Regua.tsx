import type { Fase } from "../recorte";

interface Props {
  contagem: Record<Exclude<Fase, "">, number>;
  ativa: Fase;
  lead: { mediana: number; n: number } | null;
  aoSelecionar: (f: Fase) => void;
}

// As três fases do funil e os dois fins possíveis. Barra proporcional, em tinta
// neutra: a cor desta tela codifica dias além do normal (DESIGN.md), e uma
// fase não está "atrasada" — quem está atrasada é a compra.
const FASES: { id: Exclude<Fase, "">; rotulo: string; fim?: boolean; ajuda?: string }[] = [
  { id: "instrucao", rotulo: "Instrução" },
  { id: "licitacao", rotulo: "Licitação" },
  { id: "contrato", rotulo: "Contrato" },
  { id: "contratada", rotulo: "Contratadas", fim: true,
    ajuda: "chegaram a contrato" },
  { id: "encerrada", rotulo: "Encerradas", fim: true,
    ajuda: "todos os processos finalizados sem chegar a contrato" },
];

export function Regua({ contagem, ativa, lead, aoSelecionar }: Props) {
  const total = FASES.reduce((s, f) => s + contagem[f.id], 0);
  return (
    <section className="regua" aria-label="Compras do período por fase">
      <div className="regua-barra">
        {FASES.map((f) => {
          const n = contagem[f.id];
          return (
            <button
              key={f.id}
              type="button"
              className={f.fim ? "regua-fase regua-fim" : "regua-fase"}
              aria-pressed={ativa === f.id}
              title={f.ajuda}
              // Fase vazia continua clicável e legível: some da proporção, não
              // da tela — "0 em contrato" também é informação.
              style={{ flexGrow: total ? Math.max(n, total * 0.06) : 1 }}
              onClick={() => aoSelecionar(ativa === f.id ? "" : f.id)}
            >
              <b>{n}</b>
              <span>{f.rotulo}</span>
            </button>
          );
        })}
      </div>
      <p className="regua-nota">
        {ativa === ""
          ? "A lista mostra as compras em andamento; clique numa fase para ver só ela."
          : "Clique de novo na fase para voltar a todas em andamento."}
        {lead && (
          <> Da abertura ao contrato: mediana de <b>{Math.round(lead.mediana)} dias</b>{" "}
            ({lead.n} contratadas no período).</>
        )}
      </p>
    </section>
  );
}

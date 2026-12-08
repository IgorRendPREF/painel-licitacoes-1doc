import type { Linha } from "../tipos";
import { contar } from "../agrupar";
import { filtrosAtivos } from "../recorte";
import type { Recorte, Tramitou } from "../recorte";

interface Props {
  recorte: Recorte;
  // Linhas do recorte sem o filtro de setor demandante: os chips têm que
  // continuar listando todos os setores da secretaria depois de escolher um.
  linhasDaSecretaria: Linha[];
  aoMudar: (parcial: Partial<Recorte>) => void;
  aoLimparTudo: () => void;
}

const TRAMITOU: { id: Tramitou; rotulo: string }[] = [
  { id: "", rotulo: "Tramitou: qualquer data" },
  { id: "ate7", rotulo: "Tramitou nos últimos 7 dias" },
  { id: "ate30", rotulo: "Tramitou nos últimos 30 dias" },
  { id: "mais30", rotulo: "Parada há mais de 30 dias" },
  { id: "mais90", rotulo: "Parada há mais de 90 dias" },
];

export function Filtros({ recorte: r, linhasDaSecretaria, aoMudar, aoLimparTudo }: Props) {
  // Os chips de setor demandante só fazem sentido dentro de uma secretaria
  // escolhida na barra lateral — sem secretaria seria a lista achatada que a
  // barra veio substituir.
  const porDemandante = contar(r.secretaria ? linhasDaSecretaria : [], "demandante");
  const demandantes = [...porDemandante.keys()].sort();
  // Sem este contador dá para esquecer um filtro ligado e achar que a lista
  // encolheu sozinha.
  const ativos = filtrosAtivos(r);

  return (
    <>
      {r.secretaria && demandantes.length > 0 && (
        <div className="fichas">
          <span className="fichas-rotulo">setor demandante em {r.secretaria}</span>
          {demandantes.map((d) => (
            <button
              key={d}
              type="button"
              className="ficha"
              aria-pressed={r.setorDemandante === d}
              onClick={() => aoMudar({ setorDemandante: r.setorDemandante === d ? "" : d })}
            >
              {d} <b>{porDemandante.get(d)}</b>
            </button>
          ))}
        </div>
      )}

      <div className="grupos">
        <div className="campo-busca">
          <input
            className="campo"
            type="search"
            placeholder="Buscar por objeto ou número do PA"
            aria-label="Buscar por objeto ou número do PA"
            value={r.busca}
            onChange={(e) => aoMudar({ busca: e.target.value })}
          />
          {r.busca && (
            <button type="button" className="limpar-busca" aria-label="Limpar busca"
                    onClick={() => aoMudar({ busca: "" })}>
              ×
            </button>
          )}
        </div>
        <select className="campo" value={r.tramitou} aria-label="Última tramitação"
                onChange={(e) => aoMudar({ tramitou: e.target.value as Tramitou })}>
          {TRAMITOU.map((t) => <option key={t.id} value={t.id}>{t.rotulo}</option>)}
        </select>
        <button
          type="button"
          className="ficha"
          aria-pressed={r.soAtrasadas}
          onClick={() => aoMudar({ soAtrasadas: !r.soAtrasadas })}
        >
          só as atrasadas
        </button>
        {r.setor && (
          <button type="button" className="ficha" aria-pressed={true}
                  onClick={() => aoMudar({ setor: "" })}>
            em {r.setor} ×
          </button>
        )}
        {ativos > 0 && (
          <button type="button" className="limpar" onClick={aoLimparTudo}>
            limpar {ativos} {ativos === 1 ? "filtro" : "filtros"} ×
          </button>
        )}
      </div>
    </>
  );
}

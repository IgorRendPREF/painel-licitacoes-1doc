import { PERIODOS } from "../recorte";

interface Props { valor: number | null; aoMudar: (dias: number | null) => void; }

// O recorte principal da tela: compras abertas nos últimos N dias. Sempre tem
// valor. Botões com aria-pressed, como a régua de fases: role="radio"
// prometeria ao leitor de tela navegação por setas que não existe aqui.
export function Periodo({ valor, aoMudar }: Props) {
  return (
    <div className="periodo" role="group" aria-label="Abertas nos últimos">
      <span className="periodo-rotulo">abertas nos últimos</span>
      {PERIODOS.map((p) => (
        <button
          key={p.rotulo}
          type="button"
          aria-pressed={valor === p.dias}
          className="periodo-opcao"
          onClick={() => aoMudar(p.dias)}
        >
          {p.rotulo}
        </button>
      ))}
    </div>
  );
}

import { useState } from "react";
import { dur } from "../formato";
import type { SetorParado } from "../recorte";

interface Props {
  setores: SetorParado[];
  ativo: string;
  aoSelecionar: (setor: string) => void;
}

const VISIVEIS = 5;

// Soma de atrasos passa de mil dias com facilidade: "2960d" não se lê.
const milhar = (d: number) => Math.round(d).toLocaleString("pt-BR");

// Quem segura as compras em andamento do recorte, do maior atraso somado para
// o menor. A barra é proporcional à soma de dias além do normal e leva a cor
// da pior compra do setor: o que é longo e o que é grave, numa linha só.
export function OndeParado({ setores, ativo, aoSelecionar }: Props) {
  const [todos, setTodos] = useState(false);
  if (setores.length === 0) return null;
  const maior = Math.max(...setores.map((s) => s.soma), 1);
  // O setor clicado continua visível mesmo fora dos cinco primeiros, senão o
  // filtro ligado some da tela e parece que a lista encolheu sozinha.
  const mostrar = todos ? setores
    : setores.filter((s, i) => i < VISIVEIS || s.setor === ativo);

  return (
    <section className="onde-parado" aria-label="Onde as compras estão paradas">
      <h2 className="secao-titulo">Onde está parado</h2>
      <ul>
        {mostrar.map((s) => (
          <li key={s.setor}>
            <button
              type="button"
              className="parado-item"
              aria-pressed={ativo === s.setor}
              onClick={() => aoSelecionar(ativo === s.setor ? "" : s.setor)}
            >
              <span className="parado-setor">
                {s.setor || "setor não informado"}
                {s.comRequisitante && <span className="selo">com a requisitante</span>}
              </span>
              <span className="parado-barra" aria-hidden="true">
                <span style={{
                  width: `${(s.soma / maior) * 100}%`,
                  background: s.faixa ? `var(--${s.faixa})` : "var(--age-0)",
                }} />
              </span>
              <span className="parado-num">
                <b>{s.n}</b> {s.n === 1 ? "compra" : "compras"}
              </span>
              <span className="parado-num">
                <b>{s.atrasadas}</b> {s.atrasadas === 1 ? "atrasada" : "atrasadas"}
              </span>
              <span className="parado-num" title="dias além do normal, somados">
                <b>{milhar(s.soma)}d</b> além do normal
              </span>
              <span className="parado-num">pior: <b>{dur(s.pior)}</b></span>
            </button>
          </li>
        ))}
      </ul>
      {setores.length > VISIVEIS && (
        <button type="button" className="limpar" onClick={() => setTodos(!todos)}>
          {todos ? "mostrar só os 5 primeiros" : `ver todos os ${setores.length} setores`}
        </button>
      )}
    </section>
  );
}

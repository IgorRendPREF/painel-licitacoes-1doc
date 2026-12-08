// Legenda das quatro bandas de atraso: a cor de "Além do normal" e da etapa
// reflete quantos dias o processo já passou da mediana daquela etapa. Os
// limiares numéricos vivem em consulta.py (FAIXAS); estes rótulos são texto
// de tela deste sistema, não vêm de nenhum endpoint.
const FAIXAS = [
  { tok: "age-0", rotulo: "até 15d além do normal" },
  { tok: "age-1", rotulo: "15 a 45d além" },
  { tok: "age-2", rotulo: "45 a 120d além" },
  { tok: "age-3", rotulo: "mais de 120d além" },
];

export function Faixa() {
  return (
    <div style={{ display: "flex", gap: "1rem", fontSize: "0.82rem", color: "var(--tinta-fraca)" }}>
      {FAIXAS.map((f) => (
        <span key={f.tok} style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
          <span
            aria-hidden="true"
            style={{
              width: 10, height: 10, borderRadius: "50%",
              background: `var(--${f.tok})`, display: "inline-block",
            }}
          />
          {f.rotulo}
        </span>
      ))}
    </div>
  );
}

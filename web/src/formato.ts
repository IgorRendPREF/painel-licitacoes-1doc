export function dias(n: number | null): string {
  return n === null || n === undefined ? "—" : `${n}d`;
}

// A mediana de uma etapa costuma ser fracionária, e uma passagem pode ser de
// minutos: "0,002 d" não se lê, "3min" sim.
export function dur(d: number | null): string {
  if (d === null || d === undefined) return "—";
  // Zero é caso especial, não "menos de um minuto": em "Além do normal", zero
  // é o piso de `_excesso()` (processo mais rápido que a mediana), e
  // "<1min" lia como "quase atrasado" para uma contratação que não atrasou.
  if (d === 0) return "0d";
  if (d * 1440 < 1) return "<1min";
  if (d < 1 / 24) return `${Math.round(d * 1440)}min`;
  if (d < 1) return `${Math.max(Math.round(d * 24), 1)}h`;
  return `${Math.round(d)}d`;
}

// DD/MM/AA a partir do "AAAA-MM-DD HH:MM:SS" que o banco guarda. Um lugar só:
// era um slice com dois replace embutido no meio do JSX.
export function data(iso: string | null): string {
  if (!iso) return "—";
  const [a, m, d] = iso.slice(0, 10).split("-");
  return a && m && d ? `${d}/${m}/${a.slice(2)}` : "—";
}

export function desdeColeta(iso: string | null, agora = new Date()): string {
  if (!iso) return "nunca";
  const t = new Date(iso.replace(" ", "T"));
  const h = Math.floor((agora.getTime() - t.getTime()) / 3_600_000);
  if (h < 1) return "agora há pouco";
  if (h < 24) return `há ${h} h`;
  const d = Math.floor(h / 24);
  return d === 1 ? "há 1 dia" : `há ${d} dias`;
}

import type { Linha } from "./tipos";

// Contagem por valor, genérica: serve tanto pra "setor onde está" (Filtros)
// quanto pra "secretaria" (BarraSecretarias). Sai do universo sem filtro que
// o chamador já busca — a opção precisa continuar existindo depois de
// filtrar, senão não há como voltar atrás.
export function contar<T, K extends keyof T>(linhas: T[], campo: K): Map<string, number> {
  const m = new Map<string, number>();
  for (const l of linhas) {
    const chave = String(l[campo]);
    m.set(chave, (m.get(chave) ?? 0) + 1);
  }
  return m;
}

// Mesmo literal do fallback de consulta.secretaria_de() no backend.
const OUTROS = "Outros";

export function secretariasOrdenadas(linhas: Linha[]): { secretaria: string; n: number }[] {
  const m = contar(linhas, "secretaria");
  return [...m.entries()]
    .map(([secretaria, n]) => ({ secretaria, n }))
    .sort((a, b) => b.n - a.n || a.secretaria.localeCompare(b.secretaria))
    // "Outros" é balde de setor sem mapeamento, não uma secretaria de
    // verdade — fica sempre por último, não importa o volume.
    .sort((a, b) => (a.secretaria === OUTROS ? 1 : 0) - (b.secretaria === OUTROS ? 1 : 0));
}

import type { Linha, Membro } from "./tipos";

export type Coluna =
  | "objeto" | "onde" | "aberta" | "dias" | "excesso" | "quieto";

// Coluna de número começa do maior: quem está parado há mais tempo é o que
// interessa. Coluna de texto começa de A a Z.
// "aberta" também: a compra mais nova primeiro.
export const DECRESCENTE_PRIMEIRO: Coluna[] = ["aberta", "dias", "excesso", "quieto"];

const texto = new Intl.Collator("pt-BR", { sensitivity: "base", numeric: true });

function valor(l: Linha, c: Coluna): string | number | null {
  switch (c) {
    case "objeto": return l.objeto;
    case "aberta": return l.aberta_em;   // ISO: ordem de texto é ordem de data
    case "onde": return l.ordem_elo;   // o desempate pela etapa vem depois
    case "dias": return l.dias;
    case "excesso": return l.excesso;
    case "quieto": return l.quieto;
  }
}

/** Ordena as linhas já carregadas. `coluna` nula devolve o array recebido,
 *  que já vem na ordem de gravidade decidida pelo servidor. */
export function ordenar(linhas: Linha[], coluna: Coluna | null, desc: boolean): Linha[] {
  if (coluna === null) return linhas;
  const sinal = desc ? -1 : 1;
  return [...linhas].sort((a, b) => {
    const va = valor(a, coluna);
    const vb = valor(b, coluna);
    // Nulo vai para o fim nas duas direções: ordenar null como zero mente.
    if (va === null && vb === null) return 0;
    if (va === null) return 1;
    if (vb === null) return -1;
    if (typeof va === "number" && typeof vb === "number") {
      if (va !== vb) return (va - vb) * sinal;
    } else {
      const c = texto.compare(String(va), String(vb));
      if (c !== 0) return c * sinal;
    }
    return coluna === "onde" ? texto.compare(a.etapa, b.etapa) * sinal : 0;
  });
}

export interface MembroComNivel { membro: Membro; nivel: number }

/** Profundidade de cada PA na cadeia, a partir de quem o gerou.
 *
 *  Os membros chegam do servidor em largura a partir da raiz, então o pai
 *  sempre aparece antes do filho e uma passada só basta. Pai que não está na
 *  cadeia (raiz anterior ao período coletado) vira raiz. */
export function comNivel(membros: Membro[]): MembroComNivel[] {
  const nivel = new Map<number, number>();
  return membros.map((m) => {
    const pai = m.id_emissao_base;
    const n = pai !== null && nivel.has(pai) ? (nivel.get(pai) as number) + 1 : 0;
    if (m.id_emissao !== null) nivel.set(m.id_emissao, n);
    return { membro: m, nivel: n };
  });
}

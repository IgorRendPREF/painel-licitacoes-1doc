import type { Linha } from "./tipos";

const CHAVE = "gargalos:faixas";
const ORDEM = ["age-0", "age-1", "age-2", "age-3"];

/** Quem subiu de faixa desde a última visita. Só piora conta: melhorar não é
 *  notícia numa tela cuja pergunta é "o que travou". */
export function piorou(
  linhas: Linha[], anterior: Record<string, string> | null,
): Set<number> {
  const saida = new Set<number>();
  if (!anterior) return saida;          // primeira visita não marca nada
  for (const l of linhas) {
    const antes = anterior[String(l.id)];
    if (!antes || !l.faixa) continue;
    if (ORDEM.indexOf(l.faixa) > ORDEM.indexOf(antes)) saida.add(l.id);
  }
  return saida;
}

// localStorage estoura em modo privado e com cota cheia. Marcador é conforto:
// a falha dele não pode derrubar a tela toda.
export function lerFaixas(): Record<string, string> | null {
  try {
    const t = localStorage.getItem(CHAVE);
    return t ? (JSON.parse(t) as Record<string, string>) : null;
  } catch {
    return null;
  }
}

export function gravarFaixas(linhas: Linha[]): void {
  const m: Record<string, string> = {};
  for (const l of linhas) if (l.faixa) m[String(l.id)] = l.faixa;
  try {
    localStorage.setItem(CHAVE, JSON.stringify(m));
  } catch {
    /* idem */
  }
}

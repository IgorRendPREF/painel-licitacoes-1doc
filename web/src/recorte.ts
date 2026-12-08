import type { Linha } from "./tipos";

// O servidor manda todas as compras de uma vez (/api/compras) e a tela recorta
// aqui. Cada agregado da tela é "o recorte menos um filtro" — a régua ignora a
// fase, o resumo de setores ignora o setor, a barra lateral ignora a
// secretaria —, e com funções puras sobre a mesma lista isso é um parâmetro
// (`exceto`), não uma chamada ao servidor por agregado.

export type Fase = "" | "instrucao" | "licitacao" | "contrato" | "contratada" | "encerrada";
export type Tramitou = "" | "ate7" | "ate30" | "mais30" | "mais90";

export interface Recorte {
  periodo: number | null;   // dias desde a abertura; null = tudo
  fase: Fase;               // "" = tudo que está em andamento
  tramitou: Tramitou;
  secretaria: string;
  setorDemandante: string;
  setor: string;            // onde está agora
  busca: string;
  soAtrasadas: boolean;
}

export const PERIODOS: { dias: number | null; rotulo: string }[] = [
  { dias: 30, rotulo: "30 dias" },
  { dias: 90, rotulo: "3 meses" },
  { dias: 180, rotulo: "6 meses" },
  { dias: 365, rotulo: "12 meses" },
  { dias: null, rotulo: "tudo" },
];

// 6 meses: cobre com folga a mediana (67 dias) e o p75 (102) do tempo da
// abertura ao contrato, medidos na base de 2026-10-15.
export const RECORTE_INICIAL: Recorte = {
  periodo: 180, fase: "", tramitou: "", secretaria: "", setorDemandante: "",
  setor: "", busca: "", soAtrasadas: false,
};

// Mesmo corte de consulta.LIMITE_ATRASO no servidor.
export const LIMITE_ATRASO = 15;

const semAcento = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

function passaTramitou(quieto: number | null, t: Tramitou): boolean {
  if (t === "") return true;
  if (quieto === null) return false;
  switch (t) {
    case "ate7": return quieto <= 7;
    case "ate30": return quieto <= 30;
    case "mais30": return quieto > 30;
    case "mais90": return quieto > 90;
  }
}

function passaFase(l: Linha, f: Fase): boolean {
  if (f === "contratada" || f === "encerrada") return l.situacao === f;
  return l.situacao === "andamento" && (f === "" || l.elo === f);
}

export function filtrar(
  linhas: Linha[], r: Recorte, exceto: (keyof Recorte)[] = [], hoje = new Date(),
): Linha[] {
  const usa = (k: keyof Recorte) => !exceto.includes(k);
  const desde = r.periodo === null ? null : hoje.getTime() - r.periodo * 86_400_000;
  const alvo = semAcento(r.busca.trim());
  return linhas.filter((l) => {
    if (usa("periodo") && desde !== null
        && (!l.aberta_em || Date.parse(`${l.aberta_em}T00:00:00`) < desde)) return false;
    if (usa("fase") && !passaFase(l, r.fase)) return false;
    if (usa("tramitou") && !passaTramitou(l.quieto, r.tramitou)) return false;
    if (usa("secretaria") && r.secretaria && l.secretaria !== r.secretaria) return false;
    if (usa("setorDemandante") && r.setorDemandante && l.demandante !== r.setorDemandante) return false;
    if (usa("setor") && r.setor && l.setor !== r.setor) return false;
    if (usa("soAtrasadas") && r.soAtrasadas && (l.excesso ?? -1) < LIMITE_ATRASO) return false;
    if (usa("busca") && alvo
        && !semAcento(l.objeto).includes(alvo) && !semAcento(l.pa).includes(alvo)) return false;
    return true;
  });
}

export function porFase(linhas: Linha[]): Record<Exclude<Fase, "">, number> {
  const n = { instrucao: 0, licitacao: 0, contrato: 0, contratada: 0, encerrada: 0 };
  for (const l of linhas) {
    if (l.situacao !== "andamento") n[l.situacao] += 1;
    else if (l.elo === "instrucao" || l.elo === "licitacao" || l.elo === "contrato") n[l.elo] += 1;
  }
  return n;
}

export interface SetorParado {
  setor: string; n: number; atrasadas: number; soma: number; pior: number;
  faixa: string | null;     // faixa da pior compra: a cor da linha
  comRequisitante: boolean;
}

/** Onde as compras em andamento estão paradas, do setor que segura mais
 *  atraso para o que segura menos. Pela soma de dias além do normal, não pela
 *  contagem: um setor com uma compra 200 dias atrasada pesa mais que um com
 *  cinco em dia. */
export function porSetor(linhas: Linha[]): SetorParado[] {
  const m = new Map<string, SetorParado>();
  for (const l of linhas) {
    if (l.situacao !== "andamento") continue;
    const s = m.get(l.setor)
      ?? { setor: l.setor, n: 0, atrasadas: 0, soma: 0, pior: 0, faixa: null,
           comRequisitante: false };
    const e = l.excesso ?? 0;
    s.n += 1;
    s.soma += e;
    if (s.n === 1 || e > s.pior) { s.pior = e; s.faixa = l.faixa; }
    if (e >= LIMITE_ATRASO) s.atrasadas += 1;
    if (l.com_requisitante) s.comRequisitante = true;
    m.set(l.setor, s);
  }
  return [...m.values()].sort((a, b) =>
    b.soma - a.soma || b.atrasadas - a.atrasadas || b.pior - a.pior
    || a.setor.localeCompare(b.setor));
}

// Mediana de menos de cinco números não informa nada: a frase some.
const MINIMO_LEAD = 5;

export function leadTime(linhas: Linha[]): { mediana: number; n: number } | null {
  const v = linhas.filter((l) => l.situacao === "contratada" && l.lead !== null)
    .map((l) => l.lead as number).sort((a, b) => a - b);
  if (v.length < MINIMO_LEAD) return null;
  const meio = Math.floor(v.length / 2);
  const mediana = v.length % 2 ? v[meio] : (v[meio - 1] + v[meio]) / 2;
  return { mediana, n: v.length };
}

/** O próximo período maior, para a tela vazia oferecer "ampliar". Nulo é
 *  "tudo" — o último degrau —, tanto na entrada quanto na saída. */
export function proximoPeriodo(p: number | null): number | null {
  if (p === null) return null;
  const i = PERIODOS.findIndex((x) => x.dias === p);
  const prox = PERIODOS[i + 1];
  return prox && prox.dias !== null ? prox.dias : null;
}

/** Quantos filtros "de estreitar" estão ligados. Período e fase ficam de
 *  fora: sempre têm valor e não se "limpam" — são o recorte, não um filtro. */
export function filtrosAtivos(r: Recorte): number {
  return [r.tramitou, r.secretaria, r.setorDemandante, r.setor, r.busca.trim()]
    .filter(Boolean).length + (r.soAtrasadas ? 1 : 0);
}

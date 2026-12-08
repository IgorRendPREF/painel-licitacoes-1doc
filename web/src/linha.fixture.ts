import type { Linha } from "./tipos";

/** Linha válida de compra em andamento, para teste. Uma fábrica só: eram três
 *  cópias, e cada campo novo em `Linha` tinha que ser lembrado nas três. */
export function linha(p: Partial<Linha> = {}): Linha {
  return {
    id: 1, objeto: "Obj", demandante: "Saúde", secretaria: "Saúde",
    onde: "Licitação · Publicação", elo: "licitacao", ordem_elo: 1, etapa: "Publicação",
    setor: "Central", pa: "1/2026", dias: 10, normal: 2, quieto: 3, excesso: 22.5,
    faixa: "age-2", parcial: false, irmaos: 0, cobrado_ha: null, ano: 2026, hash: "H1",
    pessoa: "", aberta_em: "2026-01-01", com_requisitante: false, situacao: "andamento",
    concluida_em: null, lead: null, ...p,
  };
}

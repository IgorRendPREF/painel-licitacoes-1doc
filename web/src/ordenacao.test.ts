import { describe, expect, it } from "vitest";
import { comNivel, ordenar } from "./ordenacao";
import type { Membro } from "./tipos";
import { linha } from "./linha.fixture";


function membro(p: Partial<Membro>): Membro {
  return {
    id_emissao: 1, id_emissao_base: null, hash: "H1", pa: "1/2026", assunto: "Pregão",
    elo: "instrucao", situacao: "Recebido", setor: "Central",
    etapa_atual: null, ultima_movimentacao: null, passagens: [], ...p,
  };
}

describe("ordenar", () => {
  it("ordena por data de abertura, nulo no fim nas duas direções", () => {
    const l = [linha({ id: 1, aberta_em: "2026-05-01" }), linha({ id: 2, aberta_em: null }),
               linha({ id: 3, aberta_em: "2026-09-01" })];
    expect(ordenar(l, "aberta", true).map((x) => x.id)).toEqual([3, 1, 2]);
    expect(ordenar(l, "aberta", false).map((x) => x.id)).toEqual([1, 3, 2]);
  });

  it("sem coluna escolhida devolve a ordem do servidor", () => {
    // A ordem padrão é a de gravidade, decidida no servidor: o terceiro
    // clique volta para ela em vez de inventar uma ordem própria.
    const l = [linha({ id: 1 }), linha({ id: 2 })];
    expect(ordenar(l, null, false)).toBe(l);
  });

  it("ordena número do maior para o menor quando desc", () => {
    const l = [linha({ id: 1, dias: 5 }), linha({ id: 2, dias: 50 })];
    expect(ordenar(l, "dias", true).map((x) => x.id)).toEqual([2, 1]);
    expect(ordenar(l, "dias", false).map((x) => x.id)).toEqual([1, 2]);
  });

  it("ordena texto ignorando acento e caixa", () => {
    const l = [linha({ id: 1, objeto: "Óleo" }), linha({ id: 2, objeto: "asfalto" })];
    expect(ordenar(l, "objeto", false).map((x) => x.id)).toEqual([2, 1]);
  });

  it("manda nulo para o fim nas duas direções", () => {
    // Ordenar null como zero mente: "normal —" não é "normal 0".
    const l = [linha({ id: 1, dias: null }), linha({ id: 2, dias: 7 })];
    expect(ordenar(l, "dias", true).map((x) => x.id)).toEqual([2, 1]);
    expect(ordenar(l, "dias", false).map((x) => x.id)).toEqual([2, 1]);
  });

  it("ordena Onde está pela posição no fluxo e depois pela etapa", () => {
    const l = [
      linha({ id: 1, ordem_elo: 2, etapa: "Assinatura" }),
      linha({ id: 2, ordem_elo: 0, etapa: "Dotação" }),
      linha({ id: 3, ordem_elo: 0, etapa: "Análise" }),
    ];
    expect(ordenar(l, "onde", false).map((x) => x.id)).toEqual([3, 2, 1]);
  });

  it("não muda o array recebido", () => {
    const l = [linha({ id: 1, dias: 5 }), linha({ id: 2, dias: 50 })];
    ordenar(l, "dias", true);
    expect(l.map((x) => x.id)).toEqual([1, 2]);
  });
});

describe("comNivel", () => {
  it("dá profundidade a cada PA a partir de quem o gerou", () => {
    const m = [
      membro({ id_emissao: 1, id_emissao_base: null }),
      membro({ id_emissao: 2, id_emissao_base: 1 }),
      membro({ id_emissao: 3, id_emissao_base: 2 }),
    ];
    expect(comNivel(m).map((x) => x.nivel)).toEqual([0, 1, 2]);
  });

  it("trata pai fora da cadeia como raiz", () => {
    // 23% das cadeias têm a raiz anterior ao período coletado.
    const m = [membro({ id_emissao: 9, id_emissao_base: 4 })];
    expect(comNivel(m)[0].nivel).toBe(0);
  });
});

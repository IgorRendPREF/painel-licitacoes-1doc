import { describe, expect, it } from "vitest";
import { linha } from "./linha.fixture";
import {
  filtrar, filtrosAtivos, leadTime, porFase, porSetor, proximoPeriodo, RECORTE_INICIAL,
} from "./recorte";
import type { Recorte } from "./recorte";

const HOJE = new Date("2026-10-15T12:00:00");
const haDias = (n: number) =>
  new Date(HOJE.getTime() - n * 86_400_000).toISOString().slice(0, 10);
const r = (p: Partial<Recorte>): Recorte => ({ ...RECORTE_INICIAL, periodo: null, ...p });
const ids = (l: { id: number }[]) => l.map((x) => x.id);

describe("filtrar", () => {
  it("período corta pela data de abertura; nulo mantém tudo", () => {
    const l = [linha({ id: 1, aberta_em: haDias(10) }), linha({ id: 2, aberta_em: haDias(40) })];
    expect(ids(filtrar(l, r({ periodo: 30 }), [], HOJE))).toEqual([1]);
    expect(ids(filtrar(l, r({ periodo: null }), [], HOJE))).toEqual([1, 2]);
  });

  it("compra sem data de abertura só aparece em 'tudo'", () => {
    const l = [linha({ id: 1, aberta_em: null })];
    expect(filtrar(l, r({ periodo: 365 }), [], HOJE)).toEqual([]);
    expect(ids(filtrar(l, r({ periodo: null }), [], HOJE))).toEqual([1]);
  });

  it("fase vazia mostra só o que está em andamento", () => {
    const l = [linha({ id: 1 }), linha({ id: 2, situacao: "contratada" })];
    expect(ids(filtrar(l, r({}), [], HOJE))).toEqual([1]);
  });

  it("fase por elo filtra o andamento; contratada e encerrada pela situação", () => {
    const l = [
      linha({ id: 1, elo: "instrucao" }), linha({ id: 2, elo: "licitacao" }),
      linha({ id: 3, situacao: "contratada", elo: "contrato" }),
      linha({ id: 4, situacao: "encerrada" }),
    ];
    expect(ids(filtrar(l, r({ fase: "licitacao" }), [], HOJE))).toEqual([2]);
    expect(ids(filtrar(l, r({ fase: "contratada" }), [], HOJE))).toEqual([3]);
    expect(ids(filtrar(l, r({ fase: "encerrada" }), [], HOJE))).toEqual([4]);
  });

  it("tramitou: andando e parado", () => {
    const l = [linha({ id: 1, quieto: 3 }), linha({ id: 2, quieto: 20 }),
               linha({ id: 3, quieto: 100 }), linha({ id: 4, quieto: null })];
    expect(ids(filtrar(l, r({ tramitou: "ate7" }), [], HOJE))).toEqual([1]);
    expect(ids(filtrar(l, r({ tramitou: "ate30" }), [], HOJE))).toEqual([1, 2]);
    expect(ids(filtrar(l, r({ tramitou: "mais30" }), [], HOJE))).toEqual([3]);
    expect(ids(filtrar(l, r({ tramitou: "mais90" }), [], HOJE))).toEqual([3]);
    expect(ids(filtrar(l, r({ tramitou: "" }), [], HOJE))).toEqual([1, 2, 3, 4]);
  });

  it("busca ignora acento e caixa, no objeto e no PA", () => {
    const l = [linha({ id: 1, objeto: "LUMINÁRIAS públicas" }), linha({ id: 2, pa: "9310/2026" })];
    expect(ids(filtrar(l, r({ busca: "luminarias" }), [], HOJE))).toEqual([1]);
    expect(ids(filtrar(l, r({ busca: "9310" }), [], HOJE))).toEqual([2]);
  });

  it("secretaria, setor demandante, setor e só atrasadas", () => {
    const l = [
      linha({ id: 1, secretaria: "Saúde", demandante: "Compras Saúde", setor: "A", excesso: 30 }),
      linha({ id: 2, secretaria: "Educação", demandante: "Compras Educação", setor: "B", excesso: 2 }),
    ];
    expect(ids(filtrar(l, r({ secretaria: "Saúde" }), [], HOJE))).toEqual([1]);
    expect(ids(filtrar(l, r({ setorDemandante: "Compras Educação" }), [], HOJE))).toEqual([2]);
    expect(ids(filtrar(l, r({ setor: "B" }), [], HOJE))).toEqual([2]);
    expect(ids(filtrar(l, r({ soAtrasadas: true }), [], HOJE))).toEqual([1]);
  });

  it("exceto ignora os filtros nomeados", () => {
    const l = [linha({ id: 1, setor: "A" }), linha({ id: 2, setor: "B" })];
    expect(ids(filtrar(l, r({ setor: "A" }), ["setor"], HOJE))).toEqual([1, 2]);
  });
});

describe("porSetor", () => {
  it("soma o excesso, conta atrasadas e ordena pela soma", () => {
    const s = porSetor([
      linha({ setor: "A", excesso: 10 }), linha({ setor: "A", excesso: 10 }),
      linha({ setor: "A", excesso: 10 }), linha({ setor: "B", excesso: 200 }),
      linha({ setor: "B", excesso: null }),
    ]);
    expect(s.map((x) => x.setor)).toEqual(["B", "A"]);
    expect(s[0]).toMatchObject({ n: 2, atrasadas: 1, soma: 200, pior: 200 });
    expect(s[1]).toMatchObject({ n: 3, atrasadas: 0, soma: 30, pior: 10 });
  });

  it("desempata pela contagem de atrasadas", () => {
    const s = porSetor([
      linha({ setor: "A", excesso: 20 }),
      linha({ setor: "B", excesso: 16 }), linha({ setor: "B", excesso: 4 }),
    ]);
    expect(s.map((x) => x.setor)).toEqual(["A", "B"]);
    const t = porSetor([
      linha({ setor: "A", excesso: 20 }),
      linha({ setor: "B", excesso: 10 }), linha({ setor: "B", excesso: 10 }),
    ]);
    expect(t.map((x) => x.setor)).toEqual(["A", "B"]);
  });

  it("marca o setor em que a compra voltou para a requisitante", () => {
    const s = porSetor([linha({ setor: "Compras Saúde", com_requisitante: true })]);
    expect(s[0].comRequisitante).toBe(true);
  });

  it("leva a faixa da pior compra do setor, para a cor", () => {
    // A cor codifica dias além do normal (DESIGN.md); os limiares ficam no
    // servidor, então a faixa vem da linha, não é recalculada aqui.
    const s = porSetor([linha({ setor: "A", excesso: 5, faixa: "age-0" }),
                        linha({ setor: "A", excesso: 130, faixa: "age-3" })]);
    expect(s[0].faixa).toBe("age-3");
  });

  it("ignora o que não está em andamento", () => {
    expect(porSetor([linha({ situacao: "contratada" })])).toEqual([]);
  });

  it("porSetor ignora o próprio filtro de setor", () => {
    // Senão clicar num setor encolhe o resumo para ele só e não dá para trocar.
    const l = [linha({ id: 1, setor: "A" }), linha({ id: 2, setor: "B" })];
    const s = porSetor(filtrar(l, r({ setor: "A" }), ["setor"], HOJE));
    expect(s.map((x) => x.setor).sort()).toEqual(["A", "B"]);
  });
});

describe("porFase", () => {
  it("conta as cinco fases", () => {
    expect(porFase([
      linha({ elo: "instrucao" }), linha({ elo: "licitacao" }), linha({ elo: "licitacao" }),
      linha({ elo: "contrato" }), linha({ situacao: "contratada", elo: "contrato" }),
      linha({ situacao: "encerrada" }),
    ])).toEqual({ instrucao: 1, licitacao: 2, contrato: 1, contratada: 1, encerrada: 1 });
  });
});

describe("leadTime", () => {
  const contratadas = (leads: number[]) =>
    leads.map((lead) => linha({ situacao: "contratada", lead }));

  it("abaixo de 5 contratadas não informa", () => {
    expect(leadTime(contratadas([10, 20, 30, 40]))).toBeNull();
  });

  it("com 5 ou mais, a mediana", () => {
    expect(leadTime(contratadas([10, 20, 30, 40, 500]))).toEqual({ mediana: 30, n: 5 });
    expect(leadTime(contratadas([10, 20, 30, 40, 50, 60]))).toEqual({ mediana: 35, n: 6 });
  });
});

describe("proximoPeriodo e filtrosAtivos", () => {
  it("amplia para o próximo período e para em 'tudo'", () => {
    expect(proximoPeriodo(30)).toBe(90);
    expect(proximoPeriodo(365)).toBeNull();
    expect(proximoPeriodo(null)).toBeNull();
  });

  it("período e fase não contam como filtro", () => {
    expect(filtrosAtivos(r({ periodo: 30, fase: "licitacao" }))).toBe(0);
    expect(filtrosAtivos(r({ busca: "x", setor: "A", tramitou: "ate7" }))).toBe(3);
  });
});

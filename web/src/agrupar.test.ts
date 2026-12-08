import { describe, expect, it } from "vitest";
import { contar, secretariasOrdenadas } from "./agrupar";
import { linha } from "./linha.fixture";

describe("contar", () => {
  it("agrupa e conta por campo", () => {
    const linhas = [{ x: "a" }, { x: "b" }, { x: "a" }];
    const m = contar(linhas, "x");
    expect(m.get("a")).toBe(2);
    expect(m.get("b")).toBe(1);
  });

  it("lista vazia dá mapa vazio", () => {
    expect(contar([], "x" as never).size).toBe(0);
  });
});


describe("secretariasOrdenadas", () => {
  it("ordena por volume decrescente", () => {
    const linhas = [
      linha({ id: 1, secretaria: "Secretaria de Educação" }),
      linha({ id: 2, secretaria: "Secretaria de Administração" }),
      linha({ id: 3, secretaria: "Secretaria de Administração" }),
    ];
    expect(secretariasOrdenadas(linhas)).toEqual([
      { secretaria: "Secretaria de Administração", n: 2 },
      { secretaria: "Secretaria de Educação", n: 1 },
    ]);
  });

  it("lista vazia dá lista vazia", () => {
    expect(secretariasOrdenadas([])).toEqual([]);
  });

  it("empate de contagem desempata em ordem alfabética", () => {
    const linhas = [
      linha({ id: 1, secretaria: "Secretaria de Educação" }),
      linha({ id: 2, secretaria: "Secretaria de Administração" }),
    ];
    expect(secretariasOrdenadas(linhas)).toEqual([
      { secretaria: "Secretaria de Administração", n: 1 },
      { secretaria: "Secretaria de Educação", n: 1 },
    ]);
  });

  it("Outros fica sempre por último, mesmo com mais volume que as outras", () => {
    const linhas = [
      linha({ id: 1, secretaria: "Outros" }),
      linha({ id: 2, secretaria: "Outros" }),
      linha({ id: 3, secretaria: "Outros" }),
      linha({ id: 4, secretaria: "Secretaria de Educação" }),
    ];
    expect(secretariasOrdenadas(linhas)).toEqual([
      { secretaria: "Secretaria de Educação", n: 1 },
      { secretaria: "Outros", n: 3 },
    ]);
  });
});

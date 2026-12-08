import { describe, expect, it } from "vitest";
import { piorou } from "./visita";
import { linha } from "./linha.fixture";

const linhaCom = (id: number, faixa: string | null) => linha({ id, faixa });

describe("piorou", () => {
  it("marca só quem subiu de faixa", () => {
    const antes = { "1": "age-0", "2": "age-2", "3": "age-1" };
    const agora = [linhaCom(1, "age-2"), linhaCom(2, "age-1"), linhaCom(3, "age-1")];
    expect([...piorou(agora, antes)]).toEqual([1]);
  });

  it("não marca nada na primeira visita", () => {
    // Marcar tudo ensinaria a ignorar o marcador já na primeira abertura.
    expect(piorou([linhaCom(1, "age-3")], null).size).toBe(0);
  });

  it("não marca contratação que ainda não existia nem quem não tem faixa", () => {
    expect(piorou([linhaCom(9, "age-3")], { "1": "age-0" }).size).toBe(0);
    expect(piorou([linhaCom(1, null)], { "1": "age-0" }).size).toBe(0);
  });
});

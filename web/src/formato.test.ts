import { describe, expect, it } from "vitest";
import { dias, dur, data, desdeColeta } from "./formato";

describe("formato", () => {
  it("mostra travessão quando não há dias", () => {
    expect(dias(null)).toBe("—");
    expect(dias(41)).toBe("41d");
  });

  it("mostra mediana curta em horas quando é menos de um dia", () => {
    expect(dur(0.25)).toBe("6h");
    expect(dur(7.4)).toBe("7d");
    expect(dur(null)).toBe("—");
  });

  it("mostra data em DD/MM/AA", () => {
    expect(data("2026-07-26 18:34:00")).toBe("26/07/26");
    expect(data("2024-01-05")).toBe("05/01/24");
    expect(data(null)).toBe("—");
  });

  it("mostra passagem curta em minutos", () => {
    // Transição de três minutos aparecia como "1h": a tela mentia sobre onde
    // o tempo foi.
    expect(dur(3 / 1440)).toBe("3min");
    expect(dur(0.25)).toBe("6h");
  });

  it("mostra zero como '0d', não '<1min'", () => {
    // Zero é o piso de excesso (processo mais rápido que a mediana da etapa):
    // "<1min" na coluna "Além do normal" lia como "quase atrasado" para uma
    // contratação que não atrasou nada.
    expect(dur(0)).toBe("0d");
  });

  it("diz há quanto tempo foi a coleta", () => {
    const agora = new Date("2026-07-28T15:00:00");
    expect(desdeColeta("2026-07-28 14:00:00", agora)).toBe("há 1 h");
    expect(desdeColeta("2026-07-26 15:00:00", agora)).toBe("há 2 dias");
    expect(desdeColeta(null, agora)).toBe("nunca");
  });
});

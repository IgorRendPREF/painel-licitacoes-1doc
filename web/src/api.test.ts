import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, lerColeta } from "./api";

function resposta(status: number, corpo: string, tipo: string) {
  return new Response(corpo, { status, headers: { "Content-Type": tipo } });
}

afterEach(() => { vi.unstubAllGlobals(); });

describe("ErroApi", () => {
  it("carrega o motivo que o servidor deu", async () => {
    vi.stubGlobal("fetch", async () =>
      resposta(409, JSON.stringify({ detail: "saiu do ciclo de compra" }), "application/json"));
    const e = await lerColeta().catch((x) => x);
    expect(e).toBeInstanceOf(ErroApi);
    expect(e.status).toBe(409);
    expect(e.detalhe).toBe("saiu do ciclo de compra");
  });

  it("resposta sem JSON deixa o motivo indefinido", async () => {
    // Rede caída ou 502 de proxy: não há explicação de negócio para mostrar,
    // e quem trata cai na mensagem de falha técnica.
    vi.stubGlobal("fetch", async () => resposta(502, "<html>proxy</html>", "text/html"));
    const e = await lerColeta().catch((x) => x);
    expect(e.detalhe).toBeUndefined();
  });

  it("detail que não é string deixa o motivo indefinido", async () => {
    // O 422 de validação do FastAPI traz `detail` como lista de objetos.
    // Jogar isso na tela mostraria "[object Object]" ao usuário.
    vi.stubGlobal("fetch", async () =>
      resposta(422, JSON.stringify({ detail: [{ msg: "campo inválido" }] }), "application/json"));
    const e = await lerColeta().catch((x) => x);
    expect(e.detalhe).toBeUndefined();
  });
});

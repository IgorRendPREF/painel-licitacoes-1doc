import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { Periodo } from "./Periodo";

describe("Periodo", () => {
  it("é um grupo de botões alternáveis, não um radiogroup sem setas", () => {
    // role="radio" promete navegação por setas que não existe; com
    // aria-pressed cada opção é um botão comum, igual à régua de fases.
    const html = renderToStaticMarkup(<Periodo valor={180} aoMudar={() => {}} />);
    expect(html).not.toContain('role="radio');
    expect(html.match(/aria-pressed="true"/g)?.length).toBe(1);
    expect(html).toMatch(/aria-pressed="true"[^>]*>6 meses</);
  });
});

# -*- coding: utf-8 -*-
"""Verifica os pares de contraste dos tokens do web/src/estilo.css (WCAG 2.1).
Irmão de verifica_contraste.py, que checa o painel de parede: os tokens não
são intercambiáveis. Era verifica_contraste_claro.py até o painel do
Secretário virar tema escuro; renomeado para não afirmar um tema que não
existe mais."""
import math

TOKENS = {
    "bg":          (0.175, 0.008, 43),
    "surface":     (0.232, 0.010, 43),
    "selo-bg":     (0.300, 0.012, 43),   # dobra como fundo de badge e de campo
    "line":        (0.520, 0.016, 43),
    "ink":         (0.970, 0.004, 43),
    "ink-muted":   (0.760, 0.012, 43),
    "age-0":       (0.720, 0.020, 43),
    "age-1":       (0.800, 0.130, 68),
    "age-2":       (0.720, 0.195, 43),
    "age-3":       (0.655, 0.205, 22),
    "marca":       (0.660, 0.140, 150),  # verde do brasão, único acento de UI
    "marca-texto": (0.160, 0.030, 150),
}


def oklch_para_srgb(L, C, h_graus):
    h = math.radians(h_graus)
    a, b = C * math.cos(h), C * math.sin(h)
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bb = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return [max(0.0, min(1.0, v)) for v in (r, g, bb)]


def luminancia(lin_rgb):
    def canal(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    # oklch_para_srgb devolve sRGB linear-ish; aplicamos a curva de transferência
    srgb = [1.055 * (v ** (1 / 2.4)) - 0.055 if v > 0.0031308 else 12.92 * v
            for v in lin_rgb]
    r, g, b = (canal(v) for v in srgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def hexa(lin_rgb):
    srgb = [1.055 * (v ** (1 / 2.4)) - 0.055 if v > 0.0031308 else 12.92 * v
            for v in lin_rgb]
    return "#" + "".join(f"{round(max(0, min(1, v)) * 255):02x}" for v in srgb)


def razao(a, b):
    la, lb = luminancia(TOKENS_RGB[a]), luminancia(TOKENS_RGB[b])
    claro, escuro = max(la, lb), min(la, lb)
    return (claro + 0.05) / (escuro + 0.05)


TOKENS_RGB = {k: oklch_para_srgb(*v) for k, v in TOKENS.items()}

PARES_CORPO = [("ink", "bg"), ("ink", "surface"), ("ink", "selo-bg"),
               ("ink-muted", "bg"), ("ink-muted", "surface"),
               ("marca-texto", "marca")]
# As cores de idade pintam texto de tabela em 0.98rem (etapa, "Parado há"),
# abaixo do piso de "texto grande" do WCAG (18,66px em negrito). Por isso
# entram no piso de corpo (4.5:1), não no de 3:1.
PARES_IDADE = [("age-0", "bg"), ("age-1", "bg"), ("age-2", "bg"), ("age-3", "bg"),
               ("age-0", "surface"), ("age-1", "surface"),
               ("age-2", "surface"), ("age-3", "surface")]

# --line não é só divisória decorativa: é a borda de campo (.campo), botão
# (.btn) e das fichas/chips. Fronteira de componente de interface pede WCAG
# 1.4.11: 3:1. --marca como borda/foco entra no mesmo piso.
PARES_BORDA = [("line", "bg"), ("line", "surface"), ("marca", "bg"), ("marca", "surface")]

# .selo (badges "parcial", "+N no mesmo nível") roda a 0.72rem/600 (~11,5px):
# não chega no piso de "texto grande" do WCAG, então entra no piso de corpo.
PARES_SELO = [("ink", "selo-bg")]

print("token         hex")
for k in TOKENS:
    print(f"  {k:<13}{hexa(TOKENS_RGB[k])}")

falhas = 0
print("\nCORPO (piso 4.5:1)")
for f, fundo in PARES_CORPO:
    r = razao(f, fundo)
    ok = r >= 4.5
    falhas += not ok
    print(f"  {f:<13} sobre {fundo:<9} {r:5.2f}:1  {'ok' if ok else 'FALHA'}")

print("\nCORES DE IDADE (piso 4.5:1, texto de corpo)")
for f, fundo in PARES_IDADE:
    r = razao(f, fundo)
    ok = r >= 4.5
    falhas += not ok
    print(f"  {f:<13} sobre {fundo:<9} {r:5.2f}:1  {'ok' if ok else 'FALHA'}")

print("\nBORDA DE COMPONENTE (piso 3:1, WCAG 1.4.11)")
for f, fundo in PARES_BORDA:
    r = razao(f, fundo)
    ok = r >= 3.0
    falhas += not ok
    print(f"  {f:<13} sobre {fundo:<9} {r:5.2f}:1  {'ok' if ok else 'FALHA'}")

print("\nSELO (piso 4.5:1, texto de badge)")
for f, fundo in PARES_SELO:
    r = razao(f, fundo)
    ok = r >= 4.5
    falhas += not ok
    print(f"  {f:<13} sobre {fundo:<9} {r:5.2f}:1  {'ok' if ok else 'FALHA'}")

print(f"\n{'TODOS OS PARES PASSAM' if not falhas else str(falhas) + ' FALHA(S)'}")

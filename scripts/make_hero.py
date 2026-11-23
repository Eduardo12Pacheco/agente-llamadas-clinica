#!/usr/bin/env python3
# ruff: noqa: E501, RUF001
"""Generate the project-native hero SVGs from the DESIGN.md tokens (T23, S57).

The output is deterministic: two runs byte-identical, no timestamps, no random
values. ``python scripts/make_hero.py`` writes both files and
``python scripts/make_hero.py --check`` fails when a committed file drifts.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"

WIDTH = 1200
HEIGHT = 360

LIGHT = {
    "bg": "#F7F8FA",
    "surface": "#FFFFFF",
    "surface2": "#F1F3F6",
    "border": "#E3E6EB",
    "text": "#14181F",
    "muted": "#5B6472",
    "subtle": "#64707F",
    "accent": "#0F766E",
    "accent_fg": "#FFFFFF",
    "accent_soft": "#E6F4F2",
    "success": "#15803D",
}

DARK = {
    "bg": "#0E1116",
    "surface": "#151A21",
    "surface2": "#1B212A",
    "border": "#262D38",
    "text": "#E8EBF0",
    "muted": "#97A1B0",
    "subtle": "#8A94A5",
    "accent": "#2DD4BF",
    "accent_fg": "#04201D",
    "accent_soft": "#0F2E2B",
    "success": "#4ADE80",
}

# Fixed waveform envelope: a caller phrase turning into structured data.
WAVE = (
    0.18,
    0.32,
    0.55,
    0.82,
    0.61,
    0.94,
    0.72,
    0.44,
    0.86,
    0.67,
    0.38,
    0.58,
    0.29,
    0.72,
    0.48,
    0.91,
    0.64,
    0.35,
    0.51,
    0.24,
    0.16,
)


def _svg(theme: str, colors: dict[str, str]) -> str:
    wave_bars = []
    x = 64
    center = 188
    for amplitude in WAVE:
        height = max(6, round(amplitude * 92))
        wave_bars.append(
            f'<rect x="{x}" y="{center - height // 2}" width="8" height="{height}" '
            f'rx="4" fill="{colors["accent"]}" opacity="{0.55 + amplitude * 0.45:.2f}"/>'
        )
        x += 14

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" role="img" aria-labelledby="hero-title hero-desc">
  <title id="hero-title">Clínica Dental Ceibo — recepción telefónica con agentes de IA</title>
  <desc id="hero-desc">Una onda de voz entra por la puerta de políticas y termina en una cita confirmada.</desc>
  <rect width="{WIDTH}" height="{HEIGHT}" rx="16" fill="{colors["bg"]}"/>
  <rect x="1" y="1" width="{WIDTH - 2}" height="{HEIGHT - 2}" rx="15" fill="none" stroke="{colors["border"]}"/>

  <g id="brand">
    <circle cx="64" cy="56" r="18" fill="{colors["accent_soft"]}" stroke="{colors["accent"]}" stroke-width="1.5"/>
    <path d="M56 62c2-10 5-16 8-16s6 6 8 16c-3 3-13 3-16 0Z" fill="{colors["accent"]}"/>
    <text x="92" y="52" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="15" font-weight="600" fill="{colors["text"]}">Clínica Dental Ceibo</text>
    <text x="92" y="72" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["muted"]}">Recepción telefónica con agentes de IA</text>
  </g>

  <g id="waveform">
    <text x="64" y="106" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="500" letter-spacing="1.4" fill="{colors["subtle"]}">LLAMADA</text>
    <rect x="48" y="122" width="332" height="132" rx="10" fill="{colors["surface"]}" stroke="{colors["border"]}"/>
    {"".join(wave_bars)}
    <text x="64" y="278" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["muted"]}">Voz del paciente · PCM 16 kHz</text>
  </g>

  <path d="M392 188h44" stroke="{colors["border"]}" stroke-width="2"/>
  <path d="m430 182 8 6-8 6" fill="none" stroke="{colors["accent"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>

  <g id="policy-gate">
    <text x="452" y="106" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="500" letter-spacing="1.4" fill="{colors["subtle"]}">CONTROLES</text>
    <rect x="436" y="122" width="300" height="132" rx="10" fill="{colors["surface"]}" stroke="{colors["border"]}"/>
    <path d="M482 148l30-11 30 11v30c0 20-13 34-30 41-17-7-30-21-30-41Z" fill="{colors["accent_soft"]}" stroke="{colors["accent"]}" stroke-width="1.5"/>
    <path d="m496 178 10 10 20-22" fill="none" stroke="{colors["accent"]}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="560" y="172" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="14" font-weight="600" fill="{colors["text"]}">Puerta de políticas</text>
    <text x="560" y="192" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["muted"]}">identidad · riesgo · P0–P4</text>
    <text x="560" y="212" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["muted"]}">confirmación hablada</text>
    <text x="452" y="278" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["muted"]}">Código determinista, no prompt</text>
  </g>

  <path d="M744 188h44" stroke="{colors["border"]}" stroke-width="2"/>
  <path d="m782 182 8 6-8 6" fill="none" stroke="{colors["accent"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>

  <g id="calendar">
    <text x="804" y="106" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="500" letter-spacing="1.4" fill="{colors["subtle"]}">RESULTADO</text>
    <rect x="788" y="122" width="348" height="132" rx="10" fill="{colors["surface"]}" stroke="{colors["border"]}"/>
    <rect x="814" y="146" width="132" height="88" rx="8" fill="{colors["surface2"]}" stroke="{colors["border"]}"/>
    <rect x="814" y="146" width="132" height="20" rx="8" fill="{colors["accent"]}"/>
    <rect x="814" y="158" width="132" height="8" fill="{colors["accent"]}"/>
    <g fill="{colors["muted"]}">
      <rect x="824" y="176" width="12" height="8" rx="2"/>
      <rect x="844" y="176" width="12" height="8" rx="2"/>
      <rect x="864" y="176" width="12" height="8" rx="2"/>
      <rect x="884" y="176" width="12" height="8" rx="2"/>
      <rect x="904" y="176" width="12" height="8" rx="2"/>
      <rect x="824" y="192" width="12" height="8" rx="2"/>
      <rect x="844" y="192" width="12" height="8" rx="2"/>
      <rect x="884" y="192" width="12" height="8" rx="2"/>
      <rect x="904" y="192" width="12" height="8" rx="2"/>
      <rect x="824" y="208" width="12" height="8" rx="2"/>
      <rect x="844" y="208" width="12" height="8" rx="2"/>
      <rect x="864" y="208" width="12" height="8" rx="2"/>
      <rect x="884" y="208" width="12" height="8" rx="2"/>
      <rect x="904" y="208" width="12" height="8" rx="2"/>
    </g>
    <rect x="864" y="192" width="12" height="8" rx="2" fill="{colors["accent"]}"/>
    <text x="966" y="164" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="14" font-weight="600" fill="{colors["text"]}">Cita confirmada</text>
    <text x="966" y="184" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["muted"]}">Limpieza · Urdesa</text>
    <text x="966" y="204" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["muted"]}">Lectura de vuelta</text>
    <text x="966" y="224" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["success"]}">Auditoría encadenada</text>
    <text x="804" y="278" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="12" fill="{colors["muted"]}">Cada turno queda trazado</text>
  </g>

  <text x="1136" y="332" text-anchor="end" font-family="Inter, ui-sans-serif, system-ui, sans-serif" font-size="11" fill="{colors["subtle"]}">Clínica ficticia · datos sintéticos · {theme}</text>
</svg>
"""


def render() -> dict[str, str]:
    return {
        "hero-light.svg": _svg("light", LIGHT),
        "hero-dark.svg": _svg("dark", DARK),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the light and dark hero SVGs.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Fail when a committed SVG differs from the generated output.",
    )
    args = parser.parse_args(argv)
    assets = render()
    drift = False
    ASSETS.mkdir(parents=True, exist_ok=True)
    for filename, content in assets.items():
        target = ASSETS / filename
        if args.check:
            current = target.read_text(encoding="utf-8") if target.is_file() else ""
            if current != content:
                print(
                    f"make_hero: {target} is out of date; run scripts/make_hero.py",
                    file=sys.stderr,
                )
                drift = True
        else:
            target.write_text(content, encoding="utf-8")
    return 1 if drift else 0


if __name__ == "__main__":
    raise SystemExit(main())

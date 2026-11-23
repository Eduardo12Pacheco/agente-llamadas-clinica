"""Delivery documentation checks (T23, S57).

The READMEs are product documentation, not free-form notes: they must stay within
their line budget, cross-link each other, embed the real generated graph and the
measured results, and every relative link (including the SVG hero sources) must
resolve from a fresh checkout.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
README = ROOT / "README.md"
README_EN = ROOT / "README.en.md"
ADR_DIR = DOCS / "adr"

REQUIRED_DOCS = (
    README,
    README_EN,
    DOCS / "ARCHITECTURE.md",
    DOCS / "POLICY.md",
    DOCS / "CHANNELS.md",
    DOCS / "SIP.md",
    DOCS / "SDK.md",
    DOCS / "PACKAGING.md",
    DOCS / "VOICE.md",
    DOCS / "DEMO.md",
    DOCS / "TROUBLESHOOTING.md",
    DOCS / "CONFIGURATION.md",
    DOCS / "EVAL.md",
    DOCS / "THIRD_PARTY.md",
    DOCS / "graph.md",
    ROOT / "scripts" / "make_hero.py",
    ROOT / "scripts" / "capture_media.sh",
    DOCS / "assets" / "hero-light.svg",
    DOCS / "assets" / "hero-dark.svg",
    DOCS / "assets" / "demo.gif",
)

README_SECTIONS = (
    "## Qué demuestra",
    "## Inicio rápido",
    "## Arquitectura",
    "## Resultados de evaluación",
    "## Capturas",
    "## Limitaciones",
    "## Licencia",
)

README_EN_SECTIONS = (
    "## What it demonstrates",
    "## Quickstart",
    "## Architecture",
    "## Evaluation results",
    "## Screenshots",
    "## Limitations",
    "## License",
)

ADR_HEADINGS = (
    "## Context",
    "## Decision",
    "## Consequences",
    "## Alternatives considered",
)

MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_ASSET = re.compile(r'(?:href|src)="([^"]+)"')
PATH_MARKERS = ("/home/", "C:\\Users", "/Users/")
GIF_LIMIT = 6_291_456
SCREENSHOTS = {
    "agenda",
    "ajustes",
    "aprobaciones",
    "auditoria",
    "evaluacion",
    "llamadas",
    "simulador",
    "trazas",
}
MERMAID_BLOCK = re.compile(r"```mermaid\n(.*?)```", re.DOTALL)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _markdown_files() -> list[Path]:
    return [README, README_EN, *sorted(DOCS.glob("*.md")), *sorted(ADR_DIR.glob("*.md"))]


def _graph_mermaid() -> str:
    match = MERMAID_BLOCK.search(_text(DOCS / "graph.md"))
    assert match is not None, "docs/graph.md must contain a mermaid block"
    body = match.group(1).strip()
    # The README embeds the graph definition; the YAML config block is renderer
    # presentation only, so it is intentionally left out of the README copy.
    return body[body.index("graph TD;") :]


def test_required_delivery_documents_exist() -> None:
    missing = [str(path.relative_to(ROOT)) for path in REQUIRED_DOCS if not path.is_file()]
    assert not missing, f"missing delivery documents: {missing}"


def test_readme_stays_within_the_line_budget_and_keeps_its_structure() -> None:
    lines = _text(README).splitlines()
    assert len(lines) <= 170, f"README.md has {len(lines)} lines (limit 170)"
    readme = "\n".join(lines)
    for heading in README_SECTIONS:
        assert heading in readme, f"README.md is missing {heading!r}"


def test_english_readme_mirrors_the_spanish_structure() -> None:
    readme_en = _text(README_EN)
    for heading in README_EN_SECTIONS:
        assert heading in readme_en, f"README.en.md is missing {heading!r}"
    assert "README.md" in readme_en
    assert "README.en.md" in _text(README)


def test_readmes_use_the_light_and_dark_hero_picture() -> None:
    for path in (README, README_EN):
        text = _text(path)
        assert "<picture>" in text, f"{path.name} must use a <picture> hero"
        assert "hero-light.svg" in text
        assert "hero-dark.svg" in text


def test_no_todo_fixme_or_placeholder_language_in_delivery_docs() -> None:
    placeholders = re.compile(r"\bTODO\b|\bFIXME\b")
    forbidden = ("en construcción", "under construction")
    offenders: list[str] = []
    for path in _markdown_files():
        text = _text(path)
        if placeholders.search(text):
            offenders.append(f"{path.relative_to(ROOT)}: TODO/FIXME")
        lowered = text.lower()
        for marker in forbidden:
            if marker in lowered:
                offenders.append(f"{path.relative_to(ROOT)}: {marker}")
    assert not offenders, f"placeholder text left in docs: {offenders}"


def test_every_relative_link_and_html_asset_resolves() -> None:
    offenders: list[str] = []
    for path in _markdown_files():
        text = _text(path)
        targets = [*MARKDOWN_LINK.findall(text), *HTML_ASSET.findall(text)]
        for raw in targets:
            target = raw.strip()
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "data:")):
                continue
            if target.startswith(("tel:", "javascript:")):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            resolved = (path.parent / clean).resolve()
            if not resolved.exists():
                offenders.append(f"{path.relative_to(ROOT)} -> {target}")
    assert not offenders, f"broken relative links: {offenders}"


def test_docs_do_not_leak_absolute_home_paths() -> None:
    offenders: list[str] = []
    for path in _markdown_files():
        text = _text(path)
        for marker in PATH_MARKERS:
            if marker in text:
                offenders.append(f"{path.relative_to(ROOT)}: {marker}")
    assert not offenders, f"absolute home paths in docs: {offenders}"


def test_adr_inventory_reaches_eight_with_the_required_headings() -> None:
    adrs = sorted(
        path
        for path in ADR_DIR.glob("0*.md")
        if path.name[:4].isdigit() and not path.name.startswith("0000-")
    )
    assert len(adrs) >= 8, f"expected at least 8 ADRs, found {len(adrs)}"
    for path in adrs:
        text = _text(path)
        for heading in ADR_HEADINGS:
            assert heading in text, f"{path.name} is missing {heading!r}"


def test_hero_svgs_are_valid_themed_vector_assets() -> None:
    expectations = {
        "hero-light.svg": ("#F7F8FA", "#0F766E"),
        "hero-dark.svg": ("#0E1116", "#2DD4BF"),
    }
    for filename, (background, accent) in expectations.items():
        path = DOCS / "assets" / filename
        tree = ElementTree.parse(path)  # noqa: S314 - committed, generated local asset
        root = tree.getroot()
        assert root.tag.endswith("svg"), f"{filename} is not an SVG document"
        text = _text(path)
        assert background in text, f"{filename} does not use its DESIGN background token"
        assert accent in text, f"{filename} does not use its DESIGN accent token"
        for motif in ("waveform", "policy-gate", "calendar"):
            assert f'id="{motif}"' in text, f"{filename} is missing the {motif} motif"


def test_hero_generator_is_deterministic_and_matches_the_committed_assets() -> None:
    result = subprocess.run(  # noqa: S603 - fixed, local script under the repository
        [sys.executable, str(ROOT / "scripts" / "make_hero.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_readme_embeds_the_generated_graph_and_an_architecture_diagram() -> None:
    readme = _text(README)
    blocks = MERMAID_BLOCK.findall(readme)
    assert len(blocks) >= 2, "README.md must embed an architecture and the generated graph"
    graph = _graph_mermaid()
    assert graph in readme, "README.md must embed the mermaid graph generated in docs/graph.md"
    assert "domain" in readme
    assert "application" in readme
    assert "adapters" in readme


def test_readme_reports_the_measured_results() -> None:
    readme = _text(README)
    eval_doc = _text(DOCS / "EVAL.md")
    fake = json.loads(_text(ROOT / "evals" / "reports" / "fake-ci.json"))["metrics"]
    ollama = json.loads(_text(ROOT / "evals" / "reports" / "ollama-qwen2.5-7b-instruct.json"))[
        "metrics"
    ]
    audio = json.loads(_text(ROOT / "evals" / "reports" / "audio-base.json"))["metrics"]
    assert fake["success_rate"] == 1.0
    assert ollama["success_rate"] == 0.25
    assert audio["wer"] == 0.3108
    assert audio["cedula_exact"] == 0.1667
    for measured in ("100.0 %", "25.0 %", "0.7500"):
        assert measured in eval_doc, f"docs/EVAL.md no longer reports {measured!r}"
    for measured in ("100.0 %", "25.0 %", "0.3108", "16.7 %"):
        assert measured in readme, f"README.md does not report the measured {measured!r}"


def test_media_assets_are_within_the_release_limits() -> None:
    gif = DOCS / "assets" / "demo.gif"
    assert gif.stat().st_size <= GIF_LIMIT, f"demo.gif is {gif.stat().st_size} bytes"
    screenshots = sorted((DOCS / "assets" / "screenshots").glob("*.png"))
    assert len(screenshots) == 16
    names = {path.stem for path in screenshots}
    assert names == {f"{screen}-{theme}" for screen in SCREENSHOTS for theme in ("light", "dark")}

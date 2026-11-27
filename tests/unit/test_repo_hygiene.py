"""Repository hygiene checks from the T26 fix round.

The default end-to-end suite is a read-only verification: it must never rewrite the
committed screenshots or media. Capture is an explicit, opt-in command. The READMEs
must also state the honest release state instead of pointing at assets that do not
exist yet.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "ui"
DOCS = ROOT / "docs"
README = ROOT / "README.md"
README_EN = ROOT / "README.en.md"
CHANGELOG = ROOT / "CHANGELOG.md"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    lines = text.splitlines()
    start = lines.index(heading)
    end = next(
        (index for index in range(start + 1, len(lines)) if lines[index].startswith("## ")),
        len(lines),
    )
    return "\n".join(lines[start:end])


def test_default_e2e_excludes_the_opt_in_capture_suite() -> None:
    scripts = json.loads(_text(UI / "package.json"))["scripts"]
    assert "--grep-invert @capture" in scripts["e2e"], (
        "the default e2e run must exclude the capture specs that rewrite docs/assets"
    )
    assert "--grep @capture" in scripts["capture"], (
        "an explicit 'capture' script must run only the screenshot/media specs"
    )

    capture_spec = _text(UI / "e2e" / "capture.spec.ts")
    titles = re.findall(r'\btest\("([^"]+)"', capture_spec)
    assert len(titles) == 2, f"unexpected capture test inventory: {titles}"
    assert all(title.startswith("@capture ") for title in titles), (
        f"every capture test needs the @capture tag: {titles}"
    )


def test_ci_runs_only_the_non_capture_e2e_suite() -> None:
    workflow = _text(CI_WORKFLOW)
    assert "pnpm --dir ui e2e" in workflow
    assert "pnpm --dir ui capture" not in workflow


def test_capture_command_is_documented_where_media_is_described() -> None:
    documented = [path.name for path in DOCS.glob("*.md") if "pnpm --dir ui capture" in _text(path)]
    assert documented, "docs/ must document the explicit 'pnpm --dir ui capture' command"
    for readme in (README, README_EN):
        assert "pnpm --dir ui capture" in _text(readme)


def test_readmes_announce_the_pending_release_above_the_quickstart() -> None:
    cases = (
        (README, "## Inicio rápido", ("v0.1.0", "pendiente", "código fuente")),
        (README_EN, "## Quickstart", ("v0.1.0", "pending", "source")),
    )
    for path, heading, markers in cases:
        lines = _text(path).splitlines()
        index = lines.index(heading)
        above = "\n".join(lines[max(0, index - 4) : index]).lower()
        for marker in markers:
            assert marker.lower() in above, f"{path.name}: {marker!r} missing above {heading}"
        quickstart = _section(_text(path), heading)
        assert "uv sync --locked" in quickstart, f"{path.name} lacks the from-source command"


def test_readmes_limit_windows_and_macos_to_never_built() -> None:
    spanish = _section(_text(README), "## Limitaciones")
    english = _section(_text(README_EN), "## Limitations")
    assert "nunca se construyeron" in spanish, (
        "README.md must say the Windows/macOS bundles were never built"
    )
    assert "sin runner" in spanish, "README.md must explain that no runner built the bundles"
    assert "never built" in english, (
        "README.en.md must say the Windows/macOS bundles were never built"
    )
    assert "no runner" in english, "README.en.md must explain that no runner built the bundles"
    assert "no están probados en CI" in spanish
    assert "not CI-tested" in english
    for limitation in (spanish, english):
        lowered = limitation.lower()
        assert "release `v0.1.0`" in lowered
    assert "25 %" in spanish, "the measured qwen2.5 success rate must stay visible"
    assert "16.7 %" in spanish, "the measured national-ID exact match must stay visible"


def test_changelog_does_not_present_0_1_0_as_published() -> None:
    text = _text(CHANGELOG)
    head = text[:1500].lower()
    assert "0.1.0" in head
    assert "no publicado" in head or "not published" in head, (
        "CHANGELOG.md must state that 0.1.0 is prepared but not published"
    )

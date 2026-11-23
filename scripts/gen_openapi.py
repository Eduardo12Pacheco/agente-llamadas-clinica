"""Generate or verify ``docs/openapi.json`` from the FastAPI app (T14).

The document is committed so reviewers can read the API contract without
starting the server. ``--check`` fails when the committed file drifts.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from clinic_voice_agent.adapters.api.app import create_app, dump_openapi
from clinic_voice_agent.config import Settings

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs" / "openapi.json"


def build_document() -> str:
    """Create the app against a throwaway home and serialize its OpenAPI schema."""
    with tempfile.TemporaryDirectory(prefix="clinic-openapi-") as raw_home:
        settings = Settings(
            home=Path(raw_home),
            demo=True,
            llm_provider="fake",
            embed_provider="fake",
            stt_provider="fake",
            tts_engine="fake",
        )
        return dump_openapi(create_app(settings))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify docs/openapi.json.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Fail when the file drifts.")
    group.add_argument("--write", action="store_true", help="Write the committed document.")
    args = parser.parse_args(argv)
    document = build_document()
    if args.write:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        TARGET.write_text(document, encoding="utf-8")
        print(f"wrote {TARGET.relative_to(ROOT)}")
        return 0
    if not TARGET.is_file():
        print(f"{TARGET.relative_to(ROOT)} is missing; run with --write", file=sys.stderr)
        return 1
    current = TARGET.read_text(encoding="utf-8")
    if current != document:
        print(
            f"{TARGET.relative_to(ROOT)} is out of date; run "
            "`uv run python scripts/gen_openapi.py --write`",
            file=sys.stderr,
        )
        return 1
    print(f"{TARGET.relative_to(ROOT)} is up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())

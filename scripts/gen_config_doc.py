#!/usr/bin/env python
"""Generate ``docs/CONFIGURATION.md`` from the Settings model (S51).

Usage::

    uv run python scripts/gen_config_doc.py          # write the document
    uv run python scripts/gen_config_doc.py --check  # exit 1 when it drifted
"""

from __future__ import annotations

import argparse
import types
from pathlib import Path
from typing import Any, Literal, Union, get_args, get_origin

from clinic_voice_agent.config import Settings

ROOT = Path(__file__).resolve().parents[1]
DOC_PATH = ROOT / "docs" / "CONFIGURATION.md"

HEADER = """# Configuración

Documento generado desde `src/clinic_voice_agent/config.py` con
`uv run python scripts/gen_config_doc.py`. No lo edite a mano: un test falla si
el documento y el modelo de settings no coinciden.

Todas las variables usan el prefijo `CLINIC_` y se leen del entorno del proceso;
el producto no lee archivos `.env`. La única excepción es `OPENAI_API_KEY`, que
solo se consulta cuando `CLINIC_LLM_PROVIDER=openai` y nunca se registra ni se
devuelve por la API.

| Variable | Tipo | Valor por defecto | Descripción |
|---|---|---|---|
"""


def _type_name(annotation: Any) -> str:
    if annotation is type(None):
        return "null"
    origin = get_origin(annotation)
    if origin is Union or isinstance(annotation, types.UnionType):
        return " \\| ".join(_type_name(arg) for arg in get_args(annotation))
    if origin is Literal:
        return " \\| ".join(f"`{value}`" for value in get_args(annotation))
    if hasattr(annotation, "__name__"):
        return f"`{annotation.__name__}`"
    return str(annotation).replace("typing.", "")


def _format_default(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return f"`{str(value).lower()}`"
    if isinstance(value, Path):
        return f"`{value}`"
    text = str(value)
    return f"`{text}`" if text else '`""`'


def render() -> str:
    """Render the Markdown document deterministically."""
    lines = [HEADER.rstrip("\n")]
    for name, field in Settings.model_fields.items():
        env = f"CLINIC_{name.upper()}"
        if name == "home":
            default_text = "`${CLINIC_HOME:-<platformdirs user data dir>/agente-llamadas-clinica}`"
        else:
            default = field.get_default(call_default_factory=True)
            default_text = _format_default(default)
        description = (field.description or "").replace("|", "\\|")
        lines.append(
            f"| `{env}` | {_type_name(field.annotation)} | {default_text} | {description} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="only verify there is no drift")
    args = parser.parse_args()

    rendered = render()
    if args.check:
        if not DOC_PATH.exists():
            print(f"missing {DOC_PATH}; run scripts/gen_config_doc.py")
            return 1
        if DOC_PATH.read_text(encoding="utf-8") != rendered:
            print(f"{DOC_PATH} is out of date; run scripts/gen_config_doc.py")
            return 1
        return 0

    DOC_PATH.parent.mkdir(parents=True, exist_ok=True)
    DOC_PATH.write_text(rendered, encoding="utf-8")
    print(f"wrote {DOC_PATH} ({len(Settings.model_fields)} settings)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

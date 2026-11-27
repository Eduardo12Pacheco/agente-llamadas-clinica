"""CLI help and doctor output are English (STANDARDS, T25)."""

from __future__ import annotations

from collections.abc import Iterator

from typer.main import Typer
from typer.testing import CliRunner

from clinic_voice_agent.adapters.cli.main import app

RUNNER = CliRunner()

SPANISH_MARKERS = (
    "á",
    "é",
    "í",
    "ó",
    "ú",
    "ñ",
    "¿",
    "¡",
    "llamada",
    "grabaciones",
    "auditoría",
    "diagnóstico",
    "comprobación",
    "entorno",
    "síntesis",
    "reconocimiento",
    "interfaz",
)


def _help_paths(node: Typer, prefix: tuple[str, ...] = ()) -> Iterator[tuple[str, ...]]:
    for command in node.registered_commands:
        name = command.name
        if name is None and command.callback is not None:
            name = command.callback.__name__.replace("_", "-")
        if name is not None:
            yield (*prefix, name)
    for group in node.registered_groups:
        yield (*prefix, group.name)
        yield from _help_paths(group.typer_instance, (*prefix, group.name))


def _assert_english(text: str, path: tuple[str, ...]) -> None:
    lowered = text.lower()
    found = [marker for marker in SPANISH_MARKERS if marker in lowered]
    assert not found, f"Spanish text in help {' '.join(path) or '<root>'}: {found}"


def test_every_command_and_group_help_is_english() -> None:
    paths = list(_help_paths(app))
    assert ("audit", "verify") in paths
    assert ("tts", "status") in paths
    for path in paths:
        result = RUNNER.invoke(app, [*path, "--help"])
        assert result.exit_code == 0, (path, result.output)
        _assert_english(result.output, path)
    root = RUNNER.invoke(app, ["--help"])
    assert root.exit_code == 0
    _assert_english(root.output, ())


def test_doctor_output_labels_are_english(tmp_path) -> None:
    home = tmp_path / "home"
    result = RUNNER.invoke(app, ["doctor", "--offline"], env={"CLINIC_HOME": str(home)})
    assert result.exit_code == 0, result.output
    _assert_english(result.output, ("doctor",))

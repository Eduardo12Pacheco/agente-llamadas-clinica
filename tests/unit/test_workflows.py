"""GitHub Actions workflows are pinned and cover every delivery job (S52, D30)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
FULL_ACTION_TAG = re.compile(r"^[^@\s]+@v\d+\.\d+\.\d+$")


def _load(name: str) -> dict[str, Any]:
    data = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _triggers(workflow: dict[str, Any]) -> dict[str, Any]:
    triggers = workflow.get("on", workflow.get(True))
    assert isinstance(triggers, dict), "workflow must declare explicit triggers"
    return triggers


def _iter_uses(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "uses" and isinstance(child, str):
                found.append(child)
            else:
                found.extend(_iter_uses(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_iter_uses(child))
    return found


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda item: item.name)
def test_every_action_is_pinned_to_a_full_version_tag(path: Path) -> None:
    workflow = _load(path.name)
    uses = _iter_uses(workflow)
    assert uses, f"{path.name} has no actions"
    for action in uses:
        assert FULL_ACTION_TAG.match(action), f"{path.name} uses an unpinned action: {action}"
        assert "@main" not in action
        assert "@master" not in action
    assert workflow.get("permissions") is not None, f"{path.name} must declare permissions"
    assert workflow.get("concurrency") is not None, f"{path.name} must declare concurrency"


def test_ci_has_the_required_jobs() -> None:
    jobs = _load("ci.yml")["jobs"]
    required = {
        "lint",
        "test",
        "security",
        "eval",
        "audio",
        "ui",
        "ui-e2e",
        "docker",
        "bundle",
        "installer-smoke",
    }
    assert required <= set(jobs)


def test_bundle_matrix_covers_three_operating_systems() -> None:
    bundle = _load("ci.yml")["jobs"]["bundle"]
    matrix = bundle["strategy"]["matrix"]["os"]
    assert set(matrix) == {"ubuntu-latest", "windows-latest", "macos-latest"}
    steps = yaml.dump(bundle)
    assert "pyinstaller" in steps.lower()
    assert "smoke" in steps.lower()


def test_installer_smoke_matrix_covers_three_operating_systems() -> None:
    job = _load("ci.yml")["jobs"]["installer-smoke"]
    matrix = job["strategy"]["matrix"]["os"]
    assert set(matrix) == {"ubuntu-latest", "windows-latest", "macos-latest"}
    steps = yaml.dump(job)
    assert "install.sh" in steps
    assert "install.ps1" in steps


def test_release_workflow_builds_assets_and_publishes_on_tags() -> None:
    workflow = _load("release.yml")
    triggers = _triggers(workflow)
    push = triggers["push"]
    assert push["tags"] == ["v*"]
    assert "workflow_dispatch" in triggers
    jobs = workflow["jobs"]
    assert {"wheel", "bundle", "compose-bundle", "release"} <= set(jobs)
    release = jobs["release"]
    assert release["permissions"]["contents"] == "write"
    steps = yaml.dump(release)
    assert "SHA256SUMS" in steps
    assert "git-cliff" in steps
    assert "action-gh-release" in steps
    assert "install.sh" in steps
    assert "install.ps1" in steps
    assert "dry_run" in yaml.dump(workflow)

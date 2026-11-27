"""Checkpoint serde regression: custom state types survive a restart (T25)."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from langgraph.checkpoint.serde import jsonplus

from clinic_voice_agent import AgentPorts, ClinicVoiceAgent, Settings
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import ChannelKind

REPO_ROOT = Path(__file__).resolve().parents[2]
LOGGER = "langgraph.checkpoint.serde.jsonplus"

SCRIPT = r"""
import asyncio
import json
import os
from pathlib import Path

from clinic_voice_agent import AgentPorts, ClinicVoiceAgent, Settings
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock

HOME = Path(os.environ["CLINIC_HOME"])
HOME.mkdir(parents=True, exist_ok=True)
ENGINE = make_engine(HOME)
upgrade_to_head(HOME)
CLOCK = FakeClock(DEMO_NOW)
seed_demo(ENGINE, CLOCK)
SETTINGS = Settings(
    home=HOME,
    demo=True,
    llm_provider="fake",
    embed_provider="fake",
    synthetic_data=True,
    identity_salt="test-salt",
)


def build(steps):
    return ClinicVoiceAgent.from_settings(
        SETTINGS,
        AgentPorts(chat_model=FakeChatModelPort(steps), clock=CLOCK),
    )


async def main():
    first = build([{"text": "Claro que si. En que le ayudo?"}])
    await first.start()
    handle = first.start_call("text")
    await first.respond(handle.call_id, "Hola")
    await first.aclose()

    second = build([])
    await second.start()
    snapshot = await second._graph.aget_state(second._config(handle.call_id))
    channel = snapshot.values["channel"]
    print(json.dumps({"module": type(channel).__module__, "name": type(channel).__name__}))
    await second.aclose()


asyncio.run(main())
"""


def _build_agent(home: Path, clock: FakeClock, steps: list[dict]) -> ClinicVoiceAgent:
    settings = Settings(
        home=home,
        demo=True,
        llm_provider="fake",
        embed_provider="fake",
        synthetic_data=True,
        identity_salt="test-salt",
    )
    return ClinicVoiceAgent.from_settings(
        settings,
        AgentPorts(chat_model=FakeChatModelPort(steps), clock=clock),
    )


def _seed_home(tmp_path: Path) -> tuple[Path, FakeClock]:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    engine = make_engine(home)
    upgrade_to_head(home)
    clock = FakeClock(DEMO_NOW)
    seed_demo(engine, clock)
    return home, clock


async def test_reading_a_checkpoint_does_not_warn(tmp_path: Path, caplog) -> None:
    """Reading ``ChannelKind`` from the checkpoint must not log a warning."""
    jsonplus._warned_unregistered_types.clear()
    caplog.set_level(logging.WARNING, logger=LOGGER)
    home, clock = _seed_home(tmp_path)

    first = _build_agent(home, clock, [{"text": "Claro que si. En que le ayudo?"}])
    await first.start()
    handle = first.start_call("text")
    await first.respond(handle.call_id, "Hola")
    await first.aclose()

    second = _build_agent(home, clock, [])
    await second.start()
    try:
        assert second._graph is not None
        snapshot = await second._graph.aget_state(second._config(handle.call_id))
        assert isinstance(snapshot.values["channel"], ChannelKind)
        assert snapshot.values["channel"] is ChannelKind.TEXT
    finally:
        await second.aclose()

    assert "unregistered type" not in caplog.text


@pytest.mark.parametrize("strict", ["true", "false"])
def test_channel_kind_round_trips_under_msgpack_modes(tmp_path: Path, strict: str) -> None:
    """With LANGGRAPH_STRICT_MSGPACK the state still restores ``ChannelKind``."""
    env = {
        **os.environ,
        "LANGGRAPH_STRICT_MSGPACK": strict,
        "CLINIC_HOME": str(tmp_path / "home"),
        "PYTHONPATH": os.pathsep.join(filter(None, (str(REPO_ROOT), os.environ.get("PYTHONPATH")))),
    }
    result = subprocess.run(  # noqa: S603 - fixed interpreter and inline script
        [sys.executable, "-c", SCRIPT],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert '"name": "ChannelKind"' in result.stdout
    assert "unregistered type" not in result.stderr
    assert "Blocked deserialization" not in result.stderr

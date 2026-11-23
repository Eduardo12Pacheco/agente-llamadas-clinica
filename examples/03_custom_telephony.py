"""Custom ``TelephonyPort`` example: inject caller text without audio (T13).

Run with::

    python examples/03_custom_telephony.py

The adapter below is a tiny in-memory channel: it yields ``TextIn`` events and
captures the agent's audio frames. It shows the whole SDK surface a custom
channel needs: ``start``, ``inbound``, ``send_audio``, ``clear_playback``,
``transfer``, ``hangup`` and ``aclose``.
"""

from __future__ import annotations

import asyncio
import tempfile
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

from clinic_voice_agent import ClinicVoiceAgent, Settings, seed_demo_data
from clinic_voice_agent.domain.models import (
    CallInfo,
    ChannelKind,
    HangupIn,
    InboundEvent,
    TextIn,
)

FRAME_BYTES = 640  # 20 ms of PCM16 at 16 kHz
LINES = (
    "Hola, ¿cuál es el precio de una limpieza dental?",
    "¿Y atienden los sábados?",
    "Eso es todo, gracias.",
)


class TextChannel:
    """Minimal custom telephony channel used by this example."""

    channel = ChannelKind.TEXT
    wire_sample_rate = 16000
    supports_dtmf = False

    def __init__(self, lines: tuple[str, ...]) -> None:
        self._lines = lines
        self._closed = False
        self.sent_frames = 0
        self.info: CallInfo | None = None

    async def start(self) -> CallInfo:
        self.info = CallInfo(
            call_id=f"example-{uuid.uuid4()}",
            channel=self.channel,
            caller_label="example-text",
            started_at=datetime.now(UTC),
        )
        return self.info

    async def inbound(self) -> AsyncIterator[InboundEvent]:
        for line in self._lines:
            if self._closed:
                break
            yield TextIn(text=line)
            await asyncio.sleep(0.1)
        yield HangupIn(reason="eof")

    async def send_audio(self, frame_pcm16: bytes) -> None:
        if len(frame_pcm16) != FRAME_BYTES:
            raise ValueError(f"frame must be {FRAME_BYTES} bytes")
        self.sent_frames += 1

    async def clear_playback(self) -> None:
        return None

    async def transfer(self, target: str) -> bool:
        del target
        return False

    async def hangup(self, reason: str) -> None:
        del reason
        self._closed = True

    async def aclose(self) -> None:
        self._closed = True


LLM_SCRIPT = """\
llm:
  - text: "La limpieza dental cuesta cuarenta dólares."
  - text: "Sí, atendemos los sábados de ocho a trece."
  - text: "Con gusto. Que tenga un buen día."
"""


async def run(home: Path, script: Path) -> None:
    settings = Settings(
        home=home,
        demo=True,
        llm_provider="fake",
        llm_script=script,
        embed_provider="fake",
        stt_provider="fake",
        tts_engine="fake",
        synthetic_data=True,
    )
    seed_demo_data(settings)
    async with ClinicVoiceAgent.from_settings(settings) as agent:
        telephony = TextChannel(LINES)
        result = await agent.run_call(telephony)
    print(f"Llamada {result.call_id}: {result.end_reason}, {result.turns} turnos")
    print(f"Frames de audio enviados al canal: {telephony.sent_frames}")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="clinic-voice-example-") as tmp:
        home = Path(tmp) / "home"
        home.mkdir(parents=True, exist_ok=True)
        script = home / "example-llm.yaml"
        script.write_text(LLM_SCRIPT, encoding="utf-8")
        asyncio.run(run(home, script))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

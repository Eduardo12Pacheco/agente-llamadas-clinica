"""Replay a caller WAV through the full voice pipeline (T13, S4).

Run with::

    python examples/02_scripted_call_wav.py

It uses the deterministic fake LLM, scripted STT and fake TTS, so it works
offline and without a microphone. The reply is written next to the input clip.
"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from clinic_voice_agent import ClinicVoiceAgent, Settings, seed_demo_data
from clinic_voice_agent.adapters.telephony.wav_file import WavFileTelephony

REPO_ROOT = Path(__file__).resolve().parents[1]
CALLER_WAV = REPO_ROOT / "tests" / "fixtures" / "audio" / "hola_ceibo.wav"
LLM_SCRIPT = (
    REPO_ROOT / "src" / "clinic_voice_agent" / "resources" / "demo" / "booking-demo.llm.yaml"
)
STT_SCRIPT = REPO_ROOT / "src" / "clinic_voice_agent" / "resources" / "demo" / "booking-demo.txt"


async def run(home: Path, out: Path) -> None:
    settings = Settings(
        home=home,
        demo=True,
        llm_provider="fake",
        llm_script=LLM_SCRIPT,
        embed_provider="fake",
        stt_provider="fake",
        stt_script=STT_SCRIPT,
        tts_engine="fake",
        synthetic_data=True,
    )
    seed_demo_data(settings)
    telephony = WavFileTelephony(CALLER_WAV, out, caller_label="example-wav")
    async with ClinicVoiceAgent.from_settings(settings) as agent:
        result = await agent.run_call(telephony)
    print(f"Llamada {result.call_id}: {result.end_reason}, {result.turns} turnos")
    print(f"Audio del agente: {out}")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="clinic-voice-example-") as tmp:
        root = Path(tmp)
        asyncio.run(run(root / "home", root / "reply.wav"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

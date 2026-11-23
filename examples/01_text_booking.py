"""Offline booking with the public SDK and the deterministic fake model (T10).

Run with::

    python examples/01_text_booking.py

It uses only ``ClinicVoiceAgent``, ``Settings`` and ``seed_demo_data`` from the
public package, so it works without Ollama, microphone or network access.
"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from clinic_voice_agent import ClinicVoiceAgent, Settings, seed_demo_data

DEMO_SCRIPT = """\
llm:
  - tool_calls:
      - name: find_available_slots
        args:
          service: LIM
          branch: URD
          date_from: "2026-12-02"
          date_to: "2026-12-09"
  - text: "Con gusto. Tengo dos turnos disponibles para limpieza dental. ¿Le sirve el primero?"
  - tool_calls:
      - name: book_appointment
        args:
          service: LIM
          branch: URD
          start_at: "2026-12-02T10:30:00-05:00"
          practitioner_id: D01
  - tool_calls:
      - name: book_appointment
        args:
          service: LIM
          branch: URD
          start_at: "2026-12-02T10:30:00-05:00"
          practitioner_id: D01
  - text: "Con gusto. Que tenga un buen día."
"""

CALLER_LINES = (
    "Hola, quiero agendar una limpieza dental",
    "El primero está bien",
    "dos ocho, tres siete, cero cero, siete tres, tres uno",
    "sí",
    "veinte de noviembre de mil novecientos ochenta y siete",
    "sí",
    "sí",
    "No, eso es todo. Gracias",
)


async def run(home: Path, script: Path) -> None:
    """Run the scripted conversation and print the transcript."""
    settings = Settings(
        home=home,
        demo=True,
        llm_provider="fake",
        llm_script=script,
        embed_provider="fake",
        synthetic_data=True,
    )
    seed_demo_data(settings)
    async with ClinicVoiceAgent.from_settings(settings) as agent:
        call = agent.start_call(channel="text", caller_label="example")
        print(f"Agente: {call.greeting}")
        for line in CALLER_LINES:
            print(f"Paciente: {line}")
            reply = await agent.respond(call.call_id, line, source="speech")
            for event in reply.events:
                if event.type in {"tool.call", "policy.decision", "identity.state"}:
                    print(f"[{event.type}] {dict(event.data)}")
            print(f"Agente: {reply.spoken_text}")
        await agent.end_call(call.call_id, reason="hangup")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="clinic-voice-example-") as raw_home:
        home = Path(raw_home)
        script = home / "booking.llm.yaml"
        script.write_text(DEMO_SCRIPT, encoding="utf-8")
        asyncio.run(run(home / "data", script))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

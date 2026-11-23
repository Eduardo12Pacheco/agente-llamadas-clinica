# SDK público

El paquete `clinic_voice_agent` expone una API pequeña y estable para construir la recepcionista
dentro de otro programa Python. Todo lo que no aparece aquí es interno. La API pública está
congelada por `tests/unit/test_public_api.py` (`__all__` y firmas).

```python
from clinic_voice_agent import (
    ClinicVoiceAgent,
    Settings,
    AgentReply,
    CallEvent,
    TurnInput,
    ApprovalOutcome,
    TelephonyPort,
    SttPort,
    TtsPort,
    ChatModelPort,
    __version__,
)
```

## 1. Construir el agente

```python
import asyncio
from clinic_voice_agent import ClinicVoiceAgent, Settings


async def main() -> None:
    settings = Settings()  # lee variables CLINIC_* (ver CONFIGURATION.md)
    async with ClinicVoiceAgent.from_settings(settings) as agent:
        handle = agent.start_call(channel="text", caller_label="demo")
        reply = await agent.respond(handle.call_id, "Hola, ¿cuánto cuesta una limpieza?")
        print(reply.spoken_text)
        await agent.end_call(handle.call_id, reason="goodbye")


asyncio.run(main())
```

`Settings` tiene valores por defecto offline: Ollama en `http://127.0.0.1:11434`,
`embed_provider="ollama"`, Piper en `http://127.0.0.1:22030`, STT `small`. Para una prueba
determinista use `llm_provider="fake"`, `embed_provider="fake"`, `stt_provider="fake"` y
`tts_engine="fake"`; para datos locales, `home` apunta al directorio de datos.

`from_settings(settings, ports=None)` acepta un `AgentPorts` para inyectar un modelo, reloj,
servicios, índice de conocimiento, bus de eventos o repositorio de trazas. El resto de los
adaptadores se construye en `bootstrap.py`.

## 2. Ciclo de una llamada

| Método | Devuelve | Qué hace |
|---|---|---|
| `start_call(channel="text", caller_label=None)` | `CallHandle` | crea la fila de llamada y devuelve `call_id`, saludo, canal e inicio |
| `start_call_with_id(call_id, *, channel="text", caller_label=None)` | `CallHandle` | igual, con id propio (CLI y evaluación) |
| `respond(call_id, text, source="text", confidence=None)` | `AgentReply` | ejecuta un turno completo del grafo |
| `stream_respond(call_id, text, source="text", confidence=None)` | `AsyncIterator[AgentChunk]` | entrega frases a medida que se producen |
| `decide_approval(approval_id, approve, reason=None, actor="operator")` | `ApprovalOutcome` | guarda la decisión y reanuda el grafo |
| `expire_approvals()` | `int` | marca como expiradas las aprobaciones vencidas |
| `end_call(call_id, reason="hangup")` | `CallSummary` | genera resumen, cierra traza y libera el contexto |
| `run_call(telephony, *, stt=None, tts=None, vad=None, on_event=None, recorder=None)` | `CallResult` | ejecuta una llamada completa sobre un `TelephonyPort` |
| `start()` / `aclose()` | — | abren/cierran el checkpointer SQLite; también vía `async with` |

`AgentReply` contiene `text` (texto final), `spoken_text` (verbalizado), `events`, `owner`,
`ended`, `pending_approval` y las latencias del turno. `AgentChunk` contiene `sentence`, `exempt`
y `final`.

Los métodos síncronos `respond_sync`, `decide_approval_sync` y `end_call_sync` existen para
scripts y ejemplos que no usan `asyncio`.

## 3. Puertos

Los puertos son `typing.Protocol`; cualquier objeto con la forma correcta sirve.

```python
class ChatModelPort(Protocol):
    def build(self, tools: Sequence[BaseTool]) -> Runnable[LanguageModelInput, AIMessage]: ...
    def describe(self) -> ModelInfo: ...
    async def healthcheck(self) -> ModelStatus: ...


class SttPort(Protocol):
    async def transcribe(
        self, pcm16_16k: bytes, *, hints: SttHints | None = None
    ) -> Transcript: ...
    def describe(self) -> SttInfo: ...
    async def warmup(self) -> None: ...


class TtsPort(Protocol):
    async def synthesize(self, text: str, *, voice: VoiceSpec | None = None) -> PcmAudio: ...
    async def healthcheck(self) -> TtsStatus: ...
    def describe(self) -> TtsInfo: ...


class TelephonyPort(Protocol):
    channel: ChannelKind
    wire_sample_rate: int
    supports_dtmf: bool

    async def start(self) -> CallInfo: ...
    def inbound(self) -> AsyncIterator[InboundEvent]: ...
    async def send_audio(self, frame_pcm16: bytes) -> None: ...
    async def clear_playback(self) -> None: ...
    async def transfer(self, target: str) -> bool: ...
    async def hangup(self, reason: str) -> None: ...
    async def aclose(self) -> None: ...
```

También se exportan `EmbeddingPort`, `VadPort`, `KnowledgeSearchPort`, `EventBus`,
`AgentPorts` y `seed_demo_data(settings, reset=False)`, que aplica migraciones y carga el conjunto
sintético de 60 pacientes.

## 4. Canales propios

Un canal nuevo solo implementa `TelephonyPort`. Por ejemplo, un canal que reproduce un guion:

```python
import asyncio
from clinic_voice_agent import ClinicVoiceAgent, Settings
from clinic_voice_agent.adapters.telephony.scripted_caller import Hangup, Say, ScriptedCaller
from clinic_voice_agent.domain.clock import SystemClock


async def main() -> None:
    settings = Settings(
        llm_provider="fake",
        embed_provider="fake",
        stt_provider="fake",
        tts_engine="fake",
    )
    async with ClinicVoiceAgent.from_settings(settings) as agent:
        caller = ScriptedCaller([Say("Hola, quiero una cita"), Hangup()], SystemClock())
        result = await agent.run_call(caller)
        print(result.end_reason, result.turns)


asyncio.run(main())
```

`run_call` inyecta STT, TTS y VAD por defecto desde la configuración; puede pasar dobles de
prueba con `stt=`, `tts=` y `vad=`. Para canales que no pueden transferir, `transfer` devuelve
`False` y el agente lo dice y cuelga.

## 5. Eventos y aprobaciones

`observe(call_id, callback)` registra un observador de `CallEvent`; `attach(call_id)` devuelve una
cola de `AgentChunk` para audio en vivo. Cuando `AgentReply.pending_approval` no es `None`, una
persona debe decidir con `decide_approval`; el texto hablado de la reanudación está en
`ApprovalOutcome.spoken_text`.

## 6. Ejemplos ejecutables

- [`../examples/01_text_booking.py`](../examples/01_text_booking.py): reserva completa offline con
  el modelo falso y `seed_demo_data`.
- [`../examples/02_scripted_call_wav.py`](../examples/02_scripted_call_wav.py): llamada desde un WAV
  con canales y voz falsos.
- [`../examples/03_custom_telephony.py`](../examples/03_custom_telephony.py): `TelephonyPort`
  personalizado sobre `ScriptedCaller`.

Los tres usan solo la API pública y terminan con código 0 sin red. La configuración de cada campo
está en [`CONFIGURATION.md`](CONFIGURATION.md); los detalles del grafo, en
[`ARCHITECTURE.md`](ARCHITECTURE.md).

# Arquitectura

`agente-llamadas-clinica` es una recepcionista telefónica local-first. Este documento describe las
capas, el grafo, la persistencia y los flujos de una llamada. El diagrama del grafo compilado se
genera con `clinic-voice graph --mermaid --write docs/graph.md` y se versiona en
[`graph.md`](graph.md).

> Clínica ficticia con datos sintéticos — demostración de portafolio.

## 1. Principios

- **Hexagonal:** `domain/` es puro (sin I/O ni frameworks), `application/` orquesta casos de uso y
  define puertos `Protocol`, `adapters/` implementa LLM, persistencia, voz, canales, API y CLI.
  La dirección `adapters → application → domain` se verifica con `lint-imports`.
- **Controles en código:** la puerta de políticas, la clasificación P0–P4, los guardrails, el
  filtro de salida y la auditoría son deterministas; el modelo no puede saltarlos.
- **Local-first:** Ollama, faster-whisper y Piper corren en la máquina. Ningún canal exige una
  cuenta ni una clave para funcionar; `--demo` usa componentes falsos deterministas.
- **Todo trazable:** cada turno guarda latencias, herramientas, decisiones de política y una
  traza; la auditoría es una cadena de hashes.

## 2. Capas y árbol de módulos

```mermaid
flowchart LR
  subgraph Canales
    WS[Navegador WebSocket]
    SIP[SIP AudioSocket]
    TW[Twilio Media Streams]
    WAV[WAV / micrófono]
  end
  WS --> SESSION
  SIP --> SESSION
  TW --> SESSION
  WAV --> SESSION
  SESSION[CallSession<br/>VAD → STT → grafo → TTS] --> GRAPH
  GRAPH[LangGraph<br/>application/graph] --> PORTS
  PORTS{{Puertos<br/>ChatModel, Stt, Tts,<br/>Telephony, Store, KB}} --> ADAPTERS
  ADAPTERS[Adaptadores<br/>Ollama · faster-whisper · Piper<br/>SQLite · FastAPI · CLI] --> DOMAIN
  DOMAIN[Dominio puro<br/>políticas, voz, agenda] --> DB[(SQLite + WAL)]
  ADAPTERS --> DB
```

```
src/clinic_voice_agent/
├── domain/            # puro: cédula, agenda, clasificación, políticas, voz, audio
├── application/       # puertos, servicios, herramientas, grafo LangGraph, evaluación, SDK
├── adapters/          # LLM, embeddings, persistencia, voz, telefonía, API, CLI, SPA
├── locale/            # todas las frases habladas en español de Ecuador
├── resources/         # KB, feriados, semilla, modelos, locks, escenarios, demo
└── web/static/        # SPA compilada (git-ignored)
```

Los detalles de cada decisión están en los ADR de [`docs/adr/`](adr/). Las decisiones de
arquitectura principales son LangGraph en lugar de cadenas, política como código con un ejecutor
de herramientas propio, SQLite + sqlite-vec, canales como adaptadores y empaquetado PyInstaller.

## 3. El grafo

El estado `VoiceState` es un `TypedDict` con mensajes, identidad, acción pendiente, confirmación,
aprobación, presupuesto de herramientas, puntuación de riesgo, handoff y trazas. El `CallRuntime`
(contexto no persistido) lleva servicios, reloj, sinks y auditoría.

Nodos: `ingest` → `input_guard` → `route_turn`, y desde ahí `emergency`, `guardrail_reply`,
`identity`, `confirmation`, `handoff` o `agent`. El `agent` solo puede llegar a `policy_gate`;
ninguna arista lleva a `execute_tools` sin pasar por la puerta, la confirmación o la aprobación.
`respond` aplica el filtro final y el formateador de voz. El diagrama completo, con todas las
aristas, está en [`graph.md`](graph.md).

Invariantes que las pruebas estructurales verifican:

1. `execute_tools` solo recibe aristas desde `policy_gate`, `confirmation` y `approval`.
2. `owner == "human"` termina el turno sin llamar al modelo.
3. El modelo nunca ve campos por encima del nivel de acceso de la sesión.
4. Presupuestos duros: 6 iteraciones por turno, 12 herramientas por turno y 60 por llamada.
5. Toda frase que sale pasa por `OutputFilter`; la respuesta completa se revisa otra vez.

## 4. Puertos y adaptadores

| Puerto | Adaptadores |
|---|---|
| `ChatModelPort` | Ollama (defecto), OpenAI (extra `[openai]`), `ScriptedChatModel` falso |
| `EmbeddingPort` | Ollama `bge-m3`, OpenAI, `FakeEmbedder` (hash determinista) |
| `SttPort` | faster-whisper, `ScriptedStt` |
| `TtsPort` | Piper por HTTP, `FakeTts` |
| `VadPort` | Silero VAD ONNX, `EnergyVad` de respaldo |
| `TelephonyPort` | navegador, AudioSocket, Twilio, WAV, micrófono, guion |
| `KnowledgeSearchPort` | FTS5 + sqlite-vec con RRF; índices `public` e `internal` |
| Repositorios | SQLAlchemy 2.0 sobre SQLite WAL; auditoría encadenada |
| `EventBus` | buffer circular de 500 eventos + SSE |
| `SecretStore` | archivo `secrets.json` con permisos 0600 |

El SDK construye todo desde `Settings` con `ClinicVoiceAgent.from_settings(...)`; el código de
ejemplo está en [`SDK.md`](SDK.md).

## 5. Persistencia

- `<datos>/clinic.db` (WAL, `foreign_keys=ON`, `busy_timeout=5000`) con pacientes, citas,
  conversaciones, turnos, tickets, aprobaciones, intentos de identidad, trazas, evaluaciones y
  auditoría. Las migraciones Alembic se aplican al arrancar (`seed`, `serve`, `chat`, `call`,
  `doctor`).
- `<datos>/checkpoints.db` guarda los checkpoints de LangGraph con `AsyncSqliteSaver`; un reinicio
  no pierde el hilo de la llamada.
- Cada columna con dato personal lleva `info={"classification": "P1|P2|P3|P4"}` y una prueba falla
  si falta la etiqueta.
- La auditoría es append-only y encadenada: `sha256(prev_hash + canonical_json(row))`.
  `clinic-voice audit verify` detecta la primera fila alterada.

## 6. Una llamada, paso a paso

1. El canal entrega audio, DTMF, texto o colgado a `CallSession`.
2. El VAD marca voz y `TurnDetector` cierra el turno por silencio (700 ms; 1500 ms en dígitos).
3. faster-whisper transcribe el utterance completo (`stt_ms`).
4. El grafo normaliza el texto, evalúa guardrails y enruta: emergencia, bloqueo, identidad,
   confirmación, handoff o agente.
5. El agente transmite frases; cada frase pasa por el filtro de salida y el formateador, se
   sintetiza con Piper y se reproduce con *pacing* de 20 ms. La primera frase suena antes de que
   el modelo termine.
6. Una escritura exige lectura de vuelta y confirmación con el mismo hash de argumentos; el riesgo
   alto pide aprobación humana con `interrupt()`.
7. Al colgar se guarda el resumen, se cierra la traza y se audita `call.ended`.

Las latencias por etapa (`endpoint_ms`, `stt_ms`, `llm_first_token_ms`, `llm_total_ms`,
`tts_first_chunk_ms`, `first_audio_ms`) quedan en `call_turns` y se agregan como p50/p95.

## 7. API y consola

FastAPI sirve `/api/v1` (health, ready, auth, llamadas, aprobaciones, agenda, auditoría, trazas,
evaluación, ajustes, TTS, simulador, SSE `/events` y WebSocket `/ws/call`) y la SPA React desde el
mismo proceso. La autenticación usa contraseñas argon2, cookie de sesión `HttpOnly`, CSRF y
límite de intentos; los roles son `recepcion`, `clinician` y `admin`. El servidor escucha en
`127.0.0.1` por defecto.

La consola (`/llamadas`, `/simulador`, `/aprobaciones`, `/agenda`, `/auditoria`, `/trazas`,
`/evaluacion`, `/ajustes`) sigue el sistema de diseño Ceibo Console: tokens claros/oscuros, rail
de navegación, estados de carga/vacío/error, accesibilidad AA y pruebas Playwright con axe.

## 8. Seguridad y privacidad

- Datos P0–P4: el acceso anónimo ve P0; verificado ve P2; P3 nunca sale por un canal y P4 nunca
  sale a un paciente. Ver [`POLICY.md`](POLICY.md).
- Redacción de cédulas, teléfonos, correos, fechas y secuencias dictadas en logs y trazas; la base
  de negocio conserva el valor real.
- Secretos en `<datos>/secrets.json` (0600) y variables `CLINIC_*`; nunca se imprimen ni se
  devuelven por la API. Cualquier patrón `sk-` se redacta.
- Cabeceras `nosniff`, `no-referrer` y CSP `script-src 'self'`; sin scripts inline.
- Grabación apagada por defecto, con consentimiento hablado y retención configurable.

## 9. Pruebas y evaluación

`uv run pytest` cubre unidad, integración, contratos de canales, e2e de CLI/API/UI, Docker y audio.
La suite de evaluación incluye 56 escenarios de texto (22 adversarios) con el modelo falso como
puerta del CI y una suite de audio sintética con WER y latencias. Los resultados medidos están en
[`EVAL.md`](EVAL.md) y el procedimiento en [`VOICE.md`](VOICE.md). Los canales se explican en
[`CHANNELS.md`](CHANNELS.md) y [`SIP.md`](SIP.md).

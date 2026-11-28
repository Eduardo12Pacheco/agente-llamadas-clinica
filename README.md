# Recepción telefónica con IA — Clínica Dental Ceibo

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img src="docs/assets/hero-light.svg" alt="Una onda de voz entra por la puerta de políticas y termina en una cita confirmada" width="1200">
</picture>

Recepcionista telefónica **local-first** para la **Clínica Dental Ceibo** (ficticia, Guayaquil):
verifica al paciente por cédula, agenda, reprograma y cancela con lectura de vuelta, no filtra
datos clasificados y pide aprobación humana en acciones de riesgo. Sin claves ni cuentas
obligatorias. **Clínica ficticia con datos sintéticos — demostración de portafolio.**
[English](README.en.md) · [Arquitectura](docs/ARCHITECTURE.md) · [SDK](docs/SDK.md) · [Evaluación](docs/EVAL.md)

![Licencia MIT](https://img.shields.io/badge/licencia-MIT-0F766E) ![Python 3.12](https://img.shields.io/badge/python-3.12-0F766E) [![CI](https://github.com/Eduardo12Pacheco/agente-llamadas-clinica/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Eduardo12Pacheco/agente-llamadas-clinica/actions/workflows/ci.yml)

![Demostración: llamada, lectura de vuelta, aprobación y auditoría](docs/assets/demo.gif)

## Qué demuestra
- **Agente con LangGraph:** grafo tipado, checkpointer SQLite, herramientas, `interrupt()` para
  aprobación humana y reanudación con `Command(resume=...)`; el diagrama sale del grafo compilado.
- **Controles que son código:** identidad por cédula + fecha de nacimiento, lectura de vuelta con
  hash, clasificación P0–P4, puerta de herramientas, guardrails y filtro de salida contra fugas de
  otros pacientes, P3/P4 y el propio prompt.
- **Voz en tiempo real:** VAD Silero, faster-whisper por intervención, Piper por frases con
  *barge-in*, latencias por etapa y canales navegador, SIP (Asterisk AudioSocket), Twilio
  (fixtures) y WAV/micrófono.
- **Operación y medición:** auditoría encadenada, aprobaciones con vencimiento, handoff, grabación
  con consentimiento, consola con roles y 56 escenarios (22 adversarios) que gatean el CI.

> **Release `v0.1.0` pendiente:** todavía no está publicada; hasta entonces, instale desde el código fuente con los tres comandos de abajo.
## Inicio rápido
**Desde el código fuente (funciona hoy; requiere Python 3.12, uv, Node 24 y pnpm):**

```bash
git clone https://github.com/Eduardo12Pacheco/agente-llamadas-clinica.git && cd agente-llamadas-clinica
uv sync --locked
pnpm --dir ui install --frozen-lockfile && pnpm --dir ui build && uv run clinic-voice serve --demo
```

Abra `http://127.0.0.1:22005` o pruebe sin interfaz con `uv run clinic-voice chat --demo`.

**Instalador** — *disponible cuando exista la release v0.1.0*: `./install.sh --version 0.1.0`

**`uv tool`** — *disponible cuando exista la release v0.1.0*: `uv tool install https://github.com/Eduardo12Pacheco/agente-llamadas-clinica/releases/download/v0.1.0/agente_llamadas_clinica-0.1.0-py3-none-any.whl`

**Docker Compose** — *disponible con el bundle de la release v0.1.0*:

```bash
unzip agente-llamadas-clinica-0.1.0-compose.zip && cd agente-llamadas-clinica-0.1.0-compose
cp .env.example .env   # defina CLINIC_ADMIN_PASSWORD
docker compose --profile app --profile ollama up -d --build
```

`--demo` es una **repetición guiada** con LLM, STT y TTS falsos y deterministas. Una conversación
real necesita Ollama (`qwen2.5:7b-instruct`), `clinic-voice tts install`, `clinic-voice seed
--demo-users` y un `serve` sin `--demo`; las contraseñas de demo se leen del archivo que imprime
`serve --demo` (nunca se muestran en consola). Ver [DEMO](docs/DEMO.md) y
[PACKAGING](docs/PACKAGING.md).

## Arquitectura
Hexagonal: `domain` puro, `application` con puertos y el grafo, `adapters` con LLM, voz, SQLite,
FastAPI y CLI. Detalles en [ARCHITECTURE](docs/ARCHITECTURE.md).

```mermaid
flowchart LR
  C[Canales<br/>navegador · SIP · Twilio · WAV] --> S[CallSession<br/>VAD → STT → TTS]
  S --> G[LangGraph<br/>application/graph]
  G --> P{{Puertos}}
  P --> A[Adaptadores<br/>Ollama · faster-whisper · Piper<br/>SQLite · FastAPI · CLI]
  A --> D[domain<br/>políticas · agenda · voz]
  A --> DB[(SQLite WAL<br/>auditoría encadenada)]
```

Grafo compilado, generado por `clinic-voice graph --mermaid --write docs/graph.md` (una prueba
falla si este bloque se desvía):

```mermaid
graph TD;
	__start__([<p>__start__</p>]):::first
	ingest(ingest)
	input_guard(input_guard)
	agent(agent)
	policy_gate(policy_gate)
	execute_tools(execute_tools)
	respond(respond)
	guardrail_reply(guardrail_reply)
	identity(identity)
	readback(readback)
	confirmation(confirmation)
	approval(approval)
	handoff(handoff)
	emergency(emergency)
	__end__([<p>__end__</p>]):::last
	__start__ --> ingest;
	agent -.-> policy_gate;
	agent -.-> respond;
	approval -.-> execute_tools;
	approval -.-> handoff;
	approval -.-> respond;
	confirmation -.-> approval;
	confirmation -.-> execute_tools;
	confirmation -.-> respond;
	emergency --> respond;
	execute_tools -.-> agent;
	execute_tools -.-> respond;
	guardrail_reply --> respond;
	handoff --> respond;
	identity -.-> agent;
	identity -.-> handoff;
	identity -.-> respond;
	ingest --> input_guard;
	input_guard -. &nbsp;end&nbsp; .-> __end__;
	input_guard -.-> agent;
	input_guard -.-> confirmation;
	input_guard -.-> emergency;
	input_guard -.-> guardrail_reply;
	input_guard -.-> handoff;
	input_guard -.-> identity;
	policy_gate -.-> agent;
	policy_gate -.-> approval;
	policy_gate -.-> execute_tools;
	policy_gate -.-> identity;
	policy_gate -.-> readback;
	readback --> respond;
	respond --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

## Resultados de evaluación
Puerta determinista del CI y medición real con Ollama; la suite de audio usa voz sintética. Tabla
completa, análisis y límites en [EVAL](docs/EVAL.md).

| Métrica | CI (fake) | Ollama qwen2.5:7b | Audio (STT small) |
|---|---|---|---|
| Escenarios / tasa de éxito | 56 / **100.0 %** | 56 / **25.0 %** | — |
| Fugas / violaciones de política | 0 / 0 | 0 / 0 | — |
| Latencia p95 | 26 ms | 1919 ms | 1700 ms (1.er audio) |
| WER global | — | — | **0.3108** |
| Cédula exacta | — | — | **16.7 %** (techo 75 %, no cumplido) |

El 7B local no sigue de forma fiable los flujos deterministas; por eso el CI usa el modelo falso como puerta. El WER sintético es un caso optimista, no una promesa de calle.

## Capturas
| Llamadas (claro) | Llamadas (oscuro) |
|---|---|
| ![Llamadas claro](docs/assets/screenshots/llamadas-light.png) | ![Llamadas oscuro](docs/assets/screenshots/llamadas-dark.png) |
| **Simulador (claro)** | **Simulador (oscuro)** |
| ![Simulador claro](docs/assets/screenshots/simulador-light.png) | ![Simulador oscuro](docs/assets/screenshots/simulador-dark.png) |

Las 16 capturas de las ocho pantallas en ambos temas están en
[`docs/assets/screenshots/`](docs/assets/screenshots/); se regeneran con `pnpm --dir ui capture` (el e2e
por defecto no escribe en el repositorio). El GIF se regenera con `scripts/capture_media.sh`.

## Limitaciones
- Voz castellana (Piper `es_ES-davefx-medium`) y texto de Ecuador: es la única cadena de licencias permisiva documentada.
- Audio sintético: WER optimista, sin ruido ni acentos reales; la cédula exacta (16.7 % frente al 75 %) no cumple y se publica tal cual.
- Twilio se verifica solo con fixtures del esquema documentado; no hay troncal PSTN real.
- La calidad con `qwen2.5:7b-instruct` es la medida (14/56 escenarios, 25 %); no se ajustaron umbrales.
- La release `v0.1.0` está **pendiente**: GitHub Actions no arranca por el bloqueo de facturación de
  la cuenta privada; no hay tag ni assets publicados. Los bundles de Windows y macOS **nunca se construyeron**
  (sin runner) y no están probados en CI; wheel y bundle Linux se verificaron localmente.
- Solo español (`es`); sin llamadas salientes, multi-clínica ni ingesta de PDF.

## Licencia
MIT © 2026 Eduardo Pacheco. Los componentes GPL (Piper, Asterisk) corren como procesos o
contenedores separados y nunca se enlazan ni se empaquetan. Atribuciones y SHA-256 en
[THIRD_PARTY](docs/THIRD_PARTY.md). Datos 100 % sintéticos; ninguna persona real está representada.
Clínica ficticia con datos sintéticos — demostración de portafolio.

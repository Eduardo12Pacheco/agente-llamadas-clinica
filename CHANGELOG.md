# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> **Estado de `0.1.0`:** preparado y verificado localmente, **no publicado**. No existe el tag
> `v0.1.0` ni assets de release: GitHub Actions sigue bloqueado por la facturación de la cuenta
> privada (ver la sección de limitaciones del README).

## [0.1.0] - 2026-11-23 (sin publicar)

### Bug fixes

- **policy:** Bound registration bypass and avoid DAN false positive
- **speech:** Keep formatter output free of digits
- **config:** Keep validation limited to documented constraints
- **cli:** Force UTF-8 on standard streams
- **audio:** Clear stale pre-roll after each utterance
- **ui:** Follow the active call selected by the simulator
- **ui:** Align pane layout, truncation and contrast with the design rules
- **api:** Route scenario approvals to the owning agent
- **policy:** Audit tool authorizations and harden guardrail input
- **api:** Expose scenario results from the T21 report schema
- **types:** Make strict mypy pass from a clean clone

### Build

- **sip:** Add Asterisk 22 image, PJSIP dialplan and compose profile
- Add PyInstaller spec, entry point and bundle smoke scripts
- Complete compose bundle and app image

### CI

- Add lint, test matrix and security workflow
- Add UI end-to-end job
- Add text and audio evaluation jobs
- Add UI, docker, audio, eval, security and bundle jobs
- Add release workflow with git-cliff changelog
- Make release changelog work without an existing tag

### Chores

- Scaffold project with uv, ruff, mypy, pytest and import-linter
- **persistence:** Add SQLAlchemy, Alembic and argon2 dependencies
- **audio:** Add faster-whisper and ctranslate2 dependencies
- **test:** Preserve AMI fixture line endings
- **test:** Renormalize AMI fixtures with preserved CRLF
- Allow known gitleaks false positives

### Documentation

- Add clinic knowledge base documents
- Add contributing guide, security policy and first ADRs
- Add generated graph document and first SDK example
- **sip:** Add softphone setup guide and docker integration test
- **api:** Document the policy, privacy and admin seed endpoints
- Add UI screenshots and demo GIF
- Add measured evaluation results and generated EVAL report
- Add packaging guide and third-party notices
- Add architecture and troubleshooting guides
- Add SDK guide with public API and examples
- Expand policy, channel, demo and packaging guides
- Add remaining architecture decision records
- Add hero generator and project-native SVG assets
- Add Spanish README with measured results
- Add English README mirror

### Features

- **domain:** Add core enums and cédula validator
- **domain:** Add clock implementations and virtual test clock
- **domain:** Add clinic facts, practitioners and services
- **domain:** Add schedule generation and holiday data
- **domain:** Add classification filtering helpers
- **domain:** Add PII redaction helpers
- **policy:** Add tool catalog and typed policy errors
- **policy:** Add contextual risk assessment
- **identity:** Add identity state, lockout and clearance policy
- **policy:** Add deterministic policy gate
- **policy:** Add deterministic input guardrails
- **policy:** Add output filter with streaming context
- **speech:** Add Spanish number verbalizer and parser
- **speech:** Add time, date and greeting verbalizers
- **speech:** Add spoken digit and date parsers
- **speech:** Add confirmation and goodbye classification
- **speech:** Add sentence segmenter
- **speech:** Add abbreviation expansion and voice style formatter
- **speech:** Add ASR normalisation and WER metrics
- **persistence:** Add typed persistence records and repository ports
- **persistence:** Add SQLAlchemy models with classification tags
- **persistence:** Add SQLite engine, PRAGMAs and initial Alembic migration
- **persistence:** Add concrete repositories for clinic data
- **persistence:** Add secret and settings stores
- **audit:** Add hash-chained audit log with verification
- **config:** Add typed settings, logging and generated configuration doc
- **llm:** Add chat model port with ollama, openai and scripted fake adapters
- **rag:** Add embeddings, sqlite-vec hybrid index and knowledge search
- **seed:** Add deterministic synthetic clinic data and demo fixtures
- **services:** Add identity verification service and agent voice templates
- **services:** Add scheduling, booking and patient registration
- **services:** Add handoff, approvals, calls, summary and privacy services
- **tools:** Add tool catalog, implementations and read-back builder
- **graph:** Add typed voice state with checkpoint-safe identity
- **trace:** Add per-run trace recorder and typed voice events
- **graph:** Add call runtime context and reply sink port
- **graph:** Add turn routing and the Spanish system prompt
- **graph:** Add ingest, guardrail and deterministic flow stubs
- **graph:** Stream agent sentences through the output filter
- **graph:** Gate every tool call and execute allowed ones
- **graph:** Compile the voice graph and export Mermaid
- **flows:** Add live output-filter values for flow data
- **flows:** Add deterministic identity flow with read-back and lockout
- **flows:** Add read-back and confirmation of write actions
- **flows:** Add approval interrupt, handoff and emergency nodes
- **flows:** Wire the deterministic flows into the compiled graph
- **sdk:** Add ClinicVoiceAgent facade with streaming, approvals and summaries
- **sdk:** Wire the composition root and export the public API
- **cli:** Expose tool, policy and identity events for transcripts
- **cli:** Add chat command with scripted demo and event trace
- **cli:** Add seed, graph, audit, privacy and doctor commands
- **eval:** Add minimal scenario runner and smoke scenarios
- **audio:** Add PCM utilities, polyphase resampler and G.711 mu-law codec
- **audio:** Add turn detector, pacing and latency metrics
- **audio:** Add Silero VAD adapter with pinned ONNX model
- **audio:** Add scripted STT, fake TTS, scripted caller and telephony contract tests
- **audio:** Add checksum-verified model store and lock files
- **stt:** Add faster-whisper adapter with hallucination filter and CPU fallback
- **tts:** Add Piper HTTP adapter, isolated sidecar manager and Docker image
- **cli:** Add voice, stt and tts commands and doctor checks
- **voice:** Add playback player, DTMF collector and consent primitives
- **telephony:** Add WAV-file channel with reply capture
- **telephony:** Add local microphone channel and device enumeration
- **sdk:** Wire run_call, approval follow-ups and turn latency persistence
- **voice:** Add CallSession pipeline with streaming turns and latency metrics
- **cli:** Add call command with WAV and microphone channels
- **api:** Add event bus, auth primitives and typed API schemas
- **api:** Add FastAPI routes, SSE and browser WebSocket telephony
- **cli:** Add serve command, demo mode and generated OpenAPI document
- **sip:** Add AMI client for channel lookup, status and transfer
- **sip:** Add AudioSocket codec, server and telephony adapter
- **sip:** Wire the AudioSocket listener into serve and the API
- **twilio:** Add Media Streams adapter with mu-law codec and signature validation
- **summary:** Add post-call summary with PII guard and template fallback
- **recording:** Add spoken consent flow and two-channel WAV recorder
- **recording:** Add retention purge, guarded recording API and Twilio token CLI
- **ui:** Scaffold Vite React app with tokens, i18n and tooling
- **ui:** Add shared design-system components
- **ui:** Add form controls, overlays and state components
- **ui:** Add chat, composer and trace timeline components
- **ui:** Add typed API, auth, theme, SSE and keyboard libraries
- **ui:** Add app shell, command palette and login screen
- **ui:** Add Llamadas live and history screen
- **api:** Serve built SPA assets and add clinic-voice ui build
- **ui:** Add browser audio capture worklet and downsampler
- **ui:** Add microphone capture, device enumeration and playback queue
- **ui:** Add typed browser call socket client
- **ui:** Add call session state machine
- **ui:** Add simulator ring, DTMF keypad and scenario list
- **ui:** Add simulator call stage with transcript and latency chips
- **ui:** Add live operator mini panel for simulator calls
- **ui:** Add Simulador screen with scenarios and live call controls
- **api:** Add policy inventory and admin privacy and seed routes
- **ui:** Add typed clients for operator data and shared ticker
- **ui:** Add Spanish copy and pending approval badge
- **ui:** Add approval queue with countdown and decision dialog
- **ui:** Add week grid with overlap layout
- **ui:** Add agenda screen with filters and appointment drawer
- **ui:** Add audit chain view with virtualized table and export
- **ui:** Add trace list and timeline detail
- **ui:** Add evaluation screen with KPI cards and history chart
- **ui:** Add settings cards for model, voice, telephony and data
- **ui:** Wire the operator screens into the app routes
- **eval:** Add strict scenario schema and the full scenario suite
- **eval:** Add metrics, independent leak detector and full runner
- **eval:** Add audio round-trip suite and synthetic caller fixtures
- **eval:** Add reports, EVAL generator and complete CLI and API runs
- **install:** Add install.sh and install.ps1 with checksum verification

### Testing

- **domain:** Cover clinic facts and service resolution
- **domain:** Cover slot generation and Ecuadorian holidays
- **policy:** Add stateful property tests and edge cases
- **speech:** Add shared speech vectors and package marker
- **speech:** Cover voice style pipeline and speech verbalizer
- **seed:** Cover demo fixtures, idempotence and demo table
- **tools:** Book every slot returned by the scheduling property
- **graph:** Cover ingest, guardrails, tool filtering and replies
- **graph:** Cover the tool loop, streaming and checkpoint restart
- **flows:** Cover identity, read-back, approval, handoff and emergency
- **sdk:** Cover facade end-to-end flows and snapshot the public API
- **api:** Cover auth, routes, SSE, WebSocket and simulator flows
- **sip:** Guard the secret file mode assertion on POSIX
- **twilio:** Cover media frames, signature validation and the websocket route
- **twilio:** Add schema-based Media Streams fixtures generated from a WAV
- **twilio:** Add Media Streams contract coverage and channel documentation
- **recording:** Cover consent paths, recorder format and the off-by-default policy
- **twilio:** Reassemble odd mu-law chunk boundaries into 20 ms frames
- **recording:** Audit recording access and erase recordings on privacy erase
- **ui:** Guard JSX literals with an i18n scan
- **ui:** Cover call session transitions, mute and errors
- **ui:** Cover evaluation tabs, results and history
- **ui:** Cover settings permissions, write-only key and erase flow
- **ui:** Add Playwright config, fixtures and microphone stub
- **ui:** Add e2e flows for calls, simulator and approvals
- **ui:** Add e2e flows for agenda, audit, traces, eval and settings
- **ui:** Add accessibility, state, layout and visual regression specs
- **ui:** Add screenshot capture, media script and UI smoke test
- **ui:** Verify captured screenshots with a stdlib PNG checker
- Harden packaging checks and docker compose environment
- **docs:** Add delivery documentation checks



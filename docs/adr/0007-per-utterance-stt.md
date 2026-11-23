# ADR 0007 — STT por intervención en lugar de streaming

- Estado: aceptado
- Fecha: 2026-11-23
- Decisores: equipo de la Clínica Dental Ceibo (ficticia)

## Context

El pipeline de voz debe transcribir español de Ecuador, decidir el fin de turno y responder con
baja latencia en CPU. faster-whisper no ofrece transcripción incremental estable: sus segmentos
se decodifican al consumir el generador y el texto parcial cambia a medida que llega más audio.
El plan define un `TurnDetector` que cierra el turno tras 700 ms de silencio (1500 ms en modo
dígitos) y un presupuesto de latencia medido por etapa.

## Decision

Transcribir **una intervención completa** después de que el VAD declare el fin de turno:

- el lector acumula PCM16 a 16 kHz, el VAD produce probabilidades y `TurnDetector` emite
  `Utterance` con pre-roll y silencio final;
- `FasterWhisperStt` decodifica el utterance completo en un hilo (`asyncio.to_thread`) con
  `language="es"`, `beam_size=1`, `vad_filter=False` y `hotwords` del dominio;
- la latencia se mide alrededor de la decodificación completa (`stt_ms`) y se publica junto con
  `endpoint_ms`, `llm_first_token_ms`, `tts_first_chunk_ms` y `first_audio_ms`;
- el streaming que sí existe es el de la **respuesta**: frases del LLM → filtro → Piper → audio
  por sentencia, de modo que la primera frase suena antes de que el modelo termine.

## Consequences

- El texto que ve el grafo es estable y completo; la identidad por dígitos y la confirmación
  hablada no dependen de hipótesis parciales.
- La latencia percibida incluye la espera de fin de turno (700 ms) más la transcripción; se
  compensa con `beam_size=1`, modelo `small` por defecto y streaming de la respuesta.
- El primer audio no puede empezar antes de terminar el turno; es una limitación declarada, no un
  fallo oculto.
- Un utterance muy largo se fuerza a los 20 s y se transcribe igual; los turnos cortos (<250 ms)
  se descartan.

## Alternatives considered

- **Streaming STT con Whisper**: descartado por texto inestable, más complejidad y nulo beneficio
  para un turno corto de recepción.
- **whisper.cpp con VAD propio en streaming**: descartado por otra cadena de compilación nativa y
  por no mejorar la latencia total de forma medible.
- **Servicio STT en la nube**: descartado por el requisito local-first y por privacidad (P1/P3).
- **Reconocimiento por gramática solo para dígitos**: descartado porque el agente también necesita
  lenguaje natural; el parser de dígitos hablados ya cubre la cédula.

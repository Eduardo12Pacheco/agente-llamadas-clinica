# ADR 0005 — Piper aislado como sidecar GPL

- Estado: aceptado
- Fecha: 2026-11-23
- Decisores: equipo de la Clínica Dental Ceibo (ficticia)

## Context

La síntesis de voz en español necesita un motor y una voz con cadena de licencias documentada.
`piper-tts==1.8.0` es GPL-3.0-or-later (embebe espeak-ng, también GPL) y publica ruedas para las
tres plataformas; las alternativas con voz latinoamericana (`kokoro-onnx`) dependen igualmente de
`phonemizer`/espeak-ng. El producto completo es MIT y el contrato de distribución exige que los
bundles no contengan componentes GPL. El plan prohíbe importar Piper, `phonemizer` o `espeakng*`
desde el paquete Python.

## Decision

Ejecutar Piper como **proceso separado** y hablarle por HTTP, sin enlazarlo ni empaquetarlo:

- sidecar local creado por `clinic-voice tts install` en `<datos>/tts/venv`, arrancado con
  `clinic-voice tts serve` en `127.0.0.1:22030`;
- alternativa reproducible en el contenedor `tts` de `docker/tts/Dockerfile`;
- contrato HTTP mínimo `POST /synthesize` (WAV 22 050 Hz mono PCM16) y `GET /info`;
- voces descargadas con URL y SHA-256 fijados en `resources/locks/voices.lock.json`;
- el adaptador `PiperHttpTts` es el único punto del código que conoce la URL, y un test AST falla
  si aparece un `import piper` en `src/`.

Esta es una mera agregación en el sentido de la GPL: el motor vive en su propio proceso y el
agente solo intercambia audio por la red local.

## Consequences

- El paquete, el wheel y los bundles PyInstaller siguen siendo MIT y pasan el escaneo de rutas y
  metadatos GPL.
- El usuario que quiere voz real instala el sidecar una vez; `--demo` funciona sin él con
  `FakeTts`.
- Hay un proceso más que puede caerse: `doctor`, `tts status` y el mensaje de error del comando
  lo detectan, y `serve --manage-tts` puede arrancarlo.
- La licencia y el MODEL_CARD de cada voz se registran en `docs/THIRD_PARTY.md`; la atribución de
  `sharvard` (CC BY 3.0) se conserva.

## Alternatives considered

- **Importar Piper en el paquete**: descartado por licencia GPL y por el contrato de distribución.
- **Kokoro-82M**: descartado por GPL transitiva de `phonemizer`/espeak-ng y por un modelo de
  310 MB.
- **sherpa-onnx con modelos Piper/Kokoro**: descartado porque la conversión de texto a fonemas
  sigue dependiendo de espeak-ng.
- **Voz sintética propia / `FakeTts` en producción**: descartado porque el producto promete voz
  natural; el generador determinista queda solo para pruebas y demo.
- **Servicio en la nube**: descartado por el requisito local-first sin cuentas ni claves.

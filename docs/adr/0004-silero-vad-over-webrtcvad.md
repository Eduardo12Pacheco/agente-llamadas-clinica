# ADR 0004 — Silero VAD en lugar de webrtcvad

- Estado: aceptado
- Fecha: 2026-11-23
- Decisores: equipo de la Clínica Dental Ceibo (ficticia)

## Context

El agente tiene que decidir cuándo empieza y termina cada turno de voz. Un VAD de mala calidad
corta al paciente o abre turnos con ruido de fondo, y en una llamada telefónica eso se percibe de
inmediato. El plan exige además que el VAD sea determinista en pruebas, que funcione sin GPU y que
el modelo quede versionado con SHA-256, sin descargarlo de forma implícita.

`webrtcvad==2.0.10` no publica ruedas desde 2017; el fork `webrtcvad-wheels==2.0.14.post1` sí las
tiene, pero es un clasificador GMM con tres niveles de agresividad, sensible al ruido y sin
probabilidad continua. Silero VAD v6.2.3 es MIT, ONNX, 2,3 MB y mide 0,11 ms por ventana de 32 ms
en CPU en esta máquina.

## Decision

Usar `silero_vad.onnx` v6.2.3 como VAD principal detrás del puerto `VadPort`, con:

- ventanas de 512 muestras a 16 kHz, estado interno `[2, 1, 128]` y contexto de 64 muestras;
- el archivo commiteado en `resources/models/silero_vad.onnx` con tamaño y SHA-256 fijados por
  `tests/unit/audio/test_silero_vad.py` y comprobado por `doctor`;
- `EnergyVad` (RMS adaptativo por ventana) como respaldo cuando onnxruntime no puede cargar el
  modelo o en pruebas que no necesitan inferencia.

El `TurnDetector` consume probabilidades, aplica umbrales configurables y conserva el pre-roll;
no conoce el modelo concreto.

## Consequences

- Los turnos toleran ruido mejor y el umbral es continuo, lo que permite probar barge-in y
  silencios con secuencias de probabilidad sintéticas.
- Se agrega `onnxruntime` (MIT) al árbol de dependencias y al bundle PyInstaller; el modelo pesa
  2,3 MB y se distribuye con la aplicación.
- El modelo no corre en GPU: consume poca CPU y evita pelear por CUDA con STT/TTS.
- Si onnxruntime falta, la calidad baja al VAD de energía; `doctor` lo advierte y el estado
  degradado queda registrado.

## Alternatives considered

- **webrtcvad / webrtcvad-wheels**: descartado por antigüedad, falta de ruedas del paquete
  original, salida discreta y peor comportamiento en ruido.
- **VAD de energía únicamente**: descartado como principal porque confunde ruido constante con
  voz; se conserva como respaldo.
- **VAD dentro de Whisper (`vad_filter=True`)**: descartado porque decide después de transcribir,
  no puede abrir un turno ni detectar barge-in en tiempo real.
- **Paquete `silero-vad` de PyPI**: descartado porque arrastra `torch` y multiplica el tamaño del
  bundle; se usa el ONNX directamente.

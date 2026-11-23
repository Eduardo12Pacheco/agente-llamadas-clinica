# Voz: STT, TTS y modelos

Esta página explica cómo el agente convierte voz en texto y texto en voz, qué modelos usa, cuánto
pesan y cómo se mantiene aislado el motor de síntesis. Todo funciona sin claves ni cuentas: los
modelos se descargan una sola vez, se verifican por SHA-256 y quedan en el directorio de datos
(`${CLINIC_HOME:-<datos de usuario>/agente-llamadas-clinica}`).

## Reconocimiento de voz (faster-whisper)

El adaptador `FasterWhisperStt` usa `faster-whisper==1.2.1` sobre CTranslate2. El audio de entrada
es PCM16 mono a 16 000 Hz; la decodificación se ejecuta en un hilo de trabajo detrás de un
semáforo de un solo carril, de modo que nunca se transcriben dos turnos a la vez ni se bloquea el
evento asíncrono.

| Modelo | Tamaño | Uso recomendado |
|---|---|---|
| `tiny` | 75 MB | pruebas, CI de audio y equipos muy limitados |
| `base` | 145 MB | suite de audio en CI y CPU modesta |
| `small` (por defecto) | 484 MB | equilibrio razonable en CPU; calidad buena en español |
| `medium` | 1,53 GB | CPU potente; más latencia que `small` |
| `large-v3-turbo` | 1,62 GB | GPU recomendada; la mejor calidad del conjunto |

Parámetros de decodificación fijos (D7): idioma `es`, `beam_size=1`, `best_of=1`, temperatura 0,
sin VAD interno de Whisper (`vad_filter=False`; el VAD del agente decide los turnos), sin
timestamps y con `hotwords` del dominio (sedes, especialidades y «cédula»). El filtro de
alucinaciones descarta textos vacíos, frases conocidas de subtítulos y segmentos con
`no_speech_prob > 0,6` y `avg_logprob < -1,0`.

Descarga:

```bash
clinic-voice voice download stt small
clinic-voice stt transcribe llamada.wav --model small
```

`voice download` muestra progreso, verifica tamaño y SHA-256 y falla con código 3 ante cualquier
discrepancia. `stt transcribe` acepta WAV de cualquier frecuencia y número de canales, los
convierte a 16 kHz mono e imprime `text`, `stt_ms` y el factor de tiempo real (`rtf`).

### GPU opcional

Con `CLINIC_STT_DEVICE=auto` (por defecto) se prefiere CUDA si CTranslate2 detecta una GPU. Si el
host expone la GPU pero le faltan las bibliotecas CUDA 12 (cuBLAS y cuDNN 9), el adaptador cae
automáticamente a CPU `int8` en la primera transcripción y lo refleja en `describe()`. Para forzar
CUDA y ver el error completo use `CLINIC_STT_DEVICE=cuda`; para forzar CPU, `CLINIC_STT_DEVICE=cpu`.
Las bibliotecas CUDA **no** se empaquetan en los binarios: se instalan aparte siguiendo el README de
faster-whisper.

## Síntesis de voz (Piper aislado)

Piper es GPL-3.0-or-later. Para no contaminar la licencia MIT del proyecto, el motor **nunca** se
importa ni se empaqueta: corre como un proceso separado (o contenedor) y el agente le habla por
HTTP. Esta es una mera agregación en el sentido de la GPL.

Dos formas de ejecutarlo:

1. **Sidecar local** (recomendado en escritorio):

   ```bash
   clinic-voice tts install     # crea <datos>/tts/venv e instala piper-tts[http]==1.8.0
   clinic-voice tts serve       # http://127.0.0.1:22030
   clinic-voice tts status
   clinic-voice tts say "Hola, buenos días." --out saludo.wav
   ```

   `tts install` usa el Python actual del proyecto o, en un binario congelado, busca `uv`,
   `python3.12` o `py -3.12`; si no encuentra ninguno, indica la alternativa Docker. El venv vive
   bajo el directorio de datos y no modifica el entorno del sistema.

2. **Contenedor** (reproducible y sin tocar el host):

   ```bash
   docker compose --profile tts up -d tts
   ```

   La imagen `docker/tts/Dockerfile` parte de `python:3.12-slim-bookworm` fijado por digest,
   instala `piper-tts[http]==1.8.0`, descarga la voz con URL y SHA-256 fijados y sirve
   `POST /synthesize` y `GET /info`. Un test compara los `ARG` de la imagen con
   `resources/locks/voices.lock.json` y falla si divergen.

Voces disponibles (ambas a 22 050 Hz mono, PCM16):

| Voz | Altavoces | Licencia | Nota |
|---|---|---|---|
| `es_ES-davefx-medium` (por defecto) | 1 | dataset CC0 | castellano; timbre claro y estable |
| `es_ES-sharvard-medium` | 2 (M=0, F=1) | dataset CC BY 3.0 (atribución) | requiere crédito en la documentación |

La conversación del agente está en español de Ecuador (usted, fechas y horas ecuatorianas); el
timbre de la voz es castellano porque es la única cadena de licencias permisiva documentada
(Decisión D9). Es una limitación declarada, no un defecto oculto.

## Integridad y almacenamiento

Los archivos de `resources/locks/` son la fuente de verdad:

- `stt-models.lock.json`: repositorio, revisión, tamaño y SHA-256 de cada archivo de cada modelo.
- `voices.lock.json`: revisión base, ruta, tamaño, SHA-256 y licencia de cada voz.

`ModelStore` descarga a `*.part`, reanuda con `Range` cuando el servidor lo permite, verifica
tamaño y SHA-256, renombra de forma atómica y escribe un marcador `.verified`. En cada `ensure`
recalcula los hashes: si el marcador existe pero un archivo fue alterado, lo vuelve a descargar.
Las rutas son:

```
<datos>/models/stt/<modelo>-<revisión8>/
<datos>/voices/<voz>/
```

La segunda es exactamente la que espera `piper.http_server --data-dir`: contiene
`<voz>.onnx`, `<voz>.onnx.json` y `MODEL_CARD`. Nada de esto se versiona en el repositorio.

## Problemas frecuentes

Si el síntoma no aparece aquí, consulte [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) y ejecute
`clinic-voice doctor` antes de cambiar la configuración.

| Síntoma | Causa probable | Solución |
|---|---|---|
| `tts say` devuelve código 3 | sidecar no iniciado | `clinic-voice tts serve` o `docker compose --profile tts up tts` |
| `Piper did not start within 60 s` | voz no descargada o puerto ocupado | `tts install`, revise `tts status` y el puerto 22030 |
| `libcublas.so.12 is not found` | GPU sin runtime CUDA | deje `auto` (cae a CPU) o instale cuBLAS/cuDNN |
| `voice download` falla con SHA-256 | descarga corrupta o espejo alterado | reintente; el archivo `.part` se borra |
| Voz entrecortada o lenta | CPU saturada | use una voz o modelo menor y revise la latencia por etapa |

## Llamadas por voz (`clinic-voice call`)

A partir de T13 el agente atiende una llamada completa: VAD → detección de fin de turno →
faster-whisper → grafo → Piper → reproducción con *barge-in*. La misma `CallSession` se usa en
todos los canales, por lo que los canales solo aportan audio y eventos.

| Comando | Qué hace |
|---|---|
| `clinic-voice call --wav llamada.wav --out respuesta.wav` | reproduce un WAV del llamante y escribe la voz del agente |
| `clinic-voice call --wav … --stt faster-whisper --stt-model tiny --tts piper` | usa los componentes reales (STT + sidecar Piper) |
| `clinic-voice call --mic` | micrófono y altavoces locales (extra `[mic]`) |
| `clinic-voice call --list-devices` | enumera dispositivos de entrada y salida |
| `clinic-voice call --demo --wav … --out …` | todo offline con LLM falso, STT con guion y voz sintética |

`--demo` usa el guion de `resources/demo/booking-demo.txt` para el STT y `booking-demo.llm.yaml`
para el modelo; con un WAV de una sola frase solo se ejercita el primer turno del guion (así se
documenta también en la prueba de humo real). Con `--mic` hacen falta `sounddevice` y PortAudio:
`pip install "agente-llamadas-clinica[mic]"` y, en Linux, `apt install libportaudio2`. Si faltan,
el comando sale con código 3 y explica cómo instalarlos.

### Barge-in, silencios y duración

- El llamante puede interrumpir: 288 ms de voz con probabilidad ≥ 0,7 mientras el agente habla
  cancelan la reproducción (se vacía la cola y se limpia el audio del canal) y el siguiente turno
  conserva la nota de interrupción para el grafo.
- Sin voz tras la respuesta: 8 s → dos repreguntas → despedida y cuelgue (`silence_timeout`).
  Mientras se esperan dígitos de la cédula el plazo es de 12 s.
- La llamada se corta a los 600 s (`CLINIC_MAX_CALL_S`) con una despedida hablada.
- Durante una aprobación humana el llamante queda en espera; a los 60 s
  (`CLINIC_APPROVAL_WAIT_S`) se marca la aprobación como expirada y se transfiere a recepción.
- La reproducción va como máximo 100 ms por delante del tiempo real (5 tramas de 20 ms).

### Latencia por turno

Cada turno guarda y emite `endpoint_ms`, `stt_ms`, `llm_first_token_ms`, `llm_total_ms`,
`tts_first_chunk_ms` y `first_audio_ms` (D12). La CLI imprime una línea `[latency]` por turno y una
tabla con p50/p95/media al final; la API y la pantalla de Evaluación los consumen desde
`call_turns` y el evento `latency.turn`. La primera frase se sintetiza y se envía antes de que el
modelo termine la respuesta: la prueba de streaming compara el primer fotograma con el fin del
stream del modelo.

### Grabación

Sigue desactivada por defecto (`CLINIC_RECORDING_ENABLED=false`). Con la
grabación activa, la primera frase de la llamada es el consentimiento; una
negativa clara la desactiva y el silencio cuenta como consentimiento implícito
(ambos auditados). `WavRecorder` escribe un WAV PCM16 de dos canales a 16 kHz
(izquierda llamante, derecha agente) alineado a la trama de 20 ms y con permisos
0600. `clinic-voice recordings purge [--days N]` aplica la retención y audita
`privacy.recording_purged`. Los detalles de política están en `docs/POLICY.md`.

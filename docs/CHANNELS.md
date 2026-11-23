# Canales de voz

Este repositorio atiende llamadas por cuatro canales reales y uno de prueba, todos detrás del
mismo contrato `TelephonyPort`: navegador (`browser`), SIP local con Asterisk (`sip`), micrófono
local / WAV (`mic`, `wav`) y Twilio Media Streams (`twilio`). Los canales `scripted` y `text`
existen para el simulador, la CLI y la evaluación.

| Canal | Audio | DTMF | Transferencia | Requisitos |
|---|---|---|---|---|
| Navegador | PCM16 16 kHz por WebSocket | sí | no (avisa handoff) | micrófono y permiso |
| SIP (Asterisk) | slin 8 kHz por AudioSocket | sí | sí, AMI a extensión 300 | Docker + softphone |
| Micrófono / WAV | PCM16 16 kHz | no | no | `sounddevice` o un WAV |
| Twilio | μ-law 8 kHz en base64 | sí | no | cuenta y URL pública |
| Scripted / text | sin audio real | sí | no | ninguno |

En todos los casos el audio se convierte a PCM16 mono a 16 kHz antes de entrar al VAD. La misma
`CallSession` ejecuta VAD → STT → grafo → TTS, así que las reglas de identidad, lectura de vuelta,
aprobación y filtro de salida no dependen del canal. La arquitectura completa está en
[`ARCHITECTURE.md`](ARCHITECTURE.md); los problemas de conexión, en
[`TROUBLESHOOTING.md`](TROUBLESHOOTING.md).

## Contrato `TelephonyPort`

```python
async def start() -> CallInfo
def inbound() -> AsyncIterator[InboundEvent]   # AudioIn | DtmfIn | TextIn | HangupIn
async def send_audio(frame_pcm16: bytes) -> None   # una trama de 20 ms al ritmo del canal
async def clear_playback() -> None
async def transfer(target: str) -> bool
async def hangup(reason: str) -> None
async def aclose() -> None
```

`wire_sample_rate` (16 000 u 8 000) y `supports_dtmf` describen el canal. Una trama de tamaño
incorrecto lanza `ValueError`; `clear_playback` y `aclose` son idempotentes; `hangup` termina el
iterador de entrada. La suite `tests/contract/test_telephony_port.py` se ejecuta sin cambios
contra todos los adaptadores.

## Navegador

El protocolo está descrito en [`ARCHITECTURE.md`](ARCHITECTURE.md) y en la especificación D13 del
plan: un AudioWorklet captura PCM16 a 16 kHz en tramas de 20 ms (640 bytes) por
`/api/v1/ws/call`; el servidor devuelve audio a tiempo real y mensajes de control `ready`, `state`,
`transcript`, `latency`, `playback.clear`, `ended` y `error`. El `Origin` debe coincidir con el
host de la petición o estar en `CLINIC_ALLOWED_ORIGINS`; la cookie de sesión es obligatoria.

El *downsampler* del worklet promedia y interpola desde la frecuencia nativa del
`AudioContext` (44,1/48 kHz), y el reproductor programa cada bloque con `AudioBufferSourceNode`.
`playback.clear` detiene todas las fuentes y reinicia el reloj de reproducción. El simulador de la
consola implementa esta misma ruta, incluido el teclado DTMF.

## SIP local (Asterisk AudioSocket)

La puesta en marcha de Linphone/Zoiper, el dialplan, los puertos y la solución de problemas están
en [`SIP.md`](SIP.md). La transferencia a recepción (extensión 300) se hace por AMI `Redirect`.

## Twilio Media Streams (opcional)

Desactivado por defecto (`CLINIC_TWILIO_ENABLED=false`). Cuando se activa, el adaptador escucha en:

```
GET /api/v1/ws/twilio/{token}
```

- Audio de entrada: μ-law 8 kHz mono en base64 dentro de eventos `media`; el adaptador lo
  decodifica a PCM16 y reensambla tramas de 20 ms (160 muestras).
- Audio de salida: eventos `media` con μ-law en base64, un `mark` por frase (`mark_sentence`) y
  `clear` en un barge-in.
- Token: secreto compartido obligatorio en la ruta. Se genera con
  `clinic-voice sip config --twilio` en `<home>/secrets.json` (modo 0600) y no se imprime en la
  consola; el valor se lee del archivo.
- Firma: si llega `X-Twilio-Signature` y `TWILIO_AUTH_TOKEN` está definido, se valida
  `base64(HMAC-SHA1(auth_token, URL pública + parámetros POST ordenados))`. Para un upgrade
  WebSocket no hay cuerpo POST, por lo que la cadena firmada es la URL pública configurada en
  `CLINIC_TWILIO_PUBLIC_URL`. Se releyó la regla en
  <https://www.twilio.com/docs/usage/webhooks/webhooks-security> el 2026-11-23.
- TwiML de ejemplo (sustituya el token leyéndolo del archivo de secretos):

```xml
<Response>
  <Connect>
    <Stream url="wss://TU-HOST-PUBLICO/api/v1/ws/twilio/TOKEN" />
  </Connect>
</Response>
```

Los fixtures de `tests/fixtures/twilio/*.jsonl` se construyeron desde el esquema público
documentado con `scripts/make_twilio_fixture.py`; **no** se capturaron de una cuenta real de
Twilio. No se usa el SDK de Twilio ni se requiere cuenta o red en los tests.

## Micrófono y WAV

`clinic-voice call --mic` usa `sounddevice` (extra `[mic]`) y reproduce por los altavoces;
`--wav FILE --out reply.wav` recorre el mismo pipeline y escribe la voz del agente. Si PortAudio o
`sounddevice` faltan, el comando sale con código 3 y explica cómo instalarlos. `--demo` reemplaza
STT, LLM y TTS por componentes falsos deterministas.

## Canales de prueba

`ScriptedCaller` reproduce una lista de acciones (`Say`, `Pause`, `Dtmf`, `Hangup`, `Wait`) y
registra las tramas enviadas, los `clear_playback`, las transferencias y el motivo de colgado.
`InjectedTextTelephony` inyecta texto sin audio y alimenta el simulador y la evaluación. Ninguno
se usa en producción.

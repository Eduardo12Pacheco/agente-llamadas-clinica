# Canales de voz

Este repositorio atiende llamadas por cuatro canales, todos detrás del mismo
contrato `TelephonyPort`: navegador (`browser`), SIP local con Asterisk
(`sip`), micrófono local / WAV (`mic`, `wav`) y Twilio Media Streams
(`twilio`). Los canales de prueba (`scripted`) solo existen para tests y para
el simulador.

## Navegador

El protocolo está descrito en `docs/ARCHITECTURE.md` y en la especificación D13
del plan: AudioWorklet captura PCM16 a 16 kHz en tramas de 20 ms (640 bytes)
por `/api/v1/ws/call`; el servidor devuelve audio a tiempo real y mensajes de
control `ready`, `state`, `transcript`, `latency`, `playback.clear`, `ended` y
`error`.

## SIP local (Asterisk AudioSocket)

La puesta en marcha de Linphone/Zoiper, el dialplan, los puertos y la solución
de problemas están en `docs/SIP.md`. La transferencia a recepción (extensión
300) se hace por AMI `Redirect`.

## Twilio Media Streams (opcional)

Desactivado por defecto (`CLINIC_TWILIO_ENABLED=false`). Cuando se activa, el
adaptador escucha en:

```
GET /api/v1/ws/twilio/{token}
```

- Audio de entrada: μ-law 8 kHz mono en base64 dentro de eventos `media`; el
  adaptador lo decodifica a PCM16 y reensambla tramas de 20 ms (160 muestras).
- Audio de salida: eventos `media` con μ-law en base64, un `mark` por frase
  (`mark_sentence`) y `clear` en un barge-in.
- Token: secreto compartido obligatorio en la ruta. Se genera con
  `clinic-voice sip config --twilio` en `<home>/secrets.json` (modo 0600) y no
  se imprime en la consola; el valor se lee del archivo.
- Firma: si llega `X-Twilio-Signature` y `TWILIO_AUTH_TOKEN` está definido, se
  valida `base64(HMAC-SHA1(auth_token, URL pública + parámetros POST ordenados))`.
  Para un upgrade WebSocket no hay cuerpo POST, por lo que la cadena firmada es
  la URL pública configurada en `CLINIC_TWILIO_PUBLIC_URL`. Se releyó la regla
  en <https://www.twilio.com/docs/usage/webhooks/webhooks-security> el
  2026-11-23.
- TwiML de ejemplo (sustituya el token leyéndolo del archivo de secretos):

```xml
<Response>
  <Connect>
    <Stream url="wss://TU-HOST-PUBLICO/api/v1/ws/twilio/TOKEN" />
  </Connect>
</Response>
```

Los fixtures de `tests/fixtures/twilio/*.jsonl` se construyeron desde el
esquema público documentado con `scripts/make_twilio_fixture.py`; **no** se
capturaron de una cuenta real de Twilio. No se usa el SDK de Twilio ni se
requiere cuenta o red en los tests.

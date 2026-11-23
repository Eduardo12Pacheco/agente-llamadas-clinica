# ADR 0006 — AudioSocket de Asterisk en lugar de una biblioteca SIP

- Estado: aceptado
- Fecha: 2026-11-23
- Decisores: equipo de la Clínica Dental Ceibo (ficticia)

## Context

El producto tiene que atender llamadas reales desde un teléfono en la misma red Wi-Fi, transferir
a una persona y funcionar sin troncal PSTN ni cuentas externas. Las bibliotecas SIP de Python
(`pjsua2`, `aiortc`, `baresip` bindings) obligan a compilar nativas, duplican el registro y el
manejo de RTP, y añaden superficie de fallo al bundle. El plan fija Asterisk 22 en Docker y el
protocolo AudioSocket (TCP con tramas tipo+longitud) como camino de audio.

## Decision

Usar Asterisk como centralita y AudioSocket como contrato de audio:

- dialplan `exten 200` ejecuta `Answer()`, genera un UUID y abre `AudioSocket(uuid, target)`;
- el agente escucha en `22040/tcp` con `asyncio.start_server`, valida la primera trama `0x01`
  (UUID de 16 bytes), acepta solo peers de `CLINIC_AUDIOSOCKET_ALLOW` y hace *pacing* de 20 ms;
- audio `slin` de 8 kHz sobre `0x10`, DTMF por `0x03`, colgado por `0x00`, con conversión a
  16 kHz interno;
- la transferencia al operador se hace por AMI `Redirect` a la extensión 300
  (`AmiClient` propio, ~100 líneas, sin dependencia);
- la configuración de PJSIP, el dialplan, RTP y AMI se versiona en `docker/asterisk/` y se prueba
  con un test marcado `docker` y un cliente Asterisk falso.

## Consequences

- No se añade ninguna biblioteca SIP nativa al paquete: solo `websockets` (ya necesario) y el
  cliente AMI propio.
- Asterisk queda aislado en su contenedor GPL-2.0 y nunca se enlaza con el código MIT.
- El audio es PCM lineal de 8 kHz, fácil de probar y de convertir a 16 kHz con el *upsampler*
  documentado.
- AudioSocket no permite cancelar el audio ya entregado a Asterisk: `clear_playback` solo vacía la
  cola local (documentado), a diferencia de Twilio, que sí tiene `clear`.
- El despliegue requiere abrir RTP 22070–22099 y configurar `HOST_LAN_IP`; los problemas de NAT
  están en `docs/SIP.md`.

## Alternatives considered

- **pjsua2 / baresip**: descartado por compilación nativa, tamaño y control total del RTP que no
  necesitamos.
- **aiortc / WebRTC hacia el teléfono**: descartado porque el escenario es un softphone SIP en LAN,
  no un navegador; el navegador ya tiene su propio WebSocket.
- **Twilio como camino principal**: descartado porque exige cuenta, número y red externa; queda
  como adaptador opcional con fixtures.
- **Asterisk AGI/EAGI**: descartado porque AGI controla el dialplan, no transporta audio en
  tiempo real; AudioSocket es el mecanismo previsto por Asterisk para este caso.

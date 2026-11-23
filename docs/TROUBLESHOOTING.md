# Solución de problemas

Esta página recoge los fallos que aparecen al ejecutar la consola, la voz y la telefonía, y cómo
diagnosticarlos sin adivinar. Empiece siempre por:

```bash
clinic-voice doctor
clinic-voice doctor --offline   # sin red ni modelos: solo entorno local
clinic-voice doctor --json      # salida legible por máquina
```

`doctor` comprueba Python y sistema operativo, directorio de datos, migraciones, SHA del VAD,
modelos STT, sidecar TTS, Ollama, sqlite-vec, dispositivos de audio, puertos y archivos de
Asterisk. Una comprobación obligatoria falla con código 1; las opcionales solo advierten.

## 1. Ollama no responde

**Síntoma:** «Modelo no disponible», `healthcheck` con `ConnectError` o el agente responde con el
mensaje de respaldo.

```bash
curl -s http://127.0.0.1:11434/api/tags
docker start ollama-agentes
export CLINIC_OLLAMA_URL=http://127.0.0.1:11500   # contenedor compartido de desarrollo
```

Si usa el contenedor compartido, el puerto es `11500`; si usa una instalación local, el valor por
defecto es `11434`. Compruebe que `CLINIC_OLLAMA_URL` no tenga una barra final ni apunte a otro
equipo. En la consola, Ajustes → Modelo → «Probar conexión» muestra el detalle.

## 2. El modelo no está descargado

**Síntoma:** `/api/tags` responde pero no aparece `qwen2.5:7b-instruct` (o `bge-m3`), y
`doctor` lo marca como obligatorio.

```bash
ollama pull qwen2.5:7b-instruct
ollama pull bge-m3
# o, en Docker:
docker exec ollama-agentes ollama pull qwen2.5:7b-instruct
docker exec ollama-agentes ollama pull bge-m3
```

El modelo de chat y el de embeddings son campos de configuración (`CLINIC_LLM_MODEL`,
`CLINIC_EMBED_MODEL`): si cambia uno, descargue el que corresponda. `clinic-voice doctor` imprime
el comando exacto que falta.

## 3. Un puerto está ocupado

**Síntoma:** `address already in use` al arrancar.

Los puertos del proyecto son 22005 (API + UI), 22001 (Vite), 22002 (Playwright), 22010 (Ollama del
bundle), 22030 (Piper), 22040 (AudioSocket), 22050 (AMI), 22060 (SIP) y 22070–22099 (RTP).

```bash
ss -ltnp | grep -E '2200[0-9]|220[3-9][0-9]'
fuser -k 22002/tcp       # solo el servidor de pruebas de este repo
clinic-voice serve --port 22006
```

No use los puertos 8000/8080/5000/3000: otro agente del portafolio puede estar usándolos.

## 4. El micrófono no funciona en el navegador

**Síntoma:** banner «No se pudo acceder al micrófono», `NotAllowedError` en la consola del
navegador.

- El navegador solo permite `getUserMedia` en `http://127.0.0.1` o HTTPS. Abra la consola en
  `http://127.0.0.1:22005/simulador`, no en una IP sin TLS.
- Pulse el icono del candado → Permisos → Micrófono → Permitir, y recargue.
- Cierre otras aplicaciones que retengan el micrófono (videollamadas, grabadores).
- En Linux, compruebe que el dispositivo exista: `arecord -l` y `clinic-voice call --list-devices`.
- Si `sounddevice` o PortAudio faltan en la CLI, instale `pip install
  "agente-llamadas-clinica[mic]"` y, en Debian/Ubuntu, `libportaudio2`.

## 5. El sidecar de Piper no arranca

**Síntoma:** `tts say` sale con código 3, `Piper did not start within 60 s` o no hay voz.

```bash
clinic-voice tts status
clinic-voice tts install        # crea el venv e instala piper-tts[http]
clinic-voice tts serve          # 127.0.0.1:22030
curl -s http://127.0.0.1:22030/info
```

Revise que el puerto 22030 esté libre y que la voz esté descargada
(`clinic-voice voice list`, `clinic-voice voice download voice es_ES-davefx-medium`). En Docker:
`docker compose --profile tts up -d tts` y `docker compose logs tts`. `--demo` no necesita Piper:
usa `FakeTts`.

## 6. Asterisk o el registro SIP fallan

**Síntoma:** `401 Unauthorized`, el teléfono no registra, la llamada a 200 no entra o no hay audio.

```bash
docker compose --profile sip --env-file "$CLINIC_HOME/sip.env" up -d --build
docker compose --profile sip logs asterisk
docker compose --profile sip exec asterisk asterisk -rx "pjsip show endpoints"
clinic-voice sip status
```

- `401`: usuario o contraseña incorrectos; vuelva a leer las contraseñas de `sip.env` y reinicie
  el softphone. Las contraseñas no se imprimen por consola.
- Registra pero no hay audio: revise `HOST_LAN_IP`, abra `22070-22099/udp` y desactive ICE/STUN.
  La red del teléfono no debe estar dentro de `172.16.0.0/12` (reservada para Docker).
- El agente calla: `AUDIOSOCKET_TARGET` debe ser `host.docker.internal:22040` con el agente en el
  host, o `app:22040` dentro del bundle; la IP del contenedor debe estar en
  `CLINIC_AUDIOSOCKET_ALLOW`.
- La transferencia no suena: la extensión 300 debe estar registrada y `AMI_SECRET` coincidir.

Los pasos completos de Linphone y Zoiper están en [`SIP.md`](SIP.md).

## 7. NAT y `HOST_LAN_IP`

**Síntoma:** el softphone registra en la LAN pero el audio viaja a una IP inalcanzable.

Asterisk anuncia la IP configurada en `HOST_LAN_IP`. Si el equipo tiene varias interfaces, fíjela
explícitamente:

```bash
clinic-voice sip config --ip 192.168.1.50 --write-env
docker compose --profile sip --env-file "$CLINIC_HOME/sip.env" up -d
```

Mantenga `rtp_symmetric=yes`, `force_rport=yes` y `rewrite_contact=yes`; no abra AMI (22050) a la
LAN.

## 8. `sqlite-vec` no carga

**Síntoma:** `doctor` advierte «vector search disabled» y la recuperación usa solo FTS5.

Ocurre en compilaciones de Python sin `enable_load_extension`. La aplicación sigue funcionando con
búsqueda léxica y RRF degradado; la memoria de la clínica se recupera igual para las preguntas
frecuentes. Para habilitarlo, use el Python de `uv` (incluye la extensión) o instale una
distribución oficial. No es un fallo bloqueante y queda registrado en el log.

## 9. Windows SmartScreen

**Síntoma:** al ejecutar `clinic-voice.exe` del zip, SmartScreen muestra «Windows protegió su PC».

El bundle no está firmado. Use «Más información» → «Ejecutar de todas formas» solo si descargó el
archivo de la release oficial y verificó `SHA256SUMS`; o compile desde el código fuente. No
desactive SmartScreen de forma global.

## 10. macOS Gatekeeper

**Síntoma:** «no se puede abrir porque proviene de un desarrollador no identificado».

El bundle de macOS arm64 no está firmado ni notarizado. Tras verificar el SHA-256:

```bash
xattr -dr com.apple.quarantine /ruta/al/clinic-voice
```

También puede autorizarlo en Ajustes del Sistema → Privacidad y seguridad → «Abrir igualmente».

## 11. `--demo` no es una conversación real

`serve --demo` y `chat --demo` son una repetición guiada con LLM, STT y TTS falsos y
deterministas. Para conversar de verdad necesita Ollama con el modelo descargado,
`clinic-voice tts install`, `clinic-voice seed --demo-users` y un `serve` sin `--demo`; las
contraseñas se leen del archivo que imprime el comando (nunca se muestran en la consola). La
diferencia está explicada en [`DEMO.md`](DEMO.md).

## 12. Dónde mirar

- `clinic-voice doctor --json`: estado estructurado.
- Ajustes → Modelo / Voz / Audio / Telefonía: estado en la consola.
- Logs JSON de `serve` (o consola en `chat`): incluyen `call_id`, latencias y decisiones de
  política, con PII redactada.
- Auditoría: `clinic-voice audit verify`; en la consola, Auditoría muestra el estado de la cadena.
- Si el problema persiste, abra un issue con la salida de `doctor --json`, la versión
  (`clinic-voice version`) y los pasos para reproducirlo. Nunca incluya cédulas, teléfonos,
  correos ni claves reales.

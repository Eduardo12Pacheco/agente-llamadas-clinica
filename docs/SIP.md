# Telefonía SIP local (Asterisk + AudioSocket)

La consola y el agente pueden atender llamadas reales desde un teléfono en la misma
red Wi-Fi sin servicios en la nube. Asterisk corre en Docker y habla con el agente
por el protocolo **AudioSocket** (TCP, PCM 8 kHz) en el puerto 22040; para transferir
al operador humano usa **AMI** (`Redirect`) a la extensión 300.

> Clínica ficticia con datos sintéticos — demostración de portafolio.

Si un paso no funciona, la tabla de la sección 10 y [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md)
recogen los fallos de NAT, registro y audio.

## Requisitos

- Docker Engine 24+ y Docker Compose v2.
- El agente ejecutándose en la misma máquina (`clinic-voice serve --sip`).
- Un softphone SIP en el teléfono y otro en la laptop del operador.
- Puertos libres: `22040/tcp` (AudioSocket en el host), `22050/tcp` (AMI, solo
  `127.0.0.1`), `22060/udp` y `22060/tcp` (SIP), `22070-22099/udp` (RTP).
- La IP LAN del host debe ser alcanzable desde el teléfono. No uses `localhost`
  en el softphone.

## 1. Generar parámetros y secretos

```bash
export CLINIC_HOME="${CLINIC_HOME:-$HOME/.local/share/agente-llamadas-clinica}"
clinic-voice sip config --write-env
```

El comando detecta la IP LAN, crea `<CLINIC_HOME>/sip.env` con permisos `0600` y
muestra la tabla de parámetros:

| Parámetro | Valor |
|---|---|
| Dominio / servidor | `<IP_LAN>:22060` |
| Transporte | UDP (también TCP) |
| Extensión del paciente | usuario `100` |
| Extensión del operador | usuario `300` |
| AMI | `127.0.0.1:22050`, usuario `clinic` |
| AudioSocket | `host.docker.internal:22040` |

Las contraseñas **no se imprimen**; están en `sip.env`. Para fijar la IP manualmente:

```bash
clinic-voice sip config --ip 192.168.1.50 --write-env
```

## 2. Levantar Asterisk

```bash
docker compose --profile sip --env-file "$CLINIC_HOME/sip.env" up -d --build
docker compose --profile sip logs asterisk
```

La primera compilación descarga y compila Certified Asterisk 22.8-cert5 con los
módulos AudioSocket (unos 2 minutos). Los contenedores usan el proyecto
`agente-llamadas-clinica` y solo publican puertos del bloque 22000–22099.

Comprueba el estado:

```bash
docker compose --profile sip ps
docker compose --profile sip exec asterisk asterisk -rx "core show uptime"
docker compose --profile sip exec asterisk asterisk -rx "pjsip show endpoints"
docker compose --profile sip exec asterisk asterisk -rx "dialplan show 200@clinic"
```

`pjsip show endpoints` debe listar `100/100` y `300/300` en estado `Unavailable`
hasta que cada softphone se registre.

## 3. Arrancar el agente con AudioSocket

En otra terminal, con el mismo `CLINIC_HOME`:

```bash
clinic-voice serve --sip
```

El log muestra `sip.listener.started host=0.0.0.0 port=22040`. Si ejecutas
`clinic-voice sip status`, verás `audiosocket: listening`. Con Asterisk apagado y
el agente detenido, el mismo comando imprime `audiosocket: not listening` y sale
con código 0.

## 4. Configurar Linphone en el teléfono (extensión 100)

Android/iOS, pasos textuales:

1. Instala Linphone y abre **Asistente** → **Usar una cuenta SIP**.
2. Nombre de usuario: `100`.
3. Contraseña: la de `SIP_PASSWORD_100` en `sip.env`.
4. Dominio / servidor SIP: `<IP_LAN>:22060` (sin `sip:`).
5. Transporte: **UDP**.
6. En **Ajustes → Audio**, habilita solo **PCMU (G.711 µ-law)** y **PCMA
   (G.711 A-law)**; desactiva Opus, G.722 y los codecs de video.
7. En **Ajustes → Red**, desactiva **ICE** y **STUN** para pruebas en LAN.
8. Marca `200` para llamar a la recepcionista de IA.

## 5. Configurar Zoiper en el teléfono (extensión 100)

1. **Settings → Accounts → Add account → SIP**.
2. Username: `100`; Password: el de `sip.env`.
3. Domain: `<IP_LAN>:22060`; Transport: **UDP**.
4. **Network settings**: desactiva STUN/ICE; RTP range `22070-22099`.
5. **Audio codecs**: deja PCMU/PCMA al inicio y desactiva el resto.
6. Marca `200`.

## 6. Softphone del operador (extensión 300)

En la laptop del operador puedes usar Linphone Desktop o MicroSIP con los mismos
pasos, pero usuario `300` y su contraseña. Mantenlo registrado. Cuando el agente
transfiere una llamada:

1. El paciente escucha «Le comunico con recepción, un momento por favor.».
2. El agente envía un `Redirect` AMI a la extensión `300`.
3. El softphone del operador suena y Asterisk desconecta el AudioSocket.
4. Si el operador no contesta en 25 s, la llamada termina.

## 7. Qué escucha el paciente

- Saludo y preguntas del agente (Piper TTS).
- Su voz se decodifica con faster-whisper (CPU por defecto).
- En transferencias, la frase de espera y luego el timbre del operador.
- Al colgar, el `Hangup()` del dialplan cierra el AudioSocket.

## 8. Firewall

En Linux con UFW:

```bash
sudo ufw allow 22060/udp
sudo ufw allow 22060/tcp
sudo ufw allow 22070:22099/udp
```

No abras `22050/tcp` a la LAN: AMI se publica solo en `127.0.0.1`. El puerto
`22040/tcp` lo consume Asterisk dentro de Docker a través de
`host.docker.internal`, no el teléfono.

## 9. Trazas esperadas en `docker compose logs asterisk`

```text
Asterisk certified-22.8-cert5 ...
  == Using SIP RTP CoS mark 5
    -- Executing [200@clinic:1] NoOp("PJSIP/100-...", "AI receptionist call from 100") ...
    -- Executing [200@clinic:3] AudioSocket("PJSIP/100-...", "<uuid>,host.docker.internal:22040") ...
```

En el agente verás `sip.listener.started`, `sip.call_opened` y, al transferir,
`sip.transfer`. El registro de auditoría encadenado conserva esos eventos.

## 10. Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| `401 Unauthorized` al registrar | Contraseña o usuario incorrectos | Copia de nuevo `SIP_PASSWORD_100`/`300` desde `sip.env` y reinicia el softphone |
| Registra, pero no hay audio | IP LAN incorrecta, RTP bloqueado o `local_net` no coincide | Usa `--ip` con la IP que ve el teléfono; abre `22070-22099/udp`; revisa que la red del teléfono no sea `172.16/12` |
| Audio en una sola dirección | NAT o `rtp_symmetric` desactivado | Mantén `rtp_symmetric=yes`, `force_rport=yes`, `rewrite_contact=yes`; desactiva ICE/STUN |
| La llamada conecta pero el agente calla | `AUDIOSOCKET_TARGET` inalcanzable o IP fuera de `CLINIC_AUDIOSOCKET_ALLOW` | Verifica `host.docker.internal:22040`; añade la subred del contenedor a la allow-list |
| Audio entrecortado o metálico | Códec incorrecto | Deja solo PCMU/PCMA en el softphone y en Asterisk |
| La transferencia falla | `AMI_SECRET` distinto o extensión 300 sin registrar | Regenera `sip.env`, recrea el contenedor y registra el softphone 300 |
| `HOST_LAN_IP is required` al arrancar el contenedor | Falta `--env-file sip.env` | Repite `docker compose --profile sip --env-file "$CLINIC_HOME/sip.env" up -d` |
| `audiosocket: not listening` | El agente no se inició con `--sip` | Ejecuta `clinic-voice serve --sip` |

## 11. Apagar

```bash
docker compose --profile sip down
```

`down -v` borra el volumen de voces de Piper; no es necesario para TTS porque la
voz se descarga en el primer arranque.

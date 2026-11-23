# Datos de demostración — Clínica Dental Ceibo

Datos 100 % sintéticos, generados con la semilla `20261122` y el reloj de demostración `2026-12-01 09:00 America/Guayaquil`. Ninguna persona real está representada aquí. Los pacientes P0001-P0008 existen para demostrar aprobaciones, reprogramaciones, reservas, representantes legales y bloqueos; el resto del conjunto se genera con el mismo reloj.

## Cómo usar la demo

```bash
uv run clinic-voice seed --demo-users
uv run clinic-voice chat --demo
uv run clinic-voice serve --demo
```

`serve --demo` imprime la ruta de `demo-credentials.json`; léala para entrar como `recepcion`, `clinician` o `admin` (las contraseñas nunca se muestran en la consola). `--demo` es una repetición guiada con LLM, STT y TTS falsos: para una conversación real hacen falta Ollama, `clinic-voice tts install` y un `serve` sin `--demo` (ver [`README.md`](../README.md) y [`PACKAGING.md`](PACKAGING.md)).

## Pacientes de referencia

| ID | Rol en las demos | Cédula | Nacimiento | Teléfono | Citas |
|---|---|---|---|---|---|
| P0001 | Cita en 24 h: cancelar requiere aprobación de recepción | 2845294525 | 1976-03-19 | +593 99 000 1001 | A0001 LIM 2026-12-02 08:00; A0002 LIM 2026-12-09 10:00 |
| P0002 | Reprogramación reciente: un segundo cambio requiere aprobación | 2816568816 | 1982-02-08 | +593 99 000 1002 | A0003 RES 2026-12-10 09:00 |
| P0003 | Sin citas futuras: reserva de demostración | 2837007331 | 1987-11-20 | +593 99 000 1003 | A0058 LIM 2026-11-20 14:00 |
| P0004 | Representante legal de la paciente menor P0050 | 2840379677 | 1995-06-22 | +593 99 000 1004 | A0064 EXT 2026-11-16 10:00; A0009 ORV 2026-12-26 09:30 |
| P0005 | Valoración de ortodoncia completada: elegible para control | 2806585135 | 1980-06-08 | +593 99 000 1005 | A0004 ORV 2026-11-19 09:00; A0081 IMV 2026-12-17 08:30; A0025 LIM 2026-12-17 11:15; A0061 ORC 2026-12-24 13:15; A0065 ORC 2026-12-24 17:30; A0053 ORC 2026-12-31 16:00 |
| P0006 | Consulta de valoración completada: elegible para endodoncia | 2838432405 | 1967-07-19 | +593 99 000 1006 | A0005 CON 2026-11-20 10:00; A0030 ENM 2026-11-23 13:45; A0014 RES 2026-12-04 16:30; A0017 END 2026-12-07 15:15; A0020 IMV 2026-12-11 13:30; A0032 END 2026-12-23 13:15; A0021 ENM 2026-12-30 10:30 |
| P0007 | Reservado para escenarios de bloqueo por intentos fallidos | 2801795945 | 1968-07-04 | +593 99 000 1007 | A0082 EXT 2026-12-03 15:30; A0054 PER 2026-12-29 13:15 |
| P0008 | Tres citas futuras: prueba de lectura de lista | 2835220894 | 1965-04-17 | +593 99 000 1008 | A0006 LIM 2026-12-03 10:00; A0007 EXT 2026-12-08 15:00; A0008 PER 2026-12-09 09:00 |

Los datos se regeneran de forma determinista con `uv run python -m clinic_voice_agent.adapters.persistence.seed --write-doc docs/DEMO.md` sobre un `CLINIC_HOME` vacío; una prueba falla si esta tabla se desvía de la base sembrada.

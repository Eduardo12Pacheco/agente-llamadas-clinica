# Políticas y controles

Los controles son código determinista, no instrucciones del prompt. Las
decisiones del modelo pasan por la puerta de políticas (`domain/policy/gate.py`)
antes de ejecutar cualquier herramienta; los datos personales se filtran por
clasificación P0–P4 y toda salida pasa por `OutputFilter`.

## Grabación de llamadas

- Desactivada por defecto (`CLINIC_RECORDING_ENABLED=false`). Sin consentimiento
  no se crea archivo ni se reproduce la frase de consentimiento.
- Cuando está activa, la **primera** intervención del agente es:
  "Esta llamada será grabada con fines de calidad. Si no está de acuerdo,
  dígalo ahora." Después se abre una ventana de escucha de 4 s por el mismo
  camino VAD/STT de la llamada.
- Una negativa clara ("no", "no autorizo", "no quiero") desactiva la grabación
  para esa llamada, el agente responde "De acuerdo, no grabaremos esta llamada."
  y se audita `call.recording_declined`.
- Una respuesta afirmativa se audita como consentimiento explícito; el silencio
  dentro de la ventana se considera consentimiento implícito y se audita como
  `implicit` (decisión registrada en el plan, T16). En ambos casos se audita
  `call.recording_started` y se abre el grabador.
- El archivo es WAV PCM16 de dos canales a 16 kHz (izquierda llamante, derecha
  agente), con relleno de silencio alineado a la trama de 20 ms, permisos 0600
  y ruta relativa en `calls.recording_path`. Se considera P3: la API solo lo
  entrega a roles `clinician|admin`.
- `clinic-voice recordings purge [--days N]` borra los archivos cuya antigüedad
  alcanza la retención (`CLINIC_RECORDING_RETENTION_DAYS`, 30 días por defecto),
  limpia `recording_path` y audita `privacy.recording_purged`. `--days 0` borra
  todas las grabaciones.
- Un error de disco al grabar se registra y nunca interrumpe la llamada.

## Resumen posterior a la llamada

`SummaryService` pide al modelo un resumen de máximo tres frases usando solo
hechos P0–P2 del paciente verificado. El texto pasa por `OutputFilter`; si el
modelo falla, tarda más de `CLINIC_LLM_TIMEOUT_S`, devuelve vacío o su salida se
bloquea, se usa la plantilla determinista de `build_summary`. Las llamadas no
verificadas nunca llegan al modelo. El resumen se guarda en `calls.summary` y lo
reutilizan los tickets de transferencia.

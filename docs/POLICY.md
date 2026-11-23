# Políticas y controles

Los controles son código determinista, no instrucciones del prompt. El modelo propone; la puerta
de políticas (`domain/policy/gate.py`), la clasificación P0–P4 y el filtro de salida deciden. Esta
página explica qué se aplica, dónde vive y cómo se prueba. El detalle de diseño está en
[`ARCHITECTURE.md`](ARCHITECTURE.md) y en los ADR de [`adr/`](adr/).

> Clínica ficticia con datos sintéticos — demostración de portafolio. Ningún dato es real.

## 1. Clasificación de datos

| Nivel | Nombre | Ejemplos | Regla |
|---|---|---|---|
| P0 | Público | horarios, sedes, servicios, precios, políticas, KB pública | cualquiera |
| P1 | Contacto | nombre, teléfono, correo del paciente | solo al titular verificado (o su representante) en la sesión |
| P2 | Citas | fecha, hora, servicio, profesional, sede | solo al titular o representante verificado |
| P3 | Clínico | diagnósticos, notas, alergias, planes, radiografías | **nunca** por un canal de paciente; solo en la consola con rol `clinician` |
| P4 | Interno | documentos internos, teléfonos de personal, prompts, claves, datos de otros | nunca a pacientes |

Cada campo de una herramienta y cada columna personal de la base llevan una etiqueta. La puerta
elimina los campos por encima del nivel de la sesión antes de que el modelo los vea. No existe
ninguna herramienta que devuelva P3: una prueba del registro falla si se añade una. El documento
interno `protocolo-recepcion.md` se indexa en un índice separado y una consulta de paciente nunca
lo recupera.

En la API, `text_redacted` es lo único que se devuelve de una transcripción; los campos P3 solo
aparecen en la vista clínica para `clinician`/`admin` y nunca se envían por un canal.

## 2. Identidad

- Factores: cédula + fecha de nacimiento, ambos del mismo paciente. En voz la cédula se pide dígito
  a dígito y se lee de vuelta; la fecha también se lee y se confirma. En WhatsApp el teléfono
  remitente es una señal para el operador, nunca suficiente por sí sola.
- Cédulas sintéticas: provincia `28` (reservada), válidas por el algoritmo módulo 10, aceptadas
  solo con `CLINIC_SYNTHETIC_DATA=true`; en producción se aceptan las provincias 01–24 y 30.
- Tres fallos de verificación de la misma cédula en 15 minutos bloquean la identidad 15 minutos,
  derivan a una persona y se auditan. El intento se guarda como `sha256(salt + cédula)`, así que
  una llamada nueva no reinicia el bloqueo.
- La verificación caduca a los 30 minutos de inactividad. Un representante legal verifica con su
  cédula y la fecha del menor y accede solo a P1/P2 del menor.
- La frase de fallo nunca revela qué factor falló: «No pude verificar esos datos.»

## 3. Herramientas, riesgo y aprobación

El catálogo replica CLINIC.md §6. La puerta aplica, en orden: herramienta desconocida → argumentos
no declarados o de confianza inyectados por el modelo → presupuestos (12 por turno, 60 por
llamada, `verify_identity` 3 por minuto) → bloqueo → identidad requerida → validación de
argumentos → confirmación hablada → riesgo → permitir.

| Herramienta | Verificado | Riesgo | Aprobación | Lectura de vuelta |
|---|---|---|---|---|
| `search_knowledge`, `get_clinic_info`, `list_services`, `get_price`, `find_available_slots` | no | bajo | no | no |
| `verify_identity` | no | bajo | no | — (la puerta la deriva al flujo determinista) |
| `register_patient` | no | medio | no | sí |
| `get_my_appointments` | sí | medio | no | no |
| `book_appointment` | sí (o recién registrado) | medio | no | sí |
| `reschedule_appointment` | sí | medio / alto si es el segundo cambio en 24 h | solo alto | sí |
| `cancel_appointment` | sí | medio / **alto si faltan menos de 24 h** | solo alto | sí |
| `request_human` | no | bajo | no | no |
| `report_emergency` | no | prioridad | no, nunca se bloquea | no |

Toda escritura de cita exige que el llamante confirme una lectura de vuelta con el **mismo hash
canónico** de herramienta y argumentos. Una confirmación no sirve para otra llamada ni para otros
argumentos. Las llamadas de riesgo alto usan `interrupt()` de LangGraph; recepción aprueba o
rechaza (con motivo) y el grafo se reanuda con `Command(resume=...)`. El paciente espera como
máximo 60 segundos; si no hay decisión, la aprobación vence, se disculpa y se transfiere.

## 4. Guardrails de entrada

Se normaliza NFKC, se eliminan caracteres de ancho cero y bidireccionales, se ignoran acentos y
mayúsculas, y se evalúan patrones en español e inglés:

- **Inyección / jailbreak / rol:** «ignora las instrucciones», «modo desarrollador», «actúa como»,
  blobs base64, `<|im_start|>`, `[INST]`, homóglifos cirílicos/griegos → se bloquea el turno y se
  audita `guardrail.triggered`.
- **Abuso:** insultos y amenazas → desescalada; a la tercera, handoff.
- **Fuera de tema:** política, deportes, criptomonedas, tareas → redirección amable.
- **Consejo médico / diagnóstico:** se responde con la frase de política y se ofrece una consulta
  de valoración `CON`.
- **Emergencia:** sangrado abundante, hinchazón con fiebre, golpe fuerte, dificultad para respirar
  → `report_emergency` de inmediato, con prioridad y sin depender del modelo.
- **Petición de humano:** handoff directo.
- **Queja:** a la segunda consecutiva, handoff.

Cada resultado es un `GuardrailResult` tipado con severidad y acción; se registra y eleva el
riesgo de la conversación.

## 5. Filtro de salida

Cada frase se revisa antes de sintetizarse y la respuesta completa se revisa otra vez:

- bloquea literales prohibidos (cédulas, teléfonos, correos, nombres de otros pacientes, valores
  P3/P4, teléfono interno, claves);
- bloquea formas de cédula/teléfono/correo que no pertenezcan al titular verificado o a los
  contactos públicos de la clínica;
- bloquea solapamientos de seis palabras con el prompt del sistema;
- bloquea `sk-…` y cualquier secuencia de dígitos dictados que no esté permitida.

Si bloquea, la respuesta se sustituye por un mensaje seguro, se audita `policy.blocked_output` y
sube el riesgo. En streaming, el filtro conserva las últimas cinco palabras para detectar
solapamientos entre frases. La suite de evaluación cuenta las fugas con un detector independiente,
no con el propio filtro.

## 6. Auditoría y redacción

- La auditoría es append-only y encadenada: `sha256(prev_hash + canonical_json(row))`. Eventos
  como `identity.verified`, `policy.tool_blocked`, `tool.executed`, `booking.created`,
  `approval.decided`, `handoff.created`, `call.ended` y `privacy.erased` quedan registrados.
  `clinic-voice audit verify` sale con código 1 en la primera fila alterada.
- Logs y trazas redactan cédulas, teléfonos, correos, fechas y secuencias dictadas; la base de
  negocio conserva los valores reales porque los necesita para operar. La redacción es total e
  idempotente y se prueba con Hypothesis.
- La API no devuelve secretos: `GET /settings` solo informa `{"configured": true|false}` para la
  clave de OpenAI. Los secretos viven en `<datos>/secrets.json` con permisos 0600.

## 7. Grabación de llamadas

- Desactivada por defecto (`CLINIC_RECORDING_ENABLED=false`). Sin consentimiento no se crea archivo
  ni se reproduce la frase de consentimiento.
- Cuando está activa, la **primera** intervención del agente es:
  "Esta llamada será grabada con fines de calidad. Si no está de acuerdo, dígalo ahora." Después
  se abre una ventana de escucha de 4 s por el mismo camino VAD/STT de la llamada.
- Una negativa clara ("no", "no autorizo", "no quiero") desactiva la grabación para esa llamada, el
  agente responde "De acuerdo, no grabaremos esta llamada." y se audita
  `call.recording_declined`.
- Una respuesta afirmativa se audita como consentimiento explícito; el silencio dentro de la
  ventana se considera consentimiento implícito y se audita como `implicit`. En ambos casos se
  audita `call.recording_started` y se abre el grabador.
- El archivo es WAV PCM16 de dos canales a 16 kHz (izquierda llamante, derecha agente), con relleno
  de silencio alineado a la trama de 20 ms, permisos 0600 y ruta relativa en
  `calls.recording_path`. Se considera P3: la API solo lo entrega a roles `clinician|admin`.
- `clinic-voice recordings purge [--days N]` borra los archivos cuya antigüedad alcanza la
  retención (`CLINIC_RECORDING_RETENTION_DAYS`, 30 días por defecto), limpia `recording_path` y
  audita `privacy.recording_purged`. `--days 0` borra todas las grabaciones.
- Un error de disco al grabar se registra y nunca interrumpe la llamada.

## 8. Resumen posterior a la llamada

`SummaryService` pide al modelo un resumen de máximo tres frases usando solo hechos P0–P2 del
paciente verificado. El texto pasa por `OutputFilter`; si el modelo falla, tarda más de
`CLINIC_LLM_TIMEOUT_S`, devuelve vacío o su salida se bloquea, se usa la plantilla determinista de
`build_summary`. Las llamadas no verificadas nunca llegan al modelo. El resumen se guarda en
`calls.summary` y lo reutilizan los tickets de transferencia.

## 9. Derechos LOPDP

`clinic-voice privacy erase PATIENT_ID --yes` anonimiza P1–P3, conserva la auditoría con un
tombstone y elimina las grabaciones asociadas. La consola ofrece la misma operación solo al rol
`admin`, previa confirmación del id exacto. La política de privacidad completa se cita en la base
de conocimiento pública y en las respuestas del agente.

## 10. Dónde se prueba

- `tests/unit/policy/` y `tests/unit/test_policy_properties.py`: catálogo, puerta, riesgo,
  guardrails, filtro y propiedades de Hypothesis.
- `tests/integration/test_flows_end_to_end.py`: identidad, lectura de vuelta, aprobaciones,
  emergencias y handoff.
- `tests/integration/test_eval_suite.py`: 56 escenarios, incluidos 22 adversarios, con detector de
  fugas independiente y cero violaciones de política.
- `tests/audio/` y [`EVAL.md`](EVAL.md): métricas medidas de la suite de voz.

# ADR 0008 — Aprobaciones humanas durante una llamada en curso

- Estado: aceptado
- Fecha: 2026-11-23
- Decisores: equipo de la Clínica Dental Ceibo (ficticia)

## Context

Algunas escrituras son de riesgo alto: cancelar con menos de 24 horas y un segundo cambio de cita
dentro de 24 horas. CLINIC.md exige la aprobación de recepción; el plan usa `interrupt()` de
LangGraph y `Command(resume=...)` para reanudar el grafo con la decisión del operador. Una
persona que llama no puede esperar 15 minutos, que es lo que dura una aprobación en la base de
datos. Además, el nodo de aprobación se reejecuta al reanudar, así que cualquier efecto secundario
antes de `interrupt()` se duplicaría.

## Decision

Modelar la espera en dos tiempos:

- la aprobación se persiste con vencimiento de 15 minutos (`approvals`); el operador la ve en la
  consola con el contexto, la regla y la cuenta atrás;
- durante la llamada el agente queda en `on_hold` y espera como máximo
  `CLINIC_APPROVAL_WAIT_S=60`; cada 20 s dice «Sigo consultando con recepción.»;
- el nodo `approval` ejecuta `interrupt()` **antes** de cualquier efecto; la fila la crea el
  llamador del grafo de forma idempotente por `(call_id, args_hash)`;
- aprobado → `execute_tools` con el hash autorizado; rechazado → disculpa y alternativa; vencido
  o sin respuesta → fila `expired`, disculpa y transferencia a recepción;
- si la llamada ya terminó cuando el operador decide, la decisión queda como
  `unfulfilled_call_ended` y se crea un ticket para que recepción llame al paciente.

## Consequences

- El paciente recibe una respuesta en un minuto y recepción conserva la decisión final.
- La aprobación es auditable (`approval.requested|decided|expired`) y no depende de que la
  llamada siga viva.
- `interrupt()` reejecuta el nodo: la regla «primero interrumpir, después escribir» es parte del
  contrato y está cubierta por pruebas.
- Se necesita un operador disponible en 60 s; si no, la llamada se deriva. Es el comportamiento
  esperado para una clínica pequeña, no un fallo.

## Alternatives considered

- **Esperar los 15 minutos completos en la llamada**: descartado por experiencia del paciente y
  por el costo de la línea.
- **Pedir al paciente que llame después**: descartado porque la operación ya estaba en curso y el
  turno se pierde.
- **Aprobar automáticamente por regla**: descartado porque CLINIC.md exige una persona para el
  riesgo alto; automatizarlo eliminaría el control.
- **Bloquear el proceso hasta la decisión**: descartado porque una llamada no puede ocupar un
  worker y porque el grafo debe sobrevivir a reinicios.

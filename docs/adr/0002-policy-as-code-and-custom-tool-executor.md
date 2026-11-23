# ADR 0002 — Política como código y ejecutor de herramientas propio

- Estado: aceptado
- Fecha: 2026-11-22
- Decisores: equipo de la Clínica Dental Ceibo (ficticia)

## Context

El agente puede recibir llamadas de cualquier persona y el modelo de lenguaje puede equivocarse,
ser manipulado o intentar acciones fuera de su alcance. Los requisitos de `CLINIC.md` exigen
clasificación de datos P0–P4, permisos y riesgo por herramienta, verificación de identidad,
confirmación de lectura de las escrituras, aprobación humana y auditoría. Nada de eso puede
depender de que el prompt se cumpla.

El catálogo de herramientas incluye escrituras sobre citas (`book_appointment`,
`reschedule_appointment`, `cancel_appointment`) y ninguna herramienta puede devolver datos
clínicos P3. Además, los argumentos que envía el modelo no son confiables: un `patient_id` o un
`cedula` provistos por el LLM deben descartarse.

## Decision

Implementar la política como código puro en `domain/policy/` y hacer que **toda** llamada del
LLM pase por un nodo `policy_gate` antes de `execute_tools`. Las herramientas se exponen al
modelo como `StructuredTool` para que pueda elegirlas, pero la ejecución no ocurre dentro del
modelo.

El gate, en orden determinista:

1. rechaza herramientas desconocidas;
2. elimina argumentos reservados (`patient_id`, `subject_patient_id`, `actor`, `clearance`) y
   audita `policy.untrusted_arg`;
3. aplica presupuestos de llamadas por turno y por llamada;
4. bloquea si la identidad está bloqueada;
5. exige verificación para herramientas que la requieren;
6. valida argumentos con pydantic;
7. exige confirmación con el mismo hash canónico de argumentos para las escrituras;
8. evalúa el riesgo y deriva a aprobación humana cuando corresponde;
9. solo entonces permite.

Los resultados se filtran por clasificación antes de convertirse en `ToolMessage`, y la salida
completa pasa otra vez por el filtro de salida. La auditoría es un registro encadenado por hash.

No se usa `ToolNode` de LangGraph porque ejecuta las llamadas sin pasar por el gate, el filtro
de clasificación y la auditoría en el orden requerido; sustituirlo habría exigido envolverlo de
todos modos.

## Consequences

- Un modelo adversarial no puede ejecutar una herramienta prohibida ni filtrar campos por
  encima del nivel de acceso de la sesión: las pruebas de propiedad lo verifican.
- Hay más código propio que mantener (gate, catálogo, riesgo, filtros) y una prueba de
  arquitectura que impide que otras aristas lleguen a `execute_tools`.
- La latencia agrega pasos deterministas, despreciables frente al costo del modelo.
- El catálogo es la única fuente de verdad para nombres, argumentos, riesgo y requisitos; una
  herramienta nueva sin metadatos no se puede ejecutar.

## Alternatives considered

- **`ToolNode` estándar con instrucciones en el prompt:** no es un control; un prompt no impide
  una llamada prohibida y no deja auditoría estructurada.
- **Filtrar solo la salida final:** no evita efectos secundarios (citas creadas o canceladas) y
  llegaría tarde para la aprobación humana.
- **Middleware del proveedor del modelo:** depende del proveedor, no es testeable sin red y no
  cubre el modo falso usado en CI.

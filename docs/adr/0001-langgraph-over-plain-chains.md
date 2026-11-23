# ADR 0001 — LangGraph en lugar de cadenas simples

- Estado: aceptado
- Fecha: 2026-11-22
- Decisores: equipo de la Clínica Dental Ceibo (ficticia)

## Context

El agente de recepción telefónica debe mantener el estado de una llamada durante varios turnos,
verificar la identidad con un flujo determinista, pedir confirmación explícita antes de escribir
citas, detener la conversación para que una persona apruebe acciones de riesgo y sobrevivir a
reinicios del proceso. Una cadena lineal de LangChain no expresa ciclos, interrupciones ni
reanudación con estado persistente sin construir esa máquina de estados a mano.

El plan fija LangGraph `1.2.x` y un checkpointer SQLite (`AsyncSqliteSaver`) para que las
conversaciones sobrevivan a reinicios, además de `interrupt()` y `Command(resume=...)` para la
aprobación humana.

## Decision

Usar un `StateGraph` de LangGraph con:

- un estado tipado `VoiceState` (`TypedDict`) con reducers para mensajes y trazas;
- nodos explícitos y aristas condicionales para enrutar guardrails, identidad, confirmación,
  aprobación, herramientas y respuesta;
- un `CallRuntime` como contexto no persistido para servicios, reloj, sinks y auditoría;
- `AsyncSqliteSaver` abierto en el ciclo de vida de la aplicación y cerrado al apagar;
- `interrupt()` en el nodo de aprobación y reanudación desde la API/CLI mediante
  `Command(resume=...)`.

El grafo vive en `application/graph/` y depende solo de puertos y del dominio; los adaptadores
(LLM, base de datos, canales) se inyectan y no se serializan en el estado.

## Consequences

- El flujo conversacional es explícito, testeable nodo por nodo y visible en un diagrama Mermaid
  generado por el propio grafo.
- La persistencia de checkpoints agrega una base de datos más (`checkpoints.db`) y obliga a
  versionar el estado; los cambios incompatibles requieren una migración de hilos.
- El nodo de aprobación debe ejecutar `interrupt()` antes de cualquier efecto secundario, porque
  LangGraph reejecuta el nodo al reanudar. Esta regla queda documentada en el código y en las
  pruebas.
- La curva de aprendizaje de LangGraph es mayor que la de una cadena, pero el equipo ya la
  adoptó en la ronda anterior.

## Alternatives considered

- **Cadena lineal de LangChain:** simple para preguntas y respuestas, pero sin ciclos,
  interrupciones ni reanudación; habría que reimplementar el grafo a mano.
- **Máquina de estados propia:** control total, pero duplica el checkpointer, la reanudación y
  la integración con herramientas que LangGraph ya ofrece y probó en esta versión.
- **LangGraph con estado global mutable:** descartado porque rompe el tipado y la reanudación
  determinista desde un checkpoint.

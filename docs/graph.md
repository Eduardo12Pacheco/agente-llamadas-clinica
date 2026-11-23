# Grafo del agente de voz

Documento generado por `clinic-voice graph --mermaid --write docs/graph.md`.
No se edita a mano: una prueba falla si el diagrama o la tabla se desvían
del grafo compilado.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	ingest(ingest)
	input_guard(input_guard)
	agent(agent)
	policy_gate(policy_gate)
	execute_tools(execute_tools)
	respond(respond)
	guardrail_reply(guardrail_reply)
	identity(identity)
	readback(readback)
	confirmation(confirmation)
	approval(approval)
	handoff(handoff)
	emergency(emergency)
	__end__([<p>__end__</p>]):::last
	__start__ --> ingest;
	agent -.-> policy_gate;
	agent -.-> respond;
	approval -.-> execute_tools;
	approval -.-> handoff;
	approval -.-> respond;
	confirmation -.-> approval;
	confirmation -.-> execute_tools;
	confirmation -.-> respond;
	emergency --> respond;
	execute_tools -.-> agent;
	execute_tools -.-> respond;
	guardrail_reply --> respond;
	handoff --> respond;
	identity -.-> agent;
	identity -.-> handoff;
	identity -.-> respond;
	ingest --> input_guard;
	input_guard -. &nbsp;end&nbsp; .-> __end__;
	input_guard -.-> agent;
	input_guard -.-> confirmation;
	input_guard -.-> emergency;
	input_guard -.-> guardrail_reply;
	input_guard -.-> handoff;
	input_guard -.-> identity;
	policy_gate -.-> agent;
	policy_gate -.-> approval;
	policy_gate -.-> execute_tools;
	policy_gate -.-> identity;
	policy_gate -.-> readback;
	readback --> respond;
	respond --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

## Nodos

| Nodo | Responsabilidad |
|---|---|
| `ingest` | Normaliza el turno, expira la verificación y reinicia contadores. |
| `input_guard` | Guardrails deterministas de entrada y eventos de auditoría. |
| `agent` | Modelo conversacional; transmite frases por el filtro de salida. |
| `policy_gate` | Puerta de políticas: permisos, riesgo, confirmación y auditoría. |
| `execute_tools` | Ejecuta las llamadas autorizadas y filtra campos por clasificación. |
| `respond` | Filtro final de la respuesta completa y formato de voz. |
| `guardrail_reply` | Respuesta determinista para inyección, abuso o tema fuera de alcance. |
| `identity` | Flujo determinista de cédula y fecha de nacimiento con lectura de vuelta. |
| `readback` | Lectura de vuelta determinista antes de una escritura. |
| `confirmation` | Confirmación hablada de la lectura de vuelta pendiente. |
| `approval` | Interrupción para aprobación humana de acciones de alto riesgo. |
| `handoff` | Traspaso a recepción con ticket y resumen P0-P2. |
| `emergency` | Protocolo de emergencia con ticket urgente, sin pasar por el modelo. |

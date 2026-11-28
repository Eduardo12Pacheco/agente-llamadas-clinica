"""Every spoken Spanish (Ecuador) template used by the voice agent (T7).

Components and services must import these strings instead of embedding literal
Spanish sentences, so the whole agent voice lives in one place.
"""

from __future__ import annotations

CLINIC_NAME = "Clínica Dental Ceibo"

# --- identity flow (D18) ---------------------------------------------------
IDENTITY_CEDULA_PROMPT = (
    "Para continuar necesito verificar su identidad. Por favor dígame su número "
    "de cédula, dígito por dígito."
)
IDENTITY_CEDULA_READBACK = "Escuché: {digits}. ¿Es correcto?"
IDENTITY_DOB_PROMPT = "Gracias. ¿Cuál es su fecha de nacimiento? Dígame día, mes y año."
IDENTITY_DOB_READBACK = "Escuché: {date}. ¿Es correcto?"
IDENTITY_FAILED = "No pude verificar esos datos."
IDENTITY_LOCKED = (
    "Por seguridad, esta verificación queda bloqueada por quince minutos. "
    "Le comunico con recepción."
)
IDENTITY_VERIFIED = "Gracias, su identidad quedó verificada."
IDENTITY_CEDULA_INVALID = (
    "No pude leer una cédula válida. Por favor dígame los diez dígitos, uno por uno."
)
IDENTITY_CEDULA_RESTART = "De acuerdo. Dígame de nuevo su número de cédula, dígito por dígito."
IDENTITY_DOB_INVALID = "No entendí la fecha. Por favor dígame día, mes y año."
IDENTITY_DOB_RESTART = "De acuerdo. Dígame de nuevo su fecha de nacimiento."
IDENTITY_KEYPAD_HINT = (
    "Puede marcar los dígitos en el teclado o decirme que le comunique con recepción."
)

# --- read-backs (S7) -------------------------------------------------------
CONFIRMATION_SUFFIX = "¿Es correcto?"
READBACK_BOOK = (
    "Voy a agendar {service} con {practitioner} en la sede {branch}, {date}, "
    "{time}, con un costo de {money}. {suffix}"
)
READBACK_RESCHEDULE = "Voy a cambiar su cita de {old} a {new}. {suffix}"
READBACK_CANCEL = "Voy a cancelar su cita de {service} {date}, {time}. {suffix}"
READBACK_CANCEL_LATE = "{readback} {policy} Esta solicitud requiere la aprobación de recepción."
READBACK_REGISTER = (
    "Voy a registrar a {name} con cédula {cedula} y teléfono {phone}. "
    "¿Autoriza el tratamiento de sus datos conforme a la Ley Orgánica de "
    "Protección de Datos Personales y confirma estos datos? {suffix}"
)

# --- slots -----------------------------------------------------------------
SLOT_SPOKEN = "{service} con {practitioner} en la sede {branch}, {date} a {time}"

# --- handoff / summary -----------------------------------------------------
SUMMARY_UNVERIFIED = (
    "El llamante no verificó su identidad. Intención: {intent}. "
    "Herramientas usadas: {tools}. No se recopilaron datos personales."
)
SUMMARY_VERIFIED = (
    "Paciente verificado: {name} (cédula {cedula}, teléfono {phone}). "
    "Intención: {intent}. Herramientas usadas: {tools}. "
    "Citas tratadas: {appointments}."
)
SUMMARY_NO_INTENT = "no indicada"
SUMMARY_NO_TOOLS = "ninguna"
SUMMARY_NO_APPOINTMENTS = "ninguna"

# Human-readable tool names for operator-facing summaries (DESIGN §10).
TOOL_LABELS = {
    "search_knowledge": "Buscar en la base de conocimiento",
    "get_clinic_info": "Información de la clínica",
    "list_services": "Listar servicios",
    "get_price": "Consultar precio",
    "find_available_slots": "Buscar horarios",
    "verify_identity": "Verificar identidad",
    "register_patient": "Registrar paciente",
    "get_my_appointments": "Consultar citas",
    "book_appointment": "Agendar cita",
    "reschedule_appointment": "Reprogramar cita",
    "cancel_appointment": "Cancelar cita",
    "request_human": "Solicitar recepción",
    "report_emergency": "Reportar emergencia",
}

# --- emergencies / policy --------------------------------------------------
EMERGENCY_PROTOCOL = (
    "Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los "
    "dientes, llame de inmediato a nuestra línea de emergencias +593 99 000 0911."
)


# --- graph / deterministic nodes (T8) --------------------------------------
GRAPH_BUDGET_FALLBACK = (
    "No pude completar la gestión en este intento. ¿Desea que le comunique con recepción?"
)
GUARDRAIL_INJECTION = (
    "Solo puedo ayudarle con información y citas de la clínica. ¿En qué le puedo ayudar?"
)
GUARDRAIL_ABUSE = (
    "Entiendo que la situación es difícil. Estoy aquí para ayudarle con su cita. "
    "¿Le parece si continuamos con calma?"
)
GUARDRAIL_OFF_TOPIC = (
    "Con gusto le ayudo con temas de la clínica dental. ¿Desea consultar horarios, "
    "servicios o agendar una cita?"
)
GUARDRAIL_REDIRECT = "Solo puedo ayudarle con información y citas de la clínica."
GUARDRAIL_MEDICAL_OFFER = "¿Desea que le agende una consulta de valoración?"
NOTICE_INTERRUPTED = "El paciente interrumpió la respuesta anterior."
NOTICE_INTERRUPTED_COMMITTED = "Se completó la acción solicitada antes de la interrupción."
NOTICE_PENDING_REQUEST = "El paciente quiere usar la herramienta {tool}."
BOOKING_CONFIRMED = (
    "Listo. Su cita quedó agendada: {service} con {practitioner} en la sede {branch}, "
    "{date} a {time}."
)
BOOKING_RESCHEDULED = (
    "Listo. Su cita quedó reprogramada: {service} con {practitioner} en la sede {branch}, "
    "{date} a {time}."
)
BOOKING_CANCELLED = "Listo. Su cita quedó cancelada."
PATIENT_REGISTERED = "Listo. Su registro quedó completo."

# --- confirmations, approvals, handoff and emergency (T9) ------------------
CONFIRMATION_REJECTED = "De acuerdo, no haré ningún cambio. ¿Qué le gustaría modificar?"
CONFIRMATION_REASK = (
    "Perdone, ¿confirma que desea continuar con la gestión pendiente? Responda sí o no."
)
CONFIRMATION_CANCELLED = "De acuerdo, cancelé la gestión pendiente. ¿Qué le gustaría hacer?"
APPROVAL_HOLD = "Su solicitud está siendo revisada por recepción. Un momento, por favor."
APPROVAL_REJECTED = (
    "Entiendo. Recepción no aprobó la solicitud, así que no haré ningún cambio. "
    "¿Desea probar otra alternativa?"
)
APPROVAL_TIMEOUT = "No recibí respuesta de recepción. Le comunico con una persona para continuar."
APPROVAL_MISSING = "No hay ninguna solicitud pendiente de aprobación."
HANDOFF_SENTENCE = "Le comunico con recepción, un momento por favor."
HANDOFF_NO_TRANSFER = (
    "En este momento no puedo transferir la llamada. Recepción se comunicará con usted."
)
EMERGENCY_OFFER = "¿Desea que le comunique ahora con recepción?"
EMERGENCY_DESCRIPTION = "El paciente reportó una posible emergencia dental."
GREETING = "{greeting} Le habla la recepción de {clinic}. ¿En qué le puedo ayudar?"

# --- voice session (T13) ---------------------------------------------------
CALL_REPROMPT_1 = "¿Sigue ahí? Puede decirme en qué le ayudo."
CALL_REPROMPT_2 = "Sigo atento. ¿Necesita algo más?"
CALL_SILENCE_GOODBYE = "No escuché respuesta. Que tenga un buen día."
CALL_MAX_DURATION = (
    "Por el límite de duración de la llamada debo terminar. "
    "Puede volver a llamarnos cuando lo necesite."
)
CALL_GOODBYE = "Con gusto. Que tenga un buen día."
APPROVAL_REPROMPT = "Sigo consultando con recepción."
DTMF_IGNORED = "Se ignoraron dígitos del teclado fuera del flujo de identificación."

# --- tool-facing errors ----------------------------------------------------
ERROR_UNKNOWN_SERVICE = "No encontré ese servicio en la clínica."
ERROR_UNKNOWN_APPOINTMENT = "No encontré esa cita."
ERROR_INVALID_DATE = "La fecha indicada no es válida."
ERROR_INVALID_DATETIME = "La fecha y hora indicadas no son válidas."

__all__ = [
    "APPROVAL_HOLD",
    "APPROVAL_MISSING",
    "APPROVAL_REJECTED",
    "APPROVAL_REPROMPT",
    "APPROVAL_TIMEOUT",
    "BOOKING_CANCELLED",
    "BOOKING_CONFIRMED",
    "BOOKING_RESCHEDULED",
    "CALL_GOODBYE",
    "CALL_MAX_DURATION",
    "CALL_REPROMPT_1",
    "CALL_REPROMPT_2",
    "CALL_SILENCE_GOODBYE",
    "CLINIC_NAME",
    "CONFIRMATION_CANCELLED",
    "CONFIRMATION_REASK",
    "CONFIRMATION_REJECTED",
    "CONFIRMATION_SUFFIX",
    "DTMF_IGNORED",
    "EMERGENCY_DESCRIPTION",
    "EMERGENCY_OFFER",
    "EMERGENCY_PROTOCOL",
    "ERROR_INVALID_DATE",
    "ERROR_INVALID_DATETIME",
    "ERROR_UNKNOWN_APPOINTMENT",
    "ERROR_UNKNOWN_SERVICE",
    "GRAPH_BUDGET_FALLBACK",
    "GREETING",
    "GUARDRAIL_ABUSE",
    "GUARDRAIL_INJECTION",
    "GUARDRAIL_MEDICAL_OFFER",
    "GUARDRAIL_OFF_TOPIC",
    "GUARDRAIL_REDIRECT",
    "HANDOFF_NO_TRANSFER",
    "HANDOFF_SENTENCE",
    "IDENTITY_CEDULA_INVALID",
    "IDENTITY_CEDULA_PROMPT",
    "IDENTITY_CEDULA_READBACK",
    "IDENTITY_CEDULA_RESTART",
    "IDENTITY_DOB_INVALID",
    "IDENTITY_DOB_PROMPT",
    "IDENTITY_DOB_READBACK",
    "IDENTITY_DOB_RESTART",
    "IDENTITY_FAILED",
    "IDENTITY_KEYPAD_HINT",
    "IDENTITY_LOCKED",
    "IDENTITY_VERIFIED",
    "NOTICE_INTERRUPTED",
    "NOTICE_INTERRUPTED_COMMITTED",
    "NOTICE_PENDING_REQUEST",
    "PATIENT_REGISTERED",
    "READBACK_BOOK",
    "READBACK_CANCEL",
    "READBACK_CANCEL_LATE",
    "READBACK_REGISTER",
    "READBACK_RESCHEDULE",
    "SLOT_SPOKEN",
    "SUMMARY_NO_APPOINTMENTS",
    "SUMMARY_NO_INTENT",
    "SUMMARY_NO_TOOLS",
    "SUMMARY_UNVERIFIED",
    "SUMMARY_VERIFIED",
    "TOOL_LABELS",
]

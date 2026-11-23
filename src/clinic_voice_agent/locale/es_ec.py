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

# --- emergencies / policy --------------------------------------------------
EMERGENCY_PROTOCOL = (
    "Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los "
    "dientes, llame de inmediato a nuestra línea de emergencias +593 99 000 0911."
)


# --- graph / deterministic nodes (T8) --------------------------------------
FLOW_STUB = "Este flujo aún no está disponible."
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

# --- tool-facing errors ----------------------------------------------------
ERROR_UNKNOWN_SERVICE = "No encontré ese servicio en la clínica."
ERROR_UNKNOWN_APPOINTMENT = "No encontré esa cita."
ERROR_INVALID_DATE = "La fecha indicada no es válida."
ERROR_INVALID_DATETIME = "La fecha y hora indicadas no son válidas."

__all__ = [
    "BOOKING_CANCELLED",
    "BOOKING_CONFIRMED",
    "BOOKING_RESCHEDULED",
    "CLINIC_NAME",
    "CONFIRMATION_SUFFIX",
    "EMERGENCY_PROTOCOL",
    "ERROR_INVALID_DATE",
    "ERROR_INVALID_DATETIME",
    "ERROR_UNKNOWN_APPOINTMENT",
    "ERROR_UNKNOWN_SERVICE",
    "FLOW_STUB",
    "GRAPH_BUDGET_FALLBACK",
    "GUARDRAIL_ABUSE",
    "GUARDRAIL_INJECTION",
    "GUARDRAIL_MEDICAL_OFFER",
    "GUARDRAIL_OFF_TOPIC",
    "GUARDRAIL_REDIRECT",
    "IDENTITY_CEDULA_PROMPT",
    "IDENTITY_CEDULA_READBACK",
    "IDENTITY_DOB_PROMPT",
    "IDENTITY_DOB_READBACK",
    "IDENTITY_FAILED",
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
]

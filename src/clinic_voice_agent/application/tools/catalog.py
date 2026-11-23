"""LangChain ``StructuredTool`` schemas for the thirteen clinic tools (T7).

The tools are exposed to the model only so ``bind_tools`` can render their JSON
schemas; every actual call is executed by :class:`ToolExecutor` after the policy
gate, never by invoking the runnable directly.
"""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field


class ToolExecutionError(Exception):
    """A tool could not be executed with the supplied arguments."""


class _EmptyArgs(BaseModel):
    """No arguments."""


class SearchKnowledgeArgs(BaseModel):
    query: str = Field(description="Consulta en lenguaje natural sobre la clínica.")


class GetClinicInfoArgs(BaseModel):
    topic: str = Field(default="", description="Tema: horarios, sedes, contacto o vacío.")


class GetPriceArgs(BaseModel):
    service: str = Field(description="Código o nombre del servicio.")


class FindAvailableSlotsArgs(BaseModel):
    service: str = Field(description="Código o nombre del servicio.")
    date_from: str = Field(description="Primera fecha del rango (AAAA-MM-DD).")
    date_to: str = Field(description="Última fecha del rango (AAAA-MM-DD).")
    branch: str | None = Field(default=None, description="Sede URD o SAM.")
    practitioner_id: str | None = Field(default=None, description="Id del profesional.")


class VerifyIdentityArgs(BaseModel):
    cedula: str = Field(description="Cédula de 10 dígitos.")
    birth_date: str = Field(description="Fecha de nacimiento (AAAA-MM-DD).")


class RegisterPatientArgs(BaseModel):
    full_name: str = Field(description="Nombre completo del paciente.")
    cedula: str = Field(description="Cédula de 10 dígitos.")
    birth_date: str = Field(description="Fecha de nacimiento (AAAA-MM-DD).")
    phone: str = Field(description="Teléfono de contacto.")
    email: str | None = Field(default=None, description="Correo electrónico.")
    branch: str | None = Field(default=None, description="Sede preferida URD o SAM.")
    insurer: str | None = Field(default=None, description="Seguro médico, si aplica.")
    consent_lopdp: bool = Field(description="El paciente autorizó el tratamiento LOPDP.")
    guardian_name: str | None = Field(default=None, description="Nombre del representante.")
    guardian_cedula: str | None = Field(default=None, description="Cédula del representante.")


class BookAppointmentArgs(BaseModel):
    service: str = Field(description="Código del servicio.")
    branch: str = Field(description="Sede URD o SAM.")
    start_at: str = Field(description="Inicio del turno en ISO 8601.")
    practitioner_id: str | None = Field(default=None, description="Id del profesional.")


class RescheduleAppointmentArgs(BaseModel):
    appointment_id: str = Field(description="Id de la cita existente (A0001).")
    start_at: str = Field(description="Nuevo inicio en ISO 8601.")
    practitioner_id: str | None = Field(default=None, description="Nuevo profesional.")


class CancelAppointmentArgs(BaseModel):
    appointment_id: str = Field(description="Id de la cita existente (A0001).")
    reason: str | None = Field(default=None, description="Motivo de la cancelación.")


class RequestHumanArgs(BaseModel):
    reason: str = Field(description="Motivo del traspaso a recepción.")


class ReportEmergencyArgs(BaseModel):
    description: str = Field(default="", description="Descripción breve de la emergencia.")


_DESCRIPTIONS = {
    "search_knowledge": "Busca en la base de conocimiento pública de la clínica.",
    "get_clinic_info": "Devuelve horarios, sedes y contactos públicos.",
    "list_services": "Lista los servicios con su duración y precio.",
    "get_price": "Devuelve el precio de un servicio.",
    "find_available_slots": "Busca turnos libres para un servicio y rango de fechas.",
    "verify_identity": "Verifica la identidad; la ejecuta el flujo determinista, no el modelo.",
    "register_patient": "Registra un paciente nuevo con consentimiento LOPDP.",
    "get_my_appointments": "Lista las citas futuras del paciente verificado.",
    "book_appointment": "Agenda una cita para el paciente verificado.",
    "reschedule_appointment": "Reprograma una cita del paciente verificado.",
    "cancel_appointment": "Cancela una cita del paciente verificado.",
    "request_human": "Transfiere la llamada a una persona de recepción.",
    "report_emergency": "Activa el protocolo de emergencia y el traspaso urgente.",
}

_SCHEMAS: dict[str, type[BaseModel]] = {
    "search_knowledge": SearchKnowledgeArgs,
    "get_clinic_info": GetClinicInfoArgs,
    "list_services": _EmptyArgs,
    "get_price": GetPriceArgs,
    "find_available_slots": FindAvailableSlotsArgs,
    "verify_identity": VerifyIdentityArgs,
    "register_patient": RegisterPatientArgs,
    "get_my_appointments": _EmptyArgs,
    "book_appointment": BookAppointmentArgs,
    "reschedule_appointment": RescheduleAppointmentArgs,
    "cancel_appointment": CancelAppointmentArgs,
    "request_human": RequestHumanArgs,
    "report_emergency": ReportEmergencyArgs,
}


def _refuse(**kwargs: Any) -> str:
    del kwargs
    raise ToolExecutionError("tools must run through the policy gate and ToolExecutor")


def build_tools(registry_deps: object | None = None) -> list[BaseTool]:
    """Build the thirteen structured tools used by ``bind_tools``."""
    del registry_deps
    return [
        StructuredTool.from_function(
            func=_refuse,
            name=name,
            description=description,
            args_schema=_SCHEMAS[name],
        )
        for name, description in _DESCRIPTIONS.items()
    ]


__all__ = ["ToolExecutionError", "build_tools"]

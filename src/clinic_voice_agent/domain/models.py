"""Small domain enums shared by every layer.

They are pure ``Enum``/``IntEnum`` types on purpose: no framework imports may
leak into the domain (see the import-linter contract).
"""

from __future__ import annotations

from enum import IntEnum, StrEnum


class Classification(IntEnum):
    """Field-level data classification (CLINIC.md section 4)."""

    P0 = 0
    P1 = 1
    P2 = 2
    P3 = 3
    P4 = 4

    @property
    def label(self) -> str:
        """Return the canonical ``P<n>`` label used in documents and the UI."""
        return f"P{self.value}"


class Risk(StrEnum):
    """Risk level of a tool call (CLINIC.md section 6)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    PRIORITY = "priority"


class Role(StrEnum):
    """Operator roles (CLINIC.md section 9)."""

    RECEPCION = "recepcion"
    CLINICIAN = "clinician"
    ADMIN = "admin"


class ChannelKind(StrEnum):
    """Supported conversation channels."""

    BROWSER = "browser"
    SIP = "sip"
    TWILIO = "twilio"
    MIC = "mic"
    WAV = "wav"
    TEXT = "text"
    SCRIPTED = "scripted"


class TurnSource(StrEnum):
    """How a caller turn reached the agent."""

    SPEECH = "speech"
    DTMF = "dtmf"
    TEXT = "text"


class CallOwner(StrEnum):
    """Who currently owns the conversation."""

    BOT = "bot"
    HUMAN = "human"
    CLOSED = "closed"


class CallEndReason(StrEnum):
    """Why a call ended."""

    HANGUP = "hangup"
    SILENCE_TIMEOUT = "silence_timeout"
    MAX_DURATION = "max_duration"
    HANDOFF = "handoff"
    TRANSFERRED = "transferred"
    ERROR = "error"
    GOODBYE = "goodbye"

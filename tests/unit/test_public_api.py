"""Public SDK API snapshot (S1): exports and facade signatures must not drift."""

from __future__ import annotations

import inspect

import clinic_voice_agent as sdk

EXPECTED_EXPORTS = {
    "AgentReply",
    "ApprovalOutcome",
    "CallEvent",
    "ChatModelPort",
    "ClinicVoiceAgent",
    "Settings",
    "SttPort",
    "TelephonyPort",
    "TurnInput",
    "TtsPort",
    "__version__",
}

EXPECTED_SIGNATURES = {
    "from_settings": (
        "(settings: 'Settings', ports: 'AgentPorts | None' = None) -> 'ClinicVoiceAgent'"
    ),
    "start_call": (
        "(self, channel: 'str | ChannelKind' = <ChannelKind.TEXT: 'text'>, "
        "caller_label: 'str | None' = None) -> 'CallHandle'"
    ),
    "respond": (
        "(self, call_id: 'str', text: 'str', source: 'Source' = 'text', "
        "confidence: 'float | None' = None) -> 'AgentReply'"
    ),
    "stream_respond": (
        "(self, call_id: 'str', text: 'str', source: 'Source' = 'text', "
        "confidence: 'float | None' = None) -> 'AsyncIterator[AgentChunk]'"
    ),
    "decide_approval": (
        "(self, approval_id: 'str', approve: 'bool', reason: 'str | None' = None, "
        "actor: 'str' = 'operator') -> 'ApprovalOutcome'"
    ),
    "expire_approvals": "(self) -> 'int'",
    "end_call": "(self, call_id: 'str', reason: 'str' = 'hangup') -> 'CallSummary'",
    "start": "(self) -> 'None'",
    "aclose": "(self) -> 'None'",
}


def test_public_exports_include_the_s1_names() -> None:
    assert set(sdk.__all__) >= EXPECTED_EXPORTS
    for name in sdk.__all__:
        assert hasattr(sdk, name), name
    assert sdk.__version__ == "0.1.0.dev0"
    assert isinstance(sdk.__all__, list)


def test_facade_signatures_are_snapshotted() -> None:
    for name, expected in EXPECTED_SIGNATURES.items():
        signature = inspect.signature(getattr(sdk.ClinicVoiceAgent, name))
        assert str(signature) == expected, name


def test_public_values_are_typed_dataclasses() -> None:
    for name in (
        "AgentReply",
        "ApprovalOutcome",
        "CallEvent",
        "TurnInput",
        "AgentChunk",
        "CallHandle",
    ):
        value = getattr(sdk, name)
        assert hasattr(value, "__dataclass_fields__"), name

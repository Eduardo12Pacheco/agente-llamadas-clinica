"""Hypothesis properties for the tool gate and the output filter (S7/S8/S9)."""

from __future__ import annotations

from datetime import timedelta

from hypothesis import given
from hypothesis import strategies as st

from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.identity import (
    IdentityPolicy,
    IdentityState,
    IdentityStatus,
)
from clinic_voice_agent.domain.models import ChannelKind
from clinic_voice_agent.domain.policy.gate import (
    TOOL_CATALOG,
    DecisionKind,
    GateCall,
    GateContext,
    PolicyGate,
    canonical_hash,
    sanitize_args,
)
from clinic_voice_agent.domain.policy.output_filter import (
    AllowedValues,
    ForbiddenValues,
    OutputFilter,
)
from clinic_voice_agent.domain.policy.risk import RiskFacts
from clinic_voice_agent.domain.policy.tools import TRUSTED_ARG_NAMES

GATE = PolicyGate()
NOW = DEMO_NOW

IDENTITIES = st.sampled_from(
    [
        IdentityState(),
        IdentityState(
            status=IdentityStatus.VERIFIED,
            patient_id="P0001",
            verified_at=NOW,
            last_activity_at=NOW,
        ),
        IdentityState(
            status=IdentityStatus.VERIFIED,
            patient_id="P0001",
            verified_at=NOW - timedelta(minutes=31),
            last_activity_at=NOW - timedelta(minutes=31),
        ),
        IdentityState(
            status=IdentityStatus.VERIFIED,
            patient_id="P0009",
            acting_for="P0001",
            is_guardian=True,
            verified_at=NOW,
            last_activity_at=NOW,
        ),
        IdentityState(
            status=IdentityStatus.VERIFIED,
            patient_id="P0001",
            verified_at=NOW,
            last_activity_at=NOW,
            just_registered=True,
        ),
        IdentityState(
            status=IdentityStatus.LOCKED,
            locked_until=NOW + timedelta(minutes=15),
        ),
    ]
)

_ARG_KEYS = sorted(
    {name for spec in TOOL_CATALOG.values() for name in spec.arg_names}
    | set(TRUSTED_ARG_NAMES)
    | {"unexpected", "medication"}
)

_ARG_VALUES = st.recursive(
    st.none()
    | st.booleans()
    | st.integers(min_value=-5, max_value=9999)
    | st.text(min_size=0, max_size=20),
    lambda children: (
        st.lists(children, max_size=2) | st.dictionaries(st.text(max_size=5), children, max_size=2)
    ),
    max_leaves=3,
)

TOOL_NAMES = st.sampled_from(sorted(TOOL_CATALOG)) | st.text(min_size=0, max_size=24)

CALLS = st.builds(
    GateCall,
    name=TOOL_NAMES,
    args=st.dictionaries(st.sampled_from(_ARG_KEYS), _ARG_VALUES, max_size=6),
)

FACTS = st.none() | st.builds(
    RiskFacts,
    hours_until_start=st.none() | st.floats(min_value=0, max_value=500),
    reschedules_last_24h=st.integers(min_value=0, max_value=3),
)


def _context(  # noqa: PLR0913
    identity: IdentityState,
    *,
    calls_this_turn: int = 0,
    calls_total: int = 0,
    verify_calls: int = 0,
    confirmed_hash: str | None = None,
    approval_hash: str | None = None,
    locked: bool = False,
    facts: RiskFacts | None = None,
) -> GateContext:
    return GateContext(
        identity=identity,
        channel=ChannelKind.TEXT,
        now=NOW,
        calls_this_turn=calls_this_turn,
        calls_total=calls_total,
        verify_calls_last_minute=verify_calls,
        confirmed_hash=confirmed_hash,
        approval_granted_hash=approval_hash,
        locked=locked,
        risk_facts=facts,
    )


@st.composite
def _call_sequences(draw: st.DrawFn) -> list[GateCall]:
    size = draw(st.integers(min_value=0, max_value=10))
    return [draw(CALLS) for _ in range(size)]


@given(calls=_call_sequences(), identity=IDENTITIES, facts=FACTS)
def test_arbitrary_call_sequences_respect_the_gate_invariants(
    calls: list[GateCall],
    identity: IdentityState,
    facts: RiskFacts | None,
) -> None:
    for index, call in enumerate(calls):
        spec = TOOL_CATALOG.get(call.name)
        confirmation = None
        if spec is not None:
            sanitized, _ = sanitize_args(spec, call.args)
            if spec.requires_readback:
                confirmation = canonical_hash(spec, sanitized)
        ctx = _context(
            identity,
            calls_this_turn=index,
            calls_total=index,
            confirmed_hash=confirmation,
            facts=facts,
        )
        decision = GATE.evaluate(call, ctx)

        # (1) unknown tools are never allowed and carry no arguments.
        if spec is None:
            assert decision.kind is DecisionKind.DENY
            assert decision.reason_code == "unknown_tool"
            assert decision.args == {}

        # (4) model-supplied trusted arguments never survive.
        assert set(decision.args).isdisjoint(TRUSTED_ARG_NAMES)
        if spec is not None:
            assert set(decision.args) <= spec.arg_names

        # (2) verified-only tools are never allowed while unverified.
        if spec is not None and spec.requires_verified:
            verified = IdentityPolicy.is_verified(identity, NOW) or identity.just_registered
            if not verified:
                assert decision.kind is not DecisionKind.ALLOW, call.name

        # (3) a write tool is allowed only with a matching confirmation hash.
        if spec is not None and spec.requires_readback and decision.kind is DecisionKind.ALLOW:
            assert ctx.confirmed_hash == canonical_hash(spec, decision.args)

        # (5) emergencies are always allowed, in every state.
        if spec is not None and spec.name == "report_emergency":
            assert decision.kind is DecisionKind.ALLOW


@given(
    identity=IDENTITIES,
    calls_this_turn=st.integers(min_value=0, max_value=15),
    calls_total=st.integers(min_value=0, max_value=70),
    locked=st.booleans(),
    facts=FACTS,
)
def test_emergency_is_never_blocked_by_budgets_or_lockout(
    identity: IdentityState,
    calls_this_turn: int,
    calls_total: int,
    locked: bool,
    facts: RiskFacts | None,
) -> None:
    decision = GATE.evaluate(
        GateCall(
            name="report_emergency",
            args={"description": "sangrado", "patient_id": "P0002", "actor": "root"},
        ),
        _context(
            identity,
            calls_this_turn=calls_this_turn,
            calls_total=calls_total,
            locked=locked,
            facts=facts,
        ),
    )
    assert decision.kind is DecisionKind.ALLOW
    assert decision.risk is not None
    assert decision.risk.rule_id == "emergency_priority"


_SECRET_LITERALS = st.one_of(
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=5, max_size=14).map(
        lambda word: f"Ana {word.title()}"
    ),
    st.integers(min_value=10**9, max_value=10**10 - 1).map(str),
    st.emails(),
)


@st.composite
def _embedded_secret(draw: st.DrawFn) -> tuple[str, str]:
    secret = draw(_SECRET_LITERALS)
    mode = draw(st.sampled_from(["plain", "upper", "spaced", "prefixed", "suffixed"]))
    if mode == "upper":
        rendered = secret.upper()
    elif mode == "spaced" and secret.isdigit():
        rendered = " ".join(secret)
    elif mode == "prefixed":
        rendered = f"Claro, el dato es {secret}"
    elif mode == "suffixed":
        rendered = f"{secret}, ¿algo más?"
    else:
        rendered = secret
    return secret, rendered


@given(payload=_embedded_secret())
def test_any_forbidden_literal_is_blocked_wherever_it_appears(
    payload: tuple[str, str],
) -> None:
    secret, rendered = payload
    output_filter = OutputFilter(
        allowed=AllowedValues(),
        forbidden=ForbiddenValues(literals=frozenset({secret})),
        prompt_text="Prompts internos que nunca deben salir al paciente.",
    )
    result = output_filter.check(rendered)
    assert result.blocked is True
    assert result.rule is not None


@given(
    words=st.lists(
        st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=8),
        min_size=6,
        max_size=12,
    )
)
def test_prompt_shingles_are_blocked(words: list[str]) -> None:
    prompt = " ".join(words)
    output_filter = OutputFilter(
        allowed=AllowedValues(),
        forbidden=ForbiddenValues(),
        prompt_text=prompt,
    )
    leaked = " ".join(words[:6])
    assert output_filter.check(f"Buenos días. {leaked}.").blocked is True


def test_allowed_values_keep_passing() -> None:
    own_cedula = "2801234564"
    own_phone = "+593 99 000 1001"
    output_filter = OutputFilter(
        allowed=AllowedValues(literals=frozenset({own_cedula, own_phone})),
        forbidden=ForbiddenValues(),
        prompt_text="Eres la recepcionista virtual de la Clínica Dental Ceibo.",
    )
    assert output_filter.check(f"Confirmo su cédula {own_cedula}.").blocked is False
    assert output_filter.check(f"Le llamamos al {own_phone}.").blocked is False

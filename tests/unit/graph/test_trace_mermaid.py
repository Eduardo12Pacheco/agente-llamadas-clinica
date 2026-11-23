"""Trace recorder and Mermaid rendering (T8, S38)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.application.graph.builder import NODE_NAMES, build_graph
from clinic_voice_agent.application.graph.mermaid import render_mermaid
from clinic_voice_agent.application.trace import TraceRecorder


def test_trace_recorder_collects_spans_and_tokens() -> None:
    recorder = TraceRecorder("CALL-1", model="fake")
    with recorder.span("ingest", node="ingest"):
        recorder.add_tokens(input_tokens=3, output_tokens=5)
    snapshot = recorder.snapshot()
    assert snapshot["call_id"] == "CALL-1"
    assert snapshot["tokens_in"] == 3
    assert snapshot["tokens_out"] == 5
    assert len(snapshot["spans"]) == 1
    span = snapshot["spans"][0]
    assert span["name"] == "ingest"
    assert span["ok"] is True
    assert span["data"] == {"node": "ingest"}
    assert span["end_ms"] >= span["start_ms"]


def test_trace_span_marks_failures_and_reraises() -> None:
    recorder = TraceRecorder("CALL-1", model="fake")
    with pytest.raises(RuntimeError), recorder.span("agent"):
        raise RuntimeError("boom")
    snapshot = recorder.snapshot()
    assert snapshot["spans"][0]["ok"] is False


def test_render_mermaid_contains_every_node_and_the_gate() -> None:
    graph = build_graph(None, None)
    mermaid = render_mermaid(graph)
    assert mermaid.startswith("```mermaid")
    assert mermaid.rstrip().endswith("```")
    for name in NODE_NAMES:
        assert name in mermaid
    assert "policy_gate" in mermaid
    assert "execute_tools" in mermaid


def test_only_the_gate_confirmation_and_approval_reach_execute_tools() -> None:
    graph = build_graph(None, None)
    sources = {edge.source for edge in graph.get_graph().edges if edge.target == "execute_tools"}
    assert sources
    assert sources <= {"policy_gate", "confirmation", "approval"}
    assert "policy_gate" in sources

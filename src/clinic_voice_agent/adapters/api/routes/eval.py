"""Evaluation summaries and on-demand runs (T14; full metrics arrive in T21)."""

from __future__ import annotations

import asyncio
import json
import uuid
from importlib.resources import files
from pathlib import Path

from fastapi import APIRouter, HTTPException, status

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import (
    EvalResultOut,
    EvalRunAccepted,
    EvalRunOut,
    EvalRunRequest,
    EvalScenarioOut,
)
from clinic_voice_agent.application.eval.scenario import load_scenarios
from clinic_voice_agent.domain.models import EvalRunRecord

router = APIRouter(prefix="/eval", tags=["eval"])


def _scenario_dir() -> Path:
    return Path(str(files("clinic_voice_agent") / "resources" / "evals" / "scenarios"))


def _results(record: EvalRunRecord) -> list[EvalResultOut]:
    if not record.report_path:
        return []
    path = Path(record.report_path)
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = (raw.get("scenarios") or raw.get("results")) if isinstance(raw, dict) else None
    if not isinstance(rows, list):
        return []
    return [
        EvalResultOut(
            id=str(row.get("id", "")),
            title=str(row.get("title", "")),
            passed=bool(row.get("passed")),
            failures=[str(item) for item in row.get("failures", [])],
            replies=[str(item) for item in row.get("replies", [])],
            tools_called=[str(item) for item in row.get("tools_called", [])],
            identity_status=row.get("identity_status"),
        )
        for row in rows
        if isinstance(row, dict)
    ]


def _run_out(record: EvalRunRecord) -> EvalRunOut:
    return EvalRunOut(
        id=record.id,
        kind=record.kind,
        started_at=record.started_at,
        model=record.model,
        summary=dict(record.summary),
        report_path=record.report_path,
        results=_results(record),
    )


@router.get("/latest", response_model=EvalRunOut | None)
async def latest_eval(state: StateDep, context: AuthDep) -> EvalRunOut | None:
    """Return the newest evaluation run, if any."""
    del context
    record = state.services.eval_runs.latest()
    return None if record is None else _run_out(record)


@router.get("/history", response_model=list[EvalRunOut])
async def eval_history(state: StateDep, context: AuthDep) -> list[EvalRunOut]:
    """Return the recent evaluation runs."""
    del context
    return [_run_out(record) for record in state.services.eval_runs.list()]


@router.get("/scenarios", response_model=list[EvalScenarioOut])
async def eval_scenarios(context: AuthDep) -> list[EvalScenarioOut]:
    """List the bundled scenario files shown in the Evaluación screen."""
    del context
    scenarios = load_scenarios(_scenario_dir())
    return [
        EvalScenarioOut(
            id=scenario.id,
            title=scenario.title,
            tags=list(scenario.tags),
            adversarial=scenario.adversarial,
        )
        for scenario in scenarios
    ]


@router.post("/run", response_model=EvalRunAccepted, status_code=status.HTTP_202_ACCEPTED)
async def run_eval(
    payload: EvalRunRequest, context: WriteAuthDep, state: StateDep
) -> EvalRunAccepted:
    """Start an evaluation in the background and return its run id."""
    del context
    if payload.kind == "audio" and not _audio_available():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="the audio fixtures or speech models are not available",
        )
    model = state.chat_model
    if payload.model == "ollama" and model is not None:
        health = await model.healthcheck()
        if not health.ok:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"model offline: {health.detail}",
            )
    run_id = uuid.uuid4().hex
    state.events.emit(
        "eval.progress",
        None,
        {"run_id": run_id, "kind": payload.kind, "progress": 0, "state": "running"},
    )
    task = asyncio.create_task(_execute_eval(state, run_id, payload.model, payload.kind))
    state.background.add(task)
    task.add_done_callback(state.background.discard)
    return EvalRunAccepted(run_id=run_id)


def _audio_available() -> bool:
    from clinic_voice_agent.adapters.cli.eval import audio_fixture_available  # noqa: PLC0415

    return audio_fixture_available()


async def _execute_eval(state: StateDep, run_id: str, model_name: str, kind: str = "text") -> None:
    from clinic_voice_agent.adapters.cli.eval import eval_command  # noqa: PLC0415

    out = Path(state.settings.data_dir) / "evals"
    report_name = "audio-report.json" if kind == "audio" else "eval-report.json"
    try:
        code = await asyncio.to_thread(
            eval_command,
            model=model_name,
            out=out,
            audio=kind == "audio",
            name="audio-base" if kind == "audio" else None,
            settings=state.settings,
        )
    except Exception as error:
        state.events.emit(
            "eval.progress", None, {"run_id": run_id, "state": "failed", "detail": str(error)}
        )
        return
    report_path = out / ("audio-base.json" if kind == "audio" else report_name)
    summary: dict[str, object] = {}
    if report_path.is_file():
        raw = json.loads(report_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            summary = dict(raw.get("metrics") or raw.get("summary") or {"raw": code})
    state.services.eval_runs.add(
        EvalRunRecord(
            id=0,
            kind=kind,
            started_at=state.clock.now(),
            model=model_name,
            summary=summary,
            report_path=str(report_path),
        )
    )
    state.events.emit(
        "eval.progress",
        None,
        {"run_id": run_id, "progress": 100, "state": "done", "summary": summary},
    )


__all__ = ["router"]

"""Absolute playback deadlines and lead (S24, D11)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.audio.pacing import PacedSchedule


def test_schedule_computes_absolute_deadlines_with_lead() -> None:
    schedule = PacedSchedule(frame_ms=20, lead_frames=5)
    assert schedule.frame_s == pytest.approx(0.02)
    assert schedule.deadline(0, t0=100.0) == pytest.approx(99.9)
    assert schedule.deadline(1, t0=100.0) == pytest.approx(99.92)
    assert schedule.deadline(50, t0=100.0) == pytest.approx(100.9)


def test_schedule_advances_from_its_own_origin() -> None:
    schedule = PacedSchedule()
    schedule.start(10.0)
    assert schedule.next_index == 0
    assert schedule.advance() == pytest.approx(9.9)
    assert schedule.next_index == 1
    assert schedule.advance() == pytest.approx(9.92)
    assert schedule.next_deadline() == pytest.approx(9.94)


def test_schedule_reset_requires_a_new_start() -> None:
    schedule = PacedSchedule()
    schedule.start(1.0)
    schedule.advance()
    schedule.reset()
    assert schedule.next_index == 0
    with pytest.raises(RuntimeError, match="start"):
        schedule.advance()


def test_schedule_validates_parameters() -> None:
    with pytest.raises(ValueError, match="frame_ms"):
        PacedSchedule(frame_ms=0)
    with pytest.raises(ValueError, match="lead_frames"):
        PacedSchedule(lead_frames=-1)


def test_zero_lead_schedules_back_to_back() -> None:
    schedule = PacedSchedule(frame_ms=20, lead_frames=0)
    schedule.start(0.0)
    assert [schedule.advance() for _ in range(3)] == pytest.approx([0.0, 0.02, 0.04])


def test_schedule_rejects_negative_indices_and_unstarted_use() -> None:
    schedule = PacedSchedule()
    with pytest.raises(RuntimeError, match="start"):
        schedule.deadline(0)
    with pytest.raises(ValueError, match="index"):
        schedule.deadline(-1, t0=0.0)

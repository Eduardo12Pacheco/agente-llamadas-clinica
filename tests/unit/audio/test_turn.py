"""TurnDetector state machine over speech probabilities (S23, D11)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from clinic_voice_agent.domain.audio.turn import (
    BargeIn,
    SpeechDiscarded,
    SpeechStarted,
    TurnConfig,
    TurnDetector,
    Utterance,
)

WINDOW = b"\x01\x00" * 320  # one 20 ms PCM16 window at 16 kHz


def make_config(**overrides: int | float | bool) -> TurnConfig:
    values: dict[str, int | float | bool] = {}
    values.update(overrides)
    return TurnConfig(**values)  # type: ignore[arg-type]


def make_detector(**overrides: int | float | bool) -> TurnDetector:
    return TurnDetector(make_config(**overrides))


def push(
    detector: TurnDetector,
    probabilities: list[float],
    *,
    agent_speaking: bool = False,
    digits_mode: bool = False,
) -> list[object]:
    events: list[object] = []
    for probability in probabilities:
        events.extend(
            detector.push(
                probability, WINDOW, agent_speaking=agent_speaking, digits_mode=digits_mode
            )
        )
    return events


def test_config_from_settings_uses_ceil_windows() -> None:
    settings = SimpleNamespace(
        vad_threshold=0.55,
        vad_neg_threshold=0.3,
        min_speech_ms=192,
        pre_roll_ms=320,
        end_silence_ms=700,
        end_silence_digits_ms=1500,
        max_utterance_ms=20000,
        barge_in=True,
        barge_in_threshold=0.7,
        barge_in_min_ms=288,
    )
    config = TurnConfig.from_settings(settings)
    assert config.window_ms == 32
    assert config.vad_threshold == 0.55
    assert config.vad_neg_threshold == 0.3
    assert config.min_speech_windows == 6
    assert config.pre_roll_windows == 10
    assert config.end_silence_windows == 22
    assert config.digits_end_silence_windows == 47
    assert config.max_utterance_windows == 625
    assert config.barge_threshold == 0.7
    assert config.barge_min_windows == 9


def test_config_from_settings_rounds_non_multiples_up() -> None:
    settings = SimpleNamespace(
        vad_threshold=0.5,
        vad_neg_threshold=0.35,
        min_speech_ms=193,
        pre_roll_ms=1,
        end_silence_ms=701,
        end_silence_digits_ms=1401,
        max_utterance_ms=19999,
        barge_in=False,
        barge_in_threshold=0.7,
        barge_in_min_ms=289,
    )
    config = TurnConfig.from_settings(settings)
    assert config.min_speech_windows == 7
    assert config.pre_roll_windows == 1
    assert config.end_silence_windows == 22
    assert config.digits_end_silence_windows == 44
    assert config.max_utterance_windows == 625
    assert config.barge_min_windows == 10
    assert config.barge_in is False


def test_config_rejects_inconsistent_thresholds() -> None:
    with pytest.raises(ValueError, match="vad_neg_threshold"):
        TurnConfig(vad_threshold=0.4, vad_neg_threshold=0.6)
    with pytest.raises(ValueError, match="positive"):
        TurnConfig(min_speech_windows=0)
    with pytest.raises(ValueError, match="barge_threshold"):
        TurnConfig(barge_threshold=0.4, vad_threshold=0.5)


def test_short_blip_is_discarded() -> None:
    detector = make_detector()
    events = push(detector, [0.9, 0.9, 0.1])
    assert events == [SpeechDiscarded(speech_ms=64)]
    assert not detector.active


def test_exactly_six_speech_windows_open_a_turn() -> None:
    detector = make_detector()
    assert push(detector, [0.9] * 5) == []
    assert not detector.active
    events = push(detector, [0.9])
    assert events == [SpeechStarted(speech_ms=192)]
    assert detector.active


def test_turn_ends_after_22_silence_windows() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    events = push(detector, [0.1] * 21)
    assert events == []
    assert detector.active
    events = push(detector, [0.1])
    assert len(events) == 1
    utterance = events[0]
    assert isinstance(utterance, Utterance)
    assert utterance.speech_ms == 192
    assert utterance.trailing_silence_ms == 192
    assert len(utterance.pcm) == 12 * 640
    assert not detector.active


def test_digit_mode_waits_for_47_silence_windows() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    assert push(detector, [0.1] * 46, digits_mode=True) == []
    events = push(detector, [0.1], digits_mode=True)
    assert len(events) == 1
    assert isinstance(events[0], Utterance)
    assert events[0].trailing_silence_ms == 192


def test_pre_roll_is_included_in_the_utterance() -> None:
    detector = make_detector()
    push(detector, [0.1] * 10)
    push(detector, [0.9] * 6)
    events = push(detector, [0.1] * 22)
    utterance = events[-1]
    assert isinstance(utterance, Utterance)
    assert len(utterance.pcm) == (10 + 6 + 6) * 640


def test_forced_end_at_625_windows() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    assert push(detector, [0.9] * 618) == []
    events = push(detector, [0.9])
    assert len(events) == 1
    utterance = events[0]
    assert isinstance(utterance, Utterance)
    assert utterance.speech_ms == 625 * 32
    assert utterance.trailing_silence_ms == 0


def test_between_threshold_values_keep_the_speech_state() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    push(detector, [0.4] * 10)
    assert push(detector, [0.1] * 21) == []
    events = push(detector, [0.1])
    assert len(events) == 1
    utterance = events[0]
    assert isinstance(utterance, Utterance)
    assert utterance.speech_ms == 16 * 32


def test_between_threshold_values_do_not_reset_silence() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    push(detector, [0.1] * 21)
    assert push(detector, [0.4]) == []
    assert push(detector, [0.1]) != []


def test_barge_in_fires_exactly_on_the_ninth_window() -> None:
    detector = make_detector()
    assert push(detector, [0.9] * 8, agent_speaking=True) == []
    assert not detector.active
    events = push(detector, [0.9], agent_speaking=True)
    assert events == [BargeIn(speech_ms=288)]
    assert detector.active


def test_low_probability_while_agent_speaks_is_ignored() -> None:
    detector = make_detector()
    assert push(detector, [0.6] * 40, agent_speaking=True) == []
    assert not detector.active


def test_barge_in_can_be_disabled() -> None:
    detector = make_detector(barge_in=False)
    assert push(detector, [0.99] * 30, agent_speaking=True) == []
    assert not detector.active


def test_two_utterances_back_to_back() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    first = push(detector, [0.1] * 22)
    assert isinstance(first[-1], Utterance)
    events = push(detector, [0.9] * 6)
    assert events == [SpeechStarted(speech_ms=192)]
    second = push(detector, [0.1] * 22)
    assert isinstance(second[-1], Utterance)
    assert len(second[-1].pcm) == 12 * 640


def test_reset_clears_active_turn_and_state() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    detector.reset()
    assert not detector.active
    assert detector.buffer_windows == 0


def test_push_validates_probability_and_window() -> None:
    detector = make_detector()
    with pytest.raises(ValueError, match="probability"):
        detector.push(1.5, WINDOW)
    with pytest.raises(ValueError, match="window_pcm"):
        detector.push(0.9, b"")


def test_trailing_silence_is_capped_at_six_windows() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    events = push(detector, [0.1] * 22)
    utterance = events[-1]
    assert isinstance(utterance, Utterance)
    assert utterance.trailing_silence_ms == 192


def test_config_rejects_each_invalid_field() -> None:
    with pytest.raises(ValueError, match="window_ms"):
        TurnConfig(window_ms=0)
    with pytest.raises(ValueError, match="barge_threshold must be in"):
        TurnConfig(barge_threshold=1.5)
    with pytest.raises(ValueError, match="pre_roll_windows"):
        TurnConfig(pre_roll_windows=-1)
    with pytest.raises(ValueError, match="end_silence_windows"):
        TurnConfig(end_silence_windows=0)


def test_speech_resumes_after_a_short_silence_pause() -> None:
    detector = make_detector()
    push(detector, [0.9] * 6)
    push(detector, [0.1] * 10)
    push(detector, [0.9])
    assert push(detector, [0.1] * 21) == []
    events = push(detector, [0.1])
    utterance = events[-1]
    assert isinstance(utterance, Utterance)
    assert utterance.speech_ms == 7 * 32


def test_barge_utterance_shorter_than_min_speech_is_discarded() -> None:
    detector = make_detector(
        barge_min_windows=2,
        min_speech_windows=6,
        max_utterance_windows=3,
    )
    push(detector, [0.9] * 2, agent_speaking=True)
    events = push(detector, [0.9])
    assert events == [SpeechDiscarded(speech_ms=96)]

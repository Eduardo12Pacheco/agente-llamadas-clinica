"""Audio device enumeration for the microphone channel and the CLI (S4, T13)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from clinic_voice_agent.adapters.telephony.local_mic import MicUnavailable, import_sounddevice


@dataclass(frozen=True, slots=True)
class AudioDevice:
    """One PortAudio device with its channel capabilities."""

    index: int
    name: str
    input_channels: int
    output_channels: int
    default: bool = False

    @property
    def is_input(self) -> bool:
        return self.input_channels > 0

    @property
    def is_output(self) -> bool:
        return self.output_channels > 0


def list_audio_devices(sounddevice_module: Any = None) -> list[AudioDevice]:
    """Enumerate devices, raising ``MicUnavailable`` when the extra is missing."""
    module = sounddevice_module or import_sounddevice()
    try:
        raw = module.query_devices()
        default_input = int(module.default.device[0])
        default_output = int(module.default.device[1])
    except Exception as error:
        raise MicUnavailable(f"cannot enumerate audio devices: {error}") from error
    devices: list[AudioDevice] = []
    for index, item in enumerate(raw):
        devices.append(
            AudioDevice(
                index=index,
                name=str(item.get("name", f"device {index}")),
                input_channels=int(item.get("max_input_channels", 0) or 0),
                output_channels=int(item.get("max_output_channels", 0) or 0),
                default=index in {default_input, default_output},
            )
        )
    return devices


__all__ = ["AudioDevice", "list_audio_devices"]

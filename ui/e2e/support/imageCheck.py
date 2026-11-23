#!/usr/bin/env python3
"""Validate the committed UI screenshots without third-party libraries (T20)."""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

EXPECTED_WIDTH = 2880
EXPECTED_HEIGHT = 1800
MIN_BYTES = 30_000
MIN_COLORS = 50
PNG_DEPTH_8 = 8
COLOR_TYPE_RGB = 2
COLOR_TYPE_RGBA = 6
FILTER_NONE = 0
FILTER_SUB = 1
FILTER_UP = 2
FILTER_AVERAGE = 3
FILTER_PAETH = 4
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SCREENS = (
    "llamadas",
    "simulador",
    "aprobaciones",
    "agenda",
    "auditoria",
    "trazas",
    "evaluacion",
    "ajustes",
)
THEMES = ("light", "dark")


def _paeth(left: int, above: int, upper_left: int) -> int:
    estimate = left + above - upper_left
    distance_left = abs(estimate - left)
    distance_above = abs(estimate - above)
    distance_upper_left = abs(estimate - upper_left)
    if distance_left <= distance_above and distance_left <= distance_upper_left:
        return left
    if distance_above <= distance_upper_left:
        return above
    return upper_left


def _read_chunks(raw: bytes) -> tuple[tuple[int, int, int], bytearray]:
    if raw[:8] != PNG_SIGNATURE:
        raise ValueError("not a PNG file")
    offset = 8
    header: tuple[int, int, int] | None = None
    idat = bytearray()
    while offset < len(raw):
        length = struct.unpack(">I", raw[offset : offset + 4])[0]
        kind = raw[offset + 4 : offset + 8]
        payload = raw[offset + 8 : offset + 8 + length]
        offset += 12 + length
        if kind == b"IHDR":
            width, height, depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", payload)
            if (
                depth != PNG_DEPTH_8
                or color_type not in (COLOR_TYPE_RGB, COLOR_TYPE_RGBA)
                or interlace != 0
            ):
                raise ValueError(
                    f"unsupported PNG format depth={depth} color={color_type} interlace={interlace}"
                )
            header = (width, height, color_type)
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            break
    if header is None:
        raise ValueError("missing IHDR")
    return header, idat


def _unfilter(data: bytes, width: int, height: int, channels: int) -> bytes:
    stride = width * channels
    if len(data) < height * (stride + 1):
        raise ValueError("truncated pixel data")
    rows: list[bytearray] = []
    previous = bytearray(stride)
    position = 0
    for _ in range(height):
        filter_type = data[position]
        position += 1
        line = bytearray(data[position : position + stride])
        position += stride
        for index in range(stride):
            left = line[index - channels] if index >= channels else 0
            above = previous[index]
            upper_left = previous[index - channels] if index >= channels else 0
            value = line[index]
            if filter_type == FILTER_SUB:
                value += left
            elif filter_type == FILTER_UP:
                value += above
            elif filter_type == FILTER_AVERAGE:
                value += (left + above) // 2
            elif filter_type == FILTER_PAETH:
                value += _paeth(left, above, upper_left)
            elif filter_type != FILTER_NONE:
                raise ValueError(f"unknown filter {filter_type}")
            line[index] = value & 0xFF
        rows.append(line)
        previous = line
    return b"".join(bytes(row) for row in rows)


def decode_png(path: Path) -> tuple[int, int, int, bytes]:
    """Return width, height, channels and unfiltered RGB(A) pixel bytes."""
    header, idat = _read_chunks(path.read_bytes())
    width, height, color_type = header
    channels = 4 if color_type == COLOR_TYPE_RGBA else 3
    return width, height, channels, _unfilter(zlib.decompress(bytes(idat)), width, height, channels)


def _distinct_colours(pixels: bytes, width: int, height: int, channels: int) -> int:
    colors: set[tuple[int, int, int]] = set()
    step = max(1, (width * height) // 20_000)
    for pixel in range(0, width * height, step):
        base = pixel * channels
        colors.add((pixels[base], pixels[base + 1], pixels[base + 2]))
    return len(colors)


def main(argv: list[str]) -> int:
    directory = Path(argv[1]) if len(argv) > 1 else Path("docs/assets/screenshots")
    failures: list[str] = []
    expected = {f"{screen}-{theme}.png" for screen in SCREENS for theme in THEMES}
    present = {path.name for path in directory.glob("*.png")} if directory.is_dir() else set()
    missing = sorted(expected - present)
    if missing:
        failures.append(f"missing screenshots: {', '.join(missing)}")
    found = len(present & expected)
    if found != len(expected):
        failures.append(f"expected {len(expected)} screenshots, found {found}")

    for name in sorted(expected & present):
        path = directory / name
        try:
            width, height, channels, pixels = decode_png(path)
            size = path.stat().st_size
            colours = _distinct_colours(pixels, width, height, channels)
            if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
                failures.append(f"{name}: {width}x{height} != {EXPECTED_WIDTH}x{EXPECTED_HEIGHT}")
            if size <= MIN_BYTES:
                failures.append(f"{name}: {size} bytes <= {MIN_BYTES}")
            if colours <= MIN_COLORS:
                failures.append(f"{name}: only {colours} distinct colours")
            print(f"{name}: {width}x{height}, {size} bytes, {colours} colours")
        except (OSError, ValueError, zlib.error) as error:
            failures.append(f"{name}: {error}")

    if failures:
        for failure in failures:
            print(f"FAIL {failure}", file=sys.stderr)
        return 1
    print(f"screenshots OK ({len(expected)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

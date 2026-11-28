#!/usr/bin/env bash
# Convert the newest Playwright video of the booking demo into docs/assets/demo.gif (T20).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RESULTS="${ROOT}/ui/test-results"
OUT="${ROOT}/docs/assets/demo.gif"
LIMIT=6291456

VIDEO="$(find "${RESULTS}" -type f -name 'video.webm' -printf '%T@ %p\n' 2>/dev/null \
  | sort -n | tail -1 | cut -d' ' -f2- || true)"
if [[ -z "${VIDEO}" ]]; then
  echo "capture_media: no Playwright video found under ${RESULTS}" >&2
  exit 1
fi

mkdir -p "$(dirname "${OUT}")"
render() {
  local fps="$1" width="$2"
  ffmpeg -hide_banner -loglevel error -y -i "${VIDEO}" -t 29.9 \
    -vf "fps=${fps},scale=${width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse" \
    -loop 0 "${OUT}"
}

render 12 960
if [[ "$(stat -c %s "${OUT}")" -gt "${LIMIT}" ]]; then
  render 10 800
fi
if [[ "$(stat -c %s "${OUT}")" -gt "${LIMIT}" ]]; then
  render 8 720
fi
if [[ "$(stat -c %s "${OUT}")" -gt "${LIMIT}" ]]; then
  render 8 640
fi
if [[ "$(stat -c %s "${OUT}")" -gt "${LIMIT}" ]]; then
  echo "capture_media: ${OUT} still exceeds ${LIMIT} bytes" >&2
  exit 1
fi
echo "capture_media: $(stat -c %s "${OUT}") bytes -> ${OUT}"

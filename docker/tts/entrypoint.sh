#!/bin/sh
# Download and verify the pinned Piper voice, then run the HTTP server.
set -eu

: "${VOICE:?VOICE is required}"
: "${VOICE_BASE_URL:?VOICE_BASE_URL is required}"

mkdir -p /voices
cd /voices

download_verified() {
    url="$1"
    name="$2"
    sha256="$3"
    if [ -f "$name" ] && echo "$sha256  $name" | sha256sum -c - >/dev/null 2>&1; then
        return 0
    fi
    curl -fsSL --retry 3 -o "$name.part" "$url"
    echo "$sha256  $name.part" | sha256sum -c -
    mv "$name.part" "$name"
}

download_verified "${VOICE_BASE_URL}${VOICE_ONNX}" "$VOICE_ONNX" "$VOICE_ONNX_SHA256"
download_verified "${VOICE_BASE_URL}${VOICE_JSON}" "$VOICE_JSON" "$VOICE_JSON_SHA256"
download_verified "${VOICE_BASE_URL}${VOICE_CARD}" "$VOICE_CARD" "$VOICE_CARD_SHA256"

exec python -m piper.http_server -m "$VOICE" --data-dir /voices --host 0.0.0.0 --port 5000

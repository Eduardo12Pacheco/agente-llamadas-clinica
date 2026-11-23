# Piper TTS sidecar (GPL-3.0-or-later engine kept outside the app image).
# The voice pin below is repeated from resources/locks/voices.lock.json and a
# test fails if the two drift.
FROM python:3.12-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "piper-tts[http]==1.8.0"

ARG VOICE=es_ES-davefx-medium
ARG VOICE_REVISION=e9c8a39444359388adaa94255becb37a5a2b8e51
ARG VOICE_BASE_URL=https://huggingface.co/rhasspy/piper-voices/resolve/e9c8a39444359388adaa94255becb37a5a2b8e51/es/es_ES/davefx/medium/
ARG VOICE_ONNX=es_ES-davefx-medium.onnx
ARG VOICE_ONNX_SHA256=d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07
ARG VOICE_JSON=es_ES-davefx-medium.onnx.json
ARG VOICE_JSON_SHA256=7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256
ARG VOICE_CARD=MODEL_CARD
ARG VOICE_CARD_SHA256=2d55d0d84100cde9d9ed88866c2625c89d333a45507d88aa8bae40f6de94c134

ENV VOICE=${VOICE} \
    VOICE_BASE_URL=${VOICE_BASE_URL} \
    VOICE_ONNX=${VOICE_ONNX} \
    VOICE_ONNX_SHA256=${VOICE_ONNX_SHA256} \
    VOICE_JSON=${VOICE_JSON} \
    VOICE_JSON_SHA256=${VOICE_JSON_SHA256} \
    VOICE_CARD=${VOICE_CARD} \
    VOICE_CARD_SHA256=${VOICE_CARD_SHA256}

COPY entrypoint.sh /opt/piper/entrypoint.sh
RUN chmod 0755 /opt/piper/entrypoint.sh

VOLUME ["/voices"]
EXPOSE 5000

ENTRYPOINT ["/opt/piper/entrypoint.sh"]

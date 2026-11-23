# Application image: the wheel already contains the built React console (T22).
FROM python:3.12-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CLINIC_HOME=/data

# libgomp1 is required by onnxruntime/ctranslate2 at import time.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 clinic \
    && useradd --system --uid 10001 --gid clinic --home-dir /data --shell /usr/sbin/nologin clinic \
    && mkdir -p /data /dist \
    && chown -R clinic:clinic /data

COPY --chown=root:root dist/*.whl /dist/
RUN pip install --no-cache-dir /dist/*.whl && rm -rf /dist

USER clinic
WORKDIR /data
EXPOSE 22005 22040

CMD ["clinic-voice", "serve", "--host", "0.0.0.0", "--no-open"]

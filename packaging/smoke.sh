#!/usr/bin/env bash
# Smoke-test a PyInstaller onedir bundle on Linux/macOS (T22, S53).
# Usage: packaging/smoke.sh dist/clinic-voice
set -euo pipefail

BUNDLE_DIR="${1:-dist/clinic-voice}"
BIN="${BUNDLE_DIR}/clinic-voice"
if [[ ! -x "${BIN}" ]]; then
  echo "smoke: no executable at ${BIN}" >&2
  exit 2
fi

HOME_DIR="$(mktemp -d "${TMPDIR:-/tmp}/clinic-voice-smoke-XXXXXX")"
LOG_FILE="${HOME_DIR}/chat.log"
PORT="${CLINIC_SMOKE_PORT:-22005}"
SERVER_PID=""
cleanup() {
  if [[ -n "${SERVER_PID}" ]]; then
    kill "${SERVER_PID}" >/dev/null 2>&1 || true
    wait "${SERVER_PID}" >/dev/null 2>&1 || true
  fi
  rm -rf "${HOME_DIR}"
}
trap cleanup EXIT

export CLINIC_HOME="${HOME_DIR}/home"
mkdir -p "${CLINIC_HOME}"

echo "smoke: version"
"${BIN}" version

echo "smoke: doctor --offline"
"${BIN}" doctor --offline

echo "smoke: chat --demo"
"${BIN}" chat --demo > "${LOG_FILE}" 2>&1
grep -q "Listo. Su cita quedó agendada" "${LOG_FILE}"

echo "smoke: serve --demo"
"${BIN}" serve --demo --port "${PORT}" --no-open > "${HOME_DIR}/serve.log" 2>&1 &
SERVER_PID=$!
for _ in $(seq 1 120); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/v1/health" >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "${SERVER_PID}" >/dev/null 2>&1; then
    cat "${HOME_DIR}/serve.log" >&2
    echo "smoke: serve exited before becoming healthy" >&2
    exit 1
  fi
  sleep 0.5
done
curl -fsS "http://127.0.0.1:${PORT}/api/v1/health" >/dev/null
curl -fsS "http://127.0.0.1:${PORT}/" | grep -q "Ceibo Console"

echo "smoke: ok"

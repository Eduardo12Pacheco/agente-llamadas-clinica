#!/usr/bin/env bash
# Install the clinic-voice onedir bundle from a GitHub release (T22, S54).
#
#   ./install.sh [--version VERSION] [--base-url URL] [--check] [--uninstall]
#
# The default release URL points at this repository's GitHub releases. The
# environment variables CLINIC_INSTALL_DIR and CLINIC_BIN_DIR exist for
# portable installs and for the local end-to-end test.
set -euo pipefail

REPO_SLUG="Eduardo12Pacheco/agente-llamadas-clinica"
VERSION="${CLINIC_VERSION:-0.1.0}"
BASE_URL=""
CHECK_ONLY=0
UNINSTALL=0

usage() {
  cat <<'TXT'
Usage: install.sh [options]

  --version VERSION   release version to install (default: 0.1.0)
  --base-url URL      release directory base URL (overrides GitHub releases)
  --check             only verify prerequisites; install nothing
  --uninstall         remove a previous installation
  -h, --help          show this help

Environment: CLINIC_INSTALL_DIR (data dir), CLINIC_BIN_DIR (launcher dir).
TXT
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --version) VERSION="${2:?--version needs a value}"; shift 2 ;;
    --base-url) BASE_URL="${2:?--base-url needs a value}"; shift 2 ;;
    --check) CHECK_ONLY=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "install: unknown option $1" >&2; usage >&2; exit 2 ;;
  esac
done

INSTALL_DIR="${CLINIC_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/agente-llamadas-clinica}"
BIN_DIR="${CLINIC_BIN_DIR:-$HOME/.local/bin}"
LAUNCHER="${BIN_DIR}/clinic-voice"
CURRENT="${INSTALL_DIR}/current"

detect_platform() {
  local os arch
  os="$(uname -s)"
  arch="$(uname -m)"
  case "$os" in
    Linux) os="linux" ;;
    Darwin) os="macos" ;;
    *) echo "install: unsupported operating system: $os" >&2; return 2 ;;
  esac
  case "$arch" in
    x86_64|amd64) arch="x64" ;;
    arm64|aarch64) arch="arm64" ;;
    *) echo "install: unsupported architecture: $arch" >&2; return 2 ;;
  esac
  if [[ "$os" == "linux" && "$arch" != "x64" ]]; then
    echo "install: no linux-${arch} bundle is published (linux-x64 only)" >&2
    return 2
  fi
  if [[ "$os" == "macos" && "$arch" != "arm64" ]]; then
    echo "install: no macos-${arch} bundle is published (macos-arm64 only)" >&2
    return 2
  fi
  PLATFORM="${os}-${arch}"
  ASSET="clinic-voice-${VERSION}-${PLATFORM}.tar.gz"
}

sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  else
    return 1
  fi
}

check_prerequisites() {
  local ok=0
  if ! detect_platform; then ok=1; fi
  for tool in curl tar; do
    if ! command -v "$tool" >/dev/null 2>&1; then
      echo "install: missing prerequisite: $tool" >&2
      ok=1
    fi
  done
  if ! command -v sha256sum >/dev/null 2>&1 && ! command -v shasum >/dev/null 2>&1; then
    echo "install: missing prerequisite: sha256sum or shasum" >&2
    ok=1
  fi
  local parent
  parent="$(dirname "$INSTALL_DIR")"
  if ! mkdir -p "$parent" 2>/dev/null || [[ ! -w "$parent" ]]; then
    echo "install: install directory is not writable: $INSTALL_DIR" >&2
    ok=1
  fi
  if [[ "$ok" -ne 0 ]]; then
    return 1
  fi
  echo "install: prerequisites ok (platform ${PLATFORM}, asset ${ASSET})"
}

if [[ "$CHECK_ONLY" -eq 1 ]]; then
  check_prerequisites
  exit $?
fi

if [[ "$UNINSTALL" -eq 1 ]]; then
  if [[ -L "$LAUNCHER" ]] && [[ "$(readlink "$LAUNCHER")" == "$CURRENT/"* ]]; then
    rm -f "$LAUNCHER"
  fi
  rm -rf "$INSTALL_DIR"
  echo "install: clinic-voice removed from ${INSTALL_DIR}"
  exit 0
fi

check_prerequisites
if [[ -z "$BASE_URL" ]]; then
  BASE_URL="https://github.com/${REPO_SLUG}/releases/download/v${VERSION}"
fi
BASE_URL="${BASE_URL%/}"

TARGET="${INSTALL_DIR}/versions/${VERSION}"
if [[ -x "${TARGET}/clinic-voice" && -L "$CURRENT" && "$(readlink "$CURRENT")" == "$TARGET" ]]; then
  echo "install: clinic-voice ${VERSION} ya instalado en ${INSTALL_DIR}"
  exit 0
fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/clinic-voice-install-XXXXXX")"
STAGING="${WORK}/extract"
mkdir -p "$STAGING"
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT

echo "install: downloading ${ASSET}"
curl -fsSL "${BASE_URL}/${ASSET}" -o "${WORK}/${ASSET}"
curl -fsSL "${BASE_URL}/SHA256SUMS" -o "${WORK}/SHA256SUMS"

EXPECTED="$(awk -v file="$ASSET" '$2 == file {print $1}' "${WORK}/SHA256SUMS" | head -n 1)"
if [[ -z "$EXPECTED" ]]; then
  echo "install: SHA256SUMS does not list ${ASSET}" >&2
  exit 1
fi
ACTUAL="$(sha256_file "${WORK}/${ASSET}")"
if [[ "$EXPECTED" != "$ACTUAL" ]]; then
  echo "install: checksum mismatch for ${ASSET}" >&2
  echo "  expected ${EXPECTED}" >&2
  echo "  actual   ${ACTUAL}" >&2
  exit 1
fi

tar -xzf "${WORK}/${ASSET}" -C "$STAGING"
if [[ -x "${STAGING}/clinic-voice/clinic-voice" ]]; then
  PAYLOAD="${STAGING}/clinic-voice"
elif [[ -x "${STAGING}/clinic-voice" ]]; then
  PAYLOAD="$STAGING"
else
  echo "install: the archive does not contain a clinic-voice executable" >&2
  exit 1
fi

mkdir -p "${INSTALL_DIR}/versions" "$BIN_DIR"
rm -rf "$TARGET"
mv "$PAYLOAD" "$TARGET"
chmod +x "${TARGET}/clinic-voice"

ln -sfn "$TARGET" "${CURRENT}.tmp"
mv -f "${CURRENT}.tmp" "$CURRENT"
ln -sfn "${CURRENT}/clinic-voice" "$LAUNCHER"

echo "install: clinic-voice ${VERSION} installed at ${TARGET}"
echo "install: launcher ${LAUNCHER}"
case ":${PATH}:" in
  *":${BIN_DIR}:"*) ;;
  *) echo "install: add ${BIN_DIR} to PATH to run clinic-voice from any directory" ;;
esac

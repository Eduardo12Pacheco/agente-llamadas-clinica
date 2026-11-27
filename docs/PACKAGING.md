# Empaquetado y distribución

Este documento describe cómo se construye y se instala `clinic-voice` en las cinco formas del
contrato de distribución: SDK, CLI, API + SPA, paquetes de sistema y contenedores. Todo el
contenido es local: no se requiere ninguna cuenta ni clave obligatoria. Si algo falla, consulte
[`TROUBLESHOOTING.md`](TROUBLESHOOTING.md).

## 1. Desde el código fuente (la ruta que siempre funciona)

Requisitos: Python 3.12, `uv`, Node 24 y `pnpm` 12.21.0 (nunca `corepack`).

```bash
git clone https://github.com/Eduardo12Pacheco/agente-llamadas-clinica.git
cd agente-llamadas-clinica
uv sync --locked
pnpm --dir ui install --frozen-lockfile && pnpm --dir ui build
uv run clinic-voice serve --demo
```

`serve --demo` es una repetición guiada con STT, LLM y TTS falsos y deterministas, pensada para
que la consola y el simulador funcionen sin descargar modelos. Una conversación real necesita
Ollama, `clinic-voice tts install`, `clinic-voice seed --demo-users` y un `serve` sin `--demo`;
las contraseñas de demostración se leen del archivo que imprime `serve --demo`.

## 2. Wheel y `uv tool`

```bash
pnpm --dir ui build
uv build
uv tool install --force dist/agente_llamadas_clinica-0.1.0-py3-none-any.whl
clinic-voice version
```

El wheel contiene la SPA compilada (`clinic_voice_agent/web/static/index.html`), la base de
conocimiento, las migraciones de Alembic y el modelo Silero VAD. No contiene Piper, Asterisk ni
las voces: esos componentes se descargan o se ejecutan aparte.

## 3. Instaladores de release

`install.sh` (Linux/macOS) e `install.ps1` (Windows) detectan sistema y arquitectura, descargan
el bundle `onedir` y `SHA256SUMS` desde la release, verifican el SHA-256, extraen en un directorio
versionado, cambian el enlace `current` de forma atómica y crean el lanzador.

```bash
./install.sh --check
./install.sh --version 0.1.0
./install.sh --uninstall
```

```powershell
.\install.ps1 -Check
.\install.ps1 -Version 0.1.0
.\install.ps1 -Uninstall
```

Variables útiles para instalaciones portables: `CLINIC_INSTALL_DIR` (datos y versiones) y
`CLINIC_BIN_DIR` (lanzador). `--check` / `-Check` solo comprueba requisitos y no descarga nada.
Un checksum incorrecto aborta sin dejar una instalación parcial. Si la release aún no existe, los
instaladores devuelven un error claro; la ruta desde el código fuente sigue disponible.

## 4. Bundle PyInstaller

`packaging/clinic_voice.spec` produce un árbol `dist/clinic-voice/` en modo `onedir` con la SPA y
los recursos. En Linux:

```bash
pnpm --dir ui build
uv run pyinstaller packaging/clinic_voice.spec --noconfirm
packaging/smoke.sh dist/clinic-voice
du -sh dist/clinic-voice
```

Los smoke tests ejecutan `version`, `doctor --offline`, `chat --demo` y `serve --demo` con
`/api/v1/health` y la portada de la consola. En Windows el equivalente es
`packaging/smoke.ps1`. El bundle no incluye componentes GPL; `tests/packaging/test_bundle_contents.py`
falla si aparece Piper, phonemizer, espeak-ng o una licencia GPL en los metadatos.

Los nombres de los assets son:

- `clinic-voice-<version>-linux-x64.tar.gz`
- `clinic-voice-<version>-windows-x64.zip`
- `clinic-voice-<version>-macos-arm64.tar.gz`
- `agente-llamadas-clinica-<version>-compose.zip`

El bundle de macOS no está firmado; si Gatekeeper lo bloquea, ejecute
`xattr -dr com.apple.quarantine <ruta>`.

## 5. Docker Compose

El paquete de Compose usa el proyecto `agente-llamadas-clinica` y solo los puertos 22000–22099.
Copie `.env.example` a `.env`, defina `CLINIC_ADMIN_PASSWORD` y, si usa SIP, ejecute
`clinic-voice sip config --write-env`.

```bash
docker compose --profile app --profile ollama --profile sip up -d --build
docker compose exec ollama ollama pull qwen2.5:7b-instruct
docker compose exec ollama ollama pull bge-m3
```

Servicios:

- `app`: API + consola en `http://127.0.0.1:22005`; siembra datos y usuarios demo y arranca un
  `serve` normal. Solo publica 22005 en el host; Asterisk lo alcanza como `app:22040` dentro de la
  red de Compose.
- `tts`: Piper aislado en `http://127.0.0.1:22030` (contenedor GPL separado, nunca enlazado).
- `ollama`: opcional, `http://127.0.0.1:22010`; el bloque GPU está comentado.
- `asterisk`: opcional, SIP 22060 y RTP 22070–22099, AMI en `127.0.0.1:22050`.

El test `tests/docker/test_compose.py` (marcador `docker`, requiere
`CLINIC_RUN_DOCKER_TESTS=1`) usa un override de prueba con `serve --demo`, espera
`/api/v1/health`, comprueba la portada y ejecuta `down -v`. El job `docker` del CI valida
`docker compose --profile app --profile ollama --profile sip config -q`.

## 6. Release

`.github/workflows/release.yml` se dispara con un tag `v*` o manualmente con `workflow_dispatch`
(`tag`, `dry_run`). Construye wheel + sdist, los tres bundles con smoke test, el zip de Compose
con el wheel dentro, `SHA256SUMS`, el changelog de git-cliff y adjunta `install.sh` /
`install.ps1` a la release con `GITHUB_TOKEN`. Un `dry_run` sube los artefactos pero no publica.

Nunca se publica una release si los bundles o los instaladores fallan en su sistema operativo.
En este repositorio privado, GitHub Actions puede estar bloqueado por facturación; en ese caso se
verifica todo localmente y la release queda pendiente, sin inventar resultados.

## 7. Estado de la entrega

La versión `0.1.0` todavía no está etiquetada: los jobs de GitHub Actions no arrancan por el
bloqueo de facturación de la cuenta, y el bundle de Windows/macOS solo puede construirse en sus
runners. Por eso `README.md` presenta primero la ruta desde el código fuente y marca las rutas de
instalador, `uv tool` desde la release y Compose como «disponible cuando exista la release
v0.1.0». Los artefactos locales verificados son el wheel, el bundle Linux y el
`docker compose config`; los tres pasan sus pruebas. Esta sección se actualizará cuando exista el
tag y los assets verificados.

## 8. Capturas y medios

La suite e2e por defecto es de solo lectura: `pnpm --dir ui e2e` ejecuta los flujos, las
comprobaciones de accesibilidad, las reglas de diseño y la regresión visual sin escribir en
`docs/assets/`. Las capturas de las ocho pantallas y el vídeo del escenario de reserva son
**opt-in**:

```bash
pnpm --dir ui capture       # regenera docs/assets/screenshots/*.png y el vídeo de Playwright
scripts/capture_media.sh    # convierte el último vídeo en docs/assets/demo.gif
```

El CI ejecuta siempre el e2e por defecto, nunca `capture`: así una ejecución normal deja el árbol
de trabajo limpio. `ui/e2e/support/imageCheck.py` verifica después el tamaño, los colores y las
dimensiones de las 16 capturas.

## 9. Limitaciones honestas

- Los bundles PyInstaller son grandes (incluyen `onnxruntime`, `ctranslate2` y `faster-whisper`).
- No se distribuyen ruedas CUDA: el GPU es opcional y las bibliotecas de CUDA/cuDNN las instala
  el usuario.
- macOS arm64 se compila sin firma ni notarización.
- Piper (GPL-3.0-or-later) y Asterisk (GPL-2.0) solo se ejecutan como procesos o contenedores
  separados; el paquete Python y los bundles no los contienen.
- La descarga de modelos y voces verifica SHA-256 y nunca se hace de forma implícita.

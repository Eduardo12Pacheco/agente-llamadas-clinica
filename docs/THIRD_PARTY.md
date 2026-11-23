# Third-party notices

Este documento registra las dependencias, modelos, voces y datos de terceros que utiliza el
proyecto, con su versión, licencia y, cuando corresponde, su SHA-256. Todas las dependencias de
ejecución son compatibles con la licencia MIT del código.

La lista se completa a medida que cada tarea incorpora componentes; ningún componente GPL se
enlaza dentro del paquete Python (Piper y Asterisk se ejecutan como procesos o contenedores
separados).

| Nombre | Versión | URL | Licencia | SHA-256 |
|---|---|---|---|---|
| Python | 3.12 | https://www.python.org/ | PSF-2.0 | |
| Typer | 0.29.2 | https://pypi.org/project/typer/ | MIT | |
| Rich | 15.0.0 | https://pypi.org/project/rich/ | MIT | |
| pydantic | 2.14.4 | https://pypi.org/project/pydantic/ | MIT | |
| pydantic-settings | 2.16.3 | https://pypi.org/project/pydantic-settings/ | MIT | |
| platformdirs | 4.14.8 | https://pypi.org/project/platformdirs/ | MIT | |
| structlog | 26.1.0 | https://pypi.org/project/structlog/ | Apache-2.0 OR MIT | |
| PyYAML | 6.0.4 | https://pypi.org/project/PyYAML/ | MIT | |
| tzdata | 2026.6 | https://pypi.org/project/tzdata/ | Apache-2.0 | |
| SQLAlchemy | 2.0.58 | https://pypi.org/project/SQLAlchemy/ | MIT | |
| Alembic | 1.20.1 | https://pypi.org/project/alembic/ | MIT | |
| argon2-cffi | 25.1.0 | https://pypi.org/project/argon2-cffi/ | MIT | |
| Mako | 1.4.3 | https://pypi.org/project/Mako/ | MIT | |
| MarkupSafe | 3.0.4 | https://pypi.org/project/MarkupSafe/ | BSD-3-Clause | |
| greenlet | 3.5.6 | https://pypi.org/project/greenlet/ | MIT | |
| cffi | 2.1.1 | https://pypi.org/project/cffi/ | MIT | |
| pycparser | 3.12 | https://pypi.org/project/pycparser/ | BSD-3-Clause | |
| argon2-cffi-bindings | 26.2.0 | https://pypi.org/project/argon2-cffi-bindings/ | MIT | |
| LangChain Core | 1.8.4 | https://pypi.org/project/langchain-core/ | MIT | |
| langchain-ollama | 1.1.0 | https://pypi.org/project/langchain-ollama/ | MIT | |
| LangGraph | 1.2.24 | https://pypi.org/project/langgraph/ | MIT | |
| langgraph-checkpoint-sqlite | 3.1.3 | https://pypi.org/project/langgraph-checkpoint-sqlite/ | MIT | |
| aiosqlite | 0.22.1 | https://pypi.org/project/aiosqlite/ | MIT | |
| HTTPX | 0.28.1 | https://pypi.org/project/httpx/ | BSD-3-Clause | |
| FastAPI | 0.165.0 | https://pypi.org/project/fastapi/ | MIT | |
| Starlette | 1.10.0 | https://pypi.org/project/starlette/ | BSD-3-Clause | |
| Uvicorn | 0.54.0 | https://pypi.org/project/uvicorn/ | BSD-3-Clause | |
| websockets | 17.4 | https://pypi.org/project/websockets/ | BSD-3-Clause | |
| opentelemetry-api | 1.45.2 | https://pypi.org/project/opentelemetry-api/ | Apache-2.0 | |
| sqlite-vec | 0.1.9 | https://pypi.org/project/sqlite-vec/ | MIT OR Apache-2.0 | |
| NumPy | 2.5.5 | https://pypi.org/project/numpy/ | BSD-3-Clause | |
| langchain-openai (optional/dev) | 1.8.5 | https://pypi.org/project/langchain-openai/ | MIT | |
| respx (dev) | 0.23.1 | https://pypi.org/project/respx/ | BSD-3-Clause | |
| onnxruntime | 1.32.0 | https://pypi.org/project/onnxruntime/ | MIT | |
| flatbuffers | 25.12.19 | https://pypi.org/project/flatbuffers/ | Apache-2.0 | |
| protobuf | 7.36.2 | https://pypi.org/project/protobuf/ | BSD-3-Clause | |
| Silero VAD (modelo ONNX) | 6.2.3 | https://github.com/snakers4/silero-vad | MIT | `1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3` |
| faster-whisper | 1.2.1 | https://github.com/SYSTRAN/faster-whisper | MIT | |
| CTranslate2 | 4.9.1 | https://github.com/OpenNMT/CTranslate2 | MIT | |
| tokenizers | 0.23.3 | https://pypi.org/project/tokenizers/ | Apache-2.0 | |
| huggingface-hub | 2.4.0 | https://pypi.org/project/huggingface-hub/ | Apache-2.0 | |
| hf-xet | 1.8.0 | https://pypi.org/project/hf-xet/ | Apache-2.0 | |
| fsspec | 2026.9.0 | https://pypi.org/project/fsspec/ | BSD-3-Clause | |
| av | 19.0.2 | https://pypi.org/project/av/ | BSD-3-Clause; PyAV incluye FFmpeg LGPL-2.1-or-later enlazado dinámicamente | |
| Whisper `tiny/base/small/medium` (Systran) | revisiones en `stt-models.lock.json` | https://huggingface.co/Systran | MIT | ver lock |
| Whisper `large-v3-turbo-ct2` (deepdml) | revisión en `stt-models.lock.json` | https://huggingface.co/deepdml/faster-whisper-large-v3-turbo-ct2 | MIT | ver lock |
| Piper (motor, proceso separado) | piper-tts 1.8.0 | https://github.com/OHF-Voice/piper1-gpl | GPL-3.0-or-later (nunca se enlaza ni se empaqueta) | |
| Voz Piper `es_ES-davefx-medium` | e9c8a39 | https://huggingface.co/rhasspy/piper-voices | dataset CC0 (cadena davefx <- rdh) | `d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07` (onnx); `7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256` (json); `2d55d0d84100cde9d9ed88866c2625c89d333a45507d88aa8bae40f6de94c134` (MODEL_CARD) |
| Voz Piper `es_ES-sharvard-medium` | e9c8a39 | https://huggingface.co/rhasspy/piper-voices | dataset CC BY 3.0 (atribución), base hifi_tts_92 CC BY 4.0 | `234dc4cf0fdb53ccb76b9b2c4d7ef1330364762674c1b78c1b62d8608c528a54` (onnx); `c3d92a576c2fb5ac5120c9feeb6dd09e6577a564e20c75b91981ee1ceb441a90` (json); `05d80690fb21967f301e69a86c61b3c2320002f941a0d7f9423c805ae653b59f` (MODEL_CARD) |
| Asterisk (contenedor, proceso separado) | 22.8-cert5 | https://downloads.asterisk.org/pub/telephony/certified-asterisk/ | GPL-2.0 con excepción OpenSSL (nunca se enlaza ni se empaqueta) | tarball `f4aaae8028b3c20220022f4ae515ae813f62f295b790ccc038a25d81e9f96404` |
| `andrius/asterisk` (imagen inspeccionada, no usada en la build final) | 22.8-cert5_debian-trixie | https://hub.docker.com/r/andrius/asterisk | MIT (builder) | digest `sha256:3f23a6b7b86ace8c69ef8bde03587d76798a1dcc8d880424b7602353122a355f` |


## Interfaz web (runtime)

| Nombre | Versión | URL | Licencia | SHA-256 |
|---|---|---|---|---|
| react | 19.3.1 | https://www.npmjs.com/package/react | MIT | |
| react-dom | 19.3.1 | https://www.npmjs.com/package/react-dom | MIT | |
| react-router-dom | 7.18.6 | https://www.npmjs.com/package/react-router-dom | MIT | |
| @tanstack/react-query | 5.108.3 | https://www.npmjs.com/package/@tanstack/react-query | MIT | |
| recharts | 3.11.0 | https://www.npmjs.com/package/recharts | MIT | |
| lucide-react | 1.77.0 | https://www.npmjs.com/package/lucide-react | ISC | |
| cmdk | 1.1.1 | https://www.npmjs.com/package/cmdk | MIT | |
| clsx | 2.1.1 | https://www.npmjs.com/package/clsx | MIT | |
| @radix-ui/react-dialog | 1.3.1 | https://www.npmjs.com/package/@radix-ui/react-dialog | MIT | |
| @radix-ui/react-dropdown-menu | 2.2.1 | https://www.npmjs.com/package/@radix-ui/react-dropdown-menu | MIT | |
| @radix-ui/react-popover | 1.3.1 | https://www.npmjs.com/package/@radix-ui/react-popover | MIT | |
| @radix-ui/react-scroll-area | 1.4.0 | https://www.npmjs.com/package/@radix-ui/react-scroll-area | MIT | |
| @radix-ui/react-select | 2.4.1 | https://www.npmjs.com/package/@radix-ui/react-select | MIT | |
| @radix-ui/react-switch | 1.4.1 | https://www.npmjs.com/package/@radix-ui/react-switch | MIT | |
| @radix-ui/react-tabs | 1.2.1 | https://www.npmjs.com/package/@radix-ui/react-tabs | MIT | |
| @radix-ui/react-toast | 1.3.1 | https://www.npmjs.com/package/@radix-ui/react-toast | MIT | |
| @radix-ui/react-tooltip | 1.4.1 | https://www.npmjs.com/package/@radix-ui/react-tooltip | MIT | |
| @radix-ui/react-visually-hidden | 1.2.13 | https://www.npmjs.com/package/@radix-ui/react-visually-hidden | MIT | |
| @fontsource-variable/inter | 5.3.0 | https://www.npmjs.com/package/@fontsource-variable/inter | OFL-1.1 | |
| @fontsource/jetbrains-mono | 5.3.0 | https://www.npmjs.com/package/@fontsource/jetbrains-mono | OFL-1.1 | |
| Inter Variable (fuente) | 5.3.0 | https://fonts.google.com/specimen/Inter | SIL Open Font License 1.1 | |
| JetBrains Mono (fuente) | 5.3.0 | https://www.jetbrains.com/lp/mono/ | SIL Open Font License 1.1 | |

Las dos fuentes se empaquetan localmente con `@fontsource`; no hay CDN ni peticiones de fuentes
en tiempo de ejecución.

## Herramientas de compilación y empaquetado

| Nombre | Versión | URL | Licencia | SHA-256 |
|---|---|---|---|---|
| Node.js | 24 LTS | https://nodejs.org/ | MIT | |
| pnpm | 12.21.0 | https://pnpm.io/ | MIT | |
| Vite | 8.3.8 | https://www.npmjs.com/package/vite | MIT | |
| TypeScript | 6.0.3 | https://www.npmjs.com/package/typescript | Apache-2.0 | |
| Tailwind CSS | 4.3.5 | https://www.npmjs.com/package/tailwindcss | MIT | |
| PyInstaller | 6.22.3 | https://pypi.org/project/pyinstaller/ | GPL-2.0-or-later con excepción del bootloader (solo build, nunca en el bundle) | |
| pyinstaller-hooks-contrib | 2026.10 | https://pypi.org/project/pyinstaller-hooks-contrib/ | Apache-2.0 / GPL-2.0 (solo build) | |
| git-cliff | 2.12.0 | https://github.com/orhun/git-cliff | MIT OR Apache-2.0 | |
| GitHub Actions | tags fijados en `.github/workflows/` | https://github.com/features/actions | MIT | |


## Asterisk

Asterisk 22.8-cert5 se compila desde el tarball oficial dentro de
`docker/asterisk/Dockerfile` y corre en su propio contenedor; el paquete Python
nunca lo enlaza ni lo redistribuye. Se habilitan explícitamente los módulos
`app_audiosocket`, `chan_audiosocket`, `res_audiosocket` y `func_uuid`. La imagen
`andrius/asterisk` fijada en D14 se inspeccionó y no contiene los módulos de
AudioSocket (2026-11-23), por lo que la build local es la fuente de verdad.

## Silero VAD

Modelo `silero_vad.onnx` v6.2.3 (2 327 524 bytes), descargado de
`https://raw.githubusercontent.com/snakers4/silero-vad/v6.2.3/src/silero_vad/data/silero_vad.onnx`
y empaquetado en `resources/models/`. Licencia MIT:

```
MIT License

Copyright (c) 2021 Silero Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

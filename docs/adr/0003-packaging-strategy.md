# ADR 0003 — PyInstaller onedir bundles with release installers

## Context

The product must ship five ways from one repository: importable SDK, `clinic-voice` CLI, REST +
SPA, platform bundles and containers. The Python dependency tree includes native wheels
(`onnxruntime`, `ctranslate2`, `tokenizers`, `av`, `sqlite-vec`) and data files (knowledge base,
Alembic migrations, Silero VAD, built SPA). GPL engines used by the product (Piper, Asterisk) must
never be linked or redistributed inside the Python package. The host has no CI runners available
when the private repository's billing is locked, so the packaging path must be reproducible and
verifiable locally.

## Decision

Build one `onedir` PyInstaller bundle per target OS/architecture from
`packaging/clinic_voice.spec`, with explicit `collect_all`/`collect_submodules` rules for the
native and data-heavy packages, `datas` for `resources/`, migrations and `web/static`, and an
explicit `excludes` list that removes GPL engines and unused heavy packages. The release workflow
runs the bundle on its own runner (`version`, `doctor --offline`, `chat --demo`, `serve --demo`)
and then uploads `clinic-voice-<version>-<platform>` archives. `install.sh` / `install.ps1`
download the matching archive plus `SHA256SUMS`, verify the checksum, install into a versioned
user directory and atomically switch a `current` link before creating a launcher.

The wheel is built separately from a source tree whose UI has been compiled, and the compose
bundle ships that wheel inside its zip so `docker/app/Dockerfile` can install it without the
source tree. Piper and Asterisk remain separate processes/containers; a test scans the onedir
tree for GPL paths and distribution metadata.

## Consequences

- Every release artifact is smoke-tested on its own OS; the installers are tested end-to-end
  against a locally served fake release.
- Bundles are large because onnxruntime and ctranslate2 are bundled; users still download the
  speech models on first use.
- PyInstaller's bootloader exception keeps MIT distribution possible while the build tool itself
  remains GPL; it is a build-time dependency and never appears in the bundle.
- The release is not tagged when CI cannot run. Local verification is recorded instead of
  claiming a green pipeline.
- New dependencies with native data files must be added to the spec and to
  `tests/packaging/test_bundle_contents.py`, otherwise the smoke test fails.

## Alternatives considered

- **Wheels only**: rejected because non-Python users would need Python, pip and Node to run the
  console; the distribution contract requires standalone binaries for three OSes.
- **PyOxidizer / Nuitka**: rejected because PyInstaller's hooks already cover the native stack and
  the team's CI recipes are simpler and better documented for onedir.
- **`--onefile`**: rejected because it unpacks on every start (slow for a 400 MB tree), hides data
  files from tests and complicates the GPL path scan.
- **Bundling Piper**: rejected because Piper is GPL-3.0-or-later and must stay a separate process.
- **Publishing from a personal PAT**: rejected; the release uses the workflow `GITHUB_TOKEN` with
  `contents: write` only in the publishing job.

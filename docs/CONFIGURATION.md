# Configuración

Documento generado desde `src/clinic_voice_agent/config.py` con
`uv run python scripts/gen_config_doc.py`. No lo edite a mano: un test falla si
el documento y el modelo de settings no coinciden.

Todas las variables usan el prefijo `CLINIC_` y se leen del entorno del proceso;
el producto no lee archivos `.env`. La única excepción es `OPENAI_API_KEY`, que
solo se consulta cuando `CLINIC_LLM_PROVIDER=openai` y nunca se registra ni se
devuelve por la API.

| Variable | Tipo | Valor por defecto | Descripción |
|---|---|---|---|
| `CLINIC_HOME` | `Path` | `${CLINIC_HOME:-<platformdirs user data dir>/agente-llamadas-clinica}` | Data directory holding the database, models, voices and recordings. |
| `CLINIC_SYNTHETIC_DATA` | `bool` | `true` | Allow reserved-province (28) synthetic cédulas; disable in production. |
| `CLINIC_DEMO` | `bool` | `false` | Use the fixed demo clock (2026-12-01 09:00 America/Guayaquil). |
| `CLINIC_HOST` | `str` | `127.0.0.1` | Bind address of the API and UI. |
| `CLINIC_PORT` | `int` | `22005` | Bind port of the API and UI. |
| `CLINIC_LOG_LEVEL` | `str` | `INFO` | Minimum structured log level. |
| `CLINIC_LOG_FORMAT` | `auto` \| `json` \| `console` | `auto` | Log renderer: JSON when piped or forced, pretty console on a TTY. |
| `CLINIC_LLM_PROVIDER` | `ollama` \| `openai` \| `fake` | `ollama` | Chat model provider. |
| `CLINIC_LLM_MODEL` | `str` | `qwen2.5:7b-instruct` | Ollama chat model tag used by default. |
| `CLINIC_OLLAMA_URL` | `str` | `http://127.0.0.1:11434` | Base URL of the local Ollama server. |
| `CLINIC_LLM_TEMPERATURE` | `float` | `0.2` | Sampling temperature of the chat model. |
| `CLINIC_LLM_NUM_CTX` | `int` | `8192` | Context window requested from Ollama. |
| `CLINIC_LLM_TIMEOUT_S` | `float` | `60.0` | HTTP timeout for chat model requests, in seconds. |
| `CLINIC_LLM_SCRIPT` | `Path` \| null | — | YAML script consumed by the deterministic fake chat model. |
| `CLINIC_FAKE_LLM_DELAY_S` | `float` | `0.0` | Per-word delay of the fake chat model; the demo uses a small value so traces show realistic span durations. |
| `CLINIC_OPENAI_MODEL` | `str` \| null | — | OpenAI model name; required when llm_provider is openai. |
| `CLINIC_EMBED_PROVIDER` | `ollama` \| `openai` \| `fake` | `ollama` | Embedding provider. |
| `CLINIC_EMBED_MODEL` | `str` | `bge-m3` | Embedding model tag (1024 dimensions). |
| `CLINIC_EMBED_DIM` | `int` | `1024` | Dimension of the embedding vectors used by the index. |
| `CLINIC_STT_PROVIDER` | `faster-whisper` \| `fake` | `faster-whisper` | Speech-to-text provider. |
| `CLINIC_STT_MODEL` | `tiny` \| `base` \| `small` \| `medium` \| `large-v3-turbo` | `small` | Whisper model size downloaded on first use. |
| `CLINIC_STT_DEVICE` | `auto` \| `cpu` \| `cuda` | `auto` | Inference device; auto prefers CUDA when available. |
| `CLINIC_STT_COMPUTE` | `auto` \| `int8` \| `float16` \| `float32` | `auto` | Compute type; auto uses int8 on CPU and float16 on CUDA. |
| `CLINIC_STT_CPU_THREADS` | `int` | `0` | CPU threads for Whisper; 0 lets the library decide. |
| `CLINIC_STT_SCRIPT` | `Path` \| null | — | Optional transcript script used by the fake STT adapter. |
| `CLINIC_TTS_ENGINE` | `piper-http` \| `fake` | `piper-http` | Text-to-speech engine; Piper runs as an HTTP sidecar. |
| `CLINIC_TTS_URL` | `str` | `http://127.0.0.1:22030` | Base URL of the Piper HTTP sidecar. |
| `CLINIC_TTS_VOICE` | `str` | `es_ES-davefx-medium` | Piper voice name used for agent speech. |
| `CLINIC_TTS_SPEAKER_ID` | `int` \| null | — | Optional multi-speaker voice id (sharvard M=0, F=1). |
| `CLINIC_TTS_LENGTH_SCALE` | `float` | `1.0` | Piper speed factor; 1.0 is the voice default. |
| `CLINIC_TTS_MANAGE` | `bool` | `true` | Let serve start and stop the local Piper sidecar. |
| `CLINIC_VAD_THRESHOLD` | `float` | `0.5` | Speech probability that opens a caller turn. |
| `CLINIC_VAD_NEG_THRESHOLD` | `float` | `0.35` | Speech probability that closes a caller turn. |
| `CLINIC_MIN_SPEECH_MS` | `int` | `192` | Consecutive speech required to open a turn. |
| `CLINIC_PRE_ROLL_MS` | `int` | `320` | Audio kept before the first speech window. |
| `CLINIC_END_SILENCE_MS` | `int` | `700` | Silence that ends a normal caller turn. |
| `CLINIC_END_SILENCE_DIGITS_MS` | `int` | `1500` | Silence that ends a digit-by-digit (DTMF/identity) turn. |
| `CLINIC_MAX_UTTERANCE_MS` | `int` | `20000` | Hard limit of a single caller utterance. |
| `CLINIC_BARGE_IN` | `bool` | `true` | Allow the caller to interrupt agent playback. |
| `CLINIC_BARGE_IN_THRESHOLD` | `float` | `0.7` | Speech probability that triggers barge-in. |
| `CLINIC_BARGE_IN_MIN_MS` | `int` | `288` | Consecutive speech required to trigger barge-in. |
| `CLINIC_NO_SPEECH_TIMEOUT_S` | `int` | `8` | Silence after the agent speaks before a reprompt. |
| `CLINIC_NO_SPEECH_TIMEOUT_DIGITS_S` | `int` | `12` | Silence timeout while the identity flow expects digits. |
| `CLINIC_MAX_REPROMPTS` | `int` | `2` | Reprompts before hanging up for silence. |
| `CLINIC_MAX_CALL_S` | `int` | `600` | Maximum call duration, in seconds. |
| `CLINIC_APPROVAL_WAIT_S` | `int` | `60` | How long a caller waits for a human approval, in seconds. |
| `CLINIC_RECORDING_ENABLED` | `bool` | `false` | Record calls (off by default; requires spoken consent). |
| `CLINIC_RECORDING_RETENTION_DAYS` | `int` | `30` | Days a recording is kept before `recordings purge`. |
| `CLINIC_SIP_ENABLED` | `bool` | `false` | Start the AudioSocket listener for Asterisk calls. |
| `CLINIC_AUDIOSOCKET_HOST` | `str` | `0.0.0.0` | Bind address of the AudioSocket TCP listener. |
| `CLINIC_AUDIOSOCKET_PORT` | `int` | `22040` | TCP port of the AudioSocket listener. |
| `CLINIC_AUDIOSOCKET_ALLOW` | `str` | `127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16` | Comma-separated peer networks allowed to open an AudioSocket connection. |
| `CLINIC_AMI_HOST` | `str` | `127.0.0.1` | Asterisk AMI host. |
| `CLINIC_AMI_PORT` | `int` | `22050` | Asterisk AMI port. |
| `CLINIC_AMI_USER` | `str` | `clinic` | Asterisk AMI user. |
| `CLINIC_AMI_SECRET` | `SecretStr` \| null | — | Asterisk AMI secret (secret file or env only, never logged). |
| `CLINIC_SIP_OPERATOR_EXTENSION` | `int` | `300` | Extension that receives human handoffs. |
| `CLINIC_TWILIO_ENABLED` | `bool` | `false` | Expose the Twilio Media Streams WebSocket adapter. |
| `CLINIC_TWILIO_STREAM_TOKEN` | `SecretStr` \| null | — | Shared secret in the Twilio WebSocket path. |
| `CLINIC_TWILIO_PUBLIC_URL` | `str` \| null | — | Public wss URL used to validate X-Twilio-Signature. |
| `CLINIC_SESSION_TTL_H` | `int` | `12` | Operator session lifetime, in hours. |
| `CLINIC_LOGIN_MAX_ATTEMPTS` | `int` | `5` | Failed logins allowed per window per (ip, username). |
| `CLINIC_LOGIN_WINDOW_S` | `int` | `300` | Login rate-limit window, in seconds. |
| `CLINIC_ALLOWED_ORIGINS` | `str` | `""` | Comma-separated extra origins allowed for WebSockets/CORS. |
| `CLINIC_IDENTITY_SALT` | `SecretStr` \| null | — | Salt used to hash cédulas in identity_attempts (generated once into secrets). |

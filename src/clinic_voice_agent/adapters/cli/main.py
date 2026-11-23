"""Command line interface for the clinic voice agent (T10)."""

from __future__ import annotations

import sys
from pathlib import Path

import typer

from clinic_voice_agent import __version__
from clinic_voice_agent.adapters.cli.admin import (
    audit_verify_command,
    privacy_erase_command,
    recordings_purge_command,
    seed_command,
)
from clinic_voice_agent.adapters.cli.chat import run_chat
from clinic_voice_agent.adapters.cli.doctor import doctor_command
from clinic_voice_agent.adapters.cli.sip import sip_config_command, sip_status_command
from clinic_voice_agent.adapters.cli.tts import (
    tts_install_command,
    tts_say_command,
    tts_serve_command,
    tts_status_command,
)
from clinic_voice_agent.adapters.cli.ui import ui_build_command
from clinic_voice_agent.adapters.cli.voice import (
    stt_transcribe_command,
    voice_download_command,
    voice_list_command,
)
from clinic_voice_agent.application.graph.builder import build_graph
from clinic_voice_agent.application.graph.mermaid import (
    render_graph_document,
    render_mermaid,
)

app = typer.Typer(
    name="clinic-voice",
    help="Local-first receptionist voice agent for Clinica Dental Ceibo.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_show_locals=False,
)

audit_app = typer.Typer(help="Auditoría encadenada por hash.", no_args_is_help=True)
privacy_app = typer.Typer(help="Derechos LOPDP.", no_args_is_help=True)
stt_app = typer.Typer(help="Reconocimiento de voz (faster-whisper).", no_args_is_help=True)
tts_app = typer.Typer(help="Síntesis de voz con Piper aislado.", no_args_is_help=True)
voice_app = typer.Typer(help="Modelos Whisper y voces Piper verificadas.", no_args_is_help=True)
sip_app = typer.Typer(help="SIP telephony (Asterisk AudioSocket).", no_args_is_help=True)
recordings_app = typer.Typer(help="Grabaciones de llamadas.", no_args_is_help=True)
ui_app = typer.Typer(help="Interfaz web del operador.", no_args_is_help=True)

app.add_typer(audit_app, name="audit")
app.add_typer(privacy_app, name="privacy")
app.add_typer(stt_app, name="stt")
app.add_typer(tts_app, name="tts")
app.add_typer(voice_app, name="voice")
app.add_typer(sip_app, name="sip")
app.add_typer(recordings_app, name="recordings")
app.add_typer(ui_app, name="ui")

NOT_AVAILABLE = "not available in this build yet"


def _not_available(command: str) -> None:
    typer.echo(f"{command}: {NOT_AVAILABLE}")


def _force_utf8() -> None:
    """Force UTF-8 on the standard streams (Windows consoles and CI pipes)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


@app.callback()
def main() -> None:
    """Local-first receptionist voice agent for Clinica Dental Ceibo."""
    _force_utf8()


@app.command()
def version() -> None:
    """Print the installed clinic-voice version."""
    typer.echo(f"clinic-voice {__version__}")


@app.command()
def seed(
    demo_users: bool = typer.Option(
        False, "--demo-users", help="Create the three demo operator accounts."
    ),
    reset: bool = typer.Option(False, "--reset", help="Delete business rows first."),
    write_credentials: Path | None = typer.Option(
        None, "--write-credentials", help="Write the demo passwords to this file (0600)."
    ),
    print_demo_patients: bool = typer.Option(
        False, "--print-demo-patients", help="Print the documented demo patient rows."
    ),
) -> None:
    """Load the deterministic synthetic clinic data (idempotent)."""
    code = seed_command(
        demo_users=demo_users,
        reset=reset,
        write_credentials=write_credentials,
        print_patients=print_demo_patients,
    )
    raise typer.Exit(code)


@app.command()
def doctor(
    offline: bool = typer.Option(False, "--offline", help="Skip every network/model check."),
    as_json: bool = typer.Option(False, "--json", help="Print a machine-readable report."),
) -> None:
    """Check Python, data directory, database, sqlite-vec, model and ports."""
    raise typer.Exit(doctor_command(offline=offline, as_json=as_json))


@app.command()
def chat(  # noqa: PLR0913, PLR0917 - CLI options map one-to-one
    demo: bool = typer.Option(
        False, "--demo", help="Offline scripted demo with a temporary data directory."
    ),
    script: Path | None = typer.Option(
        None, "--script", help="Caller script file (comments and blank lines ignored)."
    ),
    llm_script: Path | None = typer.Option(
        None, "--llm-script", help="YAML script for the deterministic fake model."
    ),
    llm: str | None = typer.Option(
        None, "--llm", help="Override the provider: ollama, openai or fake."
    ),
    call_id: str | None = typer.Option(None, "--call-id", help="Use this call id."),
    channel: str = typer.Option("text", "--channel", help="Channel label recorded on the call."),
) -> None:
    """Interactive terminal session (or script) that prints tools and policy decisions."""
    try:
        code = run_chat(
            demo=demo,
            script=script,
            llm_script=llm_script,
            llm=llm,
            call_id=call_id,
            channel=channel,
        )
    except (ValueError, FileNotFoundError) as error:
        typer.echo(f"clinic-voice chat: {error}", err=True)
        raise typer.Exit(1) from error
    raise typer.Exit(code)


@app.command()
def graph(
    mermaid: bool = typer.Option(False, "--mermaid", help="Print the compiled graph as Mermaid."),
    write: Path | None = typer.Option(
        None, "--write", help="Write the generated document to this path."
    ),
) -> None:
    """Export the compiled LangGraph (Mermaid) to stdout or a document."""
    compiled = build_graph()
    if not mermaid and write is None:
        typer.echo("usage: clinic-voice graph --mermaid [--write PATH]", err=True)
        raise typer.Exit(2)
    body = render_graph_document(compiled) if write is not None else render_mermaid(compiled)
    if write is not None:
        write.write_text(body, encoding="utf-8")
        typer.echo(f"graph document written to {write}")
    else:
        typer.echo(body)


@app.command("eval")
def eval_(  # noqa: PLR0913, PLR0917 - CLI options map one-to-one
    model: str = typer.Option("fake", "--model", help="Model backend: fake or ollama."),
    out: Path = typer.Option(Path("."), "--out", help="Directory for the JSON report."),
    scenario: str | None = typer.Option(None, "--scenario", help="Run only this scenario id."),
    audio: bool = typer.Option(False, "--audio", help="Run the audio round-trip suite."),
    name: str | None = typer.Option(
        None, "--name", help="Report file name without .json (for example fake-ci)."
    ),
    write_doc: bool = typer.Option(
        False, "--write-doc", help="Regenerate docs/EVAL.md from committed reports."
    ),
    write_baseline: bool = typer.Option(
        False, "--write-baseline", help="Write evals/audio/thresholds.json from this audio run."
    ),
) -> None:
    """Run the evaluation suite or regenerate the evaluation document."""
    from clinic_voice_agent.adapters.cli.eval import eval_command  # noqa: PLC0415

    raise typer.Exit(
        eval_command(
            model=model,
            out=out,
            scenario=scenario,
            audio=audio,
            name=name,
            write_doc=write_doc,
            write_baseline=write_baseline,
        )
    )


@audit_app.command("verify")
def audit_verify() -> None:
    """Verify the hash chain; exit 1 on tampering (prints the first bad sequence)."""
    raise typer.Exit(audit_verify_command())


@privacy_app.command("erase")
def privacy_erase(
    patient_id: str = typer.Argument(..., help="Patient id, for example P0010."),
    yes: bool = typer.Option(False, "--yes", help="Do not ask for confirmation."),
) -> None:
    """Anonymize the personal and clinical data of one patient (LOPDP)."""
    raise typer.Exit(privacy_erase_command(patient_id, yes=yes))


@app.command()
def serve(  # noqa: PLR0913, PLR0917 - CLI options map one-to-one
    demo: bool = typer.Option(
        False, "--demo", help="Serve the offline demo dataset and fake components."
    ),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind address."),
    port: int = typer.Option(22005, "--port", help="Bind port."),
    no_open: bool = typer.Option(False, "--no-open", help="Do not open a browser."),
    manage_tts: bool = typer.Option(
        True, "--manage-tts/--no-manage-tts", help="Start the local Piper sidecar when installed."
    ),
    sip: bool = typer.Option(
        False, "--sip/--no-sip", help="Start the AudioSocket listener (arrives in T15)."
    ),
) -> None:
    """API and UI server for the operator console and simulator."""
    from clinic_voice_agent.adapters.cli.serve import serve_command  # noqa: PLC0415

    raise typer.Exit(
        serve_command(
            demo=demo,
            host=host,
            port=port,
            no_open=no_open,
            manage_tts=manage_tts,
            sip=sip,
        )
    )


@app.command()
def call(  # noqa: PLR0913, PLR0917 - CLI options map one-to-one
    mic: bool = typer.Option(False, "--mic", help="Use the local microphone and speakers."),
    wav: Path | None = typer.Option(None, "--wav", help="Replay a caller WAV file."),
    out: Path | None = typer.Option(None, "--out", help="Write the agent audio to this WAV."),
    list_devices: bool = typer.Option(
        False, "--list-devices", help="List input/output audio devices."
    ),
    no_barge_in: bool = typer.Option(False, "--no-barge-in", help="Disable barge-in."),
    stt: str | None = typer.Option(None, "--stt", help="STT provider: faster-whisper or fake."),
    tts: str | None = typer.Option(None, "--tts", help="TTS engine: piper or fake."),
    llm: str | None = typer.Option(None, "--llm", help="LLM provider: ollama, openai or fake."),
    llm_script: Path | None = typer.Option(
        None, "--llm-script", help="YAML script for the deterministic fake model."
    ),
    input_device: str | None = typer.Option(None, "--input-device", help="Input device index."),
    output_device: str | None = typer.Option(None, "--output-device", help="Output device index."),
    max_seconds: int | None = typer.Option(
        None, "--max-seconds", help="Maximum call duration in seconds."
    ),
    stt_model: str | None = typer.Option(None, "--stt-model", help="Whisper model size."),
    demo: bool = typer.Option(
        False, "--demo", help="Offline demo: fake LLM, scripted STT and voice."
    ),
) -> None:
    """Voice call over the local microphone or a recorded WAV."""
    from clinic_voice_agent.adapters.cli.call import (  # noqa: PLC0415
        CallOptions,
        run_call_command,
    )

    options = CallOptions(
        mic=mic,
        wav=wav,
        out=out,
        list_devices=list_devices,
        no_barge_in=no_barge_in,
        stt=stt,
        tts=tts,
        llm=llm,
        llm_script=llm_script,
        input_device=input_device,
        output_device=output_device,
        max_seconds=max_seconds,
        demo=demo,
        stt_model=stt_model,
    )
    raise typer.Exit(run_call_command(options))


@recordings_app.command("purge")
def recordings_purge(
    days: int | None = typer.Option(None, "--days", help="Retention override in days."),
) -> None:
    """Purge expired recordings and clear their stored paths."""
    raise typer.Exit(recordings_purge_command(days))


@stt_app.command("transcribe")
def stt_transcribe(
    file: Path = typer.Argument(..., help="WAV file to transcribe."),
    model: str | None = typer.Option(None, "--model", help="Whisper model size."),
) -> None:
    """Transcribe a WAV file and print text plus stt_ms and RTF."""
    raise typer.Exit(stt_transcribe_command(file, model))


@tts_app.command("install")
def tts_install(
    voice: str | None = typer.Option(None, "--voice", help="Piper voice name."),
) -> None:
    """Install Piper in a private venv and download the voice."""
    raise typer.Exit(tts_install_command(voice))


@tts_app.command("serve")
def tts_serve(
    voice: str | None = typer.Option(None, "--voice", help="Piper voice name."),
) -> None:
    """Run the Piper HTTP sidecar in the foreground."""
    raise typer.Exit(tts_serve_command(voice))


@tts_app.command("say")
def tts_say(
    text: str = typer.Argument(..., help="Text to synthesize."),
    out: Path | None = typer.Option(None, "--out", help="Destination WAV file."),
    voice: str | None = typer.Option(None, "--voice", help="Piper voice name."),
    speaker_id: int | None = typer.Option(None, "--speaker-id", help="Multi-speaker voice id."),
) -> None:
    """Synthesize one sentence through the sidecar; play it or write a WAV."""
    raise typer.Exit(tts_say_command(text, out=out, voice=voice, speaker_id=speaker_id))


@tts_app.command("status")
def tts_status() -> None:
    """Show the sidecar status as JSON."""
    raise typer.Exit(tts_status_command())


@voice_app.command("list")
def voice_list() -> None:
    """List pinned STT models and TTS voices with verification state."""
    raise typer.Exit(voice_list_command())


@voice_app.command("download")
def voice_download(
    kind: str = typer.Argument(..., help="Kind: stt or voice."),
    name: str = typer.Argument(..., help="Model or voice name."),
) -> None:
    """Download a pinned STT model or Piper voice (size + SHA-256 checked)."""
    raise typer.Exit(voice_download_command(kind, name))


@sip_app.command("config")
def sip_config(
    ip: str | None = typer.Option(None, "--ip", help="Override the detected LAN address."),
    write_env: bool = typer.Option(False, "--write-env", help="Write sip.env with secrets."),
    twilio: bool = typer.Option(
        False, "--twilio", help="Create the Twilio stream token and TwiML."
    ),
) -> None:
    """Print the softphone parameters; ``--write-env`` stores the secrets."""
    raise typer.Exit(sip_config_command(ip=ip, write_env=write_env, twilio=twilio))


@sip_app.command("status")
def sip_status() -> None:
    """Show AudioSocket, AMI and endpoint status."""
    raise typer.Exit(sip_status_command())


@ui_app.command("build")
def ui_build() -> None:
    """Build the React console and copy it into the package static directory."""
    code = ui_build_command()
    if code:
        raise typer.Exit(code=code)

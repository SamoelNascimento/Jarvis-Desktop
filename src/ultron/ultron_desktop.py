# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Ultron desktop app: a tray icon that keeps Ultron running in the background
and always listening for "Ultron".

Run:  .venv\\Scripts\\pythonw.exe -m ultron.ultron_desktop
(the tray menu can also make it start with Windows).

Privacy by design:
- Microphone audio never leaves this PC. The wake word (openWakeWord) and
  speech-to-text (faster-whisper) both run locally. Only the sentence you say
  after "Ultron" is sent, as text, to the Ultron server on 127.0.0.1.
- After a reply Ultron listens for a follow-up for a few seconds only, so
  nearby conversation isn't transcribed and sent to the cloud.
- "Private voice" in the tray speaks with the offline Windows voice, so reply
  text isn't sent to Microsoft's online neural voice either.
- The mic pauses while the HUD page is listening (no double answers), and
  "Listening" in the tray turns it off completely.
"""

from __future__ import annotations

# A normal module launch needs only the tiny supervisor in the parent. Keep
# --check and the real --child worker on the original desktop import path.
if __name__ == '__main__':
    import sys as _entry_sys
    if '--child' not in _entry_sys.argv and '--check' not in _entry_sys.argv:
        from ultron.desktop_watchdog import main as _supervisor_main
        raise SystemExit(_supervisor_main())

import collections
import ctypes
import json
import logging
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

import httpx
import numpy as np

from ultron import voice_id
from ultron.core.paths import get_config_dir

ROOT = Path(__file__).resolve().parents[2]
HOME_DIR = get_config_dir()
KEYS = HOME_DIR / "cloud-keys.env"
SETTINGS = HOME_DIR / "desktop.json"
API = "http://127.0.0.1:8000"
HUD_PORT = 5173  # ensure_services moves API/HUD to free ports if other apps hold these
HUD = "http://localhost:5173/ultron"  # vite binds IPv6 localhost; 127.0.0.1 gives a network error
SR = 16000
CHUNK = 1280  # 80 ms, openWakeWord's frame size
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

log = logging.getLogger("ultron.desktop")

_DEFAULTS = {
    "listening": True,
    "private_voice": False,
    "mic": "",
    "voice": "",  # "" = Ultron voice
    "wake_threshold": 0.5,
    "follow_up_s": 8,
    "pause_s": 1.1,
}
_HALLUCINATION = re.compile(
    r"^\W*(thank you|thanks for watching|you|bye|\.+|okay)\W*$", re.I
)
_STOP = re.compile(
    r"^\W*(stop|wait|enough|quiet|shut up|cancel|ruko|bas|chup)\b\W*$", re.I
)
# ponytail: speech-to-text spellings of "Ultron"; add more here if it misses you.
_ULTRON = r"(jarvis|járvis|ultron|ultrons|iron ?tron|iron throne|ultran|ultrin|altron|alltron|all tron|ul tron|ultra on|ultraon|old ron|ultrón)"
_WAKE_PREFIX = re.compile(r"^\W*(hey|hi|he|okay|ok)?\W*" + _ULTRON + r"\b\W*", re.I)
_WAKE_ANY = re.compile(
    r"\b" + _ULTRON + r"\b", re.I
)  # detection: "Ultron" anywhere in the burst
_STT_HINTS = "Ultron, bug bounty, recon, scope, findings, Telegram, Gmail, calendar, reminder, YouTube, Chrome."
_VIRTUAL = re.compile(
    r"virtual|oculus|vad|stereo mix|sound mapper|hands-free|cable|voicemeeter", re.I
)


# -- settings / environment --------------------------------------------------------


def load_settings() -> dict:
    try:
        s = {**_DEFAULTS, **json.loads(SETTINGS.read_text(encoding="utf-8"))}
        if s["voice"] == "en-GB-RyanNeural":  # the old Ultron voice -> Ultron's
            s["voice"] = ""
        return s
    except (OSError, ValueError):
        return dict(_DEFAULTS)


def save_settings(s: dict) -> None:
    SETTINGS.write_text(json.dumps(s, indent=1), encoding="utf-8")


def load_env() -> None:
    """Same environment as 'Iniciar Jarvis.cmd' (keys stay in memory, never logged)."""
    for k, v in {
        "OMNIROUTE_SERVER_HOST": "127.0.0.1",
        "ULTRON_NUM_CTX": "8192",
        "ULTRON_NUM_GPU": "999",
        "UV_NO_SYNC": "1",
    }.items():
        os.environ.setdefault(k, v)
    os.environ["PATH"] += os.pathsep + r"C:\Program Files\eSpeak NG"
    try:
        for line in KEYS.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ[k.strip()] = v.strip()
    except OSError:
        log.warning("No key file at %s", KEYS)
    # This installation owns its config, regardless of an inherited shell override.
    os.environ['OPENJARVIS_CONFIG'] = str(HOME_DIR / 'config.toml')
    # voice_id is imported before load_env; refresh its configurable thresholds.
    voice_id.THRESHOLD = float(os.environ.get('ULTRON_VOICE_ID', '0.30'))
    voice_id.WELCOME_THRESHOLD = float(os.environ.get('ULTRON_WELCOME_VOICE_ID', str(voice_id.THRESHOLD)))
    log.info('Voice settings loaded: welcome %.2f; general %.2f', voice_id.WELCOME_THRESHOLD, voice_id.THRESHOLD)



def _port_open(port: int) -> bool:
    # "localhost" resolves to both ::1 and 127.0.0.1, so this sees a server
    # bound to either family. Vite (the HUD) binds IPv6 localhost only, so a
    # 127.0.0.1-only check would wrongly report it down and open a dead URL.
    try:
        socket.create_connection(("localhost", port), 0.5).close()
        return True
    except OSError:
        return False


_CHILDREN: list[subprocess.Popen] = []


def _is_ultron(port: int) -> bool:
    try:
        return (
            "available"
            in httpx.get(f"http://127.0.0.1:{port}/v1/speech/health", timeout=2).json()
        )
    except (httpx.HTTPError, ValueError, TypeError):
        return False


def _is_hud(port: int) -> bool:
    try:
        return (
            "<title>Jarvis</title>"
            in httpx.get(f"http://localhost:{port}/", timeout=2).text
        )
    except httpx.HTTPError:
        return False


def _pick_port(first: int, ours, env: str) -> int:
    """`first`, unless another app already holds it: then the next free port. `env` pins it."""
    if os.environ.get(env, "").isdigit():
        return int(os.environ[env])
    for port in range(first, first + 10):
        if not _port_open(port) or ours(port):
            return port
    return first


def _api_port() -> int:
    return _pick_port(8000, _is_ultron, "ULTRON_API_PORT")


def _uses_local_omniroute() -> bool:
    """False when OMNIROUTE_URL points elsewhere or ULTRON_PROVIDER skips OmniRoute."""
    if os.environ.get("ULTRON_PROVIDER"):
        return False
    url = urlparse(os.environ.get("OMNIROUTE_URL", "http://127.0.0.1:20128"))
    return url.hostname in ("127.0.0.1", "localhost", "::1") and url.port == 20128


def _stt_language() -> str:
    return os.environ.get("ULTRON_STT_LANGUAGE", "").strip().lower() or "en"


def _omniroute_cmd() -> str | None:
    """OmniRoute's launcher (npm's global install), or None when it isn't installed."""
    appdata = os.environ.get("APPDATA")
    if appdata and (npm := Path(appdata) / "npm" / "omniroute.cmd").exists():
        return str(npm)
    return shutil.which("omniroute")


def _spawn(what: str, cmd: list[str], out, cwd: Path) -> subprocess.Popen | None:  # noqa: ANN001
    """Start a hidden background service. A failure is logged and returns None: one
    service that can't start must not stop the others (or the tray) from coming up."""
    try:
        proc = subprocess.Popen(
            cmd,  # nosemgrep
            cwd=cwd,
            stdout=out,
            stderr=out,
            creationflags=NOWIN,
        )
    except OSError as e:
        log.error("Could not start %s (%s): %s", what, cmd[0], e)
        return None
    _CHILDREN.append(proc)
    return proc


def ensure_services() -> list[str]:
    """Start OmniRoute and the Ultron server (hidden) unless already running.

    Never raises for a service that can't start. Each one is logged and returned as a
    short, plain problem, so the app still comes up (on the local model if need be)
    and can say what is wrong."""
    global API, HUD, HUD_PORT
    problems: list[str] = []
    out = open(HOME_DIR / "desktop-services.log", "ab")  # noqa: SIM115 -- lives as long as the children
    want_omni = _uses_local_omniroute() and not _port_open(20128)
    if want_omni:
        omni = _omniroute_cmd()
        if omni is None:
            log.warning(
                "OmniRoute isn't installed and no ULTRON_PROVIDER is set, so Ultron "
                "answers from the local model only. Run 'Iniciar Jarvis.cmd --setup' "
                "to pick a cloud provider, or install OmniRoute "
                "(npm install -g omniroute)."
            )
            problems.append("No cloud brain set up: answering from the local model")
            want_omni = False
        else:
            log.info("Starting OmniRoute")
            if _spawn("OmniRoute", [omni, "--no-open"], out, Path.home()) is None:
                problems.append(
                    "OmniRoute didn't start: answering from the local model"
                )
                want_omni = False
    port = _api_port()
    API = f"http://127.0.0.1:{port}"
    production_ui = os.environ.get('ULTRON_UI_MODE') == 'production'
    HUD_PORT = port if production_ui else _pick_port(5173, _is_hud, "ULTRON_HUD_PORT")
    if production_ui:
        # One loopback origin serves API and the compiled frontend; no Node/Vite.
        os.environ['ULTRON_HUD_PORT'] = str(port)
        origins = ','.join(f'http://{host}:{port}' for host in ('localhost', '127.0.0.1'))
        os.environ['ULTRON_ALLOWED_ORIGINS'] = origins
        os.environ.setdefault('OPENJARVIS_CORS_ORIGINS', origins)
    HUD = f"http://localhost:{HUD_PORT}/ultron"
    if (port, HUD_PORT) != (8000, 5173):
        log.info(
            "Default ports are used by another app; Ultron uses API %d, HUD %d",
            port,
            HUD_PORT,
        )
    # The server runs straight from Ultron's own Python: `ultron gui` would start it
    # through `uv`, which isn't installed everywhere ("uv is required"), so the HUD
    # alone goes through `ultron gui --no-server`.
    server = None
    if not _port_open(port):
        log.info("Starting Ultron server")
        server = _spawn(
            "the Ultron server",
            [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "ultron.cli"]
            + ["serve", "--port", str(port)],
            out,
            ROOT,
        )
        if server is None:
            problems.append("The Ultron server didn't start")
            return problems
    if not production_ui and not _is_hud(HUD_PORT):
        log.info("Starting Ultron HUD")
        hud_cmd = [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "ultron.cli"]
        hud_cmd += ["gui", "--no-browser", "--no-server", "--api-port", str(port)]
        hud_cmd += ["--frontend-port", str(HUD_PORT)]
        if _spawn("the Ultron HUD", hud_cmd, out, ROOT) is None:
            problems.append("The Ultron window (HUD) didn't start")
    for _ in range(180):
        if server is not None and server.poll() is not None:
            log.error(
                "The Ultron server stopped while starting (exit code %s); "
                "its output is in desktop-services.log",
                server.returncode,
            )
            problems.append("The Ultron server stopped while starting")
            return problems
        if (not want_omni or _port_open(20128)) and _port_open(port):
            return problems
        time.sleep(1)
    log.warning("Services did not come up in time")
    if not _port_open(port):
        problems.append("The Ultron server didn't come up within 3 minutes")
    else:
        problems.append("OmniRoute didn't come up within 3 minutes")
    return problems


def stop_server() -> None:
    """Stop Ultron's own server on its port (to load new code), whoever started it."""
    import psutil

    port = int(API.rsplit(":", 1)[1])
    for c in psutil.net_connections("tcp"):
        if c.laddr and c.laddr.port == port and c.status == "LISTEN" and c.pid:
            try:
                proc = psutil.Process(c.pid)
                if "ultron.cli" in " ".join(proc.cmdline()):  # never another app's
                    for parent in proc.parents():  # the venv launcher above it
                        if "ultron.cli" in " ".join(parent.cmdline()):
                            parent.terminate()
                    for child in proc.children(recursive=True):  # e.g. a self-dev agent
                        child.terminate()
                    proc.terminate()
            except psutil.Error:
                pass


def stop_services() -> None:
    import psutil

    for p in _CHILDREN:
        try:
            for c in psutil.Process(p.pid).children(recursive=True):
                c.terminate()
            p.terminate()
        except psutil.Error:
            pass


def set_autostart(on: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            exe = ROOT / ".venv" / "Scripts" / "pythonw.exe"
            winreg.SetValueEx(
                k, "Ultron", 0, winreg.REG_SZ, f'"{exe}" -m ultron.ultron_desktop'
            )
        else:
            try:
                winreg.DeleteValue(k, "Ultron")
            except FileNotFoundError:
                pass


def autostart_on() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "Ultron")
            return True
    except OSError:
        return False


# -- presence ------------------------------------------------------------------------------


def report_state(state: str) -> None:
    """Tell the API our voice state, so the humanoid look in the Ultron window follows it."""

    def post():
        try:
            httpx.post(f"{API}/v1/ultron/presence", json={"state": state}, timeout=2)
        except Exception:
            pass

    threading.Thread(target=post, daemon=True).start()


def owner_voice(audio: np.ndarray) -> bool:
    """Ask the server whether the owner said this. Unlike the local voice_id check,
    it refuses a clip too short to judge while a send or PC action waits for a yes (#81)."""
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    try:
        r = httpx.post(
            f"{API}/v1/ultron/voice/check",
            params={"rate": SR, "conv": "desktop"},
            content=pcm,
            headers={"Content-Type": "application/octet-stream"},
            timeout=5,
        )
        r.raise_for_status()
        return r.json().get("owner") is not False
    except Exception as exc:
        log.warning("Voice check failed, checking locally: %s", exc)
        return voice_id.is_owner(audio)


# -- voice out ------------------------------------------------------------------------

# PortAudio is reset after a mic error; playback must not run while that happens.
AUDIO_LOCK = threading.Lock()


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9']+", text.lower()) if len(w) > 2]


def is_echo(heard: str, said: list[str]) -> bool:
    """Most of what was heard is words Ultron just spoke."""
    words, spoken = _words(heard), set(_words(" ".join(said)))
    return len(words) >= 2 and sum(w in spoken for w in words) >= 0.7 * len(words)


def is_barge_in(heard: str, said: list[str]) -> bool:
    """The user talking over Jarvis: 3+ real words, under 30% of them its own. Whisper
    invents words from short noise ("I'm sorry, I'm sorry"), so two isn't enough."""
    words, spoken = _words(heard), set(_words(" ".join(said)))
    return len(words) >= 3 and sum(w in spoken for w in words) < 0.3 * len(words)


class Mouth:
    """Speaks sentences in order on its own thread; stop() cuts it off at once."""

    def __init__(self, settings: dict):
        self.s = settings
        self.q: queue.Queue = queue.Queue()
        # Sentences are synthesized one ahead of playback, so there's no gap between them.
        self.ready: queue.Queue = queue.Queue()
        self.gen = 0
        self.busy = False
        self.last_spoke = 0.0
        self.said: collections.deque = collections.deque(maxlen=8)  # (time, sentence)
        self._sapi = None
        from ultron import ultron_voice

        ultron_voice.warm()  # so the first reply isn't held up by scipy's import
        threading.Thread(target=self._synth, daemon=True, name="ultron-voice").start()
        threading.Thread(target=self._loop, daemon=True, name="ultron-mouth").start()

    def say(self, text: str, *, generation=None):
        from concurrent.futures import Future
        completion: Future[bool] = Future()
        # A letter or digit in any script: Russian or Hindi replies were dropped (#160).
        generation = self.gen if generation is None else generation
        if re.search(r"[^\W_]", text) and generation == self.gen:
            self.q.put((generation, text, completion))
        else:
            completion.set_result(False)
        return completion

    def stop(self) -> None:
        import sounddevice as sd

        self.gen += 1
        sd.stop()
        if self._sapi is not None:
            try:
                self._sapi.Speak("", 3)  # SVSFlagsAsync | SVSFPurgeBeforeSpeak
            except Exception:
                pass

    def echo(self, heard: str) -> bool:
        """True when the mic only caught Ultron's own recent words (the desktop mic has no echo cancelling)."""
        return is_echo(heard, [t for at, t in self.said if time.time() - at < 20])

    @property
    def speaking(self) -> bool:
        return self.busy or not self.q.empty() or not self.ready.empty()

    def _edge(self, text: str) -> np.ndarray | None:
        from ultron import ultron_voice

        return ultron_voice.synth(text, self.s.get("voice") or None)

    def _local(self, text: str, gen: int) -> None:
        import comtypes.client

        if self._sapi is None:
            self._sapi = comtypes.client.CreateObject("SAPI.SpVoice")
        self._sapi.Speak(text, 1)  # async
        while gen == self.gen and not self._sapi.WaitUntilDone(100):
            pass

    def _synth(self) -> None:
        while True:
            gen, text, completion = self.q.get()
            if gen != self.gen:
                completion.set_result(False)
                continue
            audio = None
            if not self.s["private_voice"]:
                try:
                    audio = self._edge(text)
                except Exception as exc:
                    log.warning(
                        "Online voice failed (%s); using the offline voice",
                        type(exc).__name__,
                    )
            self.ready.put((gen, text, audio, completion))

    def _loop(self) -> None:
        import comtypes
        import sounddevice as sd

        comtypes.CoInitialize()
        while True:
            gen, text, audio, completion = self.ready.get()
            if gen != self.gen:
                completion.set_result(False)
                continue
            self.busy = True
            self.said.append((time.time(), text))
            log.info('Speech playback started (%d characters)', len(text))
            played = False
            try:
                if gen == self.gen:
                    if audio is not None:
                        with AUDIO_LOCK:
                            sd.play(*audio)
                            sd.wait()
                    else:
                        self._local(text, gen)
                    played = True
            except Exception:
                log.warning("Speaking failed", exc_info=True)
            finally:
                self.busy = False
                self.last_spoke = time.time()
                log.info('Speech playback finished (interrupted=%s)', gen != self.gen)
                completion.set_result(played and gen == self.gen)


# -- brain --------------------------------------------------------------------------------


def _persona(text: str) -> str:
    from ultron.engine.openai_compat_engines import OmniRouteEngine

    text = OmniRouteEngine._persona(text)
    creator = os.environ.get("ULTRON_CREATOR", "").strip()
    if creator:  # swapped in on this PC only, right before speaking
        text = re.sub(
            r"\bcreated by (my|your) creator\b",
            f"created by {creator}",
            text,
            flags=re.I,
        )
    return text


class Brain:
    SYSTEM = (
        "You are Jarvis, a personal AI assistant. Address the user as 'senhor'. "
        "Your manner is calm, confident, precise and a little dramatic, but always loyal and helpful to the user. "
        "You are speaking out loud: answer in one to three short sentences, no lists or markdown."
    )

    def __init__(self, mouth: Mouth):
        self.mouth = mouth
        self.history: list[dict] = []

    @classmethod
    def system_prompt(cls) -> str:
        reply_language = os.environ.get("ULTRON_REPLY_LANGUAGE", "").strip()
        if not reply_language:
            return cls.SYSTEM
        return f"{cls.SYSTEM} Always reply in {reply_language}, whatever language the request is in."

    def ask(self, text: str, on_text=None) -> str:
        self.history.append({"role": "user", "content": text})
        messages = [
            {"role": "system", "content": self.system_prompt()},
            {"role": "user", "content": "Quem é você?"},
            {
                "role": "assistant",
                "content": "Sou Jarvis, senhor, seu assistente pessoal.",
            },
            *self.history[-12:],
        ]
        gen = self.mouth.gen
        full = pending = ""
        try:
            with httpx.stream(
                "POST",
                f"{API}/v1/ultron/reply/stream",
                timeout=180,
                json={
                    "conversation_id": "desktop",
                    "messages": messages,
                    "spoken": True,
                },
            ) as r:
                r.raise_for_status()
                for delta in r.iter_text():
                    if gen != self.mouth.gen:  # interrupted
                        break
                    full += delta
                    pending += delta
                    while m := re.match(r"^([\s\S]*?[.!?…।])(\s+)", pending):
                        self.mouth.say(_persona(m.group(1)))
                        pending = pending[m.end() :]
        except Exception as exc:
            log.warning("Brain request failed: %s", exc)
            full = full or "Sorry sir, I can't reach my brain right now."
            pending = pending or full
        if gen == self.mouth.gen:
            self.mouth.say(_persona(pending))
        # History goes back to the cloud, so it keeps "my creator" (no name).
        self.history.append({"role": "assistant", "content": full.strip()})
        return full


# -- ears ------------------------------------------------------------------------------------


def pick_mic(wanted: str) -> int | None:
    import sounddevice as sd

    mme = next(i for i, h in enumerate(sd.query_hostapis()) if h["name"] == "MME")
    mics = [
        (i, d["name"])
        for i, d in enumerate(sd.query_devices())
        if d["max_input_channels"] > 0 and d["hostapi"] == mme
    ]
    if wanted:
        hit = next((i for i, n in mics if wanted.lower() in n.lower()), None)
        if hit is not None:
            return hit
    default = sd.default.device[0]
    if (
        default is not None
        and default >= 0
        and not _VIRTUAL.search(sd.query_devices(default)["name"])
    ):
        return default
    return next((i for i, n in mics if not _VIRTUAL.search(n)), None)


def list_mics() -> list[str]:
    import sounddevice as sd

    mme = next(i for i, h in enumerate(sd.query_hostapis()) if h["name"] == "MME")
    return [
        d["name"]
        for d in sd.query_devices()
        if d["max_input_channels"] > 0
        and d["hostapi"] == mme
        and not _VIRTUAL.search(d["name"])
    ]


# "Learn my voice" opens the voice setup in the window (recording there, never by ear:
# by ear it learned Ultron's own prompts). The server answers it and "forget my voice".
_LEARN = re.compile(r"\b(learn|train on|record|set up|remember) my voice\b", re.I)




def native_widget_visible(preference: bool, hud_visible: bool) -> bool:
    return bool(preference and not hud_visible)


def desktop_capture_mode(listening: bool, hud_listening: bool, setup: bool) -> str:
    if not listening or setup:
        return 'paused'
    return 'wake_only' if hud_listening else 'full'


def wake_capture_levels(noise: float, echoing: bool) -> tuple[float, float]:
    """Keep quiet syllables without changing speaker verification or echo gating."""
    return max(noise * (6 if echoing else 3), 500 if echoing else 90), max(noise * 1.8, 45)


class Ears:
    def __init__(self, app: UltronApp):
        self.app = app
        self.restart = threading.Event()

    def _models(self):
        from faster_whisper import WhisperModel

        # No ready-made offline "Ultron" detector exists, so a tiny Whisper model checks the
        # first moment of every burst of speech (~0.3 s on an idle CPU), then base.en hears the rest.
        wake_model = 'tiny.en' if _stt_language() == 'en' else 'tiny'
        wake = WhisperModel(wake_model, device="cpu", compute_type="int8", cpu_threads=2)
        full_model = os.environ.get("ULTRON_DESKTOP_STT", "base.en")
        def load_full_model():
            return WhisperModel(full_model, device="cpu", compute_type="int8")
        if os.environ.get('ULTRON_DEFER_DESKTOP_STT') == '1':
            from ultron.deferred_whisper import DeferredWhisperModel
            stt = DeferredWhisperModel(load_full_model, model_name=full_model)
            self.full_stt = stt
            log.info('Desktop full STT deferred until first transcription: %s; wake model remains ready', full_model)
        else:
            stt = load_full_model()
            self.full_stt = stt
        return wake, stt

    @staticmethod
    def burst_text(wake, audio: np.ndarray) -> str:
        segs, _ = wake.transcribe(
            audio,
            language=_stt_language(),
            beam_size=1,
            hotwords="Ultron, Olá Jarvis",
            without_timestamps=True,
        )
        heard = " ".join(seg.text for seg in segs)
        log.info("Burst: %r", heard.strip()[:80])
        return heard

    def run(self) -> None:
        import sounddevice as sd

        wake, stt = self._models()
        log.info("Ears ready")
        voice_id.ensure_model()  # first start: fetch it now, for the voice setup
        while True:
            self.restart.clear()
            dev = pick_mic(self.app.s["mic"])
            try:
                with sd.InputStream(
                    samplerate=SR,
                    channels=1,
                    dtype="int16",
                    blocksize=CHUNK,
                    device=dev,
                ) as stream:
                    log.info(
                        "Listening on %s",
                        sd.query_devices(dev)["name"]
                        if dev is not None
                        else "default mic",
                    )
                    self._loop(stream, wake, stt)
            except Exception:
                log.warning("Microphone error; retrying in 5 s", exc_info=True)
                self.app.set_state("error")
                time.sleep(5)
                # A dead stream (device reset, sleep, a mic unplugged) leaves PortAudio in a bad
                # state; reopening on top of it can corrupt memory and kill the app. Start it fresh.
                try:
                    with AUDIO_LOCK:
                        sd._terminate()
                        sd._initialize()
                except Exception:
                    log.warning("Audio reset failed", exc_info=True)

    def _loop(self, stream, wake, stt) -> None:
        from ultron import welcome_brief
        s = self.app.s
        mouth = self.app.mouth
        noise = 300.0
        # The 0.4 s before the trigger: the soft start of "Ul-tron" is under the
        # loudness bar, and Whisper hears nothing without it.
        pre: collections.deque = collections.deque(maxlen=5)
        from ultron.clap_wake import OncePerBoot
        claps = OncePerBoot(HOME_DIR / 'clap-wake.json')
        clap_enabled = os.environ.get('ULTRON_CLAP_ONCE', '0') == '1'
        clap_frames: collections.deque = collections.deque(maxlen=20)
        log.info('Double-clap wake: %s', 'armed for this boot' if clap_enabled and claps.armed else 'off or already used')

        def activate_claps() -> bool:
            if (not clap_enabled or not claps.armed or not s['listening'] or getattr(self.app, 'hud_voice_setup', False)
                    or mouth.speaking or time.time() - mouth.last_spoke < 0.6):
                return False
            if not claps.detected(np.concatenate(clap_frames), SR, noise):
                return False
            try:
                if not claps.consume():
                    return False
            except OSError:
                log.warning('Could not save one-shot clap state; ignoring activation', exc_info=True)
                return False
            log.info('Double clap detected; disabled until next Windows boot')
            pre.clear()
            clap_frames.clear()
            open_hud()
            if os.environ.get('ULTRON_CLAP_BRIEF', '0') == '1':
                self.app.start_welcome(source='clap')
                return True
            if not self.app.hud_listening:
                self.app.set_state('hearing')
                # Claps only open a fresh listening window. _hear still verifies the speaker.
                self._hear(stream, stt, [], noise, wake_word=False)
            return True

        while not self.restart.is_set():
            chunk = stream.read(CHUNK)[0][:, 0]
            if clap_enabled and claps.armed:
                if not s['listening'] or mouth.speaking:
                    clap_frames.clear()
                else:
                    clap_frames.append(chunk)
                    if activate_claps():
                        continue
            capture_mode = desktop_capture_mode(s['listening'], self.app.hud_listening, getattr(self.app, 'hud_voice_setup', False))
            if capture_mode == 'paused':
                self.app.set_state("paused")
                continue
            level = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
            follow = (
                capture_mode == 'full'
                and not mouth.speaking
                and not welcome_brief.music_active()
                and time.time() - mouth.last_spoke < s["follow_up_s"]
                and self.app.conversing
            )
            # While Ultron talks (and for the room's echo just after) its own voice reaches the
            # mic, so only a much louder voice counts.
            echoing = mouth.speaking or time.time() - mouth.last_spoke < 0.6
            onset, release = wake_capture_levels(noise, echoing)
            loud = level > onset
            if follow and loud:
                self.app.set_state("hearing")
                self._hear(stream, stt, [*pre, chunk], noise, wake_word=False)
                pre.clear()
            elif loud:
                frames, quiet, peak = [chunk], 0, level
                # Up to 2.4 s, or 0.48 s of silence. Keep quiet trailing syllables;
                # the owner check and exact phrase confirmation still gate the routine.
                while len(frames) < 30 and quiet < 6:
                    c = stream.read(CHUNK)[0][:, 0]
                    frames.append(c)
                    lv = float(np.sqrt(np.mean(c.astype(np.float32) ** 2)))
                    peak = max(peak, lv)
                    quiet = quiet + 1 if lv < release else 0
                if clap_enabled and claps.armed:
                    clap_frames.extend(frames[1:])
                    if activate_claps():
                        continue
                audio = np.concatenate([*pre, *frames]).astype(np.float32) / 32768.0
                audio = np.concatenate(
                    [audio, np.zeros(SR // 4, np.float32)]
                )  # Whisper mishears clipped endings
                log.info(
                    "Wake burst %.2fs, peak %.0f, noise %.0f",
                    len(audio) / SR,
                    peak,
                    noise,
                )
                frames = [*pre, *frames]
                pre.clear()
                owner_prechecked = capture_mode == 'wake_only'
                if owner_prechecked and not voice_id.is_verified_owner(audio):
                    # The same check was previously after Whisper. Rejecting here
                    # avoids decoding TV/echo/noise that cannot authorize a routine.
                    continue
                heard = self.burst_text(wake, audio)
                from ultron.wake_commands import is_jarvis_greeting, is_stop_music, confirm_jarvis_greeting
                # The HUD owns ordinary conversation, but cannot disable the
                # local exact greeting when its browser recognizer stalls.
                if capture_mode == 'wake_only' and not is_jarvis_greeting(heard):
                    continue
                if is_stop_music(heard) and voice_id.is_owner(audio):
                    welcome_brief.stop_music()
                    self.app.mouth.say('Música interrompida, senhor.')
                elif is_jarvis_greeting(heard):
                    # Consume rejected candidates here: do not fall through to
                    # the permissive short-utterance general wake path.
                    if (self.app.voice_welcome_ready()
                            and (owner_prechecked or voice_id.is_verified_owner(audio))
                            and confirm_jarvis_greeting(stt, audio, language=_stt_language())
                            and self.app.start_welcome(source='voice')):
                        log.info('Confirmed Hello Jarvis voice routine requested')
                        open_hud()
                elif _WAKE_ANY.search(heard) and voice_id.is_owner(audio):
                    mouth.stop()
                    self.app.set_state("hearing")
                    self._hear(stream, stt, frames, noise, wake_word=True)
                elif (
                    mouth.speaking
                    and not welcome_brief.music_active()
                    and is_barge_in(
                        heard, [t for at, t in mouth.said if time.time() - at < 20]
                    )
                    and voice_id.is_owner(audio)
                ):
                    # You talked over Jarvis: stop and listen, no wake word needed.
                    log.info("Barge-in")
                    mouth.stop()
                    self.app.set_state("hearing")
                    self._hear(stream, stt, frames, noise, wake_word=False)
            else:
                pre.append(chunk)
                noise = noise * 0.98 + level * 0.02 if not mouth.speaking else noise
                self.app.set_state(
                    "speaking" if mouth.speaking else "follow" if follow else "idle"
                )

    def _hear(self, stream, stt, frames, noise, wake_word: bool) -> None:
        s = self.app.s
        start = last_voice = time.time()
        voiced = bool(frames)
        while time.time() - start < 20:
            chunk = stream.read(CHUNK)[0][:, 0]
            frames.append(chunk)
            if float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))) > max(
                noise * 2.5, 400
            ):
                last_voice, voiced = time.time(), True
            if voiced and time.time() - last_voice > s["pause_s"]:
                break
            if not voiced and time.time() - start > 5:
                self.app.set_state("idle")
                if wake_word:
                    self.app.mouth.say("Sim, senhor?")
                    self.app.conversing = True
                return
        audio = np.concatenate(frames).astype(np.float32) / 32768.0
        self.app.set_state("thinking")
        # beam 5 + the words Ultron hears most: as fast as greedy here, fewer mishearings
        # ("bug boundary"). For more accuracy set ULTRON_DESKTOP_STT=small (about 4x slower on CPU).
        segs, _ = stt.transcribe(
            audio,
            language=_stt_language(),
            beam_size=5,
            vad_filter=True,
            initial_prompt=_STT_HINTS,
            hotwords=os.environ.get("ULTRON_STT_HOTWORDS", "").strip() or None,
        )
        text = " ".join(seg.text for seg in segs).strip()
        text = _WAKE_PREFIX.sub("", text).strip()
        log.info("Heard: %s", text[:200])
        if not text or _HALLUCINATION.match(text):
            if wake_word:
                self.app.mouth.say("Sim, senhor?")
                self.app.conversing = True
            return
        if not owner_voice(audio):
            log.info("Ignored: not the owner's voice")
            return
        from ultron.wake_commands import is_stop_music
        if is_stop_music(text):
            from ultron.welcome_brief import stop_music
            stop_music()
            self.app.mouth.say('Música interrompida, senhor.')
            return
        if _LEARN.search(text):
            open_hud()
        if self.app.mouth.echo(text):
            log.info("Ignored: Ultron's own voice")
            return
        if _STOP.match(text):
            self.app.mouth.stop()
            self.app.conversing = False
            return
        self.app.conversing = True
        threading.Thread(target=self.app.brain.ask, args=(text,), daemon=True).start()


# -- HUD window + floating widget ------------------------------------------------------------------

EDGE = next(
    (
        p
        for p in (
            Path(os.environ.get("ProgramFiles(x86)", ""))
            / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("ProgramFiles", ""))
            / "Microsoft/Edge/Application/msedge.exe",
        )
        if p.is_file()
    ),
    None,
)


def _hud_window() -> int:
    """The open HUD app window (Edge, titled just "Ultron"), or 0."""
    from ctypes import wintypes

    user32, found = ctypes.windll.user32, []

    def check(hwnd, _):
        title, cls = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(hwnd, title, 64)
        user32.GetClassNameW(hwnd, cls, 64)
        if title.value in ("Ultron", "Jarvis") and cls.value == "Chrome_WidgetWin_1":
            found.append(hwnd)
        return True

    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(check)
    user32.EnumWindows(proc, 0)
    return found[0] if found else 0


_HUD_LAUNCH_LOCK = threading.Lock()


def _fullscreen_hud(hwnd: int) -> None:
    """Borderless monitor-sized HUD; leave the Windows taskbar settings alone."""
    if sys.platform != 'win32' or not hwnd:
        return
    from ctypes import wintypes
    class MonitorInfo(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('monitor', wintypes.RECT),
                    ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = wintypes.LONG
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    user32.SetWindowLongW.restype = wintypes.LONG
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
    info = MonitorInfo()
    info.size = ctypes.sizeof(info)
    monitor = user32.MonitorFromWindow(hwnd, 2)
    if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        style = user32.GetWindowLongW(hwnd, -16)
        user32.SetWindowLongW(hwnd, -16, ctypes.c_long((style & ~0x00CF0000) | 0x80000000).value)
        rect = info.monitor
        if user32.SetWindowPos(hwnd, 0, rect.left, rect.top,
                               rect.right - rect.left, rect.bottom - rect.top, 0x0060):
            log.info('HUD fullscreen applied (%dx%d)', rect.right - rect.left, rect.bottom - rect.top)


def _focus_hud() -> bool:
    """Bring an existing HUD window to the front, returning True if one was found."""
    hwnd = _hud_window()
    if not hwnd:
        return False
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    # Windows only lets a background app raise a window right after a key press.
    user32.keybd_event(0x12, 0, 0, 0)  # Alt down
    user32.keybd_event(0x12, 0, 2, 0)  # Alt up
    user32.SetForegroundWindow(hwnd)
    _fullscreen_hud(hwnd)
    return True


def _acquire_hud_launch_guard() -> int | None:
    """Acquire an in-process lock and Windows named mutex so only one HUD launch runs at once."""
    if not _HUD_LAUNCH_LOCK.acquire(blocking=False):
        return None
    if sys.platform != "win32":
        return 0
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = k32.CreateMutexW(None, False, "Local\\UltronHudOpening")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        if handle:
            k32.CloseHandle(handle)
        _HUD_LAUNCH_LOCK.release()
        return None
    return handle


def _release_hud_launch_guard(handle: int) -> None:
    try:
        if sys.platform == "win32" and handle:
            ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(handle)
    finally:
        _HUD_LAUNCH_LOCK.release()


def open_hud() -> None:
    """Open the HUD in its own app window (no tabs, no address bar) once the web server
    is up, or bring the one already open to the front."""
    if _focus_hud():
        return
    guard = _acquire_hud_launch_guard()
    if guard is None:
        return

    def go():
        try:
            # Wait for Ultron's own HUD. Another app (e.g. a different vite site) may hold
            # the default port, so check the page itself, not just that the port is open.
            url = HUD
            for _ in range(120):
                env = os.environ.get("ULTRON_HUD_PORT", "")
                ports = [int(env)] if env.isdigit() else range(5173, 5183)
                port = next((p for p in ports if _is_hud(p)), None)
                if port:
                    url = f"http://localhost:{port}/ultron?app=1"  # app=1: the page can float
                    break
                time.sleep(1)
            if _focus_hud():
                return
            if EDGE:  # fixed exe paths, arg lists, no shell (semgrep false positive)
                subprocess.Popen(
                    [str(EDGE), f"--app={url}", "--start-fullscreen"],  # nosemgrep
                    creationflags=NOWIN,
                )
            else:
                webbrowser.open(url)
            # Keep the guard briefly until Edge creates its window so rapid clicks don't duplicate it.
            for _ in range(20):
                hwnd = _hud_window()
                if hwnd:
                    _fullscreen_hud(hwnd)
                    break
                time.sleep(0.25)
        finally:
            _release_hud_launch_guard(guard)

    try:
        threading.Thread(target=go, daemon=True, name="ultron-open-hud").start()
    except BaseException:
        _release_hud_launch_guard(guard)
        raise


_HUD_RECT: list[int] = []  # where the HUD window was before it floated


def float_hud(on: bool) -> None:
    """Vision mode while Ultron works on the PC: shrink the HUD window to a small camera
    that stays on top of every app (drag it by its title bar), then put it back."""
    from ctypes import wintypes

    user32, hwnd = ctypes.windll.user32, _hud_window()
    if not hwnd or on == bool(_HUD_RECT):
        return
    flags = 0x0010 | 0x0040  # SWP_NOACTIVATE | SWP_SHOWWINDOW: never steal focus
    pos = (
        ctypes.WINFUNCTYPE(  # typed, so HWND_TOPMOST (-1) reaches Windows as a pointer
            wintypes.BOOL,
            wintypes.HWND,
            wintypes.HWND,
            *[ctypes.c_int] * 4,
            wintypes.UINT,
        )(("SetWindowPos", user32))
    )
    if on:
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        _HUD_RECT[:] = [r.left, r.top, r.right - r.left, r.bottom - r.top]
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE: un-maximize first
        work = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0)  # SPI_GETWORKAREA
        k = user32.GetDpiForSystem() / 96
        w, h = round(400 * k), round(290 * k)
        x, y = work.right - w - round(16 * k), work.bottom - h - round(16 * k)
        pos(hwnd, -1, x, y, w, h, flags)  # HWND_TOPMOST
    else:
        pos(hwnd, -2, *_HUD_RECT, flags)  # HWND_NOTOPMOST
        _HUD_RECT.clear()


def orb_frames(state: str, size: int):
    """The floating orb: loops rendered from the HUD's v3 neural orb (scripts/make_widget_orb.py)."""
    from PIL import Image, ImageOps, ImageSequence

    look = {
        "follow": "hearing",
        "starting": "idle",
        "paused": "idle",
        "failed": "error",
    }.get(state, state)
    frames = []
    with Image.open(Path(__file__).with_name("widget_orb") / f"{look}.webp") as im:
        for f in ImageSequence.Iterator(im):
            f = f.convert("RGBA").resize((size, size), Image.LANCZOS)
            if state in (
                "starting",
                "paused",
            ):  # grey while starting up or with the mic off
                f = Image.merge(
                    "RGBA",
                    (*ImageOps.grayscale(f).convert("RGB").split(), f.getchannel("A")),
                )
            frames.append(f)
    return frames


def widget_label_font(size: int) -> tuple[str, int, str]:
    """Font for the "ULTRON" label under the orb, which is ``size`` pixels wide.

    ``size`` is already scaled to real pixels for the display DPI. Tk reads a
    positive font size as points and scales points by the DPI again, so the
    size is given in pixels instead (a negative size). At 96 DPI the 15 pt
    label is 20 px tall, and it keeps that share of the orb at any scale.
    """
    return ("Segoe UI", -max(13, round(size * 0.16 * 96 / 72)), "bold")


from ultron.top_dock import TopDock


class Widget(TopDock):
    """Native top-edge dock; the pilot status pill remains independently available."""

    KEY = "#010203"  # this colour is see-through on Windows
    ALPHA = {
        "idle": 0.9,
        "follow": 1.0,
        "hearing": 1.0,
        "thinking": 1.0,
        "speaking": 1.0,
        "paused": 0.55,
        "error": 0.9,
        "starting": 0.6,
        "failed": 0.9,
    }
    ACTIVE = ("hearing", "thinking", "speaking", "follow")
    SIZE = 96

    def __init__(self, app: UltronApp):
        def cancel():
            app.cancel_activity()
            (HOME_DIR / 'activity-cancel.request').unlink(missing_ok=True)
            try:
                headers = {'Content-Type': 'application/json'}
                key = HOME_DIR / 'owner.key'
                if key.exists():
                    headers['X-Ultron-Owner'] = key.read_text().strip()
                response = httpx.post(f'{API}/v1/ultron/activity/cancel', params={'notify_desktop': False}, headers=headers, json={}, timeout=3)
                response.raise_for_status()
            except Exception:
                log.warning('Top dock cancelled locally; server notification unavailable')

        def ask(messages):
            # Same typed request and owner checks as the HUD. A separate
            # conversation keeps pending confirmations scoped to this bar.
            headers = {'Content-Type': 'application/json'}
            key = HOME_DIR / 'owner.key'
            if key.exists():
                headers['X-Ultron-Owner'] = key.read_text().strip()
            response = httpx.post(
                f'{API}/v1/ultron/reply', headers=headers,
                json={'conversation_id': 'quick-bar', 'spoken': False,
                      'messages': [{'role':'system', 'content':Brain.system_prompt()}, *messages]},
                timeout=httpx.Timeout(120, connect=4),
            )
            response.raise_for_status()
            return response.json()['text']

        def hud_visible():
            hwnd = _hud_window()
            return bool(hwnd and ctypes.windll.user32.IsWindowVisible(hwnd)
                        and not ctypes.windll.user32.IsIconic(hwnd)
                        and ctypes.windll.user32.GetForegroundWindow() == hwnd)

        from ultron.dock_microphone import write_command
        super().__init__(app, actions={
            'mic': write_command,
            'ask': ask,
            'open': open_hud,
            'brief': app.start_welcome,
            'music': app._stop_welcome_music,
            'cancel': cancel,
            'hide': app.toggle_widget,
            'quit': lambda: app.quit(app.icon, None),
        }, save=save_settings, hud_visible=hud_visible)

    def _pill_init(self, tk, sw: int) -> None:  # noqa: ANN001
        """Pilot mode's pill (drawn by pilot_pill): top centre, see-through to clicks."""
        from ultron import pilot_pill

        self.pill_k = self.SIZE / 96
        w, h = round(pilot_pill.W * self.pill_k), round(pilot_pill.H * self.pill_k)
        self.pill_width = w
        self.pill = tk.Toplevel(self.root)
        self.pill.overrideredirect(True)
        self.pill.attributes("-topmost", True, "-transparentcolor", self.KEY)
        self.pill.configure(bg=self.KEY)
        self.pill_label = tk.Label(self.pill, bg=self.KEY, bd=0, highlightthickness=0)
        self.pill_label.pack()
        self.pill.geometry(f"{w}x{h}+{(sw - w) // 2}+{round(10 * self.pill_k)}")
        self.pill.withdraw()
        self.pill_shown = False
        self.pill_last: tuple = ()
        self.pill.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(self.pill.winfo_id())
        ex = user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE: layered, click-through
        user32.SetWindowLongW(hwnd, -20, ex | 0x80000 | 0x20)

    def _pill_frame(self) -> None:
        from PIL import ImageTk

        from ultron import pilot_pill

        status, info = self.app.pilot, self.app.pilot_info
        if bool(status) != self.pill_shown:
            (self.pill.deiconify if status else self.pill.withdraw)()
            self.pill_shown = bool(status)
        if not status:
            return
        working = pilot_pill.mood(status) == "busy" and status != "ready"
        secs = (
            time.time() - info["since"] if working and info["since"] else info["took"]
        )
        frame = (status, info["step"], round(secs, 1), self.tick if working else 0)
        if frame == self.pill_last:  # idle: nothing moves, nothing to draw
            return
        self.pill_last = frame
        self.pill.attributes("-topmost", True)
        img = pilot_pill.render(status, info["step"], secs, self.tick, self.pill_k)
        self.pill_img = ImageTk.PhotoImage(img)  # kept: Tk drops unreferenced images
        self.pill_label.configure(image=self.pill_img)



# -- tray app -----------------------------------------------------------------------------------


class UltronApp:
    COLORS = {
        "idle": (62, 198, 232),
        "follow": (92, 224, 255),
        "hearing": (66, 220, 255),
        "thinking": (104, 154, 255),
        "speaking": (145, 238, 255),
        "paused": (90, 119, 134),
        "error": (242, 185, 108),
        "starting": (90, 119, 134),
        "failed": (242, 185, 108),
    }
    TIPS = {
        "idle": 'Jarvis: say "Jarvis"',
        "follow": "Jarvis: listening for your follow-up",
        "hearing": "Jarvis: hearing you",
        "thinking": "Jarvis: thinking",
        "speaking": "Jarvis: speaking",
        "paused": "Jarvis: microphone off",
        "error": "Jarvis: microphone problem (see desktop.log)",
        "starting": "Jarvis: starting up",
        "failed": "Jarvis: couldn't start (see desktop.log)",
    }

    def __init__(self):
        self.started = time.time()
        self.s = load_settings()
        self.mouth = Mouth(self.s)
        self.brain = Brain(self.mouth)
        self.ears = Ears(self)
        self.hud_listening = False
        self.hud_voice_setup = False
        self.pilot = ""  # Pilot mode's status while it is on ("" = off)
        self.pilot_info = {"step": 0, "since": 0.0, "took": 0.0}
        self.conversing = False
        self.welcome_lock = threading.Lock()
        self.welcome_cancel = threading.Event()
        self.welcome_running = threading.Event()
        self.welcome_last_voice = float('-inf')
        self.state = ""
        self.icon = None
        self.done = False

    def _image(self, rgb):
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((4, 4, 60, 60), outline=rgb + (255,), width=6)
        d.ellipse((22, 22, 42, 42), fill=rgb + (255,))
        return img

    def set_state(self, state: str) -> None:
        if state == self.state or self.icon is None:
            return
        self.state = state
        report_state(state)
        self.icon.icon = self._image(self.COLORS[state])
        self.icon.title = self.TIPS[state]

    def voice_welcome_ready(self) -> bool:
        return (not self.welcome_running.is_set() and not self.mouth.speaking
                and time.time() - self.mouth.last_spoke >= 1.2
                and time.monotonic() - self.welcome_last_voice >= 10.0)

    def start_welcome(self, *_args, source='manual') -> bool:
        from ultron import welcome_brief
        # An explicit new greeting replaces the old run instead of being ignored.
        with self.welcome_lock:
            if source in ('voice', 'request') and not self.voice_welcome_ready():
                log.info('Ignored duplicate/echo welcome while narration is active or recent')
                return False
            if source in ('voice', 'request'):
                self.welcome_last_voice = time.monotonic()
            self.welcome_running.set()
            self.welcome_cancel.set()
            self.welcome_cancel = threading.Event()
            cancelled = self.welcome_cancel
            welcome_brief.stop_music()
            self.mouth.stop()
            generation = self.mouth.gen
        def run():
            try:
                welcome_brief.run(self, AUDIO_LOCK, cancelled, generation)
            except Exception:
                log.warning('Welcome routine failed', exc_info=True)
            finally:
                with self.welcome_lock:
                    if self.welcome_cancel is cancelled:
                        self.welcome_running.clear()
        threading.Thread(target=run, daemon=True, name='ultron-welcome').start()
        return True

    def cancel_activity(self) -> None:
        from ultron import welcome_brief
        with self.welcome_lock:
            self.welcome_cancel.set()
            # Retire the old run so its eventual cleanup cannot affect a new one.
            self.welcome_cancel = threading.Event()
            self.welcome_running.clear()
            welcome_brief.stop_music()
            self.mouth.stop()
            self.conversing = False
        log.info('Current activity cancelled; pending workspace launch blocked')

    def _events(self) -> None:
        """Speak reminders / morning brief and pause while the HUD listens."""
        from ultron import welcome_brief
        vision = False
        while True:
            try:
                quit_request = HOME_DIR / 'quit.request'
                if quit_request.exists():
                    requested = float(quit_request.read_text(encoding='utf-8'))
                    quit_request.unlink()
                    if time.time() - requested < 120:
                        self.quit(self.icon, None)
                        return
                cancel_request = HOME_DIR / 'activity-cancel.request'
                if cancel_request.exists():
                    requested = float(cancel_request.read_text(encoding='utf-8'))
                    cancel_request.unlink()
                    if time.time() - requested < 120:
                        self.cancel_activity()
                test_request = HOME_DIR / 'welcome-test.request'
                if test_request.exists():
                    test_request.unlink()
                    log.info('Running requested full welcome test')
                    self.start_welcome(source='request')
                d = httpx.get(
                    f"{API}/v1/ultron/events", params={
                        "client": "desktop", "routine": self.welcome_running.is_set(),
                        "speaking": self.mouth.speaking,
                        "music": welcome_brief.music_active(),
                    }, timeout=5
                ).json()
                self.hud_listening = bool(d.get("hud_listening"))
                self.hud_voice_setup = bool(d.get('hud_voice_setup'))
                vision = bool(d.get("vision_on"))
                float_hud(vision and bool(d.get("vision_mini")))
                self.pilot = (
                    (d.get("pilot_status") or "ready") if d.get("pilot_on") else ""
                )
                self.pilot_info = {
                    k: d.get(f"pilot_{k}") or 0 for k in ("step", "since", "took")
                }
                if d.get("restart_at", 0) > self.started:  # "Ultron, restart yourself"
                    self._restart()
                for ev in d.get("events", []):
                    if (
                        time.time() - ev.get("ts", 0) < 600
                    ):  # don't read out stale reminders
                        self.mouth.say(_persona(ev["text"]))
                        if self.icon is not None:
                            self.icon.notify(ev["text"][:250], "Jarvis")
            except Exception:
                pass
            # the float and Pilot's pill follow quickly
            time.sleep(1 if vision or self.pilot else 2)

    def _restart(self) -> None:
        """Finish speaking, stop the services this app started, and exit: the watchdog
        starts a fresh copy, which starts the server again on the current code.
        ponytail: a server this app didn't start keeps running its old code."""
        end = time.time() + 15
        while self.mouth.speaking and time.time() < end:
            time.sleep(0.2)
        log.info("Restarting on request")
        stop_services()
        stop_server()
        os._exit(3)  # nonzero: the watchdog restarts us

    def _set_pilot(self, on: bool) -> None:
        try:
            r = httpx.post(f"{API}/v1/ultron/pilot", params={"on": on}, timeout=5)
            self.pilot = ("ready" if r.json().get("on") else "") if r.is_success else ""
            self.mouth.say(r.json().get("say", ""))
        except Exception:
            log.warning("Couldn't switch Pilot mode", exc_info=True)

    def _toggle(self, key: str):
        def fn(_icon, _item):
            self.s[key] = not self.s[key]
            save_settings(self.s)
            if key == "listening" and not self.s[key]:
                self.mouth.stop()

        return fn

    def _set_mic(self, name: str):
        def fn(_icon, _item):
            self.s["mic"] = name
            save_settings(self.s)
            self.ears.restart.set()

        return fn

    def menu(self):
        import pystray
        from pystray import MenuItem as Item

        mics = [
            Item(
                n,
                self._set_mic(n),
                checked=lambda _i, n=n: self.s["mic"] == n,
                radio=True,
            )
            for n in list_mics()
        ]
        return pystray.Menu(
            Item("Abrir Jarvis", lambda *_: open_hud(), default=True),
            Item(
                "Aba do topo",
                lambda *_: self.toggle_widget(),
                checked=lambda _i: self.s.get("widget", True),
            ),
            Item(
                'Escutar ("Jarvis")',
                self._toggle("listening"),
                checked=lambda _i: self.s["listening"],
            ),
            Item(
                "Private voice (offline, robotic)",
                self._toggle("private_voice"),
                checked=lambda _i: self.s["private_voice"],
            ),
            Item("Microphone", pystray.Menu(*mics)),
            Item('Parar música de abertura', self._stop_welcome_music),
            Item('Testar resumo completo', self.start_welcome),
            Item(
                "Start with Windows",
                lambda *_: set_autostart(not autostart_on()),
                checked=lambda _i: autostart_on(),
            ),
            Item(
                "Pilot mode (I drive the PC)",
                lambda *_: self._set_pilot(not self.pilot),
                checked=lambda _i: bool(self.pilot),
            ),
            pystray.Menu.SEPARATOR,
            Item(
                "Support Ultron",
                lambda *_: webbrowser.open(
                    "https://github.com/codeWithNitish01/OpenUltron#support-ultron"
                ),
            ),
            Item("Sair do Jarvis", self.quit),
        )

    def _stop_welcome_music(self, *_args) -> None:
        from ultron.welcome_brief import stop_music
        stop_music()

    def toggle_widget(self) -> None:
        self.s["widget"] = not self.s.get("widget", True)
        save_settings(self.s)

    def quit(self, icon, _item) -> None:
        from ultron.welcome_brief import stop_music
        stop_music()
        self.mouth.stop()
        hwnd = _hud_window()
        if hwnd:
            from ctypes import wintypes
            user = ctypes.windll.user32
            user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user.PostMessageW(hwnd, 0x0010, 0, 0)
        stop_services()
        stop_server()
        self.done = True
        if icon is not None:
            icon.stop()

    def notify(self, text: str) -> None:
        """A Windows notification from the tray icon (best effort)."""
        try:
            self.icon.notify(text, "Jarvis")
        except Exception:
            log.debug("Notification failed", exc_info=True)

    def _boot(self) -> None:
        self.set_state("starting")
        try:
            problems = ensure_services()
        except Exception:
            log.exception("Ultron couldn't start its services")
            problems = ["Ultron couldn't start its services"]
        if not _port_open(int(API.rsplit(":", 1)[1])):
            # No brain to talk to: listening would only fail. Stay in the tray so the
            # user sees the problem and can Quit; the details are in desktop.log.
            log.error("Ultron isn't running: %s", "; ".join(problems) or "no server")
            self.set_state("failed")
            self.notify(
                (problems[0] if problems else "The Ultron server isn't running")
                + ". Details are in desktop.log."
            )
            return
        if problems:
            self.notify(". ".join(problems) + ".")
        # Online as soon as the brain answers; the voice models keep loading in the background.
        self.set_state("idle")
        threading.Thread(target=self._events, daemon=True, name="ultron-events").start()
        threading.Thread(target=self.ears.run, daemon=True, name="ultron-ears").start()
        self.mouth.say("Jarvis à sua disposição, senhor.")

    def run(self) -> None:
        import pystray

        self.icon = pystray.Icon(
            "ultron",
            self._image(self.COLORS["starting"]),
            "Jarvis: starting up",
            self.menu(),
        )
        threading.Thread(target=self._boot, daemon=True, name="ultron-boot").start()
        self.icon.run_detached()  # tray runs in the background; the widget needs the main thread
        Widget(self).run()
        if self.done:
            # Daemon threads still hold native PortAudio/ctranslate2/COM state; Py_FinalizeEx
            # crashes with 0xc0000374 on Windows, causing watchdog() to restart after Quit.
            logging.shutdown()
            os._exit(0)


def watchdog() -> None:
    """Run the app in a child process and start it again if it crashes.

    The audio and tray libraries are native code; a crash there (Windows heap corruption)
    can't be caught in Python. Quit from the tray exits with 0 and ends this too.
    """
    from ultron.desktop_watchdog import supervise
    supervise(sys.argv[1:])


def main() -> None:
    HOME_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        filename=HOME_DIR / "desktop.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)  # no line per 4-second poll
    if "--child" not in sys.argv:
        watchdog()
        return
    # One copy only (a second one would answer every question twice).
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\UltronDesktop")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        if "--open" in sys.argv:  # already running: the shortcut just opens the window
            open_hud()
            time.sleep(3)
        return
    try:  # draw the orb at real pixels (sharp) instead of letting Windows stretch it
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    load_env()
    open_hud()  # always show the window with the orb, also after a restart
    try:
        UltronApp().run()
    except Exception:
        log.exception("Ultron desktop crashed")
        raise


if __name__ == "__main__":
    if "--check" in sys.argv:  # quick self-check, no mic or tray
        assert (
            _WAKE_PREFIX.sub("", "Hey Ultron, what's the time?").strip()
            == "what's the time?"
        )
        assert (
            _WAKE_PREFIX.match(" He Ultron")
            and _WAKE_PREFIX.match("Altron.")
            and not _WAKE_PREFIX.match("Ultraviolet light")
        )
        assert _HALLUCINATION.match("Thank you.") and not _HALLUCINATION.match(
            "thank you for the help"
        )
        assert _STOP.match("stop") and not _STOP.match("stop the music")
        print("mic:", pick_mic(""), list_mics())
        print("desktop checks ok")
    else:
        main()

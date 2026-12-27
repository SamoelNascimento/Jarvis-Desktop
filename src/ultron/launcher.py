# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""What `Iniciar Jarvis.cmd` runs: start the Ultron desktop app from a console window,
and say plainly what is wrong when something is.

1. First start (no cloud-keys.env yet), or --setup: the setup questions (skippable).
2. Checks: which AI is set up, Ollama and the offline model, the window's packages.
   They only warn: Ultron can still start without each of them.
3. A copy already running: open its window; a stuck one: offer to stop it.
4. Start the desktop app (tray icon, orb, window) hidden, and follow desktop.log
   until Ultron is up, reports an error, or takes too long.

Exit code 0: Jarvis em execução. 1: it isn't (the console stays open to read why).
"""

from __future__ import annotations

import argparse
import os
import re
import select
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from ultron import first_run
from ultron.core.paths import get_config_dir

ROOT = Path(__file__).resolve().parents[2]
START_TIMEOUT_S = 240  # first start loads the server, the HUD and the voice models
EARS_GRACE_S = 45  # after the server is up, how long to wait for the microphone

# desktop.log lines worth showing while starting, as plain progress.
_PROGRESS = {
    "Starting OmniRoute": "Iniciando o roteador OmniRoute...",
    "Starting Ultron server": "Iniciando o servidor do Jarvis...",
    "Starting Ultron HUD": "Abrindo o painel do Jarvis...",
    "Ears ready": "Microfone pronto.",
}
_LINE = re.compile(r"^\S+ \S+ (?P<level>[A-Z]+) (?P<name>[\w.]+): (?P<msg>.*)$")
_PORTS = re.compile(r"Ultron uses API (\d+), HUD (\d+)")
_FAILED = ("Ultron isn't running", "keeps crashing", "Ultron desktop crashed")


@dataclass
class Check:
    ok: bool
    text: str
    fix: str = ""


def say(text: str = "") -> None:
    print(text, flush=True)


# -- checks -------------------------------------------------------------------------


def check_ai(keys: dict[str, str]) -> list[Check]:
    """Is there an AI to answer with?"""
    provider = keys.get("ULTRON_PROVIDER", "").strip().lower()
    table = first_run.providers()
    setup = f"execute {first_run.SETUP_HINT}"
    if provider:
        if provider not in table:
            return [Check(False, f"Provedor desconhecido em ULTRON_PROVIDER '{provider}'", setup)]
        _, key_name, _ = table[provider]
        found = [Check(True, f"IA: {provider}")]
        if not keys.get(key_name):
            found.append(
                Check(False, f"{key_name} está vazia. As respostas na nuvem falharão", setup)
            )
        if provider == "custom" and not keys.get("ULTRON_API_BASE"):
            found.append(Check(False, "ULTRON_API_BASE está vazia para 'custom'", setup))
        return found
    if first_run.omniroute_installed():
        return [Check(True, "IA: OmniRoute (roteador de modelos)")]
    return [Check(True, "Somente modelo local. A conexão com o Ollama será verificada a seguir.")]


def check_local(keys: dict[str, str]) -> list[Check]:
    """The Ollama Ultron will use (the keys file's OLLAMA_HOST wins, as in the app)
    and its two models: the one that answers, and the one that reads the screen."""
    setup = f"execute {first_run.SETUP_HINT}"
    found = []
    saved = keys.get("OLLAMA_HOST", "")
    url = first_run.ollama_url(saved or None)
    models = first_run.ollama_models(url)
    if models is None:
        found.append(
            Check(
                False,
                f"Sem resposta do Ollama em {url}: IA local e leitura da tela indisponíveis",
                "abra o Ollama (https://ollama.com/download) ou "
                + setup,
            )
        )
        return found
    found.append(Check(True, f"Ollama em {url}"))
    chat = keys.get("OMNIROUTE_LOCAL_FALLBACK") or first_run.DEFAULT_LOCAL_MODEL
    vision = keys.get("ULTRON_VISION_MODEL") or first_run.DEFAULT_LOCAL_MODEL
    for what, model in (("Modelo local", chat), ("Modelo de visão", vision)):
        if what != "Modelo local" and model == chat:
            continue  # one model does both: checked once
        if first_run.has_model(models, model):
            found.append(Check(True, f"{what}: {model}"))
        else:
            found.append(
                Check(
                    False,
                    f"{what} {model} não está neste Ollama",
                    f"{setup} para escolher outro modelo ou execute ollama pull {model}",
                )
            )
    return found


def check_install() -> list[Check]:
    found = []
    if os.environ.get('ULTRON_UI_MODE') == 'production':
        if not (ROOT / 'src' / 'ultron' / 'server' / 'static' / 'index.html').is_file():
            found.append(Check(False, 'Interface ausente. Abra Instalar Jarvis.cmd', 'cd frontend && npm run build'))
        return found
    if not (ROOT / "frontend" / "node_modules").is_dir():
        found.append(
            Check(
                False,
                "Dependências do painel do Jarvis ausentes",
                "cd frontend && npm install",
            )
        )
    if not shutil.which("node"):
        found.append(
            Check(
                False,
                "Node.js ausente no PATH. O painel não pode abrir",
                "instale o Node.js 22.22 ou superior em https://nodejs.org e abra outra janela",
            )
        )
    return found


def report(checks: list[Check]) -> None:
    for c in checks:
        say(f"  [{'OK' if c.ok else '!'}] {c.text}")
        if c.fix:
            say(f"       Sugestão: {c.fix}")


# -- a copy already running ---------------------------------------------------------


def desktop_processes() -> list:
    """Running Ultron desktop apps (the watchdog and its child), not this launcher."""
    import psutil

    found, supervisors = [], []
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            argv = p.info['cmdline'] or []
            if not any(module in argv for module in ('ultron.desktop_watchdog', 'ultron.ultron_desktop')):
                continue
            # The supervisor has a distinct module name. Require its Python
            # executable or working directory to belong to this copy before
            # controlling its lifetime (Windows venvs also spawn a base VM).
            owns_python = bool(argv) and Path(argv[0]).resolve().is_relative_to(ROOT / '.venv')
            owns_cwd = not owns_python and os.path.normcase(p.cwd()) == os.path.normcase(str(ROOT))
            is_supervisor = 'ultron.desktop_watchdog' in argv and (owns_python or owns_cwd)
            cmd = " ".join(argv)
        except (psutil.Error, TypeError):
            continue
        if is_supervisor and p.pid != os.getpid():
            supervisors.append(p)
        elif "ultron.ultron_desktop" in cmd and (owns_python or owns_cwd) and p.pid != os.getpid():
            found.append(p)
    return supervisors + found


def listening_ports(ports: list[int], wait_s: float = 0.25) -> list[int]:
    """Which of these local ports something listens on. All are tried at once, and
    within wait_s: on Windows a closed port is refused only after about 2 seconds, so
    one by one 10 closed ports took over 20 seconds."""
    pending: dict[socket.socket, int] = {}
    found: list[int] = []
    try:
        for port in ports:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setblocking(False)
            pending[sock] = port
            sock.connect_ex(("127.0.0.1", port))
        deadline = time.monotonic() + wait_s
        while pending and (left_s := deadline - time.monotonic()) > 0:
            _, writable, failed = select.select(
                [], list(pending), list(pending), left_s
            )
            for sock in set(writable) | set(failed):
                if sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == 0:
                    found.append(pending[sock])
                del pending[sock]
                sock.close()
    finally:
        for sock in pending:
            sock.close()
    return sorted(found)


def server_up(port: int = 8000) -> bool:
    # The app moves to the next port when one is taken; only listening ones are asked.
    for p in listening_ports(list(range(port, port + 10))):
        try:
            r = httpx.get(f"http://127.0.0.1:{p}/v1/speech/health", timeout=2)
            if "available" in r.json():
                return True
        except (httpx.HTTPError, ValueError, TypeError):
            continue
    return False


def wait_for_start(procs: list) -> bool:
    """A copy that is still starting: wait until its server answers (True), until it
    exits, or until it has had START_TIMEOUT_S since it started (False). A second
    double-click must never stop a start that is going well."""
    import psutil

    try:
        started = min(p.create_time() for p in procs)
    except (psutil.Error, ValueError):
        return False
    if time.time() - started < START_TIMEOUT_S:
        say("Aguardando a outra janela do Jarvis iniciar...")
    while time.time() - started < START_TIMEOUT_S:
        if server_up():
            return True
        if not any(p.is_running() for p in procs):
            return False
        time.sleep(1)
    return server_up()


def stop(procs: list) -> None:
    import psutil

    for p in procs:
        try:
            children = p.children(recursive=True)
            # Stop the supervisor first; otherwise stopping its child can race
            # the automatic three-second restart policy.
            p.terminate()
            for c in children:
                c.terminate()
        except psutil.Error:
            pass
    psutil.wait_procs(procs, timeout=10)


# -- start and follow ---------------------------------------------------------------


def start_app() -> subprocess.Popen:
    exe = Path(sys.executable).with_name("pythonw.exe")
    if not exe.exists():
        exe = Path(sys.executable)
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    return subprocess.Popen(
        [str(exe), "-m", "ultron.desktop_watchdog", "--open"],
        cwd=ROOT,
        creationflags=flags,
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def new_lines(log: Path, offset: int) -> tuple[list[str], int]:
    try:
        with log.open("rb") as f:
            f.seek(offset)
            data = f.read()
    except OSError:
        return [], offset
    end = data.rfind(b"\n") + 1  # only whole lines; the rest is read next time
    text = data[:end].decode("utf-8", "replace")
    return text.splitlines(), offset + end


def follow(proc: subprocess.Popen, log: Path, offset: int) -> bool:
    """Show the app's progress until it is up (True) or has failed (False)."""
    port, up_at, start, ears = 8000, 0.0, time.time(), False
    while True:
        lines, offset = new_lines(log, offset)
        for line in lines:
            m = _LINE.match(line)
            if not m:
                continue
            level, msg = m["level"], m["msg"]
            if ports := _PORTS.search(msg):
                port = int(ports[1])
                say(f"  Portas ocupadas. Usando {port} e {ports[2]}")
            elif msg in _PROGRESS:
                say(f"  {_PROGRESS[msg]}")
            elif level in ("WARNING", "ERROR", "CRITICAL"):
                say(f"  [{'!' if level == 'WARNING' else 'X'}] {msg}")
            ears = ears or msg == "Ears ready"
            if level in ("ERROR", "CRITICAL") and msg.startswith(_FAILED):
                return False
        if proc.poll() is not None:
            say(f"  [X] O Jarvis parou (código {proc.returncode}).")
            return False
        now = time.time()
        if not up_at and server_up(port):
            up_at = now
            say("  Servidor do Jarvis pronto.")
        if up_at and ears:
            return True
        if up_at and now - up_at > EARS_GRACE_S:
            say("  [!] O microfone ainda está carregando. O Jarvis está ativo.")
            return True
        if now - start > START_TIMEOUT_S:
            say(f"  [X] O Jarvis não iniciou em {START_TIMEOUT_S // 60} minutos.")
            return False
        time.sleep(0.5)


def show_log_tail(log: Path, offset: int) -> None:
    lines, _ = new_lines(log, offset)
    if lines:
        say("")
        say(f"Últimas linhas de {log}:")
        for line in lines[-15:]:
            say(f"  {line}")


# -- main ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="Iniciar Jarvis.cmd")
    ap.add_argument(
        "--setup", action="store_true", help="configurar o Jarvis novamente"
    )
    ap.add_argument("--no-start", action="store_true", help="somente configuração e diagnóstico")
    ap.add_argument("--advanced", action="store_true", help="configuração avançada de IA e integrações")
    args = ap.parse_args(argv)

    say("Jarvis")
    say("------")
    interactive = sys.stdin is not None and sys.stdin.isatty()
    try:
        first_run.ensure(force=args.setup or args.advanced, interactive=interactive,
                         say=say, desktop=not args.advanced)
    except OSError as e:
        say(f"[X] Erro ao salvar as configurações: {e}")
        return 1

    keys = first_run.read_keys()
    say("")
    say("Verificando...")
    report(check_ai(keys) + check_local(keys) + check_install())
    if args.no_start:
        return 0

    say("")
    running = desktop_processes()
    if running and (server_up() or wait_for_start(running)):
        say("O Jarvis já está ativo. Abrindo o painel.")
        start_app()  # a second copy only brings the window to the front
        return 0
    running = desktop_processes()  # one that was starting may have exited meanwhile
    if running:
        say("[!] Há uma instância do Jarvis sem servidor ativo.")
        say("    Encerre essa instância antes de abrir o Jarvis.")
        if not interactive or not first_run._yes(input, "Encerrar agora?", False):
            say(
                "    Encerre pelo ícone perto do relógio e abra novamente."
            )
            return 1
        stop(running)
        if desktop_processes():
            say(
                "[X] Não foi possível encerrar. Verifique o processo do Jarvis no Gerenciador de Tarefas."
            )
            return 1
        say("  Encerrado.")

    log = get_config_dir() / "desktop.log"
    offset = log.stat().st_size if log.exists() else 0
    say("Iniciando o Jarvis. A primeira abertura pode demorar um minuto...")
    try:
        proc = start_app()
    except OSError as e:
        say(f"[X] Erro ao iniciar o Jarvis: {e}")
        return 1
    if not follow(proc, log, offset):
        show_log_tail(log, offset)
        say("")
        say("O Jarvis não iniciou. Consulte os registros desktop.log e")
        say(f"desktop-services.log em {get_config_dir()}.")
        return 1
    say("")
    say('[OK] Jarvis em execução. Diga "Olá, Jarvis" ou clique na esfera.')
    say("     Para encerrar, use o menu do Jarvis ou o ícone perto do relógio.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Install this checkout of Jarvis on Windows without changing another copy."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen3.5:2b"


def step(message):
    print(f"\n  {message}", flush=True)


def run(*args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=True)


def ensure_program(name, package, folders, prepare):
    exe = shutil.which(name)
    if exe:
        return exe
    if prepare or not shutil.which("winget"):
        raise RuntimeError(f"Instale {package} e abra o instalador novamente.")
    step(f"Instalando {package} com o WinGet...")
    run("winget", "install", "--exact", "--id", package, "--source", "winget")
    os.environ["PATH"] = os.pathsep.join([*map(str, folders), os.environ["PATH"]])
    exe = shutil.which(name)
    if not exe:
        raise RuntimeError(f"Reabra o instalador para carregar o caminho de {name}.")
    return exe


def ensure_model(ollama):
    for attempt in range(31):
        result = subprocess.run([ollama, "list"], capture_output=True, timeout=15)
        if result.returncode == 0:
            if not any(line.split()[:1] == [MODEL.encode()] for line in result.stdout.splitlines()):
                step(f"Baixando o modelo local {MODEL}. O download pode levar alguns minutos.")
                run(ollama, "pull", MODEL)
            return
        if attempt == 1:
            subprocess.Popen([ollama, "serve"], creationflags=subprocess.CREATE_NO_WINDOW,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
    raise RuntimeError("Abra o Ollama e repita a instalação.")


def main():
    parser = argparse.ArgumentParser(description="Instalar Jarvis nesta pasta")
    parser.add_argument("--preparar", action="store_true", help="Somente preparar Python e interface")
    prepare = parser.parse_args().preparar
    if sys.platform != "win32":
        raise RuntimeError("Este instalador é para Windows.")
    if not (ROOT / "pyproject.toml").is_file() or not (ROOT / "frontend/package-lock.json").is_file():
        raise RuntimeError("Extraia todos os arquivos do ZIP do Jarvis antes de instalar.")
    # uv run may supply an outer environment. Always use the checkout's own venv.
    os.environ.pop("VIRTUAL_ENV", None)
    os.environ["UV_PROJECT_ENVIRONMENT"] = str(ROOT / ".venv")
    node_dir = Path(os.environ["ProgramFiles"]) / "nodejs"
    node = ensure_program("node.exe", "OpenJS.NodeJS.LTS", [node_dir], prepare)
    version = subprocess.check_output([node, "-p", "process.versions.node"], text=True)
    if tuple(map(int, version.strip().split("."))) < (22, 22, 0):
        raise RuntimeError("Atualize o Node.js para 22.22 ou superior em https://nodejs.org.")
    npx = shutil.which("npx.cmd")
    if not npx:
        raise RuntimeError("Reinstale o Node.js com o npm e o npx.")
    step("1/3 · Preparando Python e os recursos de voz")
    run("uv", "sync", "--locked", "--python", "3.12", "--extra", "desktop",
        "--extra", "voice", "--extra", "ultron-desktop", "--extra", "browser")
    python = ROOT / ".venv/Scripts/python.exe"
    run(python, "-c", "import tkinter, soundfile, sounddevice, ultron.launcher, ultron.welcome_brief, ultron.ultron_desktop")
    step("2/3 · Montando o painel do Jarvis")
    for action in [("ci", "--no-audit", "--no-fund"), ("run", "build")]:
        run(npx, "-y", "npm@11.19.0", *action, cwd=ROOT / "frontend")
    if not (ROOT / "src/ultron/server/static/index.html").is_file():
        raise RuntimeError("A interface não foi gerada.")
    if prepare:
        step("Ambiente e painel prontos. Nenhum aplicativo foi aberto.")
        return
    step("3/3 · Verificando o Ollama")
    ollama = ensure_program("ollama.exe", "Ollama.Ollama",
                            [Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama"], False)
    ensure_model(ollama)
    step("Tudo pronto. Use Abrir Jarvis.vbs nas próximas vezes. Para mudar seu perfil, abra Configurar Jarvis.cmd.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
        sys.exit(f"Não foi possível concluir a instalação. {exc}")

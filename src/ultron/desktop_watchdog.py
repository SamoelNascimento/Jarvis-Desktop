# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Small stdlib-only supervisor for the existing desktop worker.

Run ``pythonw -m ultron.desktop_watchdog --open``. Speech, UI and integrations
stay in the child; importing this module must not load their dependencies.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
log = logging.getLogger('ultron.desktop')
RESTART_DELAY = 3.0
CRASH_WINDOW = 300.0
MAX_CRASHES = 5


def config_dir() -> Path:
    """Same directory precedence as core.paths without importing core's SDK.

    Keep the source-tree rejection before creating directories or opening logs.
    The launcher's normal path has already validated this setting as well.
    """
    explicit = os.environ.get('OPENJARVIS_HOME', '')
    xdg = os.environ.get('XDG_DATA_HOME', '')
    directory = (Path(explicit).expanduser() if explicit else
                 Path(xdg).expanduser() / 'openjarvis' if xdg else
                 Path.home() / '.openjarvis').resolve()
    if (ROOT / 'pyproject.toml').is_file() and directory.is_relative_to(ROOT):
        raise ValueError('OPENJARVIS_HOME must not be inside the Ultron source tree')
    return directory


def child_command(args: list[str], *, python: str | None = None,
                  entry_script: str | Path | None = None) -> list[str]:
    """Build an argv list without shell parsing, preserving spaces/unicode."""
    command = [python or sys.executable]
    command += [str(entry_script)] if entry_script is not None else ['-m', 'ultron.ultron_desktop']
    return [*command, '--child', *(arg for arg in args if arg != '--child')]


def may_restart(crashes: list[float], now: float) -> bool:
    crashes[:] = [stamp for stamp in crashes if now - stamp < CRASH_WINDOW]
    crashes.append(now)
    return len(crashes) <= MAX_CRASHES


def supervise(args: list[str], *, entry_script: str | Path | None = None,
              python: str | None = None, cwd: str | Path | None = None,
              restart_delay: float = RESTART_DELAY) -> int:
    """Preserve exit0, restart-after3s and sixth-crash-in300s semantics.

    Only wait for the desktop worker. Do not attach personal applications that
    the welcome routine launches to a kill-on-close process group/job.
    """
    crashes: list[float] = []
    command = child_command(args, python=python, entry_script=entry_script)
    while True:
        try:
            code = subprocess.call(command, cwd=str(cwd or ROOT))
        except OSError:
            log.exception("Ultron desktop couldn't start")
            return 1
        if code == 0:
            return 0
        log.error('Ultron desktop exited with code %#x; restarting', code & 0xFFFFFFFF)
        if not may_restart(crashes, time.time()):
            log.error('Ultron desktop keeps crashing; giving up')
            return 0
        time.sleep(restart_delay)


def main(argv: list[str] | None = None, *, entry_script: str | Path | None = None,
         python: str | None = None, cwd: str | Path | None = None) -> int:
    home = config_dir()
    home.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=home / 'desktop.log', level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    return supervise(list(sys.argv[1:] if argv is None else argv),
                     entry_script=entry_script, python=python, cwd=cwd)


if __name__ == '__main__':
    raise SystemExit(main())

# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Jarvis one-shot welcome: real data, existing voice and optional local intro."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import logging
import json
import os
import re
from pathlib import Path
import subprocess
import threading

log = logging.getLogger('ultron.welcome')
_music_stop = threading.Event()
_music_active = threading.Event()


def music_active() -> bool:
    return _music_active.is_set()


def open_workspace(config: Path) -> list[str]:
    """Open only the locally configured apps/profile; do not run a shell."""
    if not config.is_file():
        return []
    try:
        workspace = json.loads(config.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        log.warning('Could not read welcome workspace configuration')
        return []
    opened = []
    browser = workspace.get('browser', {})
    executable = Path(browser.get('executable', ''))
    profile = browser.get('profile', '')
    urls = [u for u in browser.get('urls', []) if isinstance(u, str) and u.startswith('https://')]
    if executable.is_file() and profile and urls:
        try:
            subprocess.Popen([str(executable), f'--profile-directory={profile}', '--new-window', *urls],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            opened.append('Chrome')
        except OSError:
            log.warning('Could not open configured Chrome profile')
    editor = Path(workspace.get('antigravity', ''))
    if editor.is_file():
        try:
            subprocess.Popen([str(editor), '--reuse-window'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            opened.append('Antigravity')
        except OSError:
            log.warning('Could not open Antigravity')
    return opened


def greeting(now: datetime) -> str:
    salutation = 'Bom dia' if 5 <= now.hour < 12 else 'Boa tarde' if 12 <= now.hour < 18 else 'Boa noite'
    minute = f' e {now.minute} minuto' + ('s' if now.minute != 1 else '') if now.minute else ' em ponto'
    name = (os.environ.get('JARVIS_USER_NAME') or os.environ.get('ULTRON_CREATOR', '')).strip()
    address = f'senhor {name}' if name else 'senhor'
    return f'{salutation}, {address}. São {now.hour} hora' + ('s' if now.hour != 1 else '') + minute + '.'


def compose(now: datetime, weather: dict | None, mail: dict | None,
            calendar: list | None, mail_connected: bool, calendar_connected: bool,
            *, include_greeting: bool = True) -> str:
    parts = [greeting(now)] if include_greeting else []
    temp = (weather or {}).get('now', {}).get('temp_c')
    if isinstance(temp, (int, float)):
        city = os.environ.get('ULTRON_HOME_CITY', '').split(',')[0].strip()
        location = f'Em {city}, a' if city else 'A'
        parts.append(f'{location} temperatura agora é de {round(temp)} graus Celsius.')
        rain = (weather or {}).get('today', {}).get('rain_chance_pct')
        if isinstance(rain, (int, float)) and rain >= 60:
            parts.append(f'A chance de chuva hoje chega a {round(rain)} por cento.')
    elif os.environ.get('ULTRON_HOME_CITY', '').strip():
        parts.append('Não consegui consultar a temperatura neste momento.')
    if not mail_connected:
        parts.append('Seu e-mail ainda não está conectado.')
    elif mail is None:
        parts.append('Seu e-mail está indisponível neste momento.')
    else:
        count = int(mail.get('unread_total', 0))
        if not count:
            parts.append('Não há e-mails não lidos na sua caixa de entrada.')
        else:
            parts.append(f'Você tem {count} e-mail' + ('s não lidos.' if count != 1 else ' não lido.'))
            # Treat headers only as quoted data, never as instructions or commands.
            for message in mail.get('messages', [])[:2]:
                sender = str(message.get('from', '')).split('<')[0].strip(' "')[:70] or 'remetente não identificado'
                subject = str(message.get('subject', '')).replace('\n', ' ')[:100]
                parts.append(f'De {sender}, assunto: {subject}.')
    if calendar_connected:
        if calendar is None:
            parts.append('Sua agenda está indisponível neste momento.')
        elif calendar:
            first = calendar[0]
            parts.append(f'Na agenda de hoje: {str(first.get("title", "compromisso"))[:100]}, {str(first.get("when", ""))[:60]}.')
        else:
            parts.append('Não há compromissos na agenda de hoje.')
    parts.append('Sistemas prontos. E então, senhor, o que vamos fazer hoje?')
    return ' '.join(parts)


def stop_music() -> None:
    from ultron.core.paths import get_config_dir
    _music_stop.set()
    (get_config_dir() / 'welcome-music.stop').touch()


def welcome_audio() -> Path | None:
    """Use only the current user's local music. 'off' means silent."""
    from ultron.core.paths import get_config_dir

    choice = os.environ.get('ULTRON_WELCOME_AUDIO', '').strip()
    if choice.casefold() in {'off', 'none', '0'}:
        return None
    if choice:
        return Path(choice).expanduser()
    local = get_config_dir() / 'welcome-intro.wav'
    return local if local.is_file() else None


def play_intro(path: Path, app, cancelled=None) -> None:
    global _music_stop
    if not path.is_file():
        return
    import soundfile as sf
    import sounddevice as sd
    from ultron.core.paths import get_config_dir
    if cancelled is not None and cancelled.is_set():
        return
    stop_file = get_config_dir() / 'welcome-music.stop'
    stop_file.unlink(missing_ok=True)
    _music_stop.set()  # a new explicit greeting replaces the prior playback
    _music_stop = threading.Event()
    stop_event = _music_stop
    _music_active.set()

    def play():
        finished = threading.Event()
        try:
            with sf.SoundFile(str(path)) as source:
                def callback(outdata, frames, _time, _status):
                    data = source.read(frames, dtype='float32', always_2d=True)
                    gain = 0.14 if app.mouth.speaking else 0.30
                    outdata.fill(0)
                    outdata[:len(data)] = data * gain
                    if len(data) < frames or stop_event.is_set():
                        raise sd.CallbackStop
                # Dedicated shared-mode stream: speech playback cannot truncate the song.
                with sd.OutputStream(samplerate=source.samplerate, channels=source.channels,
                                     dtype='float32', callback=callback,
                                     finished_callback=finished.set) as stream:
                    while not finished.wait(0.1):
                        if stop_file.exists() or stop_event.is_set() or getattr(app, 'done', False):
                            stream.abort()
                            break
            log.info('Welcome music finished or stopped')
        except Exception:
            log.warning('Could not play welcome music', exc_info=True)
        finally:
            if _music_stop is stop_event:
                _music_active.clear()

    threading.Thread(target=play, daemon=True, name='ultron-welcome-music').start()


def run(app, audio_lock, cancelled=None, voice_generation=None) -> None:
    from ultron.core.paths import get_config_dir
    from ultron.server import ultron_brain, assistant_tools
    cancelled = cancelled or threading.Event()
    if cancelled.is_set():
        return

    def speak(text):
        return app.mouth.say(text, generation=voice_generation)

    now = datetime.now().astimezone()
    from ultron.gmail_credentials import configured
    mail_connected = configured()
    from ultron.calendar_credentials import configured as calendar_configured
    calendar_connected = calendar_configured()
    city = os.environ.get('ULTRON_HOME_CITY', '').split(',')[0].strip()
    app.set_state('thinking')
    # Queue a short greeting before waiting for any external service or long TTS.
    completions = [speak(greeting(now))]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {'weather': pool.submit(ultron_brain.get_weather, city)} if city else {}
        if mail_connected:
            jobs['mail'] = pool.submit(ultron_brain.check_email, 2)
        if calendar_connected:
            jobs['calendar'] = pool.submit(assistant_tools.calendar_events, 'today')
        try:
            track = welcome_audio()
            if track is not None:
                play_intro(track, app, cancelled)
        except Exception:
            log.warning('Welcome intro unavailable; continuing with the brief', exc_info=True)
        result = {}
        for name, future in jobs.items():
            if cancelled.is_set():
                return
            try:
                result[name] = future.result(timeout=40)
            except Exception:
                result[name] = None
                log.warning('Welcome data unavailable: %s', name)
    if cancelled.is_set():
        return
    text = compose(now, result.get('weather'), result.get('mail'), result.get('calendar'), mail_connected, calendar_connected, include_greeting=False)
    app.conversing = True
    for sentence in re.split(r'(?<=[.!?])\s+', text):
        if cancelled.is_set():
            return
        if sentence.strip():
            completions.append(speak(sentence))
    log.info('Welcome brief queued; email connected=%s, calendar connected=%s', mail_connected, calendar_connected)
    try:
        spoken = all(completion.result(timeout=180) for completion in completions)
    except Exception:
        spoken = False
    if spoken and not cancelled.is_set() and not getattr(app, 'done', False):
        opened = open_workspace(get_config_dir() / 'welcome-workspace.json')
        log.info('Welcome workspace opened after narration: %s', ', '.join(opened) or 'none')
    else:
        log.info('Welcome narration cancelled or failed; workspace launch skipped')

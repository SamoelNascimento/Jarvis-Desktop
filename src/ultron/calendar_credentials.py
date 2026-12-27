# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Read-only Google Calendar feed, protected for this Windows user."""
import base64
import json
import os
from urllib.parse import urlsplit
from ultron.core.paths import get_config_dir
from ultron.gmail_credentials import _dpapi


def valid_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == 'https' and parsed.netloc == 'calendar.google.com'
                and parsed.path.startswith('/calendar/ical/')
                and '/private-' in parsed.path and parsed.path.endswith('.ics')
                and not parsed.query and not parsed.fragment)
    except ValueError:
        return False


def save(url: str) -> None:
    if not valid_url(url):
        raise ValueError('Use o endereço secreto iCal da sua agenda Google.')
    path = get_config_dir() / 'calendar-protected.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps({'dpapi': base64.b64encode(_dpapi(url.encode('utf-8'), True)).decode('ascii')}), encoding='utf-8')
    os.replace(temporary, path)


def load() -> str:
    path = get_config_dir() / 'calendar-protected.json'
    if path.is_file():
        value = json.loads(path.read_text(encoding='utf-8'))
        return _dpapi(base64.b64decode(value['dpapi']), False).decode('utf-8')
    return os.environ.get('GOOGLE_CALENDAR_ICS', '').strip()


def configured() -> bool:
    return (get_config_dir() / 'calendar-protected.json').is_file() or bool(os.environ.get('GOOGLE_CALENDAR_ICS'))

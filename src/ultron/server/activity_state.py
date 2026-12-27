# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Short-lived desktop status, carried by the existing events heartbeat."""
import threading
import time

_LOCK = threading.Lock()
_STATE = {'at': 0.0, 'routine': False, 'speaking': False, 'music': False, 'cancelling': False}

def report(*, routine, speaking, music):
    with _LOCK:
        _STATE.update(at=time.time(), routine=bool(routine), speaking=bool(speaking), music=bool(music))
        if not (routine or speaking or music):
            _STATE['cancelling'] = False

def request_cancel():
    with _LOCK:
        _STATE['cancelling'] = True

def current():
    with _LOCK:
        value = dict(_STATE)
    online = time.time() - value.pop('at') < 10
    if not online:
        return {'online': False, 'routine': False, 'speaking': False, 'music': False, 'cancelling': False}
    return {'online': True, **value}

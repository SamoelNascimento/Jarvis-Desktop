# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""One-way native dock microphone command, shared with an already-open HUD."""
import json
import math
import time
from ultron.core.paths import get_config_dir


def read_command():
    try:
        data=json.loads((get_config_dir()/'dock-microphone.json').read_text(encoding='utf-8'))
        if type(data.get('enabled')) is bool and isinstance(data.get('at'),(float,int)) and math.isfinite(data['at']) and data['at']>0:
            return {'enabled':data['enabled'],'at':data['at']}
    except (OSError,ValueError,TypeError,AttributeError):
        pass
    return None


def write_command(enabled: bool):
    folder=get_config_dir();folder.mkdir(parents=True,exist_ok=True)
    target=folder/'dock-microphone.json';temporary=target.with_suffix('.tmp')
    data={'enabled':bool(enabled),'at':time.time()}
    try:
        temporary.write_text(json.dumps(data),encoding='utf-8')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return data

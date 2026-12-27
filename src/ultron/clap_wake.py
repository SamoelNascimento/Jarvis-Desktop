# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Two sharp claps, armed once per Windows boot; never an action approval."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np


def boot_key() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                r'SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters') as key:
            return f"windows-{winreg.QueryValueEx(key, 'BootId')[0]}"
    except (ImportError, OSError):
        import psutil
        return f"boot-{round(psutil.boot_time())}"


def clap_pair(levels: list[tuple[float, float]], noise: float) -> bool:
    """Classify 10 ms RMS/peak features. Reject single hits and sustained sound."""
    threshold = max(0.025, noise * 4)
    pulses: list[tuple[int, int, float, float]] = []
    start = None
    highest = crest = 0.0
    for i, (rms, peak) in enumerate(levels):
        if rms >= threshold:
            if start is None:
                start = i
            highest = max(highest, peak)
            crest = max(crest, peak / max(rms, 1e-9))
        elif start is not None:
            pulses.append((start, i, highest, crest))
            start, highest, crest = None, 0.0, 0.0
    # An unfinished pulse or extra loud syllables do not count as two claps.
    if start is not None or len(pulses) != 2:
        return False
    a, b = pulses
    return (
        all(1 <= end - begin <= 12 and peak >= 0.12 and ratio >= 2.5
            for begin, end, peak, ratio in pulses)
        and 16 <= b[0] - a[0] <= 50
        and max(a[2], b[2]) / min(a[2], b[2]) <= 6
        and len(levels) - b[1] >= 3
    )


class OncePerBoot:
    def __init__(self, marker: Path, boot: str | None = None):
        self.marker = marker
        self.boot = boot or boot_key()
        try:
            self.armed = json.loads(marker.read_text(encoding='utf-8')).get('boot') != self.boot
        except FileNotFoundError:
            self.armed = True
        except (OSError, ValueError, AttributeError):
            self.armed = False  # damaged state must not repeatedly rearm the mic

    def consume(self) -> bool:
        if not self.armed:
            return False
        self.armed = False
        self.marker.parent.mkdir(parents=True, exist_ok=True)
        temp = self.marker.with_suffix('.tmp')
        temp.write_text(json.dumps({'boot': self.boot}), encoding='utf-8')
        os.replace(temp, self.marker)
        return True

    def detected(self, samples: np.ndarray, rate: int, noise: float) -> bool:
        if not self.armed:
            return False
        size = max(1, rate // 100)
        audio = samples.astype(np.float32) / 32768.0
        count = len(audio) // size
        if count < 20:
            return False
        frames = audio[:count * size].reshape(count, size)
        rms = np.sqrt(np.mean(frames ** 2, axis=1))
        peaks = np.max(np.abs(frames), axis=1)
        return clap_pair(list(zip(rms.tolist(), peaks.tolist())), noise / 32768.0)

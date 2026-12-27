"""Check the desktop playback path without opening a physical audio device."""
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from ultron import first_run, welcome_brief as brief


def test_audio_options(monkeypatch, tmp_path):
    track = tmp_path / "my track.mp3"
    monkeypatch.setenv("ULTRON_WELCOME_AUDIO", str(track))
    assert brief.welcome_audio() == track
    monkeypatch.setenv("ULTRON_WELCOME_AUDIO", "off")
    assert brief.welcome_audio() is None


def test_default_model_is_local():
    answer = first_run._pick(lambda prompt: "", lambda message: None, "")
    assert not answer.provider and not answer.omniroute


@pytest.mark.parametrize("interrupt", [False, True])
def test_track_stream(monkeypatch, interrupt, tmp_path):
    sf = pytest.importorskip("soundfile")
    sd = pytest.importorskip("sounddevice")
    track = tmp_path / "sample.wav"
    # Deterministic test data only. No real audio leaves the fake stream.
    samples = np.random.default_rng(11).uniform(-0.5, 0.5, (85431, 2))
    sf.write(str(track), samples, 44100)
    monkeypatch.setenv("ULTRON_WELCOME_AUDIO", str(track))
    assert brief.welcome_audio() == track
    info = sf.info(str(track))
    app = SimpleNamespace(mouth=SimpleNamespace(speaking=False))
    completed = threading.Event()
    errors = []
    frames_read = []

    class FakeOutput:
        def __init__(self, *, callback, finished_callback, **kwargs):
            self.callback = callback
            self.finish = finished_callback

        def __enter__(self):
            try:
                with sf.SoundFile(str(track)) as reference:
                    while True:
                        speaking = len(frames_read) % 2 == 1
                        app.mouth.speaking = speaking
                        if interrupt and len(frames_read) == 3:
                            brief.stop_music()
                        expected = reference.read(8192, dtype="float32", always_2d=True)
                        out = np.empty((8192, info.channels), np.float32)
                        end = False
                        try:
                            self.callback(out, 8192, None, None)
                        except sd.CallbackStop:
                            end = True
                        assert np.array_equal(out[:len(expected)], expected * (0.14 if speaking else 0.30))
                        assert not out[len(expected):].any()
                        frames_read.append(len(expected))
                        if end:
                            if not interrupt:
                                assert not len(reference.read(1)), "Audio remains after the final block"
                            break
                        assert len(expected) > 0
            except Exception as error:
                errors.append(error)
            finally:
                self.finish()
            return self

        def __exit__(self, *_):
            completed.set()

    monkeypatch.setattr(sd, "OutputStream", FakeOutput)
    brief.play_intro(track, app)
    assert completed.wait(20)
    if errors:
        raise errors[0]
    if interrupt:
        assert sum(frames_read) == 4 * 8192
    else:
        assert sum(frames_read) == info.frames
    deadline = time.monotonic() + 2
    while brief.music_active() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not brief.music_active()

def test_empty_profile_needs_no_music(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path))
    monkeypatch.delenv("ULTRON_WELCOME_AUDIO", raising=False)
    assert brief.welcome_audio() is None

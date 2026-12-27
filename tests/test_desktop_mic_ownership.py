# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
from ultron.ultron_desktop import desktop_capture_mode

def test_hud_cannot_disable_local_greeting():
    assert desktop_capture_mode(True,True,False)=='wake_only'

def test_setup_and_explicit_mute_still_pause():
    assert desktop_capture_mode(True,True,True)=='paused'
    assert desktop_capture_mode(False,True,False)=='paused'
    assert desktop_capture_mode(False,False,False)=='paused'

def test_desktop_owns_general_commands_when_hud_off():
    assert desktop_capture_mode(True,False,False)=='full'


import numpy as np
import pytest
from types import SimpleNamespace
from unittest.mock import Mock
from ultron import ultron_desktop

@pytest.mark.parametrize('phrase,verified,starts', [('Olá Jarvis',True,True),('Olá Jarvis',False,False),('Jarvis abra calculadora',True,False)])
def test_hud_wake_only_never_duplicates_general_commands(monkeypatch,tmp_path,phrase,verified,starts):
    app=SimpleNamespace(s={'listening':True,'follow_up_s':8},mouth=SimpleNamespace(speaking=False,last_spoke=0),conversing=False,hud_listening=True,hud_voice_setup=False,voice_welcome_ready=Mock(return_value=True),start_welcome=Mock(return_value=True),set_state=Mock())
    ears=ultron_desktop.Ears(app)
    def burst(*args):
        ears.restart.set()
        return phrase
    stream=Mock()
    reads=0
    def read(_):
        nonlocal reads
        reads+=1
        if reads>=30:ears.restart.set()
        return np.full((1280,1),1500,np.int16),False
    stream.read.side_effect=read
    model=Mock()
    model.transcribe.return_value=([SimpleNamespace(text='Olá Jarvis',avg_logprob=-0.1,no_speech_prob=0.01)],None)
    general=Mock()
    monkeypatch.setenv('ULTRON_CLAP_ONCE','0')
    monkeypatch.setattr(ultron_desktop,'HOME_DIR',tmp_path)
    decoder=Mock(side_effect=burst)
    monkeypatch.setattr(ears,'burst_text',decoder)
    monkeypatch.setattr(ears,'_hear',general)
    monkeypatch.setattr(ultron_desktop.voice_id,'is_verified_owner',lambda audio:verified)
    monkeypatch.setattr(ultron_desktop,'open_hud',Mock())
    ears._loop(stream,Mock(),model)
    general.assert_not_called()
    assert app.start_welcome.called is starts
    assert decoder.called is verified
    if not verified:model.transcribe.assert_not_called()


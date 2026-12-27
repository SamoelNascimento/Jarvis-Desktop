# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
import numpy as np
import pytest
from ultron import voice_id

@pytest.mark.parametrize('value,expected', [(0.21,True),(0.23,True),(0.1,False),(None,False),(float('nan'),False)])
def test_short_greeting_calibration(monkeypatch,value,expected):
    monkeypatch.setattr(voice_id,'WELCOME_THRESHOLD',0.20)
    monkeypatch.setattr(voice_id,'THRESHOLD',0.30)
    monkeypatch.setattr(voice_id,'score',lambda audio,**kwargs:value)
    assert voice_id.is_verified_owner(np.zeros(16000)) is expected
    if value is not None and np.isfinite(value):
        assert voice_id.is_owner(np.zeros(16000)) is (value >= 0.30)

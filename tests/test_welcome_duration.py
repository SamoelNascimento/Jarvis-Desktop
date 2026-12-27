# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
import numpy as np
from ultron import voice_id

def test_click_does_not_hide_quiet_complete_phrase():
    audio=np.zeros(16000,dtype=np.float32)
    audio[3200:11200]=0.008
    audio[6400:6720]=0.9
    assert voice_id._speech_seconds(audio) < 0.35
    assert voice_id._welcome_speech_seconds(audio) >= 0.5

def test_click_and_hiss_do_not_become_a_phrase():
    audio=np.full(16000,0.0005,dtype=np.float32)
    audio[6400:6720]=0.9
    assert voice_id._welcome_speech_seconds(audio) < 0.35

def test_duration_is_not_authorization(monkeypatch):
    audio=np.full(8000,0.008,dtype=np.float32)
    monkeypatch.setattr(voice_id,'active',lambda:True)
    monkeypatch.setattr(voice_id,'embed',lambda clip:np.array([0.,1.]))
    monkeypatch.setattr(voice_id,'_owner',lambda:np.array([1.,0.]))
    monkeypatch.setattr(voice_id,'WELCOME_THRESHOLD',0.3)
    assert not voice_id.is_verified_owner(audio)


def test_trim_preserves_words_and_internal_pause():
    audio=np.zeros(32000,dtype=np.float32)
    audio[6400:12800]=0.01
    audio[16000:22400]=0.02
    trimmed=voice_id._welcome_voice_clip(audio)
    np.testing.assert_array_equal(trimmed,audio[5760:23040])

def test_short_greeting_embedding_uses_trimmed_clip_only(monkeypatch):
    audio=np.zeros(32000,dtype=np.float32)
    audio[6400:16000]=0.01
    seen=[]
    monkeypatch.setattr(voice_id,'active',lambda:True)
    monkeypatch.setattr(voice_id,'embed',lambda clip:seen.append(clip.copy()) or np.array([1.,0.]))
    monkeypatch.setattr(voice_id,'_owner',lambda:np.array([1.,0.]))
    assert voice_id.score(audio,min_seconds=voice_id.WELCOME_MIN_SECONDS)==1.0
    assert len(seen[0])<len(audio)


def test_low_volume_phrase_is_not_mistaken_for_silence():
    audio=np.full(24000,0.0005,dtype=np.float32)
    audio[6400:16000]=0.0015
    assert voice_id._welcome_speech_seconds(audio)>=0.55
    assert len(voice_id._welcome_voice_clip(audio))<len(audio)

def test_background_hiss_stays_below_duration_gate():
    audio=np.full(24000,0.0005,dtype=np.float32)
    assert voice_id._welcome_speech_seconds(audio)==0

# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
from ultron.ultron_desktop import wake_capture_levels

def test_quiet_mic_syllables_not_cut_at_old_floor():
    onset, release = wake_capture_levels(30,False)
    assert 220 > onset
    assert 120 > release
    assert release < onset

def test_room_noise_still_scales_trigger():
    onset,release = wake_capture_levels(200,False)
    assert onset == 600
    assert release == 360

def test_own_voice_echo_threshold_unchanged():
    assert wake_capture_levels(30,True)[0] == 500
    assert wake_capture_levels(200,True)[0] == 1200

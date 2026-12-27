# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
from ultron.server import activity_state as activity
from ultron.ultron_desktop import native_widget_visible

def test_status_covers_concurrent_music_routine_and_speech(monkeypatch):
    monkeypatch.setattr(activity.time,'time',lambda:100)
    activity.report(routine=True,speaking=False,music=True)
    status=activity.current()
    assert status['online'] and status['routine'] and status['music']
    assert not status['speaking']
    activity.request_cancel()
    assert activity.current()['cancelling']
    activity.report(routine=False,speaking=False,music=False)
    assert not activity.current()['cancelling']

def test_dead_desktop_does_not_leave_phantom_cancel_buttons(monkeypatch):
    monkeypatch.setattr(activity.time,'time',lambda:100)
    activity.report(routine=True,speaking=True,music=True)
    monkeypatch.setattr(activity.time,'time',lambda:111)
    assert not any(activity.current().values())

def test_native_orb_respects_preference_and_main_window():
    assert native_widget_visible(True,False)
    assert not native_widget_visible(True,True)
    assert not native_widget_visible(False,False)
    assert not native_widget_visible(False,True)

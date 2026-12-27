# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
import threading
from types import SimpleNamespace
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from ultron import ultron_desktop, welcome_brief
from ultron.server import ultron_brain

def test_cancel_route_removes_pending_welcome_and_signals_desktop(monkeypatch,tmp_path):
    from ultron.core import paths
    monkeypatch.setattr(paths,'get_config_dir',lambda:tmp_path)
    monkeypatch.setattr(ultron_brain,'_check',lambda *a,**kw:None)
    stopped=Mock()
    monkeypatch.setattr(welcome_brief,'stop_music',stopped)
    pending=tmp_path/'welcome-test.request'
    pending.touch()
    app=FastAPI();app.include_router(ultron_brain.ultron_router)
    with TestClient(app) as client:
        response=client.post('/v1/ultron/activity/cancel',json={})
    assert response.json()=={'requested':True}
    assert not pending.exists()
    assert float((tmp_path/'activity-cancel.request').read_text())>0
    stopped.assert_called_once()

def test_desktop_cancel_stops_output_without_quitting(monkeypatch):
    stopped=Mock()
    monkeypatch.setattr(welcome_brief,'stop_music',stopped)
    app=object.__new__(ultron_desktop.UltronApp)
    app.welcome_lock=threading.Lock()
    app.welcome_cancel=threading.Event()
    previous=app.welcome_cancel
    app.welcome_running=threading.Event()
    app.welcome_running.set()
    app.mouth=SimpleNamespace(stop=Mock())
    app.done=False
    app.conversing=True
    app.cancel_activity()
    assert previous.is_set()
    assert not app.welcome_running.is_set()
    assert app.welcome_cancel is not previous
    assert not app.conversing
    assert app.done is False
    stopped.assert_called_once()
    app.mouth.stop.assert_called_once()


def test_cancel_during_narration_prevents_workspace_launch(monkeypatch):
    from concurrent.futures import Future
    from ultron import gmail_credentials, calendar_credentials
    cancelled=threading.Event()
    calls=[]
    def say(text,**kwargs):
        calls.append(text)
        if len(calls)==2:cancelled.set()
        done=Future();done.set_result(True)
        return done
    app=SimpleNamespace(mouth=SimpleNamespace(say=say),set_state=Mock(),done=False)
    monkeypatch.setattr(gmail_credentials,'configured',lambda:False)
    monkeypatch.setattr(calendar_credentials,'configured',lambda:False)
    monkeypatch.setattr(ultron_brain,'get_weather',lambda city:{})
    monkeypatch.setattr(welcome_brief,'play_intro',Mock())
    monkeypatch.setattr(welcome_brief,'compose',lambda *a,**kw:'Resumo final.')
    opened=Mock()
    monkeypatch.setattr(welcome_brief,'open_workspace',opened)
    welcome_brief.run(app,threading.Lock(),cancelled,0)
    assert len(calls)==2
    assert cancelled.is_set()
    opened.assert_not_called()

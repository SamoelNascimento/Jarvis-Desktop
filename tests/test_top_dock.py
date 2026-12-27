# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
from types import SimpleNamespace
from unittest.mock import Mock
import queue
import sys
import threading
import pytest
from ultron.top_dock import TopDock, dock_rect, dock_gesture, dock_status

@pytest.mark.parametrize('scale',[1,1.25,1.5,2,3])
@pytest.mark.parametrize('area',[(0,0,1920,1080),(-1920,-200,0,880),(1920,0,4480,1440),(0,0,320,480)])
@pytest.mark.parametrize('expanded',[True,False])
def test_dock_stays_on_selected_monitor(scale,area,expanded):
    for anchor in [-4,0,.5,1,3,float('nan'),'broken']:
        x,y,w,h=dock_rect(area,scale,expanded,anchor)
        assert area[0]<=x and x+w<=area[2]
        assert y==area[1] and y+h<=area[3]
        assert w>0 and h>0

def test_collapsed_robot_is_a_compact_top_edge_handle():
    assert dock_rect((0,0,1920,1080),1,False)==(925,0,70,44)
    assert dock_rect((0,0,1920,1080),1,True)==(718,0,484,68)

@pytest.mark.parametrize('dx,dy,expected',[(2,3,'click'),(0,25,'expand'),(0,-25,'collapse'),(40,3,'move'),(-40,3,'move')])
def test_click_pull_and_horizontal_move_are_distinct(dx,dy,expected):
    assert dock_gesture(dx,dy,False)==expected

def test_microphone_off_takes_priority_over_speech_state():
    assert dock_status('speaking',False)[0]=='Microfone pausado'
    assert 'Falando' in dock_status('speaking',True)[0]

@pytest.fixture(scope='module')
def native_root():
    if sys.platform!='win32':pytest.skip('native Windows widget')
    import tkinter as tk
    root=tk.Tk();root.withdraw()
    yield root
    root.destroy()

@pytest.fixture
def dock(native_root,monkeypatch):
    if sys.platform!='win32':pytest.skip('native Windows widget')
    from ultron import top_dock
    import tkinter as tk
    monkeypatch.setattr(tk,'Tk',lambda:native_root)
    class Harness(TopDock):
        def _pill_init(self,*args):pass
        def _pill_frame(self):pass
    app=SimpleNamespace(s={'widget':False,'listening':True},state='idle',done=False,pilot='',mouth=SimpleNamespace(stop=Mock()))
    actions={key:Mock() for key in ['open','brief','music','cancel','hide','quit']}
    widget=Harness(app,actions=actions,save=Mock(),hud_visible=lambda:False)
    widget.win.update_idletasks()
    yield widget
    widget.app.done=True
    for token in native_root.tk.call('after','info'):native_root.after_cancel(token)
    widget.win.destroy()

def test_native_panel_buttons_and_handle_geometry(dock):
    assert not dock.expanded
    dock._expand(True,animate=False);dock.win.update_idletasks()
    assert len(dock.buttons)==3
    assert dock.entry is not None
    dock._options()
    assert [b.cget('text').strip() for b in dock.extra_widgets]==['Abrir Jarvis','Resumo do dia','Parar música','Cancelar atividade','Fixar barra','Ocultar aba']
    dock._expand(False,animate=False);dock.win.update_idletasks()
    assert len(dock.buttons)==0
    assert int(dock.win.geometry().split('x')[1].split('+')[0])==round(44*dock.scale)

def test_microphone_toggle_is_reversible_and_does_not_open_apps(dock):
    dock._expand(True,animate=False)
    dock._action('mic')
    assert not dock.app.s['listening']
    dock.app.mouth.stop.assert_called_once()
    dock._action('mic')
    assert dock.app.s['listening']
    assert dock.save.call_count==2
    for action in dock.actions.values():action.assert_not_called()

def test_status_updates_keep_existing_buttons_and_focus_targets(dock):
    dock._expand(True,animate=False)
    before=[str(b) for b in dock.buttons]
    dock.app.state='speaking';dock._refresh_status()
    assert [str(b) for b in dock.buttons]==before
    dock.app.s['listening']=False;dock._refresh_status()
    assert dock.mic_button.cget('text')=='Ativar microfone'

def test_only_requested_action_runs_and_repeated_click_is_guarded(dock):
    entered=threading.Event();release=threading.Event()
    def cancel():entered.set();release.wait(2)
    dock.actions['cancel']=Mock(side_effect=cancel)
    dock._action('cancel');assert entered.wait(1)
    dock._action('cancel');release.set()
    for _ in range(100):
        if not dock.results.empty():break
        threading.Event().wait(.005)
    dock.actions['cancel'].assert_called_once()
    dock.actions['quit'].assert_not_called()
    dock.actions['brief'].assert_not_called()

def test_hide_collapses_and_keeps_show_preference_with_app(dock):
    dock._expand(True,animate=False);dock._pin()
    assert dock.pinned
    dock._action('hide')
    assert not dock.expanded
    dock.actions['hide'].assert_called_once()

def test_expansion_animation_finishes_without_continuous_redraw(dock):
    import time
    dock._expand(True)
    end=time.monotonic()+.3
    while time.monotonic()<end:dock.root.update();time.sleep(.005)
    assert dock.expanded and not dock.animating
    assert len(dock.buttons)==3
    dock._expand(False,animate=False)
    assert not dock.expanded

def test_horizontal_drag_keeps_grab_offset_instead_of_jumping(dock,monkeypatch):
    dock._expand(True,animate=False);dock.win.update_idletasks()
    start=dock.win.winfo_x();width=dock.win.winfo_width()
    center=start+width/2
    monkeypatch.setattr(dock,'_monitor',lambda point=None:(0,0,1920,1080))
    dock._down(SimpleNamespace(x_root=start+20,y_root=20))
    dock._drag(SimpleNamespace(x_root=start+60,y_root=20))
    dock._up(SimpleNamespace(x_root=start+60,y_root=20))
    assert dock.app.s['dock_anchor']==pytest.approx((center+40)/1920)
    dock.save.assert_called_once()

def test_leave_collapses_only_when_pointer_is_outside_and_unpinned(dock,monkeypatch):
    dock._expand(True,animate=False);dock.win.update_idletasks()
    pending=[]
    monkeypatch.setattr(dock.root,'after',lambda delay,callback:pending.append(callback) or 'test-timer')
    monkeypatch.setattr(dock.root,'after_cancel',lambda token:None)
    monkeypatch.setattr(dock.win,'winfo_pointerxy',lambda:(-9999,-9999))
    dock._pin();dock._leave();pending.pop()()
    assert dock.expanded
    dock._pin();dock._leave();pending.pop()()
    assert not dock.expanded


def test_production_widget_keeps_pilot_and_does_not_load_orb_atlas(native_root,monkeypatch):
    import tkinter as tk
    from ultron import ultron_desktop
    monkeypatch.setattr(tk,'Tk',lambda:native_root)
    monkeypatch.setattr(ultron_desktop,'orb_frames',Mock(side_effect=AssertionError('obsolete atlas must stay unloaded')))
    app=SimpleNamespace(s={'widget':False,'listening':True},state='idle',done=False,pilot='',pilot_info={'step':0,'since':0.,'took':0.},mouth=SimpleNamespace(stop=Mock()),icon=Mock(),start_welcome=Mock(),cancel_activity=Mock(),_stop_welcome_music=Mock(),toggle_widget=Mock(),quit=Mock())
    widget=ultron_desktop.Widget(app)
    try:
        assert not hasattr(widget,'frames') and not hasattr(widget,'pil')
        app.pilot='ready';widget._pill_frame();native_root.update_idletasks()
        assert widget.pill_shown
        assert widget.pill_width>0
        ultron_desktop.orb_frames.assert_not_called()
    finally:
        for token in native_root.tk.call('after','info'):native_root.after_cancel(token)
        widget.pill.destroy();widget.win.destroy()

def test_microphone_command_round_trip_and_invalid_data(tmp_path,monkeypatch):
    import json
    from ultron import dock_microphone
    monkeypatch.setattr(dock_microphone,'get_config_dir',lambda:tmp_path)
    assert dock_microphone.read_command() is None
    command=dock_microphone.write_command(False)
    assert command['enabled'] is False
    assert dock_microphone.read_command()==command
    assert not list(tmp_path.glob('*.tmp'))
    assert dock_microphone.write_command(True)['enabled'] is True
    for value in [{'enabled':'false','at':1},{'enabled':True,'at':float('nan')},[],{'enabled':False,'at':0}]:
        (tmp_path/'dock-microphone.json').write_text(json.dumps(value))
        assert dock_microphone.read_command() is None


def test_dock_microphone_callback_also_controls_open_hud(dock):
    callback=Mock()
    dock.actions['mic']=callback
    dock._action('mic');dock._action('mic')
    assert callback.call_args_list[0].args==(False,)
    assert callback.call_args_list[1].args==(True,)


def test_events_carries_native_microphone_command(tmp_path,monkeypatch):
    from ultron import dock_microphone
    from ultron.server import ultron_brain
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    monkeypatch.setattr(dock_microphone,'get_config_dir',lambda:tmp_path)
    monkeypatch.setattr(ultron_brain,'_check',lambda *a,**kw:None)
    command=dock_microphone.write_command(False)
    app=FastAPI();app.include_router(ultron_brain.ultron_router)
    with TestClient(app,base_url='http://127.0.0.1') as client:
        assert client.get('/v1/ultron/events?client=hud').json()['dock_mic']==command

def test_native_cancel_notification_does_not_cancel_a_future_routine(tmp_path,monkeypatch):
    from ultron.core import paths
    from ultron import welcome_brief
    from ultron.server import ultron_brain
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    monkeypatch.setattr(paths,'get_config_dir',lambda:tmp_path)
    monkeypatch.setattr(ultron_brain,'_check',lambda *a,**kw:None)
    monkeypatch.setattr(welcome_brief,'stop_music',Mock())
    app=FastAPI();app.include_router(ultron_brain.ultron_router)
    with TestClient(app,base_url='http://127.0.0.1') as client:
        response=client.post('/v1/ultron/activity/cancel?notify_desktop=false',json={})
        assert response.json()=={'requested':True}
        assert not (tmp_path/'activity-cancel.request').exists()

def test_robot_face_replaces_the_line_and_updates_without_rebuilding_buttons(dock):
    from ultron.robot_face import FacePose
    assert dock.robot is not None
    dock._expand(True,animate=False)
    before=[str(button) for button in dock.buttons]
    ids=(dock.robot.item,)
    old=[dock.canvas.coords(item) for item in ids]
    assert dock.robot.update(FacePose(.7,-.4,.15),True)
    assert [dock.canvas.coords(item) for item in ids]!=old
    assert before==[str(button) for button in dock.buttons]
    assert not dock.robot.update(FacePose(.7,-.4,.15),True)


def test_robot_animation_toggle_persists_without_affecting_microphone(dock):
    dock.menu.invoke(2)
    assert dock.app.s['dock_animations'] is False
    assert dock.app.s['listening'] is True
    dock.menu.invoke(2)
    assert dock.app.s['dock_animations'] is True

def test_slide_reveals_controls_and_collapse_cancels_opening(dock):
    dock._expand(True)
    assert dock.animating and dock.robot and len(dock.buttons)==3
    dock._expand(False,animate=False)
    assert not dock.animating and not dock.expanded and not dock.buttons
    dock.app.s['dock_animations']=False
    dock._expand(True)
    assert not dock.animating and len(dock.buttons)==3


def wait_for_quick_reply(dock):
    for _ in range(200):
        if not dock.answers.empty():
            dock._receive()
            return
        threading.Event().wait(.005)
    pytest.fail('The quick response never arrived')


def test_pill_submits_once_shows_reply_and_remembers_followup(dock):
    dock.actions['ask']=Mock(return_value='Boa noite, senhor.')
    dock._expand(True,animate=False)
    dock.draft.set('  Boa noite  ')
    dock._submit()
    dock.draft.set('Outra pergunta')
    dock._submit()
    wait_for_quick_reply(dock)
    assert dock.actions['ask'].call_count==1
    assert dock.draft.get()=='Outra pergunta'
    assert dock.reply=='Boa noite, senhor.'
    assert dock.history[0]=={'role':'user','content':'Boa noite'}
    dock._submit()
    wait_for_quick_reply(dock)
    assert len(dock.actions['ask'].call_args.args[0])==3
    dock._escape()
    assert dock.expanded and not dock.reply
    dock._escape()
    assert not dock.expanded


def test_pill_cancel_ignores_stale_answer(dock):
    dock.actions['ask']=Mock(return_value='Resposta antiga')
    dock._expand(True,animate=False)
    dock.draft.set('Meu pedido')
    dock._submit()
    dock._action('cancel')
    wait_for_quick_reply(dock)
    assert not dock.reply and not dock.history and 'ask' not in dock.pending


def test_draft_survives_options_reopen_and_mic(dock):
    dock._expand(True,animate=False)
    dock.draft.set('Amanhã, às oito')
    dock._options()
    dock._escape()
    dock._action('mic')
    dock._expand(False,animate=False)
    dock._expand(True,animate=False)
    assert dock.entry.get()=='Amanhã, às oito'
    assert not dock.more
    assert dock.canvas.itemcget(dock.send_button.item,'state')=='normal'


def test_failure_keeps_draft_and_does_not_resend(dock):
    dock.actions['ask']=Mock(side_effect=TimeoutError)
    dock._expand(True,animate=False)
    dock.draft.set('teste')
    dock._submit()
    wait_for_quick_reply(dock)
    assert dock.draft.get()=='teste'
    assert 'Confira' in dock.reply
    dock.actions['ask'].assert_called_once()


def test_compact_bar_uses_typed_route_and_separate_confirmation_scope(monkeypatch,native_root,tmp_path):
    import tkinter as tk
    from ultron import ultron_desktop
    monkeypatch.setattr(tk,'Tk',lambda:native_root)
    monkeypatch.setattr(ultron_desktop,'HOME_DIR',tmp_path)
    post=Mock()
    post.return_value.json.return_value={'text':'Teste local'}
    monkeypatch.setattr(ultron_desktop.httpx,'post',post)
    app=SimpleNamespace(s={'widget':False},state='idle',done=False,pilot='',pilot_info={'step':0,'since':0.,'took':0.},mouth=Mock(),
        icon=Mock(),start_welcome=Mock(),cancel_activity=Mock(),_stop_welcome_music=Mock(),
        toggle_widget=Mock(),quit=Mock())
    widget=ultron_desktop.Widget(app)
    try:
        assert widget.actions['ask']([{'role':'user','content':'Olá'}])=='Teste local'
        payload=post.call_args.kwargs['json']
        assert post.call_args.args[0].endswith('/v1/ultron/reply')
        assert payload['spoken'] is False and payload['conversation_id']=='quick-bar'
        assert payload['messages'][-1]['content']=='Olá'
        app.mouth.say.assert_not_called()
    finally:
        for token in native_root.tk.call('after','info'):native_root.after_cancel(token)
        widget.pill.destroy()
        widget.win.destroy()


def test_button_in_pill_sends_the_visible_draft_and_keeps_response_readable(dock):
    dock._expand(True,animate=False)
    dock.actions['ask']=Mock(return_value='Resposta curta.')
    dock.entry.insert(0,'Que horas são?')
    dock.send_button.invoke()
    wait_for_quick_reply(dock)
    short_height = dock.reply_height
    assert dock.reply=='Resposta curta.'
    assert short_height < 70
    assert dock.canvas.itemcget(dock.send_circle,'state')=='hidden'
    dock.actions['ask'].return_value='Mais informações. '*150
    dock.draft.set('Continue')
    dock.send_button.invoke()
    wait_for_quick_reply(dock)
    assert short_height < dock.reply_height < 142
    assert dock.extra_widgets[0].get('1.0','end-1c')==dock.reply
    dock._options()
    dock._options()
    assert dock.extra_widgets[0].get('1.0','end-1c')==dock.reply


def test_pill_hidden_while_processing_accepts_answer_without_reopening(dock):
    dock.actions['ask']=Mock(return_value='Pronto')
    dock._expand(True,animate=False)
    dock.draft.set('Teste')
    dock._submit()
    dock._expand(False,animate=False)
    wait_for_quick_reply(dock)
    assert not dock.expanded
    dock._expand(True,animate=False)
    assert dock.reply=='Pronto'
    assert dock.extra_widgets[0].get('1.0','end-1c')=='Pronto'


def test_quick_bar_menu_preserves_pin_and_hide(dock):
    dock._expand(True,animate=False)
    dock._options()
    dock.extra_widgets[4].invoke()
    assert dock.pinned and not dock.more
    dock._options()
    assert dock.extra_widgets[4].cget('text').strip()=='Soltar barra'
    dock.extra_widgets[5].invoke()
    dock.actions['hide'].assert_called_once()
    assert not dock.expanded

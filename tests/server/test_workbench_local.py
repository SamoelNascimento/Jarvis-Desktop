# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Regression tests with disposable files, never the user's documents."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

from ultron.server import workbench as w


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ.get('OPENJARVIS_HOME'))
        self.root = Path(self.temp.name).resolve()
        self.vault = self.root / 'vault'
        self.docs = self.root / 'documents'
        self.docs.mkdir()
        self.home_patch = patch.object(w, 'get_config_dir', return_value=self.vault)
        self.home_patch.start()
        w.save('preferences', {'id': 'permissions', 'roots': [str(self.docs)], **{k: True for k in ['read', 'move', 'launch', 'jobs', 'watch']}})
        self.emit_patch = patch.object(w, 'emit')
        self.emit_patch.start()

    def tearDown(self):
        self.emit_patch.stop()
        self.home_patch.stop()
        self.temp.cleanup()

    def file(self, name='a.txt', text='Olá, projeto!'):
        p = self.docs / name
        p.write_text(text, encoding='utf-8')
        return p

    def test_preview_does_not_move_and_execute_undo_roundtrip(self):
        p = self.file()
        plan = w.create_plan('organize', {'folder': str(self.docs)})
        self.assertTrue(p.exists())
        self.assertFalse((self.docs / 'Documentos').exists())
        w.execute_plan(plan['id'])
        self.assertFalse(p.exists())
        self.assertTrue((self.docs / 'Documentos' / p.name).exists())
        undo = w.create_plan('undo', {'id': plan['id']})
        w.execute_plan(undo['id'])
        self.assertEqual(p.read_text('utf-8'), 'Olá, projeto!')
        self.assertEqual(w.state()['plans'][1]['state'], 'undone')

    def test_plan_cannot_be_executed_twice(self):
        self.file()
        p = w.create_plan('organize', {'folder': str(self.docs)})
        w.execute_plan(p['id'])
        with self.assertRaises(ValueError):
            w.execute_plan(p['id'])

    def test_changed_source_requires_new_preview(self):
        p = self.file()
        plan = w.create_plan('organize', {'folder': str(self.docs)})
        p.write_text('Editado depois da prévia', encoding='utf-8')
        with self.assertRaises(ValueError):
            w.execute_plan(plan['id'])
        self.assertTrue(p.exists())

    def test_undo_will_not_overwrite_user_edit(self):
        self.file()
        plan = w.create_plan('organize', {'folder': str(self.docs)})
        w.execute_plan(plan['id'])
        (self.docs / 'Documentos' / 'a.txt').write_text('Edição nova')
        with self.assertRaises(ValueError):
            w.create_plan('undo', {'id': plan['id']})

    def test_existing_destination_is_never_overwritten(self):
        self.file()
        (self.docs / 'Documentos').mkdir()
        (self.docs / 'Documentos' / 'a.txt').write_text('Outro')
        with self.assertRaises(ValueError):
            w.create_plan('organize', {'folder': str(self.docs)})
        self.assertEqual((self.docs / 'Documentos' / 'a.txt').read_text(), 'Outro')

    def test_permissions_rechecked_after_preview(self):
        self.file()
        p = w.create_plan('organize', {'folder': str(self.docs)})
        w.save('preferences', {**w.policy(), 'move': False})
        with self.assertRaises(ValueError):
            w.execute_plan(p['id'])
        self.assertTrue((self.docs / 'a.txt').exists())

    def test_outside_and_vault_are_rejected(self):
        outside = self.root / 'outside.txt'; outside.write_text('x')
        with self.assertRaises(ValueError):
            w.read_document(str(outside))
        w.save('preferences', {**w.policy(), 'roots': [str(self.root)]})
        with self.assertRaises(ValueError):
            w.safe_path(str(self.vault))

    def test_credentials_are_excluded_from_search(self):
        self.file('.env', 'findme')
        self.file('passwords.txt', 'findme')
        self.file('normal.txt', 'findme')
        found = w.search_documents(str(self.docs), 'findme')
        self.assertEqual(len(found['results']), 1)
        self.assertTrue(found['results'][0]['path'].endswith('normal.txt'))

    def test_search_content_not_only_name(self):
        self.file('other.md', 'linha um\nTexto procurado aqui')
        found = w.search_documents(str(self.docs), 'PROCURADO')
        self.assertEqual(found['results'][0]['line'], 2)

    def test_docx_text_and_comparison(self):
        docx = self.docs / 'a.docx'
        with zipfile.ZipFile(docx, 'w') as z:
            z.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Conteúdo original</w:t></w:r></w:p></w:body></w:document>')
        txt = self.file(text='Conteúdo alterado')
        self.assertEqual(w.read_document(str(docx)), 'Conteúdo original')
        result = w.dispatch({'op': 'compare', 'data': {'left': str(docx), 'right': str(txt)}})
        self.assertFalse(result['identical'])
        self.assertIn('-Conteúdo original', result['diff'])
        self.assertIn('+Conteúdo alterado', result['diff'])

    def test_pdf_reader_lazy(self):
        from pypdf import PdfWriter
        p = self.docs / 'empty.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=200, height=200); writer.write(p)
        self.assertEqual(w.read_document(str(p)), '')

    def test_cancel_and_expiry_prevent_execution(self):
        self.file()
        p = w.create_plan('organize', {'folder': str(self.docs)})
        w.dispatch({'op': 'cancel', 'data': {'id': p['id']}})
        with self.assertRaises(ValueError):
            w.execute_plan(p['id'])
        p = w.create_plan('organize', {'folder': str(self.docs)})
        with w.connect() as con:
            con.execute('UPDATE plans SET created=0 WHERE id=?', (p['id'],))
        with self.assertRaises(ValueError):
            w.execute_plan(p['id'])

    def test_no_shell_and_program_allowlist(self):
        with self.assertRaises(ValueError):
            w.create_plan('job', {'folder': str(self.docs), 'argv': ['cmd', '/c', 'echo x']})
        with patch.object(w.shutil, 'which', return_value=sys.executable):
            p = w.create_plan('job', {'folder': str(self.docs), 'argv': ['python', '-c', 'print(42)']})
        with patch.object(w.subprocess, 'Popen') as popen:
            popen.return_value.__enter__.return_value.stdout.read1.side_effect = [b'42\n', b'']
            popen.return_value.__enter__.return_value.wait.return_value = 0
            w.job_worker(p['id'], p)
            self.assertFalse(popen.call_args.kwargs['shell'])
        self.assertEqual(w.state()['jobs'][0]['state'], 'done')

    def test_macro_duplicate_and_reserved_trigger(self):
        m = {'trigger': 'modo trabalho', 'action': 'project', 'payload': {'id': 'x'}}
        w.dispatch({'op': 'save', 'kind': 'macros', 'data': m})
        with self.assertRaises(ValueError):
            w.dispatch({'op': 'save', 'kind': 'macros', 'data': m})
        with self.assertRaises(ValueError):
            w.dispatch({'op': 'save', 'kind': 'macros', 'data': {**m, 'trigger': 'olá jarvis'}})

    def test_teaching_by_conversation_requires_confirmation(self):
        from ultron import owner_lock
        from ultron.server import ultron_brain as brain
        p = w.save('projects', {'name': 'Meu Projeto', 'folder': str(self.docs)})
        with patch.object(owner_lock, 'locked', return_value=False):
            answer = w.conversational('test-macro', 'Quando eu disser modo trabalho, abra o projeto Meu Projeto')
            self.assertIn('Salvar', answer)
            self.assertEqual(len(w.rows('macros')), 0)
            draft = brain._DRAFTS.pop('test-macro')
            w.execute(draft['action'], draft['args'])
            self.assertEqual(w.rows('macros')[0]['payload']['id'], p['id'])
            self.assertIsNone(w.conversational('test-macro', 'acho que modo trabalho talvez'))
            self.assertIn('Prévia', w.conversational('test-macro', 'modo trabalho'))
            brain._DRAFTS.pop('test-macro')

    def test_file_watcher_snapshot_changes(self):
        p = self.file()
        data = {'type': 'file', 'path': str(p)}
        before = w.watcher_snapshot(data)
        p.write_text('outro conteúdo')
        self.assertNotEqual(w.watcher_snapshot(data), before)

    def test_teach_organizer_does_not_execute(self):
        from ultron import owner_lock
        from ultron.server import ultron_brain as brain
        self.file()
        with patch.object(owner_lock, 'locked', return_value=False):
            answer = w.conversational('test-organizer', f'Quando eu disser organizar textos, organize a pasta {self.docs}')
        self.assertIn('Salvar', answer)
        draft = brain._DRAFTS.pop('test-organizer')
        self.assertEqual(draft['args']['action'], 'organize')
        self.assertTrue((self.docs / 'a.txt').exists())
        self.assertEqual(w.rows('macros'), [])

    def test_teach_job_does_not_run_it(self):
        from ultron import owner_lock
        from ultron.server import ultron_brain as brain
        with patch.object(owner_lock, 'locked', return_value=False), patch.object(w.shutil, 'which', return_value=sys.executable):
            answer = w.conversational('test-job', f'Quando eu disser verificar projeto, execute ["python", "--version"] na pasta {self.docs}')
        self.assertIn('Salvar', answer)
        draft = brain._DRAFTS.pop('test-job')
        self.assertEqual(draft['args']['payload']['argv'], ['python', '--version'])
        self.assertEqual(w.state()['jobs'], [])

    def test_local_model_failure_has_actionable_message(self):
        import httpx
        with patch.object(httpx, 'stream', side_effect=httpx.ConnectError('offline')):
            with self.assertRaisesRegex(ValueError, 'Ollama'):
                w.local_text('Hello', 'Traduza para português.')

    def test_diagnostics_with_evidence(self):
        res = w.diagnose('File "main.py", line 12\nModuleNotFoundError: No module named \'requests\'')
        self.assertEqual(res['findings'][0]['title'], 'Dependência Python ausente')
        self.assertIn('line 12', res['locations'][0])

    def test_routes_reject_foreign_origin(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        app = FastAPI(); app.include_router(w.router)
        with TestClient(app, base_url='http://127.0.0.1:8000') as client:
            res = client.get('/v1/workbench/state', headers={'Origin': 'https://unrelated.invalid'})
            self.assertEqual(res.status_code, 403)

    def test_concurrent_approval_executes_only_once(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        self.file()
        plan = w.create_plan('organize', {'folder': str(self.docs)})
        gate = threading.Barrier(2)
        def attempt():
            gate.wait()
            try:
                w.execute_plan(plan['id'])
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: attempt(), range(2)))
        self.assertEqual(sorted(results), [False, True])
        self.assertTrue((self.docs / 'Documentos/a.txt').is_file())

    def test_partial_move_failure_can_restore_completed_moves(self):
        self.file('a.txt', 'first'); self.file('b.txt', 'second')
        plan = w.create_plan('organize', {'folder': str(self.docs)})
        original = Path.rename
        def fail_second(path, dest):
            if path.name == 'b.txt':
                raise OSError('simulated disk failure')
            return original(path, dest)
        with patch.object(Path, 'rename', fail_second):
            with self.assertRaises(OSError):
                w.execute_plan(plan['id'])
        recorded = next(p for p in w.state()['plans'] if p['id'] == plan['id'])
        self.assertEqual(recorded['state'], 'failed')
        self.assertEqual(len(recorded['completed_moves']), 1)
        undo = w.create_plan('undo', {'id': plan['id']})
        w.execute_plan(undo['id'])
        self.assertEqual((self.docs / 'a.txt').read_text(), 'first')
        self.assertEqual((self.docs / 'b.txt').read_text(), 'second')

    def test_revoked_root_prevents_approved_plan(self):
        self.file()
        plan = w.create_plan('organize', {'folder': str(self.docs)})
        w.save('preferences', {**w.policy(), 'roots': []})
        with self.assertRaises(ValueError):
            w.execute_plan(plan['id'])
        self.assertTrue((self.docs / 'a.txt').exists())

    def test_process_completion_alert_only_fires_once(self):
        import psutil
        w.save('watchers', {'id': 'p', 'name': 'Fake build', 'type': 'process', 'pid': 1, 'enabled': True, 'snapshot': {'pid': 1, 'created': 10}})
        with patch.object(w, 'STOP') as stop, patch.object(w, 'watcher_snapshot', side_effect=psutil.NoSuchProcess(1)):
            stop.wait.side_effect = [False, False, True]
            w.monitor_loop()
        self.assertFalse(w.record('watchers', 'p')['enabled'])
        self.assertEqual(w.emit.call_count, 1)

    def test_file_change_alert_does_not_repeat_without_another_change(self):
        w.save('watchers', {'id': 'f', 'name': 'Fake file', 'type': 'file', 'enabled': True, 'snapshot': {'modified': 1}})
        with patch.object(w, 'STOP') as stop, patch.object(w, 'watcher_snapshot', return_value={'modified': 2}):
            stop.wait.side_effect = [False, False, True]
            w.monitor_loop()
        self.assertEqual(w.emit.call_count, 1)

    def test_monitor_is_shared_and_second_start_does_not_interrupt_jobs(self):
        class FakeThread:
            def __init__(self, **kwargs):
                self.alive = False
            def start(self): self.alive = True
            def is_alive(self): return self.alive
            def join(self, **kwargs): self.alive = False
        with patch.object(w, 'MONITOR_THREAD', None), patch.object(w, 'MONITOR_USERS', 0), patch.object(w, 'STOP') as stop, patch.object(w.threading, 'Thread', side_effect=FakeThread) as factory:
            w.start()
            w.update_job('live', {'id': 'live', 'state': 'running'})
            w.start()
            self.assertEqual(factory.call_count, 1)
            self.assertEqual(w.state()['jobs'][0]['state'], 'running')
            w.stop()
            stop.set.assert_not_called()
            w.stop()
            stop.set.assert_called_once()

    def media_client(self, backend=True):
        from types import SimpleNamespace
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        app = FastAPI(); app.include_router(w.router)
        app.state.speech_backend = SimpleNamespace(transcribe=unittest.mock.Mock(return_value=SimpleNamespace(text='Fala do vídeo', language='pt', duration_seconds=2))) if backend else None
        return TestClient(app, base_url='http://127.0.0.1:8000'), app.state.speech_backend

    def test_media_subtitles_are_not_filtered_as_voice_commands(self):
        from ultron import voice_id
        client, backend = self.media_client()
        with patch.object(w, 'checked'), patch.object(voice_id, 'is_owner', return_value=False) as owner, patch.object(voice_id, 'active', return_value=True):
            result = client.post('/v1/workbench/transcribe', files={'file': ('video.webm', b'test fixture', 'audio/webm')})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['text'], 'Fala do vídeo')
        owner.assert_not_called()
        self.assertEqual(backend.transcribe.call_args.kwargs['format'], 'webm')

    def test_media_transcription_empty_and_unsupported_files(self):
        client, backend = self.media_client()
        with patch.object(w, 'checked'):
            for name, content in [('empty.wav', b''), ('bad.exe', b'fake')]:
                self.assertEqual(client.post('/v1/workbench/transcribe', files={'file': (name, content)}).status_code, 400)
        backend.transcribe.assert_not_called()

    def test_media_transcription_size_guard(self):
        client, backend = self.media_client()
        with patch.object(w, 'checked'):
            response = client.post('/v1/workbench/transcribe', content=b'fake', headers={'Content-Length': str(30*1024*1024), 'Content-Type': 'audio/wav'})
        self.assertEqual(response.status_code, 413)
        backend.transcribe.assert_not_called()

    def test_media_backend_unavailable_is_explained(self):
        client, _ = self.media_client(False)
        with patch.object(w, 'checked'):
            result = client.post('/v1/workbench/transcribe', files={'file': ('a.wav', b'fake')})
        self.assertEqual(result.status_code, 501)

    def test_media_backend_error_does_not_expose_exception_details(self):
        client, backend = self.media_client()
        backend.transcribe.side_effect = RuntimeError('private backend detail')
        with patch.object(w, 'checked'):
            result = client.post('/v1/workbench/transcribe', files={'file': ('a.wav', b'fake')})
        self.assertEqual(result.status_code, 503)
        self.assertNotIn('private backend detail', result.text)

    def test_media_route_rejects_foreign_origin(self):
        client, backend = self.media_client()
        result = client.post('/v1/workbench/transcribe', headers={'Origin': 'https://unrelated.invalid'}, files={'file': ('a.wav', b'fake')})
        self.assertEqual(result.status_code, 403)
        backend.transcribe.assert_not_called()

    def test_media_route_retains_owner_lock(self):
        from ultron import owner_lock
        client, backend = self.media_client()
        with patch.object(owner_lock, 'locked', return_value=True), patch.object(owner_lock, 'verify', return_value=False):
            result = client.post('/v1/workbench/transcribe', files={'file': ('a.wav', b'fake')})
        self.assertEqual(result.status_code, 403)
        backend.transcribe.assert_not_called()

    def test_command_transcription_still_rejects_unrecognized_speaker(self):
        import numpy as np
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from ultron import voice_id
        from ultron.server.api_routes import speech_router
        _, backend = self.media_client()
        app = FastAPI(); app.include_router(speech_router); app.state.speech_backend = backend
        with patch.object(voice_id, 'active', return_value=True), patch.object(voice_id, 'is_owner', return_value=False), patch('faster_whisper.audio.decode_audio', return_value=np.zeros(16000)):
            response = TestClient(app).post('/v1/speech/transcribe', files={'file': ('a.webm', b'fake')})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['text'], '')
        self.assertIn('ignored', response.json())
        backend.transcribe.assert_not_called()

    def test_real_job_failure_is_reported_without_crashing_server(self):
        w.job_worker('failed-test', {'argv': [sys.executable, '-c', 'import sys; print("intentional test failure"); sys.exit(3)'], 'folder': str(self.docs)})
        job = next(j for j in w.state()['jobs'] if j['id'] == 'failed-test')
        self.assertEqual(job['state'], 'failed')
        self.assertEqual(job['exit_code'], 3)
        self.assertIn('intentional test failure', job['log'])
        self.assertNotIn('failed-test', w.RUNNING)

    def test_real_running_job_can_be_cancelled(self):
        import threading
        data = {'argv': [sys.executable, '-c', 'import time; print("ready", flush=True); time.sleep(20)'], 'folder': str(self.docs)}
        worker = threading.Thread(target=w.job_worker, args=('cancel-test', data), daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 5
            while 'cancel-test' not in w.RUNNING and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertIn('cancel-test', w.RUNNING)
            w.dispatch({'op': 'stop_job', 'data': {'id': 'cancel-test'}})
            worker.join(5)
            self.assertFalse(worker.is_alive())
            job = next(j for j in w.state()['jobs'] if j['id'] == 'cancel-test')
            self.assertEqual(job['state'], 'cancelled')
            self.assertIn('cancelada', w.emit.call_args.args[1])
        finally:
            if (proc := w.RUNNING.get('cancel-test')) is not None:
                proc.terminate()
            worker.join(2)


if __name__ == '__main__':
    unittest.main(verbosity=2)

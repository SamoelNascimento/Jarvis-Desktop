# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Regression coverage for complete, incremental local text responses."""
import json
import os
import threading
import unittest
from unittest.mock import MagicMock, patch

import httpx
from ultron.server import workbench as w, workbench_text as text


class WorkbenchTextTests(unittest.TestCase):
    def fake_stream(self, chunks):
        response = MagicMock(status_code=200)
        response.iter_lines.return_value = iter(json.dumps(x) for x in chunks)
        response.raise_for_status.return_value = None
        request = MagicMock()
        request.__enter__.return_value = response
        return request

    def test_reuses_model_and_context_without_changing_chat_cap(self):
        from ultron.server import ultron_brain as brain
        with patch.object(brain, 'LOCAL_MODEL', 'existing-model'), patch.dict(os.environ, {'ULTRON_NUM_CTX': '8192', 'ULTRON_LOCAL_MAX_TOKENS': '300'}):
            body = text.payload('hello', 'translate')
            self.assertEqual(body['model'], 'existing-model')
            self.assertEqual(body['options']['num_ctx'], 8192)
            self.assertFalse(body['think'])
            self.assertTrue(body['stream'])
            self.assertEqual(body['options']['num_predict'], -1)
            self.assertEqual(body['options']['temperature'], 0)
            self.assertEqual(body['options']['presence_penalty'], 0)
            self.assertEqual(brain._local_payload([], stream=False)['options']['num_predict'], 300)
            self.assertNotIn('presence_penalty', brain._local_payload([], stream=False)['options'])

    def test_stream_forwards_answer_but_never_private_model_fields(self):
        events = [{'message': {'thinking': 'placeholder', 'content': ''}}, {'message': {'content': 'Bom '}}, {'message': {'content': 'dia!'}, 'done': True, 'done_reason': 'stop'}]
        with patch.object(httpx, 'stream', return_value=self.fake_stream(events)):
            self.assertEqual(''.join(text.answer_chunks('Hello', 'Translate')), 'Bom dia!')

    def test_answers_beyond_chat_output_limit_are_kept(self):
        answer = 'item de tradução completo\n' * 350
        events = [{'message': {'content': answer}}, {'message': {}, 'done': True, 'done_reason': 'stop'}]
        with patch.object(httpx, 'stream', return_value=self.fake_stream(events)):
            self.assertEqual(w.local_text('text', 'translate'), answer)

    def test_incomplete_stream_is_not_returned_as_complete(self):
        with patch.object(httpx, 'stream', return_value=self.fake_stream([{'message': {'content': 'partial'}}])):
            with self.assertRaisesRegex(ValueError, 'completa'):
                ''.join(text.answer_chunks('a', 'b'))

    def test_model_output_limit_is_explicit_error(self):
        events = [{'message': {'content': 'partial'}, 'done': True, 'done_reason': 'length'}]
        with patch.object(httpx, 'stream', return_value=self.fake_stream(events)):
            with self.assertRaisesRegex(ValueError, 'parcial'):
                ''.join(text.answer_chunks('a', 'b'))

    def test_empty_response_is_an_error(self):
        with patch.object(httpx, 'stream', return_value=self.fake_stream([{'done': True}])):
            with self.assertRaises(ValueError):
                ''.join(text.answer_chunks('a', 'b'))

    def test_timeout_and_connection_error_are_actionable(self):
        for error in (httpx.ConnectError('offline'), httpx.ReadTimeout('slow')):
            with patch.object(httpx, 'stream', side_effect=error):
                with self.assertRaisesRegex(ValueError, 'Ollama'):
                    ''.join(text.answer_chunks('a', 'b'))

    def test_cancel_closes_upstream_without_more_answer_text(self):
        cancelled = threading.Event()
        stream = self.fake_stream([{'message': {'content': 'first'}}, {'message': {'content': 'must not reach UI'}}])
        with patch.object(httpx, 'stream', return_value=stream):
            output = text.answer_chunks('a', 'b', cancelled)
            self.assertEqual(next(output), 'first')
            cancelled.set()
            self.assertEqual(list(output), [])
        stream.__exit__.assert_called_once()

    def test_pre_cancelled_operation_never_starts_model_request(self):
        cancelled = threading.Event(); cancelled.set()
        with patch.object(httpx, 'stream') as request:
            self.assertEqual(list(text.answer_chunks('a', 'b', cancelled)), [])
        request.assert_not_called()

    def test_long_translation_split_preserves_every_character(self):
        for source in ('word ' * 2000, '中文' * 4000, 'a'*12000, 'abc\n\ndef\n'*1000):
            parts = text.translation_parts(source)
            self.assertEqual(''.join(parts), source)
            self.assertTrue(all(len(p) <= 1800 for p in parts))

    def test_multi_part_translation_keeps_order_and_whitespace(self):
        source = '\n  ' + ('ID-001. sample\n' * 200) + '\n'
        task = text.prepare('translate', {'text': source})
        # Echo model lets the test verify exact source delivery and assembly.
        with patch.object(text, 'answer_chunks', side_effect=lambda value, instruction, cancelled: iter([value])) as model:
            result = text.collect(task, {'text': ''})
        self.assertEqual(result['text'], source)
        self.assertGreater(model.call_count, 1)

    def test_input_overflow_is_rejected_not_silently_truncated(self):
        for op, size in [('translate', 12000), ('diagnose_ai', 24000)]:
            self.assertEqual(text.prepare(op, {'text': 'a'*size})['text'], 'a'*size)
            with self.assertRaises(ValueError):
                text.prepare(op, {'text': 'a'*(size+1)})

    def test_invalid_language_and_empty_input_are_rejected(self):
        for data in [{'text': ''}, {'text': 'a', 'target': 'invalid'}]:
            with self.assertRaises(ValueError):
                text.prepare('translate', data)

    def test_existing_json_api_result_shape_is_preserved(self):
        with patch.object(text, 'answer_chunks', return_value=iter(['Bom dia'])):
            self.assertEqual(w.dispatch({'op': 'translate', 'data': {'text': 'Good morning'}}), {'text': 'Bom dia'})
        with patch.object(text, 'answer_chunks', return_value=iter(['Detalhes requests'])):
            result = w.dispatch({'op': 'diagnose_ai', 'data': {'text': "ModuleNotFoundError: No module named 'requests'"}})
        self.assertEqual(result['analysis'], 'Detalhes requests')
        self.assertTrue(result['findings'])

    def test_file_names_are_checked_and_retried_without_publishing_bad_text(self):
        task = text.prepare('translate', {'text': 'Keep settings.json.'})
        with patch.object(text, 'answer_chunks', side_effect=[iter(['Mantenha o arquivo de configuração.']), iter(['Mantenha settings.json.'])]) as model:
            result = text.collect(task, {'text': ''})
        self.assertEqual(model.call_count, 2)
        self.assertIn('settings.json', model.call_args.args[1])
        self.assertEqual(result['text'], 'Mantenha settings.json.')

    def test_repeated_literal_omission_cannot_be_marked_complete(self):
        task = text.prepare('translate', {'text': 'Keep settings.json.'})
        with patch.object(text, 'answer_chunks', side_effect=lambda *a: iter(['Mantenha o arquivo.'])):
            with self.assertRaisesRegex(ValueError, 'não preservou'):
                text.collect(task, {'text': ''})

    def test_diagnosis_receives_actual_log_and_local_evidence(self):
        task = text.prepare('diagnose_ai', {'text': 'EADDRINUSE port 3000'})
        with patch.object(text, 'answer_chunks', return_value=iter(['Porta ocupada'])) as model:
            text.collect(task, {'findings': [{'title': 'Porta em uso'}]})
        sent = json.loads(model.call_args.args[0])
        self.assertEqual(sent['erro_informado'], 'EADDRINUSE port 3000')
        self.assertEqual(sent['achados_locais'], [{'title': 'Porta em uso'}])

    def client(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        app = FastAPI(); app.include_router(w.router)
        return TestClient(app, base_url='http://127.0.0.1:8000')

    def test_stream_route_sends_findings_before_ai_finishes(self):
        with patch.object(w, 'checked'), patch.object(text, 'answer_chunks', return_value=iter(['Causa', ' e solução'])):
            response = self.client().post('/v1/workbench/text/stream', json={'op': 'diagnose_ai', 'data': {'text': 'EADDRINUSE'}})
        self.assertEqual(response.status_code, 200)
        events = [json.loads(line) for line in response.text.splitlines()]
        self.assertTrue(events[0]['result']['findings'])
        self.assertEqual(events[-1]['type'], 'done')
        self.assertEqual(''.join(e['text'] for e in events if e['type'] == 'delta'), 'Causa e solução')

    def test_stream_route_marks_error_and_does_not_send_done(self):
        with patch.object(w, 'checked'), patch.object(text, 'answer_chunks', side_effect=ValueError('Modelo indisponível')):
            response = self.client().post('/v1/workbench/text/stream', json={'op': 'translate', 'data': {'text': 'a'}})
        events = [json.loads(line) for line in response.text.splitlines()]
        self.assertEqual(events[-1]['type'], 'error')
        self.assertNotIn('done', [e['type'] for e in events])

    def test_stream_route_rejects_bad_operation_before_inference(self):
        with patch.object(w, 'checked'), patch.object(text, 'answer_chunks') as model:
            response = self.client().post('/v1/workbench/text/stream', json={'op': 'execute', 'data': {}})
        self.assertEqual(response.status_code, 400)
        model.assert_not_called()

    def test_stream_route_checks_origin_and_owner_lock(self):
        from ultron import owner_lock
        client = self.client()
        response = client.post('/v1/workbench/text/stream', headers={'Origin': 'https://unrelated.invalid'}, json={'op': 'translate', 'data': {'text': 'a'}})
        self.assertEqual(response.status_code, 403)
        with patch.object(owner_lock, 'locked', return_value=True), patch.object(owner_lock, 'verify', return_value=False):
            response = client.post('/v1/workbench/text/stream', json={'op': 'translate', 'data': {'text': 'a'}})
        self.assertEqual(response.status_code, 403)


if __name__ == '__main__':
    unittest.main(verbosity=2)

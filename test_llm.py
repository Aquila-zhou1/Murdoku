import copy
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from llm import config, endpoint, public_config, request_completion, check_translation, translate, KEYS
from language import PuzzleError
from test_solver import sample


def item(status='supported', formal=None, **kwargs):
    return dict(source_id=1,status=status,formal=['in_row(Alice,1)'] if formal is None else formal,
                explanation='Alice is explicitly in row one.',questions=[],proposals=[],**kwargs)


class TranslationTests(unittest.TestCase):
    def setUp(self): self.p=sample()

    def check(self, items, sources=None):
        return check_translation(json.dumps({'items':items}),sources or ['Alice was in row 1.'],self.p)

    def test_supported(self):
        r=self.check([item()]);self.assertTrue(r['all_supported']);self.assertIn('in_row(Alice,1)',r['formal_clues'])

    def test_invented_function_is_not_applied(self):
        r=self.check([item(formal=['invented(Alice)'])]);self.assertFalse(r['all_supported']);self.assertEqual(r['items'][0]['status'],'invalid');self.assertEqual(r['formal_clues'],'')

    def test_missing_and_duplicate_sources(self):
        for items in [[],[item(),item()]]:
            with self.assertRaises(PuzzleError): self.check(items)

    def test_comment_only_not_supported(self):
        result=self.check([item(formal=['# not an expression'])])
        self.assertFalse(result['all_supported'])
        self.assertEqual(result['items'][0]['status'],'invalid')

    def test_ambiguous_and_metadata(self):
        for status in ['ambiguous','missing_metadata']:
            i=item(status=status,formal=[]);i['questions']=['Which person does she refer to?']
            r=self.check([i]);self.assertFalse(r['all_supported']);self.assertEqual(r['formal_clues'],'')

    def test_unsupported_proposal_is_advisory(self):
        i=item(status='unsupported',formal=[]);i['proposals']=[dict(signature='visible(a:person,b:person)->bool',semantics='Unobstructed sight line.',map_data='Opaque edges.',example='visible(Alice,Bob)')]
        r=self.check([i]);self.assertFalse(r['all_supported']);self.assertEqual(r['items'][0]['proposals'],i['proposals'])
        i['formal']=['visible(Alice,Bob)']
        with self.assertRaises(PuzzleError): self.check([i])

    def test_fenced_json(self):
        r=check_translation('```json\n'+json.dumps({'items':[item()]})+'\n```',['Alice was in row 1.'],self.p)
        self.assertTrue(r['all_supported'])

    def test_malformed_output(self):
        for raw in ['not JSON','[]','{"items":{}}']:
            with self.assertRaises(PuzzleError):check_translation(raw,['source'],self.p)

    def test_request_uses_actual_context_and_no_existing_clues(self):
        c=dict(LLM_API_KEY='test-key',LLM_BASE_URL='https://api.example/v1',LLM_MODEL='test-model')
        self.p['clues']='invalid_old_clue(Alice)'
        with patch('llm.config',return_value=c),patch('llm.request_completion',return_value=json.dumps({'items':[item()]})) as request:
            r=translate({'puzzle':self.p,'text':'Alice was in row 1.'})
            self.assertTrue(r['all_supported'])
            messages=request.call_args.args[1]
            context=json.loads(messages[1]['content'])
            self.assertEqual(context['people'],self.p['people']);self.assertNotIn('LLM_API_KEY',messages[0]['content']);self.assertNotIn('clues',context)

    def test_env_reload_and_redaction(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{},clear=True):
            path=Path(folder)/'.env';path.write_text('LLM_API_KEY="private-key"\nLLM_BASE_URL=https://api.example/v1\nLLM_MODEL=first\n')
            self.assertEqual(config(path)['LLM_MODEL'],'first')
            path.write_text(path.read_text().replace('first','second'))
            self.assertEqual(config(path)['LLM_MODEL'],'second')
            with patch('llm.config',return_value=config(path)):
                status=public_config();self.assertTrue(status['configured']);self.assertNotIn('private-key',json.dumps(status))

    def test_endpoint_validation(self):
        self.assertEqual(endpoint('https://api.example/v1/'),'https://api.example/v1/chat/completions')
        self.assertEqual(endpoint('https://api.example/v1/chat/completions'),'https://api.example/v1/chat/completions')
        for url in ['https://key@api.example/v1','http://api.example/v1','https://api.example/v1?key=secret','file:///tmp/a']:
            with self.assertRaises(PuzzleError): endpoint(url)

    def test_real_http_adapter_with_local_mock(self):
        seen=[]
        class Provider(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                seen.append((self.path,self.headers.get('Authorization'),json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                body=json.dumps({'choices':[{'message':{'content':json.dumps({'items':[item()]})}}]}).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        server=ThreadingHTTPServer(('127.0.0.1',0),Provider);threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            c=dict(LLM_API_KEY='test-secret',LLM_BASE_URL=f'http://127.0.0.1:{server.server_port}/v1',LLM_MODEL='mock-model')
            raw=request_completion(c,[{'role':'user','content':'test'}])
            self.assertTrue(self.check(json.loads(raw)['items'])['all_supported'])
            self.assertEqual(seen[0][0],'/v1/chat/completions');self.assertEqual(seen[0][1],'Bearer test-secret');self.assertEqual(seen[0][2]['model'],'mock-model')
        finally:server.shutdown();server.server_close()


if __name__=='__main__': unittest.main()

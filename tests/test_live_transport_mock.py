"""Real HTTP round-trip against a LOCAL stand-in for Gemini, not Google servers."""
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import persuasion


class Handler(BaseHTTPRequestHandler):
    mode = 'ok'
    count = 0
    def log_message(self, *args): pass
    def do_POST(self):
        Handler.count += 1
        n = int(self.headers.get('Content-Length', 0))
        payload = json.loads(self.rfile.read(n))
        assert payload['contents'][0]['parts'][0]['text']
        assert self.headers.get('x-goog-api-key') == 'TEST_ONLY'
        mode = Handler.mode
        if mode == 'quota':
            self.send_response(429); self.end_headers(); return
        if mode == 'bad_then_good' and Handler.count == 1:
            content = 'not JSON'
        else:
            content = json.dumps({'headline':'مقارنة سريعة','message':'راجع السعر والمواصفات لتختار الأنسب لك'},ensure_ascii=False)
        response = {'candidates':[{'content':{'parts':[{'text':content}]}}]}
        binary = json.dumps(response,ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(binary)))
        self.end_headers();self.wfile.write(binary)


class TransportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.endpoint = f'http://127.0.0.1:{cls.server.server_port}/gemini'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()

    def setup_mode(self, mode):
        Handler.mode=mode;Handler.count=0

    def patch_network(self):
        original = persuasion.urllib.request.urlopen
        endpoint = self.endpoint
        def local_urlopen(req, timeout=25):
            return original(persuasion.urllib.request.Request(endpoint, data=req.data,headers=dict(req.header_items()), method='POST'), timeout=timeout)
        return patch('persuasion.urllib.request.urlopen', side_effect=local_urlopen)

    def test_real_local_http_roundtrip(self):
        self.setup_mode('ok')
        with patch.dict(os.environ, {'GEMINI_API_KEY':'TEST_ONLY'}), self.patch_network():
            result=persuasion.generate('comparison')
        self.assertEqual(result['mode'],'llm')
        self.assertEqual(Handler.count,1)

    def test_retry_invalid_json(self):
        self.setup_mode('bad_then_good')
        with patch.dict(os.environ, {'GEMINI_API_KEY':'TEST_ONLY'}), self.patch_network():
            result=persuasion.generate('comparison')
        self.assertEqual(result['mode'],'llm')
        self.assertEqual(Handler.count,2)

    def test_quota_falls_back_safely(self):
        self.setup_mode('quota')
        with patch.dict(os.environ, {'GEMINI_API_KEY':'TEST_ONLY'}), self.patch_network():
            result=persuasion.generate('comparison')
        self.assertEqual(result['mode'],'fallback')
        self.assertEqual(persuasion.diagnostic_status()['http_status'],429)

if __name__=='__main__': unittest.main()

import os
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
try:
    import flask
except ImportError:
    flask=None

@unittest.skipIf(flask is None, 'Flask not installed; install requirements.txt first')
class WebFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        os.environ['MISBAR_DB']=os.path.join(cls.tmp.name,'test.sqlite3')
        os.environ.pop('GEMINI_API_KEY',None)
        import app
        cls.module=app
        cls.client=app.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        os.environ.pop('MISBAR_DB',None)

    def test_pages(self):
        for path in ('/','/shop','/dashboard','/api/ai/status'):
            self.assertEqual(self.client.get(path).status_code,200,path)

    def test_scenarios(self):
        for scenario in ('normal','edge','failure'):
            response=self.client.post('/api/demo/scenario',json={'scenario':scenario})
            self.assertEqual(response.status_code,200)
            d=response.get_json()
            self.assertTrue(d['passed'],scenario)
            if scenario=='failure': self.assertIsNone(d['intervention'])
            else:self.assertTrue(d['intervention']['title'])

    def test_normal_track_to_result(self):
        sid='integration-test-session'
        event=self.client.post('/api/track',json={'session_id':sid,'kind':'compare','product_id':'p1'})
        self.assertEqual(event.status_code,200)
        d=event.get_json()
        self.assertEqual(d['intervention']['reason'],'comparison')
        self.assertEqual(d['intervention']['mode'],'rules')
        self.assertEqual(self.client.post('/api/assist',json={'session_id':sid}).status_code,200)
        order=self.client.post('/api/checkout',json={'session_id':sid,'items':[{'id':'p1','qty':1}]})
        self.assertEqual(order.status_code,200)
        self.assertTrue(order.get_json()['ok'])
        analytics=self.client.get('/api/analytics?demo=0').get_json()
        self.assertGreaterEqual(analytics['stats']['assisted_orders'],1)

    def test_bad_payload_fails_safely(self):
        r=self.client.post('/api/track',json={'session_id':'bad!','kind':'compare'})
        self.assertEqual(r.status_code,400)
        r=self.client.post('/api/checkout',json={'session_id':'my-test-session','items':[{'id':'p1','qty':-1}]})
        self.assertEqual(r.status_code,400)

if __name__=='__main__':unittest.main()

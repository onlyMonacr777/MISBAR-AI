"""Run from project root: python -m unittest discover -s integration_tests -v"""
import os,sys,tempfile,unittest
from unittest.mock import patch,MagicMock
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

class IntegrationBridge(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory()
  os.environ['MISBAR_DB']=str(Path(cls.tmp.name)/'test.sqlite3')
  os.environ.pop('GEMINI_API_KEY',None)
  from app import app
  cls.app=app
  cls.client=app.test_client()
  cls.mock_urlopen=patch('integration.urlopen')
  cls.urlopen=cls.mock_urlopen.start()
  cls.urlopen.return_value.__enter__.return_value.read.return_value=b'{"site":"misbar-lab-store","ready":true}'
 @classmethod
 def tearDownClass(cls):
  cls.mock_urlopen.stop()
  cls.tmp.cleanup()
 def setUp(self):
  self.client.post('/api/connect/demo',json={'action':'deactivate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
 def event(self,kind='compare_products',products=None,origin='http://127.0.0.1:5057',sid='test-session-abcde'):
  return self.client.post('/api/bridge/event',headers={'Origin':origin},json={'site':'misbar-lab-store','session':sid,'kind':kind,'products':products if products is not None else ['aura','nova']})
 def test_01_two_pages_reachable(self):
  self.assertEqual(self.client.get('/connect').status_code,302)
  self.assertEqual(self.client.get('/dashboard').status_code,200)
  self.assertEqual(self.client.get('/shop').status_code,200)
 def test_02_inactive_site_does_not_send(self):
  self.assertEqual(self.client.get('/api/bridge/status',headers={'Origin':'http://127.0.0.1:5057'},query_string={'site':'misbar-lab-store'}).get_json()['active'],False)
  self.assertEqual(self.event().status_code,403)
 def test_03_activation_allowed_only_local(self):
  self.assertEqual(self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'192.0.2.9'}).status_code,403)
  response=self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  self.assertTrue(response.get_json()['activated'])
 def test_04_comparison_and_cooldown(self):
  self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  r=self.event();self.assertTrue(r.get_json()['show'])
  self.assertEqual(r.get_json()['reason'],'comparison')
  self.assertEqual(self.event().get_json()['duplicate'],True)
  self.assertEqual(self.client.get('/api/connect/metrics').get_json()['total'],1)
 def test_05_unknown_category_blocked(self):
  self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  self.assertEqual(self.event(products=['aura','bad-id'],sid='test-session-xyzzz').status_code,400)
 def test_06_origin_blocked(self):
  self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  self.assertEqual(self.event(origin='https://some-random-store.example').status_code,403)
 def test_07_shipping_text_grounded(self):
  self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  r=self.event(kind='shipping_return',products=[],sid='test-session-shipping');self.assertEqual(r.status_code,200)
  self.assertIn('2–5',r.get_json()['body'])
 def test_08_browser_timing_measured(self):
  self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  self.event(sid='session-measuredabc')
  r=self.client.post('/api/bridge/timing',headers={'Origin':'http://127.0.0.1:5057'},json={'site':'misbar-lab-store','session':'session-measuredabc','elapsed_ms':482})
  self.assertEqual(r.status_code,200)
  self.assertIsNotNone(self.client.get('/api/connect/metrics').get_json()['browser_p95_ms'])
 def test_09_activation_checks_store_is_running(self):
  self.urlopen.side_effect=OSError('offline')
  r=self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  self.assertEqual(r.status_code,409)
  self.urlopen.side_effect=None
 def test_10_deactivation(self):
  self.client.post('/api/connect/demo',json={'action':'activate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  self.client.post('/api/connect/demo',json={'action':'deactivate'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
  self.assertEqual(self.event(sid='test-session-stopped').status_code,403)
if __name__=='__main__':unittest.main()

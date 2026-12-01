"""Run on user's machine: python -m unittest integration_tests.test_v7_isolation -v"""
import os,sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault('MISBAR_ADMIN_PASSWORD','unit-test-admin-password')
class V7Isolation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory()
  os.environ['MISBAR_DB']=str(Path(cls.tmp.name)/'misbar_test.sqlite3')
  os.environ['VOLT_DB_PATH']=str(Path(cls.tmp.name)/'volt_test.sqlite3')
  import app as misbar_app
  cls.misbar=misbar_app.app
  import importlib.util
  spec=importlib.util.spec_from_file_location('volt_v7_test',ROOT/'demo_store/app.py')
  module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  cls.volt=module.app
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def test_no_volt_metrics_to_anonymous_or_misbar_admin(self):
  c=self.misbar.test_client()
  self.assertEqual(c.get('/api/connect/metrics').status_code,403)
  self.assertEqual(c.post('/api/connect/owner',json={'site':'misbar-lab-store','action':'activate'}).status_code,403)
  c.post('/admin/login',data={'password':os.environ['MISBAR_ADMIN_PASSWORD']})
  self.assertEqual(c.get('/api/connect/metrics').status_code,403)
  self.assertEqual(c.post('/api/connect/owner',json={'site':'misbar-lab-store','action':'activate'}).status_code,403)
  self.assertEqual(c.post('/api/connect/demo',json={'action':'activate'}).status_code,403)
  html=c.get('/dashboard').get_data(as_text=True)
  self.assertIn('متجر نوفا',html)
  self.assertNotIn('استشعار مباشر من متجر الجوالات',html)
 def test_only_store_owner_can_self_activate(self):
  from demo_store import app as vs
  c=self.volt.test_client()
  self.assertEqual(c.get('/owner').status_code,302)
  self.assertEqual(c.get('/api/owner/summary').status_code,302)
  with c.session_transaction() as sess:sess['csrf']='CSRF';sess['uid']=99999
  self.assertEqual(c.post('/api/owner/misbar-activation',json={'action':'activate','store_url':'http://127.0.0.1:5057'},headers={'X-CSRF-Token':'CSRF'}).status_code,302)
  with vs.db() as database:
   database.execute('INSERT OR IGNORE INTO accounts(id,name,email,password_hash,role,created) VALUES(?,?,?,?,?,?)',(50,'Customer','customer-test@volt.local','hashed','customer',0))
   database.execute('INSERT OR IGNORE INTO accounts(id,name,email,password_hash,role,created) VALUES(?,?,?,?,?,?)',(51,'Owner','owner-test@volt.local','hashed','owner',0))
  with c.session_transaction() as sess:sess['uid']=50;sess['csrf']='CSRF'
  self.assertEqual(c.post('/api/owner/misbar-activation',json={'action':'activate','store_url':'http://127.0.0.1:5057'},headers={'X-CSRF-Token':'CSRF'}).status_code,403)
  with c.session_transaction() as sess:sess['uid']=51;sess['csrf']='CSRF'
  self.assertEqual(c.post('/api/owner/misbar-activation',json={'action':'activate','store_url':'https://external-store.com'},headers={'X-CSRF-Token':'CSRF'}).status_code,400)
  self.assertEqual(c.post('/api/owner/misbar-activation',json={'action':'activate','store_url':'http://127.0.0.1:5057'}).status_code,403)
  with patch.object(vs,'misbar_call',return_value={'activated':True}) as mocked:
   ok=c.post('/api/owner/misbar-activation',json={'action':'activate','store_url':'http://127.0.0.1:5057'},headers={'X-CSRF-Token':'CSRF'})
   self.assertEqual(ok.status_code,200)
   mocked.assert_called_once()
 def test_authorized_internal_metric_path_and_activation(self):
  import integration
  c=self.misbar.test_client()
  key=integration.lab_key()
  self.assertEqual(c.get('/api/connect/metrics',headers={'X-Misbar-Lab-Key':key}).status_code,200)
  with patch.object(integration,'urlopen') as fake:
   fake.return_value.__enter__.return_value=type('S',(),{'read':lambda self:'{"site":"misbar-lab-store","ready":true}'.encode()})()
   response=c.post('/api/connect/owner',headers={'X-Misbar-Lab-Key':key},json={'action':'activate','site':'misbar-lab-store'})
   self.assertEqual(response.status_code,200,response.get_json())
   self.assertEqual(response.get_json()['activated'],True)
  self.assertEqual(c.post('/api/connect/owner',headers={'X-Misbar-Lab-Key':key},json={'action':'deactivate','site':'misbar-lab-store'}).status_code,200)
if __name__=='__main__':unittest.main()

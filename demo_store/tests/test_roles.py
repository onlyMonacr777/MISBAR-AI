"""Run from MISBAR_FINAL: .venv\\Scripts\\python.exe -m unittest discover -s demo_store/tests -v"""
import os,sys,tempfile,unittest
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
_tmp=tempfile.TemporaryDirectory()
os.environ['VOLT_DB_PATH']=str(Path(_tmp.name)/'test.sqlite3')
os.environ['VOLT_OWNER_INVITE_CODE']='owner-test-code'
import app as web

class RoleFlowTests(unittest.TestCase):
 def setUp(self):
  self.client=web.app.test_client()
  with web.db() as c:c.execute('DELETE FROM orders');c.execute('DELETE FROM accounts')
 def csrf(self):
  self.client.get('/register')
  with self.client.session_transaction() as s:return s['csrf']
 def register(self,email,role,code=''):
  return self.client.post('/register',data={'csrf':self.csrf(),'name':'تجربة','email':email,'password':'strong-demo-passphrase','role':role,'owner_code':code},follow_redirects=False)
 def test_customer_cannot_see_owner_dashboard(self):
  r=self.register('buyer@example.test','customer')
  self.assertEqual(r.status_code,302)
  self.assertEqual(self.client.get('/owner').status_code,403)
  self.assertEqual(self.client.get('/api/owner/summary').status_code,403)
 def test_owner_requires_invite_and_may_view_panel(self):
  bad=self.register('owner@example.test','owner','incorrect')
  self.assertEqual(bad.status_code,200)
  self.assertIn('رمز دعوة',bad.get_data(as_text=True))
  ok=self.register('owner@example.test','owner','owner-test-code')
  self.assertEqual(ok.status_code,302)
  self.assertIn('/owner',ok.headers['Location'])
  self.assertEqual(self.client.get('/owner').status_code,200)
  self.assertEqual(self.client.post('/api/orders/demo',json={'items':['nova']},headers={'X-CSRF-Token':self.csrf()}).status_code,403)
 def test_customer_order_is_persisted_server_side(self):
  self.register('second@example.test','customer')
  token=self.csrf()
  no_csrf=self.client.post('/api/orders/demo',json={'items':['nova']})
  self.assertEqual(no_csrf.status_code,403)
  invalid=self.client.post('/api/orders/demo',json={'items':['fake']},headers={'X-CSRF-Token':token})
  self.assertEqual(invalid.status_code,400)
  good=self.client.post('/api/orders/demo',json={'items':['nova','aura']},headers={'X-CSRF-Token':token})
  self.assertEqual(good.status_code,200)
  self.assertEqual(good.get_json()['total'],3598)
  self.assertIn('#',self.client.get('/my-orders').get_data(as_text=True))
 def test_anonymous_no_private_access(self):
  self.assertEqual(self.client.get('/owner').status_code,302)
  self.assertEqual(self.client.get('/my-orders').status_code,302)
  self.assertEqual(self.client.post('/api/orders/demo',json={'items':['nova']}).status_code,302)

if __name__=='__main__':unittest.main()

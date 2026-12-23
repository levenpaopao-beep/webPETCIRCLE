"""工作台管理员接入；使用虚构凭据及隔离数据库，不读取正式密码。"""
import hashlib, json, secrets, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from server import app
from server import test_app as test_helpers

class WorkbenchAdminTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=(app.STATE,app.DB)
  app.STATE=Path(self.tmp.name);app.DB=app.STATE/'site.sqlite';app.init();app.ATTEMPTS.clear()
  self.path=app.STATE/'accounts.json';self.names=['leven','皮蛋','吴琼','华磊','晓娟'];self.password='short7'
  self.accounts=[{'username':n,'owner':n,'role':'admin','enabled':True,'password_salt':'test-salt','password_hash':hashlib.sha256(('test-salt:'+self.password).encode()).hexdigest()} for n in self.names+['未授权管理员']]
  self.accounts.append({**self.accounts[0],'username':'店长','role':'owner'})
  self.save();self.env=patch.dict(app.os.environ,{'PETCIRCLE_WORKBENCH_ACCOUNTS':str(self.path)});self.env.start()
  app.enable_workbench_admins(self.names)
  self.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler);self.base='http://127.0.0.1:'+str(self.server.server_port)
  self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
 def tearDown(self):
  self.server.shutdown();self.server.server_close();self.env.stop();app.STATE,app.DB=self.old;self.tmp.cleanup();app.ATTEMPTS.clear()
 def save(self):self.path.write_text(json.dumps({'accounts':self.accounts},ensure_ascii=False))
 def request(self,client,path,body=None,status=200):
  # Reuse the HTTP assertion helper without inheriting the unrelated test suite.
  return test_helpers.SiteTests.req.__func__(self,client,path,body,status)
 def login(self,name,password=None,status=200):
  client=test_helpers.SiteTests.client();self.request(client,'/login',{'email':name,'password':password or self.password,'admin':True},status);return client
 def test_five_accounts_and_idempotent_provisioning(self):
  app.enable_workbench_admins(self.names)
  for name in self.names:
   client=self.login(name);self.assertEqual(self.request(client,'/me')['user']['role'],'admin');self.request(client,'/admin/customers')
  with app.connect() as c:self.assertEqual(c.execute("SELECT count(*) FROM users WHERE password LIKE 'workbench:%'").fetchone()[0],5)
 def test_unapproved_owner_and_customer_entry_denied(self):
  for name in ['店长','未授权管理员']:self.login(name,status=400)
  client=test_helpers.SiteTests.client();self.request(client,'/login',{'email':'leven','password':self.password},400)
  self.request(client,'/register',{'email':'leven','password':'testpassword12'},400)
  self.login('leven','wrongpass',400)
 def test_disable_and_role_change_revoke_existing_session(self):
  for field,value in [('enabled',False),('role','unsupported')]:
   client=self.login('leven');self.accounts[0][field]=value;self.save()
   self.assertIsNone(self.request(client,'/me')['user']);self.request(client,'/admin/customers',status=403);self.login('leven',status=400)
   self.accounts[0][field]=True if field=='enabled' else 'admin';self.save()
 def test_changed_password_and_missing_source(self):
  self.accounts[0]['password_hash']=hashlib.sha256(b'test-salt:newpass8').hexdigest();self.save()
  self.login('leven',status=400);client=self.login('leven','newpass8')
  with patch.dict(app.os.environ,{'PETCIRCLE_WORKBENCH_ACCOUNTS':str(self.path)+'.missing'}):
   self.assertIsNone(self.request(client,'/me')['user']);self.login('leven','newpass8',400)
 def test_explicit_owner_and_production_grants(self):
  self.accounts.append({**self.accounts[0],'username':'生产同事','role':'production'});self.save()
  app.enable_workbench_admins(['店长','生产同事'])
  for name in ['店长','生产同事']:
   client=self.login(name);self.assertEqual(self.request(client,'/me')['user']['role'],'admin');self.request(client,'/admin/customers')
  self.accounts[-1]['enabled']=False;self.save();self.login('生产同事',status=400)
 def test_modules_permission_check(self):
  self.accounts.append({**self.accounts[0],'username':'无官网权限','role':'production','modules':['orders']})
  self.accounts.append({**self.accounts[0],'username':'有官网权限','role':'production','modules':['website']})
  self.accounts.append({**self.accounts[0],'username':'有系统管理权限','role':'owner','modules':['system_admin']})
  self.save()
  with self.assertRaises(ValueError):app.enable_workbench_admins(['无官网权限'])
  app.enable_workbench_admins(['有官网权限','有系统管理权限'])
  for name in ['有官网权限','有系统管理权限']:
   client=self.login(name);self.assertEqual(self.request(client,'/me')['user']['role'],'admin')
  self.accounts[-2]['modules']=['orders'];self.save()
  self.login('有官网权限',status=400)

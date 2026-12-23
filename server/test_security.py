"""公开注册、会话和跨站防护回归；全部使用隔离虚构账号。"""
import hashlib,json,secrets,sqlite3,subprocess,sys,time,unittest,urllib.request,urllib.error
from unittest.mock import patch
from server import app,security
from server import test_workbench_admins as fixtures

class SecurityTests(unittest.TestCase):
 setUp=fixtures.WorkbenchAdminTests.setUp
 tearDown=fixtures.WorkbenchAdminTests.tearDown
 save=fixtures.WorkbenchAdminTests.save
 request=fixtures.WorkbenchAdminTests.request
 login=fixtures.WorkbenchAdminTests.login
 def raw(self,client,path,body,headers):
  req=urllib.request.Request(self.base+'/api'+path,data=body,headers=headers)
  try:return client.open(req)
  except urllib.error.HTTPError as e:return e
 def customer(self,email=None):
  client=fixtures.test_helpers.SiteTests.client()
  self.request(client,'/register',{'email':email or secrets.token_hex(6)+'@example.com','password':'safepassword12','contact':'Buyer','company':'Shop','country':'UK'})
  return client
 def test_csrf_and_cross_site(self):
  client=fixtures.test_helpers.SiteTests.client();body=json.dumps({'email':'leven','password':self.password,'admin':True}).encode()
  with self.raw(client,'/login',body,{'Content-Type':'application/json'}) as r:self.assertEqual(r.status,403)
  token=self.request(client,'/security-token')['token']
  for headers in [{'X-CSRF-Token':'wrong'},{'X-CSRF-Token':token,'Origin':'https://evil.example'},{'X-CSRF-Token':token,'Sec-Fetch-Site':'cross-site'}]:
   with self.raw(client,'/login',body,{'Content-Type':'application/json',**headers}) as r:self.assertEqual(r.status,403)
  self.assertEqual(self.request(client,'/security-token')['token'],token)
  self.login('leven')
 def test_register_limit_survives_new_process(self):
  for _ in range(5):self.customer()
  self.request(fixtures.test_helpers.SiteTests.client(),'/register',{'email':'six@example.com','password':'safepassword12','contact':'Buyer','company':'Shop','country':'UK'},429)
  script='from server import security; print(security.auth_gate('+repr(str(app.STATE))+',"register","127.0.0.1","new@example.com")[0])'
  self.assertEqual(subprocess.check_output([sys.executable,'-c',script],cwd=app.ROOT,text=True).strip(),'False')
  self.login('leven')
 def test_same_account_distributed_failures_and_log_redaction(self):
  for i in range(8):
   client=fixtures.test_helpers.SiteTests.client();token=self.request(client,'/security-token')['token']
   body=json.dumps({'email':'leven','password':'private-wrong-value','admin':True}).encode()
   with self.raw(client,'/login',body,{'Content-Type':'application/json','X-CSRF-Token':token,'X-Real-IP':f'198.51.100.{i+1}'}) as r:self.assertEqual(r.status,400)
  self.login('leven',status=429)
  with security.connect(app.STATE) as c:
   logs=repr(c.execute('SELECT * FROM events').fetchall());self.assertIn('login_failed',logs);self.assertIn('auth_throttled',logs);self.assertNotIn('private-wrong-value',logs);self.assertNotIn('leven',logs)
 def test_admin_idle_absolute_and_password_revocation(self):
  for column,age in [('last_seen',1801),('created_at',8*3600+1)]:
   client=self.login('leven')
   with app.connect() as c:c.execute('UPDATE sessions SET '+column+'=?',(time.time()-age,))
   self.assertIsNone(self.request(client,'/me')['user']);self.request(client,'/admin/customers',status=403)
  client=self.login('leven');self.accounts[0]['password_hash']=hashlib.sha256(b'test-salt:newpass8').hexdigest();self.save()
  self.assertIsNone(self.request(client,'/me')['user']);self.login('leven','newpass8')
 def test_customer_lifetime_and_legacy_session_revoked(self):
  client=self.customer()
  with app.connect() as c:
   row=c.execute('SELECT * FROM sessions').fetchone();self.assertAlmostEqual(row['expires']-row['created_at'],7*86400,delta=1)
   c.execute("UPDATE sessions SET credential_fingerprint=''")
  self.assertIsNone(self.request(client,'/me')['user'])
 def test_small_auth_body_and_json_only(self):
  client=fixtures.test_helpers.SiteTests.client();token=self.request(client,'/security-token')['token']
  for body,content in [(b' '*8193,'application/json'),(b'{}','text/plain')]:
   with self.raw(client,'/login',body,{'Content-Type':content,'X-CSRF-Token':token}) as r:self.assertEqual(r.status,400)
 def test_admin_action_audit(self):
  client=self.login('leven');self.request(client,'/admin/categories',{'categories':self.request(client,'/categories')['categories']})
  with security.connect(app.STATE) as c:self.assertTrue(c.execute("SELECT 1 FROM events WHERE kind='admin_action' AND route='/api/admin/categories' AND actor IS NOT NULL").fetchone())
 def test_bounded_server_saturation(self):
  server=app.BoundedHTTPServer(('127.0.0.1',0),app.Handler)
  class Fake:
   def __init__(self):self.data=b''
   def sendall(self,data):self.data+=data
   def shutdown(self,*args):pass
   def close(self):pass
  try:
   for _ in range(12):self.assertTrue(server.slots.acquire(False))
   connection=Fake();server.process_request(connection,('127.0.0.1',1));self.assertIn(b'503',connection.data)
   for _ in range(12):server.slots.release()
  finally:server.server_close()

 def test_production_origin_and_host_cookies(self):
  client=fixtures.test_helpers.SiteTests.client()
  with patch.dict(app.os.environ,{'PETCIRCLE_PUBLIC_ORIGIN':'https://www.petcirclevip.com'}):
   with client.open(self.base+'/api/security-token') as response:
    token=json.load(response)['token'];cookie=response.headers['Set-Cookie'];self.assertIn('__Host-petcircle_csrf=',cookie);self.assertIn('Secure',cookie)
   body=json.dumps({'email':'leven','password':self.password,'admin':True}).encode()
   headers={'Content-Type':'application/json','Origin':'https://www.petcirclevip.com','X-CSRF-Token':token,'Cookie':'__Host-petcircle_csrf='+token}
   with self.raw(client,'/login',body,headers) as response:
    self.assertEqual(response.status,200);cookie=response.headers['Set-Cookie'];self.assertTrue(cookie.startswith('__Host-petcircle_session='));self.assertIn('Secure',cookie);self.assertIn('Max-Age=28800',cookie)
   headers['Origin']='http://www.petcirclevip.com'
   with self.raw(client,'/login',body,headers) as response:self.assertEqual(response.status,403)

 def test_background_polling_does_not_extend_admin_idle(self):
  client=self.login('leven');seen=time.time()-100
  with app.connect() as c:c.execute('UPDATE sessions SET last_seen=?',(seen,))
  for path in ['/me','/admin/summary','/admin/quotes']:self.request(client,path)
  with app.connect() as c:self.assertEqual(c.execute('SELECT last_seen FROM sessions').fetchone()[0],seen)
  self.request(client,'/admin/customers')
  with app.connect() as c:self.assertGreater(c.execute('SELECT last_seen FROM sessions').fetchone()[0],seen)

 def test_database_connections_close_after_request_scope(self):
  for connection in [app.connect(),security.connect(app.STATE)]:
   with connection as c:self.assertEqual(c.execute('SELECT 1').fetchone()[0],1)
   with self.assertRaises(sqlite3.ProgrammingError):connection.execute('SELECT 1')

 def test_privileged_counters_exempt_from_public_eviction(self):
  security.consume(app.STATE,[('login_failures','victim@example.com',8,900,True),('login_ip','198.51.100.10',30,300,True),('email_code_global','register',1000,86400,True)])
  now=time.time()
  with security.connect(app.STATE) as c:
   c.executemany('INSERT INTO counters(kind,subject,start,count,expires) VALUES(?,?,?,?,?)',[('visit_page',f'v-{i}',now,1,now+300) for i in range(20000)])
  ok,retry=security.consume(app.STATE,[('visit_page','overflow-visitor',180,60,True)])
  self.assertTrue(ok);self.assertEqual(retry,0)
  ok_login,retry_login=security.consume(app.STATE,[('login_failures','new-victim@example.com',8,900,True)])
  self.assertTrue(ok_login);self.assertEqual(retry_login,0)
  with security.connect(app.STATE) as c:
   for kind,subject in [('login_failures','victim@example.com'),('login_ip','198.51.100.10'),('email_code_global','register')]:
    self.assertIsNotNone(c.execute('SELECT count FROM counters WHERE kind=? AND subject=?',(kind,security.identity(app.STATE,subject))).fetchone())

 def test_register_email_code_ip_not_double_deducted(self):
  client=fixtures.test_helpers.SiteTests.client()
  with patch.dict(app.os.environ,{'RESEND_API_KEY':'test-key','PETCIRCLE_EMAIL_FROM':'noreply@example.com'}),patch('server.email_verification.send_email'):
   self.request(client,'/register/email-code',{'email':'once@example.com','language':'en'})
  with security.connect(app.STATE) as c:
   row=c.execute('SELECT count FROM counters WHERE kind=? AND subject=?',('email_code_ip',security.identity(app.STATE,'127.0.0.1'))).fetchone()
   self.assertEqual(row[0],1)

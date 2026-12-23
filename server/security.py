"""持久化限流与安全事件；不保存密码、令牌或请求正文。"""
import hashlib,hmac,os,secrets,sqlite3,time,threading
from pathlib import Path

class ClosingConnection(sqlite3.Connection):
 def __exit__(self,*args):
  try:return super().__exit__(*args)
  finally:self.close()

_SECRET_LOCK=threading.Lock()
def secret(state):
 with _SECRET_LOCK:return _read_secret(state)

def _read_secret(state):
 p=Path(state)/'security.key'
 try:
  fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 except FileExistsError:pass
 else:
  with os.fdopen(fd,'wb') as f:f.write(secrets.token_bytes(32))
 return p.read_bytes()

def connect(state):
 p=Path(state)/'security.sqlite';c=sqlite3.connect(p,timeout=5,factory=ClosingConnection)
 os.chmod(p,0o600)
 c.executescript('''CREATE TABLE IF NOT EXISTS counters(kind TEXT,subject TEXT,start REAL,count INTEGER,expires REAL DEFAULT 0,PRIMARY KEY(kind,subject));
 CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,stamp REAL,kind TEXT,subject TEXT,actor INTEGER,route TEXT);''')
 cols={r[1] for r in c.execute('PRAGMA table_info(counters)').fetchall()}
 if 'expires' not in cols:
  c.execute('ALTER TABLE counters ADD COLUMN expires REAL DEFAULT 0')
 return c

def identity(state,value):return hmac.new(secret(state),str(value).encode(),hashlib.sha256).hexdigest()

def audit(state,kind,identity_value='',actor=None,route=''):
 with connect(state) as c:
  c.execute('INSERT INTO events(stamp,kind,subject,actor,route) VALUES(?,?,?,?,?)',(time.time(),kind,identity(state,identity_value),actor,route[:120]))
  c.execute('DELETE FROM events WHERE id <= (SELECT COALESCE(MAX(id),0)-10000 FROM events) OR stamp<?',(time.time()-30*86400,))

PUBLIC_COUNTER_FILTER="kind NOT LIKE 'mfa_%' AND kind NOT LIKE 'admin_%' AND kind NOT IN ('login_failures','login_ip','email_code_global')"

def consume(state,buckets):
 """一次检查并更新所有计数，避免多线程越过限制；重启后继续有效。"""
 stamp=time.time()
 with connect(state) as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM counters WHERE (expires > 0 AND expires <= ?) OR (expires <= 0 AND start < ?)',(stamp,stamp-86400))
  rows=[]
  for kind,value,limit,window,increment in buckets:
   subject=identity(state,value);row=c.execute('SELECT start,count FROM counters WHERE kind=? AND subject=?',(kind,subject)).fetchone()
   is_privileged=kind.startswith(('mfa_','admin_')) or kind in ('login_failures','login_ip','email_code_global')
   if not row and increment and not is_privileged:
    public_count=c.execute(f"SELECT count(*) FROM counters WHERE {PUBLIC_COUNTER_FILTER}").fetchone()[0]
    if public_count>=20000:
     c.execute(f"DELETE FROM counters WHERE rowid IN (SELECT rowid FROM counters WHERE {PUBLIC_COUNTER_FILTER} ORDER BY expires ASC, count ASC LIMIT 1000)")
     public_count=c.execute(f"SELECT count(*) FROM counters WHERE {PUBLIC_COUNTER_FILTER}").fetchone()[0]
     if public_count>=20000:return False,60
   start,count=row if row and row[0]>stamp-window else (stamp,0)
   if count>=limit:return False,max(1,int(start+window-stamp)+1)
   if increment or (row and row[0]>stamp-window):
    rows.append((kind,subject,start,count+int(increment),start+window))
  if rows:
   c.executemany('INSERT OR REPLACE INTO counters(kind,subject,start,count,expires) VALUES(?,?,?,?,?)',rows)
 return True,0

def auth_gate(state,action,ip,account):
 buckets=[(action+'_ip',ip,5 if action=='register' else 30,3600 if action=='register' else 300,True)]
 if action=='register':buckets.append(('register_account',account,3,3600,True))
 else:buckets.append(('login_failures',account,8,900,False))
 ok,retry=consume(state,buckets)
 if not ok:audit(state,'auth_throttled',account,route=action)
 return ok,retry

def failure(state,account):consume(state,[('login_failures',account,1000000,900,True)])
def success(state,account):
 with connect(state) as c:c.execute('DELETE FROM counters WHERE kind=? AND subject=?',('login_failures',identity(state,account)))

def csrf_token(state):
 nonce=secrets.token_urlsafe(32);return nonce+'.'+hmac.new(secret(state),nonce.encode(),hashlib.sha256).hexdigest()
def valid_csrf(state,token):
 if not isinstance(token,str) or len(token)!=108 or '.' not in token:return False
 nonce,signature=token.split('.',1)
 return hmac.compare_digest(signature,hmac.new(secret(state),nonce.encode(),hashlib.sha256).hexdigest())

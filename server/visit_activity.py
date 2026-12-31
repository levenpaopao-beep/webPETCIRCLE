"""页面访问身份仅取自服务端会话；与只读日志汇总库分开写入。"""
import os,sqlite3,time,hashlib,hmac,secrets,re,json
from pathlib import Path
from server import security
from server.visit_records import normalize_ip

PAGES={'':'首页','home':'首页','products':'产品目录','collection':'产品目录','topic':'专题页','contact':'联系我们','contact_whatsapp':'点击WhatsApp询价','contact_inquiry':'点击快速询价','product':'商品详情','about':'关于我们','oem':'贴牌定制','quote':'询价单','cart':'询价单','account':'客户账户','admin':'管理后台','notfound':'页面未找到'}

def connect(state):
 p=Path(state)/'visit-activity.sqlite'
 c=sqlite3.connect(p,timeout=5,factory=security.ClosingConnection);c.row_factory=sqlite3.Row
 os.chmod(p,0o600)
 c.executescript('''CREATE TABLE IF NOT EXISTS page_events(id INTEGER PRIMARY KEY,stamp INTEGER,ip TEXT,actor INTEGER,role TEXT,label TEXT,page TEXT,browser TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS page_event_stamp ON page_events(stamp);
 CREATE TABLE IF NOT EXISTS own_ips(ip TEXT PRIMARY KEY,label TEXT NOT NULL);''')
 if 'browser' not in [r[1] for r in c.execute('PRAGMA table_info(page_events)')]:c.execute("ALTER TABLE page_events ADD COLUMN browser TEXT NOT NULL DEFAULT ''")
 if 'details' not in [r[1] for r in c.execute('PRAGMA table_info(page_events)')]:c.execute("ALTER TABLE page_events ADD COLUMN details TEXT NOT NULL DEFAULT '{}'")
 return c

def browser_token(state,value):
 if isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_-]{32}\.[0-9a-f]{64}',value):
  nonce,signature=value.split('.')
  if hmac.compare_digest(signature,hmac.new(security.secret(state),('visit-browser:'+nonce).encode(),hashlib.sha256).hexdigest()):return value
 nonce=secrets.token_urlsafe(24)
 return nonce+'.'+hmac.new(security.secret(state),('visit-browser:'+nonce).encode(),hashlib.sha256).hexdigest()

def record(state,ip,user,page,browser='',details=None):
 if page not in PAGES:raise ValueError('请选择有效页面')
 with connect(state) as c:
  c.execute('INSERT INTO page_events(stamp,ip,actor,role,label,page,browser,details) VALUES(?,?,?,?,?,?,?,?)',(int(time.time()),normalize_ip(ip),user['id'] if user else 0,user['role'] if user else 'guest',(user['email'] if user else '')[:254],PAGES[page],hashlib.sha256(browser.encode()).hexdigest() if browser else '',json.dumps(details or {},ensure_ascii=False,separators=(',',':'))))

def own_ips(state,payload=None):
 with connect(state) as c:
  if payload is not None:
   ip=normalize_ip(payload.get('ip',''));label=payload.get('label','')
   if not isinstance(label,str) or len(label)>80:raise ValueError('备注最多80字')
   if payload.get('remove') is True:c.execute('DELETE FROM own_ips WHERE ip=?',(ip,))
   else:c.execute('INSERT OR REPLACE INTO own_ips VALUES(?,?)',(ip,label.strip() or '自己人'))
  return [dict(r) for r in c.execute('SELECT ip,label FROM own_ips ORDER BY ip')]

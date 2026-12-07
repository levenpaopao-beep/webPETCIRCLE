"""重点IP和站内回访提醒；旧访问不提醒，不向站外发送消息。"""
import sqlite3,os,time
from pathlib import Path
from server import security
from server.visit_records import readonly,normalize_ip,GAP

def connect(state):
 path=Path(state)/'visit-watch.sqlite'
 c=sqlite3.connect(path,timeout=10,factory=security.ClosingConnection);c.row_factory=sqlite3.Row
 os.chmod(path,0o600)
 c.executescript('''CREATE TABLE IF NOT EXISTS watches(id INTEGER PRIMARY KEY,ip TEXT NOT NULL UNIQUE,label TEXT NOT NULL,enabled INTEGER NOT NULL,activated_at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY,watch_id INTEGER NOT NULL,generation REAL NOT NULL,visit_id INTEGER NOT NULL,ip TEXT NOT NULL,label TEXT NOT NULL,started INTEGER NOT NULL,last_seen INTEGER NOT NULL,created_at REAL NOT NULL,read_at REAL,UNIQUE(watch_id,generation,visit_id));
 CREATE INDEX IF NOT EXISTS notice_unread ON notices(read_at,started);
 CREATE INDEX IF NOT EXISTS notice_watch ON notices(watch_id,generation,started);''')
 return c

def save(state,payload):
 ip=normalize_ip(payload.get('ip',''));label=payload.get('label','');enabled=payload.get('enabled',True)
 if not isinstance(label,str) or not label.strip() or len(label)>80:raise ValueError('请填写80字以内的访客备注')
 if not isinstance(enabled,bool):raise ValueError('请选择有效关注状态')
 path=Path(state)/'visits.sqlite'
 if not path.is_file():raise ValueError('访问记录尚未准备好')
 with readonly(path) as source:
  if not source.execute('SELECT 1 FROM visitors WHERE ip=?',(ip,)).fetchone():raise ValueError('未找到该访客记录')
 with connect(state) as c:
  c.execute('BEGIN IMMEDIATE')
  previous=c.execute('SELECT * FROM watches WHERE ip=?',(ip,)).fetchone()
  activated=previous['activated_at'] if previous and (previous['enabled'] or not enabled) else time.time()
  c.execute('INSERT INTO watches(ip,label,enabled,activated_at) VALUES(?,?,?,?) ON CONFLICT(ip) DO UPDATE SET label=excluded.label,enabled=excluded.enabled,activated_at=excluded.activated_at',(ip,label.strip(),int(enabled),activated))
 return summary(state)

def mark_read(state,payload):
 value=payload.get('id')
 if not isinstance(value,int) or isinstance(value,bool) or value<=0:raise ValueError('请选择有效回访提醒')
 with connect(state) as c:
  if not c.execute('SELECT 1 FROM notices WHERE id=?',(value,)).fetchone():raise ValueError('未找到该回访提醒')
  c.execute('UPDATE notices SET read_at=COALESCE(read_at,?) WHERE id=?',(time.time(),value))
 return summary(state)

def summary(state,page=None):
 empty={'watches':[],'unreadCount':0,'notices':[],'total':0,'page':1,'pages':1,'pageSize':20}
 path=Path(state)/'visit-watch.sqlite'
 if not path.is_file():return empty
 with readonly(path) as c:
  data={**empty,'watches':[dict(r) for r in c.execute('SELECT ip,label,enabled,activated_at AS activatedAt FROM watches ORDER BY enabled DESC,id')],'unreadCount':c.execute('SELECT count(*) FROM notices WHERE read_at IS NULL').fetchone()[0]}
  if page is not None:
   try:page=int(page)
   except (TypeError,ValueError):raise ValueError('请选择有效页码')
   if not 1<=page<=1000000:raise ValueError('请选择有效页码')
   total=c.execute('SELECT count(*) FROM notices').fetchone()[0];pages=max(1,(total+19)//20);page=min(page,pages)
   data.update(total=total,pages=pages,page=page,notices=[dict(r) for r in c.execute('SELECT id,ip,label,started AS visitedAt,last_seen AS lastSeen,read_at AS readAt FROM notices ORDER BY read_at IS NOT NULL,started DESC,id DESC LIMIT 20 OFFSET ?',((page-1)*20,))])
  return data

def process(state):
 """由既有每分钟采集进程调用；写已有的站内提醒库，不改访问或经营资料。"""
 if not (Path(state)/'visit-watch.sqlite').is_file() or not (Path(state)/'visits.sqlite').is_file():return 0
 created=0
 with readonly(Path(state)/'visits.sqlite') as source,connect(state) as c:
  c.execute('BEGIN IMMEDIATE')
  for watch in c.execute('SELECT * FROM watches WHERE enabled=1').fetchall():
   for visit in source.execute('SELECT * FROM visits WHERE ip=? AND started>? ORDER BY started,id',(watch['ip'],watch['activated_at'])):
    previous=c.execute('SELECT * FROM notices WHERE watch_id=? AND generation=? AND (visit_id=? OR (started<=? AND last_seen>=?)) ORDER BY id LIMIT 1',(watch['id'],watch['activated_at'],visit['id'],visit['last_seen']+GAP,visit['started']-GAP)).fetchone()
    if previous:
     c.execute('UPDATE notices SET started=min(started,?),last_seen=max(last_seen,?) WHERE id=?',(visit['started'],visit['last_seen'],previous['id']))
    else:
     c.execute('INSERT INTO notices(watch_id,generation,visit_id,ip,label,started,last_seen,created_at) VALUES(?,?,?,?,?,?,?,?)',(watch['id'],watch['activated_at'],visit['id'],watch['ip'],watch['label'],visit['started'],visit['last_seen'],time.time()));created+=1
 return created

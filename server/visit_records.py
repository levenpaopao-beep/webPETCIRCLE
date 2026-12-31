"""只读官网日志汇总：同一IP相邻活动超过30分钟才记新访问。"""
import gzip,hashlib,ipaddress,json,os,sqlite3,time
from datetime import datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from server import security, visit_bots

GAP=1800
HOSTS={'www.petcirclevip.com','petcirclevip.com'}
TZ=ZoneInfo('Asia/Shanghai')

def normalize_ip(value):
    if not isinstance(value,str):raise ValueError("无效IP")
    try:ip=ipaddress.ip_address(value)
    except ValueError:raise ValueError('请输入有效IP') from None
    if isinstance(ip,ipaddress.IPv6Address) and ip.ipv4_mapped:ip=ip.ipv4_mapped
    return str(ip)

def readonly(path):
    c=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=5,factory=security.ClosingConnection);c.row_factory=sqlite3.Row
    return c

def initialize(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    new=not path.exists()
    c=sqlite3.connect(path,timeout=10,factory=security.ClosingConnection);c.row_factory=sqlite3.Row
    if new:os.chmod(path,0o600)
    c.executescript('''CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS visitors(ip TEXT PRIMARY KEY,country TEXT NOT NULL,first_seen INTEGER NOT NULL,last_seen INTEGER NOT NULL,visit_count INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS visits(id INTEGER PRIMARY KEY,ip TEXT NOT NULL,started INTEGER NOT NULL,last_seen INTEGER NOT NULL);
    CREATE UNIQUE INDEX IF NOT EXISTS visit_ip_started ON visits(ip,started);
    CREATE INDEX IF NOT EXISTS visit_started ON visits(started);
    CREATE TABLE IF NOT EXISTS page_events(id INTEGER PRIMARY KEY,stamp INTEGER,ip TEXT,actor INTEGER,role TEXT,label TEXT,page TEXT,browser TEXT NOT NULL DEFAULT '');
    CREATE INDEX IF NOT EXISTS page_event_ip_stamp ON page_events(ip,stamp);
    CREATE TABLE IF NOT EXISTS signals(ip TEXT,stamp INTEGER,reason TEXT,PRIMARY KEY(ip,stamp,reason));
    CREATE TABLE IF NOT EXISTS traffic_tags(ip TEXT NOT NULL,stamp INTEGER NOT NULL,kind TEXT NOT NULL,label TEXT NOT NULL,PRIMARY KEY(ip,stamp,kind,label));
    CREATE INDEX IF NOT EXISTS traffic_tag_ip_stamp ON traffic_tags(ip,stamp);
    CREATE TABLE IF NOT EXISTS own_ips(ip TEXT PRIMARY KEY,label TEXT);
    CREATE TABLE IF NOT EXISTS request_marks(fingerprint TEXT PRIMARY KEY,ip TEXT,stamp INTEGER);
    CREATE INDEX IF NOT EXISTS request_mark_time ON request_marks(stamp);
    CREATE TABLE IF NOT EXISTS cursors(device INTEGER,inode INTEGER,position INTEGER NOT NULL,prefix TEXT NOT NULL DEFAULT '',PRIMARY KEY(device,inode));''')
    if 'prefix' not in [r[1] for r in c.execute('PRAGMA table_info(cursors)')]:c.execute("ALTER TABLE cursors ADD COLUMN prefix TEXT NOT NULL DEFAULT ''")
    if 'browser' not in [r[1] for r in c.execute('PRAGMA table_info(page_events)')]:c.execute("ALTER TABLE page_events ADD COLUMN browser TEXT NOT NULL DEFAULT ''")
    if 'details' not in [r[1] for r in c.execute('PRAGMA table_info(page_events)')]:c.execute("ALTER TABLE page_events ADD COLUMN details TEXT NOT NULL DEFAULT '{}'")
    c.execute('CREATE INDEX IF NOT EXISTS page_event_browser ON page_events(browser,role)')
    return c

class CountryLookup:
    def __init__(self,path=None):
        self.c=readonly(path) if path and Path(path).is_file() else None
        self.version=dict(self.c.execute('SELECT key,value FROM metadata')) if self.c else {}
    def country(self,value):
        ip=ipaddress.ip_address(value)
        if not self.c or not ip.is_global:return ''
        key=f'{int(ip):032x}';row=self.c.execute('SELECT last,country FROM ranges WHERE family=? AND first<=? ORDER BY first DESC LIMIT 1',(ip.version,key)).fetchone()
        return row['country'] if row and key<=row['last'] and row['country']!='ZZ' else ''
    def close(self):
        if self.c:self.c.close()

def add_activity(c,ip,stamp):
    """乱序/重复/轮转重读均可合并；晚到记录可以连接两个已知访问。"""
    previous=c.execute('SELECT * FROM visits WHERE ip=? AND started<=? ORDER BY started DESC LIMIT 1',(ip,stamp)).fetchone()
    following=c.execute('SELECT * FROM visits WHERE ip=? AND started>? ORDER BY started LIMIT 1',(ip,stamp)).fetchone()
    left=previous if previous and stamp-previous['last_seen']<=GAP else None
    right=following if following and following['started']-stamp<=GAP else None
    if left:
        if right:
            c.execute('DELETE FROM visits WHERE id=?',(right['id'],))
            c.execute('UPDATE visits SET last_seen=? WHERE id=?',(max(stamp,left['last_seen'],right['last_seen']),left['id']))
        elif stamp>left['last_seen']:c.execute('UPDATE visits SET last_seen=? WHERE id=?',(stamp,left['id']))
        else:return False
    elif right:c.execute('UPDATE visits SET started=? WHERE id=?',(stamp,right['id']))
    else:c.execute('INSERT INTO visits(ip,started,last_seen) VALUES(?,?,?)',(ip,stamp,stamp))
    return True

def collect(path,files,country_path=None):
    files=[Path(p) for p in files]
    if not files or any(not p.is_file() for p in files):raise ValueError('官网访问日志暂不可读取')
    lookup=CountryLookup(country_path);changed=set();parsed=0;skipped=0;earliest=None
    try:
        with initialize(path) as c:
            c.execute('BEGIN IMMEDIATE')
            metadata=dict(c.execute('SELECT key,value FROM metadata'))
            for p in files:
                with (gzip.open(p,'rb') if p.suffix=='.gz' else p.open('rb')) as stream:
                    stat=os.fstat(stream.fileno());head=stream.readline(65537);prefix=hashlib.sha256(head).hexdigest() if head.endswith(b'\n') else ''
                    cursor=c.execute('SELECT position,prefix FROM cursors WHERE device=? AND inode=?',(stat.st_dev,stat.st_ino)).fetchone()
                    position=cursor[0] if cursor and cursor['prefix']==prefix and metadata.get('analyticsVersion')=='2' else 0
                    if p.suffix!='.gz' and stat.st_size<position:position=0
                    stream.seek(position)
                    while True:
                        line=stream.readline(65537)
                        if not line:break
                        if not line.endswith(b'\n'):
                            # A writer may still be appending. Never advance past a partial record.
                            if len(line)<=65536:break
                            while line and not line.endswith(b'\n'):line=stream.readline(65537)
                            position=stream.tell();skipped+=1;continue
                        position=stream.tell()
                        try:
                            row=json.loads(line)
                            if row.get('host','').lower() not in HOSTS:continue
                            if row.get('uri') in ['/api/health','/.well-known/acme-challenge/']:continue
                            ip=normalize_ip(row['ip']);dt=datetime.fromisoformat(row['time'].replace('Z','+00:00'))
                            if dt.tzinfo is None:raise ValueError()
                            stamp=int(dt.timestamp())
                            if not 946684800<=stamp<=time.time()+300:raise ValueError()
                        except (ValueError,KeyError,TypeError,AttributeError):skipped+=1;continue
                        parsed+=1;earliest=min(earliest,stamp) if earliest is not None else stamp
                        if add_activity(c,ip,stamp):changed.add(ip)
                        uri=str(row.get('uri','')).split('?')[0].lower()
                        if not uri.startswith(('/assets/','/images/','/brand/','/home/')) and not uri.endswith(('.png','.jpg','.jpeg','.webp','.svg','.ico','.css','.js','.woff','.woff2')):
                            c.execute('INSERT OR IGNORE INTO request_marks VALUES(?,?,?)',(hashlib.sha256(line+str(position).encode()).hexdigest(),ip,stamp))
                        if any(token in uri for token in ['/.env','/.git/','/wp-admin','/wp-login.php','/xmlrpc.php','/phpmyadmin']):
                            c.execute('INSERT OR IGNORE INTO signals VALUES(?,?,?)',(ip,stamp,'扫描敏感或不存在的管理入口'))
                        tag=visit_bots.classify_ua(row.get('ua',''))
                        if tag:
                            c.execute('INSERT OR IGNORE INTO traffic_tags VALUES(?,?,?,?)',(ip,stamp,tag[0],tag[1]))
                c.execute('INSERT OR REPLACE INTO cursors VALUES(?,?,?,?)',(stat.st_dev,stat.st_ino,position,prefix))
            c.execute("INSERT OR IGNORE INTO signals SELECT ip,min(stamp),'短时间内请求异常密集（每分钟至少120次，已排除静态资源）' FROM request_marks GROUP BY ip,CAST(stamp/60 AS INTEGER) HAVING count(*)>=120")
            c.execute('DELETE FROM request_marks WHERE stamp<?',(int(time.time())-30*86400,))
            activity=Path(path).parent/'visit-activity.sqlite'
            if activity.is_file():
                with readonly(activity) as source:
                    since=int(metadata.get('activityCursor','0'))
                    for event in source.execute('SELECT * FROM page_events WHERE id>? ORDER BY id',(since,)):
                        c.execute('INSERT OR IGNORE INTO page_events(id,stamp,ip,actor,role,label,page,browser,details) VALUES(?,?,?,?,?,?,?,?,?)',tuple(event[k] if k in event.keys() else ('{}' if k=='details' else '') for k in ['id','stamp','ip','actor','role','label','page','browser','details']))
                        if add_activity(c,event['ip'],event['stamp']):changed.add(event['ip'])
                        since=event['id']
                    c.execute('DELETE FROM own_ips')
                    c.executemany('INSERT INTO own_ips VALUES(?,?)',[tuple(r) for r in source.execute('SELECT ip,label FROM own_ips')])
                    c.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',('activityCursor',str(since)))
            version=lookup.version.get('release','')
            if version!=metadata.get('countryVersion',''):changed.update(r[0] for r in c.execute('SELECT ip FROM visitors'))
            for ip in changed:
                first,last,count=c.execute('SELECT min(started),max(last_seen),count(*) FROM visits WHERE ip=?',(ip,)).fetchone()
                c.execute('INSERT OR REPLACE INTO visitors VALUES(?,?,?,?,?)',(ip,lookup.country(ip),first,last,count))
            if earliest is not None:
                earliest=min(earliest,int(metadata.get('coverageStart',earliest)));c.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',('coverageStart',str(earliest)))
            c.executemany('INSERT OR REPLACE INTO metadata VALUES(?,?)',[('analyticsVersion','2'),('updatedAt',str(int(time.time()))),('countryVersion',version),('countryProvider','DB-IP' if lookup.c else ''),('earlierHistory','unknown')])
        return {'parsed':parsed,'skipped':skipped,'changedIps':len(changed)}
    finally:lookup.close()

def query_options(q):
    def one(name,default=''):return q.get(name,[default])[0]
    def date_bound(name,end=False):
        value=one(name)
        if not value:return None
        try:dt=datetime.strptime(value,'%Y-%m-%d').replace(tzinfo=TZ)
        except (ValueError,TypeError):raise ValueError('请选择有效日期')
        return int((dt+timedelta(days=1) if end else dt).timestamp())
    start,end=date_bound('start'),date_bound('end',True)
    if start is not None and end is not None and start>=end:raise ValueError('结束日期不能早于开始日期')
    try:page=int(one('page','1'));size=int(one('pageSize','20'))
    except (ValueError,TypeError):raise ValueError('请选择有效页码')
    if page<1 or page>1000000 or size not in [10,20,50]:raise ValueError('请选择有效页码')
    country=one('country');ip=one('ip').strip().lower()
    if len(ip)>45 or any(ch not in '0123456789abcdef:.' for ch in ip):raise ValueError('请输入有效IP或IP片段')
    if country and country!='unknown' and (len(country)!=2 or not country.isascii() or not country.isalpha() or not country.isupper()):raise ValueError('请选择有效国家或地区')
    return {'start':start,'end':end,'page':page,'pageSize':size,'country':country,'ip':ip}

def report(path,q):
    options=query_options(q)
    empty={'available':False,'visitors':[],'visits':[],'total':0,'pages':1,'page':1,'pageSize':options['pageSize'],'summary':{'ips':0,'visits':0},'countries':[],'coverageStart':None,'updatedAt':None,'countryVersion':'','countryProvider':'','earlierHistory':'unknown'}
    if not Path(path).is_file():return empty
    with readonly(path) as c:
        meta=dict(c.execute('SELECT key,value FROM metadata'))
        if not meta.get('updatedAt'):return empty
        where=[];args=[]
        for column,op,key in [('s.started','>=','start'),('s.started','<','end')]:
            if options[key] is not None:where.append(column+op+'?');args.append(options[key])
        if options['ip']:where.append('s.ip LIKE ?');args.append('%'+options['ip']+'%')
        if options['country']:where.append('v.country=?');args.append('' if options['country']=='unknown' else options['country'])
        clause=(' WHERE '+' AND '.join(where)) if where else ''
        base=' FROM visits s JOIN visitors v ON v.ip=s.ip'+clause
        total,count=c.execute('SELECT count(DISTINCT s.ip),count(*)'+base,args).fetchone();pages=max(1,(total+options['pageSize']-1)//options['pageSize']);page=min(options['page'],pages)
        data={**empty,'available':True,'total':total,'pages':pages,'page':page,'summary':{'ips':total,'visits':count},'coverageStart':int(meta['coverageStart']) if meta.get('coverageStart') else None,'updatedAt':int(meta['updatedAt']),'countryVersion':meta.get('countryVersion',''),'countryProvider':meta.get('countryProvider','')}
        data['countries']=[r[0] for r in c.execute('SELECT DISTINCT country FROM visitors ORDER BY country')]
        if q.get('detail')==['1']:
            if not options['ip']:raise ValueError('请选择要查看的IP')
            ip=normalize_ip(options['ip'])
            # Compute ordinal on the entire recorded history before applying the date filter.
            sql='WITH numbered AS (SELECT *,row_number() OVER (ORDER BY started) AS ordinal FROM visits WHERE ip=?) SELECT s.ordinal,s.started AS firstSeen,s.last_seen AS lastSeen,v.country'+ ' FROM numbered s JOIN visitors v ON v.ip=s.ip'+clause+' ORDER BY s.started DESC LIMIT ? OFFSET ?'
            detail_args=[ip,*args,options['pageSize'],(page-1)*options['pageSize']]
            detail_count=c.execute('SELECT count(*)'+base+' AND s.ip=?' if clause else 'SELECT count(*)'+base+' WHERE s.ip=?',[*args,ip]).fetchone()[0]
            data['total']=detail_count;data['pages']=max(1,(detail_count+options['pageSize']-1)//options['pageSize']);data['page']=min(options['page'],data['pages']);detail_args[-1]=(data['page']-1)*options['pageSize']
            data['visits']=[dict(r) for r in c.execute(sql,detail_args)]
        else:
            sql='SELECT s.ip,v.country,min(s.started) AS firstSeen,max(s.last_seen) AS lastSeen,count(*) AS visitCount'+base+' GROUP BY s.ip ORDER BY lastSeen DESC,s.ip LIMIT ? OFFSET ?'
            data['visitors']=[dict(r) for r in c.execute(sql,[*args,options['pageSize'],(page-1)*options['pageSize']])]
        return data

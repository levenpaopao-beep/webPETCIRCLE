"""PETCIRCLE 独立官网服务。工作台只读同步，公开接口仅返回业务展示字段。"""
from __future__ import annotations
import argparse, base64, hashlib, hmac, io, json, math, mimetypes, os, re, secrets, shutil, sqlite3, subprocess, tempfile, threading, time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
import urllib.request
from zoneinfo import ZoneInfo
from server import security, home_refresh, catalog_metrics, catalog_policy, email_verification, admin_mfa, erp_categories, visit_records, visit_activity
from server.home_recommendations import SERIES, series_codes, recommendation_codes
from server.categories import list_categories, save_categories, category_ids, set_product_categories, sync_product_categories_from_erp as categories_sync, apply_simplified_erp_mapping
from server.languages import normalize_language, document_messages, color_name_zh, color_name_en, product_name_en, valid_english_name, has_product_name

ROOT = Path(__file__).resolve().parents[1]
STATE = Path(os.environ.get('PETCIRCLE_SITE_STATE', str(ROOT / '.local')))
SOURCE = Path(os.environ.get('PETCIRCLE_WORKBENCH', '/Users/levenwong/Documents/全托日常运营工作台/dailywork'))
DB = STATE / 'website.sqlite'
SIZES = ['XXS','XS','S','M','L','XL','XXL','2XL','3XL','4XL','5XL','6XL','7XL','8XL','均码']
BLOCKED = {'WJ-20207301','WJ-20200801-1','WJ-20200801-2','WJ-20200801-3','YF00001','A05F14-J15-XS'}
PRICE_OVERRIDES={'3303177362':14.0,'3303177361':14.0}
EXCLUDED = catalog_policy.EXCLUDED
FINISHED_CATEGORIES = catalog_policy.FINISHED | catalog_policy.CUSTOM
def is_finished_category(category):return catalog_policy.eligible(category)

CATEGORIES = [('knitwear','毛衣','Knitwear'),('sweatshirts','卫衣','Sweatshirts'),('coats','外套','Coats & Vests'),('dresses','裙子','Dresses'),('loungewear','居家服','Loungewear'),('costumes','变身装','Costumes'),('accessories','配饰','Accessories')]
EXPORT_NODE = Path(os.environ.get('PETCIRCLE_EXPORT_NODE', shutil.which('node') or '/Users/levenwong/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'))
MESSAGE_ATTEMPTS = defaultdict(list)
ATTEMPTS = defaultdict(list)
ATTEMPT_LOCK = threading.Lock()
IMAGE_LOCK=threading.Lock()
EXPORT_SLOTS=threading.BoundedSemaphore(2)
SYNC_STATE={'running':False,'error':'','result':None}
SYNC_LOCK=threading.Lock()
TRUSTED_IMAGES={'img.alicdn.com','cbu01.alicdn.com','cbu01.alicdn.com.cn','erpx-prod.oss-cn-zhangjiakou.aliyuncs.com'}

def now(): return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def connect():
    c = sqlite3.connect(DB, timeout=20, factory=security.ClosingConnection)
    c.row_factory = sqlite3.Row
    catalog_policy.bind(c)
    c.execute('PRAGMA foreign_keys=ON')
    return c
def money(value): return float(Decimal(str(value)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
def integer(v, lo=0, hi=1000000):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or int(v)!=v or not lo<=v<=hi: raise ValueError('请输入有效的整数数量')
    return int(v)
def number(v):
    try:
        n=float(str(v).replace(',','')); return n if math.isfinite(n) else None
    except (ValueError,TypeError):return None
def public_user(row):
    return {**{k:row[k] for k in ['id','email','contact','company','country','phone','currency','role']},'isVip':bool(row['is_vip']) if 'is_vip' in row.keys() else False}
def hash_password(password, salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def password_matches(password, stored):
    if stored.startswith('workbench:'):
        account=workbench_admin(stored.split(':',1)[1])
        if not account:return False
        pw_hash=str(account['password_hash'])
        if pw_hash.startswith('pbkdf2_sha256$'):
            try:
                _prefix,iter_text,key_b64=pw_hash.split('$',2)
                expected=base64.b64decode(key_b64,validate=True)
                actual=hashlib.pbkdf2_hmac('sha256',password.encode(),str(account['password_salt']).encode(),int(iter_text),dklen=len(expected))
                return hmac.compare_digest(actual,expected)
            except Exception:
                return False
        candidate=hashlib.sha256(f"{account['password_salt']}:{password}".encode()).hexdigest()
        return hmac.compare_digest(candidate,pw_hash)
    return hmac.compare_digest(hash_password(password,stored.split(':')[0]),stored)

def workbench_admin(username):
    path=os.environ.get('PETCIRCLE_WORKBENCH_ACCOUNTS')
    if not path:return None
    try:
        accounts=json.loads(Path(path).read_text())['accounts']
        for a in accounts:
            if a.get('username')!=username or a.get('role') not in {'admin','owner','production'} or a.get('enabled') is False or not a.get('password_salt') or not a.get('password_hash'):
                continue
            modules=a.get('modules')
            if modules is not None and a.get('role')!='admin' and 'system_admin' not in modules and 'website' not in modules:
                continue
            return a
        return None
    except (OSError,ValueError,KeyError,TypeError):return None

def enable_workbench_admins(usernames):
    """只开通明确批准的账号；密码仍由工作台只读校验。"""
    accounts=[workbench_admin(name) for name in usernames]
    if not all(accounts):raise ValueError('管理员账号未启用或资料不完整')
    with connect() as c:
        for name,account in zip(usernames,accounts):
            existing=c.execute('SELECT * FROM users WHERE email=?',(name,)).fetchone()
            if existing:
                if existing['role']!='admin' or existing['password']!='workbench:'+name:raise ValueError('账号已存在，请先核对')
                continue
            c.execute('INSERT INTO users(email,password,contact,company,country,currency,role,created_at) VALUES(?,?,?,?,?,?,?,?)',(name,'workbench:'+name,account.get('owner') or name,'PETCIRCLE','China','USD','admin',now()))

def init():
    STATE.mkdir(parents=True,exist_ok=True); os.chmod(STATE,0o700)
    (STATE/'images').mkdir(exist_ok=True); (STATE/'quote-images').mkdir(exist_ok=True)
    with connect() as c:
        c.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL,contact TEXT NOT NULL,company TEXT NOT NULL,country TEXT NOT NULL,phone TEXT NOT NULL DEFAULT '',currency TEXT NOT NULL DEFAULT 'USD',role TEXT NOT NULL DEFAULT 'customer',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS categories(id TEXT PRIMARY KEY,zh TEXT NOT NULL,en TEXT NOT NULL,position INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS products(code TEXT PRIMARY KEY,name_zh TEXT NOT NULL,name_en TEXT NOT NULL,source_category TEXT NOT NULL,category TEXT NOT NULL,published INTEGER NOT NULL DEFAULT 0,featured INTEGER NOT NULL DEFAULT 0,position INTEGER NOT NULL DEFAULT 100,photo TEXT NOT NULL DEFAULT '',present INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS erp_category_map(source_name TEXT PRIMARY KEY,category_id TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS product_image_candidates(code TEXT NOT NULL REFERENCES products(code),filename TEXT NOT NULL,PRIMARY KEY(code,filename));
        CREATE TABLE IF NOT EXISTS product_content(code TEXT PRIMARY KEY REFERENCES products(code),images TEXT NOT NULL DEFAULT '[]',description_zh TEXT NOT NULL DEFAULT '',description_en TEXT NOT NULL DEFAULT '',guide_zh TEXT NOT NULL DEFAULT '',guide_en TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS variants(sku TEXT PRIMARY KEY,code TEXT REFERENCES products(code),color TEXT,size TEXT,price REAL,available REAL,weight REAL,carton_qty REAL,carton_size TEXT);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT NOT NULL,phone TEXT NOT NULL,wechat TEXT NOT NULL,company TEXT NOT NULL,message TEXT NOT NULL,language TEXT NOT NULL,source TEXT NOT NULL,unread INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL,request_key TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS catalog_metrics(code TEXT PRIMARY KEY,sold_count INTEGER,erp_created_at TEXT);
        CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),number TEXT UNIQUE,snapshot TEXT NOT NULL,total REAL NOT NULL,quantity INTEGER NOT NULL,currency TEXT NOT NULL,first_inquiry INTEGER NOT NULL,unread INTEGER NOT NULL DEFAULT 1,status TEXT NOT NULL DEFAULT 'pending',created_at TEXT NOT NULL,request_key TEXT NOT NULL,UNIQUE(user_id,request_key));
        ''')
        if 'is_vip' not in [r[1] for r in c.execute('PRAGMA table_info(users)')]:c.execute('ALTER TABLE users ADD COLUMN is_vip INTEGER NOT NULL DEFAULT 0 CHECK(is_vip IN (0,1))')
        if 'email_verified_at' not in [r[1] for r in c.execute('PRAGMA table_info(users)')]:c.execute("ALTER TABLE users ADD COLUMN email_verified_at TEXT NOT NULL DEFAULT ''")
        columns={r[1] for r in c.execute('PRAGMA table_info(sessions)')}
        for column,definition in [('created_at','REAL NOT NULL DEFAULT 0'),('last_seen','REAL NOT NULL DEFAULT 0'),('credential_fingerprint',"TEXT NOT NULL DEFAULT ''"),('mfa_version','INTEGER NOT NULL DEFAULT 0')]:
            if column not in columns:c.execute(f'ALTER TABLE sessions ADD COLUMN {column} {definition}')
        if 'image_url' not in [r[1] for r in c.execute('PRAGMA table_info(products)')]:c.execute("ALTER TABLE products ADD COLUMN image_url TEXT NOT NULL DEFAULT ''")
        if 'active' not in [r[1] for r in c.execute('PRAGMA table_info(categories)')]:c.execute('ALTER TABLE categories ADD COLUMN active INTEGER NOT NULL DEFAULT 1')
        if 'parent_id' not in [r[1] for r in c.execute('PRAGMA table_info(categories)')]:c.execute("ALTER TABLE categories ADD COLUMN parent_id TEXT NOT NULL DEFAULT ''")
        c.execute('CREATE TABLE IF NOT EXISTS product_categories(code TEXT NOT NULL REFERENCES products(code),category_id TEXT NOT NULL REFERENCES categories(id),PRIMARY KEY(code,category_id))')
        c.executescript("""
        CREATE TRIGGER IF NOT EXISTS product_category_insert AFTER INSERT ON products
        WHEN NEW.category!='' BEGIN
          INSERT OR IGNORE INTO product_categories SELECT NEW.code,id FROM categories WHERE id=NEW.category AND active=1;
        END;
        CREATE TRIGGER IF NOT EXISTS product_category_legacy_update AFTER UPDATE OF category ON products
        WHEN NEW.category!=OLD.category AND (NEW.category='' OR NOT EXISTS(SELECT 1 FROM product_categories WHERE code=NEW.code AND category_id=NEW.category)) BEGIN
          DELETE FROM product_categories WHERE code=NEW.code;
          INSERT OR IGNORE INTO product_categories SELECT NEW.code,id FROM categories WHERE id=NEW.category AND active=1;
        END;
        """)
        if not c.execute("SELECT 1 FROM metadata WHERE key='multi_categories_initialized'").fetchone():
            c.execute("INSERT OR IGNORE INTO product_categories SELECT p.code,p.category FROM products p JOIN categories t ON t.id=p.category WHERE t.active=1")
            c.execute("INSERT INTO metadata VALUES('multi_categories_initialized','1')")
        if not c.execute("SELECT 1 FROM metadata WHERE key='erp_categories_initialized'").fetchone():
            for i,(k,zh,en) in enumerate(CATEGORIES):c.execute('INSERT OR IGNORE INTO categories(id,zh,en,position) VALUES(?,?,?,?)',(k,zh,en,i))
        if not c.execute("SELECT 1 FROM users WHERE role='admin'").fetchone() and not os.environ.get('PETCIRCLE_PUBLIC_ORIGIN'):
            password=secrets.token_urlsafe(18)
            c.execute('INSERT INTO users(email,password,contact,company,country,currency,role,created_at) VALUES(?,?,?,?,?,?,?,?)',('admin@petcircle.local',hash_password(password),'管理员','PETCIRCLE','China','USD','admin',now()))
            p=STATE/'管理员登录.txt'
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
            with os.fdopen(fd,'w',encoding='utf-8') as f:f.write('仅用于本机测试，不得公开发布。\n邮箱：admin@petcircle.local\n密码：'+password+'\n')

        admin_mfa.init(c,STATE)
        erp_categories.schema(c)
        from server import topics
        topics_path=ROOT/'baseline/topics.json'
        slugs=list(json.loads(topics_path.read_text())) if topics_path.is_file() else []
        topics.init(c,slugs)

    os.chmod(DB,0o600)
    security.secret(STATE)
    with security.connect(STATE):pass

def sync(snapshot_path=None, settings_path=None):
    """保存网站独立副本；保留上架状态、排序、分类、客户及历史。"""
    p=Path(snapshot_path or STATE/'source-snapshot.json'); sp=Path(settings_path or STATE/'source-settings.json')
    data=json.loads(p.read_text()); settings=json.loads(sp.read_text())
    if data.get('status')!='success' or data.get('completeness')!='complete':raise ValueError('工作台产品资料尚未完整，同步未执行')
    rows=data.get('rows')
    if not isinstance(rows,list) or not rows:raise ValueError('产品资料为空，同步未执行')
    grouped=defaultdict(list)
    for r in rows:
        if r.get('code') and r.get('sku') and r['sku'] not in BLOCKED:grouped[str(r['code'])].append(r)
    with connect() as c:
        c.execute('UPDATE products SET present=0')
        c.execute('DELETE FROM variants')
        for code,rs in grouped.items():
            first=rs[0];cats=sorted({str(r.get('category') or '').strip() for r in rs if str(r.get('category') or '').strip()});cat='/'.join(cats);name=str(first.get('name_cn') or code)
            if not is_finished_category(cat):continue
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',code):continue
            candidates=list((SOURCE/'基础数据库/客户报价/图片缓存').glob(code+'.*'))
            photo=''
            saved=STATE/'images'/f'{code}.jpg'
            if saved.is_file():photo=saved.name
            for candidate in candidates:
                try:
                    from PIL import Image,ImageOps
                    with Image.open(candidate) as img:
                        img=ImageOps.exif_transpose(img).convert('RGB');img.thumbnail((1200,1200));target=STATE/'images'/f'{code}.jpg';img.save(target,'JPEG',quality=90);photo=target.name;break
                except (OSError,ValueError):continue
            is_new=not c.execute('SELECT 1 FROM products WHERE code=?',(code,)).fetchone()
            assigned_cat=next((r[0] for r in c.execute('SELECT m.category_id FROM erp_category_map m JOIN categories t ON t.id=m.category_id WHERE m.source_name=? AND t.active=1',(cat,))),'')
            if catalog_policy.private(cat):assigned_cat=catalog_policy.ensure_custom_category(c)
            c.execute('INSERT INTO products(code,name_zh,name_en,source_category,category,photo,present) VALUES(?,?,?,?,?,?,1) ON CONFLICT(code) DO UPDATE SET name_zh=excluded.name_zh,name_en=excluded.name_en,source_category=excluded.source_category,photo=CASE WHEN EXISTS(SELECT 1 FROM product_content WHERE code=excluded.code) THEN products.photo ELSE excluded.photo END,published=CASE WHEN products.present=1 THEN products.published ELSE 0 END,present=1',(code,name,str(first.get('name_en') or ''),cat,assigned_cat,photo))
            categories_sync(c,code,cat,only_if_empty=True)
            url=str(first.get('image_url') or '')
            if url.startswith('//'):url='https:'+url
            c.execute('UPDATE products SET image_url=? WHERE code=?',(url,code))
            for r in rs:
                spec=str(r.get('spec') or '');sku=str(r['sku']);parts=[x.strip() for x in re.split(r'[/|]',spec) if x.strip()]
                suffix=sku[len(code)+1:].upper() if sku.startswith(code+'-') else '';last=parts[-1].upper() if parts else ''
                raw=str(r.get('size') or '');size=raw.upper() if raw else suffix if suffix in SIZES else last if last in SIZES else '均码'
                color=str(r.get('color') or '') or '/'.join(parts[:-1] if last==size else parts)
                c.execute('INSERT OR REPLACE INTO variants VALUES(?,?,?,?,?,?,?,?,?)',(sku,code,color,size,number(r.get('price')) or PRICE_OVERRIDES.get(code),number(r.get('available')),number(r.get('unit_weight_g')),number(r.get('carton_qty')),str(r.get('carton_size') or '')))
        c.execute('UPDATE products SET published=0 WHERE present=0')
        meta={'source_time':str(data.get('synced_at') or ''),'imported_at':now(),'settings':json.dumps({'cn':settings['cn'],'fob':settings['fob']},ensure_ascii=False)}
        for k,v in meta.items():c.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(k,v))
        return {'products':c.execute('SELECT count(*) FROM products WHERE present=1 AND site_eligible(source_category)=1').fetchone()[0],'sourceTime':meta['source_time']}

def ensure_image(p,c):
    if p['photo'] and (STATE/'images'/p['photo']).is_file():return p['photo']
    url=p['image_url']
    def safe(u):
        parsed=urlparse(u)
        if parsed.scheme!='https' or parsed.hostname not in TRUSTED_IMAGES or parsed.port not in [None,443]:raise ValueError('产品图片待完善，请稍后重试')
    safe(url)
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            safe(newurl);return super().redirect_request(req,fp,code,msg,headers,newurl)
    with IMAGE_LOCK:
        target=STATE/'images'/f'{p["code"]}.jpg'
        if not target.is_file():
            request=urllib.request.Request(url,headers={'User-Agent':'PETCIRCLE-Website/1.0'})
            with urllib.request.build_opener(Redirect()).open(request,timeout=15) as response:raw=response.read(8*1024*1024+1)
            if len(raw)>8*1024*1024:raise ValueError('产品图片待完善，请稍后重试')
            from PIL import Image,ImageOps
            with Image.open(io.BytesIO(raw)) as im:
                if im.width*im.height>40000000:raise ValueError('产品图片待完善，请稍后重试')
                im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1200,1200));im.save(target,'JPEG',quality=90)
        c.execute('UPDATE products SET photo=? WHERE code=?',(target.name,p['code']))
        return target.name

def sync_formal():
    with SYNC_LOCK:
        SYNC_STATE.update(running=True,error='',result=None)
    try:
        if os.environ.get('PETCIRCLE_WEEKLY_WORKER')=='1':
            request_id=secrets.token_hex(16)
            target=STATE/'weekly-sync-request.json';temp=STATE/('weekly-sync-request-'+request_id+'.tmp')
            temp.write_text(json.dumps({'id':request_id,'requestedAt':now()}));os.chmod(temp,0o600);os.replace(temp,target)
            for attempt in range(600):
                try:receipt=json.loads((STATE/'weekly-sync-result.json').read_text())
                except (OSError,ValueError):receipt={}
                if receipt.get('id')==request_id:
                    if receipt.get('error'):raise RuntimeError(receipt['error'])
                    result=receipt['result'];break
                time.sleep(1)
            else:raise TimeoutError()
        else:
            from server.weekly_sync import run
            result=run(SOURCE,STATE)
        with SYNC_LOCK:SYNC_STATE.update(result=result)
    except Exception:
        with SYNC_LOCK:SYNC_STATE.update(error='产品资料暂未更新，请稍后重试或联系管理员')
    finally:
        with SYNC_LOCK:SYNC_STATE.update(running=False)

def read_catalog_metrics():
    if os.environ.get('PETCIRCLE_CATALOG_EXTERNAL_REFRESH')=='1':return json.loads((STATE/'catalog-metrics.json').read_text())
    if os.environ.get('PETCIRCLE_SYNC_LOCAL')=='1':return catalog_metrics.read_workbench(SOURCE)
    result=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','petcircle-formal','python3.11 - /opt/petcircle/current'],input=Path(catalog_metrics.__file__).read_text(),text=True,capture_output=True,timeout=120,check=True)
    return json.loads(result.stdout)

def settings(c):
    row=c.execute("SELECT value FROM metadata WHERE key='settings'").fetchone()
    if not row:raise ValueError('产品资料尚未同步，请联系工作人员')
    return json.loads(row[0])
def unit_price(price, currency, quantity, s):
    if currency=='CNY': return money(price)
    f=s['fob'];rate=f['tier3Rate'] if quantity>=f['tier3Qty'] else f['tier2Rate'] if quantity>=f['tier2Qty'] else 1
    return money(Decimal(str(price))*Decimal(str(f['markupRate']))/Decimal(str(f['exchangeRate']))*Decimal(str(rate)))
def translate_color(s,sku=''):
    value=color_name_en(s,sku)
    return value if value is not None else ('Variant '+sku if sku else 'Translation pending')
def product_content(p,c):
    r=c.execute('SELECT * FROM product_content WHERE code=?',(p['code'],)).fetchone()
    d=dict(r) if r else dict(code=p['code'],images='[]',description_zh='',description_en='',guide_zh='',guide_en='')
    d['images']=json.loads(d['images'])
    if not r and p['photo']:d['images']=[p['photo']]
    return d

def erp_image_choices(code):
    """仅从已有 ERP 同步文件取图，不触发 ERP 更新或写入。"""
    urls=[]
    source=SOURCE/'erp数据源/erp产品基础信息表_接口同步_最新.xlsx'
    if source.is_file():
        import openpyxl
        book=openpyxl.load_workbook(source,read_only=True,data_only=True)
        try:
            for sheet in book:
                rows=sheet.iter_rows(values_only=True);headers=next(rows,())
                for values in rows:
                    row=dict(zip(headers,values))
                    if str(row.get('货品编码') or '')!=code:continue
                    for key in ['规格图片地址','货品图片地址','图片地址']:
                        u=str(row.get(key) or '')
                        if u.startswith('https://') and urlparse(u).hostname in TRUSTED_IMAGES and u not in urls:urls.append(u)
        finally:book.close()
    return urls[:100]

def pull_erp_images(c,code):
    if not c.execute('SELECT 1 FROM products WHERE code=? AND present=1',(code,)).fetchone():raise ValueError('产品不存在')
    choices=erp_image_choices(code)
    from concurrent.futures import ThreadPoolExecutor
    def fetch(url):
        try:return image_bytes(url,choices)
        except Exception:return None
    names=[];failed=0
    with ThreadPoolExecutor(max_workers=5) as pool:
        for raw in pool.map(fetch,choices):
            if raw is None:failed+=1;continue
            name='product-'+hashlib.sha256(raw).hexdigest()+'.jpg'
            if name in names:continue
            names.append(name);path=STATE/'images'/name
            if not path.exists():
                try:
                    with path.open('xb') as f:f.write(raw)
                except FileExistsError:pass
            c.execute('INSERT OR IGNORE INTO product_image_candidates VALUES(?,?)',(code,name))
    return {'erpImages':[r[0] for r in c.execute('SELECT filename FROM product_image_candidates WHERE code=?',(code,))],'failed':failed}

def image_bytes(value,choices):
    if value.startswith('data:'):
        match=re.fullmatch(r'data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/=]+)',value)
        if not match:raise ValueError('图片格式不支持')
        try:raw=base64.b64decode(match[1],validate=True)
        except ValueError:raise ValueError('图片内容无效')
    else:
        if value not in choices:raise ValueError('请选择该款的 ERP 图片')
        def safe(url):
            parsed=urlparse(url)
            if parsed.scheme!='https' or parsed.hostname not in TRUSTED_IMAGES or parsed.port not in (None,443):raise ValueError('图片来源不支持')
        safe(value)
        class Redirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,req,fp,code,msg,headers,newurl):
                safe(newurl);return super().redirect_request(req,fp,code,msg,headers,newurl)
        with urllib.request.build_opener(Redirect()).open(value,timeout=15) as response:raw=response.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError('每张图片不能超过 8MB')
    from PIL import Image,ImageOps
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.width*im.height>40000000:raise ValueError('图片尺寸过大')
            im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1800,1800));out=io.BytesIO();im.save(out,'JPEG',quality=92);return out.getvalue()
    except (OSError,Image.DecompressionBombError):raise ValueError('图片内容无效')

def save_product_content(c,payload):
    p=c.execute('SELECT * FROM products WHERE code=? AND present=1',(str(payload.get('code','')),)).fetchone()
    if not p:raise ValueError('产品不存在')
    old=product_content(p,c);images=payload.get('images',[])
    if not isinstance(images,list) or not 1<=len(images)<=5:raise ValueError('每款保留 1 至 5 张图片')
    choices=erp_image_choices(p['code']) if any(isinstance(x,str) and x.startswith('https:') for x in images) else []
    pending={}
    def resolve(value,allowed):
        if not isinstance(value,str):raise ValueError('图片内容无效')
        if value in allowed:return value
        raw=image_bytes(value,choices);name='product-'+hashlib.sha256(raw).hexdigest()+'.jpg';pending[name]=raw;return name
    available=old['images']+[r[0] for r in c.execute('SELECT filename FROM product_image_candidates WHERE code=?',(p['code'],))]
    names=list(dict.fromkeys(resolve(v,available) for v in images))
    guides={}
    for lang in ['zh','en']:
        key='guide_'+lang;v=payload.get(key,old[key]);guides[key]=resolve(v,[old[key]]) if v else ''
    descriptions={key:str(payload.get(key,old[key])).strip()[:5000] for key in ['description_zh','description_en']}
    if re.search(r'[\u3400-\u9fff]',descriptions['description_en']):raise ValueError('英文产品描述不能包含中文')
    # 内容寻址新文件，不覆盖或删除原图；历史报价仍可读取原文件。
    for name,raw in pending.items():
        path=STATE/'images'/name
        if not path.exists():
            with path.open('xb') as f:f.write(raw)
    c.execute('INSERT INTO product_content VALUES(?,?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET images=excluded.images,description_zh=excluded.description_zh,description_en=excluded.description_en,guide_zh=excluded.guide_zh,guide_en=excluded.guide_en',(p['code'],json.dumps(names),descriptions['description_zh'],descriptions['description_en'],guides['guide_zh'],guides['guide_en']))
    c.execute('UPDATE products SET photo=? WHERE code=?',(names[0],p['code']))
    return {'ok':True,'content':product_content(p,c)}

def public_quotation_rules(c):
    s=settings(c)
    return {'usd':{k:s['fob'][k] for k in ['styleMoq','overallMoq','tier2Qty','tier3Qty','tier2Rate','tier3Rate']},'cn':{k:s['cn'][k] for k in ['minimumOrderAmount','tier2Amount','tier3Amount','tier2Rate','tier3Rate']}}

def product_public(p,c,user,admin=False):
    currency=user['currency'] if user else 'USD';s=settings(c);vs=c.execute('SELECT * FROM variants WHERE code=?',(p['code'],)).fetchall()
    vs=sorted(vs,key=lambda v:(SIZES.index(v['size']) if v['size'] in SIZES else 999,v['color'] or '',v['sku']))
    cat_ids=category_ids(c,p['code'])
    hide_price=(not admin and not user and catalog_policy.price_login_required(p['source_category'],cat_ids))
    variants=[]
    for v in vs:
        if not v['price'] or v['price']<=0:continue
        row={'sku':v['sku'],'color':v['color'] if admin else color_name_zh(v['color'],v['sku']),'colorEn':translate_color(v['color'] or '',v['sku']),'size':v['size'],'inStock':v['available'] is not None and v['available']>0,'price':None if hide_price else unit_price(v['price'],currency,0,s),'tiers':[] if hide_price else [unit_price(v['price'],currency,q,s) for q in [0,s['fob']['tier2Qty'],s['fob']['tier3Qty']]]}
        if admin:row['available']=v['available']
        variants.append(row)
    result={'code':p['code'],'nameZh':p['name_zh'],'nameEn':product_name_en(p['code'],p['name_en']),'category':p['category'],'categoryIds':cat_ids,'priceHidden':hide_price,'quotationRules':public_quotation_rules(c),'image':'/api/products/'+p['code']+'/image' if p['photo'] or p['image_url'] else None,'variants':variants,'currency':currency,'inStock':any(v['inStock'] for v in variants)}
    metric=c.execute('SELECT sold_count,erp_created_at FROM catalog_metrics WHERE code=?',(p['code'],)).fetchone()
    result['soldCount']=metric['sold_count'] if metric else None
    if not admin:
        result.pop('inStock',None)
        for variant in variants:variant.pop('inStock',None)
    content=product_content(p,c)
    result.update(images=['/api/products/'+p['code']+'/gallery/'+f for f in content['images']],descriptionZh=content['description_zh'],descriptionEn=content['description_en'],guideZh=('/api/products/'+p['code']+'/gallery/'+content['guide_zh']) if content['guide_zh'] else None,guideEn=('/api/products/'+p['code']+'/gallery/'+content['guide_en']) if content['guide_en'] else None)
    if result['images']:result['image']=result['images'][0]
    else:result['images']=[result['image']] if result['image'] else []
    result['translations']={'name':{'zh':result['nameZh'],'en':result['nameEn']}}
    if admin:result.update(erp_categories.fields(c,p['code']));result.update(published=bool(p['published']),featured=bool(p['featured']),position=p['position'],hasEnglish=has_product_name(p['code'],p['name_en']),sourceCategory=p['source_category'],translationPending=any(color_name_en(v['color'],v['sku']) is None for v in vs))
    return result

def quote_build(c,user,payload):
    lines=payload.get('lines',[])
    if not isinstance(lines,list) or not 1<=len(lines)<=500:raise ValueError('请选择产品，单次最多500条规格')
    quantities=Counter()
    for l in lines:
        if not isinstance(l,dict) or not isinstance(l.get('sku'),str):raise ValueError('选款资料无效')
        quantities[l['sku']]+=integer(l.get('quantity'),1,100000)
    records=[];bycode=Counter();s=settings(c);currency=user['currency']
    for sku,qty in quantities.items():
        r=c.execute('SELECT v.*,p.name_zh,p.name_en,p.photo,p.published,p.present,p.source_category FROM variants v JOIN products p ON p.code=v.code WHERE sku=?',(sku,)).fetchone()
        if not catalog_policy.can_view(r,user):raise ValueError('部分产品已下架，请重新选款')
        if not r['price'] or r['price']<=0 or not r['photo'] or not has_product_name(r['code'],r['name_en']):raise ValueError('部分产品资料待完善，请联系我们报价')
        records.append((r,qty));bycode[r['code']]+=qty
    if currency=='USD':
        if any(q<s['fob']['styleMoq'] for q in bycode.values()):raise ValueError(f"每款至少订购 {s['fob']['styleMoq']} 件，尺码可混搭")
        if sum(bycode.values())<s['fob']['overallMoq']:raise ValueError(f"整单至少订购 {s['fob']['overallMoq']} 件")
    base=money(sum(Decimal(str(r['price']))*qty for r,qty in records))
    cn=s['cn'];rate=cn['tier3Rate'] if base>=cn['tier3Amount'] else cn['tier2Rate'] if base>=cn['tier2Amount'] else 1
    if currency=='CNY' and base<cn['minimumOrderAmount']:raise ValueError(f"人民币订单至少 ¥{cn['minimumOrderAmount']:,.0f}")
    source=c.execute("SELECT value FROM metadata WHERE key='source_time'").fetchone()
    out=[]
    for r,qty in records:
        price=unit_price(r['price'],currency,bycode[r['code']],s)
        if currency=='CNY':price=money(Decimal(str(r['price']))*Decimal(str(rate)))
        out.append({'code':r['code'],'sku':r['sku'],'nameZh':r['name_zh'],'nameEn':product_name_en(r['code'],r['name_en']),'color':color_name_zh(r['color'],r['sku']),'colorEn':translate_color(r['color'] or '',r['sku']),'size':r['size'],'quantity':qty,'originalPrice':unit_price(r['price'],currency,0,s),'unitPrice':price,'amount':money(Decimal(str(price))*qty),'image':r['photo'],'unitWeightG':r['weight'],'cartonQty':r['carton_qty'],'cartonSize':r['carton_size']})
    return {'pricingRules':public_quotation_rules(c),'currency':currency,'lines':out,'quantity':sum(bycode.values()),'total':money(sum(Decimal(str(x['amount'])) for x in out)),'buyer':public_user(user),'createdAt':now(),'sourceTime':source[0] if source else '','language':normalize_language(payload.get('language')),'company':'Kunshan Jiayuan Garment & Clothing Co., Ltd.','companyZh':'昆山加元服装服饰有限公司','languageVersion':2,'packingNote':document_messages(payload.get('language'))['packing']}

def quote_line_allowed(c,code,user):
    if user and user['role']=='admin':return True
    p=c.execute('SELECT * FROM products WHERE code=?',(code,)).fetchone()
    if p and catalog_policy.private(p['source_category']):return catalog_policy.can_view(p,user)
    return True

def quote_record(row,c=None,user=None):
    d=json.loads(row['snapshot']);d.update(id=row['id'],number=row['number'],firstInquiry=bool(row['first_inquiry']),unread=bool(row['unread']),status=row['status'])
    for l in d['lines']:
        if c is not None and not quote_line_allowed(c,l['code'],user):
            l['image']='';l['sku']='';l['color']='';l['colorEn']='';l['size']='';l['nameZh']='VIP定制款（权限已取消）';l['nameEn']='VIP Custom Style (Access Revoked)';l['restricted']=True
        else:
            l['image']='/api/quotes/'+str(row['id'])+'/image/'+l['code']
    return d

def session_cookie_name():return '__Host-petcircle_session' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else 'petcircle_session'

def credential_fingerprint(user):
    stored=user['password']
    if stored.startswith('workbench:'):
        account=workbench_admin(stored.split(':',1)[1])
        if not account:return ''
        stored=account['password_salt']+':'+account['password_hash']
    return hashlib.sha256(stored.encode()).hexdigest()

class BoundedHTTPServer(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=32
    def __init__(self,*args,**kwargs):
        self.slots=threading.BoundedSemaphore(12)
        super().__init__(*args,**kwargs)
    def get_request(self):
        connection,address=super().get_request();connection.settimeout(10);return connection,address
    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            try:request.sendall(b'HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\nRetry-After: 10\r\n\r\n')
            finally:self.shutdown_request(request)
            return
        try:super().process_request(request,client_address)
        except Exception:self.slots.release();raise
    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.slots.release()

class Handler(BaseHTTPRequestHandler):
    server_version='PETCIRCLE'
    def client_ip(self):
        forwarded=self.headers.get('X-Real-IP','')
        return forwarded if self.client_address[0]=='127.0.0.1' and re.fullmatch(r'[0-9a-fA-F:.]{3,45}',forwarded) else self.client_address[0]
    def log_message(self,*args):pass
    def send_bytes(self,data,content='application/json; charset=utf-8',status=200,headers=None):
        # 先完成本次数据库写入，再通知客户成功，避免下一请求读到旧状态。
        if status<400 and getattr(self,'request_db',None) is not None:self.request_db.commit()
        if status<400 and getattr(self,'audit_action',None):
            security.audit(STATE,'admin_action',actor=self.audit_action[0],route=self.audit_action[1]);self.audit_action=None
        self.send_response(status);self.send_header('Content-Type',content);self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','same-origin');self.send_header('X-Frame-Options','DENY')
        self.send_header('Cache-Control','no-store')
        for k,v in (headers or {}).items():self.send_header(k,v)
        self.end_headers()
        if self.command!='HEAD':self.wfile.write(data)
    def reply(self,obj,status=200,headers=None):self.send_bytes(json.dumps(obj,ensure_ascii=False).encode(),status=status,headers=headers)
    def user(self,c,required=False,admin=False):
        cookie=SimpleCookie();cookie.load(self.headers.get('Cookie','')); token=cookie.get(session_cookie_name());u=None
        if token:
            digest=hashlib.sha256(token.value.encode()).hexdigest()
            u=c.execute('SELECT u.*,s.created_at AS session_created,s.last_seen AS session_seen,s.credential_fingerprint AS session_fingerprint,s.expires AS session_expires,s.mfa_version AS session_mfa_version FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=?',(digest,)).fetchone()
            if u:
                stamp=time.time();admin_session=u['role']=='admin';lifetime=8*3600 if admin_session else 7*86400;idle=1800 if admin_session else 7*86400
                fingerprint=credential_fingerprint(u)
                if admin_session:
                    mfa=c.execute('SELECT enabled,version FROM admin_mfa WHERE user_id=?',(u['id'],)).fetchone()
                    if not mfa or not mfa['enabled'] or not u['session_mfa_version'] or u['session_mfa_version']!=mfa['version']:fingerprint=''
                if not fingerprint or not u['session_fingerprint'] or not hmac.compare_digest(fingerprint,u['session_fingerprint']) or min(u['session_expires'],u['session_created']+lifetime)<=stamp or u['session_seen']+idle<=stamp:
                    c.execute('DELETE FROM sessions WHERE token=?',(digest,));c.commit();security.audit(STATE,'session_revoked',actor=u['id']);u=None
                elif stamp-u['session_seen']>=60 and (not admin_session or self.command=='POST' or self.path.split('?')[0] not in ['/api/me','/api/security-token','/api/admin/summary','/api/admin/quotes','/api/admin/sync','/api/admin/visits/followups']):
                    c.execute('UPDATE sessions SET last_seen=? WHERE token=?',(stamp,digest));c.commit()
        if (required and not u) or (admin and (not u or u['role']!='admin')):raise PermissionError('请先登录管理员账号' if admin else '请先注册或登录')
        return u
    def mfa_cookie(self,token,max_age=600):
        name='__Host-petcircle_mfa' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else 'petcircle_mfa'
        return f'{name}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}'+('; Secure' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else '')
    def create_session(self,c,u,mfa_version=0):
        token=secrets.token_urlsafe(32);stamp=time.time();duration=8*3600 if u['role']=='admin' else 7*86400
        c.execute('INSERT INTO sessions(token,user_id,expires,created_at,last_seen,credential_fingerprint,mfa_version) VALUES(?,?,?,?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),u['id'],stamp+duration,stamp,stamp,credential_fingerprint(u),mfa_version))
        return f'{session_cookie_name()}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={duration}'+('; Secure' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else '')
    def read_json(self):
        try:n=int(self.headers.get('Content-Length','0'))
        except ValueError:raise ValueError('请求资料无效')
        limit=60*1024*1024 if self.path.split('?')[0]=='/api/admin/product-content' and getattr(self,'request_user',None) and self.request_user['role']=='admin' else 8192 if self.path.split('?')[0].startswith('/api/auth/mfa/') or self.path.split('?')[0] in ['/api/login','/api/register','/api/register/email-code'] else 65536
        if not 0<n<=limit:raise ValueError('提交内容过大或为空')
        if self.headers.get_content_type()!='application/json':raise ValueError('请求资料无效')
        d=json.loads(self.rfile.read(n))
        if not isinstance(d,dict):raise ValueError('请求资料无效')
        return d
    def do_HEAD(self):self.handle_api(False)
    def do_GET(self):self.handle_api(False)
    def do_POST(self):self.handle_api(True)
    def handle_api(self,write):
        try:
            parsed=urlparse(self.path);path=unquote(parsed.path);q=parse_qs(parsed.query)
            if not write and not path.startswith(('/api/','/media/')):
                from server.documents import serve
                return serve(self,path)
            if write:
                if self.headers.get('Sec-Fetch-Site')=='cross-site':raise PermissionError('请从本站页面提交')
                origin=self.headers.get('Origin');expected=os.environ.get('PETCIRCLE_PUBLIC_ORIGIN')
                if origin and (origin!=expected if expected else urlparse(origin).scheme not in ['http','https'] or urlparse(origin).netloc!=self.headers.get('Host')):raise PermissionError('请从本站页面提交')
                cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''));csrf_name='__Host-petcircle_csrf' if expected else 'petcircle_csrf';csrf=cookie.get(csrf_name);header=self.headers.get('X-CSRF-Token','')
                if not csrf or not hmac.compare_digest(csrf.value,header) or not security.valid_csrf(STATE,header):raise PermissionError('请从本站页面提交')
            with connect() as c:
                self.request_db=c
                user=self.user(c);self.request_user=user
                if path=='/api/security-token' and not write:
                    production=bool(os.environ.get('PETCIRCLE_PUBLIC_ORIGIN'));name='__Host-petcircle_csrf' if production else 'petcircle_csrf'
                    cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''));existing=cookie.get(name);token=existing.value if existing and security.valid_csrf(STATE,existing.value) else security.csrf_token(STATE)
                    return self.reply({'token':token},headers={'Set-Cookie':f'{name}={token}; Path=/; HttpOnly; SameSite=Strict'+('; Secure' if production else '')})
                payload=self.read_json() if write else {}
                if write and path.startswith('/api/admin/') and user and user['role']=='admin':self.audit_action=(user['id'],path)
                if path in ('/api/admin/topics','/api/topics','/api/topic-event','/api/topic-index'):
                    from server import topics
                    return topics.api(self,c,path,q,payload if write else None,user)
                if path=='/api/visits/page' and write:
                    allowed,retry=security.consume(STATE,[('visit_page',self.client_ip(),180,60,True)])
                    if not allowed:return self.reply({'error':'访问过于频繁，请稍后再试'},429)
                    name='__Host-petcircle_visit' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else 'petcircle_visit'
                    cookies=SimpleCookie();cookies.load(self.headers.get('Cookie',''));existing=cookies.get(name)
                    browser=visit_activity.browser_token(STATE,existing.value if existing else '')
                    details={}
                    if payload.get('page')=='product' and payload.get('productCode') is not None:
                        code=payload['productCode']
                        if not isinstance(code,str) or not 1<=len(code)<=100:raise ValueError('请选择产品')
                        product=c.execute('SELECT * FROM products WHERE code=?',(code,)).fetchone()
                        if not catalog_policy.can_view(product,user,admin=bool(user and user['role']=='admin')):return self.reply({'error':'产品暂未上架'},404)
                        content=product_content(product,c);photo=content['images'][0] if content['images'] else product['photo']
                        details={'code':product['code'],'nameZh':product['name_zh'],'nameEn':product_name_en(product['code'],product['name_en']),'photo':photo or ''}
                    visit_activity.record(STATE,self.client_ip(),user,payload.get('page',''),browser,details)
                    headers={'Set-Cookie':f'{name}={browser}; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000'+('; Secure' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else '')} if not existing or existing.value!=browser else None
                    return self.reply({'ok':True},headers=headers)
                if path=='/api/health':return self.reply({'ok':True})
                if path=='/api/messages' and write:
                    key=str(payload.get('requestKey',''))
                    if not re.fullmatch(r'[a-zA-Z0-9-]{12,100}',key):raise ValueError('请刷新页面后重新提交')
                    fields={}
                    for name,limit in [('name',100),('email',254),('phone',100),('wechat',100),('company',200),('message',3000),('source',200)]:
                        value=payload.get(name,'')
                        if not isinstance(value,str) or len(value)>limit:raise ValueError('留言内容过长，请精简后提交')
                        fields[name]=value.strip()
                    if not fields['name']:raise ValueError('请填写姓名')
                    if not any(fields[k] for k in ['email','phone','wechat']):raise ValueError('请至少填写一种联系方式')
                    if fields['email'] and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',fields['email']):raise ValueError('请填写有效邮箱')
                    if fields['phone'] and len(re.sub(r'\D','',fields['phone']))<6:raise ValueError('请填写有效电话或WhatsApp号码')
                    if c.execute('SELECT 1 FROM messages WHERE request_key=?',(key,)).fetchone():return self.reply({'ok':True})
                    with ATTEMPT_LOCK:
                        ip=self.client_ip();MESSAGE_ATTEMPTS[ip]=[stamp for stamp in MESSAGE_ATTEMPTS[ip] if stamp>time.time()-600]
                        if len(MESSAGE_ATTEMPTS[ip])>=10:return self.reply({'error':'提交次数较多，请稍后再试'},429)
                        MESSAGE_ATTEMPTS[ip].append(time.time())
                    c.execute('INSERT OR IGNORE INTO messages(name,email,phone,wechat,company,message,language,source,created_at,request_key) VALUES(?,?,?,?,?,?,?,?,?,?)',(*[fields[k] for k in ['name','email','phone','wechat','company','message']], normalize_language(payload.get('language')),fields['source'],now(),key))
                    return self.reply({'ok':True},201)
                if path=='/api/me':return self.reply({'user':public_user(user) if user else None})
                if write and path=='/api/register/email-code':
                    allowed,retry=security.consume(STATE,[('email_code_ip',self.client_ip(),20,3600,False)])
                    if not allowed:return self.reply({'error':'验证码发送较频繁，请稍后再试'},429,headers={'Retry-After':str(retry)})
                    email=email_verification.normalize_email(payload.get('email',''))
                    if c.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone():raise ValueError('该邮箱已注册，请登录')
                    try:return self.reply(email_verification.issue(STATE,email,self.client_ip(),normalize_language(payload.get('language'))))
                    except email_verification.RateLimited as e:return self.reply({'error':'验证码发送较频繁，请稍后再试'},429,headers={'Retry-After':str(e.retry)})
                    except email_verification.DeliveryError:return self.reply({'error':'验证码暂时无法发送，请稍后重试或联系我们'},503)
                if path.startswith('/api/auth/mfa/') and write:
                    if path=='/api/auth/mfa/change':
                        user=self.user(c,True,True)
                        allowed,retry=security.consume(STATE,[('mfa_change',user['id'],5,600,True)])
                        if not allowed:return self.reply({'error':'尝试次数过多，请稍后再试'},429,headers={'Retry-After':str(retry)})
                        if not password_matches(str(payload.get('password','')),user['password']):raise ValueError('账号或密码不正确')
                        c.execute('BEGIN IMMEDIATE')
                        mfa=c.execute('SELECT * FROM admin_mfa WHERE user_id=?',(user['id'],)).fetchone()
                        # Reauthenticate with an unused factor; a new secret never replaces the old one before confirmation.
                        fake={'mode':'verify','token':''}
                        admin_mfa.finish(c,STATE,fake,user,mfa,payload.get('code',''))
                        token,_=admin_mfa.start(c,user,credential_fingerprint(user))
                        c.execute("UPDATE admin_mfa_challenges SET mode='rotate' WHERE token=?",(hashlib.sha256(token.encode()).hexdigest(),))
                        setup=admin_mfa.setup(c,STATE,user,c.execute('SELECT * FROM admin_mfa WHERE user_id=?',(user['id'],)).fetchone(),rotate=True)
                        return self.reply({'mfaRequired':True,'mfaMode':'setup',**setup},headers={'Set-Cookie':self.mfa_cookie(token)})
                    cookies=SimpleCookie();cookies.load(self.headers.get('Cookie',''));name='__Host-petcircle_mfa' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else 'petcircle_mfa';item=cookies.get(name);token=item.value if item else ''
                    if path not in ['/api/auth/mfa/setup','/api/auth/mfa/verify']:raise PermissionError(admin_mfa.EXPIRED)
                    allowed,retry=security.consume(STATE,[('mfa_ip',self.client_ip(),30,300,True)])
                    if not allowed:return self.reply({'error':'尝试次数过多，请重新登录后再试'},429,headers={'Retry-After':str(retry)})
                    c.execute('BEGIN IMMEDIATE')
                    challenge,u,mfa=admin_mfa.challenge(c,token,credential_fingerprint)
                    allowed,retry=security.consume(STATE,[('mfa_challenge',token,5,600,True),('mfa_account',u['id'],10,300,True)])
                    if not allowed:return self.reply({'error':'尝试次数过多，请稍后再试'},429,headers={'Retry-After':str(retry)})
                    if path=='/api/auth/mfa/setup':
                        if challenge['mode']!='setup':raise PermissionError(admin_mfa.EXPIRED)
                        return self.reply(admin_mfa.setup(c,STATE,u,mfa))
                    try:version,recovery=admin_mfa.finish(c,STATE,challenge,u,mfa,payload.get('code',''))
                    except ValueError:
                        security.audit(STATE,'mfa_failed',actor=u['id']);raise
                    cookie=self.create_session(c,u,version);security.audit(STATE,'mfa_enabled' if recovery else 'mfa_login',actor=u['id'])
                    return self.reply({'user':public_user(u),**({'recoveryCodes':recovery} if recovery else {})},headers={'Set-Cookie':cookie})
                if write and path in ['/api/login','/api/register']:
                    email=str(payload.get('email','')).strip().lower();password=str(payload.get('password',''))
                    action='register' if path=='/api/register' else 'login'
                    allowed,retry=security.auth_gate(STATE,action,self.client_ip(),email[:254])
                    if not allowed:return self.reply({'error':'尝试次数过多，请稍后再试'},429,headers={'Retry-After':str(retry)})
                    admin_attempt=path=='/api/login' and payload.get('admin') is True
                    if admin_attempt:
                        if not email or len(email)>254 or not 1<=len(password)<=128:
                            security.failure(STATE,email[:254] if email else self.client_ip());security.audit(STATE,'login_failed',email[:254])
                            raise ValueError('账号或密码不正确')
                    else:
                        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254:raise ValueError('请填写有效邮箱')
                        if not 10<=len(password)<=128:raise ValueError('密码需为10至128个字符')
                    if path=='/api/register':
                        fields=[str(payload.get(k,'')).strip()[:200] for k in ['contact','company','country']]
                        if not all(fields):raise ValueError('请填写联系人、公司和国家／地区')
                        if c.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone():raise ValueError('该邮箱已注册，请登录')
                        email=email_verification.normalize_email(email)
                        password_hash=hash_password(password)
                        email_verification.consume_code(STATE,email,payload.get('emailCode',''))
                        c.execute('INSERT INTO users(email,password,contact,company,country,phone,created_at,email_verified_at) VALUES(?,?,?,?,?,?,?,?)',(email,password_hash,*fields,str(payload.get('phone',''))[:100],now(),now()))
                    else:
                        u=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
                        if not u or not password_matches(password,u['password']):
                            security.failure(STATE,email);security.audit(STATE,'login_failed',email)
                            raise ValueError('账号或密码不正确' if admin_attempt else '邮箱或密码不正确')
                    u=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
                    if u['role']=='admin':
                        token,mode=admin_mfa.start(c,u,credential_fingerprint(u))
                        security.success(STATE,email);security.audit(STATE,'admin_password_verified',actor=u['id'])
                        return self.reply({'mfaRequired':True,'mfaMode':mode},headers={'Set-Cookie':self.mfa_cookie(token)})
                    cookie=self.create_session(c,u)
                    security.success(STATE,email);security.audit(STATE,'register_success' if action=='register' else 'login_success',email,actor=u['id'])
                    return self.reply({'user':public_user(u)},headers={'Set-Cookie':cookie})
                if write and path=='/api/logout':
                    cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''))
                    if cookie.get(session_cookie_name()):c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(cookie[session_cookie_name()].value.encode()).hexdigest(),))
                    pending=cookie.get('__Host-petcircle_mfa' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else 'petcircle_mfa')
                    if pending:c.execute('DELETE FROM admin_mfa_challenges WHERE token=?',(hashlib.sha256(pending.value.encode()).hexdigest(),))
                    security.audit(STATE,'logout',actor=user['id'] if user else None)
                    return self.reply({'ok':True},headers={'Set-Cookie':f'{session_cookie_name()}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'+('; Secure' if os.environ.get('PETCIRCLE_PUBLIC_ORIGIN') else '')})
                if write and path=='/api/profile':
                    user=self.user(c,True); fields=[str(payload.get(k,'')).strip()[:200] for k in ['contact','company','country']]
                    if not all(fields):raise ValueError('请填写联系人、公司和国家／地区')
                    c.execute('UPDATE users SET contact=?,company=?,country=?,phone=? WHERE id=?',(*fields,str(payload.get('phone',''))[:100],user['id']))
                    return self.reply({'user':public_user(c.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone())})
                if path=='/api/home' and not write:
                    snapshot=home_refresh.load_snapshot(STATE);sections=[]
                    for slug,en,zh,sources in SERIES:
                        codes=recommendation_codes(c,snapshot,slug,user)
                        products=[product_public(c.execute('SELECT * FROM products WHERE code=?',(code,)).fetchone(),c,user) for code in codes]
                        sections.append({'id':slug,'products':products})
                    return self.reply({'sections':sections})
                if path=='/api/quotation-rules' and not write:return self.reply({'rules':public_quotation_rules(c)})
                if path=='/api/categories' and not write:return self.reply({'categories':list_categories(c,user,admin=bool(user and user['role']=='admin'))})
                if path=='/api/stock-check' and write:
                    lines=payload.get('lines',[])
                    if not isinstance(lines,list) or len(lines)>100:raise ValueError('请核对选款数量')
                    results=[]
                    for l in lines:
                        qty=integer(l.get('quantity'),1,100000);r=c.execute('SELECT v.sku,v.available,p.source_category,p.present,p.published FROM variants v JOIN products p ON p.code=v.code WHERE v.sku=? AND p.published=1 AND p.present=1',(str(l.get('sku','')),)).fetchone()
                        results.append({'sku':l.get('sku'),'ok':catalog_policy.can_view(r,user)})
                    return self.reply({'results':results})
                if path=='/api/products' and not write:
                    admin=q.get('admin')==['1']
                    if admin:
                        self.user(c,True,True)
                        erp_categories.refresh(c,SOURCE)
                    sql='SELECT * FROM products WHERE present=1 AND '+catalog_policy.visibility_sql(user,admin)+('' if admin else ' AND published=1');args=[]
                    if q.get('category',[''])[0]:
                        sql+=' AND code IN (SELECT pc.code FROM product_categories pc JOIN categories t ON t.id=pc.category_id WHERE t.active=1 AND (t.id=? OR t.parent_id=?))';args.extend([q['category'][0]]*2)
                    if admin and q.get('unclassified')==['1']:sql+=' AND NOT EXISTS (SELECT 1 FROM product_categories pc JOIN categories t ON t.id=pc.category_id WHERE pc.code=products.code AND t.active=1)'
                    if admin and q.get('directCategory',[''])[0]:sql+=' AND code IN (SELECT code FROM product_categories WHERE category_id=?)';args.append(q['directCategory'][0])
                    if admin and q.get('published',[''])[0]:
                        state=q['published'][0]
                        if state not in ['0','1']:raise ValueError('请选择有效上架状态')
                        sql+=' AND published=?';args.append(int(state))
                    if admin and q.get('sourceCategory',[''])[0]:sql+=' AND source_category=?';args.append(q['sourceCategory'][0])
                    if admin and q.get('sourceCategoryId',[''])[0]:sql+=erp_categories.DESCENDANT_FILTER;args.append(q['sourceCategoryId'][0])
                    if q.get('search',[''])[0]:sql+=' AND (name_zh LIKE ? OR name_en LIKE ? OR code LIKE ?)';args+=['%'+q['search'][0][:100]+'%']*3
                    if q.get('series',[''])[0]:
                        slug=q['series'][0]
                        if slug not in {s[0] for s in SERIES}:raise ValueError('请选择有效系列')
                        codes=series_codes(c,slug)
                        if codes:sql+=' AND code IN ('+','.join('?' for _ in codes)+')';args.extend(codes)
                        else:sql+=' AND 0'
                    if q.get('featured')==['1']:sql+=' AND featured=1'
                    page=max(1,min(1000,int(q.get('page',['1'])[0])));limit=24 if admin else 12
                    total=c.execute('SELECT count(*) FROM ('+sql+')',args).fetchone()[0]
                    sort=q.get('sort',['default' if admin else 'popular'])[0]
                    if sort not in ('default','popular','newest'):raise ValueError('请选择有效排序')
                    if sort=='popular':
                        # Same published actual-shipment snapshot as the homepage. Stable original order breaks ties.
                        outbound=home_refresh.load_snapshot(STATE).get('byCode',{})
                        def sales_key(product):
                            value=outbound.get(product['code'])
                            known=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and value>=0
                            return (not known,-value if known else 0)
                        filtered=list(c.execute(sql+' ORDER BY position,code',args))
                        filtered.sort(key=sales_key)
                        rows=filtered[(page-1)*limit:page*limit]
                    else:
                        order={'default':'position,code','newest':'(SELECT erp_created_at FROM catalog_metrics WHERE code=products.code) DESC,position,code'}[sort]
                        rows=c.execute(sql+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[limit,(page-1)*limit])
                    products=[product_public(p,c,user,admin) for p in rows]
                    home_codes=sorted({code for spec in SERIES for code in recommendation_codes(c,home_refresh.load_snapshot(STATE),spec[0])}) if admin else []
                    return self.reply({'products':products,'total':total,'page':page,'pages':max(1,math.ceil(total/limit)),**({'homeRecommendedCodes':home_codes,'erpCategories':erp_categories.options(c),'sourceCategories':[r[0] for r in c.execute('SELECT DISTINCT source_category FROM products WHERE present=1 AND site_eligible(source_category)=1 ORDER BY source_category')]} if admin else {})})
                if path.startswith('/api/products/'):
                    code=path.split('/')[3];p=c.execute('SELECT * FROM products WHERE code=?',(code,)).fetchone()
                    if not catalog_policy.can_view(p,user,admin=bool(user and user['role']=='admin')):return self.reply({'error':'产品暂未上架'},404)
                    if '/gallery/' in path:
                        filename=path.rsplit('/',1)[-1]
                        content=product_content(p,c)
                        allowed=content['images']+[content['guide_zh'],content['guide_en']]
                        if user and user['role']=='admin':allowed += [r[0] for r in c.execute('SELECT filename FROM product_image_candidates WHERE code=?',(code,))]
                        if filename not in allowed:return self.reply({'error':'图片不存在'},404)
                        return self.send_bytes((STATE/'images'/filename).read_bytes(),'image/jpeg')
                    if path.endswith('/image'):
                        if not p['photo'] and not p['image_url']:return self.reply({'error':'图片待完善'},404)
                        photo=STATE/'images'/ensure_image(p,c)
                        return self.send_bytes(photo.read_bytes(),'image/jpeg')
                    return self.reply({'product':product_public(p,c,user)})
                if write and path in ['/api/quote-preview','/api/quotes']:
                    user=self.user(c,True)
                    if path=='/api/quote-preview':
                        preview=quote_build(c,user,payload)
                        for l in preview['lines']:l.pop('image',None)
                        return self.reply({'quote':preview})
                    key=str(payload.get('requestKey',''))
                    if not re.fullmatch(r'[a-zA-Z0-9-]{12,100}',key):raise ValueError('请刷新页面后重新提交')
                    c.execute('BEGIN IMMEDIATE')
                    old=c.execute('SELECT * FROM quotes WHERE user_id=? AND request_key=?',(user['id'],key)).fetchone()
                    if old:return self.reply({'quote':quote_record(old,c,user)})
                    quote=quote_build(c,user,payload)
                    for l in quote['lines']:
                        src=STATE/'images'/l['image'];digest=hashlib.sha256(src.read_bytes()).hexdigest()+'.jpg';dst=STATE/'quote-images'/digest
                        if not dst.exists():shutil.copy2(src,dst)
                        l['image']=digest
                    first=not c.execute('SELECT 1 FROM quotes WHERE user_id=?',(user['id'],)).fetchone();num='PC'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d')+'-'+secrets.token_hex(4).upper();quote['number']=num
                    c.execute('INSERT INTO quotes(user_id,number,snapshot,total,quantity,currency,first_inquiry,created_at,request_key) VALUES(?,?,?,?,?,?,?,?,?)',(user['id'],num,json.dumps(quote,ensure_ascii=False),quote['total'],quote['quantity'],quote['currency'],first,now(),key))
                    if any(line.get('topic') for line in payload['lines']):
                        from server import topics
                        topics.quote_hits(c,payload['lines'],num)
                    return self.reply({'quote':quote_record(c.execute('SELECT * FROM quotes WHERE number=?',(num,)).fetchone(),c,user)},201)
                if path=='/api/quotes' and not write:
                    user=self.user(c,True);rows=c.execute('SELECT * FROM quotes WHERE user_id=? ORDER BY id DESC',(user['id'],)).fetchall()
                    return self.reply({'quotes':[quote_record(r,c,user) for r in rows]})
                if path.startswith('/api/quotes/'):
                    user=self.user(c,True);parts=path.split('/');qid=int(parts[3]);r=c.execute('SELECT * FROM quotes WHERE id=?',(qid,)).fetchone()
                    if not r or (user['role']!='admin' and r['user_id']!=user['id']):return self.reply({'error':'未找到报价单'},404)
                    if len(parts)>4 and parts[4]=='image':
                        data=json.loads(r['snapshot']);line=next((l for l in data['lines'] if l['code']==parts[5]),None)
                        if not line or not quote_line_allowed(c,parts[5],user):return self.reply({'error':'图片不存在'},404)
                        return self.send_bytes((STATE/'quote-images'/line['image']).read_bytes(),'image/jpeg')
                    if len(parts)>4 and parts[4] in ['pdf','xlsx']:
                        from server.exports import export_quote
                        snapshot=json.loads(r['snapshot'])
                        if any(not quote_line_allowed(c,l['code'],user) for l in snapshot.get('lines',[])):return self.reply({'error':'报价单包含无权查看的VIP定制款，无法导出'},403)
                        if not EXPORT_SLOTS.acquire(blocking=False):return self.reply({'error':'尝试次数过多，请稍后再试'},429,headers={'Retry-After':'10'})
                        try:data,ctype=export_quote(snapshot,parts[4],STATE,language=q.get('language',['en'])[0],c=c,user=user)
                        finally:EXPORT_SLOTS.release()
                        return self.send_bytes(data,ctype,headers={'Content-Disposition':f'attachment; filename="{r["number"]}.{parts[4]}"'})
                    if user['role']=='admin':c.execute('UPDATE quotes SET unread=0 WHERE id=?',(qid,));r=c.execute('SELECT * FROM quotes WHERE id=?',(qid,)).fetchone()
                    return self.reply({'quote':quote_record(r,c,user)})
                if path.startswith('/api/admin/'):
                    user=self.user(c,True,True)
                    if path=='/api/admin/visits/followups':
                        from server import visit_watch
                        return self.reply(visit_watch.save(STATE,payload) if write else visit_watch.summary(STATE,q.get('page',[None])[0]))
                    if path=='/api/admin/visits/followups/read' and write:
                        from server import visit_watch
                        return self.reply(visit_watch.mark_read(STATE,payload))
                    if path=='/api/admin/visits/event-image' and not write:
                        from server.visit_analysis import event_image
                        image=event_image(STATE/'visits.sqlite',q.get('id',[''])[0],STATE/'images')
                        if image is None:return self.reply({'error':'图片暂不可查看'},404)
                        return self.send_bytes(image.read_bytes(),'image/jpeg')
                    if path=='/api/admin/visits/own-ips':return self.reply({'ips':visit_activity.own_ips(STATE,payload if write else None),'currentIp':self.client_ip()})
                    if path=='/api/admin/visits' and not write:
                        from server.visit_analysis import report
                        return self.reply(report(STATE/'visits.sqlite',q))
                    if path=='/api/admin/sync' and not write:return self.reply(dict(SYNC_STATE))
                    if path=='/api/admin/sync' and write:
                        with SYNC_LOCK:
                            if not SYNC_STATE['running']:
                                SYNC_STATE.update(running=True,error='',result=None)
                                threading.Thread(target=sync_formal,daemon=True).start()
                        return self.reply({'running':True})
                    if path=='/api/admin/summary':return self.reply({'products':c.execute('SELECT count(*) FROM products WHERE present=1 AND site_eligible(source_category)=1').fetchone()[0],'published':c.execute('SELECT count(*) FROM products WHERE present=1 AND published=1 AND site_eligible(source_category)=1').fetchone()[0],'unread':c.execute('SELECT count(*) FROM quotes WHERE unread=1').fetchone()[0],'unreadMessages':c.execute('SELECT count(*) FROM messages WHERE unread=1').fetchone()[0],'sourceTime':dict(c.execute('SELECT key,value FROM metadata WHERE key IN (\'source_time\',\'imported_at\')').fetchall())})
                    if path=='/api/admin/messages' and not write:
                        page=max(1,min(100000,int(q.get('page',['1'])[0])));total=c.execute('SELECT count(*) FROM messages').fetchone()[0]
                        rows=[dict(r) for r in c.execute('SELECT * FROM messages ORDER BY unread DESC,id DESC LIMIT 50 OFFSET ?',((page-1)*50,))]
                        for row in rows:row.pop('request_key',None)
                        return self.reply({'messages':rows,'pages':max(1,math.ceil(total/50))})
                    if path=='/api/admin/messages' and write:
                        mid=integer(payload.get('id'),1)
                        if not c.execute('SELECT 1 FROM messages WHERE id=?',(mid,)).fetchone():return self.reply({'error':'未找到留言'},404)
                        c.execute('UPDATE messages SET unread=0 WHERE id=?',(mid,));return self.reply({'ok':True})
                    if path=='/api/admin/products' and write:
                        codes=payload.get('codes',[])
                        if not isinstance(codes,list) or not 1<=len(codes)<=500:raise ValueError('请选择产品')
                        changes=payload.get('changes',{});allowed={k:v for k,v in changes.items() if k in ['published','featured','position','category','categoryIds']}
                        if not allowed:raise ValueError('请选择要修改的内容')
                        if set(allowed)=={'published'}:
                            from server import publication
                            import sys
                            return self.reply(publication.apply(sys.modules[__name__],c,codes,bool(allowed['published'])))
                        for code in codes:
                            p=c.execute('SELECT * FROM products WHERE code=? AND present=1',(code,)).fetchone()
                            if not p:raise ValueError('产品不存在')
                            if allowed.get('published'):
                                from server import publication
                                import sys
                                problems=publication.issues(sys.modules[__name__],c,p)
                                if problems:raise ValueError(f"本批次未上架：{p['code']} · {p['name_zh']}，{'；'.join(problems)}")
                            if 'category' in allowed and allowed['category'] and not c.execute('SELECT 1 FROM categories WHERE id=? AND active=1',(allowed['category'],)).fetchone():raise ValueError('请选择有效分类')
                            if 'categoryIds' in allowed or 'category' in allowed:
                                ids=allowed.get('categoryIds', [allowed['category']] if allowed.get('category') else [])
                                set_product_categories(c,code,ids,changes.get('categoryMode','replace'))
                            for k,v in allowed.items():
                                if k in ['category','categoryIds']:continue
                                val=integer(v,0,99999) if k=='position' else int(bool(v)) if k in ['published','featured'] else str(v)
                                c.execute(f'UPDATE products SET {k}=? WHERE code=?',(val,code))
                        return self.reply({'ok':True})
                    if path=='/api/admin/product-content' and not write:
                        p=c.execute('SELECT * FROM products WHERE code=? AND present=1',(q.get('code',[''])[0],)).fetchone()
                        if not p:raise ValueError('产品不存在')
                        return self.reply({'content':product_content(p,c),'erpImages':[r[0] for r in c.execute('SELECT filename FROM product_image_candidates WHERE code=?',(p['code'],))]})
                    if path=='/api/admin/product-erp-images' and write:
                        return self.reply(pull_erp_images(c,str(payload.get('code',''))))
                    if path=='/api/admin/product-content' and write:
                        return self.reply(save_product_content(c,payload))
                    if path=='/api/admin/categories' and write:
                        if payload.get('replace') is True:
                            base=payload.get('baseIds')
                            if not isinstance(base,list) or set(base)!={r[0] for r in c.execute('SELECT id FROM categories WHERE active=1')}:raise ValueError('分类已更新，请刷新后再保存')
                        save_categories(c,payload.get('categories',[]),payload.get('replace') is True)
                        return self.reply({'ok':True})
                    if path=='/api/admin/customers' and not write:
                        return self.reply({'customers':[public_user(u) for u in c.execute("SELECT * FROM users WHERE role='customer' ORDER BY id DESC")]})
                    if path=='/api/admin/customers' and write:
                        customer_id=integer(payload.get('id'),1)
                        if not c.execute("SELECT 1 FROM users WHERE id=? AND role='customer'",(customer_id,)).fetchone():raise ValueError('请选择要修改的内容')
                        if 'isVip' in payload:
                            if not isinstance(payload['isVip'],bool):raise ValueError('请选择要修改的内容')
                            c.execute("UPDATE users SET is_vip=? WHERE id=? AND role='customer'",(int(payload['isVip']),customer_id))
                        if 'currency' in payload:
                            currency=payload['currency']
                            if currency not in ['USD','CNY']:raise ValueError('请选择报价币种')
                            c.execute("UPDATE users SET currency=? WHERE id=? AND role='customer'",(currency,customer_id))
                        if 'isVip' not in payload and 'currency' not in payload:raise ValueError('请选择要修改的内容')
                        return self.reply({'ok':True})
                    if path=='/api/admin/quotes' and not write:return self.reply({'quotes':[quote_record(r,c,user) for r in c.execute('SELECT * FROM quotes ORDER BY unread DESC,id DESC')]})
                    if path=='/api/admin/quotes' and write:
                        if payload.get('status') not in ['pending','following','closed']:raise ValueError('请选择跟进状态')
                        c.execute('UPDATE quotes SET status=? WHERE id=?',(payload['status'],integer(payload.get('id'),1)));return self.reply({'ok':True})
                if path.startswith('/media/'):
                    parts=path.split('/');section=parts[2] if len(parts)>2 else '';name=parts[3] if len(parts)==4 else ''
                    allowed=['petcircle-garden.png'] if section=='hero' else [r['image'] for r in json.loads((ROOT/'assets/production/materials.json').read_text())] if section=='production' else ['knitwear.jpg','coats.jpg','sweatshirts.jpg'] if section=='editorial' else ['size-guide-cn.jpeg','size-guide-en.jpeg'] if section=='guides' else []
                    if name not in allowed:return self.reply({'error':'未找到图片'},404)
                    p=ROOT/'assets'/section/name;return self.send_bytes(p.read_bytes(),mimetypes.guess_type(name)[0] or 'image/png')
                return self.reply({'error':'未找到内容'},404)
        except PermissionError as e:self.reply({'error':str(e)},403)
        except (ValueError,KeyError,TypeError,IndexError,json.JSONDecodeError) as e:self.reply({'error':str(e) if isinstance(e,ValueError) else '提交资料不完整，请检查后重试'},400)
        except Exception:
            import traceback;traceback.print_exc();self.reply({'error':'暂时无法完成，请稍后重试或联系我们'},500)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--port',type=int,default=8790);ap.add_argument('--sync',action='store_true');args=ap.parse_args();init()
    if args.sync:print(json.dumps(sync(),ensure_ascii=False))
    else:
        if not DB.exists():init()
        if os.environ.get("PETCIRCLE_HOME_EXTERNAL_REFRESH")!="1":home_refresh.start(STATE,SOURCE)
        print(f'PETCIRCLE backend: http://127.0.0.1:{args.port}',flush=True);BoundedHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()

"""官网管理员二次认证：RFC 6238、加密绑定密钥、单次恢复码与受限预登录。"""
import base64,hashlib,hmac,io,json,os,re,secrets,struct,time
from pathlib import Path
from urllib.parse import quote,urlencode
from cryptography.fernet import Fernet
import qrcode
import qrcode.image.svg
from server import security

ERROR='验证码或恢复码不正确、已使用或已过期，请重试'
EXPIRED='登录验证已过期，请重新输入账号和密码'

def init(c,state):
    c.executescript('''CREATE TABLE IF NOT EXISTS admin_mfa(user_id INTEGER PRIMARY KEY REFERENCES users(id),secret TEXT NOT NULL DEFAULT '',pending TEXT NOT NULL DEFAULT '',pending_until REAL NOT NULL DEFAULT 0,enabled INTEGER NOT NULL DEFAULT 0,version INTEGER NOT NULL DEFAULT 0,last_step INTEGER NOT NULL DEFAULT -1,recovery TEXT NOT NULL DEFAULT '[]');
    CREATE TABLE IF NOT EXISTS admin_mfa_challenges(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),fingerprint TEXT NOT NULL,expires REAL NOT NULL,mode TEXT NOT NULL,version INTEGER NOT NULL);''')
    path=Path(state)/'mfa.key'
    if not path.exists():
        if c.execute("SELECT 1 FROM admin_mfa WHERE secret!='' OR pending!=''").fetchone():raise RuntimeError('管理员认证加密密钥缺失')
        try:fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        except FileExistsError:pass
        else:
            with os.fdopen(fd,'wb') as f:f.write(Fernet.generate_key())
    os.chmod(path,0o600)

def cipher(state):return Fernet((Path(state)/'mfa.key').read_bytes())
def encrypt(state,user_id,value):return cipher(state).encrypt((str(user_id)+':'+value).encode()).decode()
def decrypt(state,user_id,value):
    plain=cipher(state).decrypt(value.encode()).decode();prefix=str(user_id)+':'
    if not plain.startswith(prefix):raise ValueError(ERROR)
    return plain[len(prefix):]

def totp(secret,step,digits=6):
    raw=hmac.new(base64.b32decode(secret),struct.pack('>Q',step),hashlib.sha1).digest();offset=raw[-1]&15
    return str((struct.unpack('>I',raw[offset:offset+4])[0]&0x7fffffff)%10**digits).zfill(digits)

def match_step(secret,code,last=-1):
    if not isinstance(code,str) or not re.fullmatch(r'[0-9]{6}',code):return None
    current=int(time.time()//30)
    for step in [current,current-1,current+1]:
        if step>last and hmac.compare_digest(totp(secret,step),code):return step
    return None

def recovery_hash(state,user_id,code):return security.identity(state,'mfa-recovery:'+str(user_id)+':'+code)
def recovery_codes(state,user_id):
    codes=[secrets.token_hex(8) for _ in range(10)]
    codes=['-'.join(code[i:i+4] for i in range(0,16,4)) for code in codes]
    return codes,json.dumps([recovery_hash(state,user_id,code.replace('-','')) for code in codes])

def start(c,user,fingerprint):
    row=c.execute('SELECT * FROM admin_mfa WHERE user_id=?',(user['id'],)).fetchone();mode='verify' if row and row['enabled'] else 'setup'
    token=secrets.token_urlsafe(32);c.execute('DELETE FROM admin_mfa_challenges WHERE expires<?',(time.time(),))
    c.execute('DELETE FROM admin_mfa_challenges WHERE user_id=?',(user['id'],))
    c.execute('INSERT INTO admin_mfa_challenges VALUES(?,?,?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),user['id'],fingerprint,time.time()+600,mode,row['version'] if row else 0))
    return token,mode

def challenge(c,token,fingerprint_fn):
    row=c.execute('SELECT * FROM admin_mfa_challenges WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    if not row or row['expires']<=time.time():raise PermissionError(EXPIRED)
    user=c.execute("SELECT * FROM users WHERE id=? AND role='admin'",(row['user_id'],)).fetchone()
    if not user or not hmac.compare_digest(row['fingerprint'],fingerprint_fn(user)):raise PermissionError(EXPIRED)
    mfa=c.execute('SELECT * FROM admin_mfa WHERE user_id=?',(user['id'],)).fetchone()
    if (mfa['version'] if mfa else 0)!=row['version']:raise PermissionError(EXPIRED)
    return row,user,mfa

def setup(c,state,user,mfa,rotate=False):
    if mfa and mfa['enabled'] and not rotate:raise PermissionError('请先验证当前身份后更换验证器')
    secret=base64.b32encode(secrets.token_bytes(20)).decode();pending=encrypt(state,user['id'],secret)
    c.execute('INSERT INTO admin_mfa(user_id,pending,pending_until) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET pending=excluded.pending,pending_until=excluded.pending_until',(user['id'],pending,time.time()+600))
    uri='otpauth://totp/'+quote('PETCIRCLE:'+user['email'],safe='')+'?'+urlencode({'secret':secret,'issuer':'PETCIRCLE','algorithm':'SHA1','digits':6,'period':30})
    image=qrcode.make(uri,image_factory=qrcode.image.svg.SvgPathImage,box_size=6,border=4);stream=io.BytesIO();image.save(stream)
    return {'qr':'data:image/svg+xml;base64,'+base64.b64encode(stream.getvalue()).decode(),'secret':secret}

def finish(c,state,challenge_row,user,mfa,code):
    if not mfa:raise ValueError(ERROR)
    recovery=None
    if challenge_row['mode'] in ['setup','rotate']:
        if (mfa['enabled'] and challenge_row['mode']!='rotate') or mfa['pending_until']<=time.time() or not mfa['pending']:raise ValueError(ERROR)
        secret=decrypt(state,user['id'],mfa['pending']);step=match_step(secret,code)
        if step is None:raise ValueError(ERROR)
        recovery,hashed=recovery_codes(state,user['id'])
        c.execute("UPDATE admin_mfa SET secret=pending,pending='',pending_until=0,enabled=1,version=version+1,last_step=?,recovery=? WHERE user_id=?",(step,hashed,user['id']))
        c.execute('DELETE FROM sessions WHERE user_id=?',(user['id'],))
    else:
        if not mfa['enabled']:raise ValueError(ERROR)
        step=match_step(decrypt(state,user['id'],mfa['secret']),code,mfa['last_step'])
        if step is not None:c.execute('UPDATE admin_mfa SET last_step=? WHERE user_id=?',(step,user['id']))
        else:
            normalized=re.sub(r'[-\s]','',code.lower()) if isinstance(code,str) else ''
            if not re.fullmatch(r'[0-9a-f]{16}',normalized):raise ValueError(ERROR)
            digest=recovery_hash(state,user['id'],normalized);hashes=json.loads(mfa['recovery'])
            matched=next((v for v in hashes if hmac.compare_digest(v,digest)),None)
            if matched is None:raise ValueError(ERROR)
            hashes.remove(matched);c.execute('UPDATE admin_mfa SET recovery=? WHERE user_id=?',(json.dumps(hashes),user['id']))
    c.execute('DELETE FROM admin_mfa_challenges WHERE token=?',(challenge_row['token'],))
    return c.execute('SELECT version FROM admin_mfa WHERE user_id=?',(user['id'],)).fetchone()[0],recovery

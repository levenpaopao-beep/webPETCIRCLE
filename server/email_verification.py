"""注册邮箱核验：Resend 发信，独立持久化限流与验证码摘要。"""
import hmac
import json
import os
import re
import secrets
import time
import urllib.request

from server import security

TTL = 600
COOLDOWN = 60
MAX_ATTEMPTS = 5


class DeliveryError(Exception):
    pass


class RateLimited(Exception):
    def __init__(self, retry):
        self.retry = retry


def normalize_email(value):
    if not isinstance(value, str):
        raise ValueError('请填写有效邮箱')
    email = value.strip().lower()
    if len(email) > 254 or not re.fullmatch(r'[^\s@<>\x00-\x1f\x7f]+@[^\s@<>\x00-\x1f\x7f]+\.[^\s@<>\x00-\x1f\x7f]+', email):
        raise ValueError('请填写有效邮箱')
    return email


def connect(state):
    c = security.connect(state)
    c.execute('''CREATE TABLE IF NOT EXISTS registration_codes(
        email_key TEXT PRIMARY KEY, nonce TEXT NOT NULL, digest TEXT NOT NULL,
        expires REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        delivered INTEGER NOT NULL DEFAULT 0, consumed INTEGER NOT NULL DEFAULT 0)''')
    return c


def digest(state, email, nonce, code):
    return security.identity(state, 'register-code:' + email + ':' + nonce + ':' + code)


def send_email(email, code, language, request_id):
    key = os.environ.get('RESEND_API_KEY', '').strip()
    sender = os.environ.get('PETCIRCLE_EMAIL_FROM', '').strip()
    if not key or not sender or any(ch in sender for ch in '\r\n'):
        raise DeliveryError()
    zh = language == 'zh'
    subject = 'PETCIRCLE 注册验证码' if zh else 'Your PETCIRCLE verification code'
    text = (f'你的 PETCIRCLE 注册验证码为：{code}\n\n验证码10分钟内有效，请勿向他人透露。\n如果不是你本人操作，请忽略此邮件。'
            if zh else f'Your PETCIRCLE verification code is: {code}\n\nThis code expires in 10 minutes. Do not share it with anyone.\nIf you did not request this code, you can ignore this email.')
    body = json.dumps({'from': sender, 'to': [email], 'subject': subject, 'text': text}).encode()
    request = urllib.request.Request('https://api.resend.com/emails', data=body,
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json',
                 'User-Agent': 'PETCIRCLE-Website/1.0', 'Idempotency-Key': 'registration-' + request_id}, method='POST')
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            result = json.loads(response.read(8192))
            if response.status != 200 or not isinstance(result, dict) or not result.get('id'):
                raise DeliveryError()
    except Exception:
        # 不将服务商响应、密钥、收件地址和验证码写入日志或返回给客户。
        raise DeliveryError() from None


def issue(state, email, ip, language):
    email = normalize_email(email)
    if not os.environ.get('RESEND_API_KEY') or not os.environ.get('PETCIRCLE_EMAIL_FROM'):
        raise DeliveryError()
    allowed, retry = security.consume(state, [
        ('email_code_cooldown', email, 1, COOLDOWN, True),
        ('email_code_hour', email, 5, 3600, True),
        ('email_code_day', email, 10, 86400, True),
        ('email_code_ip', ip, 20, 3600, True),
        ('email_code_global', 'register', 1000, 86400, True)])
    if not allowed:
        raise RateLimited(retry)
    nonce = secrets.token_hex(16)
    code = f'{secrets.randbelow(1000000):06d}'
    email_key = security.identity(state, email)
    with connect(state) as c:
        c.execute('DELETE FROM registration_codes WHERE expires<?', (time.time() - 86400,))
        c.execute('INSERT OR REPLACE INTO registration_codes(email_key,nonce,digest,expires) VALUES(?,?,?,?)',
                  (email_key, nonce, digest(state, email, nonce, code), time.time() + TTL))
    try:
        send_email(email, code, language, nonce)
    except DeliveryError:
        security.audit(state, 'register_email_failed', email)
        raise
    with connect(state) as c:
        c.execute('UPDATE registration_codes SET delivered=1 WHERE email_key=? AND nonce=?', (email_key, nonce))
    security.audit(state, 'register_email_sent', email)
    return {'ok': True, 'retryAfter': COOLDOWN, 'expiresIn': TTL}


def consume_code(state, email, code):
    """先提交错误次数或消费结果，再报错；业务事务回滚不会复活验证码。"""
    email = normalize_email(email)
    valid_shape = isinstance(code, str) and re.fullmatch(r'[0-9]{6}', code)
    accepted = False
    with connect(state) as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT nonce,digest,expires,attempts,delivered,consumed FROM registration_codes WHERE email_key=?',
                        (security.identity(state, email),)).fetchone()
        if row and row[2] > time.time() and row[3] < MAX_ATTEMPTS and row[4] and not row[5]:
            accepted = bool(valid_shape and hmac.compare_digest(row[1], digest(state, email, row[0], code)))
            c.execute('UPDATE registration_codes SET attempts=attempts+1,consumed=? WHERE email_key=?',
                      (int(accepted), security.identity(state, email)))
    if not accepted:
        raise ValueError('验证码不正确或已失效，请检查或重新获取')

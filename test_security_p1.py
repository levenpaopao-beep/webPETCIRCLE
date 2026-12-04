import base64
import hashlib
import http.client
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

if not hasattr(hashlib, "scrypt"):
    hashlib.scrypt = lambda password, *, salt, n=16384, r=8, p=1, maxmem=0, dklen=64: hashlib.pbkdf2_hmac("sha256", password, salt, 1000, dklen=dklen)

if "cryptography" not in sys.modules:
    _crypto = types.ModuleType("cryptography")
    _fernet_mod = types.ModuleType("cryptography.fernet")

    class _Fernet:
        def __init__(self, key):
            self.key = key

        @staticmethod
        def generate_key():
            return b"stub-key-32-bytes-for-unit-tests="

        def encrypt(self, data: bytes) -> bytes:
            return data

        def decrypt(self, token: bytes) -> bytes:
            return token

    _fernet_mod.Fernet = _Fernet
    _fernet_mod.InvalidToken = ValueError
    _crypto.fernet = _fernet_mod
    sys.modules["cryptography"] = _crypto
    sys.modules["cryptography.fernet"] = _fernet_mod

if "qrcode" not in sys.modules:
    _qr = types.ModuleType("qrcode")
    _qr_img = types.ModuleType("qrcode.image")
    _qr_svg = types.ModuleType("qrcode.image.svg")
    _qr_svg.SvgPathImage = object
    _qr.image = _qr_img
    _qr_img.svg = _qr_svg
    _qr.make = lambda *a, **kw: type("QR", (), {"save": lambda self, buf: buf.write(b"<svg/>")})()
    sys.modules["qrcode"] = _qr
    sys.modules["qrcode.image"] = _qr_img
    sys.modules["qrcode.image.svg"] = _qr_svg

from server import app, security, weekly_sync as w


class WebsiteSecurityP1Tests(unittest.TestCase):
    def test_security_rate_limit_no_zero_rows_window_expiry_and_mfa_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            # 1. increment=False must NOT insert count=0 placeholder rows
            for i in range(15):
                ok, _ = security.auth_gate(state, "login", f"1.2.3.{i}", f"missing{i}@example.com")
                self.assertTrue(ok)
            with security.connect(state) as c:
                zero_rows = c.execute("SELECT count(*) FROM counters WHERE kind='login_failures'").fetchone()[0]
                self.assertEqual(zero_rows, 0)

            # 2. Rows expire by their own window (not fixed 24h)
            ok, _ = security.consume(state, [("short_bucket", "u1", 1, 1, True)])
            self.assertTrue(ok)
            ok2, _ = security.consume(state, [("short_bucket", "u1", 1, 1, True)])
            self.assertFalse(ok2)
            with security.connect(state) as c:
                c.execute("UPDATE counters SET expires = ? WHERE kind='short_bucket'", (time.time() - 1,))
            ok3, _ = security.consume(state, [("short_bucket", "u1", 1, 1, True)])
            self.assertTrue(ok3)

            # 3. 20,000 public rows must NOT block mfa_* buckets
            with security.connect(state) as c:
                rows = [("login_ip", f"sub-{i}", time.time(), 1, time.time() + 300) for i in range(20000)]
                c.executemany("INSERT INTO counters(kind,subject,start,count,expires) VALUES(?,?,?,?,?)", rows)
            ok_mfa, _ = security.consume(state, [("mfa_challenge", "valid-challenge-token", 5, 600, True)])
            self.assertTrue(ok_mfa)

            # 4. Verify MFA route checks challenge existence BEFORE consuming mfa_challenge
            import inspect
            src = inspect.getsource(app.Handler)
            idx_mfa_ip = src.find("('mfa_ip'")
            idx_chal = src.find("admin_mfa.challenge(")
            idx_mfa_chal = src.find("('mfa_challenge'")
            self.assertGreater(idx_mfa_ip, 0)
            self.assertGreater(idx_chal, idx_mfa_ip)
            self.assertGreater(idx_mfa_chal, idx_chal)

    def test_weekly_sync_multi_warehouse_stock_and_sku_deleted_normalization(self):
        # 1. Multi-warehouse SKU (A=50, B=0 newer timestamp) sums to 50 -> must NOT delist
        physical = [
            {"仓库编号": "WH1", "商家编码（新）": "A-S", "实际库存": 50, "修改时间": "2026-12-01 01:00:00"},
            {"仓库编号": "WH2", "商家编码（新）": "A-S", "实际库存": 0, "修改时间": "2026-12-02 01:00:00"},
        ]
        stock, conflicts = w.aggregate_physical_stock(physical)
        self.assertEqual(conflicts, set())
        self.assertEqual(stock["A-S"]["实际库存"], 50.0)
        rows = [{"sku": "A-S", "producing": 0, "purchasing": 0}]
        self.assertFalse(w.should_delist(rows, {"A-S"}, stock, conflicts))

        # 2. Missing timestamp conflict within same warehouse -> conflict -> must NOT delist
        physical_conflict = [
            {"仓库编号": "WH1", "商家编码（新）": "B-S", "实际库存": 10, "修改时间": ""},
            {"仓库编号": "WH1", "商家编码（新）": "B-S", "实际库存": 0, "修改时间": "2026-12-02 01:00:00"},
        ]
        stock2, conflicts2 = w.aggregate_physical_stock(physical_conflict)
        self.assertIn("B-S", conflicts2)
        self.assertFalse(w.should_delist([{"sku": "B-S", "producing": 0, "purchasing": 0}], {"B-S"}, stock2, conflicts2))

        # 3. Duplicate SKU rows in snapshot with differing transit -> must NOT delist
        dup_rows = [
            {"sku": "C-S", "producing": 5, "purchasing": 0},
            {"sku": "C-S", "producing": 0, "purchasing": 0},
        ]
        self.assertFalse(w.should_delist(dup_rows, {"C-S"}, {"C-S": {"实际库存": 0}}, set()))

        # 4. SKU已删除 normalization
        for val in ("0", "0.0", 0.0, False, "False", "否"):
            self.assertTrue(w.is_sku_active(val), repr(val))
            self.assertFalse(w.is_sku_deleted(val), repr(val))
        for val in ("1", "1.0", 1.0, True, "True", "是"):
            self.assertTrue(w.is_sku_deleted(val), repr(val))
            self.assertFalse(w.is_sku_active(val), repr(val))

    def test_mixed_category_new_product_vip_and_restored_product_not_autopublished(self):
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(
            "CREATE TABLE categories(id TEXT PRIMARY KEY, zh TEXT, en TEXT, position INTEGER DEFAULT 0, parent_id TEXT DEFAULT '', source_names TEXT DEFAULT '[]', active INTEGER DEFAULT 1);"
            "CREATE TABLE erp_category_map(source_name TEXT, category_id TEXT);"
            "CREATE TABLE products(code TEXT PRIMARY KEY, name_zh TEXT, name_en TEXT, source_category TEXT, category TEXT, published INTEGER DEFAULT 0, featured INTEGER DEFAULT 0, position INTEGER DEFAULT 100, photo TEXT DEFAULT '', present INTEGER DEFAULT 1, image_url TEXT DEFAULT '');"
            "CREATE TABLE product_categories(code TEXT, category_id TEXT, position INTEGER DEFAULT 0);"
            "CREATE TABLE variants(sku TEXT PRIMARY KEY, code TEXT, color TEXT, size TEXT, price REAL, available REAL, weight REAL, carton_qty REAL, carton_size TEXT);"
            "CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);"
            "CREATE TABLE catalog_metrics(code TEXT PRIMARY KEY, sold_count INTEGER, erp_created_at TEXT);"
        )
        # Previously missing product with stale published=1 must NOT auto-republish on restore
        c.execute(
            "INSERT INTO products(code,name_zh,name_en,source_category,category,published,present) VALUES('RESTORE','旧款','Old','毛衣','manual',1,0)"
        )
        rows = [
            dict(code="MIXVIP", sku="MIXVIP-S", spec="红色/S", category="毛衣", price=30, available=5, producing=0, purchasing=0),
            dict(code="MIXVIP", sku="MIXVIP-M", spec="红色/M", category="客人定制款", price=30, available=5, producing=0, purchasing=0),
            dict(code="MIXEXCL", sku="MIXEXCL-S", spec="红色/S", category="毛衣", price=30, available=5, producing=0, purchasing=0),
            dict(code="MIXEXCL", sku="MIXEXCL-M", spec="红色/M", category="辅料", price=30, available=5, producing=0, purchasing=0),
            dict(code="RESTORE", sku="RESTORE-S", spec="蓝色/S", category="毛衣", price=30, available=5, producing=0, purchasing=0),
        ]
        master = [
            {"货品编码": "MIXVIP", "商家编码（新）": "MIXVIP-S", "货品分类名称": "毛衣", "SKU已删除": "0.0"},
            {"货品编码": "MIXVIP", "商家编码（新）": "MIXVIP-M", "货品分类名称": "客人定制款", "SKU已删除": False},
            {"货品编码": "MIXEXCL", "商家编码（新）": "MIXEXCL-S", "货品分类名称": "毛衣", "SKU已删除": "0"},
            {"货品编码": "MIXEXCL", "商家编码（新）": "MIXEXCL-M", "货品分类名称": "辅料", "SKU已删除": "0"},
            {"货品编码": "RESTORE", "商家编码（新）": "RESTORE-S", "货品分类名称": "毛衣", "SKU已删除": "0"},
        ]
        stock = {r["sku"]: {"实际库存": 5} for r in rows}
        inputs = (
            {"rows": rows, "synced_at": "2026-12-04 03:00:00"},
            master,
            stock,
            set(),
            {"byCode": {}},
            {"version": 1, "metric": "sales180_plus_history", "byCode": {}},
            {"cn": {}, "fob": {}},
            "hash",
        )
        w.apply(app, c, inputs)

        mix_vip = c.execute("SELECT source_category, category, published, present FROM products WHERE code='MIXVIP'").fetchone()
        self.assertIsNotNone(mix_vip)
        self.assertIn("客人定制款", mix_vip["source_category"])
        self.assertEqual(mix_vip["category"], "vip-custom")
        self.assertEqual(mix_vip["published"], 0)
        self.assertFalse(app.catalog_policy.can_view(dict(mix_vip), {"role": "customer", "is_vip": 1}))
        published_vip = {**dict(mix_vip), "published": 1}
        self.assertFalse(app.catalog_policy.can_view(published_vip, None))
        self.assertFalse(app.catalog_policy.can_view(published_vip, {"role": "customer", "is_vip": 0}))
        self.assertTrue(app.catalog_policy.can_view(published_vip, {"role": "customer", "is_vip": 1}))

        mix_excl = c.execute("SELECT * FROM products WHERE code='MIXEXCL'").fetchone()
        self.assertIsNone(mix_excl)

        restored = c.execute("SELECT present, published FROM products WHERE code='RESTORE'").fetchone()
        self.assertEqual(restored["present"], 1)
        self.assertEqual(restored["published"], 0)

    def test_p2_pbkdf2_workbench_admin_no_enum_public_init_rate_limit_headers_and_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            acc_file = root / "operator_accounts.json"
            salt = "web_salt_123456"
            derived = hashlib.pbkdf2_hmac("sha256", b"WebAdmin!9", salt.encode(), 310000, dklen=32)
            digest = f"pbkdf2_sha256$310000${base64.b64encode(derived).decode('ascii')}"
            acc_file.write_text(
                json.dumps({
                    "accounts": [{
                        "username": "wb_admin",
                        "owner": "Admin",
                        "role": "admin",
                        "enabled": True,
                        "password_salt": salt,
                        "password_hash": digest,
                    }]
                }),
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"PETCIRCLE_WORKBENCH_ACCOUNTS": str(acc_file)}, clear=False):
                self.assertTrue(app.password_matches("WebAdmin!9", "workbench:wb_admin"))
                self.assertFalse(app.password_matches("Wrong", "workbench:wb_admin"))

            # Public origin init must NOT create admin@petcircle.local or 管理员登录.txt
            state_pub = root / "state_pub"
            db_pub = state_pub / "website.sqlite"
            with patch.dict(os.environ, {"PETCIRCLE_PUBLIC_ORIGIN": "https://www.petcirclevip.com"}, clear=False), \
                 patch.object(app, "STATE", state_pub), \
                 patch.object(app, "DB", db_pub):
                app.init()
                self.assertFalse((state_pub / "管理员登录.txt").exists())
                with app.connect() as c:
                    self.assertIsNone(c.execute("SELECT 1 FROM users WHERE email='admin@petcircle.local'").fetchone())

            # Local init (no PETCIRCLE_PUBLIC_ORIGIN) creates 管理员登录.txt with 0600
            state_loc = root / "state_loc"
            db_loc = state_loc / "website.sqlite"
            saved_origin = os.environ.pop("PETCIRCLE_PUBLIC_ORIGIN", None)
            try:
                with patch.object(app, "STATE", state_loc), patch.object(app, "DB", db_loc):
                    app.init()
                    cred_file = state_loc / "管理员登录.txt"
                    self.assertTrue(cred_file.exists())
                    self.assertEqual(cred_file.stat().st_mode & 0o777, 0o600)

                    # Pre-create linked workbench admin + blocked category product + authenticated admin session
                    with patch.dict(os.environ, {"PETCIRCLE_WORKBENCH_ACCOUNTS": str(acc_file)}, clear=False), \
                         app.connect() as c:
                        app.enable_workbench_admins(["wb_admin"])
                        # Also test combined /api/admin/products enforces publication.issues
                        c.execute(
                            "INSERT INTO products(code,name_zh,name_en,source_category,category,published,present,image_url) VALUES('EXCL1','辅料','Zipper','辅料','all',0,1,'')"
                        )

                    server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
                    port = server.server_address[1]
                    t = threading.Thread(target=server.serve_forever, daemon=True)
                    t.start()
                    try:
                        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        # Security headers on GET /api/me and fetch CSRF token
                        conn.request("GET", "/api/me")
                        r_me = conn.getresponse()
                        r_me.read()
                        self.assertEqual(r_me.getheader("X-Frame-Options"), "DENY")
                        self.assertEqual(r_me.getheader("X-Content-Type-Options"), "nosniff")
                        self.assertEqual(r_me.getheader("Referrer-Policy"), "same-origin")

                        conn.request("GET", "/api/security-token")
                        r_tok = conn.getresponse()
                        csrf_tok = json.loads(r_tok.read())["token"]
                        post_headers = {
                            "Content-Type": "application/json",
                            "Origin": f"http://127.0.0.1:{port}",
                            "Cookie": f"petcircle_csrf={csrf_tok}",
                            "X-CSRF-Token": csrf_tok,
                        }

                        # Admin login short password must produce identical 400 error for existing and nonexistent usernames
                        with patch.dict(os.environ, {"PETCIRCLE_WORKBENCH_ACCOUNTS": str(acc_file)}, clear=False):
                            conn.request("POST", "/api/login", body=json.dumps({"admin": True, "email": "wb_admin", "password": "abc"}), headers=post_headers)
                            r_existing = conn.getresponse()
                            b_existing = json.loads(r_existing.read())
                            conn.request("POST", "/api/login", body=json.dumps({"admin": True, "email": "nonexistent_wb_user", "password": "abc"}), headers=post_headers)
                            r_missing = conn.getresponse()
                            b_missing = json.loads(r_missing.read())
                        self.assertEqual(r_existing.status, 400)
                        self.assertEqual(r_existing.status, r_missing.status)
                        self.assertEqual(b_existing["error"], "账号或密码不正确")
                        self.assertEqual(b_existing["error"], b_missing["error"])

                        # Pre-DB IP rate limit on /api/register/email-code (blocks on 21st even if email exists)
                        with app.connect() as c:
                            c.execute(
                                "INSERT INTO users(email,password,contact,company,country,role,created_at) VALUES('dup@example.com','x','c','co','US','customer','2026-12-04')"
                            )
                        for idx in range(20):
                            conn.request("POST", "/api/register/email-code", body=json.dumps({"email": "dup@example.com"}), headers=post_headers)
                            resp_i = conn.getresponse()
                            resp_i.read()
                            self.assertEqual(resp_i.status, 400)
                        conn.request("POST", "/api/register/email-code", body=json.dumps({"email": "dup@example.com"}), headers=post_headers)
                        resp_21 = conn.getresponse()
                        resp_21.read()
                        self.assertEqual(resp_21.status, 429)
                        self.assertIsNotNone(resp_21.getheader("Retry-After"))

                        # Combined /api/admin/products with published=True enforces publication.issues
                        admin_user = {"id": 1, "email": "wb_admin", "role": "admin", "contact": "Admin", "company": "P", "country": "China", "phone": "", "currency": "USD"}
                        with patch.object(app.Handler, "user", return_value=admin_user):
                            conn.request("POST", "/api/admin/products", body=json.dumps({"codes": ["EXCL1"], "changes": {"published": True, "featured": True}}), headers=post_headers)
                            r_pub = conn.getresponse()
                            b_pub = json.loads(r_pub.read())
                        self.assertEqual(r_pub.status, 400)
                        self.assertIn("不在官网展示范围", b_pub["error"])
                        conn.close()
                    finally:
                        server.shutdown()
                        server.server_close()
            finally:
                if saved_origin is not None:
                    os.environ["PETCIRCLE_PUBLIC_ORIGIN"] = saved_origin


if __name__ == "__main__":
    unittest.main()

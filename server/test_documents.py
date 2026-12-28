import json
import os
import tempfile
import unittest
from pathlib import Path

_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["PETCIRCLE_SITE_STATE"] = _TMP_DIR.name

from server import app, documents, topics  # noqa: E402


class _FakeHandler:
    def __init__(self, user_row=None):
        self.status = None
        self.content_type = None
        self.body = None
        self.json_body = None
        self._user = user_row

    def user(self, _c):
        return self._user

    def reply(self, payload, status=200):
        self.status = status
        self.json_body = payload
        return status

    def send_bytes(self, data, content_type):
        self.status = 200
        self.content_type = content_type
        self.body = data
        return 200


class DocumentsVersionDriftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orig_state = app.STATE
        cls.orig_db = app.DB
        cls.tmpdir = tempfile.TemporaryDirectory()
        app.STATE = Path(cls.tmpdir.name)
        app.DB = app.STATE / "website.sqlite"
        app.init()
        with app.connect() as c:
            topics.init(c, list(topics.defs))
            c.execute(
                "INSERT INTO products(code,name_zh,name_en,source_category,category,published,present) "
                "VALUES('PUB001','公开款','Public Blank Tee','光板','everyday-apparel',1,1)"
            )
            c.execute(
                "INSERT INTO products(code,name_zh,name_en,source_category,category,published,present) "
                "VALUES('VIP001','定制款','VIP Custom Tee','客人定制款','everyday-apparel',1,1)"
            )
            c.execute(
                "INSERT INTO products(code,name_zh,name_en,source_category,category,published,present) "
                "VALUES('OFF001','下架款','Unpublished Tee','光板','everyday-apparel',0,1)"
            )
            c.commit()

    @classmethod
    def tearDownClass(cls):
        app.STATE = cls.orig_state
        app.DB = cls.orig_db
        cls.tmpdir.cleanup()

    def _seed_and_drift(self, entries):
        with app.connect() as c:
            v = topics.version(c)
            c.execute("DELETE FROM topic_html")
            for path, html in entries.items():
                c.execute(
                    "INSERT OR REPLACE INTO topic_html(path, body, version) VALUES(?,?,?)",
                    (path, html.encode("utf-8"), v),
                )
            # Trigger metadata insert so topic_version increments to v + 1
            c.execute(
                "INSERT OR REPLACE INTO metadata(key, value) VALUES('drift_probe', ?)",
                (str(v + 1),),
            )
            new_v = topics.version(c)
            c.commit()
        self.assertGreater(new_v, v)

    def test_non_topic_stale_cache_served_on_version_drift(self):
        home_html = "<html><body><h1>PETCIRCLE Home</h1><a href='/product/PUB001'>Item</a></body></html>"
        about_html = "<html><body><table class='factory-specs-table'></table></body></html>"
        self._seed_and_drift({"/": home_html, "/about": about_html})

        for path, expected in [("/", home_html), ("/about", about_html)]:
            h = _FakeHandler()
            documents.serve(h, path)
            self.assertEqual(h.status, 200)
            self.assertEqual(h.content_type, "text/html; charset=utf-8")
            self.assertEqual(h.body.decode("utf-8"), expected)

    def test_private_or_unpublished_product_returns_404_even_with_stale_cache(self):
        self._seed_and_drift({
            "/product/VIP001": "<html><body>VIP SECRET</body></html>",
            "/product/OFF001": "<html><body>OFFLINE SECRET</body></html>",
        })
        for path in ("/product/VIP001", "/product/OFF001"):
            h = _FakeHandler()
            documents.serve(h, path)
            self.assertEqual(h.status, 404)
            self.assertIsNone(h.body)

    def test_public_product_stale_cache_served_on_version_drift(self):
        prod_html = "<html><body><h1>Public Blank Tee</h1></body></html>"
        self._seed_and_drift({"/product/PUB001": prod_html})

        h = _FakeHandler()
        documents.serve(h, "/product/PUB001")
        self.assertEqual(h.status, 200)
        self.assertEqual(h.body.decode("utf-8"), prod_html)

    def test_uncached_path_falls_back_to_shell_html(self):
        self._seed_and_drift({"/": "<html><body>Home</body></html>"})
        h = _FakeHandler()
        documents.serve(h, "/unknown-page")
        self.assertEqual(h.status, 200)
        self.assertIn(b'<div id="root"></div>', h.body)

    def test_disabled_topic_returns_404_even_with_stale_cache(self):
        slug = "blank-dog-clothes"
        with app.connect() as c:
            cfg, _ = topics.config(c, slug)
            orig_cfg = dict(cfg)
            cfg["enabled"] = False
            c.execute("UPDATE topics SET config=? WHERE slug=?", (json.dumps(cfg), slug))
            c.commit()
        try:
            self._seed_and_drift({f"/collection/{slug}": "<html><body>Disabled Topic</body></html>"})
            h = _FakeHandler()
            documents.serve(h, f"/collection/{slug}")
            self.assertEqual(h.status, 404)
            self.assertIsNone(h.body)
        finally:
            with app.connect() as c:
                c.execute("UPDATE topics SET config=? WHERE slug=?", (json.dumps(orig_cfg), slug))
                c.commit()


if __name__ == "__main__":
    unittest.main()

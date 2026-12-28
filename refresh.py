"""Generate and validate the public documents before publishing one consistent version."""

from pathlib import Path
import json, math, re
from server.topics import ROOT, app, defs, select, config, status, page, version, inventory
import subprocess, xml.etree.ElementTree as ET

origin = "https://www.petcirclevip.com"
dist = ROOT / "web/dist/client"


def render(pages):
    return json.loads(
        subprocess.run(
            ["node", "web/topic-ssr.cjs"],
            input=json.dumps(pages).encode(),
            capture_output=False,
            stdout=subprocess.PIPE,
            check=True,
            timeout=45,
            cwd=ROOT,
        ).stdout
    )


def urls(file):
    return [x.text.removeprefix(origin) for x in ET.parse(file).iter() if x.tag.endswith("}loc")]


def paths(c, inv):
    for slug, raw in c.execute("select slug,config from topics"):
        cfg = json.loads(raw)
        if cfg["enabled"] and select(slug, inv, cfg):
            yield "/collection/" + slug


def sitemap(c, base=None, inv=None):
    if inv is None:
        inv = inventory(c)
    if base is None:
        base = urls(ROOT / "baseline/sitemap.xml")
    valid = {r["category"] for r in inv.values()}
    cats = {"porch-goose-outfits": "porch-goose", "clearance-value": "clearance"}
    base = [
        u
        for u in base
        if (not u.startswith("/product/") or u[9:] in inv)
        and (not u.startswith("/collection/") or cats.get(u[12:], u[12:]) in valid)
    ]
    allurls = base + list(paths(c, inv))
    if len(set(allurls)) != len(allurls):
        raise ValueError("重复网址")
    return (
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join("<url><loc>" + origin + p + "</loc></url>" for p in allurls)
        + "</urlset>"
    ).encode()


def refresh(c, fail=False, stage=dist, expected=None):
    c.execute("begin")
    v = version(c)
    inv = inventory(c)
    if expected is not None and expected != v:
        raise ValueError("刷新期间资料已改变")
    base = urls(stage / "sitemap.xml")
    if len(base) < len(urls(ROOT / "baseline/sitemap.xml")) * 0.8:
        raise ValueError("原站数量骤减")
    documents = {}
    pages = []
    counts = {}
    diff = {}
    for u in base:
        html = (stage / u.lstrip("/") / "index.html").read_text()
        if u.startswith("/collection/") and (len(html.encode("utf-8")) < 10000 or "/product/" not in html):
            raise ValueError(f"分类/专题页空壳或缺少商品内链: {u}")
        codes = set(re.findall(r"/(?:api/products|product)/([a-zA-Z0-9_-]+)", html))
        if codes - inv.keys():
            raise ValueError("旧页面含失效商品，请先重新构建")
        documents[u] = html.encode()
    old = dict(c.execute("select key,value from metadata where key='topic_counts'"))
    previous = json.loads(old.get("topic_counts", "{}"))
    for url in paths(c, inv):
        slug = url.removeprefix("/collection/")
        cfg, _ = config(c, slug)
        ids = select(slug, inv, cfg)
        if len(ids) < previous.get(slug, 0) * 0.7:
            raise ValueError("专题数量骤减")
        counts[slug] = len(ids)
        d = defs[slug]["baseline"]
        diff[slug] = {
            "基线": len(d),
            "当前": len(ids),
            "未入选": {
                k: status(slug, inv[k], cfg) if k in inv else "不可见" for k in d if k not in ids
            },
            "新增": sorted(set(ids) - d.keys()),
        }
        for i in range(1, math.ceil(len(ids) / 24) + 1):
            data = page(c, slug, i, None, False, inv, cfg)
            for p in data["products"]:
                if (
                    not p["image"]
                    or not p["variants"]
                    or not p["nameEn"]
                    or not (app.STATE / "images" / inv[p["code"]]["photo"]).is_file()
                ):
                    raise ValueError("缺少商品资料")
            pages.append(data)
    if len(counts) != sum(json.loads(r[0])["enabled"] for r in c.execute("select config from topics")):
        raise ValueError("空专题")
    for data, html in zip(pages, render(pages), strict=True):
        path = (
            "/collection/"
            + data["slug"]
            + ("/page/" + str(data["number"]) if data["number"] > 1 else "")
        )
        if html.count("<h1") != 1 or "ItemList" not in html or origin + path not in html:
            raise ValueError("页面校验失败")
        if len(html.encode("utf-8")) < 10000 or "/product/" not in html:
            raise ValueError(f"分类/专题页空壳或缺少商品内链: {path}")
        documents[path] = html.encode()
    documents["/sitemap.xml"] = sitemap(c, base, inv)
    if documents["/sitemap.xml"].count(b"<loc>") != len(base) + len(counts):
        raise ValueError("地图数量不一致")
    c.commit()
    c.execute("begin immediate")
    if version(c) != v:
        raise ValueError("刷新期间资料已改变")
    c.execute("insert or replace into metadata values('topic_counts',?)", (json.dumps(counts),))
    c.execute("delete from topic_html")
    c.executemany(
        "insert or replace into topic_html values(?,?,?)",
        [(u, b, version(c)) for u, b in documents.items()],
    )
    if fail:
        raise ValueError("模拟切换失败")
    c.commit()
    return dict(base=len(base), topics=counts, pages=len(pages), diff=diff)


def rebuild(c):
    import tempfile, os

    v = version(c)
    with tempfile.TemporaryDirectory(dir=app.STATE) as folder:
        stage = Path(folder)
        (stage / "index.html").write_bytes((ROOT / "web/shell.html").read_bytes())
        subprocess.run(
            ["node", "web/scripts/prerender-public-pages.mjs", str(stage)],
            cwd=ROOT,
            env={**os.environ, "PETCIRCLE_PUBLIC_API": os.environ.get("PETCIRCLE_PUBLIC_API","http://127.0.0.1:8790")},
            stdout=subprocess.PIPE,
            check=True,
            timeout=120,
        )
        subprocess.run(["node","verify-stage.mjs",str(stage)],cwd=ROOT,check=True,stdout=subprocess.PIPE,timeout=60)
        return refresh(c, stage=stage, expected=v)


if __name__ == "__main__":
    import sys

    with app.connect() as c:
        result = rebuild(c) if "--stage" in sys.argv else refresh(c)
    print(json.dumps({k:v for k,v in result.items() if k!="diff"}))

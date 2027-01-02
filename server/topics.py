"""Local topic catalogue. No external requests. Always evaluate with guest visibility."""

from server import app, catalog_policy, home_refresh
import json, re, math, hashlib

ROOT = app.ROOT
defs = json.loads((ROOT / "baseline/topics.json").read_text())
guides = [
    "private-label-oem-pet-apparel",
    "pet-apparel-sizing-guide",
    "blank-dog-clothes-customization",
    "holiday-pet-apparel-wholesale-timeline",
    "wholesale-dog-wedding-dresses-guide",
    "dog-denim-knitwear-oem-guide",
]
copy = [
    (
        "空白狗T恤与光板宠物卫衣",
        "昆山工厂直供空白狗T恤、光板狗卫衣与打底衫，适配 DTF、热转印与刺绣工艺；目录款 100 件起批，500 件起支持定制领标、吊牌与品牌包装。",
        "Can I print on every style?",
        "Suitability depends on the garment and printing method. Share your artwork and preferred style for review.",
        "每款都能印花吗？",
        "请提供图案和款号，我们会结合面料和工艺核对。",
        2,
    ),
    (
        "宠物卫衣与连帽衫",
        "比较圆领与连帽款，按尺码和数量加入询价单。",
        "Where can I find plain styles?",
        "See Blank Dog Clothes for options to discuss with our team.",
        "哪里可以找光板款？",
        "请浏览空白宠物服装专题。",
        2,
    ),
    (
        "情人节宠物服装",
        "挑选情人节卫衣和裙装，请告诉我们计划开售的日期。",
        "When should I enquire?",
        "Share your target selling date and destination so we can review timing.",
        "何时询价？",
        "请提供目标开售日期及目的地，以便核对时间。",
        3,
    ),
    (
        "宠物婚纱与礼服",
        "挑选婚纱、燕尾服和礼服，按款核对尺码并加入询价单。",
        "How do I compare formal styles?",
        "Check chest measurements and back length for each design.",
        "如何比较礼服版型？",
        "请逐款核对胸围和背长。",
        4,
    ),
    (
        "宠物针织毛衣",
        "为秋冬系列挑选针织毛衣，订购数量按各款尺码分别填写。",
        "Can I use one size chart for all knits?",
        "Check measurements for each knit before selecting sizes.",
        "毛衣尺码通用吗？",
        "请逐款核对尺寸后选码。",
        5,
    ),
    (
        "宠物外套与马甲",
        "比较外套、夹克与马甲的款式和尺码，选择询价数量。",
        "How do I check the fit over a shirt?",
        "Send the style number and chest measurement with the base layer on.",
        "叠穿怎么选码？",
        "请提供款号及穿打底衫后的胸围。",
        1,
    ),
    (
        "宠物四脚衣与背带裤",
        "昆山工厂直供宠物背带裤、牛仔背带裤与四脚衣，目录款 100 件起混码批发，500 件起贴牌定制，支持 XS–5XL 全尺码与快速打样。",
        "Which measurements matter for jumpsuits?",
        "Compare back length, chest and leg openings for the chosen style.",
        "四脚衣需要核对哪些尺寸？",
        "请核对背长、胸围和裤脚尺寸。",
        5,
    ),
    (
        "圣诞宠物服装",
        "挑选圣诞毛衣、卫衣与节日装。请提供款号、数量和目标开售日期。",
        "What should I include in a seasonal enquiry?",
        "List quantities by size, destination and your target selling date.",
        "节日询价需提供什么？",
        "请提供分码数量、目的地和目标开售日期。",
        3,
    ),
    (
        "万圣节宠物服装",
        "按尺码比较万圣节卫衣与变身装，为节日系列选款询价。",
        "Can I mix costumes in a quote?",
        "Add styles separately and check the minimums in your quote list.",
        "可以混款询价吗？",
        "可以逐款加入询价单，并核对各款起订要求。",
        3,
    ),
]
heroes = {
    "blank-dog-clothes": ["330318216", "3303186244", "3303188165"],
    "dog-hoodies-sweatshirts": ["330317655", "330317517", "330317300"],
    "christmas-dog-clothes": ["330317468", "330317568", "330317417"],
    "dog-coats-vests": ["330318330", "330317865", "330317920"],
    "dog-knitwear-sweaters": ["330317528", "330317995", "330318340"],
    "valentines-dog-clothes": ["330317867", "330317669", "330317602"],
    "dog-overalls-jumpsuits": ["330317941", "330317356", "330317406"],
    "dog-wedding-formal-wear": ["330317855", "330318388", "330317858"],
    "halloween-dog-costumes": ["330317445", "330317456", "330317471"],
}


def initial(slug):
    d = defs[slug]
    zh, body, q, a, z, b, i = copy[list(defs).index(slug)]
    en = d["title"].split(" |")[0].removeprefix("Wholesale ")
    custom_en = {
        "blank-dog-clothes": (
            "Wholesale Blank Dog Shirts, Hoodies & Sweatshirts (100 Pcs MOQ)",
            "Source blank dog shirts, plain dog hoodies, and unbranded cotton/fleece pet tees directly from our Kunshan, China factory—starting at 100 pcs per style for catalog wholesale and 500 pcs for private-label woven tags, hangtags, and custom polybags. Engineered with smooth back panels for DTF, HTV, screen printing, and embroidery.",
        ),
        "dog-knitwear-sweaters": (
            "Wholesale Dog Sweaters, Knitwear & Dog Sweater Blanks",
            "Order wholesale dog sweaters, cable-knit jumpers, and plain dog sweater blanks directly from our Kunshan flat-knitting factory. Catalog wholesale starts at 100 pcs per style (mixed sizes), private-label tags at 500 pcs, and custom jacquard OEM knitwear at 2,000 pcs.",
        ),
        "dog-overalls-jumpsuits": (
            "Wholesale Dog Overalls & 4-Legged Pet Jumpsuits (100 Pcs MOQ)",
            "Source wholesale dog overalls, denim bib overalls, and four-legged dog jumpsuits directly from our Kunshan, China garment factory—starting at 100 pcs per style (mixed sizes XS–5XL), 500 pcs private label, and 2,000 pcs custom OEM/ODM with fast sampling.",
        ),
    }
    en_h1, en_body = custom_en.get(
        slug,
        (
            en,
            d["desc"]
            if i != 2 or zh.startswith("宠物")
            else "Choose blank styles for your shop or studio. For printing or embroidery, ask us to review your artwork and preferred style.",
        ),
    )
    return dict(
        enabled=True,
        title=d["title"],
        titleZh=zh + "批发 | PETCIRCLE",
        h1=en_h1,
        h1Zh=zh,
        desc=d["desc"],
        descZh=body,
        body=en_body,
        bodyZh=body,
        faq=[
            [q, a, z, b],
            [
                "How do I choose sizes?",
                "Check the size guide for each style. Choose quantities by size, then add the selection to your quote list.",
                "如何选择尺码？",
                "请核对每款尺码表，分码填写数量后加入询价单。",
            ],
            [
                "Does a quote reserve products?",
                "No. Our team confirms available quantities, shipping and delivery timing separately.",
                "询价会预留货品吗？",
                "不会。供货数量、运输和交期另行确认。",
            ],
        ],
        guides=list(dict.fromkeys([guides[i], guides[1], guides[0]])),
        pins=[],
        hero=heroes[slug],
        rules={},
    )


def init(c, slugs):
    c.executescript("""
 create table if not exists topics(slug text primary key,config text,rev integer,updated text);
 create table if not exists topic_log(slug text,actor integer,stamp text,rev integer,detail text,primary key(slug,rev));
 create table if not exists topic_hits(slug text,kind text,token text,stamp text,primary key(slug,kind,token));
 create table if not exists topic_version(n integer);
 insert into topic_version select 0 where not exists(select 1 from topic_version);
 create table if not exists topic_html(path text primary key,body blob,version integer);
 """)
    for table in [
        "products",
        "variants",
        "product_content",
        "product_categories",
        "topics",
        "metadata",
        "categories",
        "catalog_metrics",
    ]:
        for action in ["insert", "update", "delete"]:
            c.execute(
                f"create trigger if not exists refresh_{table}_{action} after {action} on {table} begin update topic_version set n=n+1; end"
            )
    for slug in slugs:
        c.execute(
            "insert or ignore into topics values(?,?,1,?)", (slug, json.dumps(initial(slug)), app.now())
        )


def version(c):
    return c.execute("select n from topic_version").fetchone()[0]


def config(c, slug):
    r = c.execute("select * from topics where slug=?", (slug,)).fetchone()
    if not r:
        raise ValueError("专题不存在")
    return json.loads(r["config"]), r


def inventory(c):
    shipment = home_refresh.load_snapshot(app.STATE).get("byCode", {})

    def rank(p):
        v = shipment.get(p["code"])
        return -v if type(v) in (int, float) and math.isfinite(v) and v >= 0 else math.inf

    rows = list(
        c.execute(
            "select p.* from products p where published=1 and present=1 and "
            + catalog_policy.visibility_sql()
            + " order by position,code"
        )
    )
    return {p["code"]: p for p in sorted(rows, key=rank)}


def status(slug, p, cfg):
    k = p["code"]
    d = defs[slug]
    reason = d["baseline"].get(k, "")
    manual = cfg["rules"].get(k)
    if manual:
        return manual
    if "需看图" in reason:
        return "待确认"
    match = any(x in p["name_zh"] for x in d["keywords"])
    sources = [
        "光板",
        "圆领衫&卫衣&带帽衫",
        "情人节衣服",
        "婚纱礼服",
        "毛衣",
        "外套马甲",
        "四脚&背带裤",
        "圣诞衣服",
        "万圣节衣服",
    ]
    exact = sources[list(defs).index(slug)] in catalog_policy.parts(p["source_category"])
    if not reason and re.search(
        "帽子|头饰|配饰|浴巾|脸罩|围巾|围嘴|头纱|发夹|领结|项圈|玩具|门廊鹅", p["name_zh"]
    ):
        return "待确认" if exact or match else "未加入"
    if match and (reason or exact):
        return "自动加入"
    if exact:
        return "待确认"
    if reason or match:
        return "待确认"
    return "未加入"


def select(slug, inv, cfg):
    return list(
        dict.fromkeys(
            k
            for k in cfg["pins"] + list(inv)
            if k in inv and status(slug, inv[k], cfg) in ("人工加入", "自动加入")
        )
    )


def page(c, slug, n, user=None, preview=False, inv=None, cfg=None):
    if cfg is None:
        cfg, _ = config(c, slug)
    if not cfg["enabled"] and not preview:
        return
    if inv is None:
        inv = inventory(c)
    ids = select(slug, inv, cfg)
    # 人工推荐仍控制精选和海报；商品列表按全专题实际发货排序后分页。
    eligible = set(ids)
    ranked = [k for k in inv if k in eligible]
    part = ranked[(n - 1) * 24 : n * 24]
    if n < 1 or not part:
        return
    hero = list(dict.fromkeys(k for k in cfg["hero"] + ids if k in ids))[:3]
    featured = ids[:6] if n == 1 else []
    products = {k: app.product_public(inv[k], c, user) for k in dict.fromkeys(hero + featured + part)}
    return dict(
        slug=slug,
        number=n,
        total=len(ids),
        pages=math.ceil(len(ids) / 24),
        products=[products[k] for k in part],
        featured=[products[k] for k in featured],
        heroImages=[
            dict(image=products[k]["image"], nameEn=products[k]["nameEn"], nameZh=products[k]["nameZh"])
            for k in hero
        ],
        **{k: v for k, v in cfg.items() if k not in ("pins", "rules", "hero")},
    )


def hit(c, slug, kind, token):
    c.execute(
        "insert or ignore into topic_hits values(?,?,?,?)",
        (slug, kind, hashlib.sha256(token.encode()).hexdigest(), app.now()),
    )


def quote_hits(c, lines, num):
    inv = inventory(c)

    def attribution(l):
        return {k for k in [l.get("topic"), *l.get("topics", [])] if k in defs}

    for slug in set().union(*(attribution(l) for l in lines)):
        cfg, _ = config(c, slug)
        if not cfg["enabled"]:
            continue
        included = set(select(slug, inv, cfg))
        if any(
            slug in attribution(l)
            and c.execute("select code from variants where sku=?", (l["sku"],)).fetchone()[0] in included
            for l in lines
        ):
            hit(c, slug, "quote", num)


def manage(c, slug, actor, payload):
    c.execute("begin immediate" if payload is not None else "begin")
    cfg, row = config(c, slug)
    inv = inventory(c)
    if payload is not None:
        if payload.get("rev") != row["rev"]:
            raise ValueError("已有其他保存，请刷新后核对")
        new = payload["config"]
        if (
            not isinstance(new, dict)
            or not isinstance(new.get("rules"), dict)
            or not all(isinstance(new.get(k), list) for k in ("pins", "guides", "hero", "faq"))
            or new.keys() != cfg.keys()
            or type(new["enabled"]) != bool
        ):
            raise ValueError("配置不完整")

        def valid(x):
            return isinstance(x, str) and 0 < len(x.strip()) <= 1200

        if (
            not all(valid(new[k]) for k in cfg if isinstance(cfg[k], str))
            or not new["faq"]
            or not all(isinstance(x, list) and len(x) == 4 and all(map(valid, x)) for x in new["faq"])
        ):
            raise ValueError("请补全中英文标题、正文及问答")
        if not new["guides"] or not set(new["guides"]) <= set(guides):
            raise ValueError("请选择关联指南")
        for k, v in new["rules"].items():
            if v not in ("人工加入", "人工排除", "待确认") or (
                k not in inv and cfg["rules"].get(k) != v
            ):
                raise ValueError("款号或权限已变更")
        chosen = select(slug, inv, new)
        for key in ["hero", "pins"]:
            arr = new[key]
            if cfg[key] == arr:
                continue
            if (
                not isinstance(arr, list)
                or len(set(arr)) != len(arr)
                or (key == "hero" and len(arr) > 3)
                or not set(arr) <= set(chosen)
            ):
                raise ValueError("请核对海报或置顶款号，款号须在专题内且不能重复")
        if new["enabled"] and not chosen:
            raise ValueError("空专题不能启用")
        if payload.get("preview"):
            if not chosen:
                raise ValueError("专题暂无可预览款式")
            return page(c, slug, 1, None, True, inv, new)
        stamp = app.now()
        changes = {k: new[k] for k in cfg if cfg[k] != new[k]}
        if not changes:
            raise ValueError("没有需要保存的修改")
        prev = version(c)
        c.execute(
            "update topics set config=?,updated=?,rev=rev+1 where slug=?", (json.dumps(new), stamp, slug)
        )
        c.execute(
            "update topic_html set version=? where version=? and path not like ? and path not like '/guides/%' and path not in ('/sitemap.xml','/collection')",
            (version(c), prev, "/collection/" + slug + "%"),
        )
        c.execute(
            "insert into topic_log values(?,?,?,?,?)",
            (slug, actor, stamp, row["rev"] + 1, json.dumps(changes, ensure_ascii=False)),
        )
        cfg, row = config(c, slug)
    ids = select(slug, inv, cfg)
    return dict(
        config=cfg,
        rev=row["rev"],
        updated=row["updated"],
        total=len(ids),
        topics={r[0]: defs[r[0]]["name"] for r in c.execute("select slug from topics")},
        guides=guides,
        items=[
            dict(
                code=k,
                name=p["name_zh"],
                en=p["name_en"],
                category=p["category"],
                source=p["source_category"],
                image="/api/products/" + k + "/image",
                status=status(slug, p, cfg),
                reason=defs[slug]["baseline"].get(k, ""),
            )
            for k, p in inv.items()
        ],
        log=[
            dict(r) for r in c.execute("select * from topic_log where slug=? order by rev desc", (slug,))
        ],
        stats=dict(
            c.execute("select kind,count(*) from topic_hits where slug=? group by kind", (slug,))
        ),
    )


def api(h, c, path, q, payload, user):
    slug = q.get("slug", [""])[0]
    if path == "/api/topic-index" and payload is None:
        c.execute("begin")
        inv = inventory(c)
        index = {}
        for key, raw in c.execute("select slug,config from topics"):
            cfg = json.loads(raw)
            if cfg["enabled"] and select(key, inv, cfg):
                index[key] = {k: cfg[k] for k in ("h1", "h1Zh", "guides")}
        return h.reply(index)
    if path == "/api/admin/topics":
        actor = h.user(c, True, True)
        return h.reply(manage(c, slug, actor["id"], payload))
    if path == "/api/topics" and payload is None:
        if slug not in defs:
            return h.reply({}, 404)
        c.execute("begin")
        result = page(c, slug, app.integer(int(q.get("page", ["1"])[0]), 1, 999), user)
        return h.reply(result or {}, 200 if result else 404)
    if path == "/api/topic-event" and payload:
        cfg, _ = config(c, slug)
        if (
            cfg["enabled"]
            and payload["kind"] in ("view", "whatsapp")
            and re.fullmatch("[a-zA-Z0-9-]{12,80}", payload["token"])
        ):
            hit(c, slug, payload["kind"], payload["token"])
            return h.reply({"ok": True})
    return h.reply({}, 404)

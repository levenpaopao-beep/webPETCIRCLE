"""近30天实际发货排名。和全量同步共用唤醒时间，各自提交、重试。"""
import fcntl
import hashlib
import json
import math
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
KEY = "weekly_rank30"
WAREHOUSES = {"3": "宠物圈仓", "4": "零售仓"}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def integer(n):
    check(type(n) in (int, float) and math.isfinite(n) and int(n) == n, "两仓件数缺失或非整数")
    return int(n)


def aggregate(data, end, sku_owner):
    days = {(end - timedelta(days=i)).isoformat() for i in range(30)}
    daily = data["daily_totals"]
    check(data["schema"] == 1 and data["complete"] is True and data["warehouses"] == WAREHOUSES
          and data["start"] == min(days) and data["end"] == max(days) and set(daily) == days
          and integer(data["source_count"]) == integer(data["checked_count"]) > 0, "两仓出库尚未完整核对")
    counts = data["warehouse_rows"]
    check(set(counts) <= WAREHOUSES.keys() and all(integer(n) >= 0 for n in counts.values())
          and 0 < sum(counts.values()) <= data["source_count"], "仓库明细数异常")
    expected = [0, 0]
    for d in daily.values():
        a, b = integer(d["3"]), integer(d["4"])
        check(a + b == integer(d["total"]), "每日分仓合计不符")
        expected[0] += a
        expected[1] += b
    check(all(not n or counts.get(k) for k, n in zip(WAREHOUSES, expected)), "缺少出库仓记录")
    bad = defaultdict(set)
    for code, day in data["unresolved_goods"].items():
        check(code and day in days, "待核对记录日期异常")
        bad[code].add("归属待核")
    proof = set()
    for code, sku, day in data["last_out"]:
        check(code and sku and day in days, "出库身份或日期异常")
        proof.add((code, sku))
    seen, owners, by_code = set(), {}, Counter()
    actual = [0, 0]
    for row in data["sku_sales"]:
        check(len(row) == 8, "缺少两仓SKU数量")
        code, sku = row[:2]
        check(isinstance(code, str) and code.strip() == code and code
              and isinstance(sku, str) and sku.strip() == sku and sku, "出库身份缺失")
        month, a, b = map(integer, (row[3], row[6], row[7]))
        key = (code, sku, month, a, b)
        if key in seen:
            continue
        seen.add(key)
        if sku in owners:
            for k in (owners[sku], code):
                bad[k].add("SKU重复冲突")
        owners[sku] = code
        if sku_owner.get(sku, code) != code:
            for k in (code, sku_owner[sku]):
                bad[k].add("SKU与官网归属不符")
        if (code, sku) not in proof or month != a+b:
            bad[code].add("SKU出库依据不符")
        if min(month,a,b) < 0:
            bad[code].add("30天负出库")
        actual[0] += a
        actual[1] += b
        by_code[code] += a+b
    check(actual == expected and proof <= {(r[0],r[1]) for r in seen}, "SKU与两仓整期合计不符")
    valid = {k:n for k,n in by_code.items() if k not in bad}
    check(valid, "没有可核实的排名")
    return valid, {k:sorted(v) for k,v in bad.items()}, actual


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(source, now, owners):
    publication = source/"基础数据库/daily_data_publish_state.json"
    raw_state = publication.read_bytes()
    state, version = json.loads(raw_state), digest(raw_state)
    check(state.get("date")==now.date().isoformat() and state.get("status")=="completed"
          and state.get("all_current") is True and state.get("version_published") is True
          and state.get("downstream_ready") is True and state.get("version_id")
          and state["version_id"]==state.get("downstream_version_id")
          and not state.get("missing_sources") and not state.get("error"), "工作台发布尚未就绪")
    check(not state.get("allow_fallback"), "发布使用了旧资料")
    end = now.date() - timedelta(days=1)
    db = source/"基础数据库"
    path = db/"内销出库核对"/(end.isoformat()+".json")
    check(not path.is_symlink() and db.resolve() in path.resolve().parents, "出库路径异常")
    raw = path.read_bytes()
    checked = datetime.fromisoformat(state["checked_at"]).replace(tzinfo=TZ)
    published = datetime.fromisoformat(state["published_at"]).replace(tzinfo=TZ)
    created = datetime.fromtimestamp(path.stat().st_mtime,TZ)
    check(created.date() == checked.date() == published.date() == now.date()
          and created <= checked <= published <= now, "出库未在本次发布核对前就绪")
    if state.get("website_bundle"):
        # 仅核对该版本引用的当期出库摘要，不读取报价、库存或其他五段。
        bundle_id = state["website_bundle"]
        check(len(bundle_id)==64 and all(ch in "0123456789abcdef" for ch in bundle_id), "发布摘要无效")
        receipt = (db/"官网批次"/bundle_id).read_bytes()
        check(digest(receipt) == bundle_id, "发布清单摘要不符")
        bundle = json.loads(receipt)
        check(bundle["version"] == state["version_id"] and bundle["date"] == state["date"]
              and bundle["sales"][end.isoformat()]["sha"] == digest(raw), "当期出库与发布版本不符")
    values, excluded, totals = aggregate(json.loads(raw), end, owners)
    snapshot = dict(sourceDate=state["date"], cutoff=str(end), version=state["version_id"],
                    sourceHash=digest(raw), metric="近30天实际发货量", byCode=values,
                    unconfirmedStyles=len(excluded), warehouses=totals)
    return snapshot, excluded, publication, version, path


def update(source, state, now=None):
    from server.weekly_sync import sync_week
    now = now or datetime.now(TZ)
    week = sync_week(now)
    source, state = Path(source).resolve(), Path(state).resolve()
    with (state/"ranking.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(sqlite3.connect((state/"website.sqlite").as_uri()+"?mode=rw", uri=True, timeout=3)) as c:
            old = c.execute("select value from metadata where key=?", (KEY,)).fetchone()
            if old and json.loads(old[0])["week"] >= week:
                return {"skipped":"本轮排名已完成"}
            owners = dict(c.execute("select sku,code from variants"))
            snap, bad, pub, version, path = load(source, now, owners)
            snap["week"] = week
            encoded = json.dumps(snap,ensure_ascii=False,separators=(",",":"))
            with pub.with_suffix(".request.lock").open("rb") as gate, c:
                fcntl.flock(gate, fcntl.LOCK_SH | fcntl.LOCK_NB)
                c.execute("begin immediate")
                check(digest(pub.read_bytes()) == version and digest(path.read_bytes()) == snap["sourceHash"],
                      "发布已换批，等待重试")
                check(owners == dict(c.execute("select sku,code from variants")), "商品归属已变化")
                c.execute("insert or replace into metadata(key,value) values(?,?)", (KEY,encoded))
            return {"cutoff":snap["cutoff"],"styles":len(snap["byCode"]),"excluded":len(bad)}


def scheduled(source, state, full):
    # 排名先独立提交。任一分支失败均不替另一分支写完成标记。
    try:
        result = update(Path(source).resolve(), state)
    except Exception as exc:
        result = {"failed":type(exc).__name__, "reason":str(exc) if isinstance(exc,ValueError) else "等待重试"}
    print(json.dumps({"ranking":result},ensure_ascii=False),flush=True)
    report = full()
    if "failed" in result:
        raise RuntimeError("本轮热销排名尚未更新，等待重试")
    return report

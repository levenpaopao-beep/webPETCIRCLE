"""One-time audited helper to reconcile swapped ERP product/SKU pairs (e.g. 10100057-1 <-> 10100057-3)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def swap_product_pair(
    app,
    state_dir: Path | str,
    code_a: str,
    code_b: str,
    *,
    expected_name_a: str | None = None,
    expected_name_b: str | None = None,
    target_name_a: str | None = None,
    target_name_b: str | None = None,
    dry_run: bool = True,
) -> dict:
    """Atomically swap DB product names/variants and paired main images between two swapped product codes."""
    state = Path(state_dir)
    app.STATE = state
    app.DB = state / "website.sqlite"
    images_dir = state / "images"

    with app.connect() as c:
        row_a = c.execute("SELECT * FROM products WHERE code=?", (code_a,)).fetchone()
        row_b = c.execute("SELECT * FROM products WHERE code=?", (code_b,)).fetchone()
        if not row_a or not row_b:
            raise ValueError(f"Missing product row: {code_a}={bool(row_a)}, {code_b}={bool(row_b)}")

        if expected_name_a is not None and row_a["name_zh"] != expected_name_a:
            raise ValueError(f"{code_a} name_zh mismatch: expected {expected_name_a!r}, got {row_a['name_zh']!r}")
        if expected_name_b is not None and row_b["name_zh"] != expected_name_b:
            raise ValueError(f"{code_b} name_zh mismatch: expected {expected_name_b!r}, got {row_b['name_zh']!r}")

        custom_rows = c.execute(
            "SELECT code FROM product_content WHERE code IN (?,?)", (code_a, code_b)
        ).fetchall()
        if custom_rows:
            raise ValueError(f"Refusing automatic swap with custom product_content: {[r['code'] for r in custom_rows]}")

        cand_rows = c.execute(
            "SELECT code FROM product_image_candidates WHERE code IN (?,?)", (code_a, code_b)
        ).fetchall()
        if cand_rows:
            raise ValueError(f"Refusing automatic swap with candidate images: {[r['code'] for r in cand_rows]}")

        vars_a = [dict(r) for r in c.execute("SELECT * FROM variants WHERE code=? ORDER BY sku", (code_a,))]
        vars_b = [dict(r) for r in c.execute("SELECT * FROM variants WHERE code=? ORDER BY sku", (code_b,))]

        # Verify swapped variant ownership before swapping
        a_belongs_to_b = [v["sku"] for v in vars_a if v["sku"].startswith(code_b + "-")]
        b_belongs_to_a = [v["sku"] for v in vars_b if v["sku"].startswith(code_a + "-")]
        if not vars_a or not vars_b or len(a_belongs_to_b) != len(vars_a) or len(b_belongs_to_a) != len(vars_b):
            raise ValueError(
                f"Variants do not match swapped expectation: {code_a} has {[v['sku'] for v in vars_a]}, "
                f"{code_b} has {[v['sku'] for v in vars_b]}"
            )

        photo_a = images_dir / str(row_a["photo"] or "")
        photo_b = images_dir / str(row_b["photo"] or "")
        swap_images = bool(row_a["photo"] and row_b["photo"] and row_a["photo"] != row_b["photo"] and photo_a.is_file() and photo_b.is_file())

        new_name_a = target_name_a if target_name_a is not None else row_b["name_zh"]
        new_name_b = target_name_b if target_name_b is not None else row_a["name_zh"]

        plan = {
            "dry_run": dry_run,
            "before": {
                code_a: {"name_zh": row_a["name_zh"], "photo": row_a["photo"], "skus": [v["sku"] for v in vars_a]},
                code_b: {"name_zh": row_b["name_zh"], "photo": row_b["photo"], "skus": [v["sku"] for v in vars_b]},
            },
            "after": {
                code_a: {"name_zh": new_name_a, "photo": row_a["photo"], "skus": [v["sku"] for v in vars_b]},
                code_b: {"name_zh": new_name_b, "photo": row_b["photo"], "skus": [v["sku"] for v in vars_a]},
            },
            "swap_images": swap_images,
        }
        if dry_run:
            return plan

        backup_dir = state / "weekly-sync-backups"
        backup_dir.mkdir(mode=0o700, exist_ok=True)
        stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S-%f")
        with sqlite3.connect(app.DB) as src, sqlite3.connect(backup_dir / f"pre-swap-{stamp}.sqlite") as dst:
            src.backup(dst)
        if swap_images:
            shutil.copy2(photo_a, backup_dir / f"pre-swap-{stamp}-{photo_a.name}")
            shutil.copy2(photo_b, backup_dir / f"pre-swap-{stamp}-{photo_b.name}")

        skus_for_a = [v["sku"] for v in vars_b]
        skus_for_b = [v["sku"] for v in vars_a]
        c.execute("BEGIN IMMEDIATE")
        c.execute("UPDATE products SET name_zh=? WHERE code=?", (new_name_a, code_a))
        c.execute("UPDATE products SET name_zh=? WHERE code=?", (new_name_b, code_b))
        c.executemany("UPDATE variants SET code=? WHERE code=? AND sku=?", [(code_a, code_b, s) for s in skus_for_a])
        c.executemany("UPDATE variants SET code=? WHERE code=? AND sku=?", [(code_b, code_a, s) for s in skus_for_b])
        c.commit()

        if swap_images:
            tmp_swap = photo_a.with_suffix(".swap_tmp")
            shutil.copy2(photo_a, tmp_swap)
            os.replace(photo_b, photo_a)
            os.replace(tmp_swap, photo_b)

        plan["photo_sha256"] = (
            {
                row_a["photo"]: hashlib.sha256(photo_a.read_bytes()).hexdigest(),
                row_b["photo"]: hashlib.sha256(photo_b.read_bytes()).hexdigest(),
            }
            if swap_images
            else {}
        )
        return plan


def main() -> None:
    from server import app

    parser = argparse.ArgumentParser()
    parser.add_argument("--state", required=True)
    parser.add_argument("--code-a", required=True)
    parser.add_argument("--code-b", required=True)
    parser.add_argument("--expected-name-a")
    parser.add_argument("--expected-name-b")
    parser.add_argument("--target-name-a")
    parser.add_argument("--target-name-b")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    res = swap_product_pair(
        app,
        args.state,
        args.code_a,
        args.code_b,
        expected_name_a=args.expected_name_a,
        expected_name_b=args.expected_name_b,
        target_name_a=args.target_name_a,
        target_name_b=args.target_name_b,
        dry_run=not args.apply,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

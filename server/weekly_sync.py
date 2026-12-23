"""官网每周同步：只读ERP发布资料；一次事务更新商品、下架和排名。"""
import argparse,hashlib,json,math,os,re,sqlite3,sys,fcntl
from collections import defaultdict
from datetime import datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

def numeric(value):
    if value is None or isinstance(value,bool) or not str(value).strip():return None
    try:
        result=float(str(value).replace(',',''));return result if math.isfinite(result) else None
    except (TypeError,ValueError):return None

def is_sku_deleted(value):
    return value is not None and str(value).strip().lower() in {'1','1.0','true','是','y','yes'}

def is_sku_active(value):
    return True if value is None else str(value).strip().lower() in {'','0','0.0','false','否','n','no'}

def index_rows(rows,key):
    out={};conflicts=set()
    for row in rows:
        k=str(key(row) or '').strip()
        if not k:continue
        if k not in out:out[k]=row;continue
        a=str(out[k].get('修改时间') or '').strip();b=str(row.get('修改时间') or '').strip()
        if a and b and b>a:out[k]=row;conflicts.discard(k)
        elif a and b and b<a:continue
        elif row!=out[k]:conflicts.add(k)
    return out,conflicts

def aggregate_physical_stock(physical):
    """按(仓库, SKU)去重后跨仓求和；任意仓缺失、负值或同仓冲突均标记为待核对。"""
    grouped=defaultdict(list)
    for row in physical:
        sku=str(row.get('商家编码（新）') or row.get('商家编码') or '').strip()
        if not sku:continue
        wh=str(row.get('仓库编号') or row.get('仓库名称') or row.get('仓库') or '').strip()
        grouped[(wh,sku)].append(row)
    stock={};conflicts=set();seen_skus=set()
    for (_wh,sku),wh_rows in grouped.items():
        seen_skus.add(sku)
        indexed,wh_conflicts=index_rows(wh_rows,lambda _r:sku)
        if wh_conflicts or sku not in indexed:conflicts.add(sku);continue
        qty=numeric(indexed[sku].get('实际库存'))
        if qty is None or qty<0:conflicts.add(sku);continue
        stock[sku]=stock.get(sku,0.0)+qty
    return {sku:{'实际库存':0 if sku in conflicts else stock[sku]} for sku in seen_skus},conflicts

def should_delist(rows,expected_skus,stock,conflicts):
    """全码实际库存和两种在途均为精确0，缺失、负值、冲突均不判零。"""
    by_sku={}
    for r in rows:
        sku=str(r['sku'])
        if sku in by_sku and (numeric(by_sku[sku].get('producing'))!=numeric(r.get('producing')) or numeric(by_sku[sku].get('purchasing'))!=numeric(r.get('purchasing'))):
            return False
        by_sku[sku]=r
    if not expected_skus or not expected_skus.issubset(by_sku):return False
    for sku in expected_skus:
        if sku in conflicts or sku not in stock:return False
        quantities=[numeric(stock[sku].get('实际库存')),numeric(by_sku[sku].get('producing')),numeric(by_sku[sku].get('purchasing'))]
        if any(q is None or q!=0 for q in quantities):return False
    return True

def read_sheet(path):
    from openpyxl import load_workbook
    book=load_workbook(path,read_only=True,data_only=True)
    try:
        sheet=book.worksheets[0];sheet.reset_dimensions();it=sheet.iter_rows(values_only=True);headers=next(it,())
        return [dict(zip(headers,row)) for row in it]
    finally:book.close()

def sync_week(now):
    # 周日04:00开启一轮；跨周一仍属于同一轮，兼容原有周一日期完成标记。
    sunday=now.date()-timedelta(days=(now.weekday()+1)%7)
    if now.weekday()==6 and now.hour<4:sunday-=timedelta(days=7)
    return (sunday-timedelta(days=6)).isoformat()

def resolve_source(source=None):
    if source:return Path(source)
    env=os.environ.get('PETCIRCLE_WORKBENCH') or os.environ.get('PETCIRCLE_SOURCE')
    if env:return Path(env)
    for candidate in (Path('/Users/levenwong/Documents/全托日常运营工作台/dailywork'),Path(__file__).resolve().parents[2]/'工作台'):
        if candidate.exists():return candidate
    return Path('/Users/levenwong/Documents/全托日常运营工作台/dailywork')

def _bundle_file(source,raw_path,expected_sha=None):
    p=Path(raw_path)
    if not p.is_absolute():p=(source/p)
    p=p.resolve()
    if source.resolve() not in p.parents or p.is_symlink() or not p.is_file():
        raise ValueError('工作台发布快照路径异常，等待重试')
    if expected_sha and hashlib.sha256(p.read_bytes()).hexdigest()!=expected_sha:
        raise ValueError('工作台发布快照校验失败，等待重试')
    return p

def published_inputs(source,now):
    publication=source/'基础数据库/daily_data_publish_state.json'
    manifest_path=source/'基础数据库/data_source_manifest.json'
    state=json.loads(publication.read_text());manifest=json.loads(manifest_path.read_text())
    if not (state.get('date')==now.date().isoformat() and state.get('status')=='completed' and state.get('all_current') is True and state.get('version_published') is True and state.get('downstream_ready') is True and state.get('version_id') and state.get('version_id')==state.get('downstream_version_id') and not state.get('missing_sources') and not state.get('error')):
        raise ValueError('工作台本批资料尚未完整发布，等待重试')
    selected=state.get('selected_sources',{}).get('erp_internal_sales',{})
    item=manifest.get('categories',{}).get('erp_internal_sales',{})
    if not selected.get('batch_id') or any(selected.get(k)!=item.get(k) for k in ('batch_id','path','sha256_list')):
        raise ValueError('工作台销量发布批次不一致，等待重试')
    sales=Path(item.get('path','')).resolve()
    if source.resolve() not in sales.parents or not sales.is_file() or item.get('sha256_list')!=[hashlib.sha256(sales.read_bytes()).hexdigest()]:
        raise ValueError('工作台销量发布文件待核对，等待重试')
    hashes={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (publication,manifest_path,sales)}
    bundle_paths={}
    wb=state.get('website_bundle')
    if isinstance(wb,str) and len(wb)==64 and all(ch in '0123456789abcdef' for ch in wb):
        receipt_path=source/'基础数据库/官网批次'/wb
        receipt_bytes=receipt_path.read_bytes()
        if hashlib.sha256(receipt_bytes).hexdigest()!=wb:raise ValueError('工作台官网快照摘要不符，等待重试')
        bundle=json.loads(receipt_bytes)
        if bundle.get('version')!=state.get('version_id') or bundle.get('date')!=state.get('date'):
            raise ValueError('工作台官网快照版本不符，等待重试')
        hashes[receipt_path]=wb
        for key in ('snapshot','quotation','master','physical','settings'):
            entry=bundle.get(key)
            if isinstance(entry,dict) and entry.get('path'):
                bundle_paths[key]=_bundle_file(source,entry['path'],entry.get('sha') or entry.get('sha256'))
            elif isinstance(entry,str) and entry:
                bundle_paths[key]=_bundle_file(source,entry)
    elif isinstance(wb,str) and wb.strip():
        wb_dir=Path(wb) if Path(wb).is_absolute() else (source/wb)
        wb_dir=wb_dir.resolve()
        if source.resolve() in wb_dir.parents and wb_dir.is_dir():
            for key,rel in (('snapshot','erp_quotation_snapshot.json'),('master','erp产品基础信息表_接口同步_最新.xlsx'),('physical','erp排单成衣库存_接口同步_最新.xlsx'),('settings','settings.json')):
                if (wb_dir/rel).is_file():bundle_paths[key]=wb_dir/rel
    return hashes,bundle_paths

def load_inputs(source,now=None):
    from server.catalog_metrics import read_workbench
    from server.home_recommendations import read_workbench as outbound
    now=now or datetime.now(ZoneInfo('Asia/Shanghai'));source=Path(source)
    def read(path):return json.loads(path.read_text())
    hashes={}
    published_hashes,bundle_paths=published_inputs(source,now)
    snap_path=bundle_paths.get('snapshot') or bundle_paths.get('quotation') or (source/'基础数据库/客户报价/erp_quotation_snapshot.json');snapshot=read(snap_path)
    if snapshot.get('status')!='success' or snapshot.get('completeness')!='complete' or snapshot.get('incomplete_count')!=0 or not snapshot.get('rows'):raise ValueError('ERP资料尚未完整，保留上次官网资料')
    stamp=datetime.fromisoformat(snapshot['synced_at']).replace(tzinfo=ZoneInfo('Asia/Shanghai'))
    if stamp.date()!=now.date():raise ValueError('本日ERP资料尚未发布，等待重试')
    if snapshot.get('unresolved_skus') or snapshot.get('unresolved_product_skus'):raise ValueError('ERP资料存在冲突，等待核对')
    paths={'master':bundle_paths.get('master') or (source/'erp数据源/erp产品基础信息表_接口同步_最新.xlsx'),'physical':bundle_paths.get('physical') or (source/'erp数据源/erp排单成衣库存_接口同步_最新.xlsx')}
    # 先后导出的表可跨午夜，但必须属于同次凌晨发布批次（前后两小时内）。
    for p in paths.values():
        if abs(p.stat().st_mtime-stamp.timestamp())>7200:raise ValueError('ERP库存或档案批次不一致，等待完整导入')
    hashes={**published_hashes,**{p:hashlib.sha256(p.read_bytes()).hexdigest() for p in [snap_path,*paths.values()]}}
    master=read_sheet(paths['master']);physical=read_sheet(paths['physical'])
    master_index,master_conflicts=index_rows(master,lambda r:r.get('商家编码（新）') or r.get('商家编码'))
    integrity=snapshot.get('integrity',{}).get('product',{})
    if master_conflicts or len(master_index)!=integrity.get('unique_key_count') or integrity.get('unresolved_conflict_count')!=0:raise ValueError('完整货品档案待核对，不执行同步或删除判断')
    if not physical or '实际库存' not in physical[0]:raise ValueError('缺少实际库存资料')
    stock,conflicts=aggregate_physical_stock(physical)
    homes=outbound(source);metrics=read_workbench(source)
    if homes.get('sourceDate')!=now.date().isoformat():raise ValueError('当日出库排名资料尚未发布，等待重试')
    settings=read(bundle_paths.get('settings') or (source/'基础数据库/客户报价/settings.json'))
    if any(hashlib.sha256(p.read_bytes()).hexdigest()!=digest for p,digest in hashes.items()):raise ValueError('源资料导入中，等待重试')
    return snapshot,list(master_index.values()),stock,conflicts,homes,metrics,settings,hashlib.sha256(snap_path.read_bytes()).hexdigest()

def apply(app,c,inputs):
    from server.catalog_metrics import apply as apply_metrics
    snapshot,master,stock,conflicts,homes,metrics,settings,digest=inputs
    products=defaultdict(list);archive=defaultdict(list)
    for r in snapshot['rows']:
        if r.get('code') and r.get('sku'):products[str(r['code'])].append(r)
    for r in master:
        if r.get('货品编码'):archive[str(r['货品编码'])].append(r)
    report={'sourceTime':snapshot['synced_at'],'sourceHash':digest,'priceChanges':[],'delisted':[],'newDrafts':[],'uncertainSupply':[],'unmappedCategories':[]}
    unmapped_categories=set()
    existing={r['code']:r for r in c.execute('SELECT * FROM products')}
    for code,p in existing.items():
        master_rows=archive.get(code,[])
        deleted=not master_rows or all(is_sku_deleted(r.get('SKU已删除')) for r in master_rows)
        if deleted:
            c.execute('UPDATE products SET present=0,published=0 WHERE code=?',(code,))
            if p['published']:report['delisted'].append({'code':code,'reason':'ERP已删除'})
            continue
        source_categories=sorted({str(r.get('货品分类名称') or '').strip() for r in master_rows if is_sku_active(r.get('SKU已删除')) and str(r.get('货品分类名称') or '').strip()})
        source_category='/'.join(source_categories)
        if not source_category:source_category=p['source_category']
        permitted=app.is_finished_category(source_category)
        c.execute('UPDATE products SET source_category=?,present=?,published=CASE WHEN ? AND present=1 THEN published ELSE 0 END WHERE code=?',(source_category,int(permitted),int(permitted),code))
        if permitted:
            unmapped_categories.update(app.categories_sync(c,code,source_category,only_if_empty=True))
    for code,rows in products.items():
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',code):continue
        active=[r for r in archive.get(code,[]) if is_sku_active(r.get('SKU已删除'))]
        if not active:continue
        allowed_skus={str(r.get('商家编码（新）') or r.get('商家编码') or '') for r in active}
        rows=[r for r in rows if r['sku'] in allowed_skus and r['sku'] not in app.BLOCKED]
        if not rows:continue
        first=rows[0]
        new_categories=sorted(
            {str(r.get('货品分类名称') or '').strip() for r in active if str(r.get('货品分类名称') or '').strip()}
            |{str(r.get('category') or '').strip() for r in rows if str(r.get('category') or '').strip()}
        )
        new_source_category='/'.join(new_categories) or str(first.get('category') or '').strip()
        if not app.is_finished_category(new_source_category):continue
        name_zh=str(first.get('name_cn') or code)
        name_en=str(first.get('name_en') or '')
        url=str(first.get('image_url') or '')
        if url.startswith('//'):url='https:'+url
        if code not in existing:
            c.execute('INSERT INTO products(code,name_zh,name_en,source_category,category,image_url) VALUES(?,?,?,?,?,?)',(code,name_zh,name_en,new_source_category,'',url))
            unmapped_categories.update(app.categories_sync(c,code,new_source_category,only_if_empty=True))
            report['newDrafts'].append(code)
        else:
            c.execute('UPDATE products SET name_zh=?,name_en=?,image_url=? WHERE code=?',(name_zh,name_en,url,code))
        # 保留图片选择、目录位置、上架选择及已确认商品文案；分类随 ERP 映射自动同步。
        conflicts_detail=[]
        for r in rows:
            sku=str(r['sku']);old=c.execute('SELECT * FROM variants WHERE sku=?',(sku,)).fetchone()
            if old and old['code']!=code:
                conflicts_detail.append(f"{sku}（原归属 {old['code']} → 新归属 {code}）")
        if conflicts_detail:
            preview='；'.join(conflicts_detail[:10])
            suffix=f" 等共 {len(conflicts_detail)} 个规格" if len(conflicts_detail)>10 else ""
            raise ValueError(f"规格归属发生变化，等待人工核对：{preview}{suffix}")
        for r in rows:
            sku=str(r['sku']);old=c.execute('SELECT * FROM variants WHERE sku=?',(sku,)).fetchone()
            price=numeric(r.get('price'))
            if price is None and old:price=old['price']
            if old and old['price']!=price:report['priceChanges'].append({'code':code,'sku':sku,'before':old['price'],'after':price})
            parts=[x.strip() for x in re.split(r'[/|]',str(r.get('spec') or '')) if x.strip()];suffix=sku[len(code)+1:].upper() if sku.startswith(code+'-') else '';last=parts[-1].upper() if parts else ''
            size=str(r.get('size') or '').upper() or (suffix if suffix in app.SIZES else last if last in app.SIZES else '均码');color=str(r.get('color') or '') or '/'.join(parts[:-1] if last==size else parts)
            values=(sku,code,color,size,price,numeric(r.get('available')),numeric(r.get('unit_weight_g')),numeric(r.get('carton_qty')),str(r.get('carton_size') or ''))
            c.execute('INSERT INTO variants VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(sku) DO UPDATE SET color=excluded.color,size=excluded.size,price=excluded.price,available=excluded.available,weight=excluded.weight,carton_qty=excluded.carton_qty,carton_size=excluded.carton_size',values)
        # 档案明确删除的尺码不再供新询价选用；不删除历史报价快照。
        for v in c.execute('SELECT sku FROM variants WHERE code=?',(code,)).fetchall():
            if v['sku'] not in allowed_skus:c.execute('DELETE FROM variants WHERE sku=?',(v['sku'],))
        if code in existing and existing[code]['published']:
            if should_delist(rows,allowed_skus,stock,conflicts):
                c.execute('UPDATE products SET published=0 WHERE code=?',(code,));report['delisted'].append({'code':code,'reason':'全码实际库存及生产、采购在途均为0'})
            elif not allowed_skus.issubset({r['sku'] for r in rows}) or any(sku not in stock or sku in conflicts or numeric(stock[sku].get('实际库存')) is None for sku in allowed_skus):report['uncertainSupply'].append(code)
    report['unmappedCategories']=sorted(unmapped_categories)
    apply_metrics(c,metrics)
    for key,value in {'source_time':snapshot['synced_at'],'imported_at':app.now(),'settings':json.dumps({'cn':settings['cn'],'fob':settings['fob']},ensure_ascii=False),'weekly_home_outbound':json.dumps(homes,ensure_ascii=False),'weekly_sync_report':json.dumps(report,ensure_ascii=False)}.items():
        c.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(key,value))
    return report

def run(source,state,weekly=False,dry_run=False):
    from server import app
    state=Path(state);app.STATE=state;app.DB=state/'website.sqlite';source=Path(source)
    with (state/'weekly-sync.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        now=datetime.now(ZoneInfo('Asia/Shanghai'))
        week=sync_week(now)
        with app.connect() as c:
            done=c.execute("SELECT value FROM metadata WHERE key='weekly_sync_week'").fetchone()
            if weekly and done and done[0]==week:return {'skipped':'本周已完成'}
        inputs=load_inputs(source,now)
        backup=state/'weekly-sync-backups';backup.mkdir(mode=0o700,exist_ok=True)
        name=now.strftime('%Y%m%d-%H%M%S-%f')
        if not dry_run:
            with sqlite3.connect(app.DB) as src,sqlite3.connect(backup/(name+'.sqlite')) as dst:src.backup(dst)
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE');report=apply(app,c,inputs)
            if dry_run:c.rollback()
            elif weekly:c.execute("INSERT OR REPLACE INTO metadata VALUES('weekly_sync_week',?)",(week,))
        if not dry_run:(backup/(name+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2))
        return report

def dispatch(source,state):
    import pwd
    state=Path(state);request=state/'weekly-sync-request.json';receipt=state/'weekly-sync-result.json'
    try:req=json.loads(request.read_text())
    except (OSError,ValueError):req={}
    try:old=json.loads(receipt.read_text())
    except (OSError,ValueError):old={}
    pending=bool(req.get('id') and req.get('id')!=old.get('id'))
    result={'id':req.get('id') if pending else None}
    try:result['result']=run(source,state,weekly=not pending)
    except Exception as exc:
        result['error']=str(exc)
        if not pending:raise
    if pending:
        temp=receipt.with_suffix('.tmp');temp.write_text(json.dumps(result,ensure_ascii=False));owner=pwd.getpwnam('petcircle-site');os.chown(temp,owner.pw_uid,owner.pw_gid);os.chmod(temp,0o600);os.replace(temp,receipt)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',default=None);p.add_argument('--state',required=True);p.add_argument('--dispatch',action='store_true');p.add_argument('--weekly',action='store_true');p.add_argument('--dry-run',action='store_true');a=p.parse_args()
    source=resolve_source(a.source)
    def full():
        return dispatch(source,a.state) if a.dispatch else run(source,a.state,a.weekly,a.dry_run)
    if (a.dispatch or a.weekly) and not a.dry_run:
        from server.ranking import scheduled
        report=scheduled(source,a.state,full)
    else:
        report=full()
    print(json.dumps(report,ensure_ascii=False))

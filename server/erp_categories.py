"""官网后台只读使用工作台 ERP 分类；不改官网人工分类与上架资料。"""
import json
import threading
from collections import defaultdict
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

LOCK = threading.Lock()
CATALOG = 'erp货品分类_接口同步_最新.json'
PRODUCTS = 'erp产品基础信息表_接口同步_最新.xlsx'


def schema(c):
    c.execute('CREATE TABLE IF NOT EXISTS site_erp_categories(id TEXT PRIMARY KEY,parent_id TEXT NOT NULL,name TEXT NOT NULL,level INTEGER NOT NULL,sort_code INTEGER NOT NULL,path TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS site_erp_products(code TEXT PRIMARY KEY,category_id TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS site_erp_metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)')


def signature(paths):
    return json.dumps([(str(p),p.stat().st_mtime_ns,p.stat().st_size) for p in paths])


def refresh(c, source):
    schema(c)
    paths = [Path(source)/'erp数据源'/name for name in [CATALOG,PRODUCTS]]
    with LOCK:
        try:
            stamp = signature(paths)
            saved = c.execute("SELECT value FROM site_erp_metadata WHERE key='signature'").fetchone()
            if saved and saved[0] == stamp:return True
            data = json.loads(paths[0].read_text())
            rows = data.get('categories')
            if data.get('complete') is not True or not rows or len(rows)!=data.get('category_count'):
                return False
            by_id = {r['id']:r for r in rows}
            if len(by_id)!=len(rows) or any(not isinstance(i,str) or not i.isdigit() for i in by_id):return False
            normalized=[]
            for r in rows:
                chain=[];node=r;seen=set()
                while True:
                    if node['id'] in seen:raise ValueError('分类关系循环')
                    seen.add(node['id']);chain.insert(0,node)
                    if node['parent_id'] in ['0','-1']:break
                    node=by_id[node['parent_id']]
                if any(x['category_level']!=i+1 for i,x in enumerate(chain)):return False
                normalized.append((r['id'],r['parent_id'],r['category_name'],r['category_level'],r['sort_code'],' / '.join(x['category_name'] for x in chain)))
            grouped=defaultdict(set)
            from server.weekly_sync import is_sku_active
            workbook=load_workbook(paths[1],read_only=True,data_only=True)
            try:
                iterator=workbook.active.iter_rows(values_only=True);headers=next(iterator)
                if 'ERP分类编号' not in headers:return False
                for values in iterator:
                    row=dict(zip(headers,values))
                    if not is_sku_active(row.get('SKU已删除')):continue
                    code=str(row.get('货品编码') or '').strip()
                    ident=str(row.get('ERP分类编号') or '').strip()
                    if code:grouped[code].add(ident)
            finally:workbook.close()
            if not grouped or signature(paths)!=stamp:return False
            associations=[(code,next(iter(ids)) if len(ids)==1 and next(iter(ids)) in by_id else '') for code,ids in grouped.items()]
            c.execute('SAVEPOINT refresh_erp_categories')
            try:
                c.execute('DELETE FROM site_erp_categories')
                c.executemany('INSERT INTO site_erp_categories VALUES(?,?,?,?,?,?)',normalized)
                c.execute('DELETE FROM site_erp_products')
                c.executemany('INSERT INTO site_erp_products VALUES(?,?)',associations)
                c.execute("INSERT OR REPLACE INTO site_erp_metadata VALUES('signature',?)",(stamp,))
                c.execute('RELEASE refresh_erp_categories')
            except Exception:
                c.execute('ROLLBACK TO refresh_erp_categories');c.execute('RELEASE refresh_erp_categories');raise
            return True
        except (OSError,ValueError,TypeError,KeyError,StopIteration,BadZipFile,InvalidFileException):
            return False


def options(c):
    rows=c.execute('SELECT * FROM site_erp_categories ORDER BY sort_code,id').fetchall()
    children=defaultdict(list)
    for row in rows:children[row['parent_id']].append(row)
    result=[]
    def visit(parent):
        for row in children[parent]:
            result.append({'id':row['id'],'parentId':row['parent_id'],'name':row['name'],'level':row['level'],'path':row['path']})
            visit(row['id'])
    visit('0');visit('-1')
    return result


def fields(c,code):
    row=c.execute('SELECT e.id,e.path FROM site_erp_products p JOIN site_erp_categories e ON e.id=p.category_id WHERE p.code=?',(code,)).fetchone()
    return {'sourceCategoryId':row['id'] if row else '', 'sourceCategoryPath':row['path'] if row else '待确认'}


DESCENDANT_FILTER = ''' AND code IN (
    WITH RECURSIVE branch(id) AS (
        SELECT id FROM site_erp_categories WHERE id=?
        UNION ALL SELECT e.id FROM site_erp_categories e JOIN branch b ON e.parent_id=b.id
    ) SELECT code FROM site_erp_products WHERE category_id IN (SELECT id FROM branch)
)'''

"""只读已发布ERP资料，生成官网独立款式销量和创建时间快照。"""
import json, math, sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

def text(value):
    return str(int(value)) if isinstance(value,float) and value.is_integer() else str(value or '').strip()

def count(value):
    try:
        n=float(str(value).replace(',',''))
        return int(n) if math.isfinite(n) and n>=0 and n.is_integer() else None
    except (ValueError,TypeError):return None

def date(value):
    try:return datetime.fromisoformat(str(value).strip().replace('Z','+00:00')).replace(tzinfo=None)
    except (ValueError,TypeError):return None

def aggregate(products,sales,anchor=None):
    anchor=anchor or datetime.now();details={};sold={};bad=set();groups=defaultdict(set)
    for row in products:
        sku=text(row.get('商家编码（新）'));code=text(row.get('货品编码'))
        if not sku or not code or text(row.get('SKU已删除')) in ('1','是','true','True'):continue
        created=date(row.get('SKU创建时间'));history=count(row.get('历史销量'))
        if row.get('历史销量') in (None,'') and created and 0<=(anchor-created).days<=180:history=0
        value=(code,history,created.isoformat() if created else None)
        if sku in details and details[sku]!=value:bad.update((code,details[sku][0]))
        details[sku]=value;groups[code].add(sku)
    for row in sales:
        sku=text(row.get('商家编码'));code=text(row.get('货品编码'))
        if not sku or not code:continue
        value=(code,count(row.get('近180天实际发货量')))
        if sku in sold and sold[sku]!=value:bad.update((code,sold[sku][0]))
        sold[sku]=value
        if sku not in details or details[sku][0]!=code:bad.add(code)
    result={}
    for code,skus in groups.items():
        has_sales=any(sku in sold for sku in skus)
        complete=code not in bad and bool(sold) and has_sales;total=0;dates=[]
        for sku in skus:
            _,history,created=details[sku];entry=sold.get(sku)
            if history is None:complete=False
            elif entry is None:total+=history
            elif entry[0]!=code or entry[1] is None:complete=False
            else:total+=history+entry[1]
            if created:dates.append(created)
        result[code]={'soldCount':total if complete else None,'erpCreatedAt':min(dates) if len(dates)==len(skus) else None}
    return result

def rows(path):
    from openpyxl import load_workbook
    book=load_workbook(path,read_only=True,data_only=True)
    try:
        sheet=book.worksheets[0];sheet.reset_dimensions();it=sheet.iter_rows(values_only=True)
        headers=[text(v) for v in next(it,())]
        return [dict(zip(headers,r)) for r in it]
    finally:book.close()

def read_workbench(root):
    root=Path(root).resolve();manifest=json.loads((root/'基础数据库/data_source_manifest.json').read_text())
    sales=Path(manifest['categories']['erp_internal_sales']['path']).resolve()
    products=root/'erp数据源/erp产品基础信息表_接口同步_最新.xlsx'
    if root not in sales.parents or not sales.is_file():raise ValueError('销量来源待确认')
    p=rows(products);s=rows(sales)
    if not p or not s or '历史销量' not in p[0] or '近180天实际发货量' not in s[0]:raise ValueError('销量字段待确认')
    return {'version':1,'metric':'outbound180_plus_history','updatedAt':datetime.now().isoformat(),'byCode':aggregate(p,s)}

def apply(c,data):
    if data.get('version')!=1 or data.get('metric')!='outbound180_plus_history' or not isinstance(data.get('byCode'),dict):raise ValueError('销量资料待确认')
    c.execute('UPDATE catalog_metrics SET sold_count=NULL,erp_created_at=NULL')
    for code,row in data['byCode'].items():
        sold=count(row.get('soldCount'));created=date(row.get('erpCreatedAt'))
        c.execute('INSERT INTO catalog_metrics(code,sold_count,erp_created_at) VALUES(?,?,?) ON CONFLICT(code) DO UPDATE SET sold_count=excluded.sold_count,erp_created_at=excluded.erp_created_at',(code,sold,created.isoformat() if created else None))

if __name__=='__main__':print(json.dumps(read_workbench(sys.argv[1]),ensure_ascii=False))

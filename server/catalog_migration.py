"""本轮范围迁移：排除旧非成品记录，仅新增客户定制款草稿，不改现有价格库存。"""
import re
from pathlib import Path
from collections import defaultdict
from server import catalog_policy

def apply(app,c,snapshot,master):
    catalog_policy.bind(c)
    hidden=[r['code'] for r in c.execute('SELECT code FROM products WHERE site_eligible(source_category)=0 AND (present=1 OR published=1)')]
    c.execute('UPDATE products SET present=0,published=0 WHERE site_eligible(source_category)=0')
    active={}
    for row in master:
        if str(row.get('SKU已删除'))=='0':active[str(row.get('商家编码（新）') or row.get('商家编码') or '')]=row
    grouped=defaultdict(list)
    for row in snapshot['rows']:
        code=str(row.get('code') or '');sku=str(row.get('sku') or '')
        record=active.get(sku)
        if record and str(record.get('货品编码'))==code and sku not in app.BLOCKED and catalog_policy.private(row.get('category','')) and catalog_policy.eligible(row.get('category','')) and catalog_policy.private(record.get('货品分类名称','')):
            grouped[code].append(row)
    created=[]
    for code,rows in grouped.items():
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',code):continue
        if c.execute('SELECT 1 FROM products WHERE code=?',(code,)).fetchone():continue
        if any(c.execute('SELECT 1 FROM variants WHERE sku=?',(r['sku'],)).fetchone() for r in rows):raise ValueError('定制款规格归属待核对')
        first=rows[0];category=catalog_policy.ensure_custom_category(c)
        name=code+'.jpg';photo=name if (app.STATE/'images'/name).is_file() else ''
        url=str(first.get('image_url') or '');url='https:'+url if url.startswith('//') else url
        c.execute('INSERT INTO products(code,name_zh,name_en,source_category,category,photo,image_url) VALUES(?,?,?,?,?,?,?)',(code,first.get('name_cn') or code,first.get('name_en') or '',first.get('category') or '',category,photo,url))
        for r in rows:
            sku=str(r['sku']);parts=[x.strip() for x in re.split(r'[/|]',str(r.get('spec') or '')) if x.strip()];suffix=sku[len(code)+1:].upper() if sku.startswith(code+'-') else '';last=parts[-1].upper() if parts else ''
            size=str(r.get('size') or '').upper() or (suffix if suffix in app.SIZES else last if last in app.SIZES else '均码');color=str(r.get('color') or '') or '/'.join(parts[:-1] if last==size else parts)
            c.execute('INSERT INTO variants VALUES(?,?,?,?,?,?,?,?,?)',(sku,code,color,size,app.number(r.get('price')),app.number(r.get('available')),app.number(r.get('unit_weight_g')),app.number(r.get('carton_qty')),str(r.get('carton_size') or '')))
        created.append(code)
    return {'hidden':hidden,'customDrafts':created}

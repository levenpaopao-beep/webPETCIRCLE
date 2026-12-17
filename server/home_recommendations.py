"""首页系列与实际出库推荐；只读工作台已发布日报，不触发ERP同步。"""
import hashlib,json,math,re,sqlite3,sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

SERIES=(
 ('christmas','Christmas','圣诞系列',('圣诞衣服','圣诞饰品')),
 ('halloween','Halloween','万圣节系列',('万圣节衣服','万圣节饰品')),
 ('costumes','Costumes','变身装',('变身装',)),
 ('denim','Denim','牛仔系列',('牛仔',)),
 ('knitwear','Knitwear','毛衣系列',('毛衣',)),
)

def text(v):return str(int(v)) if isinstance(v,float) and v.is_integer() else str(v).strip() if v is not None else ''
def quantity(v):
 try:
  value=float(str(v).replace(',',''));return value if math.isfinite(value) and value>=0 else None
 except (TypeError,ValueError):return None

def aggregate_rows(rows):
 """唯一仓库/SKU归集，重复相同值只计一次，冲突或缺失整款待确认。"""
 records={};invalid=set();counts=defaultdict(float);sku_codes={}
 for row in rows:
  code=text(row.get('货品编码'));sku=text(row.get('商家编码'))
  if not code:continue
  q=quantity(row.get('近30天实际发货量'));key=(text(row.get('仓库')) or '宠物圈仓',sku)
  if not sku or q is None:invalid.add(code);continue
  old_code=sku_codes.get(key)
  if old_code is not None and old_code!=code:invalid.update([old_code,code]);continue
  sku_codes[key]=code
  value=(code,q)
  if key in records:
   if records[key]!=value:invalid.update([records[key][0],code])
   continue
  records[key]=value
 for code,q in records.values():counts[code]+=q
 return {code:q for code,q in counts.items() if code not in invalid},len(invalid)

def read_workbench(root):
 from openpyxl import load_workbook
 root=Path(root);manifest=json.loads((root/'基础数据库/data_source_manifest.json').read_text())
 item=manifest['categories']['erp_internal_sales'];p=Path(item['path']).resolve()
 # 只读取已发布清单声明的既有工作台文件。
 if not p.is_file() or root.resolve() not in p.parents:raise ValueError('出库日报路径待核对')
 match=re.search(r'(20\d{6})',p.name)
 if not match:raise ValueError('出库日报日期待核对')
 day=datetime.strptime(match[1],'%Y%m%d').date().isoformat()
 book=load_workbook(p,read_only=True,data_only=True)
 try:
  sheet=book.worksheets[0];sheet.reset_dimensions();iterator=sheet.iter_rows(values_only=True);headers=[text(x) for x in next(iterator,())]
  if not {'货品编码','商家编码','近30天实际发货量'}.issubset(headers):raise ValueError('缺少实际出库字段')
  counts,invalid=aggregate_rows(dict(zip(headers,row)) for row in iterator)
 finally:book.close()
 return {'version':1,'sourceDate':day,'sourceFile':p.name,'sourceHash':hashlib.sha256(p.read_bytes()).hexdigest(),'metric':'近30天实际发货量','byCode':counts,'unconfirmedStyles':invalid}

def category_ids_for_series(c,slug):
 spec=next((s for s in SERIES if s[0]==slug),None)
 if not spec:return []
 ids=set()
 for source in spec[3]:
  ids.update(r[0] for r in c.execute('SELECT t.id FROM erp_category_map m JOIN categories t ON t.id=m.category_id WHERE m.source_name=? AND t.active=1',(source,)))
 return sorted(ids)

def series_codes(c,slug):
 ids=category_ids_for_series(c,slug)
 if not ids:return []
 marks=','.join('?' for _ in ids)
 from server.catalog_policy import parts
 sources=set(next(spec[3] for spec in SERIES if spec[0]==slug))
 # 共享大类需核准实际系列；专属分类仍保留人工归属。
 shared={r[0] for r in c.execute(f'SELECT source_name FROM erp_category_map WHERE category_id IN ({marks})',ids)}-sources
 rows=c.execute(f'SELECT DISTINCT pc.code,p.source_category FROM product_categories pc JOIN categories t ON t.id=pc.category_id JOIN products p ON p.code=pc.code WHERE t.active=1 AND (t.id IN ({marks}) OR t.parent_id IN ({marks}))',ids+ids)
 return [code for code,category in rows if not shared or parts(category)&sources]

def recommendation_codes(c,snapshot,slug,user=None):
 from server import catalog_policy
 catalog_policy.bind(c)
 values=snapshot.get('byCode',{})
 eligible=set(series_codes(c,slug));published={r[0]:r[1] for r in c.execute('SELECT code,position FROM products WHERE published=1 AND present=1 AND '+catalog_policy.visibility_sql(user))}
 codes=[code for code in eligible&published.keys() if quantity(values.get(code)) is not None and quantity(values.get(code))>0]
 return sorted(codes,key=lambda code:(-values[code],published[code],code))[:3]

if __name__=='__main__':
 print(json.dumps(read_workbench(Path(sys.argv[1])),ensure_ascii=False))

"""首页按实际出库推荐：隔离数据库及独立来源测试。"""
import json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime
from zoneinfo import ZoneInfo
from server.home_recommendations import aggregate_rows,read_workbench,recommendation_codes,series_codes
from server import home_refresh

class HomeTests(unittest.TestCase):
 def test_exact_metric_duplicate_and_missing(self):
  def row(sku,code,q,**extra):return {'商家编码':sku,'货品编码':code,'近30天实际发货量':q,'近30天净销量':999999,**extra}
  counts,invalid=aggregate_rows([row('a-s','A',5),row('a-s','A',5),row('a-m','A',7),row('b','B',None),row('c','C',3),row('c','C',9),row('zero','Z',0)])
  self.assertEqual(counts,{'A':12,'Z':0});self.assertEqual(invalid,2)
 def test_classification_union_global_top3_no_stock_filter(self):
  c=sqlite3.connect(':memory:')
  c.executescript('CREATE TABLE categories(id TEXT,active INT,parent_id TEXT);CREATE TABLE erp_category_map(source_name TEXT,category_id TEXT);CREATE TABLE product_categories(code TEXT,category_id TEXT);CREATE TABLE products(code TEXT,published INT,present INT,source_category TEXT DEFAULT "圣诞衣服",position INT DEFAULT 100);')
  c.executemany('INSERT INTO categories VALUES(?,1,?)',[('christmas',''),('child','christmas'),('accessory','')])
  c.executemany('INSERT INTO erp_category_map VALUES(?,?)',[('圣诞衣服','christmas'),('圣诞饰品','accessory')])
  c.executemany('INSERT INTO products(code,published,present) VALUES(?,?,?)',[(code,code!='UNPUBLISHED',code!='GONE') for code in ['A','B','C','D','UNPUBLISHED','GONE','UNKNOWN','ZERO']])
  c.executemany('INSERT INTO product_categories VALUES(?,?)',[(code,'child') for code in ['A','B','C','D','UNPUBLISHED','GONE','UNKNOWN','ZERO']]+[('A','christmas'),('D','accessory')])
  snap={'byCode':{'A':10,'B':50,'C':50,'D':40,'UNPUBLISHED':999,'GONE':999,'ZERO':0}}
  self.assertEqual(recommendation_codes(c,snap,'christmas'),['B','C','D'])
  c.execute("UPDATE products SET published=0 WHERE code='B'")
  self.assertEqual(recommendation_codes(c,snap,'christmas'),['C','D','A'])
  c.execute("UPDATE categories SET active=0 WHERE id='christmas'")
  self.assertEqual(series_codes(c,'christmas'),['D'])
 def test_read_only_published_workbook_and_real_business_date(self):
  import openpyxl
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'基础数据库').mkdir();p=root/'ERP库存查询202610160728.xlsx'
   book=openpyxl.Workbook();sheet=book.active;sheet.append(['商家编码','货品编码','近30天实际发货量']);sheet.append(['A-S','A',8]);sheet.append(['A-M','A',12]);book.save(p);book.close()
   (root/'基础数据库/data_source_manifest.json').write_text(json.dumps({'categories':{'erp_internal_sales':{'path':str(p)}}}))
   before=p.read_bytes();result=read_workbench(root)
   self.assertEqual(result['sourceDate'],'2026-10-16');self.assertEqual(result['byCode'],{'A':20});self.assertEqual(p.read_bytes(),before)
 def test_failed_or_stale_refresh_keeps_last_good_snapshot(self):
  with tempfile.TemporaryDirectory() as tmp:
   state=Path(tmp);p=state/'home-outbound.json';old={'sourceDate':'2026-01-01','sourceHash':'old','byCode':{'A':4}};p.write_text(json.dumps(old));before=p.read_bytes()
   with patch.dict('os.environ',{'PETCIRCLE_SYNC_LOCAL':'1'}),patch.object(home_refresh,'read_workbench',return_value={'sourceDate':'2000-01-01','metric':'近30天实际发货量'}):home_refresh.refresh(state,state)
   self.assertEqual(p.read_bytes(),before)
   today=datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
   new={'sourceDate':today,'sourceHash':'new','metric':'近30天实际发货量','byCode':{'A':19}}
   with patch.dict('os.environ',{'PETCIRCLE_SYNC_LOCAL':'1'}),patch.object(home_refresh,'read_workbench',return_value=new):home_refresh.refresh(state,state)
   self.assertEqual(home_refresh.load_snapshot(state)['byCode'],{'A':19})

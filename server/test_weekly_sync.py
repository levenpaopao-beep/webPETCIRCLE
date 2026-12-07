import json,sqlite3,unittest
from unittest.mock import patch
from server import weekly_sync as w
from server import app
class SupplyTests(unittest.TestCase):
 def test_exact_zero_requires_all_sizes_and_transit(self):
  rows=[{'sku':'A-S','producing':0,'purchasing':0},{'sku':'A-M','producing':0,'purchasing':0}];stock={s:{'实际库存':0} for s in ['A-S','A-M']}
  self.assertTrue(w.should_delist(rows,set(stock),stock,set()))
  for field in ['producing','purchasing']:
   for value in [1,None,'',-1]:
    changed=[dict(r) for r in rows];changed[0][field]=value
    self.assertFalse(w.should_delist(changed,set(stock),stock,set()))
  for value in [1,None,'',-1]:
   self.assertFalse(w.should_delist(rows,set(stock),{**stock,'A-S':{'实际库存':value}},set()))
  self.assertFalse(w.should_delist(rows[:1],set(stock),stock,set()))
  self.assertFalse(w.should_delist(rows,set(stock),stock,{'A-S'}))
 def test_newest_stock_and_equal_time_conflict(self):
  rows=[{'sku':'A','修改时间':'1','实际库存':5},{'sku':'A','修改时间':'2','实际库存':0}]
  indexed,bad=w.index_rows(rows,lambda r:r['sku']);self.assertEqual(indexed['A']['实际库存'],0);self.assertFalse(bad)
  indexed,bad=w.index_rows(rows+[{'sku':'A','修改时间':'2','实际库存':1}],lambda r:r['sku']);self.assertEqual(bad,{'A'})
 def test_stale_or_incomplete_source_does_not_run(self):
  import tempfile
  from pathlib import Path
  from datetime import datetime
  from zoneinfo import ZoneInfo
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);folder=root/'基础数据库/客户报价';folder.mkdir(parents=True)
   path=folder/'erp_quotation_snapshot.json'
   now=datetime(2026,10,18,4,tzinfo=ZoneInfo('Asia/Shanghai'))
   path.write_text(json.dumps({'status':'success','completeness':'complete','incomplete_count':0,'rows':[{}],'synced_at':'2026-10-17 03:00:00'}))
   with self.assertRaisesRegex(ValueError,'本日ERP资料'):w.load_inputs(root,now)
   path.write_text(json.dumps({'status':'success','completeness':'building','rows':[{}]}))
   with self.assertRaisesRegex(ValueError,'尚未完整'):w.load_inputs(root,now)
 def test_weekly_success_runs_once_and_failure_does_not_mark_done(self):
  import tempfile
  from pathlib import Path
  from datetime import datetime
  from zoneinfo import ZoneInfo
  previous=(app.STATE,app.DB)
  try:
   with tempfile.TemporaryDirectory() as directory:
    state=Path(directory)
    with sqlite3.connect(state/'website.sqlite') as c:c.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT)')
    with patch.object(w,'datetime') as clock,patch.object(w,'load_inputs',return_value=None) as inputs,patch.object(w,'apply',return_value={'ok':True}) as update:
     clock.now.return_value=datetime(2026,10,18,4,tzinfo=ZoneInfo('Asia/Shanghai'))
     update.side_effect=RuntimeError('isolated failure')
     with self.assertRaises(RuntimeError):w.run(state,state,weekly=True)
     with sqlite3.connect(state/'website.sqlite') as c:self.assertEqual(c.execute('SELECT count(*) FROM metadata').fetchone()[0],0)
     update.side_effect=None
     self.assertEqual(w.run(state,state,weekly=True),{'ok':True})
     self.assertEqual(w.run(state,state,weekly=True),{'skipped':'本周已完成'})
     self.assertEqual(update.call_count,2)
     self.assertEqual(inputs.call_count,2)
  finally:app.STATE,app.DB=previous
 def test_apply_preserves_selection_and_recalculates_atomically(self):
  c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
  c.executescript("CREATE TABLE products(code TEXT PRIMARY KEY,name_zh TEXT,name_en TEXT,source_category TEXT,category TEXT,published INTEGER DEFAULT 0,featured INTEGER DEFAULT 0,position INTEGER DEFAULT 100,photo TEXT DEFAULT '',present INTEGER DEFAULT 1,image_url TEXT DEFAULT '');CREATE TABLE variants(sku TEXT PRIMARY KEY,code TEXT,color TEXT,size TEXT,price REAL,available REAL,weight REAL,carton_qty REAL,carton_size TEXT);CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);CREATE TABLE catalog_metrics(code TEXT PRIMARY KEY,sold_count INTEGER,erp_created_at TEXT);")
  for code in ['ZERO','TRANSIT','MANUAL','DELETED','MISSING','UNKNOWN']:
   c.execute('INSERT INTO products(code,name_zh,name_en,source_category,category,published,photo) VALUES(?,?,?,?,?,?,?)',(code,code,'Pet sweater','毛衣','manual',int(code!='MANUAL'),'selected.jpg'))
  rows=[];master=[];stock={}
  for code in ['ZERO','TRANSIT','MANUAL','UNKNOWN']:
   rows.append(dict(code=code,sku=code+'-S',spec='红色/S',category='毛衣',price=25,available=0,producing=1 if code=='TRANSIT' else 0,purchasing=0))
   master.append({'货品编码':code,'商家编码（新）':code+'-S','SKU已删除':'0'});stock[code+'-S']={'实际库存':None if code=='UNKNOWN' else 0}
  master.append({'货品编码':'DELETED','商家编码（新）':'DELETED-S','SKU已删除':'1'})
  inputs=({'rows':rows,'synced_at':'2026-10-18 03:00:00'},master,stock,set(),{'byCode':{'TRANSIT':55}},{'version':1,'metric':'outbound180_plus_history','byCode':{}},{'cn':{},'fob':{}},'hash')
  c.commit();c.execute('BEGIN');r=w.apply(app,c,inputs)
  self.assertEqual({p['code'] for p in r['delisted']},{'ZERO','DELETED','MISSING'})
  self.assertEqual(c.execute("SELECT published FROM products WHERE code='TRANSIT'").fetchone()[0],1)
  self.assertEqual(c.execute("SELECT published FROM products WHERE code='UNKNOWN'").fetchone()[0],1)
  self.assertEqual(c.execute("SELECT published FROM products WHERE code='MANUAL'").fetchone()[0],0)
  self.assertTrue(all(p['category']=='manual' and p['photo']=='selected.jpg' for p in c.execute('SELECT * FROM products')))
  self.assertEqual(c.execute("SELECT price FROM variants WHERE sku='ZERO-S'").fetchone()[0],25)
  self.assertIsNotNone(c.execute("SELECT value FROM metadata WHERE key='weekly_home_outbound'").fetchone())
  c.rollback();self.assertEqual(c.execute("SELECT published FROM products WHERE code='ZERO'").fetchone()[0],1)
  self.assertEqual(c.execute('SELECT count(*) FROM metadata').fetchone()[0],0)

 def test_conflict_error_includes_sku_details_and_swap_repair_unblocks_sync(self):
  import tempfile
  from pathlib import Path
  from server.repair_swapped_codes import swap_product_pair
  previous=(app.STATE,app.DB)
  try:
   with tempfile.TemporaryDirectory() as directory:
    state=Path(directory)
    images=state/'images'
    images.mkdir(parents=True)
    (images/'10100057-1.jpg').write_bytes(b'RED_WHITE_IMG')
    (images/'10100057-3.jpg').write_bytes(b'GREEN_WHITE_IMG')
    db_path=state/'website.sqlite'
    with sqlite3.connect(db_path) as c:
     c.executescript(
      "CREATE TABLE products(code TEXT PRIMARY KEY,name_zh TEXT,name_en TEXT,source_category TEXT,category TEXT,published INTEGER DEFAULT 1,featured INTEGER DEFAULT 0,position INTEGER DEFAULT 100,photo TEXT DEFAULT '',present INTEGER DEFAULT 1,image_url TEXT DEFAULT '');"
      "CREATE TABLE variants(sku TEXT PRIMARY KEY,code TEXT,color TEXT,size TEXT,price REAL,available REAL,weight REAL,carton_qty REAL,carton_size TEXT);"
      "CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);"
      "CREATE TABLE catalog_metrics(code TEXT PRIMARY KEY,sold_count INTEGER,erp_created_at TEXT);"
      "CREATE TABLE product_content(code TEXT PRIMARY KEY);"
      "CREATE TABLE product_image_candidates(code TEXT);"
      "CREATE TABLE quotes(id INTEGER PRIMARY KEY,snapshot TEXT);"
     )
     c.execute("INSERT INTO products(code,name_zh,name_en,source_category,category,published,photo) VALUES('10100057-1','缤纷圣诞毛衣-红白','Christmas','圣诞衣服','cat',1,'10100057-1.jpg')")
     c.execute("INSERT INTO products(code,name_zh,name_en,source_category,category,published,photo) VALUES('10100057-3','缤纷圣诞毛衣-绿白','Christmas','圣诞衣服','cat',1,'10100057-3.jpg')")
     c.execute("INSERT INTO variants(sku,code,color,size,price) VALUES('10100057-3-S','10100057-1','红白条','S',22)")
     c.execute("INSERT INTO variants(sku,code,color,size,price) VALUES('10100057-1-S','10100057-3','绿白条','S',22)")
     c.execute("INSERT INTO quotes(snapshot) VALUES('{\"items\":[{\"sku\":\"10100057-1-S\",\"name\":\"old\"}]}')")
     c.commit()
    rows=[
     dict(code='10100057-1',sku='10100057-1-S',spec='绿白条|S',category='圣诞衣服',price=22,available=5,producing=0,purchasing=0),
     dict(code='10100057-3',sku='10100057-3-S',spec='红白条|S',category='圣诞衣服',price=22,available=5,producing=0,purchasing=0),
    ]
    master=[
     {'货品编码':'10100057-1','商家编码（新）':'10100057-1-S','SKU已删除':'0','货品分类名称':'圣诞衣服'},
     {'货品编码':'10100057-3','商家编码（新）':'10100057-3-S','SKU已删除':'0','货品分类名称':'圣诞衣服'},
    ]
    stock={'10100057-1-S':{'实际库存':5},'10100057-3-S':{'实际库存':5}}
    inputs=({'rows':rows,'synced_at':'2026-12-07 02:57:46'},master,stock,set(),{'byCode':{}},{'version':1,'metric':'outbound180_plus_history','byCode':{}},{'cn':{},'fob':{}},'h')
    app.STATE=state;app.DB=db_path
    with app.connect() as c:
     c.execute('BEGIN')
     with self.assertRaisesRegex(ValueError,'10100057-1-S（原归属 10100057-3 → 新归属 10100057-1）'):
      w.apply(app,c,inputs)
     c.rollback()
    # Apply swap repair cleanly
    res=swap_product_pair(app,state,'10100057-1','10100057-3',expected_name_a='缤纷圣诞毛衣-红白',expected_name_b='缤纷圣诞毛衣-绿白',target_name_a='缤纷圣诞毛衣-绿白',target_name_b='缤纷圣诞毛衣-红白',dry_run=False)
    self.assertTrue(res['swap_images'])
    self.assertEqual((images/'10100057-1.jpg').read_bytes(),b'GREEN_WHITE_IMG')
    self.assertEqual((images/'10100057-3.jpg').read_bytes(),b'RED_WHITE_IMG')
    # Re-running swap must refuse safely (idempotency guard)
    with self.assertRaises(ValueError):
     swap_product_pair(app,state,'10100057-1','10100057-3',dry_run=False)
    # Subsequent weekly sync now succeeds cleanly and quotes remain untouched
    with app.connect() as c:
     c.execute('BEGIN');w.apply(app,c,inputs);c.commit()
     p1=c.execute("SELECT name_zh,photo FROM products WHERE code='10100057-1'").fetchone()
     p3=c.execute("SELECT name_zh,photo FROM products WHERE code='10100057-3'").fetchone()
     self.assertEqual((p1['name_zh'],p1['photo']),('缤纷圣诞毛衣-绿白','10100057-1.jpg'))
     self.assertEqual((p3['name_zh'],p3['photo']),('缤纷圣诞毛衣-红白','10100057-3.jpg'))
     self.assertEqual(c.execute("SELECT snapshot FROM quotes").fetchone()[0],'{"items":[{"sku":"10100057-1-S","name":"old"}]}')
  finally:app.STATE,app.DB=previous

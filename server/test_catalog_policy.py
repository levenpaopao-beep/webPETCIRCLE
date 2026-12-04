import json,sqlite3,tempfile,unittest
from pathlib import Path
from server import app,catalog_policy as p,catalog_migration
class CatalogPolicyTests(unittest.TestCase):
 def test_candidate_and_private_precedence(self):
  for value in ['常规辅料','特殊辅料','加加烫画片','布料','面料','耗材','包装','赠品','杂款混发','清仓产品','牵引绳','项圈&项链','头饰&发夹','眼镜&墨镜','外购玩具','毛衣/辅料','客户定制款/面料','']:
   self.assertFalse(p.eligible(value),value)
  for value in ['毛衣','客人定制款','客户定制款','毛衣/客人定制款']:self.assertTrue(p.eligible(value),value)
  self.assertTrue(p.private('毛衣/客人定制款'));self.assertFalse(p.private('毛衣'))
 def test_scoped_migration_preserves_prices_stock_and_draft_status(self):
  previous=(app.STATE,app.DB)
  try:
   with tempfile.TemporaryDirectory() as directory:
    app.STATE=Path(directory);app.DB=app.STATE/'website.sqlite';app.init()
    with app.connect() as c:
     for code,source in [('KEEP','毛衣'),('HIDE','常规辅料')]:
      c.execute('INSERT INTO products(code,name_zh,name_en,source_category,category,published) VALUES(?,?,?,?,?,1)',(code,code,'Pet sweater',source,'knitwear'))
      c.execute('INSERT INTO variants VALUES(?,?,?,?,?,?,?,?,?)',(code+'-S',code,'红色','S',15,25,100,50,''))
     before=[tuple(r) for r in c.execute('SELECT * FROM variants ORDER BY sku')]
     snapshot={'rows':[{'code':'CUSTOM','sku':'CUSTOM-S','category':'客人定制款','name_cn':'定制款','name_en':'Custom pet sweater','spec':'蓝色/S','price':30,'available':100},{'code':'KEEP','sku':'KEEP-S','category':'毛衣','price':999,'available':999},{'code':'DELETED','sku':'DELETED-S','category':'客人定制款'}]}
     master=[{'货品编码':'CUSTOM','商家编码（新）':'CUSTOM-S','SKU已删除':'0','货品分类名称':'客人定制款'},{'货品编码':'DELETED','商家编码（新）':'DELETED-S','SKU已删除':'1','货品分类名称':'客人定制款'}]
     result=catalog_migration.apply(app,c,snapshot,master)
     self.assertEqual(result,{'hidden':['HIDE'],'customDrafts':['CUSTOM']})
     self.assertEqual([tuple(r) for r in c.execute("SELECT * FROM variants WHERE code IN ('KEEP','HIDE') ORDER BY sku")],before)
     self.assertEqual(tuple(c.execute("SELECT published,present FROM products WHERE code='HIDE'").fetchone()),(0,0))
     self.assertEqual(tuple(c.execute("SELECT published,present FROM products WHERE code='CUSTOM'").fetchone()),(0,1))
     self.assertEqual(c.execute("SELECT size FROM variants WHERE sku='CUSTOM-S'").fetchone()[0],'S')
     self.assertEqual(catalog_migration.apply(app,c,snapshot,master),{'hidden':[],'customDrafts':[]})
  finally:app.STATE,app.DB=previous

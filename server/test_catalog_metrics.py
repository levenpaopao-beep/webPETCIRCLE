import unittest
from datetime import datetime
from server.catalog_metrics import aggregate

class CatalogMetricsTests(unittest.TestCase):
 def test_skus_deduplicate_history_and_outbound_independently(self):
  p={'商家编码（新）':'A-S','货品编码':'A','历史销量':100,'SKU创建时间':'2025-01-01'}
  s={'商家编码':'A-S','货品编码':'A','近180天实际发货量':20,'近180天净销量':1}
  self.assertEqual(aggregate([p,p],[s,s])['A']['soldCount'],120)
 def test_partial_unstocked_sku_uses_known_history_when_style_has_outbound(self):
  p1={'商家编码（新）':'A-S','货品编码':'A','历史销量':100,'SKU创建时间':'2025-01-01'}
  p2={'商家编码（新）':'A-M','货品编码':'A','历史销量':50,'SKU创建时间':'2025-01-01'}
  s1={'商家编码':'A-S','货品编码':'A','近180天实际发货量':20}
  self.assertEqual(aggregate([p1,p2],[s1])['A']['soldCount'],170)
 def test_missing_or_conflicting_metrics_do_not_become_zero(self):
  p={'商家编码（新）':'A-S','货品编码':'A','历史销量':None,'SKU创建时间':'2020-01-01'}
  s={'商家编码':'A-S','货品编码':'A','近180天实际发货量':20}
  self.assertIsNone(aggregate([p],[s])['A']['soldCount'])
  p['历史销量']=100
  self.assertIsNone(aggregate([p],[s,dict(s,近180天实际发货量=21)])['A']['soldCount'])
  self.assertIsNone(aggregate([p],[{'商家编码':'B-S','货品编码':'B','近180天实际发货量':5}])['A']['soldCount'])
 def test_new_sku_blank_history_and_style_earliest_creation(self):
  p={'商家编码（新）':'A-S','货品编码':'A','历史销量':'','SKU创建时间':'2026-10-01'}
  p2=dict(p,**{'商家编码（新）':'A-M','SKU创建时间':'2026-10-10'})
  s={'商家编码':'A-S','货品编码':'A','近180天实际发货量':0}
  result=aggregate([p,p2],[s,dict(s,商家编码='A-M')],datetime(2026,10,17))['A']
  self.assertEqual(result,{'soldCount':0,'erpCreatedAt':'2026-10-01T00:00:00'})

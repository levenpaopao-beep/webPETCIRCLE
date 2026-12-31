import json, tempfile, unittest
from pathlib import Path
from server import visit_records, visit_analysis


class VisitAnalysisFilterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'visits.sqlite'
        with visit_records.initialize(self.db) as c:
            c.executemany(
                'INSERT INTO metadata VALUES(?,?)',
                [('analyticsVersion', '2'), ('updatedAt', '1733500000'), ('coverageStart', '1733400000')],
            )
            # 1) US crawler IP: 3 short visits, zero page_events
            c.execute("INSERT INTO visitors VALUES('198.51.100.10','US',1733400000,1733410000,3)")
            c.executemany(
                'INSERT INTO visits(id,ip,started,last_seen) VALUES(?,?,?,?)',
                [
                    (1, '198.51.100.10', 1733400000, 1733400000),
                    (2, '198.51.100.10', 1733405000, 1733405000),
                    (3, '198.51.100.10', 1733410000, 1733410000),
                ],
            )
            # 2) Mixed IP: first visit empty (ordinal 1), second visit real guest browsing (ordinal 2)
            c.execute("INSERT INTO visitors VALUES('203.0.113.20','DE',1733401000,1733420100,2)")
            c.executemany(
                'INSERT INTO visits(id,ip,started,last_seen) VALUES(?,?,?,?)',
                [
                    (4, '203.0.113.20', 1733401000, 1733401000),
                    (5, '203.0.113.20', 1733420000, 1733420100),
                ],
            )
            c.execute(
                'INSERT INTO page_events(id,stamp,ip,actor,role,label,page,browser,details) VALUES(?,?,?,?,?,?,?,?,?)',
                (
                    10,
                    1733420050,
                    '203.0.113.20',
                    0,
                    'guest',
                    '',
                    '商品详情',
                    'a' * 64,
                    json.dumps({'code': 'PC-001', 'nameZh': '测试款', 'photo': ''}, ensure_ascii=False),
                ),
            )
            # 3) Suspect scanner IP: zero page_events, has signal
            c.execute("INSERT INTO visitors VALUES('192.0.2.30','NL',1733430000,1733430000,1)")
            c.execute("INSERT INTO visits(id,ip,started,last_seen) VALUES(6,'192.0.2.30',1733430000,1733430000)")
            c.execute("INSERT INTO signals VALUES('192.0.2.30',1733430000,'扫描敏感或不存在的管理入口')")

    def tearDown(self):
        self.tmp.cleanup()

    def test_has_pages_filters_empty_visits_and_preserves_ordinal(self):
        all_customer = visit_analysis.report(self.db, {'category': ['customer']})
        self.assertFalse(all_customer['hasPages'])
        self.assertEqual(all_customer['summary'], {'ips': 2, 'visits': 5})
        self.assertEqual(len(all_customer['visitors']), 3)

        real_only = visit_analysis.report(self.db, {'category': ['customer'], 'hasPages': ['1']})
        self.assertTrue(real_only['hasPages'])
        self.assertEqual(real_only['summary'], {'ips': 1, 'visits': 1})
        self.assertEqual(len(real_only['visitors']), 1)
        row = real_only['visitors'][0]
        self.assertEqual(row['ip'], '203.0.113.20')
        self.assertEqual(row['role'], 'guest')
        self.assertEqual(row['visitCount'], 1)
        # Lifetime ordinal must remain 2 (not reset to 1)
        self.assertEqual(row['lifetimeOrdinal'], 2)

        detail = visit_analysis.report(
            self.db,
            {
                'category': ['customer'],
                'hasPages': ['1'],
                'detail': ['1'],
                'ip': ['203.0.113.20'],
                'role': ['guest'],
                'browser': ['a' * 64],
            },
        )
        self.assertEqual(len(detail['visits']), 1)
        self.assertEqual(detail['visits'][0]['ordinal'], 2)

        events = visit_analysis.report(
            self.db,
            {
                'category': ['customer'],
                'hasPages': ['1'],
                'detail': ['1'],
                'ip': ['203.0.113.20'],
                'role': ['guest'],
                'browser': ['a' * 64],
                'eventVisit': ['5'],
            },
        )
        self.assertEqual(len(events['events']), 1)
        self.assertEqual(events['events'][0]['page'], '商品详情')
        self.assertEqual(events['events'][0]['product']['code'], 'PC-001')

    def test_suspect_preserved_and_invalid_param_rejected(self):
        suspect = visit_analysis.report(self.db, {'category': ['suspect']})
        self.assertEqual(suspect['summary'], {'ips': 1, 'visits': 1})
        with self.assertRaises(ValueError):
            visit_analysis.report(self.db, {'hasPages': ['invalid']})
        with self.assertRaises(ValueError):
            visit_analysis.report(self.db, {'hasProducts': ['invalid']})

    def test_has_products_and_viewed_products_summary(self):
        with visit_records.initialize(self.db) as c:
            # Add a guest who only viewed 首页/产品目录 (no products)
            c.execute("INSERT INTO visitors VALUES('203.0.113.30','AU',1733425000,1733425050,1)")
            c.execute("INSERT INTO visits(id,ip,started,last_seen) VALUES(7,'203.0.113.30',1733425000,1733425050)")
            c.execute(
                'INSERT INTO page_events(id,stamp,ip,actor,role,label,page,browser,details) VALUES(?,?,?,?,?,?,?,?,?)',
                (11, 1733425010, '203.0.113.30', 0, 'guest', '', '产品目录', 'b' * 64, '{}'),
            )
            # Add 4 more products (including 1 duplicate) to 203.0.113.20
            for eid, stamp, code, name in [
                (12, 1733420060, 'PC-001', '测试款'),
                (13, 1733420070, 'PC-002', '第二款'),
                (14, 1733420080, 'PC-003', '第三款'),
                (15, 1733420090, 'PC-004', '第四款'),
            ]:
                c.execute(
                    'INSERT INTO page_events(id,stamp,ip,actor,role,label,page,browser,details) VALUES(?,?,?,?,?,?,?,?,?)',
                    (eid, stamp, '203.0.113.20', 0, 'guest', '', '商品详情', 'a' * 64, json.dumps({'code': code, 'nameZh': name, 'photo': ''})),
                )

        prod_only = visit_analysis.report(self.db, {'category': ['customer'], 'hasProducts': ['1']})
        self.assertTrue(prod_only['hasProducts'])
        self.assertEqual(prod_only['summary'], {'ips': 1, 'visits': 1})
        row = prod_only['visitors'][0]
        self.assertEqual(row['viewedProductCount'], 4)
        self.assertEqual([p['code'] for p in row['viewedProducts']], ['PC-004', 'PC-003', 'PC-002'])

        pages_only = visit_analysis.report(self.db, {'category': ['customer'], 'hasPages': ['1']})
        au = [r for r in pages_only['visitors'] if r['ip'] == '203.0.113.30'][0]
        self.assertEqual(au['viewedProductCount'], 0)
        self.assertEqual(au['viewedProducts'], [])
        self.assertEqual(au['viewedPages'], ['产品目录'])

    def test_ai_and_bot_classification_from_ua_and_legacy_ip(self):
        from server import visit_bots, visit_activity
        self.assertEqual(visit_bots.classify_ua('Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'), None)
        self.assertEqual(visit_bots.classify_ua('Claude-User/1.0')[0], 'ai')
        self.assertEqual(visit_bots.classify_ua('OAI-SearchBot/1.0')[0], 'ai')
        self.assertEqual(visit_bots.classify_ua('PerplexityBot/1.0')[0], 'ai')
        self.assertEqual(visit_bots.classify_ua('meta-externalagent/1.1')[0], 'ai')
        self.assertEqual(visit_bots.classify_ua('Applebot-Extended/0.1')[0], 'ai')
        self.assertEqual(visit_bots.classify_ua('Googlebot/2.1')[0], 'bot')
        self.assertEqual(visit_bots.classify_ua('Applebot/0.1')[0], 'bot')
        self.assertEqual(visit_bots.classify_ua('curl/8.4.0')[0], 'bot')

        # Collect from JSONL with ua field
        log = Path(self.tmp.name) / 'website.jsonl'
        log.write_text('\n'.join([
            json.dumps({'time': '2026-12-31T10:00:00+08:00', 'ip': '198.51.100.88', 'host': 'www.petcirclevip.com', 'method': 'GET', 'uri': '/collection/dog-knitwear-sweaters', 'status': 200, 'ua': 'Claude-User/1.0'}),
            json.dumps({'time': '2026-12-31T10:01:00+08:00', 'ip': '198.51.100.99', 'host': 'www.petcirclevip.com', 'method': 'GET', 'uri': '/product/330317603', 'status': 200, 'ua': 'Googlebot/2.1 (+http://www.google.com/bot.html)'}),
            json.dumps({'time': '2026-12-31T10:02:00+08:00', 'ip': '66.249.66.12', 'host': 'www.petcirclevip.com', 'method': 'GET', 'uri': '/', 'status': 200}),
            json.dumps({'time': '2026-12-31T10:03:00+08:00', 'ip': '203.0.113.77', 'host': 'www.petcirclevip.com', 'method': 'GET', 'uri': '/', 'status': 200, 'ua': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X)'}),
        ]) + '\n', encoding='utf-8')
        visit_records.collect(self.db, [log])

        ai = visit_analysis.report(self.db, {'category': ['ai']})
        self.assertEqual(ai['summary'], {'ips': 1, 'visits': 1})
        self.assertEqual(ai['visitors'][0]['ip'], '198.51.100.88')
        self.assertIn('Claude-User', ai['visitors'][0]['reason'])

        bots = visit_analysis.report(self.db, {'category': ['bot']})
        self.assertEqual(bots['summary'], {'ips': 2, 'visits': 2})
        bot_ips = {r['ip'] for r in bots['visitors']}
        self.assertEqual(bot_ips, {'198.51.100.99', '66.249.66.12'})

        cust = visit_analysis.report(self.db, {'category': ['customer']})
        cust_ips = {r['ip'] for r in cust['visitors']}
        self.assertIn('203.0.113.77', cust_ips)
        self.assertNotIn('198.51.100.88', cust_ips)
        self.assertNotIn('198.51.100.99', cust_ips)
        self.assertNotIn('66.249.66.12', cust_ips)

        # Verify topic & contact click page_events are accepted
        visit_activity.record(self.tmp.name, '203.0.113.77', None, 'topic', 'browser-token')
        visit_activity.record(self.tmp.name, '203.0.113.77', None, 'contact_whatsapp', 'browser-token')
        visit_activity.record(self.tmp.name, '203.0.113.77', None, 'contact_inquiry', 'browser-token')
        with visit_records.readonly(Path(self.tmp.name) / 'visit-activity.sqlite') as ac:
            rows = [r['page'] for r in ac.execute('SELECT page FROM page_events ORDER BY id DESC LIMIT 3').fetchall()]
            self.assertEqual(rows, ['点击快速询价', '点击WhatsApp询价', '专题页'])


if __name__ == '__main__':
    unittest.main()

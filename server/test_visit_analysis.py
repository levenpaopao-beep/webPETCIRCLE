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


if __name__ == '__main__':
    unittest.main()

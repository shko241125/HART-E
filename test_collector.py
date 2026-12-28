import json
import unittest
from collector import open_db, ingest, impact


def raw(*items):
    return json.dumps({'type':'FeatureCollection','metadata':{'count':len(items)},'features':items}).encode()


def event(eid='fixture-id',mag=5.4):
    return {'id':eid,'type':'Feature','properties':{'mag':mag,'type':'earthquake','time':1},'geometry':None}


class CollectorTest(unittest.TestCase):
    def setUp(self):
        self.db=open_db(':memory:')
    def tearDown(self):
        self.db.close()
    def ingest(self, body, source='USGS', status=200):
        return ingest(self.db,source,'https://example.invalid',body,status,'2026-12-15T00:00:00Z')
    def test_idempotent_update(self):
        self.assertEqual(self.ingest(raw(event()))['inserted'],1)
        self.assertEqual(self.ingest(raw(event()))['unchanged'],1)
        self.assertEqual(self.ingest(raw(event(mag=5.8)))['updated'],1)
        self.assertEqual(self.db.execute('select count(*) from revisions').fetchone()[0],2)
    def test_partial_counts(self):
        result=self.ingest(raw(event(),{'id':'bad'}))
        self.assertEqual((result['received'],result['inserted'],result['rejected'],result['status']),(2,1,1,'PARTIAL'))
    def test_invalid_not_empty(self):
        self.assertIsNone(self.ingest(b'<html>error</html>')['received'])
        self.assertEqual(self.ingest(b'',status=204)['received'],0)
    def test_count_mismatch(self):
        self.assertEqual(self.ingest(b'{"type":"FeatureCollection","metadata":{"count":5},"features":[]}')['status'],'PARSE_ERROR')
    def test_rss_low_magnitude_disaster_candidate(self):
        # Synthetic industrial accident; does not imply actual Serbia evidence.
        x=b'<rss><channel><item><guid>fixture-explosion</guid><title>Industrial accident</title></item></channel></rss>'
        self.assertEqual(self.ingest(x,'RSS_TEST')['inserted'],1)
        self.assertEqual(self.ingest(x,'RSS_TEST')['unchanged'],1)
    def test_impact_missing(self):
        self.assertIsNone(impact()['H_lower_bound'])
        self.assertTrue(impact(deaths=5)['threshold_met'])
        self.assertFalse(impact(deaths=1)['complete'])
    def test_separate_source_ids(self):
        self.ingest(raw(event()))
        self.ingest(raw(event()),'EMSC')
        self.assertEqual(self.db.execute('select count(*) from events').fetchone()[0],2)

if __name__=='__main__':
    unittest.main()

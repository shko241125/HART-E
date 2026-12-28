from engine import *
import unittest,tempfile
class Check(unittest.TestCase):
 def test_gate(self):
  r=['']*61
  r[7],r[17],r[28],r[59],r[1],r[60]='AAA','BBB','19','20240101000000','20240101','https://test.org/report'
  self.assertEqual(evidence(r)[0],'AAA-BBB')
  for i,val in [(7,'BBB'),(28,'13'),(1,'20240102'),(60,'https://test.org/may-start')]:
   copy=r.copy(); copy[i]=val
   self.assertIsNone(evidence(copy))
 def test_restart(self):
  with tempfile.TemporaryDirectory() as d:
   pol=[1,2,0,None]
   x=dict(window=1,k=2,share=1,pair='AAA-BBB',t='20240101000000')
   for time,count in [('20240101000000',1),('20240101000000',1),('20240101010000',1),('20240103000000',2)]:
    db=sqlite3.connect(d+'/test.db')
    self.assertEqual(len(run([dict(x,t=time)],pol,db)),count)
    db.close()
 def test_copy(self):
  by={'AAA-BBB':[('a','slug','u','1','19'),('b','slug','v','2','19'),('a','different','w','3','19')]}
  sample=list(observe([('20240101000000',3,{'u','v','w'},by)],1))[0]
  self.assertEqual(sample['k'],1)
  self.assertIsNone(sample['z'])
 def test_bad_archive(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d,'20240101000000.export.CSV.zip')
   with zipfile.ZipFile(path,'w') as z:z.writestr(path.stem,'bad')
   with self.assertRaises(ValueError):list(read_file(path))
 def test_missing(self):
  from sensors import evaluate
  self.assertIsNone(evaluate({})['review'])
  self.assertTrue(evaluate({'geo_review':True})['review'])
  self.assertTrue(evaluate({'impact':{'displaced':1200}})['review'])
 def test_traffic(self):
  from sensors import evaluate
  b=dict(x=110,baseline=[100]*8,representative=100,resolution=.1)
  self.assertTrue(evaluate({'bins':[b,b]})['A'])
  self.assertFalse(evaluate({'bins':[b,dict(b,x=90)]})['A'])
  self.assertIsNone(evaluate({'bins':[dict(b,baseline=[])]})['A'])
 def test_future(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d,'20240101000000.export.CSV.zip')
   row=['']*61;row[59]='20240101001500'
   with zipfile.ZipFile(path,'w') as z:z.writestr(path.stem,'\t'.join(row))
   with self.assertRaises(ValueError):list(read_file(path))

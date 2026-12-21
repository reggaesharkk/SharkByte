import tempfile
import unittest
import random
import shutil
import numpy as np
from benchmarks.sb_quantum_benchmark.scientific_assurance import (WideEngine,WideRequest,pack_values,structured_produce,structured_verify)
from benchmarks.sb_quantum_benchmark.certified_support import certify,verify
from benchmarks.sb_quantum_benchmark.sparse_backend import Circuit

@unittest.skipUnless(shutil.which('g++'),'optional C++ compiler')
class WideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.engine=WideEngine(cls.temp.name)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def test_wide_boundaries_receipts(self):
        E=self.engine
        for bits in (128,256):
            lo=-(1<<(bits-1));hi=(1<<(bits-1))-1
            for a,b in [([lo],[lo]),([lo],[hi]),([hi],[hi]),([lo,lo],[hi,-hi]),([lo,hi],[hi,lo])]:
                req=WideRequest(bits,len(a),1,pack_values(a,bits),pack_values(b,bits))
                out=E.certified(req);self.assertEqual(req.decode(out),[sum(x*y for x,y in zip(a,b))])
                receipt=E.receipt(req,out);self.assertTrue(E.verify_receipt(req,out,receipt))
                self.assertFalse(E.verify_receipt(req,out,{**receipt,'policy_authorized':True}))
                self.assertFalse(E.verify_receipt(req,out[:-1],receipt))
                self.assertFalse(E.verify_receipt(req,out,{**receipt,'certificate_valid':object()}))
                other=WideRequest(bits,len(a),1,pack_values([0]*len(a),bits),req.right)
                self.assertFalse(E.verify_receipt(other,out,receipt))
                bad=bytes([out[0]^1])+out[1:];self.assertFalse(E.verify(req,bad));self.assertEqual(E.recover(req,bad),(out,True))
    def test_random_batch(self):
        E=self.engine
        for bits in (128,256):
            rng=random.Random(bits);a=[rng.randrange(-(1<<(bits-1)),1<<(bits-1)) for _ in range(128)]
            b=[rng.randrange(-(1<<(bits-1)),1<<(bits-1)) for _ in range(128)]
            req=WideRequest(bits,32,4,pack_values(a,bits),pack_values(b,bits))
            out=E.certified(req)
            self.assertEqual(req.decode(out),[sum(x*y for x,y in zip(a[j:j+32],b[j:j+32])) for j in range(0,128,32)])

class StructuredBridge(unittest.TestCase):
    def test_public_api(self):
        n,h=12,7;g=[('x',2,0),('cx',2,9),('z',9,0),('cx',0,10),('x',11,0),('z',4,0)]
        circ=Circuit(n,tuple((op,q,t) if op=='cx' else (op,q) for op,q,t in g),'scientific assurance bridge')
        initial={i:1+0j for i in range(1<<h)}
        result=certify(circ,initial,'1e-8',support_cap=1<<h,memory_budget_bytes=(1<<h)*2048,interval=1)
        self.assertEqual(result['status'],'PASS');self.assertEqual(verify(circ,initial,result['state'],result['certificate'],'1e-8')['status'],'PASS')
        out=structured_produce(n,h,g);self.assertTrue(structured_verify(n,h,g,out))
        self.assertEqual(dict(zip(out[0].tolist(),[complex(-1 if q==2 else 1) for q in out[1]])),result['state'])
        out[1][0]^=2;self.assertFalse(structured_verify(n,h,g,out))
    def test_unsupported_mixing(self):
        with self.assertRaises(ValueError):structured_produce(12,7,[('h',0,0)])
if __name__=='__main__':unittest.main()

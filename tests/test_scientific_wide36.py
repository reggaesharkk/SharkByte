import shutil
import tempfile
import random
import unittest
try:
    import numpy
except ImportError:
    raise unittest.SkipTest("optional scientific extension requires NumPy")
from benchmarks.sb_quantum_benchmark.scientific_wide36 import WideEngine, WideRequest, pack_values

@unittest.skipUnless(shutil.which("g++"), "optional C++ compiler")
class Wide36Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.engine=WideEngine(cls.tmp.name)
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def check_case(self,bits,a,b,batch=1):
        n=len(a)//batch
        req=WideRequest(bits,n,batch,pack_values(a,bits),pack_values(b,bits))
        ref=req.encode([sum(x*y for x,y in zip(a[j*n:(j+1)*n],b[j*n:(j+1)*n])) for j in range(batch)])
        for method in ("native","karatsuba","fused","independent"):
            self.assertEqual(self.engine.compute(req,method),ref,method)
        if self.engine.gmp:
            self.assertEqual(self.engine.compute(req,"gmp"),ref)
            self.assertEqual(self.engine.compute(req,"mpn"),ref)
        receipt=self.engine.receipt(req,ref)
        self.assertTrue(self.engine.verify_receipt(req,ref,receipt))
        corrupt=bytes([ref[0]^1])+ref[1:]
        self.assertFalse(self.engine.verify(req,corrupt))
        self.assertEqual(self.engine.recover(req,corrupt),(ref,True))
        self.assertFalse(self.engine.verify_receipt(req,ref,{**receipt,"policy_authorized":True}))

    def test_all_widths_edges(self):
        for bits in (128,256,512,1024,2048,4096):
            lo=-(1<<(bits-1));hi=(1<<(bits-1))-1
            for a,b in [([lo],[lo]),([lo],[hi]),([hi],[hi]),([0],[lo]),([lo,lo],[hi,-hi])]:
                self.check_case(bits,a,b)

    def test_dense_and_low_magnitude_batch(self):
        for bits in (128,256,512,1024,2048,4096):
            for width in (bits,32):
                r=random.Random(bits+width)
                a=[r.randrange(-(1<<(width-1)),1<<(width-1)) for _ in range(64)]
                b=[r.randrange(-(1<<(width-1)),1<<(width-1)) for _ in range(64)]
                self.check_case(bits,a,b,4)

    def test_invalid_wire(self):
        with self.assertRaises(ValueError):WideRequest(8192,1,1,b"",b"")
        with self.assertRaises(ValueError):WideRequest(4096,1,1,b"\x00",b"\x00")

if __name__=="__main__":unittest.main()

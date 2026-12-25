import unittest
import numpy as np
from app.analysis import analyze_samples, feature_at, RATE, FEATURE_FPS

class AnalysisTests(unittest.TestCase):
    def test_silence_stays_silent(self):
        f=analyze_samples(np.zeros(RATE,dtype=np.float32))
        self.assertEqual(len(f["energy"]),FEATURE_FPS)
        self.assertEqual(max(f["energy"]),0)
        self.assertEqual(max(f["beat"]),0)
        self.assertEqual(np.max(f["bands"]),0)
        self.assertEqual(np.max(np.abs(f["wave"])),0)

    def test_transient_temporal_alignment(self):
        # Numerical test fixture, not a musical recording.
        x=np.zeros(RATE*2,dtype=np.float32)
        rng=np.random.default_rng(12)
        x[RATE//2:RATE*3//4]=rng.normal(0,.2,RATE//4)
        f=analyze_samples(x)
        self.assertLess(feature_at(f,.1)["energy"],.01)
        self.assertGreater(feature_at(f,.62)["energy"],.75)
        self.assertLess(feature_at(f,1.3)["energy"],.01)
        self.assertGreater(max(f["beat"][12:22]),.5)

    def test_features_clamp_at_bounds(self):
        f=analyze_samples(np.zeros(RATE,dtype=np.float32))
        self.assertEqual(feature_at(f,-1),feature_at(f,10000))

if __name__=="__main__":
    unittest.main()

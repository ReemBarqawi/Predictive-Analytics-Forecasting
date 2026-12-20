"""
Other-lines claims pattern: a department's own triangle blended with the pooled one (pipeline/lines_development.py).

    .venv/Scripts/python.exe -m unittest tests.test_lines_development -v
"""
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import lines_development as D  # noqa: E402


class Blend(unittest.TestCase):
    idx = pd.period_range("2024Q1", "2024Q4", freq="Q")

    def test_steady_difference_keeps_own(self):
        own = pd.Series([1.0, 0.9, 0.6, 0.3], index=self.idx)
        pooled = pd.Series([1.0, 0.8, 0.5, 0.2], index=self.idx)
        share, _ = D._blend(own, pd.Series(0.001, index=self.idx), pooled)
        self.assertAlmostEqual(share.iloc[1], 0.9, places=3)      # difference far above its noise: own

    def test_noisy_difference_takes_pooled(self):
        own = pd.Series([1.0, 0.9, 0.6, 0.3], index=self.idx)
        pooled = pd.Series([1.0, 0.8, 0.5, 0.2], index=self.idx)
        share, _ = D._blend(own, pd.Series(1.0, index=self.idx), pooled)
        self.assertAlmostEqual(share.iloc[1], 0.8, places=1)      # noise far above the difference: pooled
        self.assertEqual(share.iloc[0], 1.0)                      # no difference: unchanged

    def test_missing_own_quarters_take_pooled(self):
        own = pd.Series([0.6, 0.3], index=self.idx[2:])
        pooled = pd.Series([1.0, 0.8, 0.5, 0.2], index=self.idx)
        share, _ = D._blend(own, pd.Series(0.0, index=self.idx[2:]), pooled)
        self.assertEqual(share.iloc[:2].tolist(), [1.0, 0.8])
        self.assertEqual(share.iloc[2:].round(6).tolist(), [0.6, 0.3])


if __name__ == "__main__":
    unittest.main()

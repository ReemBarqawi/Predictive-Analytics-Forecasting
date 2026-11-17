"""
Plan H4 challengers (pipeline/challengers.py): glum and LightGBM fit, score, and respect exposure.

    .venv/Scripts/python.exe -m unittest tests.test_challengers -v
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import challengers as C  # noqa: E402

FEATURES = ["ZONE", "BAND"]


def book(n=6000, seed=3):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"ZONE": rng.choice(["north", "south", "east"], n, p=[0.5, 0.3, 0.2]),
                       "BAND": rng.choice(["low", "high"], n)})
    years = rng.uniform(0.2, 1.0, n)
    rate = 0.1 * np.where(df["ZONE"] == "east", 2.0, 1.0) * np.where(df["BAND"] == "high", 1.5, 1.0)
    count = rng.poisson(rate * years)
    cost = rng.gamma(2.0, 5000 * np.where(df["BAND"] == "high", 1.4, 1.0) / 2.0)
    return df, years, count, cost


class Challengers(unittest.TestCase):
    def check(self, kind):
        df, years, count, cost = book()
        f = C.fit_frequency(kind, df, FEATURES, [], count.astype(float), years)
        s = C.fit_severity(kind, df, FEATURES, [], cost)
        new = pd.DataFrame({"ZONE": ["east", "north", "west"], "BAND": ["high", "low", "low"]})   # "west" unseen
        one = C.predict_count(f, new, FEATURES, np.ones(3))
        two = C.predict_count(f, new, FEATURES, np.full(3, 2.0))
        np.testing.assert_allclose(two, 2 * one, rtol=1e-9)          # exposure is an offset, not a feature
        self.assertTrue(np.isfinite(one).all() and (one > 0).all())
        self.assertGreater(one[0], one[1])                             # east-high riskier than north-low
        sev = C.predict_severity(s, new, FEATURES)
        self.assertTrue(np.isfinite(sev).all() and (sev > 0).all())
        self.assertGreater(sev[0], sev[1])                             # high band costs more
        self.assertTrue(C.describe(f))

    def test_glum(self):
        self.check("glum")

    def test_lightgbm(self):
        self.check("lightgbm")


if __name__ == "__main__":
    unittest.main()

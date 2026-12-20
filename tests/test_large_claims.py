"""
Large-claim rules (pipeline/large_claims.py).

    .venv/Scripts/python.exe -m unittest tests.test_large_claims -v
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import large_claims as L  # noqa: E402


def setting(**kw):
    return mock.patch.object(L, "cfg", lambda: {**L.DEFAULTS, **kw})


def caps(amounts, years, line=None, base=0.99, window=0):
    a = pd.Series(amounts, dtype=float)
    ln = pd.Series(line if line is not None else ["A"] * len(a))
    return L.claim_caps(a, ln, pd.Series("P", index=a.index), pd.Series(years), base, window)


class Caps(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(1)
        self.a = list(rng.gamma(2, 500, 400))
        self.y = [2020] * 200 + [2021] * 200

    def test_a_huge_claim_never_sets_its_own_cap(self):
        with setting():
            before = caps(self.a + [1000.0], self.y + [2022]).iloc[-1]
            after = caps(self.a + [1e8], self.y + [2022]).iloc[-1]
        self.assertEqual(before, after)

    def test_later_claims_do_not_change_earlier_caps(self):
        with setting():
            short = caps(self.a, self.y)
            long = caps(self.a + [1e8] * 50, self.y + [2023] * 50)
        self.assertTrue(np.allclose(short[200:], long[200:400]))

    def test_thin_line_takes_parents_cap_and_no_history_means_no_cap(self):
        with setting():
            c = caps(self.a + [5.0, 9e6], self.y + [2021, 2022], ["A"] * 400 + ["B"] * 2)
            none = caps([5.0, 9e6], [2021, 2022])
        # the parent's earlier claims: both lines, accident years before 2022
        self.assertAlmostEqual(c.iloc[-1], float(np.quantile(self.a + [5.0], min(0.99, 1 - 5 / 401))), places=6)
        self.assertTrue(none.isna().all())
        self.assertEqual(L.above(pd.Series([5.0, 9e6]), none).sum(), 0.0)

    def test_few_claims_lower_the_quantile_but_keep_min_above(self):
        with setting(min_above=5):
            a = list(range(1, 101))
            c = caps(a + [1.0], [2020] * 100 + [2021]).iloc[-1]
        self.assertEqual(sum(x > c for x in a), 5)


class Spread(unittest.TestCase):
    def setUp(self):
        self.d = pd.DataFrame({"LINE": ["A"] * 8 + ["B"] * 8, "POLICY_YEAR": list(range(2018, 2026)) * 2,
                               "EXPOSED": [100.0, 200.0, 50.0, 100.0, 100.0, 80.0, 60.0, 5.0] * 2,
                               "EXCESS": [0, 7, 0, 90, 0, 0, 500, 1.0] + [0.0] * 8})

    def test_every_period_of_a_line_balances(self):
        with setting(spread_years=5):
            r = L.spread(self.d, "LINE", 2024)
        new, a = r["POLICY_YEAR"] >= 2020, r["LINE"] == "A"
        for p in (new, ~new):
            self.assertAlmostEqual(r.loc[a & p, "SPREAD"].sum(), r.loc[a & p, "EXCESS"].sum())
        self.assertEqual(r.loc[~a, "SPREAD"].sum(), 0.0)                   # nothing removed, nothing charged

    def test_all_years_own_period_and_setting(self):
        with setting(spread_years=5, spread={"A": 0}):
            r = L.spread(self.d, "LINE", 2024)
            self.assertEqual(r.loc[r["LINE"] == "A", "RATE"].nunique(), 1)
            self.assertAlmostEqual(r["SPREAD"].sum(), r["EXCESS"].sum())
        with setting(allowance={"B": 0.2}):
            r = L.spread(self.d, "LINE", 2024)
            self.assertAlmostEqual(r.loc[r["LINE"] == "B", "SPREAD"].iloc[0], 20.0)

    def test_paid_part_balances_and_never_passes_the_spread(self):
        with setting():
            r = L.spread(self.d.assign(PAID=self.d["EXCESS"] * ([0.5, 0.2] * 8)), "LINE", 2024)
        self.assertAlmostEqual(r["PAID_SPREAD"].sum(), r["PAID"].sum())
        self.assertTrue((r["PAID_SPREAD"] <= r["SPREAD"] + 1e-9).all())

    def test_no_premium_stays_in_its_year(self):
        with setting():
            r = L.spread(pd.DataFrame({"LINE": "A", "POLICY_YEAR": [2023, 2024], "EXPOSED": 0.0, "EXCESS": [3.0, 0.0]}), "LINE", 2024)
        self.assertEqual(r["SPREAD"].tolist(), [3.0, 0.0])


class ListAndCheck(unittest.TestCase):
    def test_flags(self):
        c = pd.DataFrame({"CLM_NO": [1, 2, 3], "POLICY_YEAR": [2018, 2024, 2024], "AMOUNT": [200.0, 200.0, 50.0],
                          "ACC_DATE": pd.to_datetime(["2018-01-01", "2024-06-01", "2024-06-01"]), "TOTAL_PAID": [10.0, 0.0, 50.0]})
        with setting():
            o = L.claim_list(c, "AMOUNT", pd.Series(["A"] * 3), pd.Series([100.0] * 3), "2025-01-18",
                             pd.Series([500.0, 150.0, 500.0])).set_index("CLM_NO")
        self.assertEqual(list(o.index.sort_values()), [1, 2])
        self.assertEqual(o.at[1, "CHECK"], "open too long")
        self.assertEqual(o.at[2, "CHECK"], "over the sum insured")
        self.assertEqual(o.at[2, "STATUS"], "Open, nothing paid")

    def test_share_limit(self):
        d = pd.DataFrame({"L": ["A", "B"], "POLICY_YEAR": 2024, "RECORDED": [100.0, 100.0], "EXCESS": [90.0, 5.0], "SPREAD": 0.0})
        with setting(warn_share=0.25):
            self.assertEqual(L.share_check(d, "L")["OVER_LIMIT"].tolist(), [True, False])

    def test_share_unusual_for_the_line(self):
        # line A always ~60% large (normal for it); line B ~5% with one year at 30%
        d = pd.DataFrame({"L": ["A"] * 5 + ["B"] * 5, "POLICY_YEAR": list(range(2020, 2025)) * 2,
                          "RECORDED": 100.0, "EXCESS": [60.0, 50.0, 68.0, 55.0, 64.0, 5.0, 4.0, 6.0, 5.0, 30.0], "SPREAD": 0.0})
        with setting():
            o = L.share_check(d, "L")
        self.assertEqual(o["OVER_LIMIT"].tolist(), [False] * 9 + [True])

    def test_share_too_few_years_not_measured(self):
        d = pd.DataFrame({"L": "A", "POLICY_YEAR": [2023, 2024, 2025], "RECORDED": 100.0, "EXCESS": [5.0, 5.0, 90.0]})
        with setting():
            o = L.share_check(d, "L")
        self.assertTrue(o["LIMIT"].isna().all())
        self.assertFalse(o["OVER_LIMIT"].any())


if __name__ == "__main__":
    unittest.main()

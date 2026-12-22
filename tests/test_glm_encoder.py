"""
The shared GLM encoder (pipeline/glm_encoder.py, plan H10): what a model is trained on is what it is scored on.
Standard library only:

    .venv/Scripts/python.exe -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import glm_encoder as E  # noqa: E402


def frame(n_a=40, n_b=35, n_rare=3, n_missing=31):
    return pd.DataFrame({"ZONE": ["A"] * n_a + ["B"] * n_b + ["R"] * n_rare + [None] * n_missing,
                         "BAND": (["low", "high"] * 60)[: n_a + n_b + n_rare + n_missing]})


class Encoder(unittest.TestCase):
    def test_levels_without_a_claim_and_missing_levels(self):
        """A12: no count is typed. A level with a claim keeps its column however thin; one without a claim goes to
        "Other"; a level, "Other" or "Unknown" without a claim prices as the reference level, like an unseen one."""
        df = frame()
        claims = np.r_[np.ones(40), np.ones(35), [1, 0, 0], np.zeros(31)]          # R: one claim; Unknown: none
        X, meta = E.fit(df, ["ZONE", "BAND"], claims=claims)
        zone = meta["category_maps"]["ZONE"]
        self.assertEqual(set(zone["kept"]), {"A", "B", "R"})                # R (3 rows, 1 claim) keeps its level
        self.assertEqual(zone["as_reference"], ["Unknown"])                 # missing, no claim: priced as reference
        scored = E.transform(pd.DataFrame({"ZONE": ["R", None, "new", "A"], "BAND": ["low"] * 4}), meta)
        self.assertEqual(list(scored.columns), meta["columns"])
        self.assertEqual(scored.loc[2].tolist(), scored.loc[1].tolist())   # unseen = no-claim level = reference
        self.assertEqual(int(scored.loc[0, "ZONE_R"]), 1)

    def test_without_claims_every_level_seen_is_kept(self):
        X, meta = E.fit(frame(), ["ZONE", "BAND"])
        self.assertEqual(set(meta["category_maps"]["ZONE"]["kept"]), {"A", "B", "R", "Unknown"})

    def test_fit_and_score_give_the_same_matrix(self):
        df = frame()
        X, meta = E.fit(df, ["ZONE", "BAND"])
        pd.testing.assert_frame_equal(X, E.transform(df, meta))

    def test_numbers_and_text_are_the_same_level(self):
        """A factor holding only numbers reads as integers on one side and text on the other: same columns."""
        df = pd.DataFrame({"CLAIMS": [0] * 40 + [1] * 40, "T": ["x"] * 80})
        X, meta = E.fit(df, ["CLAIMS", "T"])
        as_text = E.transform(pd.DataFrame({"CLAIMS": ["0"] * 40 + ["1"] * 40, "T": ["x"] * 80}), meta)
        pd.testing.assert_frame_equal(X, as_text)
        self.assertEqual(int(X.sum().sum()), 40)                       # the "1" column is set, not "Other"

    def test_models_saved_before_h10_still_score(self):
        """An old encoder_meta with integer levels scores text input as those levels."""
        meta = {"category_maps": {"CLAIMS": {"kept": [0, 1], "threshold": 30}}, "columns": ["CLAIMS_1"]}
        X = E.transform(pd.DataFrame({"CLAIMS": ["1", "0", 1, None]}), meta)
        self.assertEqual(X["CLAIMS_1"].tolist(), [1, 0, 1, 0])

    def test_identical_columns_are_dropped(self):
        """Two factors 'Unknown' on the same rows give identical dummies; only one is kept."""
        df = pd.DataFrame({"V1": [None] * 40 + ["a"] * 40, "V2": [None] * 40 + ["b"] * 40})
        X, meta = E.fit(df, ["V1", "V2"])
        self.assertEqual(X.shape[1], 1)
        self.assertFalse(np.isnan(X.to_numpy()).any())

    def test_reference_is_the_commonest_level(self):
        """Plan H4: no column for the level with the most rows (B here), not the alphabetical first (A)."""
        df = pd.DataFrame({"ZONE": ["A"] * 40 + ["B"] * 90 + ["C"] * 50})
        X, meta = E.fit(df, ["ZONE"])
        self.assertEqual(meta["category_maps"]["ZONE"]["reference"], "B")
        self.assertEqual(list(X.columns), ["ZONE_A", "ZONE_C"])

    def test_interaction_fit_and_score_agree_and_rare_pairs_go(self):
        rng = np.random.default_rng(1)
        df = pd.DataFrame({"T": rng.choice(["tp", "comp"], 600), "B": rng.choice(["low", "mid", "high"], 600)})
        df.loc[:9, ["T", "B"]] = ["x", "low"]           # level x: 10 rows, no claim -> Other -> priced as reference
        claims = np.r_[np.zeros(10), rng.poisson(0.5, 590)]
        X, meta = E.fit(df, ["T", "B"], interactions=[["T", "B"]], claims=claims)
        pd.testing.assert_frame_equal(X, E.transform(df, meta))
        crosses = [c for c in X.columns if E.SEP in c]
        self.assertTrue(crosses)
        self.assertTrue((X[crosses].mul(claims, axis=0).sum() > 0).all())   # every pair kept has a claim
        self.assertFalse(any("Other" in c or "_x" in c for c in X.columns))

    def test_reference_does_not_change_predictions(self):
        """An unpenalised GLM predicts the same whichever level is the reference."""
        import statsmodels.api as sm
        rng = np.random.default_rng(2)
        df = pd.DataFrame({"Z": rng.choice(["a", "b", "c"], 2000, p=[0.1, 0.6, 0.3]),
                           "T": rng.choice(["tp", "comp"], 2000)})
        y = rng.poisson(np.where(df["Z"] == "a", 0.3, 0.1) * np.where(df["T"] == "tp", 1.5, 1.0))
        X, meta = E.fit(df, ["Z", "T"])
        old = pd.get_dummies(df[["Z", "T"]], drop_first=True, dtype=int)          # the former coding
        p_new = sm.GLM(y, sm.add_constant(X), family=sm.families.Poisson()).fit().predict(sm.add_constant(X))
        p_old = sm.GLM(y, sm.add_constant(old), family=sm.families.Poisson()).fit().predict(sm.add_constant(old))
        np.testing.assert_allclose(p_new, p_old, rtol=1e-8)

    def test_meta_saved_before_h4_scores_as_saved(self):
        """No reference or interactions in an older meta: its own columns (first level dropped) are used."""
        meta = {"category_maps": {"Z": {"kept": ["a", "b"], "threshold": 30}}, "columns": ["Z_b"]}
        X = E.transform(pd.DataFrame({"Z": ["a", "b", None]}), meta)
        self.assertEqual(X["Z_b"].tolist(), [0, 1, 0])

    def test_missing_training_column_is_zero(self):
        X, meta = E.fit(frame(), ["ZONE", "BAND"])
        scored = E.transform(pd.DataFrame({"ZONE": ["A"], "BAND": ["low"]}), meta)
        self.assertEqual(list(scored.columns), meta["columns"])
        self.assertTrue((scored.to_numpy() >= 0).all())


class Shrinkage(unittest.TestCase):
    """Item 4 findings 1 and 2 (2026-12-21): the 12-17 severity source factor, Brokers measured at z = -9.2 next to
    an imprecise Agent level, was shrunk to x1.00 and its table still showed z = -9.2."""
    def _shrunk(self, beta, se):
        import types
        idx = ["const"] + list(beta)
        res = types.SimpleNamespace(params=pd.Series([0.0] + list(beta.values()), index=idx),
                                    bse=pd.Series([0.01] + list(se.values()), index=idx))
        meta = {"levels": "data", "category_maps": {"SOURCE": {}}}
        X = pd.DataFrame([[1.0] + [0.0] * len(beta)], columns=idx)
        E.shrink(res, meta, X, [1.0])
        return res, meta

    def test_a_precise_level_keeps_its_effect_next_to_an_imprecise_one(self):
        res, _ = self._shrunk({"SOURCE_Brokers": -0.0916, "SOURCE_Agent": -0.145},
                              {"SOURCE_Brokers": 0.0099, "SOURCE_Agent": 0.248})
        self.assertGreater(res.params["SOURCE_Brokers"] / -0.0916, 0.95)
        self.assertLess(abs(res.params["SOURCE_Agent"]), 0.145 * 0.2)

    def test_noise_alone_is_shrunk_to_nothing(self):
        res, _ = self._shrunk({"SOURCE_A": 0.01, "SOURCE_B": -0.01}, {"SOURCE_A": 0.05, "SOURCE_B": 0.05})
        self.assertEqual(float(res.params["SOURCE_A"]), 0.0)

    def test_table_z_is_of_the_shrunk_coefficient(self):
        res, meta = self._shrunk({"SOURCE_A": 0.01, "SOURCE_B": -0.01}, {"SOURCE_A": 0.05, "SOURCE_B": 0.05})
        t = E.inference(res, meta)
        self.assertEqual(t.loc["SOURCE_A", "z"], 0.0)
        self.assertEqual(t.loc["SOURCE_A", "p_value"], 1.0)


if __name__ == "__main__":
    unittest.main()

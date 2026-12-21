import json
from pathlib import Path
import unittest
from catboost import CatBoostClassifier
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

OUT = Path(__file__).resolve().parent / "results"


class CreditTests(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((OUT / "metrics.json").read_text())
        self.ref = pd.read_csv(OUT / "reference.csv", index_col="row_id")
        self.cur = pd.read_csv(OUT / "current.csv", index_col="row_id")

    def test_shift(self):
        self.assertTrue((self.cur.age == self.ref.loc[self.cur.index].age + 5).all())
        self.assertLess(self.cur.risk.mean(), self.ref.risk.mean())
        for key in ["age", "risk"]:
            self.assertTrue(self.m["drift"][key]["drift_detected"])
            self.assertGreater(self.m["drift"][key]["drift_score"], .2)

    def test_model_and_groups(self):
        model = CatBoostClassifier().load_model(str(OUT / "model.cbm"))
        self.assertFalse(set(["status", "risk", "sex"]) & set(model.feature_names_))
        for name, data in [("reference", self.ref), ("current", self.cur)]:
            pred = model.predict(data[self.m["features"]])
            self.assertTrue(np.array_equal(pred, data.prediction))
            self.assertAlmostEqual(f1_score(data.risk, pred), self.m[name]["f1"])
            recall = {}
            for k, g in data.groupby("sex"):
                recall[k] = g[g.risk == 1].prediction.mean()
                self.assertAlmostEqual(recall[k], self.m[name]["groups"][k]["recall"])
            self.assertAlmostEqual(abs(recall["female"]-recall["male"]), self.m[name]["absolute_gaps"]["recall"])

    def test_alert(self):
        run = json.loads((OUT / "prometheus.json").read_text())
        self.assertEqual([x["state"] for x in run["history"]], ["inactive", "pending", "firing"])
        self.assertLess(run["history"][-1]["current"], self.m["alert_threshold"])
        self.assertAlmostEqual(run["history"][-1]["current"], self.m["current"]["f1"])


if __name__ == "__main__":
    unittest.main()

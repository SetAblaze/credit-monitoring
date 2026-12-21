"""Reproducible, labelled-window monitoring demo for UCI German Credit."""
import json
from pathlib import Path

import pandas as pd
from catboost import CatBoostClassifier
from evidently import ColumnMapping
from evidently.metrics import ColumnDriftMetric
from evidently.report import Report
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
SEED = 42
COLUMNS = """checking duration history purpose amount savings employment installment
status guarantor residence property age other_loans housing credits job dependents
telephone foreign_worker risk""".split()


def dataset():
    df = pd.read_csv(ROOT / "data/german.data", sep=r"\s+", names=COLUMNS)
    df["sex"] = df.pop("status").map(
        {"A91": "male", "A92": "female", "A93": "male", "A94": "male", "A95": "female"}
    )
    assert not df.isna().any().any() and set(df.risk) == {1, 2}
    df.risk -= 1  # 1 is the adverse event, originally coded 2.
    return df


def window_stats(frame):
    tn, fp, fn, tp = map(int, confusion_matrix(frame.risk, frame.prediction, labels=[0, 1]).ravel())
    def ratio(a, b):
        return a / b if b else None
    return dict(n=len(frame), positives=tp+fn, mean_age=float(frame.age.mean()),
                risk_rate=float(frame.risk.mean()), flagged=float(frame.prediction.mean()),
                tn=tn, fp=fp, fn=fn, tp=tp, precision=ratio(tp, tp+fp),
                recall=ratio(tp, tp+fn), fpr=ratio(fp, fp+tn),
                f1=float(f1_score(frame.risk, frame.prediction, zero_division=0)))


def fairness(frame):
    groups = {k: window_stats(g) for k, g in frame.groupby("sex")}
    a, b = groups["female"], groups["male"]
    gaps = {k: abs(a[k]-b[k]) if None not in [a[k], b[k]] else None
            for k in ("flagged", "recall", "fpr", "f1")}
    return dict(groups=groups, absolute_gaps=gaps)


def main():
    OUT.mkdir(exist_ok=True)
    data = dataset()
    train, ref = train_test_split(data, stratify=data.risk, test_size=0.30, random_state=SEED)
    # Контролируемая симуляция на тех же заявках. Повторных копий внутри окна нет.
    cur = pd.concat([ref[ref.risk == 0], ref[ref.risk == 1].sample(24, random_state=SEED)]).copy()
    cur["age"] += 5
    assert (cur.age - ref.loc[cur.index, "age"] == 5).all()
    features = [c for c in data if c not in ("sex", "risk")]
    model = CatBoostClassifier(iterations=200, depth=5, learning_rate=0.06,
                               auto_class_weights="Balanced", random_seed=SEED, thread_count=2,
                               allow_writing_files=False, verbose=False)
    model.fit(train[features], train.risk,
              cat_features=list(train[features].select_dtypes("object")))
    model.save_model(str(OUT / "model.cbm"))
    summary = {"train": len(train), "features": features, "drift": {}}
    rows = []
    for label, frame in [("reference", ref), ("current", cur)]:
        frame["prediction"] = model.predict(frame[features]).astype(int)
        fair = fairness(frame)
        summary[label] = {**window_stats(frame), **fair}
        rows.extend({"window": label, "sex": sex, **stats} for sex, stats in fair["groups"].items())
        frame.to_csv(OUT / f"{label}.csv", index_label="row_id")
    pd.DataFrame(rows).to_csv(OUT / "fairness.csv", index=False, float_format="%.6f")
    # PSI measures the magnitude of the shift. No independence assumption for a p-value.
    report = Report(metrics=[ColumnDriftMetric(column_name=c, stattest="psi", stattest_threshold=0.2)
                             for c in ("age", "risk")])
    report.run(reference_data=ref[["age", "risk"]], current_data=cur[["age", "risk"]],
               column_mapping=ColumnMapping(target=None, prediction=None, numerical_features=["age"],
                                            categorical_features=["risk"]))
    report.save_html(str(OUT / "evidently.html"))
    for metric in report.as_dict()["metrics"]:
        item = metric["result"]
        summary["drift"][item["column_name"]] = {
            k: item[k] for k in ("stattest_name", "drift_score", "stattest_threshold", "drift_detected")
        }
    summary["alert_threshold"] = 0.8 * summary["reference"]["f1"]
    text = json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False)
    (OUT / "metrics.json").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()

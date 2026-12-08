"""Step 6b - calibrate the severity model so the dashboard can show real probabilities.

06_severity_model.py trains with class weights (fatal collisions are 1.4% of the data), which is
right for ranking but inflates the scores: a raw "fatal 0.40" does not mean 40%. Here we keep the
same features and settings but split the years in three, so nothing is judged on data it has seen:

    2015-2021  train the gradient-boosting model
    2022       fit the calibration (Platt scaling: a logistic curve on the logit of each score)
    2023-2025  test: are the calibrated probabilities right?

Two scores are calibrated: P(serious or fatal) and P(fatal). Calibration is monotone, so the ranking
(and the AUC) does not change; only the scale does.

Label drift warning (see the README): the serious-or-fatal share rises from year to year because of the
police reporting-system change, so a calibration fitted on 2022 is expected to under-predict 2023-2025
somewhat. The per-year table below shows by how much; that is a finding, not a bug.

Output: data/processed/severity_calibration.joblib (model + curves, read by the API)
        reports/severity_calibration.json         (shown on the Method page)
Run (repo root):  python pipeline/06b_calibrate.py
"""
import importlib
import json
import sys
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

from config import ROOT, PROCESSED, TEST_FROM_YEAR
from hotspot_utils import fail_if

sev = importlib.import_module("06_severity_model")      # reuse load() and make_pipeline()
CALIBRATION_YEAR = TEST_FROM_YEAR - 1
N_BINS = 10
EPS = 1e-6


def logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def platt(score, y) -> dict:
    lr = LogisticRegression(C=1e6).fit(logit(score).reshape(-1, 1), y)
    return {"a": float(lr.coef_[0, 0]), "b": float(lr.intercept_[0])}


def apply(curve: dict, score):
    return 1 / (1 + np.exp(-(curve["a"] * logit(score) + curve["b"])))


def reliability(p, y) -> tuple[list, float]:
    """Bins of equal size by predicted probability: mean predicted vs observed rate, and the ECE."""
    order = np.argsort(p, kind="stable")
    bins, ece = [], 0.0
    for idx in np.array_split(order, N_BINS):
        mp, obs = float(p[idx].mean()), float(y[idx].mean())
        bins.append({"predicted": round(mp, 5), "observed": round(obs, 5), "n": int(len(idx))})
        ece += len(idx) / len(p) * abs(mp - obs)
    return bins, float(ece)


def main() -> int:
    t0 = time.time()
    df, cat, num = sev.load()
    feats = cat + num
    tr = df[df.accident_year < CALIBRATION_YEAR]
    ca = df[df.accident_year == CALIBRATION_YEAR]
    te = df[df.accident_year >= TEST_FROM_YEAR]
    print(f"train {tr.accident_year.min()}-{tr.accident_year.max()}: {len(tr):,} | calibrate {CALIBRATION_YEAR}: "
          f"{len(ca):,} | test {te.accident_year.min()}-{te.accident_year.max()}: {len(te):,}")

    pipe = sev.make_pipeline("hgb", cat, num).fit(tr[feats], tr[sev.TARGET].to_numpy())
    print(f"  model trained ({time.time() - t0:.0f}s)", flush=True)

    def raw(part):
        p = pipe.predict_proba(part[feats])
        return {"ksi": p[:, 0] + p[:, 1], "fatal": p[:, 0]}

    def truth(part):
        y = part[sev.TARGET].to_numpy()
        return {"ksi": (y <= 2).astype(int), "fatal": (y == 1).astype(int)}

    s_ca, y_ca, s_te, y_te = raw(ca), truth(ca), raw(te), truth(te)
    curves = {k: platt(s_ca[k], y_ca[k]) for k in ("ksi", "fatal")}

    report = {"train_years": f"{tr.accident_year.min()}-{tr.accident_year.max()}",
              "calibration_year": CALIBRATION_YEAR,
              "test_years": f"{te.accident_year.min()}-{te.accident_year.max()}",
              "method": "Platt scaling on the logit of each score, fitted on the calibration year",
              "curves": curves, "targets": {}, "per_year": []}
    for k, name in [("ksi", "Serious or fatal"), ("fatal", "Fatal")]:
        cal = apply(curves[k], s_te[k])
        bins, ece = reliability(cal, y_te[k])
        _, ece_raw = reliability(s_te[k], y_te[k])
        report["targets"][k] = {
            "name": name,
            "actual_rate": float(y_te[k].mean()),
            "mean_raw_score": float(s_te[k].mean()),
            "mean_calibrated": float(cal.mean()),
            "brier_raw": float(brier_score_loss(y_te[k], np.clip(s_te[k], 0, 1))),
            "brier_calibrated": float(brier_score_loss(y_te[k], cal)),
            "brier_constant": float(brier_score_loss(y_te[k], np.full(len(cal), y_ca[k].mean()))),
            "ece_raw": ece_raw, "ece_calibrated": ece,
            "auc": float(roc_auc_score(y_te[k], cal)),
            "reliability": bins,
        }
    for y in sorted(te.accident_year.unique()):
        m = (te.accident_year == y).to_numpy()
        report["per_year"].append({
            "year": int(y),
            "actual_ksi": float(y_te["ksi"][m].mean()), "predicted_ksi": float(apply(curves["ksi"], s_te["ksi"][m]).mean()),
            "actual_fatal": float(y_te["fatal"][m].mean()),
            "predicted_fatal": float(apply(curves["fatal"], s_te["fatal"][m]).mean())})

    joblib.dump({"pipeline": pipe, "features": feats, "curves": curves,
                 "years": {k: report[k] for k in ("train_years", "calibration_year", "test_years")}},
                PROCESSED / "severity_calibration.joblib")
    (ROOT / "reports" / "severity_calibration.json").write_text(json.dumps(report, indent=2))

    t = pd.DataFrame(report["targets"]).T.drop(columns=["reliability", "name"])
    print(t.astype(float).round(4).T.to_string())
    print(pd.DataFrame(report["per_year"]).set_index("year").round(4).to_string())
    print(f"done in {time.time() - t0:.0f}s -> data/processed/severity_calibration.joblib, "
          "reports/severity_calibration.json")

    g = report["targets"]
    return fail_if([msg for bad, msg in [
        (any(g[k]["brier_calibrated"] > g[k]["brier_raw"] for k in g), "calibration made the Brier score worse"),
        (any(g[k]["brier_calibrated"] > g[k]["brier_constant"] for k in g),
         "calibrated probabilities are worse than predicting the base rate"),
        (any(c["a"] <= 0 for c in curves.values()), "a calibration curve is decreasing"),
        (g["fatal"]["auc"] < 0.7, "fatal AUC dropped: check the train/calibrate/test split"),
    ] if bad])


if __name__ == "__main__":
    sys.exit(main())

"""Step 6 - severity model: predict accident_severity (1 fatal, 2 serious, 3 slight) from SCENE-ONLY information.

Rules from the README, all respected here:
  * casualty_severity / adjusted / enhanced severity are never used (target leakage)
  * encoding and scaling live INSIDE the sklearn Pipeline, fitted on the training years only
  * severity labels are not comparable across years (reporting systems changed): we evaluate on LATER
    years (time split) and show the per-year results, so the effect of label drift is visible

Scene-only = information a responder could know on arrival. Excluded on purpose:
  number_of_casualties, n_pedestrian_casualties, min/max_casualty_age, child_casualty, elderly_casualty
  (casualty-table outcomes, only known afterwards), accident_year (would let the model memorise the
  reporting era), and hotspot statistics (computed from all years, including the test years).
Switch USE_CASUALTY_FEATURES to True to see how much those 'afterwards' columns would add.

Run (repo root):  python pipeline/06_severity_model.py
"""
import json
import sys
import time

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, balanced_accuracy_score, classification_report,
                             confusion_matrix, f1_score, roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from hotspot_utils import fail_if
from config import ROOT, PROCESSED, MIN_YEAR, TEST_FROM_YEAR, parquet_path

USE_CASUALTY_FEATURES = False
TARGET = "accident_severity"
CATEGORICAL = ["road_type", "light_conditions", "weather_conditions", "road_surface_conditions",
               "urban_or_rural_area", "junction_detail", "speed_limit", "day_of_week", "season"]
NUMERIC = ["number_of_vehicles", "hour", "month", "is_weekend", "is_night", "is_rush_hour",
           "has_motorcycle", "has_bicycle", "has_hgv", "has_bus", "pedestrian_involved",
           "min_driver_age", "avg_vehicle_age", "young_driver"]
AFTERWARDS = ["number_of_casualties", "n_pedestrian_casualties", "min_casualty_age", "max_casualty_age",
              "child_casualty", "elderly_casualty"]
NAMES = {1: "Fatal", 2: "Serious", 3: "Slight"}
FIG, TAB = ROOT / "reports" / "figures", ROOT / "reports"


def load():
    num = NUMERIC + (AFTERWARDS if USE_CASUALTY_FEATURES else [])
    cols = ["accident_year", TARGET] + CATEGORICAL + num
    df = pd.read_parquet(parquet_path("features"), columns=cols)
    df = df[df.accident_year >= MIN_YEAR].reset_index(drop=True)
    # same cleaning as the EDA: -1 / unallocated codes and impossible ages become missing
    df["speed_limit"] = df.speed_limit.where(df.speed_limit > 0)
    df["urban_or_rural_area"] = df.urban_or_rural_area.where(df.urban_or_rural_area.isin([1, 2]))
    df["min_driver_age"] = df.min_driver_age.where(df.min_driver_age.between(10, 100))
    return df, CATEGORICAL, num


def make_pipeline(kind, cat, num):
    if kind == "logreg":      # needs one-hot + scaling
        pre = ColumnTransformer([
            ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")),
                              ("oh", OneHotEncoder(handle_unknown="ignore", min_frequency=200))]), cat),
            ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num)])
        model = LogisticRegression(max_iter=300, class_weight="balanced")
    else:                     # gradient boosting handles NaN natively; categories become ordinal codes
        pre = ColumnTransformer([
            ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan,
                                   encoded_missing_value=np.nan), cat),
            ("num", "passthrough", num)])
        model = HistGradientBoostingClassifier(
            categorical_features=list(range(len(cat))), class_weight="balanced", learning_rate=0.08,
            max_iter=250, max_leaf_nodes=48, min_samples_leaf=100, l2_regularization=1.0,
            early_stopping=True, validation_fraction=0.1, n_iter_no_change=15, random_state=42)
    return Pipeline([("prep", pre), ("model", model)])


def evaluate(name, pipe, X, y):
    proba = pipe.predict_proba(X)                      # columns = classes 1, 2, 3
    pred = pipe.classes_[proba.argmax(1)]
    ksi_score = proba[:, 0] + proba[:, 1]
    r = {"model": name,
         "macro_F1": f1_score(y, pred, average="macro"),
         "balanced_acc": balanced_accuracy_score(y, pred),
         "precision_fatal": ((pred == 1) & (y == 1)).sum() / max((pred == 1).sum(), 1),
         "recall_fatal": ((pred == 1) & (y == 1)).sum() / (y == 1).sum(),
         "recall_serious": ((pred == 2) & (y == 2)).sum() / (y == 2).sum(),
         "recall_slight": ((pred == 3) & (y == 3)).sum() / (y == 3).sum(),
         "AUC_serious_or_fatal": roc_auc_score((y <= 2).astype(int), ksi_score),
         "AUC_fatal": roc_auc_score((y == 1).astype(int), proba[:, 0]),
         "PR_AUC_fatal": average_precision_score((y == 1).astype(int), proba[:, 0])}
    return r, pred, proba


def main():
    t0 = time.time()
    TAB.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    df, cat, num = load()
    tr, te = df[df.accident_year < TEST_FROM_YEAR], df[df.accident_year >= TEST_FROM_YEAR]
    feats = cat + num
    Xtr, ytr, Xte, yte = tr[feats], tr[TARGET].to_numpy(), te[feats], te[TARGET].to_numpy()
    print(f"train {tr.accident_year.min()}-{tr.accident_year.max()}: {len(tr):,} | test {te.accident_year.min()}-{te.accident_year.max()}: {len(te):,}")
    print("features (%d, %s):" % (len(feats), "WITH casualty columns" if USE_CASUALTY_FEATURES else "scene-only"), feats)
    sh = lambda y: " / ".join(f"{NAMES[c]} {100 * (y == c).mean():.1f}%" for c in (3, 2, 1))
    print("label mix  train:", sh(ytr), "\n           test :", sh(yte), "   <- label drift")

    results, preds = [], {}
    # 1) baseline: always the most common class
    base = DummyClassifier(strategy="most_frequent").fit(Xtr, ytr)
    pb = base.predict(Xte)
    results.append({"model": "Baseline: always 'slight'", "macro_F1": f1_score(yte, pb, average="macro"),
                    "balanced_acc": balanced_accuracy_score(yte, pb), "precision_fatal": 0.0, "recall_fatal": 0.0, "recall_serious": 0.0,
                    "recall_slight": 1.0, "AUC_serious_or_fatal": 0.5, "AUC_fatal": 0.5,
                    "PR_AUC_fatal": float((yte == 1).mean())})
    # 2) logistic regression, 3) gradient boosting (class-weighted)
    for kind, name in [("logreg", "Logistic regression"), ("hgb", "Gradient boosting")]:
        pipe = make_pipeline(kind, cat, num).fit(Xtr, ytr)
        r, pred, proba = evaluate(name, pipe, Xte, yte)
        results.append(r); preds[name] = (pipe, pred, proba)
        print(f"  {name} done ({time.time() - t0:.0f}s)", flush=True)

    res = pd.DataFrame(results).set_index("model")
    print("\n=== TEST RESULTS (later, unseen years) ===")
    print(res.round(3).T.to_string())

    pipe, pred, proba = preds["Gradient boosting"]
    print("\nClassification report (gradient boosting):")
    print(classification_report(yte, pred, target_names=[NAMES[c] for c in pipe.classes_], digits=3))
    cm = confusion_matrix(yte, pred, labels=[1, 2, 3], normalize="true")

    # per-year view: does label drift show up?
    py = []
    for y in sorted(te.accident_year.unique()):
        m = (te.accident_year == y).to_numpy()
        py.append({"year": int(y), "actual_serious_or_fatal_%": 100 * (yte[m] <= 2).mean(),
                   "predicted_serious_or_fatal_%": 100 * (pred[m] <= 2).mean(),
                   "AUC_serious_or_fatal": roc_auc_score((yte[m] <= 2).astype(int), proba[m, 0] + proba[m, 1]),
                   "macro_F1": f1_score(yte[m], pred[m], average="macro")})
    py = pd.DataFrame(py).set_index("year"); print("Per test year:"); print(py.round(3).to_string())

    # save model + results first, so nothing is lost if the (slower) importance step is interrupted
    # Reference distribution of the model's scores on real, unseen collisions (test years). The class
    # weights make the raw scores uncalibrated, so the dashboard shows a scenario as a percentile of
    # these real collisions ("riskier than X% of 2023-2025 collisions"), never as a probability.
    q = np.linspace(0, 1, 201)
    reference = {"years": f"{te.accident_year.min()}-{te.accident_year.max()}", "n": int(len(yte)),
                 "quantile_levels": q.round(3).tolist(),
                 "ksi_score_quantiles": np.quantile(proba[:, 0] + proba[:, 1], q).tolist(),
                 "fatal_score_quantiles": np.quantile(proba[:, 0], q).tolist(),
                 "actual_ksi_rate": float((yte <= 2).mean()), "actual_fatal_rate": float((yte == 1).mean())}
    joblib.dump({"pipeline": pipe, "features": feats, "classes": list(pipe.classes_), "reference": reference},
                PROCESSED / "severity_model.joblib")
    out = {"features": feats, "scene_only": not USE_CASUALTY_FEATURES, "reference": reference,
           "test_results": res.round(4).to_dict(orient="index"), "per_year": py.round(4).to_dict(orient="index")}
    (TAB / "severity_model_results.json").write_text(json.dumps(out, indent=2))
    print(f"  model and results saved ({time.time() - t0:.0f}s)", flush=True)

    # permutation importance on a sample of the test set (importance of the ORIGINAL columns)
    s = te.sample(15000, random_state=0)
    pi = permutation_importance(pipe, s[feats], s[TARGET], scoring="balanced_accuracy", n_repeats=2, random_state=0, n_jobs=1)
    imp = pd.Series(pi.importances_mean, index=feats).sort_values(ascending=False)
    print("\nTop 10 features (drop in balanced accuracy when shuffled):"); print(imp.head(10).round(4).to_string())

    # figures
    FIG.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(1, 3, figsize=(17, 4.8))
    im = ax[0].imshow(cm, cmap="Blues", vmin=0, vmax=1)
    ax[0].set_xticks(range(3)); ax[0].set_yticks(range(3))
    ax[0].set_xticklabels(["Fatal", "Serious", "Slight"]); ax[0].set_yticklabels(["Fatal", "Serious", "Slight"])
    for i in range(3):
        for j in range(3):
            ax[0].text(j, i, f"{cm[i, j]:.2f}", ha="center", va="center", color="white" if cm[i, j] > .5 else "black")
    ax[0].set_xlabel("predicted"); ax[0].set_ylabel("actual"); ax[0].set_title("Confusion matrix (rows sum to 1)")
    imp.head(12).iloc[::-1].plot.barh(ax=ax[1], color="#4C78A8"); ax[1].set_title("Feature importance (permutation)")
    ax[2].plot(py.index, py["actual_serious_or_fatal_%"], "o-", label="actual %", color="#E15759")
    ax[2].plot(py.index, py["predicted_serious_or_fatal_%"], "s-", label="predicted %", color="#4C78A8")
    ax[2].set_xticks(py.index); ax[2].set_title("Serious-or-fatal share by test year"); ax[2].legend()
    plt.tight_layout(); plt.savefig(FIG / "severity_model.png", dpi=120); plt.close()

    out["top_features"] = imp.head(10).round(4).to_dict()
    (TAB / "severity_model_results.json").write_text(json.dumps(out, indent=2))
    print(f"\ndone in {time.time() - t0:.0f}s -> reports/figures/severity_model.png, reports/severity_model_results.json")

    problems = []
    if len(ytr) + len(yte) != len(df):
        problems.append("train + test does not equal the full data")
    if not np.allclose(proba.sum(axis=1), 1, atol=1e-6):
        problems.append("class scores do not sum to 1")
    hgb, dummy = res.loc["Gradient boosting"], res.loc["Baseline: always 'slight'"]
    if hgb.macro_F1 <= dummy.macro_F1 or hgb.AUC_fatal <= 0.6:
        problems.append("the model is not clearly better than the always-slight baseline")
    if hgb.AUC_fatal > 0.97:
        problems.append("AUC is suspiciously high: check for target leakage")
    return fail_if(problems)


if __name__ == "__main__":
    sys.exit(main())

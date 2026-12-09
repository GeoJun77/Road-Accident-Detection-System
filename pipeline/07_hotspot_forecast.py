"""Step 7 - hotspot risk forecast: which hotspots will have the most (severity-weighted) collisions NEXT?

Question answered: "if we can only fix a limited number of hotspots, which ones should come first?"

Set-up (no peeking at the future):
  * a FOLD = a 5-year history window + the 3 years after it
      train fold: history 2015-2019 -> outcome 2020-2022
      test  fold: history 2018-2022 -> outcome 2023-2025      (never used for training)
  * hotspots are re-detected from the history window ONLY (same HDBSCAN method, thresholds scaled to 5 years)
  * features describe a hotspot's history only; the outcome is the severity-weighted collision rate of the
    collisions that later happen within 50 m of the hotspot
  * the model is compared with the obvious baselines: "same as the past", "same as the last 2 years"
Final step: refit on both folds, then forecast 2026-2028 for hotspots re-detected on 2021-2025, i.e. with
the same 5-year definition the model was trained on. Each one is then matched to the final (11-year) hotspot
that holds at least half of its collisions, so that the map can show it.
  hotspot_forecast.csv         one row per matched final hotspot (cluster_id), for the database
  hotspot_forecast_detail.csv  every forecast hotspot, cluster_id = -1 when it matches no final hotspot

Run (repo root, after 04_clustering.py):  python pipeline/07_hotspot_forecast.py
"""
import json
import sys
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

from config import (ROOT, PROCESSED, EASTING as E, NORTHING as N, DISTRICT, HOTSPOT_MIN_COLLISIONS,
                    HOTSPOT_MIN_SAMPLES, SEVERITY_WEIGHT, parquet_path)
from hotspot_utils import cluster_all, fail_if

HIST, HORIZON = 5, 3                     # years of history, years to forecast
TRAIN_FOLD = (2015, 2019, 2020, 2022)    # history start, history end, outcome start, outcome end
TEST_FOLD = (2018, 2022, 2023, 2025)
RADIUS_M = 50                            # a later collision belongs to a hotspot if within 50 m of its members
FEATURES = ["rate", "w_rate", "w_recent", "w_trend", "share_fatal", "share_serious", "diameter_m",
            "share_rural", "share_dark", "share_night", "share_motorcycle", "share_pedestrian", "share_hgv",
            "share_bicycle", "share_single_carriageway", "mean_speed_limit", "mean_vehicles", "n_history"]
FIG, TAB = ROOT / "reports" / "figures", ROOT / "reports"


def load():
    cols = ["accident_index", "accident_year", "accident_severity", DISTRICT, E, N, "speed_limit", "urban_or_rural_area",
            "light_conditions", "road_type", "is_night", "has_motorcycle", "pedestrian_involved", "has_hgv",
            "has_bicycle", "number_of_vehicles"]
    df = pd.read_parquet(parquet_path("features"), columns=cols)
    df["speed_limit"] = df.speed_limit.where(df.speed_limit > 0)
    df["w"] = df.accident_severity.map(SEVERITY_WEIGHT).astype("float32")
    return df[df.accident_year >= 2015].reset_index(drop=True)


def detect(df, y0, y1):
    """Hotspots from the window y0..y1 only. Thresholds are scaled from the 11-year definition."""
    w = df[df.accident_year.between(y0, y1)].reset_index(drop=True)
    k = (y1 - y0 + 1) / 11
    w["cl"] = cluster_all(w[[E, N]].to_numpy(), w[DISTRICT].to_numpy(),
                          min_cluster=max(5, round(HOTSPOT_MIN_COLLISIONS * k)), min_samples=max(3, round(HOTSPOT_MIN_SAMPLES * k)))
    return w


def features(w, y1):
    """One row per hotspot, built from the history window only."""
    c = w[w.cl >= 0].copy()
    n_years = HIST
    c["recent"] = c.accident_year > y1 - 2
    c["fatal"] = (c.accident_severity == 1).astype(float)
    c["serious"] = (c.accident_severity == 2).astype(float)
    c["rural"] = (c.urban_or_rural_area == 2).astype(float)
    c["dark"] = ((c.light_conditions != 1) & c.light_conditions.notna()).astype(float)
    c["single"] = (c.road_type == 6).astype(float)
    g = c.groupby("cl")
    f = pd.DataFrame({
        "n_history": g.size(), "w_sum": g.w.sum(),
        "w_recent_sum": c[c.recent].groupby("cl").w.sum(),
        "share_fatal": g.fatal.mean(), "share_serious": g.serious.mean(), "share_rural": g.rural.mean(),
        "share_dark": g.dark.mean(), "share_night": g.is_night.mean(), "share_motorcycle": g.has_motorcycle.mean(),
        "share_pedestrian": g.pedestrian_involved.mean(), "share_hgv": g.has_hgv.mean(), "share_bicycle": g.has_bicycle.mean(),
        "share_single_carriageway": g.single.mean(), "mean_speed_limit": g.speed_limit.mean(), "mean_vehicles": g.number_of_vehicles.mean(),
        "diameter_m": np.hypot(g[E].agg(np.ptp), g[N].agg(np.ptp)),
        "centre_e": g[E].mean(), "centre_n": g[N].mean()}).fillna({"w_recent_sum": 0})
    f["rate"] = f.n_history / n_years                       # collisions per year
    f["w_rate"] = f.w_sum / n_years                         # severity-weighted score per year
    f["w_recent"] = f.w_recent_sum / 2                      # same, last 2 years only
    f["w_trend"] = f.w_recent - (f.w_sum - f.w_recent_sum) / (n_years - 2)   # recent minus earlier
    return f


def outcome(w_hist, f, df, y2, y3):
    """Severity-weighted collisions per year in the outcome years, within RADIUS_M of each hotspot's members."""
    core = w_hist[w_hist.cl >= 0]
    tree = cKDTree(core[[E, N]].to_numpy())
    fut = df[df.accident_year.between(y2, y3)]
    d, nn = tree.query(fut[[E, N]].to_numpy(), distance_upper_bound=RADIUS_M)
    ok = np.isfinite(d)
    lab = core.cl.to_numpy()[nn[ok]]
    n_years = y3 - y2 + 1
    y = pd.Series(fut.w.to_numpy()[ok]).groupby(lab).sum() / n_years
    cnt = pd.Series(1.0, index=range(ok.sum())).groupby(lab).sum() / n_years
    return y.reindex(f.index).fillna(0.0), cnt.reindex(f.index).fillna(0.0)


def make_fold(df, fold):
    h0, h1, o0, o1 = fold
    w = detect(df, h0, h1)
    f = features(w, h1)
    f["y"], f["y_count"] = outcome(w, f, df, o0, o1)
    return f


def rank_metrics(score, y, k_list=(100, 500)):
    r = {"spearman": spearmanr(score, y).statistic}
    best = lambda k: set(y.sort_values(ascending=False).index[:k])
    for k in k_list:
        pick = score.sort_values(ascending=False).index[:k]
        r[f"overlap_top{k}_%"] = 100 * len(set(pick) & best(k)) / k
        r[f"share_of_future_harm_in_top{k}_%"] = 100 * y.loc[pick].sum() / y.sum()
    return r


def backtest(te, n_bins=10, n_points=600):
    """Predicted vs actual on the test fold, for the Method page: binned means and a random sample of hotspots."""
    te = te[["pred", "y", "w_rate"]].astype("float64")      # float32 columns would print as 1.8700000047
    q = pd.qcut(te.pred.rank(method="first"), n_bins, labels=False)
    bins = te.groupby(q).agg(predicted=("pred", "mean"), actual=("y", "mean"), past=("w_rate", "mean"), n=("y", "size"))
    sample = te.sample(min(n_points, len(te)), random_state=0)
    within = lambda s: float((abs(s - te.y) <= np.maximum(1.0, 0.5 * te.y)).mean())
    return {"years": {"history": f"{TEST_FOLD[0]}-{TEST_FOLD[1]}", "outcome": f"{TEST_FOLD[2]}-{TEST_FOLD[3]}"},
            "bins": bins.round(3).to_dict(orient="records"),
            "points": sample.round(2).rename(columns={"pred": "predicted", "y": "actual", "w_rate": "past"}).to_dict(orient="records"),
            "share_close": {"model": round(within(te.pred), 3), "same_as_past": round(within(te.w_rate), 3)},
            "close_rule": "within 50% of the actual value, or within 1 point per year for small hotspots"}


def main():
    t0 = time.time()
    (ROOT / "reports" / "figures").mkdir(parents=True, exist_ok=True)
    df = load()
    print(f"{len(df):,} collisions loaded ({time.time() - t0:.0f}s)", flush=True)
    tr, te = make_fold(df, TRAIN_FOLD), make_fold(df, TEST_FOLD)
    print(f"train fold: {len(tr):,} hotspots (history {TRAIN_FOLD[0]}-{TRAIN_FOLD[1]} -> outcome {TRAIN_FOLD[2]}-{TRAIN_FOLD[3]})")
    print(f"test  fold: {len(te):,} hotspots (history {TEST_FOLD[0]}-{TEST_FOLD[1]} -> outcome {TEST_FOLD[2]}-{TEST_FOLD[3]})")
    print(f"mean outcome rate  train fold {tr.y.mean():.2f}  | test fold {te.y.mean():.2f}  (severity-weighted score per year)", flush=True)

    model = HistGradientBoostingRegressor(loss="poisson", learning_rate=0.05, max_iter=400, max_leaf_nodes=15,
                                          min_samples_leaf=40, l2_regularization=1.0, early_stopping=True,
                                          validation_fraction=0.15, n_iter_no_change=20, random_state=42)
    model.fit(tr[FEATURES], tr.y)
    te["pred"] = model.predict(te[FEATURES])

    rows = {"Model (gradient boosting)": te.pred, "Baseline: past severity-weighted rate": te.w_rate,
            "Baseline: last-2-years rate": te.w_recent, "Baseline: past collision count": te.rate}
    res = pd.DataFrame({k: rank_metrics(v, te.y) for k, v in rows.items()}).T
    print("\n=== TEST FOLD: how well is the ranking of hotspots predicted? ===")
    print(res.round(2).to_string())
    # level accuracy: predicted vs actual rate, against 'next 3 years look like the past'
    mae_model = mean_absolute_error(te.y, te.pred)
    mae_naive = mean_absolute_error(te.y, te.w_rate)
    mae_avg = float(mean_absolute_error(te.y, np.full(len(te), tr.y.mean())))
    print(f"\nMean absolute error of the forecast (score per year): model {mae_model:.3f} | 'same as past' {mae_naive:.3f} | always-the-average {mae_avg:.3f}")
    print(f"Actual vs predicted average rate in the test fold: {te.y.mean():.2f} vs {te.pred.mean():.2f}")

    # which inputs matter (permutation on the test fold)
    from sklearn.inspection import permutation_importance
    pi = permutation_importance(model, te[FEATURES], te.y, scoring="neg_mean_absolute_error", n_repeats=5, random_state=0)
    imp = pd.Series(pi.importances_mean, index=FEATURES).sort_values(ascending=False)
    print("\nTop 8 inputs (increase in error when shuffled):"); print(imp.head(8).round(4).to_string())

    # figure
    fig, ax = plt.subplots(1, 3, figsize=(17, 4.8))
    ax[0].scatter(te.w_rate, te.y, s=5, alpha=0.3, c="#4C78A8"); lim = max(te.w_rate.max(), te.y.max())
    ax[0].plot([0, lim], [0, lim], "k--", lw=1); ax[0].set_xlabel("past score per year (2018-2022)"); ax[0].set_ylabel("actual score per year (2023-2025)")
    ax[0].set_title("Hotspots: past vs future")
    ks = np.array([50, 100, 200, 500, 1000, 2000])
    for name, sc, col in [("Model", te.pred, "#E15759"), ("Past rate", te.w_rate, "#4C78A8"), ("Last 2 years", te.w_recent, "#9ecae9")]:
        order = sc.sort_values(ascending=False).index
        ax[1].plot(ks, [100 * te.y.loc[order[:k]].sum() / te.y.sum() for k in ks], "o-", label=name, color=col)
    ax[1].set_xscale("log"); ax[1].set_xlabel("hotspots fixed (ranked by each method)"); ax[1].set_ylabel("% of all future harm covered"); ax[1].legend(); ax[1].set_title("Prioritisation: harm covered")
    imp.head(10).iloc[::-1].plot.barh(ax=ax[2], color="#4C78A8"); ax[2].set_title("Most useful inputs")
    plt.tight_layout(); plt.savefig(FIG / "hotspot_forecast.png", dpi=120); plt.close()

    # final: refit on both folds, score the current hotspots (history 2021-2025), forecast 2026-2028
    both = pd.concat([tr, te.drop(columns="pred")])
    final_model = HistGradientBoostingRegressor(loss="poisson", learning_rate=0.05, max_iter=model.n_iter_, max_leaf_nodes=15,
                                                min_samples_leaf=40, l2_regularization=1.0, random_state=42).fit(both[FEATURES], both.y)
    cur = detect(df, 2021, 2025)
    fc = features(cur, 2025)
    fc["forecast_score_per_year"] = final_model.predict(fc[FEATURES])
    fc["forecast_rank"] = fc.forecast_score_per_year.rank(ascending=False, method="first").astype(int)

    # match each forecast hotspot to the final hotspot holding most of its collisions (at least half)
    cc = pd.read_parquet(PROCESSED / "collision_clusters.parquet")
    m = cur.loc[cur.cl >= 0, ["accident_index", "cl"]].merge(cc, on="accident_index", how="left", validate="1:1")
    pairs = m[m.cluster_id >= 0].groupby(["cl", "cluster_id"]).size().rename("n").reset_index()
    pairs = pairs.sort_values("n", ascending=False).drop_duplicates("cl").set_index("cl")
    ok = pairs.n >= 0.5 * fc.n_history.reindex(pairs.index)
    fc["cluster_id"] = pairs.cluster_id[ok].reindex(fc.index).fillna(-1).astype(int)

    out = fc[["cluster_id", "forecast_score_per_year", "forecast_rank", "w_rate", "n_history", "centre_e", "centre_n"]].rename(
        columns={"w_rate": "past_score_per_year_2021_2025", "n_history": "collisions_2021_2025"}).sort_values("forecast_rank")
    out.index.name = "forecast_id"
    out.reset_index().to_csv(PROCESSED / "hotspot_forecast_detail.csv", index=False)
    n_all = len(out)
    # several forecast hotspots can sit in one final hotspot: keep the most dangerous one (lowest rank number)
    out = out[out.cluster_id >= 0].drop_duplicates("cluster_id").drop(columns=["centre_e", "centre_n"])
    out.to_csv(PROCESSED / "hotspot_forecast.csv", index=False)
    print(f"\nforecast written for {n_all:,} current hotspots, {len(out):,} final hotspots have one -> data/processed/hotspot_forecast.csv")

    summary = {"train_hotspots": len(tr), "test_hotspots": len(te), "forecast_hotspots": n_all, "matched_hotspots": len(out),
               "ranking_metrics": res.round(3).to_dict(orient="index"),
               "mae": {"model": round(float(mae_model), 4), "same_as_past": round(float(mae_naive), 4), "always_the_average": round(mae_avg, 4)},
               "mean_rate": {"actual": round(float(te.y.mean()), 3), "predicted": round(float(te.pred.mean()), 3)}, "top_inputs": imp.head(8).round(4).to_dict(),
               "backtest": backtest(te)}
    (TAB / "hotspot_forecast_results.json").write_text(json.dumps(summary, indent=2))
    print(f"done in {time.time() - t0:.0f}s -> reports/figures/hotspot_forecast.png, reports/hotspot_forecast_results.json")

    problems = []
    if not out.cluster_id.is_unique:
        problems.append("duplicated cluster_id in hotspot_forecast.csv")
    if not set(out.cluster_id) <= set(cc.cluster_id):
        problems.append("forecast for a cluster_id that does not exist")
    if fc.forecast_score_per_year.isna().any() or (fc.forecast_score_per_year < 0).any():
        problems.append("missing or negative forecast")
    if fc.n_history.min() < tr.n_history.min():
        problems.append("a forecast hotspot has less history than anything the model was trained on")
    if n_all == 0 or len(out) < 0.2 * n_all:
        problems.append(f"only {len(out):,} of {n_all:,} forecast hotspots match a final hotspot")
    return fail_if(problems)


if __name__ == "__main__":
    sys.exit(main())

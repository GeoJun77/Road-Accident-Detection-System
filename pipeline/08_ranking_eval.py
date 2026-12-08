"""Step 8 - evaluate the hotspot ranking as an information-retrieval system.

The question the ranking answers is a query: "where will collisions do the most harm next?". We
treat each hotspot as a document and score the ranked list with the usual IR measures.

Setup (no information from the future):
  * hotspots are found on 2015-2022 only, with the same procedure as 04_clustering.stability_check
    (HDBSCAN per district, same collisions-per-year threshold), and ranked by what was known then
  * their 2023-latest collisions are the ground truth: a hotspot's relevance is its harm per year in
    the test years (severity-weighted: fatal 10, serious 3, slight 1)

Measures, for k in 10, 50, 100, 500:
  * precision@k  share of the top k that are truly among the most harmful places later. "Truly" =
                 test-period harm in the top 5% of all hotspots (the size of the Critical class)
  * recall@k     share of those truly harmful places that the top k finds
  * nDCG@k       graded: rewards putting the places with the most later harm first (1 = perfect order)
  * harm@k       share of all later harm in hotspots that happens in the top k

Rankers compared:
  * severity-weighted rate 2015-2022  (what the map's risk score uses)
  * collision count 2015-2022         (ignores severity)
  * last three years only 2020-2022   (recency)
  * random order                      (the floor; averaged over 200 shuffles)

Run (from the repo root):  python pipeline/08_ranking_eval.py      ->  reports/ranking_evaluation.json
"""
import json
import sys
import time

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from config import (ROOT, MIN_YEAR, TEST_FROM_YEAR, EASTING, NORTHING, DISTRICT, HOTSPOT_MIN_COLLISIONS,
                    SEVERITY_WEIGHT, parquet_path)
from hotspot_utils import cluster_all, fail_if

KS = [10, 50, 100, 500]
RELEVANT_SHARE = 0.05          # top 5% by later harm = "truly harmful" (same size as the Critical class)
RECENT_YEARS = 3
N_SHUFFLES = 200


def out_of_time_hotspots(df: pd.DataFrame) -> pd.DataFrame:
    """Hotspots fitted on the training years, with what they showed then and what happened later."""
    tr = df[df.accident_year < TEST_FROM_YEAR].reset_index(drop=True)
    te = df[df.accident_year >= TEST_FROM_YEAR].reset_index(drop=True)
    n_tr, n_te = tr.accident_year.nunique(), te.accident_year.nunique()
    min_n = round(HOTSPOT_MIN_COLLISIONS * n_tr / df.accident_year.nunique())   # same per-year threshold
    tr["cl"] = cluster_all(tr[[EASTING, NORTHING]].to_numpy(), tr[DISTRICT].to_numpy(), min_cluster=min_n)

    # a later collision belongs to a hotspot if it lies within 50 m of one of its collisions
    core = tr[tr.cl >= 0]
    dist, nn = cKDTree(core[[EASTING, NORTHING]].to_numpy()).query(
        te[[EASTING, NORTHING]].to_numpy(), distance_upper_bound=50)
    te["cl"] = np.where(np.isfinite(dist), core.cl.to_numpy()[np.minimum(nn, len(core) - 1)], -1)

    last_tr = tr.accident_year.max()
    recent = core[core.accident_year > last_tr - RECENT_YEARS]
    h = pd.DataFrame({
        "train_weighted": core.groupby("cl").w.sum() / n_tr,
        "train_count": core.groupby("cl").size() / n_tr,
        "train_recent": recent.groupby("cl").w.sum() / RECENT_YEARS,
    }).fillna(0)
    h["test_harm"] = (te[te.cl >= 0].groupby("cl").w.sum() / n_te).reindex(h.index).fillna(0)
    h.attrs.update(train_years=f"{tr.accident_year.min()}-{last_tr}",
                   test_years=f"{te.accident_year.min()}-{te.accident_year.max()}")
    return h


def evaluate(order: np.ndarray, harm: np.ndarray, relevant: np.ndarray, ideal_dcg: dict) -> dict:
    """IR measures of one ranking. `order` = hotspot positions, best first."""
    out = {}
    gains = harm[order]
    rel = relevant[order]
    discounts = 1 / np.log2(np.arange(2, len(order) + 2))
    for k in KS:
        out[f"precision@{k}"] = float(rel[:k].mean())
        out[f"recall@{k}"] = float(rel[:k].sum() / relevant.sum())
        out[f"nDCG@{k}"] = float((gains[:k] * discounts[:k]).sum() / ideal_dcg[k])
        out[f"harm@{k}"] = float(gains[:k].sum() / harm.sum())
    return out


def main() -> int:
    t0 = time.time()
    cols = ["accident_year", "accident_severity", DISTRICT, EASTING, NORTHING]
    df = pd.read_parquet(parquet_path("features"), columns=cols)
    if MIN_YEAR:
        df = df[df.accident_year >= MIN_YEAR].reset_index(drop=True)
    df["w"] = df.accident_severity.map(SEVERITY_WEIGHT).astype("float32")

    h = out_of_time_hotspots(df)
    harm = h.test_harm.to_numpy()
    n_rel = int(round(RELEVANT_SHARE * len(h)))
    relevant = np.zeros(len(h), bool)
    relevant[np.argsort(-harm, kind="stable")[:n_rel]] = True
    ideal = np.sort(harm)[::-1]
    disc = 1 / np.log2(np.arange(2, len(h) + 2))
    ideal_dcg = {k: float((ideal[:k] * disc[:k]).sum()) for k in KS}

    def by(col):      # highest first; ties broken by the hotspot id so the result is reproducible
        return np.lexsort((h.index.to_numpy(), -h[col].to_numpy()))

    rankers = {
        "Severity-weighted rate 2015-2022 (the map's risk score)": by("train_weighted"),
        "Collision count 2015-2022": by("train_count"),
        f"Last {RECENT_YEARS} years only (severity-weighted)": by("train_recent"),
    }
    results = {name: evaluate(o, harm, relevant, ideal_dcg) for name, o in rankers.items()}
    rng = np.random.default_rng(0)
    shuffles = [evaluate(rng.permutation(len(h)), harm, relevant, ideal_dcg) for _ in range(N_SHUFFLES)]
    results["Random order (floor)"] = {m: float(np.mean([s[m] for s in shuffles])) for m in shuffles[0]}

    report = {
        "train_years": h.attrs["train_years"], "test_years": h.attrs["test_years"],
        "hotspots_ranked": len(h), "relevant_hotspots": n_rel,
        "relevance": (f"a hotspot is relevant if its harm per year in {h.attrs['test_years']} is in the top "
                      f"{RELEVANT_SHARE:.0%} of all hotspots; nDCG uses that harm as graded relevance"),
        "severity_weights": SEVERITY_WEIGHT, "k": KS, "results": results,
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "ranking_evaluation.json").write_text(json.dumps(report, indent=2))

    table = pd.DataFrame(results).T
    print(f"{len(h):,} hotspots fitted on {h.attrs['train_years']}, judged on {h.attrs['test_years']}; "
          f"{n_rel} relevant")
    print(table[[f"precision@{k}" for k in KS] + [f"nDCG@{k}" for k in KS] + ["harm@100"]].round(3).to_string())
    print(f"done in {time.time() - t0:.0f}s -> reports/ranking_evaluation.json")

    ours, rand = results["Severity-weighted rate 2015-2022 (the map's risk score)"], results["Random order (floor)"]
    return fail_if([msg for bad, msg in [
        (n_rel < 100, f"only {n_rel} relevant hotspots: too few to measure precision@100"),
        (not all(0 <= v <= 1 for r in results.values() for v in r.values()), "a measure is outside [0, 1]"),
        (abs(rand["precision@100"] - RELEVANT_SHARE) > 0.02, "random precision should be close to the base rate"),
        (ours["nDCG@100"] <= rand["nDCG@100"], "the ranking does no better than random"),
    ] if bad])


if __name__ == "__main__":
    sys.exit(main())

"""MedStock AI - benchmark of deep models against XGBoost and the baselines.

Runs every model on a larger real dataset (Kaggle "Pharma sales data": about six years of
pharmacy sales for 8 drug groups) with rolling-origin validation: the models are retrained
at each fold and tested on the weeks/months that follow, which they have never seen.

Usage:  python 4_AI_Model/benchmark_deep.py
Writes: 2_Website/benchmark_results.json  (shown on the AI Forecast page)
"""
import csv
import json
import os
import sys
import time
from datetime import datetime

import numpy as np
from xgboost import XGBRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "2_Website"))
import deep_models as dm  # noqa: E402

DATA = os.path.join(HERE, "..", "data", "pharma_sales")
OUT = os.path.join(HERE, "..", "2_Website", "benchmark_results.json")
SEEDS = (42, 43, 44)

# lookback = past steps the model reads, horizon = steps it predicts,
# folds = number of rolling origins, season = length of one year in steps
CONFIGS = {
    "weekly": {"file": "salesweekly.csv", "lookback": 12, "horizon": 4, "folds": 13,
               "season": 52, "ma": 4, "unit": "week"},
    "monthly": {"file": "salesmonthly.csv", "lookback": 12, "horizon": 3, "folds": 8,
                "season": 12, "ma": 3, "unit": "month"},
}


def load(name):
    """Returns (dates, {group: [values]}). The last row is a partial period and is dropped."""
    with open(os.path.join(DATA, name), newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))[:-1]
    dates = [datetime.strptime(r["datum"], "%m/%d/%Y" if "/" in r["datum"] else "%Y-%m-%d") for r in rows]
    groups = [c for c in rows[0] if c != "datum"]
    series = {g: [float(r[g]) for r in rows] for g in groups}
    # Jan 2017 is missing in the monthly file (recorded as 0 for every group):
    # fill it with the mean of the months before and after.
    for i in range(1, len(rows) - 1):
        if sum(series[g][i] for g in groups) < 5:
            for g in groups:
                series[g][i] = (series[g][i - 1] + series[g][i + 1]) / 2
    return dates, series


def season_pos(d, cfg):
    return d.isocalendar()[1] if cfg["unit"] == "week" else d.month


def windows(series, dates, cfg, t_from, t_to):
    """All training windows whose targets lie in [t_from, t_to). Sorted oldest first."""
    L, H = cfg["lookback"], cfg["horizon"]
    out = []
    for t in range(max(L, t_from), t_to - H + 1):
        for s in series.values():
            x, base = dm.window_input(s, t, L, season_pos(dates[t], cfg), cfg["season"])
            out.append((x, np.asarray(s[t:t + H], dtype=np.float32) / base))
    return np.array([o[0] for o in out]), np.array([o[1] for o in out])


def flat(X):
    """Same information for XGBoost: the scaled window plus the season sin/cos."""
    return np.concatenate([X[:, :, 0], X[:, 0, 1:]], axis=1)


def summarise(actual, pred, fold_ids):
    a, p = np.asarray(actual, float), np.asarray(pred, float)
    err = p - a
    fold_wape = [float(np.abs(err[fold_ids == f]).sum() / a[fold_ids == f].sum() * 100)
                 for f in np.unique(fold_ids)]
    return {"MAE": round(float(np.abs(err).mean()), 2),
            "RMSE": round(float(np.sqrt((err ** 2).mean())), 2),
            "WAPE": round(float(np.abs(err).sum() / a.sum() * 100), 2),
            "WAPE_fold_std": round(float(np.std(fold_wape)), 2),
            "fold_wape": [round(w, 2) for w in fold_wape],
            "under_pct": round(float((err < 0).mean() * 100), 1),   # share of forecasts below actual
            "bias_pct": round(float(err.sum() / a.sum() * 100), 2)}  # total over (+) / under (-)


def run_config(name, cfg):
    dates, series = load(cfg["file"])
    n, L, H = len(dates), cfg["lookback"], cfg["horizon"]
    origins = [n - H * (cfg["folds"] - k) for k in range(cfg["folds"])]
    names = ["Naive", "Seasonal Naive", "Moving Average", "XGBoost"] + list(dm.DEEP_MODELS)
    preds = {m: [] for m in names if m not in dm.DEEP_MODELS}
    deep_preds = {m: {s: [] for s in SEEDS} for m in dm.DEEP_MODELS}
    seconds = {m: 0.0 for m in names}
    actual, fold_ids = [], []

    for f, t0 in enumerate(origins):
        Xtr, Ytr = windows(series, dates, cfg, 0, t0)          # only data before the origin
        test = [dm.window_input(s, t0, L, season_pos(dates[t0], cfg), cfg["season"]) for s in series.values()]
        Xte, bases = np.array([x for x, _ in test]), np.array([b for _, b in test])
        for s in series.values():
            actual += s[t0:t0 + H]
            fold_ids += [f] * H
            preds["Naive"] += [s[t0 - 1]] * H
            preds["Seasonal Naive"] += [s[t0 + k - cfg["season"]] for k in range(H)]
            preds["Moving Average"] += [float(np.mean(s[t0 - cfg["ma"]:t0]))] * H

        t = time.perf_counter()
        xgb = np.zeros((len(Xte), H))
        for k in range(H):                                     # one model per step ahead
            model = XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.05,
                                 subsample=0.9, random_state=42)
            model.fit(flat(Xtr), Ytr[:, k])
            xgb[:, k] = model.predict(flat(Xte))
        seconds["XGBoost"] += time.perf_counter() - t
        preds["XGBoost"] += list((np.maximum(xgb, 0) * bases[:, None]).ravel())

        for m in dm.DEEP_MODELS:
            for seed in SEEDS:
                t = time.perf_counter()
                net = dm.fit(m, Xtr, Ytr, seed=seed)
                seconds[m] += (time.perf_counter() - t) / len(SEEDS)
                deep_preds[m][seed] += list((dm.predict(net, Xte) * bases[:, None]).ravel())
        print(f"  {name}: fold {f + 1}/{cfg['folds']} done", flush=True)

    fold_ids = np.array(fold_ids)
    metrics = {m: summarise(actual, p, fold_ids) for m, p in preds.items()}
    for m in dm.DEEP_MODELS:                                   # average the metrics over the seeds
        runs = [summarise(actual, deep_preds[m][s], fold_ids) for s in SEEDS]
        metrics[m] = {k: round(float(np.mean([r[k] for r in runs])), 2) for k in runs[0] if k != "fold_wape"}
        metrics[m]["fold_wape"] = [round(float(np.mean(w)), 2) for w in zip(*[r["fold_wape"] for r in runs])]
        metrics[m]["WAPE_seed_std"] = round(float(np.std([r["WAPE"] for r in runs])), 2)
    for m in names:
        metrics[m]["train_seconds"] = round(seconds[m], 1)
    for m in names:                                            # folds where the model beat XGBoost
        metrics[m]["folds_better_than_xgboost"] = sum(
            a < b for a, b in zip(metrics[m]["fold_wape"], metrics["XGBoost"]["fold_wape"]))
    best = min(metrics, key=lambda k: metrics[k]["WAPE"])
    return {"best": best, "metrics": {m: metrics[m] for m in names},
            "series": len(series), "steps": n, "unit": cfg["unit"],
            "period": f"{dates[0]:%b %Y} – {dates[-1]:%b %Y}",
            "lookback": L, "horizon": H, "folds": cfg["folds"],
            "test_points": len(actual), "train_windows_last_fold": int(len(Xtr))}


def main():
    if not dm.AVAILABLE:
        sys.exit("PyTorch is not installed. Run: pip install torch")
    result = {"dataset": "Pharma sales data (Kaggle, M. Zdravkovic)", "groups": 8,
              "ran_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "seeds": len(SEEDS)}
    for name, cfg in CONFIGS.items():
        result[name] = run_config(name, cfg)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    for name in CONFIGS:
        r = result[name]
        print(f"\n{name}: {r['series']} series x {r['steps']} {r['unit']}s, {r['folds']} folds, "
              f"horizon {r['horizon']}  ->  best: {r['best']}")
        print(f"{'Model':16}{'MAE':>8}{'RMSE':>8}{'WAPE%':>8}{'±fold':>7}{'under%':>8}{'bias%':>8}{'sec':>7}")
        for m, v in r["metrics"].items():
            print(f"{m:16}{v['MAE']:>8}{v['RMSE']:>8}{v['WAPE']:>8}{v['WAPE_fold_std']:>7}"
                  f"{v['under_pct']:>8}{v['bias_pct']:>8}{v['train_seconds']:>7}")


if __name__ == "__main__":
    main()

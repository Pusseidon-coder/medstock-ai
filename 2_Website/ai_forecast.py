"""MedStock AI - demand forecasting models.

Trains the models on the monthly demand of all medicines (pooled), backtests them
on the last 3 months, then forecasts the next 3 months with the best model and
saves them to the Forecasts table.

Models compared:
  - Naive           : next month = last month
  - Moving Average  : next month = mean of the last 3 months
  - XGBoost         : gradient-boosted trees on lag / trend / month features
  - CNN, LSTM, CNN-LSTM : deep networks on a window of past months (deep_models.py)
Metrics: MAE, RMSE, WAPE (lower is better). The model with the lowest WAPE wins.
"""
import json
import math
import os
from datetime import date, datetime

import numpy as np

import deep_models as dm

try:
    from xgboost import XGBRegressor
    ML_NAME = "XGBoost"

    def make_model():
        return XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.05,
                            subsample=0.9, random_state=42)
except ImportError:  # fallback so the site still works if xgboost is not installed
    from sklearn.ensemble import GradientBoostingRegressor
    ML_NAME = "Gradient Boosting"

    def make_model():
        return GradientBoostingRegressor(n_estimators=300, max_depth=3,
                                         learning_rate=0.05, random_state=42)

AI_MODELS = ("Naive", "Moving Average", "XGBoost", "Gradient Boosting") + dm.DEEP_MODELS
HORIZON = 3       # months to forecast
TEST_MONTHS = 3   # months held out for the backtest
DEEP_LOOKBACK = 6  # months of history the deep models read
METRICS_FILE = os.path.join(os.path.dirname(__file__), "model_metrics.json")


# ---------------- features ----------------
def features(series, t, month):
    """Features for predicting position t from the values before it.
    Features are ratios, so one model fits every medicine."""
    lag1, lag2, lag3 = series[t - 1], series[t - 2], series[t - 3]
    # relative features: the model learns month-to-month growth, so it can follow trends
    return [lag2 / lag1, lag3 / lag1, (lag1 + lag2 + lag3) / 3 / lag1,
            math.sin(2 * math.pi * month / 12), math.cos(2 * math.pi * month / 12), month]


def train_ml(series_by_med, months, upto):
    """Train on positions 3..upto-1 of every (scaled) series."""
    X, y = [], []
    for s in series_by_med.values():
        for t in range(3, upto):
            X.append(features(s, t, months[t]))
            y.append(s[t] / s[t - 1] - 1)  # target = growth vs last month
    model = make_model()
    model.fit(np.array(X), np.array(y))
    return model


def predict_ml(model, series, start_month, start_t, steps):
    """Recursive multi-step forecast: each prediction becomes the next lag."""
    s = list(series)
    out = []
    for k in range(steps):
        t = start_t + k
        month = (start_month + k - 1) % 12 + 1
        growth = float(model.predict(np.array([features(s, t, month)]))[0])
        p = s[t - 1] * (1 + growth)
        s.append(p)
        out.append(p)
    return out


def train_deep(kind, series_by_med, months, upto):
    """Train a deep network on every window that ends before position `upto`."""
    X, y = [], []
    for t in range(DEEP_LOOKBACK, upto):          # oldest windows first
        for s in series_by_med.values():
            x, base = dm.window_input(s, t, DEEP_LOOKBACK, months[t], 12)
            X.append(x)
            y.append([s[t] / base])
    return dm.fit(kind, X, y)


def predict_deep(net, series, start_month, start_t, steps):
    """Recursive multi-step forecast, same scheme as predict_ml."""
    s = list(series)
    out = []
    for k in range(steps):
        month = (start_month + k - 1) % 12 + 1
        x, base = dm.window_input(s, start_t + k, DEEP_LOOKBACK, month, 12)
        p = float(dm.predict(net, [x])[0][0]) * base
        s.append(p)
        out.append(p)
    return out


def predict_naive(series, steps):
    return [series[-1]] * steps


def predict_ma(series, steps):
    s = list(series)
    out = []
    for _ in range(steps):
        p = sum(s[-3:]) / 3
        s.append(p)
        out.append(p)
    return out


def scores(actual, pred):
    a, p = np.array(actual, float), np.array(pred, float)
    err = a - p
    return {"MAE": round(float(np.mean(np.abs(err))), 1),
            "RMSE": round(float(np.sqrt(np.mean(err ** 2))), 1),
            "WAPE": round(float(np.sum(np.abs(err)) / np.sum(np.abs(a)) * 100), 2)}


def add_months(d, n):
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


# ---------------- main entry ----------------
def run(conn):
    """Backtest, pick best model, save next-3-month forecasts. Returns a summary dict."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT Medicine_ID, `Date`, Quantity_Requested FROM Demand_History "
                "ORDER BY Medicine_ID, `Date`")
    rows = cur.fetchall()
    raw, months, dates = {}, None, {}
    for r in rows:  # forecast what was *requested* (true demand, includes unmet)
        raw.setdefault(r["Medicine_ID"], []).append(float(r["Quantity_Requested"]))
        dates.setdefault(r["Medicine_ID"], []).append(r["Date"])
    n = min(len(v) for v in raw.values())
    deep = list(dm.DEEP_MODELS) if dm.AVAILABLE and n >= TEST_MONTHS + DEEP_LOOKBACK + 2 else []
    if n < TEST_MONTHS + 4:
        raise ValueError("Not enough demand history to train the model.")
    first_med = next(iter(dates))
    months = [d.month for d in dates[first_med][:n]]
    last_date = dates[first_med][n - 1]
    scale = {m: (sum(v[:n]) / n) or 1.0 for m, v in raw.items()}
    scaled = {m: [x / scale[m] for x in v[:n]] for m, v in raw.items()}

    # 1) Backtest: train on the first n-3 months, predict the last 3
    split = n - TEST_MONTHS
    model_bt = train_ml(scaled, months, split)
    nets_bt = {k: train_deep(k, scaled, months, split) for k in deep}
    actual, preds = [], {"Naive": [], "Moving Average": [], ML_NAME: []}
    preds.update({k: [] for k in deep})
    for m, s in scaled.items():
        hist = s[:split]
        actual += [x * scale[m] for x in s[split:]]
        preds["Naive"] += [x * scale[m] for x in predict_naive(hist, TEST_MONTHS)]
        preds["Moving Average"] += [x * scale[m] for x in predict_ma(hist, TEST_MONTHS)]
        preds[ML_NAME] += [x * scale[m] for x in
                           predict_ml(model_bt, hist, months[split], split, TEST_MONTHS)]
        for k in deep:
            preds[k] += [x * scale[m] for x in
                         predict_deep(nets_bt[k], hist, months[split], split, TEST_MONTHS)]
    metrics = {name: scores(actual, p) for name, p in preds.items()}
    best = min(metrics, key=lambda k: metrics[k]["WAPE"])

    # 2) Retrain on all months and forecast the next HORIZON months with the best model
    model_full = train_ml(scaled, months, n) if best == ML_NAME else None
    net_full = train_deep(best, scaled, months, n) if best in deep else None
    next_month = (months[-1] % 12) + 1
    forecasts = []
    for m, s in scaled.items():
        if best == ML_NAME:
            p = predict_ml(model_full, s, next_month, n, HORIZON)
        elif best in deep:
            p = predict_deep(net_full, s, next_month, n, HORIZON)
        elif best == "Naive":
            p = predict_naive(s, HORIZON)
        else:
            p = predict_ma(s, HORIZON)
        for k, v in enumerate(p, start=1):
            forecasts.append((m, add_months(last_date, k), max(0, int(round(v * scale[m])))))

    # 3) Save: replace previous AI runs, keep the original Excel forecasts untouched
    wcur = conn.cursor()
    marks = ", ".join(["%s"] * len(AI_MODELS))    # placeholders only, values stay parameterised
    wcur.execute(f"DELETE FROM Forecasts WHERE Model IN ({marks})", AI_MODELS)
    wcur.execute("SELECT COALESCE(MAX(Forecast_ID), 0) FROM Forecasts")
    next_id = wcur.fetchone()[0] + 1
    for i, (mid, d, qty) in enumerate(forecasts):
        wcur.execute("INSERT INTO Forecasts (Forecast_ID, Medicine_ID, Forecast_Date, "
                     "Predicted_Demand, Model) VALUES (%s, %s, %s, %s, %s)",
                     (next_id + i, mid, d, qty, best))
    conn.commit()

    summary = {"ran_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "best": best,
               "metrics": metrics, "train_months": split, "test_months": TEST_MONTHS,
               "medicines": len(scaled), "horizon": HORIZON,
               "period": f"{dates[first_med][0]:%b %Y} – {last_date:%b %Y}",
               "saved": len(forecasts), "deep_models": bool(deep)}
    with open(METRICS_FILE, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


def last_run():
    try:
        with open(METRICS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


BENCHMARK_FILE = os.path.join(os.path.dirname(__file__), "benchmark_results.json")


def benchmark():
    """Results of 4_AI_Model/benchmark_deep.py on the larger dataset, if it has been run."""
    try:
        with open(BENCHMARK_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

"""Starter: pull demand history from the running site, forecast, post forecasts back.

Run the site first (2_Website/run.bat), then:  python forecast_to_site.py
Replace naive_forecast() with the XGBoost model (W5). Keep the payload format the same.
"""
import requests

SITE = "http://localhost:5000"
MODEL_NAME = "Seasonal Naive"  # change to "XGBoost" when the real model is plugged in


def naive_forecast(history):
    """Baseline: next month = last month's dispensed quantity."""
    return history[-1]["dispensed"] if history else 0


def main():
    stock = requests.get(f"{SITE}/api/stock", timeout=10).json()
    forecasts = []
    for med in stock:
        mid = med["Medicine_ID"]
        history = requests.get(f"{SITE}/api/demand/{mid}", timeout=10).json()
        forecasts.append({
            "medicine_id": mid,
            "forecast_date": "2026-01-01",  # first month after the 2025 history
            "predicted_demand": int(naive_forecast(history)),
            "model": MODEL_NAME,
        })
    r = requests.post(f"{SITE}/api/forecasts", json=forecasts, timeout=10)
    print(r.json())


if __name__ == "__main__":
    main()

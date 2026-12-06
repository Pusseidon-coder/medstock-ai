"""Load the Kaggle "Pharma sales data" (monthly) into the site's database.

Replaces the 20 demo medicines with the 8 ATC drug groups of the Kaggle data, so every page,
alert and forecast runs on six years of real pharmacy sales. Table and column names are unchanged.

What it does to the data (all of it is written up in docs/DEEP_MODELS_RESULTS.md):
  - Source: data/pharma_sales/salesmonthly.csv (one pharmacy, Jan 2014 - Sep 2019).
  - The last row (Oct 2019) is a partial month and is dropped.
  - Jan 2017 is missing in the source (all zeros) and is filled with the mean of Dec 2016 and Feb 2017.
  - Quantities are rounded to whole units. Quantity_Dispensed = Quantity_Requested (the source has
    no unmet demand).
  - Dates are moved forward by SHIFT_MONTHS so the history ends in 2026. The shift is a whole number
    of years, so every sale stays in its real calendar month (seasonality is kept).
  - The source has no stock levels. They are set by a stated rule, not real hospital stock:
    Minimum_Stock = mean demand of the last 3 months, Current_Stock = 2.5 x Minimum_Stock.

Used by reset_db.py (which rebuilds the database and then calls load()).
"""
import csv
import os
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "..", "data", "pharma_sales", "salesmonthly.csv")
SHIFT_MONTHS = 84          # 7 years: Jan 2014 - Sep 2019  ->  Jan 2021 - Sep 2026
STOCK_MONTHS = 3           # months of demand averaged for the minimum stock
STOCK_COVER = 2.5          # current stock = this many times the minimum

# ATC code -> (name shown in the site, category)
GROUPS = {
    "M01AB": ("M01AB Acetic acid NSAIDs", "Anti-inflammatory"),
    "M01AE": ("M01AE Propionic acid NSAIDs", "Anti-inflammatory"),
    "N02BA": ("N02BA Salicylic acid analgesics", "Analgesic"),
    "N02BE": ("N02BE Pyrazolones and anilides", "Analgesic"),
    "N05B": ("N05B Anxiolytics", "Psycholeptic"),
    "N05C": ("N05C Hypnotics and sedatives", "Psycholeptic"),
    "R03": ("R03 Obstructive airway drugs", "Respiratory"),
    "R06": ("R06 Antihistamines", "Allergy"),
}
UNIT = "Unit"


def shift(d, months):
    m = d.month - 1 + months
    return date(d.year + m // 12, m % 12 + 1, 1)


def read_monthly(path=CSV_PATH):
    """Returns (months, {code: [whole-unit demand per month]}), cleaned as described above."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))[:-1]                      # drop the partial last month
    codes = [c for c in rows[0] if c != "datum"]
    unknown = set(codes) - set(GROUPS)
    if unknown:
        raise ValueError(f"Unexpected columns in {path}: {sorted(unknown)}")
    values = {c: [float(r[c]) for r in rows] for c in codes}
    for i in range(1, len(rows) - 1):                            # fill the missing month
        if sum(values[c][i] for c in codes) < 5:
            for c in codes:
                values[c][i] = (values[c][i - 1] + values[c][i + 1]) / 2
    months = []
    for r in rows:
        y, m, _ = (int(x) for x in r["datum"].split("-"))
        months.append(shift(date(y, m, 1), SHIFT_MONTHS))
    series = {c: [int(round(v)) for v in values[c]] for c in codes}
    return months, series


def build(months, series):
    """Rows for Medicines and Demand_History."""
    medicines, history = [], []
    hid = 1
    for mid, code in enumerate(series, start=1):
        s = series[code]
        minimum = int(round(sum(s[-STOCK_MONTHS:]) / STOCK_MONTHS))
        name, category = GROUPS[code]
        medicines.append((mid, name, category, UNIT, minimum, int(round(minimum * STOCK_COVER)), months[-1]))
        for d, q in zip(months, s):
            history.append((hid, mid, d, q, q))
            hid += 1
    return medicines, history


def load(conn, run_ai=True):
    """Replace medicines, demand history, forecasts, dispensing and requests with the Kaggle data.
    Users are kept. Then trains the models so the site starts with AI forecasts."""
    medicines, history = build(*read_monthly())
    cur = conn.cursor()
    conn.start_transaction()
    try:
        # key-column conditions keep this valid under MySQL safe-update mode
        cur.execute("DELETE FROM Dispensing WHERE Dispense_ID > 0")
        cur.execute("DELETE FROM Restock_Requests WHERE Request_ID > 0")
        cur.execute("DELETE FROM Forecasts WHERE Forecast_ID > 0")
        cur.execute("DELETE FROM Demand_History WHERE History_ID > 0")
        cur.execute("DELETE FROM Medicines WHERE Medicine_ID > 0")
        cur.executemany("INSERT INTO Medicines (Medicine_ID, Medicine_Name, Category, Unit, "
                        "Minimum_Stock, Current_Stock, Last_Updated) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        medicines)
        cur.executemany("INSERT INTO Demand_History (History_ID, Medicine_ID, `Date`, "
                        "Quantity_Requested, Quantity_Dispensed) VALUES (%s, %s, %s, %s, %s)", history)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    summary = None
    if run_ai:
        import ai_forecast
        summary = ai_forecast.run(conn)
    return {"medicines": len(medicines), "history": len(history), "ai": summary}

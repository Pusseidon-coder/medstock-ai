"""Tests for 2_Website/load_kaggle.py. No MySQL needed.

Run from the project root:
    2_Website\\.venv\\Scripts\\python -m unittest tests.test_load_kaggle -v
"""
import csv
import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "2_Website"))

import ai_forecast  # noqa: E402
import load_kaggle as lk  # noqa: E402


class FakeCursor:
    def __init__(self, conn):
        self.conn, self.result = conn, []

    def execute(self, sql, params=()):
        self.conn.statements.append(sql)
        if sql.startswith("SELECT Medicine_ID, `Date`"):
            self.result = [{"Medicine_ID": h[1], "Date": h[2], "Quantity_Requested": h[3]}
                           for h in self.conn.history]
        elif "MAX(Forecast_ID)" in sql:
            self.result = [(0,)]
        elif sql.startswith("INSERT INTO Forecasts"):
            self.conn.forecasts.append(params)

    def executemany(self, sql, rows):
        self.conn.statements.append(sql)
        if "INTO Medicines" in sql:
            self.conn.medicines = list(rows)
        elif "INTO Demand_History" in sql:
            self.conn.history = list(rows)

    def fetchall(self):
        return self.result

    def fetchone(self):
        return self.result[0]


class FakeConn:
    def __init__(self):
        self.statements, self.medicines, self.history, self.forecasts = [], [], [], []
        self.commits = 0

    def cursor(self, dictionary=False):
        return FakeCursor(self)

    def start_transaction(self):
        pass

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


class TestReadMonthly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.months, cls.series = lk.read_monthly()

    def test_shape(self):
        self.assertEqual(len(self.series), 8)
        self.assertEqual(set(self.series), set(lk.GROUPS))
        self.assertEqual(len(self.months), 69)                     # Oct 2019 partial month dropped
        self.assertTrue(all(len(s) == 69 for s in self.series.values()))

    def test_dates_shifted_whole_years(self):
        self.assertEqual(self.months[0], date(2021, 1, 1))         # source Jan 2014
        self.assertEqual(self.months[-1], date(2026, 9, 1))        # source Sep 2019
        self.assertEqual(self.months[36], date(2024, 1, 1))        # source Jan 2017, same calendar month

    def test_missing_month_filled_and_no_zeros(self):
        i = self.months.index(date(2024, 1, 1))
        for code, s in self.series.items():
            self.assertGreater(s[i], 0, code)
            self.assertTrue(all(v > 0 for v in s), code)           # the models divide by last month

    def test_values_match_source(self):
        with open(lk.CSV_PATH, newline="", encoding="utf-8") as f:
            first = next(csv.DictReader(f))
        for code in self.series:
            self.assertEqual(self.series[code][0], int(round(float(first[code]))), code)

    def test_unexpected_column_is_refused(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as f:
            f.write("datum,XYZ\n2014-01-31,1\n2014-02-28,2\n")
        try:
            with self.assertRaises(ValueError):
                lk.read_monthly(f.name)
        finally:
            os.remove(f.name)


class TestBuild(unittest.TestCase):
    def test_stock_rule(self):
        months = [date(2026, m, 1) for m in range(1, 5)]
        meds, hist = lk.build(months, {"R06": [10, 20, 30, 40]})
        self.assertEqual(meds[0][4], 30)                           # minimum = mean of last 3 months
        self.assertEqual(meds[0][5], 75)                           # current = 2.5 x minimum
        self.assertIsInstance(meds[0][5], int)
        self.assertEqual(meds[0][6], date(2026, 4, 1))
        self.assertEqual(len(hist), 4)
        self.assertTrue(all(h[3] == h[4] for h in hist))          # dispensed = requested


class TestLoad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._metrics = ai_forecast.METRICS_FILE
        ai_forecast.METRICS_FILE = os.path.join(tempfile.gettempdir(), "medstock_test_metrics.json")
        cls.conn = FakeConn()
        cls.result = lk.load(cls.conn)

    @classmethod
    def tearDownClass(cls):
        ai_forecast.METRICS_FILE = cls._metrics

    def test_old_data_is_cleared_first_in_fk_order(self):
        deletes = [s.split()[2] for s in self.conn.statements if s.startswith("DELETE FROM")]
        self.assertEqual(deletes[:5], ["Dispensing", "Restock_Requests", "Forecasts",
                                       "Demand_History", "Medicines"])
        self.assertTrue(all("WHERE" in s for s in self.conn.statements if s.startswith("DELETE")))

    def test_rows_loaded(self):
        self.assertEqual(self.result["medicines"], 8)
        self.assertEqual(self.result["history"], 8 * 69)

    def test_models_trained_and_cnn_selected(self):
        ai = self.result["ai"]
        self.assertTrue(ai["deep_models"])
        self.assertEqual(ai["saved"], 8 * ai_forecast.HORIZON)
        self.assertEqual(ai["best"], min(ai["metrics"], key=lambda k: ai["metrics"][k]["WAPE"]))
        self.assertEqual(ai["best"], "CNN")
        first = min(f[2] for f in self.conn.forecasts)
        self.assertEqual(first, date(2026, 10, 1))                 # month after the history ends


if __name__ == "__main__":
    unittest.main()

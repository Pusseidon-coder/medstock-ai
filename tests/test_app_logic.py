"""Tests for app.py logic with the database replaced by a fake. No MySQL needed.

Run from the project root:
    2_Website\\.venv\\Scripts\\python -m unittest tests.test_app_logic -v

These check the Python logic (what is locked, what is updated, what is refused).
They do not replace the system tests that run against a real MySQL database.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "2_Website"))

import app as site  # noqa: E402


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.last = ""

    def execute(self, sql, params=()):
        self.last = sql
        self.conn.statements.append((sql, params))

    def fetchone(self):
        for key, row in self.conn.rows.items():
            if key in self.last:
                return row
        return None


class FakeConn:
    """Records every statement; `rows` maps a piece of SQL text to the row it returns."""

    def __init__(self, rows):
        self.rows, self.statements = rows, []
        self.commits = self.rollbacks = 0
        self.closed = False

    def start_transaction(self):
        pass

    def cursor(self, dictionary=False):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True

    def sql(self):
        return [s for s, _ in self.statements]


PENDING = {"FROM Restock_Requests": {"Medicine_ID": 7, "Quantity": 50, "Supplier_ID": 2},
           "FROM Suppliers": {"Supplier_Name": "Gulf Medical Supplies"}}


class TestDecideRequest(unittest.TestCase):
    def decide(self, rows, decision):
        conn = FakeConn(rows)
        with mock.patch.object(site, "get_conn", return_value=conn):
            ok, msg = site.decide_request(12, decision, "ok", 3)
        return conn, ok, msg

    def test_approve_locks_then_updates_in_one_transaction(self):
        conn, ok, msg = self.decide(PENDING, "Approved")
        self.assertTrue(ok)
        sql = conn.sql()
        self.assertIn("FOR UPDATE", sql[0])                      # request row is locked first
        self.assertIn("Status = 'Pending'", sql[0])
        self.assertEqual(sum("UPDATE Medicines" in s for s in sql), 1)
        self.assertEqual(sum("UPDATE Restock_Requests" in s for s in sql), 1)
        self.assertEqual((conn.commits, conn.rollbacks), (1, 0))
        self.assertTrue(conn.closed)
        stock_update = next(p for s, p in conn.statements if "UPDATE Medicines" in s)
        self.assertEqual(stock_update, (50, 7))
        self.assertIn("50 units delivered", msg)

    def test_already_decided_request_changes_nothing(self):
        conn, ok, msg = self.decide({}, "Approved")              # no pending row found
        self.assertFalse(ok)
        self.assertFalse(any(s.startswith("UPDATE") for s in conn.sql()))  # only the locking SELECT ran
        self.assertEqual((conn.commits, conn.rollbacks), (0, 1))
        self.assertIn("already decided", msg)

    def test_reject_does_not_touch_stock(self):
        conn, ok, _ = self.decide(PENDING, "Rejected")
        self.assertTrue(ok)
        self.assertFalse(any("UPDATE Medicines" in s for s in conn.sql()))
        self.assertEqual(sum("UPDATE Restock_Requests" in s for s in conn.sql()), 1)
        self.assertEqual(conn.commits, 1)


class TestFormValidation(unittest.TestCase):
    def setUp(self):
        site.app.config["TESTING"] = True
        self.client = site.app.test_client()

    def login(self, role):
        with self.client.session_transaction() as s:
            s.update(user_id=1, name="Tester", role=role)

    def test_warehouse_rejects_bad_quantity(self):
        self.login("Warehouse Officer")
        for qty in ("abc", "", "0", "-5"):
            with mock.patch.object(site, "execute") as execute:
                r = self.client.post("/warehouse", data={"medicine_id": "1", "quantity": qty})
            self.assertEqual(r.status_code, 302, qty)
            execute.assert_not_called()

    def test_warehouse_accepts_good_request(self):
        self.login("Warehouse Officer")
        with mock.patch.object(site, "execute") as execute:
            r = self.client.post("/warehouse", data={"medicine_id": "1", "quantity": "40",
                                                     "supplier_id": "", "reason": "low"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(execute.call_args[0][1], (1, 40, None, "low", 1))

    def test_pharmacist_rejects_bad_quantity(self):
        self.login("Pharmacist")
        with mock.patch.object(site, "dispense") as dispense:
            r = self.client.post("/pharmacist", data={"medicine_id": "1", "quantity": "two"})
        self.assertEqual(r.status_code, 302)
        dispense.assert_not_called()

    def test_manager_ignores_bad_request_id(self):
        self.login("Hospital Manager")
        with mock.patch.object(site, "decide_request") as decide:
            r = self.client.post("/manager", data={"request_id": "x", "decision": "Approved"})
        self.assertEqual(r.status_code, 302)
        decide.assert_not_called()

    def test_reports_with_no_medicines_does_not_crash(self):
        self.login("Hospital Manager")
        with mock.patch.object(site, "query", return_value=[]):
            r = self.client.get("/reports?medicine_id=abc")
        self.assertEqual(r.status_code, 200)


if __name__ == "__main__":
    unittest.main()

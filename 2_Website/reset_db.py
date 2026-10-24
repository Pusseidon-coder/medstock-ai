"""Rebuild the medstock_ai database from 1_Database/01, 02, 03 (same as running them in Workbench).
WARNING: deletes all current data (stock changes, dispensing, requests) and restores the original data.
Run with reset_db.bat."""
import os
import sys

import mysql.connector

import config

HERE = os.path.dirname(os.path.abspath(__file__))
SQL_DIR = os.path.join(HERE, "..", "1_Database")
FILES = ["01_medstock_ai_excel_match.sql", "02_app_tables.sql", "03_merge_inventory.sql"]


def statements(sql):
    """Split a script into statements on ';', ignoring ';' inside quotes and -- comments."""
    out, buf, quote, i = [], [], None, 0
    while i < len(sql):
        c = sql[i]
        if quote:
            buf.append(c)
            if c == quote:
                quote = None
        elif c in ("'", '"', "`"):
            quote = c
            buf.append(c)
        elif c == "-" and sql[i:i + 2] == "--":
            j = sql.find("\n", i)
            i = len(sql) if j == -1 else j
            continue
        elif c == ";":
            s = "".join(buf).strip()
            if s:
                out.append(s)
            buf = []
        else:
            buf.append(c)
        i += 1
    s = "".join(buf).strip()
    if s:
        out.append(s)
    return out


def main():
    db = dict(config.DB_CONFIG)
    db.pop("database", None)  # 01 drops and recreates it
    db["password"] = os.environ.get("MYSQL_PASSWORD", db["password"])
    conn = mysql.connector.connect(**db)
    cur = conn.cursor()
    for name in FILES:
        with open(os.path.join(SQL_DIR, name), encoding="utf-8") as f:
            stmts = statements(f.read())
        for s in stmts:
            cur.execute(s)
            if cur.with_rows:
                cur.fetchall()
        conn.commit()
        print(f"  OK  {name}  ({len(stmts)} statements)")
    conn.close()
    metrics = os.path.join(HERE, "model_metrics.json")
    if os.path.exists(metrics):
        os.remove(metrics)
    print("\nDatabase restored to the original data.")


if __name__ == "__main__":
    try:
        main()
    except mysql.connector.Error as e:
        print(f"\nMySQL error: {e}")
        sys.exit(1)

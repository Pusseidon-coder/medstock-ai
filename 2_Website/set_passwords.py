"""Set a different password for each role (run with set_passwords.bat).

Password policy:
  - at most 8 characters (and at least 4)
  - Hospital Manager  -> must end with %
  - Pharmacist        -> must end with &
  - Warehouse Officer -> must end with $
Passwords are stored only as hashes in the Users table, never in code.
"""
import getpass
import os
import sys

import mysql.connector
from werkzeug.security import generate_password_hash

import config

POLICY = {  # role -> required last character
    "Hospital Manager": "%",
    "Pharmacist": "&",
    "Warehouse Officer": "$",
}
MAX_LEN, MIN_LEN = 8, 4


def check_policy(role, pw):
    """Return an error message, or None if the password follows the policy."""
    if len(pw) > MAX_LEN:
        return f"must be at most {MAX_LEN} characters"
    if len(pw) < MIN_LEN:
        return f"must be at least {MIN_LEN} characters"
    if not pw.endswith(POLICY[role]):
        return f"must end with {POLICY[role]}"
    return None


def ask(role):
    while True:
        pw = getpass.getpass(f"  New password for {role} (max {MAX_LEN}, ends with {POLICY[role]}): ")
        err = check_policy(role, pw)
        if err:
            print(f"    Rejected: password {err}.")
            continue
        if getpass.getpass("  Type it again: ") != pw:
            print("    Passwords don't match, try again.")
            continue
        return pw


def main():
    db = dict(config.DB_CONFIG)
    db["password"] = os.environ.get("MYSQL_PASSWORD", db["password"])
    conn = mysql.connector.connect(**db)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT User_ID, Username, Role FROM Users ORDER BY User_ID")
    users = cur.fetchall()
    if not users:
        print("No users yet - start the site once with run.bat, then run this again.")
        return
    print("\nTyping is hidden while you enter a password.\n")
    for role in POLICY:
        targets = [u for u in users if u["Role"] == role]
        if not targets:
            continue
        print(f"{role}  (users: {', '.join(u['Username'] for u in targets)})")
        pw = ask(role)
        h = generate_password_hash(pw)
        w = conn.cursor()
        for u in targets:
            w.execute("UPDATE Users SET Password_Hash = %s WHERE User_ID = %s", (h, u["User_ID"]))
        conn.commit()
        print("    Saved.\n")
    conn.close()
    print("Done. Each role now has its own password.")


if __name__ == "__main__":
    try:
        main()
    except mysql.connector.Error as e:
        print(f"\nMySQL error: {e}")
        sys.exit(1)

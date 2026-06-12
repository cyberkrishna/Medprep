"""Create / reset tester accounts with email + password login.

Upserts a fixed set of accounts (5 testers + 1 admin) into the `users`
collection with PBKDF2-hashed passwords, so the email+password login endpoint
(`POST /api/auth/password`) can authenticate them. Existing question/attempt
data is untouched; only the listed users are created or have their password
reset.

Usage (from backend/, venv active):
    # local MongoDB
    python -m scripts.create_users

    # against Atlas (the deployed database)
    python -m scripts.create_users --target "mongodb+srv://user:pass@cluster.mongodb.net"

Pass --password to set a shared password for every account (default below).
Re-runnable: re-running resets the passwords to the current values.
"""

import argparse
from datetime import datetime, timezone

from pymongo import MongoClient

from app.core.security import hash_password

# email -> display name. The admin email must also be in the backend's
# ADMIN_EMAILS env for the admin role to stick on login.
ADMIN_EMAIL = "murarinallamalli15@gmail.com"
TESTERS = {
    "tester1@medprep.app": "Tester One",
    "tester2@medprep.app": "Tester Two",
    "tester3@medprep.app": "Tester Three",
    "tester4@medprep.app": "Tester Four",
    "tester5@medprep.app": "Tester Five",
}
DEFAULT_PASSWORD = "MedPrep2026!"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target", default="mongodb://localhost:27017",
                    help="MongoDB URI (default: local). Use the Atlas URI to seed prod.")
    ap.add_argument("--db", default="medprep", help="database name")
    ap.add_argument("--password", default=DEFAULT_PASSWORD,
                    help="shared password for all accounts")
    ap.add_argument("--admin-email", default=ADMIN_EMAIL,
                    help="email that gets the admin role")
    args = ap.parse_args()

    db = MongoClient(args.target)[args.db]
    pw_hash = hash_password(args.password)
    now = datetime.now(timezone.utc)

    accounts = [(args.admin_email.lower(), "Murari (Admin)", "admin")]
    accounts += [(email, name, "student") for email, name in TESTERS.items()]

    for email, name, role in accounts:
        db.users.update_one(
            {"email": email},
            {
                "$set": {
                    "name": name,
                    "role": role,
                    "password_hash": pw_hash,
                    "profile_image": "",
                },
                "$setOnInsert": {"email": email, "created_at": now},
            },
            upsert=True,
        )

    print(f"Seeded {len(accounts)} accounts into '{args.db}'. Credentials:\n")
    print(f"  {'EMAIL':<32} {'PASSWORD':<16} ROLE")
    print(f"  {'-' * 30:<32} {'-' * 14:<16} ----")
    for email, _name, role in accounts:
        print(f"  {email:<32} {args.password:<16} {role}")
    print("\nShare these with testers. The admin email also needs to be in the")
    print("backend's ADMIN_EMAILS env for the admin tab to appear.")


if __name__ == "__main__":
    main()

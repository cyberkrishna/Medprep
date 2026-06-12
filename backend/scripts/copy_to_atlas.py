"""Copy the question bank from a source MongoDB to a target (e.g. Atlas).

Only the `questions` collection is copied — that's the shared content. Users,
test sessions, attempts and analytics are per-deployment runtime data and are
left out, so the deployed app starts with a clean user state but the full bank.

Documents are upserted by `_id`, so re-running is safe and incremental. The
deployed backend creates the needed indexes itself on startup (ensure_indexes).

Usage (from backend/, venv active):
    python -m scripts.copy_to_atlas --target "mongodb+srv://user:pass@cluster.mongodb.net" \
        [--source mongodb://localhost:27017] [--db medprep]
"""

import argparse

from pymongo import MongoClient, UpdateOne


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target", required=True, help="target MongoDB URI (Atlas)")
    ap.add_argument("--source", default="mongodb://localhost:27017",
                    help="source MongoDB URI (default: local)")
    ap.add_argument("--db", default="medprep", help="database name on both ends")
    ap.add_argument("--batch", type=int, default=1000)
    args = ap.parse_args()

    src = MongoClient(args.source)[args.db]
    dst = MongoClient(args.target)[args.db]

    total = src.questions.count_documents({})
    print(f"Source has {total} questions. Copying to target '{args.db}'...")

    copied = 0
    batch: list[UpdateOne] = []
    for doc in src.questions.find({}):
        batch.append(UpdateOne({"_id": doc["_id"]}, {"$set": doc}, upsert=True))
        if len(batch) >= args.batch:
            dst.questions.bulk_write(batch, ordered=False)
            copied += len(batch)
            batch = []
            print(f"  {copied}/{total}")
    if batch:
        dst.questions.bulk_write(batch, ordered=False)
        copied += len(batch)

    target_total = dst.questions.count_documents({})
    print(f"Done. Upserted {copied}. Target now has {target_total} questions.")
    print("The backend will create indexes automatically on first startup.")


if __name__ == "__main__":
    main()

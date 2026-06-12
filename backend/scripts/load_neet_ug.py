"""Load NEET UG (undergraduate) questions into MongoDB.

MedMCQA is postgraduate (AIIMS / NEET-PG), so it can't populate the NEET UG
bank. This loader uses the `sweatSmile/neet-biology-qa` dataset — clean
NEET-UG-level biology MCQs with four options and a letter answer key — via
the Hugging Face datasets-server API.

Limitations:
- Biology only (NEET UG also has Physics and Chemistry). Add equivalent
  datasets for those subjects the same way when available.
- The dataset has no explanations or difficulty labels. Explanations are left
  blank; difficulty is a deterministic hash placeholder (same scheme as the
  MedMCQA loader) so the difficulty filter works.
- `source_id` is a hash of the question text, making re-runs idempotent.

Usage (from backend/, venv active, Mongo running):
    python -m scripts.load_neet_ug --count 793
"""

import argparse
import asyncio
import hashlib
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import get_db  # noqa: E402
from app.models.schemas import QuestionCreate, QuestionOption  # noqa: E402
from scripts.load_medmcqa import assign_difficulty  # noqa: E402

API_URL = "https://datasets-server.huggingface.co/rows"
DATASET = "sweatSmile/neet-biology-qa"
PAGE_SIZE = 100


def map_row(row: dict) -> tuple[str, QuestionCreate] | None:
    """Return (source_id, QuestionCreate) or None if the row is unusable."""
    question_text = (row.get("question") or "").strip()
    choices = row.get("choices") or []
    answer = (row.get("answer") or "").strip().upper()
    if len(question_text) < 10 or len(choices) < 4 or answer not in "ABCD":
        return None
    if answer == "" or ord(answer) - ord("A") >= len(choices):
        return None

    options = [
        QuestionOption(key=chr(ord("A") + i), text=str(c).strip())
        for i, c in enumerate(choices)
        if str(c).strip()
    ]
    if len(options) < 4:
        return None

    source_id = "neetbio-" + hashlib.sha1(question_text.encode()).hexdigest()[:16]
    subject = (row.get("subject") or "Biology").strip().capitalize() or "Biology"
    return source_id, QuestionCreate(
        question_text=question_text,
        options=options,
        correct_answers=[answer],
        explanation="",
        exam_type="NEET_UG",
        subject=subject,
        topic=subject,  # dataset has no finer topic; subject doubles as topic
        difficulty=assign_difficulty(source_id),
        question_type="single_correct",
        tags=["neet-ug", "previous-year"],
    )


def fetch_page(offset: int, retries: int = 4) -> list[dict]:
    params = {
        "dataset": DATASET,
        "config": "default",
        "split": "train",
        "offset": offset,
        "length": PAGE_SIZE,
    }
    for attempt in range(retries):
        try:
            resp = requests.get(API_URL, params=params, timeout=30)
            resp.raise_for_status()
            return [r["row"] for r in resp.json()["rows"]]
        except (requests.RequestException, KeyError) as exc:
            if attempt == retries - 1:
                raise
            wait = 5 * (attempt + 1)
            print(f"  retrying offset {offset} in {wait}s after error: {exc}")
            time.sleep(wait)
    return []


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=793, help="questions to load")
    args = parser.parse_args()

    db = get_db()
    existing: set[str] = set()
    async for doc in db.questions.find(
        {"source_id": {"$exists": True}}, {"source_id": 1}
    ):
        existing.add(doc["source_id"])

    inserted = skipped = invalid = 0
    offset = 0
    while inserted < args.count:
        rows = fetch_page(offset)
        if not rows:
            print("Reached the end of the dataset.")
            break
        offset += len(rows)

        docs = []
        now = datetime.now(timezone.utc)
        for row in rows:
            try:
                mapped = map_row(row)
            except ValidationError:
                mapped = None
            if mapped is None:
                invalid += 1
                continue
            source_id, q = mapped
            if source_id in existing:
                skipped += 1
                continue
            doc = q.model_dump(mode="json")
            doc.update(
                source_id=source_id,
                created_by="neet-ug-loader",
                created_at=now,
                updated_at=now,
                is_deleted=False,
            )
            docs.append(doc)
            existing.add(source_id)
            if inserted + len(docs) >= args.count:
                break

        if docs:
            await db.questions.insert_many(docs)
            inserted += len(docs)
        print(f"  offset {offset}: inserted {inserted}/{args.count}")
        time.sleep(1)  # be gentle with the API

    await db.questions.create_index("source_id", sparse=True)
    print(
        f"Done. Inserted {inserted} NEET UG questions "
        f"(skipped {skipped} already loaded, {invalid} unusable rows)."
    )


if __name__ == "__main__":
    asyncio.run(main())

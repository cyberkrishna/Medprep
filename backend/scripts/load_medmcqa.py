"""Load previous-year exam questions from the MedMCQA dataset into MongoDB.

MedMCQA (https://huggingface.co/datasets/openlifescienceai/medmcqa) is the
spec's primary data source: ~183k AIIMS / NEET-PG previous-year recall
questions with options, the correct answer, explanations, and subject/topic
tags. Rows are fetched from the Hugging Face datasets-server API, so no
parquet tooling is needed.

Mapping notes:
- choice_type == "multi" rows are skipped: the dataset stores only a single
  correct-option index, so multi-correct rows can't be represented faithfully.
- The dataset has no difficulty labels. Difficulty is assigned with a
  deterministic hash of the source id (30% easy / 45% medium / 25% hard) so
  the difficulty filter works; replace with curated labels when available.
- question_type is "clinical_scenario" when the stem reads like a patient
  case, otherwise "single_correct".
- Each document keeps the dataset row id in `source_id`, making re-runs
  idempotent (already-loaded rows are skipped).

Usage (from backend/, venv active, Mongo running):
    python -m scripts.load_medmcqa --count 5000
"""

import argparse
import asyncio
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import get_db  # noqa: E402
from app.models.schemas import QuestionCreate, QuestionOption  # noqa: E402

API_URL = "https://datasets-server.huggingface.co/rows"
DATASET = "openlifescienceai/medmcqa"
PAGE_SIZE = 100  # API maximum

CLINICAL_PATTERN = re.compile(
    r"\b(\d+[\s-]*(?:year|yr|month|day)s?[\s-]*old|patient|presents? with|"
    r"complain(?:s|ing) of|brought to|admitted)\b",
    re.IGNORECASE,
)


def assign_difficulty(source_id: str) -> str:
    """Deterministic placeholder distribution until curated labels exist."""
    bucket = sum(source_id.encode()) % 100
    if bucket < 30:
        return "easy"
    if bucket < 75:
        return "medium"
    return "hard"


def map_row(row: dict) -> QuestionCreate | None:
    """Convert one MedMCQA row to a QuestionCreate, or None if unusable."""
    if row.get("choice_type") == "multi":
        return None

    question_text = (row.get("question") or "").strip()
    if len(question_text) < 10:
        return None

    options = []
    for idx, key in enumerate(["opa", "opb", "opc", "opd"]):
        text = (row.get(key) or "").strip()
        if text:
            options.append(QuestionOption(key=chr(ord("A") + idx), text=text))
    cop = row.get("cop")
    if len(options) < 4 or not isinstance(cop, int) or not 0 <= cop <= 3:
        return None

    source_id = str(row.get("id", ""))
    qtype = (
        "clinical_scenario"
        if len(question_text) > 120 and CLINICAL_PATTERN.search(question_text)
        else "single_correct"
    )
    return QuestionCreate(
        question_text=question_text,
        options=options,
        correct_answers=[chr(ord("A") + cop)],
        explanation=(row.get("exp") or "").strip(),
        exam_type="NEET_PG",
        subject=(row.get("subject_name") or "General").strip() or "General",
        topic=(row.get("topic_name") or "").strip() or "General",
        difficulty=assign_difficulty(source_id),
        question_type=qtype,
        tags=["medmcqa", "previous-year"],
    )


def fetch_page(offset: int, retries: int = 3) -> list[dict]:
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
            print(f"  retrying offset {offset} after error: {exc}")
            time.sleep(2 * (attempt + 1))
    return []


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=5000, help="questions to load")
    parser.add_argument("--offset", type=int, default=0, help="dataset row offset")
    args = parser.parse_args()

    db = get_db()
    existing: set[str] = set()
    async for doc in db.questions.find(
        {"source_id": {"$exists": True}}, {"source_id": 1}
    ):
        existing.add(doc["source_id"])
    print(f"{len(existing)} MedMCQA questions already in the bank.")

    inserted = skipped = invalid = 0
    offset = args.offset
    while inserted < args.count:
        rows = fetch_page(offset)
        if not rows:
            print("Reached the end of the dataset.")
            break
        offset += len(rows)

        docs = []
        now = datetime.now(timezone.utc)
        for row in rows:
            source_id = str(row.get("id", ""))
            if not source_id or source_id in existing:
                skipped += 1
                continue
            try:
                q = map_row(row)
            except ValidationError:
                q = None
            if q is None:
                invalid += 1
                continue
            doc = q.model_dump(mode="json")
            doc.update(
                source_id=source_id,
                created_by="medmcqa-loader",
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

    await db.questions.create_index("source_id", sparse=True)
    print(
        f"Done. Inserted {inserted} questions "
        f"(skipped {skipped} already loaded, {invalid} unusable rows)."
    )


if __name__ == "__main__":
    asyncio.run(main())

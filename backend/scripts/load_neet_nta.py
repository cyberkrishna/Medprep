"""Load authentic previous-year NEET UG papers (NTA) into MongoDB.

Sources (Hugging Face datasets-server API):
  - roshansk23/NEET_2021_QA_Dataset  (NTA NEET 2021 papers)
  - dalmeow/NEET_2020_QA_Dataset      (NTA NEET 2020 papers)

These are the genuine National Testing Agency NEET question papers
(file_name references the original nta.ac.in PDFs), with Physics, Chemistry,
Botany, and Zoology questions and a 1-indexed answer key. They are released
in many languages; each question carries its ISO-639-1 `language` code, so
the test engine's language filter keeps a single-language paper coherent.

Schema per row: language, category_en, question, options (4-item list),
answer ("1".."4"), file_name, original_question_num.

Limitations:
- No explanations in the source (explanation left blank).
- No difficulty labels (deterministic placeholder, as in the other loaders).
- Subject = normalized category_en; topic mirrors subject (no finer tag).

Usage (from backend/, venv active, Mongo running):
    python -m scripts.load_neet_nta            # load everything available
    python -m scripts.load_neet_nta --count 2000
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
PAGE_SIZE = 100

DATASETS = [
    ("roshansk23/NEET_2021_QA_Dataset", 2021),
    ("dalmeow/NEET_2020_QA_Dataset", 2020),
]

# category_en values seen in the data -> canonical subject
SUBJECT_MAP = {
    "physics": "Physics",
    "chemistry": "Chemistry",
    "biology": "Biology",
    "botany": "Botany",
    "zoology": "Zoology",
}


def map_row(row: dict, year: int) -> tuple[str, QuestionCreate] | None:
    question_text = (row.get("question") or "").strip()
    options_raw = row.get("options") or []
    answer = str(row.get("answer") or "").strip()
    category = str(row.get("category_en") or "").strip().lower()
    language = str(row.get("language") or "en").strip().lower() or "en"

    if len(question_text) < 5 or len(options_raw) < 2:
        return None
    if not answer.isdigit():
        return None
    answer_idx = int(answer) - 1  # source is 1-indexed
    if not 0 <= answer_idx < len(options_raw):
        return None

    options = [
        QuestionOption(key=chr(ord("A") + i), text=str(o).strip())
        for i, o in enumerate(options_raw)
        if str(o).strip()
    ]
    if answer_idx >= len(options) or len(options) < 2:
        return None

    subject = SUBJECT_MAP.get(category, "General")
    fingerprint = f"{row.get('file_name', '')}|{row.get('original_question_num', '')}|{language}|{question_text}"
    source_id = "neetnta-" + hashlib.sha1(fingerprint.encode()).hexdigest()[:16]

    return source_id, QuestionCreate(
        question_text=question_text,
        options=options,
        correct_answers=[chr(ord("A") + answer_idx)],
        explanation="",
        exam_type="NEET_UG",
        subject=subject,
        topic=subject,
        difficulty=assign_difficulty(source_id),
        question_type="single_correct",
        tags=["neet-ug", "previous-year", "nta", str(year)],
        year=year,
        language=language,
    )


def fetch_page(dataset: str, offset: int, retries: int = 6) -> list[dict] | None:
    """Return rows, or None if the page can't be fetched (caller should stop
    this dataset gracefully rather than crash). Backs off on HTTP 429."""
    params = {
        "dataset": dataset,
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
                print(f"  giving up on {dataset} at offset {offset}: {exc}")
                return None
            wait = 10 * (attempt + 1)  # 10,20,30,40,50s — ride out rate limits
            print(f"  retrying {dataset} offset {offset} in {wait}s: {exc}")
            time.sleep(wait)
    return None


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=0, help="max to load (0 = all)")
    args = parser.parse_args()
    cap = args.count or float("inf")

    db = get_db()
    existing: set[str] = set()
    async for doc in db.questions.find(
        {"source_id": {"$exists": True}}, {"source_id": 1}
    ):
        existing.add(doc["source_id"])
    print(f"{len(existing)} sourced questions already in the bank.")

    inserted = skipped = invalid = 0
    by_lang: dict[str, int] = {}

    for dataset, year in DATASETS:
        if inserted >= cap:
            break
        print(f"Loading {dataset} ...")
        offset = 0
        while inserted < cap:
            rows = fetch_page(dataset, offset)
            if rows is None:
                print(f"  stopping {dataset} early (fetch failed); moving on.")
                break
            if not rows:
                break  # genuine end of dataset
            offset += len(rows)

            docs = []
            now = datetime.now(timezone.utc)
            for row in rows:
                try:
                    mapped = map_row(row, year)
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
                    created_by="neet-nta-loader",
                    created_at=now,
                    updated_at=now,
                    is_deleted=False,
                )
                docs.append(doc)
                existing.add(source_id)
                by_lang[q.language] = by_lang.get(q.language, 0) + 1
                if inserted + len(docs) >= cap:
                    break

            if docs:
                await db.questions.insert_many(docs)
                inserted += len(docs)
            print(f"  {dataset} offset {offset}: inserted {inserted} total")
            time.sleep(2)  # gentle pacing to avoid HF rate limits

    await db.questions.create_index("source_id", sparse=True)
    await db.questions.create_index([("exam_type", 1), ("language", 1)])
    print(
        f"Done. Inserted {inserted} NTA NEET questions "
        f"(skipped {skipped} already loaded, {invalid} unusable)."
    )
    print("By language: " + ", ".join(f"{k}={v}" for k, v in sorted(by_lang.items())))


if __name__ == "__main__":
    asyncio.run(main())

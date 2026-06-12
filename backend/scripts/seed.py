"""Seed the question bank from seed/sample_questions.csv without going through
the API. Useful for first-run local development.

Usage (from backend/, with the venv active and Mongo running):
    python -m scripts.seed
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import get_db  # noqa: E402
from app.services.importer import import_questions  # noqa: E402

CSV_PATH = Path(__file__).resolve().parents[2] / "seed" / "sample_questions.csv"


async def main() -> None:
    data = CSV_PATH.read_bytes()
    db = get_db()
    report = await import_questions(db, data, CSV_PATH.name, created_by="seed-script")
    print(f"Inserted: {report.inserted}, failed: {report.failed}")
    for err in report.errors:
        print(f"  row {err['row']}: {err['error']}")


if __name__ == "__main__":
    asyncio.run(main())

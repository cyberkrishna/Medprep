"""Bulk question import from CSV or XLSX.

Expected columns (see seed/sample_questions.csv for a working example):
  question_text, option_a..option_e, correct_answers ("A" or "A|C"),
  explanation, exam_type, subject, topic, subtopic, difficulty,
  question_type, tags ("tag1|tag2"), year, image_url, assertion, reason

Rows are validated individually; one bad row doesn't abort the import.
"""

import csv
import io
from datetime import datetime, timezone
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase
from openpyxl import load_workbook
from pydantic import ValidationError

from ..models.schemas import ImportReport, QuestionCreate, QuestionOption

OPTION_COLUMNS = ["option_a", "option_b", "option_c", "option_d", "option_e"]


def _rows_from_csv(data: bytes) -> list[dict]:
    text = data.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def _rows_from_xlsx(data: bytes) -> list[dict]:
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    header = [str(h).strip().lower() if h is not None else "" for h in next(rows_iter)]
    rows = []
    for raw in rows_iter:
        if raw is None or all(v is None for v in raw):
            continue
        rows.append({header[i]: raw[i] for i in range(min(len(header), len(raw)))})
    return rows


def _parse_row(row: dict) -> QuestionCreate:
    def s(key: str) -> str:
        v = row.get(key)
        return str(v).strip() if v is not None else ""

    options = []
    for idx, col in enumerate(OPTION_COLUMNS):
        text = s(col)
        if text:
            options.append(QuestionOption(key=chr(ord("A") + idx), text=text))

    correct = [c.strip().upper() for c in s("correct_answers").split("|") if c.strip()]
    tags = [t.strip() for t in s("tags").split("|") if t.strip()]
    year_raw = s("year")

    return QuestionCreate(
        question_text=s("question_text"),
        options=options,
        correct_answers=correct,
        explanation=s("explanation"),
        exam_type=s("exam_type"),
        subject=s("subject"),
        topic=s("topic"),
        subtopic=s("subtopic"),
        difficulty=s("difficulty").lower(),
        question_type=s("question_type").lower(),
        tags=tags,
        year=int(float(year_raw)) if year_raw else None,
        image_url=s("image_url") or None,
        assertion=s("assertion") or None,
        reason=s("reason") or None,
    )


def _validate_semantics(q: QuestionCreate) -> None:
    option_keys = {o.key for o in q.options}
    bad = [c for c in q.correct_answers if c not in option_keys]
    if bad:
        raise ValueError(f"correct_answers {bad} not present in options {sorted(option_keys)}")
    if q.question_type.value != "multiple_correct" and len(q.correct_answers) != 1:
        raise ValueError(f"{q.question_type.value} questions must have exactly one correct answer")


async def import_questions(
    db: AsyncIOMotorDatabase, data: bytes, filename: str, created_by: str
) -> ImportReport:
    if filename.lower().endswith(".xlsx"):
        rows = _rows_from_xlsx(data)
    else:
        rows = _rows_from_csv(data)

    now = datetime.now(timezone.utc)
    docs: list[dict] = []
    errors: list[dict[str, Any]] = []

    for i, row in enumerate(rows, start=2):  # row 1 is the header
        try:
            q = _parse_row(row)
            _validate_semantics(q)
        except (ValidationError, ValueError, KeyError) as exc:
            errors.append({"row": i, "error": str(exc)})
            continue
        doc = q.model_dump(mode="json")
        doc.update(
            created_by=created_by,
            created_at=now,
            updated_at=now,
            is_deleted=False,
        )
        docs.append(doc)

    if docs:
        await db.questions.insert_many(docs)

    return ImportReport(inserted=len(docs), failed=len(errors), errors=errors[:50])

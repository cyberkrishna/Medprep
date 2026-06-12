"""Extract NEET question papers from PDF and pair them with an answer key.

This handles the NTA NEET (UG) booklet layout: A4, two columns, 200 questions
numbered 1-200 across four subjects (Physics 1-50, Chemistry 51-100,
Botany 101-150, Zoology 151-200), each with four options labelled (1)-(4).

The question paper PDF carries NO answer key, so a separate code-matched
answer-key PDF (Q.No -> option number table, e.g. Career Point / NTA) is
required and paired by question number. Questions whose answer is missing
from the key are skipped rather than guessed.

KNOWN LIMITATIONS (inherent to PDF extraction of these papers):
  - Scientific notation, fractions, and truth tables are flattened/garbled
    (e.g. "4x10^-7" -> "410-7"). Physics/Chemistry are most affected.
  - Figures/diagrams are lost; questions that depend on them are incomplete.
Loaded questions are tagged `extraction: "pdf"` and `needs_review: True` so
they can be audited or filtered later.

Usage (from backend/, venv active, Mongo running):
    python -m scripts.load_neet_pdf \
        --paper seed/pw_pdfs/neet2024_1.pdf \
        --key   seed/pw_pdfs/ans_T3_careerpoint.pdf \
        --code T3 --year 2024
"""

import argparse
import asyncio
import hashlib
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import get_db  # noqa: E402
from app.models.schemas import QuestionCreate, QuestionOption  # noqa: E402
from scripts.load_medmcqa import assign_difficulty  # noqa: E402

OPTION_RE = re.compile(r"\((\d)\)")
# A line that begins a question: "12." optionally indented.
QNUM_RE = re.compile(r"(?m)^\s*(\d{1,3})\.\s")

# Header/footer/section noise to drop before parsing question blocks.
NOISE_RE = re.compile(
    r"NEET\s*\(UG\)|Code\s*-|Career\s*Point|www\.|"
    r"^\s*(PHYSICS|CHEMISTRY|BOTANY|ZOOLOGY|BIOLOGY|SICS|MISTRY|TANY|OLOGY|SECTION.*)\s*$|"
    r"^\s*Test\s+Booklet|^\s*DURATION|^\s*DATE\s*:",
    re.IGNORECASE | re.MULTILINE,
)


def _strip_noise(text: str) -> str:
    return "\n".join(
        ln for ln in text.splitlines() if ln.strip() and not NOISE_RE.search(ln)
    )


def subject_for(qno: int, pattern: str = "neet200") -> str:
    """Map a question number to its subject.

    neet200 (2021-2024): 50 each — Physics 1-50, Chemistry 51-100,
        Botany 101-150, Zoology 151-200.
    neet180 (2013-2020): 45 Physics, 45 Chemistry, 90 Biology —
        Physics 1-45, Chemistry 46-90, Botany 91-135, Zoology 136-180.
    """
    if pattern == "neet180":
        if qno <= 45:
            return "Physics"
        if qno <= 90:
            return "Chemistry"
        if qno <= 135:
            return "Botany"
        return "Zoology"
    # neet200
    if qno <= 50:
        return "Physics"
    if qno <= 100:
        return "Chemistry"
    if qno <= 150:
        return "Botany"
    return "Zoology"


def linear_text(paper_pdf: str) -> str:
    """Column-aware linear text: for each page, left column then right column.
    This preserves the 1..200 reading order that a naive extract scrambles."""
    parts: list[str] = []
    with pdfplumber.open(paper_pdf) as pdf:
        for page in pdf.pages:
            full = page.extract_text() or ""
            # Skip the instruction pages — their numbered list (1., 2., 3.)
            # would otherwise be parsed as questions.
            if "GENERAL INSTRUCTION" in full.upper():
                continue
            w, h = page.width, page.height
            mid = w / 2
            left = page.crop((0, 0, mid, h)).extract_text() or ""
            right = page.crop((mid, 0, w, h)).extract_text() or ""
            parts.append(left)
            parts.append(right)
    return _strip_noise("\n".join(parts))


INLINE_ANS_RE = re.compile(r"Ans[\.:]?\s*\(?\s*([1-4])\s*\)?", re.IGNORECASE)


def _table_from_text(text: str) -> dict[int, int]:
    """Parse a 'QNo Ans' table out of arbitrary text (paper-embedded or key PDF).
    Restricts to the region after a QN/ANS/KEY header when one is present, to
    avoid mistaking option markers for answers."""
    upper = text.upper()
    start = 0
    for marker in ("QN ANS", "QNO ANS", "Q.NO", "ANSWER KEY", "KEY"):
        idx = upper.find(marker)
        if idx != -1:
            start = idx
            break
    region = text[start:]
    key: dict[int, int] = {}
    for line in region.splitlines():
        for q, a in re.findall(r"(\d{1,3})\s+([1-4])(?!\d)", line):
            qno = int(q)
            if 1 <= qno <= 200 and qno not in key:
                key[qno] = int(a)
    return key


def parse_answer_key(key_pdf: str) -> dict[int, int]:
    """Return {question_number: option_number(1-4)} from a separate key PDF."""
    with pdfplumber.open(key_pdf) as pdf:
        text = "\n".join((pg.extract_text() or "") for pg in pdf.pages)
    return _table_from_text(text)


def parse_questions(text: str) -> dict[int, dict]:
    """Split the linear text into {qno: {stem, options[]}} using the 1..200
    numbering as sequential anchors (so stray numbers inside text are ignored)."""
    # Find candidate markers with their positions.
    markers = [(int(m.group(1)), m.start(), m.end()) for m in QNUM_RE.finditer(text)]

    # Tolerant monotonic walk: accept a marker if its number advances past the
    # last accepted one by a small gap. This rides over the occasional garbled
    # marker (a missing/duplicated number) instead of halting on the first gap,
    # while still rejecting stray large numbers from figures/years.
    chosen: list[tuple[int, int, int]] = []
    last = 0
    for num, start, end in markers:
        if last < num <= last + 6 and num <= 200:
            chosen.append((num, start, end))
            last = num
            if last == 200:
                break

    questions: dict[int, dict] = {}
    for i, (num, _start, end) in enumerate(chosen):
        block_end = chosen[i + 1][1] if i + 1 < len(chosen) else len(text)
        block = text[end:block_end].strip()
        # Inline answer ("Ans. (3)") appears after the options in some papers
        # (e.g. NEET 2019). Capture it, then cut it off so it isn't parsed as
        # a fifth option or polluting option D's text.
        inline = None
        am = INLINE_ANS_RE.search(block)
        if am:
            inline = int(am.group(1))
            block = block[: am.start()]
        parsed = split_stem_options(block)
        parsed["inline_answer"] = inline
        questions[num] = parsed
    return questions


def split_stem_options(block: str) -> dict:
    """Separate the stem from the four options within a question block."""
    # Find option markers (1)..(4) in order; the stem is text before (1).
    opt_positions = []
    for m in OPTION_RE.finditer(block):
        label = int(m.group(1))
        if 1 <= label <= 4:
            opt_positions.append((label, m.start(), m.end()))

    # Keep only the first clean ascending 1,2,3,4 run.
    run: list[tuple[int, int, int]] = []
    want = 1
    for label, s, e in opt_positions:
        if label == want:
            run.append((label, s, e))
            want += 1
            if want > 4:
                break
    if len(run) < 2:
        return {"stem": _clean(block), "options": []}

    stem = _clean(block[: run[0][1]])
    options = []
    for j, (label, _s, e) in enumerate(run):
        text_end = run[j + 1][1] if j + 1 < len(run) else len(block)
        opt_text = _clean(block[e:text_end])
        options.append(opt_text)
    return {"stem": stem, "options": options}


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\n", " ")).strip()


def build_question(qno: int, parsed: dict, ans_opt: int, code: str, year: int,
                   pattern: str = "neet200"):
    stem = parsed["stem"]
    opts = parsed["options"]
    if len(stem) < 5 or len(opts) < 2:
        return None
    if not 1 <= ans_opt <= len(opts):
        return None
    options = [
        QuestionOption(key=chr(ord("A") + i), text=t)
        for i, t in enumerate(opts)
        if t
    ]
    if ans_opt > len(options):
        return None
    subject = subject_for(qno, pattern)
    source_id = "neetpdf-" + hashlib.sha1(f"{year}|{code}|{qno}".encode()).hexdigest()[:16]
    try:
        q = QuestionCreate(
            question_text=stem,
            options=options,
            correct_answers=[chr(ord("A") + ans_opt - 1)],
            explanation="",
            exam_type="NEET_UG",
            subject=subject,
            topic=subject,
            difficulty=assign_difficulty(source_id),
            question_type="single_correct",
            tags=["neet-ug", "previous-year", "pdf", str(year), f"code-{code}"],
            year=year,
            language="en",
        )
    except Exception:
        return None
    return source_id, q


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--paper", required=True, help="question paper PDF")
    ap.add_argument("--key", help="separate answer key PDF (for --answers external)")
    ap.add_argument("--code", required=True, help="booklet code, e.g. T3 / AA")
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--pattern", default="neet200", choices=["neet200", "neet180"],
                    help="neet200 (2021-24, 200 Q) or neet180 (2013-20, 180 Q)")
    ap.add_argument("--answers", default="external",
                    choices=["external", "table", "inline"],
                    help="where answers come from: a separate key PDF (external), "
                         "a QNo/Ans table embedded in the paper (table), or "
                         "'Ans. (n)' after each question (inline)")
    args = ap.parse_args()
    total_q = 180 if args.pattern == "neet180" else 200

    root = Path(__file__).resolve().parents[2]
    def _abs(rel: str) -> str:
        return str((root / rel) if not Path(rel).is_absolute() else Path(rel))
    paper = _abs(args.paper)

    paper_text = linear_text(paper)
    questions = parse_questions(paper_text)
    print(f"Paper: {len(questions)} question blocks parsed.")

    if args.answers == "external":
        if not args.key:
            raise SystemExit("--answers external requires --key")
        answers = parse_answer_key(_abs(args.key))
    elif args.answers == "table":
        answers = _table_from_text(paper_text)
    else:  # inline
        answers = {q: qd["inline_answer"] for q, qd in questions.items()
                   if qd.get("inline_answer")}
    print(f"Answers: {len(answers)} parsed ({args.answers} mode).")

    db = get_db()
    existing: set[str] = set()
    async for doc in db.questions.find({"source_id": {"$exists": True}}, {"source_id": 1}):
        existing.add(doc["source_id"])

    docs = []
    skipped_noans = skipped_bad = dup = 0
    now = datetime.now(timezone.utc)
    for qno in range(1, total_q + 1):
        if qno not in questions:
            skipped_bad += 1
            continue
        if qno not in answers:
            skipped_noans += 1
            continue
        built = build_question(qno, questions[qno], answers[qno], args.code,
                               args.year, args.pattern)
        if built is None:
            skipped_bad += 1
            continue
        source_id, q = built
        if source_id in existing:
            dup += 1
            continue
        doc = q.model_dump(mode="json")
        doc.update(
            source_id=source_id,
            created_by="neet-pdf-loader",
            created_at=now,
            updated_at=now,
            is_deleted=False,
            extraction="pdf",
            needs_review=True,
        )
        docs.append(doc)
        existing.add(source_id)

    if docs:
        await db.questions.insert_many(docs)
    await db.questions.create_index("source_id", sparse=True)
    print(
        f"Inserted {len(docs)} questions from {args.code} {args.year} "
        f"(no-answer {skipped_noans}, unparsable {skipped_bad}, dup {dup})."
    )
    by_subj: dict[str, int] = {}
    for d in docs:
        by_subj[d["subject"]] = by_subj.get(d["subject"], 0) + 1
    print("By subject: " + ", ".join(f"{k}={v}" for k, v in sorted(by_subj.items())))


if __name__ == "__main__":
    asyncio.run(main())

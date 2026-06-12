"""Load NEET 2023 practice questions WITH worked solutions.

Source: the PW "2023 NEET Solved Paper / Chapter & Topicwise NEET PYQ's" PDF
(seed/pw_pdfs/neet2023.pdf). Unlike the plain question papers, this compilation
carries a worked SOLUTION for every question, which becomes the question's
explanation — i.e. genuine NEET-UG practice questions with solutions.

Layout: four subject blocks in order — Biology (Botany 1-50 + Zoology 51-100),
Physics (1-50), Chemistry (1-50). Each block has the questions (numbered, with
a/b/c/d options) followed by an "Answer Key" section whose entries read
"N. (x) <solution text>". Question numbering restarts each block.

The risk with this format is mis-pairing a question with the wrong answer.
Guard: every (question, solution) pair is VALIDATED by keyword overlap between
the question stem and the solution text (the solution almost always restates
the question's subject matter). Pairs that don't overlap are dropped, so we
never attach an unverified answer. Run with --dry to print stats only.

Usage (from backend/, venv active, Mongo running):
    python -m scripts.load_neet_2023 --dry
    python -m scripts.load_neet_2023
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

PDF = Path(__file__).resolve().parents[2] / "seed" / "pw_pdfs" / "neet2023.pdf"

ANS_ENTRY = re.compile(r"^\s*(\d{1,3})\.\s*\(([a-dA-D])\)\s*(.*)$")
QUES_START = re.compile(r"^\s*(\d{1,3})\.\s+(?!\([a-dA-D]\))(\S.*)$")
OPT = re.compile(r"(?:^|\s)([a-d])\.\s+")
STOPWORDS = set(
    "the a an of in to and or is are for with which one following given below "
    "from as at by on that this these those statement reason assertion correct "
    "answer option options choose most appropriate light above two".split()
)


def column_text(pdf_path) -> list[str]:
    parts = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            w, h = page.width, page.height
            mid = w / 2
            parts.append(page.crop((0, 0, mid, h)).extract_text() or "")
            parts.append(page.crop((mid, 0, w, h)).extract_text() or "")
    return "\n".join(parts).splitlines()


def segment_runs(items: list[tuple[int, ...]]) -> list[dict]:
    """Split an ordered list of (num, ...) into subject-block runs.

    A real block reset goes from deep in a block (a high number) back to the
    start (1-3). Small mid-block dips from stray markers (figure labels, etc.)
    are absorbed into the current run rather than starting a new block."""
    runs: list[dict] = []
    cur: dict = {}
    high = 0  # highest number seen in the current run
    for num, *rest in items:
        if num <= 3 and high >= 25:  # strong reset signal
            if cur:
                runs.append(cur)
            cur = {}
            high = 0
        # Absorb the marker only if it advances the run (ignore stray dips).
        if num not in cur and (num >= high - 2 or not cur):
            cur[num] = rest
            high = max(high, num)
    if cur:
        runs.append(cur)
    return runs


def parse(lines: list[str]):
    """Return (question_runs, answer_runs)."""
    questions: list[tuple[int, str]] = []   # (num, block_text)
    answers: list[tuple[int, str, str]] = []  # (num, letter, solution)

    # First pass: split lines into question markers and answer entries, keeping
    # the trailing text of each until the next marker of the same kind.
    i = 0
    n = len(lines)
    # We walk once, tracking whether we're in the answer-key region by line shape.
    pending_q = None  # (num, [lines])
    pending_a = None  # (num, letter, [lines])

    def flush_q():
        nonlocal pending_q
        if pending_q:
            questions.append((pending_q[0], " ".join(pending_q[1])))
            pending_q = None

    def flush_a():
        nonlocal pending_a
        if pending_a:
            answers.append((pending_a[0], pending_a[1], " ".join(pending_a[2])))
            pending_a = None

    for ln in lines:
        am = ANS_ENTRY.match(ln)
        qm = QUES_START.match(ln)
        if am:
            flush_q(); flush_a()
            pending_a = (int(am.group(1)), am.group(2).upper(), [am.group(3)])
        elif qm:
            flush_q(); flush_a()
            pending_q = (int(qm.group(1)), [qm.group(2)])
        else:
            if pending_a is not None:
                pending_a[2].append(ln)
            elif pending_q is not None:
                pending_q[1].append(ln)
    flush_q(); flush_a()

    return segment_runs(questions), segment_runs(answers)


def split_options(block: str):
    """Split a question block into (stem, [opt_a..opt_d])."""
    marks = [(m.group(1), m.start(), m.end()) for m in OPT.finditer(block)]
    run = []
    want = "a"
    for label, s, e in marks:
        if label == want:
            run.append((label, s, e))
            want = chr(ord(want) + 1)
            if want > "d":
                break
    if len(run) < 2:
        return block.strip(), []
    stem = block[: run[0][1]].strip()
    opts = []
    for j, (_l, _s, e) in enumerate(run):
        end = run[j + 1][1] if j + 1 < len(run) else len(block)
        opts.append(block[e:end].strip())
    return stem, opts


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in STOPWORDS}


def subject_for_block(block_idx: int, num: int) -> str:
    if block_idx == 0:
        return "Botany" if num <= 50 else "Zoology"
    return "Physics" if block_idx == 1 else "Chemistry"


def build(records, dry: bool):
    built = []
    rejected_overlap = bad = 0
    for block_idx, num, stem, opts, letter, solution in records:
        if len(stem) < 8 or len(opts) < 2:
            bad += 1
            continue
        ans_idx = ord(letter) - ord("A")
        if not 0 <= ans_idx < len(opts):
            bad += 1
            continue
        # Validation: the solution should share content words with the stem.
        overlap = words(stem) & words(solution)
        if len(overlap) < 2:
            rejected_overlap += 1
            continue
        options = [QuestionOption(key=chr(ord("A") + i), text=t)
                   for i, t in enumerate(opts) if t]
        if ans_idx >= len(options):
            bad += 1
            continue
        subject = subject_for_block(block_idx, num)
        source_id = "neet2023-" + hashlib.sha1(f"{block_idx}|{num}".encode()).hexdigest()[:16]
        try:
            q = QuestionCreate(
                question_text=stem,
                options=options,
                correct_answers=[letter],
                explanation=re.sub(r"\s+", " ", solution).strip()[:1500],
                exam_type="NEET_UG",
                subject=subject,
                topic=subject,
                difficulty=assign_difficulty(source_id),
                question_type="single_correct",
                tags=["neet-ug", "previous-year", "practice", "2023", "with-solution"],
                year=2023,
                language="en",
            )
        except Exception:
            bad += 1
            continue
        built.append((source_id, q))
    return built, rejected_overlap, bad


async def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry", action="store_true", help="validate only, don't insert")
    args = ap.parse_args()

    q_runs, a_runs = parse(column_text(PDF))
    print(f"question runs: {[len(r) for r in q_runs]}")
    print(f"answer runs:   {[len(r) for r in a_runs]}")

    # Pair the first three question runs with the first three answer runs.
    records = []
    for block_idx in range(min(3, len(q_runs), len(a_runs))):
        qrun, arun = q_runs[block_idx], a_runs[block_idx]
        for num, (block_text,) in qrun.items():
            if num not in arun:
                continue
            letter, solution = arun[num]
            stem, opts = split_options(block_text)
            records.append((block_idx, num, stem, opts, letter, solution))

    built, rej, bad = build(records, args.dry)
    print(f"candidate pairs: {len(records)} | validated: {len(built)} "
          f"| rejected(overlap): {rej} | unparsable: {bad}")

    # Show a few validated samples
    for sid, q in built[:4]:
        print(f"\n  [{q.subject}] {q.question_text[:80].encode('ascii','replace').decode()}")
        print(f"    ans={q.correct_answers} expl={q.explanation[:90].encode('ascii','replace').decode()}")

    if args.dry:
        return

    db = get_db()
    existing = set()
    async for d in db.questions.find({"source_id": {"$regex": "^neet2023-"}}, {"source_id": 1}):
        existing.add(d["source_id"])
    now = datetime.now(timezone.utc)
    docs = []
    for sid, q in built:
        if sid in existing:
            continue
        doc = q.model_dump(mode="json")
        doc.update(source_id=sid, created_by="neet-2023-loader", created_at=now,
                   updated_at=now, is_deleted=False, extraction="pdf", needs_review=True)
        docs.append(doc)
    if docs:
        await db.questions.insert_many(docs)
    await db.questions.create_index("source_id", sparse=True)
    by_subj = {}
    for d in docs:
        by_subj[d["subject"]] = by_subj.get(d["subject"], 0) + 1
    print(f"\nInserted {len(docs)} practice questions with solutions.")
    print("By subject: " + ", ".join(f"{k}={v}" for k, v in sorted(by_subj.items())))


if __name__ == "__main__":
    asyncio.run(main())

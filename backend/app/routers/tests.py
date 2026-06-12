from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException

from ..config import get_settings
from ..core.deps import get_current_user
from ..database import get_db
from ..models.schemas import (
    PerQuestionResult,
    QuestionPublic,
    TestCreateRequest,
    TestResultOut,
    TestSessionOut,
    TestStatus,
    TestSubmitRequest,
)
from ..services.scoring import is_correct, marks_for
from ..services.test_generator import generate_test, load_session_questions

router = APIRouter(prefix="/api/tests", tags=["tests"])


def _public_question(q: dict) -> QuestionPublic:
    return QuestionPublic(
        question_id=str(q["_id"]),
        question_text=q["question_text"],
        options=q["options"],
        question_type=q["question_type"],
        subject=q["subject"],
        topic=q["topic"],
        difficulty=q["difficulty"],
        language=q.get("language", "en"),
        year=q.get("year"),
        image_url=q.get("image_url"),
        assertion=q.get("assertion"),
        reason=q.get("reason"),
    )


async def _get_session(db, test_id: str, user_id: str) -> dict:
    try:
        oid = ObjectId(test_id)
    except InvalidId:
        raise HTTPException(404, "Test not found.")
    session = await db.test_sessions.find_one({"_id": oid, "user_id": user_id})
    if session is None:
        raise HTTPException(404, "Test not found.")
    return session


@router.post("", response_model=TestSessionOut, status_code=201)
async def create_test(body: TestCreateRequest, user: dict = Depends(get_current_user)):
    """Generate a test server-side. Answers/explanations are never sent here."""
    db = get_db()
    session, questions = await generate_test(db, user["_id"], body)
    return TestSessionOut(
        test_id=str(session["_id"]),
        exam_type=session["exam_type"],
        duration_minutes=session["duration_minutes"],
        start_time=session["start_time"],
        end_time=session["end_time"],
        status=session["status"],
        questions=[_public_question(q) for q in questions],
    )


@router.get("/{test_id}", response_model=TestSessionOut)
async def get_test(test_id: str, user: dict = Depends(get_current_user)):
    """Resume an in-progress test (e.g. after a page refresh)."""
    db = get_db()
    session = await _get_session(db, test_id, user["_id"])
    if session["status"] != TestStatus.in_progress.value:
        raise HTTPException(409, "This test has already been submitted.")
    questions = await load_session_questions(db, session)
    return TestSessionOut(
        test_id=str(session["_id"]),
        exam_type=session["exam_type"],
        duration_minutes=session["duration_minutes"],
        start_time=session["start_time"],
        end_time=session["end_time"],
        status=session["status"],
        questions=[_public_question(q) for q in questions],
    )


@router.post("/{test_id}/submit", response_model=TestResultOut)
async def submit_test(
    test_id: str, body: TestSubmitRequest, user: dict = Depends(get_current_user)
):
    """Evaluate answers server-side. Idempotency: a session can be submitted once."""
    settings = get_settings()
    db = get_db()
    session = await _get_session(db, test_id, user["_id"])

    if session["status"] != TestStatus.in_progress.value:
        raise HTTPException(409, "This test has already been submitted.")

    now = datetime.now(timezone.utc)
    end_time = session["end_time"]
    if end_time.tzinfo is None:
        end_time = end_time.replace(tzinfo=timezone.utc)
    overtime = (now - end_time).total_seconds()
    auto_submitted = overtime > 0

    # Hard reject only well past the grace window — protects against clients
    # that stall the timer and keep answering.
    answers_by_qid = {a.question_id: a for a in body.answers}
    if overtime > settings.submit_grace_seconds:
        # Answers arriving well after the deadline are not trusted:
        # the session is scored as fully skipped and marked expired.
        answers_by_qid = {}

    questions = await load_session_questions(db, session)

    results: list[PerQuestionResult] = []
    answer_log_docs: list[dict] = []
    score = 0.0
    correct_count = incorrect_count = skipped_count = 0

    for q in questions:
        qid = str(q["_id"])
        ans = answers_by_qid.get(qid)
        selected = [s.upper() for s in (ans.selected if ans else [])]
        valid_keys = {o["key"] for o in q["options"]}
        selected = [s for s in selected if s in valid_keys]

        skipped = len(selected) == 0
        correct = False if skipped else is_correct(q, selected)
        score += marks_for(q, correct, skipped)

        if skipped:
            skipped_count += 1
        elif correct:
            correct_count += 1
        else:
            incorrect_count += 1

        results.append(
            PerQuestionResult(
                question_id=qid,
                question_text=q["question_text"],
                question_type=q["question_type"],
                options=q["options"],
                selected=selected,
                correct_answers=q["correct_answers"],
                is_correct=correct,
                skipped=skipped,
                explanation=q.get("explanation", ""),
                subject=q["subject"],
                topic=q["topic"],
                difficulty=q["difficulty"],
                language=q.get("language", "en"),
                year=q.get("year"),
                image_url=q.get("image_url"),
                assertion=q.get("assertion"),
                reason=q.get("reason"),
            )
        )
        answer_log_docs.append(
            {
                "user_id": user["_id"],
                "question_id": qid,
                "exam_type": session["exam_type"],
                "subject": q["subject"],
                "topic": q["topic"],
                "difficulty": q["difficulty"],
                "is_correct": correct,
                "skipped": skipped,
                "submitted_at": now,
            }
        )

    total = len(questions)
    attempted = correct_count + incorrect_count
    accuracy = round(correct_count / attempted, 4) if attempted else 0.0

    attempt_doc = {
        "user_id": user["_id"],
        "test_id": test_id,
        "exam_type": session["exam_type"],
        "answers": {qid: a.selected for qid, a in answers_by_qid.items()},
        "score": score,
        "total_questions": total,
        "correct_count": correct_count,
        "incorrect_count": incorrect_count,
        "skipped_count": skipped_count,
        "accuracy": accuracy,
        "auto_submitted": auto_submitted,
        "submitted_at": now,
    }
    inserted = await db.attempts.insert_one(attempt_doc)
    for d in answer_log_docs:
        d["attempt_id"] = str(inserted.inserted_id)
    if answer_log_docs:
        await db.answer_log.insert_many(answer_log_docs)

    await db.test_sessions.update_one(
        {"_id": session["_id"]},
        {
            "$set": {
                "status": TestStatus.expired.value
                if overtime > settings.submit_grace_seconds
                else TestStatus.submitted.value,
                "submitted_at": now,
            }
        },
    )

    return TestResultOut(
        attempt_id=str(inserted.inserted_id),
        test_id=test_id,
        score=score,
        total_questions=total,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        skipped_count=skipped_count,
        accuracy=accuracy,
        auto_submitted=auto_submitted,
        submitted_at=now,
        results=results,
    )


@router.get("", summary="List my attempts")
async def list_attempts(user: dict = Depends(get_current_user)):
    db = get_db()
    docs = (
        await db.attempts.find({"user_id": user["_id"]})
        .sort("submitted_at", -1)
        .to_list(length=100)
    )
    return [
        {
            "attempt_id": str(d["_id"]),
            "test_id": d["test_id"],
            "exam_type": d["exam_type"],
            "score": d["score"],
            "total_questions": d["total_questions"],
            "accuracy": d["accuracy"],
            "submitted_at": d["submitted_at"],
            "auto_submitted": d.get("auto_submitted", False),
        }
        for d in docs
    ]


@router.get("/attempts/{attempt_id}/result", response_model=TestResultOut)
async def review_attempt(attempt_id: str, user: dict = Depends(get_current_user)):
    """Re-open a past attempt with answers, correct answers, and explanations."""
    db = get_db()
    try:
        oid = ObjectId(attempt_id)
    except InvalidId:
        raise HTTPException(404, "Attempt not found.")
    attempt = await db.attempts.find_one({"_id": oid, "user_id": user["_id"]})
    if attempt is None:
        raise HTTPException(404, "Attempt not found.")

    session = await _get_session(db, attempt["test_id"], user["_id"])
    questions = await load_session_questions(db, session)
    stored = attempt.get("answers", {})

    results: list[PerQuestionResult] = []
    for q in questions:
        qid = str(q["_id"])
        selected = [s.upper() for s in stored.get(qid, [])]
        skipped = len(selected) == 0
        correct = False if skipped else is_correct(q, selected)
        results.append(
            PerQuestionResult(
                question_id=qid,
                question_text=q["question_text"],
                question_type=q["question_type"],
                options=q["options"],
                selected=selected,
                correct_answers=q["correct_answers"],
                is_correct=correct,
                skipped=skipped,
                explanation=q.get("explanation", ""),
                subject=q["subject"],
                topic=q["topic"],
                difficulty=q["difficulty"],
                language=q.get("language", "en"),
                year=q.get("year"),
                image_url=q.get("image_url"),
                assertion=q.get("assertion"),
                reason=q.get("reason"),
            )
        )

    return TestResultOut(
        attempt_id=attempt_id,
        test_id=attempt["test_id"],
        score=attempt["score"],
        total_questions=attempt["total_questions"],
        correct_count=attempt["correct_count"],
        incorrect_count=attempt["incorrect_count"],
        skipped_count=attempt["skipped_count"],
        accuracy=attempt["accuracy"],
        auto_submitted=attempt.get("auto_submitted", False),
        submitted_at=attempt["submitted_at"],
        results=results,
    )

"""Server-side test generation.

Questions are sampled in MongoDB ($sample) so the client never controls
which questions appear. The chosen question IDs and the test configuration
are locked into the test_sessions document at creation time.
"""

from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from ..models.schemas import TestCreateRequest, TestStatus


def build_question_filter(req: TestCreateRequest) -> dict:
    q: dict = {"exam_type": req.exam_type.value, "is_deleted": False}
    if req.difficulty is not None:
        q["difficulty"] = req.difficulty.value
    if req.subjects:
        q["subject"] = {"$in": req.subjects}
    if req.topics:
        q["topic"] = {"$in": req.topics}
    if req.language:
        q["language"] = req.language
    return q


async def generate_test(
    db: AsyncIOMotorDatabase, user_id: str, req: TestCreateRequest
) -> tuple[dict, list[dict]]:
    query = build_question_filter(req)

    available = await db.questions.count_documents(query)
    if available < req.question_count:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Only {available} questions match your filters; "
                f"you requested {req.question_count}. "
                "Reduce the question count or widen the filters."
            ),
        )

    pipeline = [{"$match": query}, {"$sample": {"size": req.question_count}}]
    questions = await db.questions.aggregate(pipeline).to_list(length=req.question_count)

    now = datetime.now(timezone.utc)
    session = {
        "user_id": user_id,
        "exam_type": req.exam_type.value,
        "config": req.model_dump(mode="json"),  # locked configuration
        "selected_questions": [str(q["_id"]) for q in questions],
        "duration_minutes": req.duration_minutes,
        "start_time": now,
        "end_time": now + timedelta(minutes=req.duration_minutes),
        "status": TestStatus.in_progress.value,
        "created_at": now,
    }
    result = await db.test_sessions.insert_one(session)
    session["_id"] = result.inserted_id
    return session, questions


async def load_session_questions(
    db: AsyncIOMotorDatabase, session: dict
) -> list[dict]:
    ids = [ObjectId(qid) for qid in session["selected_questions"]]
    docs = await db.questions.find({"_id": {"$in": ids}}).to_list(length=len(ids))
    # Preserve the locked order
    by_id = {str(d["_id"]): d for d in docs}
    return [by_id[qid] for qid in session["selected_questions"] if qid in by_id]

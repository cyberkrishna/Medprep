"""Analytics built on the per-question answer_log collection.

Every scored answer is logged as one document:
  { user_id, question_id, exam_type, subject, topic, difficulty,
    is_correct, skipped, submitted_at, attempt_id }

Weak topic rule (spec section 6): accuracy < 60% AND attempts >= 5.
Skipped questions count as attempts but not as correct.
"""

from motor.motor_asyncio import AsyncIOMotorDatabase

from ..config import get_settings
from ..models.schemas import AnalyticsOut, BucketAccuracy, TrendPoint


async def _bucket_accuracy(
    db: AsyncIOMotorDatabase, user_id: str, field: str
) -> list[BucketAccuracy]:
    pipeline = [
        {"$match": {"user_id": user_id}},
        {
            "$group": {
                "_id": f"${field}",
                "attempted": {"$sum": 1},
                "correct": {"$sum": {"$cond": ["$is_correct", 1, 0]}},
            }
        },
        {"$sort": {"attempted": -1}},
    ]
    rows = await db.answer_log.aggregate(pipeline).to_list(length=500)
    return [
        BucketAccuracy(
            name=str(r["_id"]),
            attempted=r["attempted"],
            correct=r["correct"],
            accuracy=round(r["correct"] / r["attempted"], 4) if r["attempted"] else 0.0,
        )
        for r in rows
        if r["_id"]
    ]


async def get_user_analytics(db: AsyncIOMotorDatabase, user_id: str) -> AnalyticsOut:
    settings = get_settings()

    overall = await db.answer_log.aggregate(
        [
            {"$match": {"user_id": user_id}},
            {
                "$group": {
                    "_id": None,
                    "attempted": {"$sum": 1},
                    "correct": {"$sum": {"$cond": ["$is_correct", 1, 0]}},
                }
            },
        ]
    ).to_list(length=1)
    attempted = overall[0]["attempted"] if overall else 0
    correct = overall[0]["correct"] if overall else 0

    subject_acc = await _bucket_accuracy(db, user_id, "subject")
    topic_acc = await _bucket_accuracy(db, user_id, "topic")
    difficulty_acc = await _bucket_accuracy(db, user_id, "difficulty")

    weak = [
        t
        for t in topic_acc
        if t.attempted >= settings.weak_topic_min_attempts
        and t.accuracy < settings.weak_topic_accuracy_threshold
    ]
    weak.sort(key=lambda t: t.accuracy)

    trend_rows = await db.attempts.find(
        {"user_id": user_id}, sort=[("submitted_at", 1)]
    ).to_list(length=200)
    trend = [
        TrendPoint(
            attempt_id=str(a["_id"]),
            submitted_at=a["submitted_at"],
            accuracy=a.get("accuracy", 0.0),
            score=a.get("score", 0.0),
            exam_type=a.get("exam_type", ""),
        )
        for a in trend_rows
    ]

    return AnalyticsOut(
        overall_attempted=attempted,
        overall_correct=correct,
        overall_accuracy=round(correct / attempted, 4) if attempted else 0.0,
        subject_accuracy=subject_acc,
        topic_accuracy=topic_acc,
        difficulty_accuracy=difficulty_acc,
        weak_topics=weak,
        trend=trend,
    )

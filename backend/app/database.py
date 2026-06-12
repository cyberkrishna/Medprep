from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from .config import get_settings

_client: AsyncIOMotorClient | None = None


def get_db() -> AsyncIOMotorDatabase:
    global _client
    settings = get_settings()
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongo_uri)
    return _client[settings.mongo_db]


async def ensure_indexes() -> None:
    """Create indexes used by test generation and analytics queries."""
    db = get_db()

    await db.users.create_index("email", unique=True)

    # Question selection filters
    await db.questions.create_index(
        [("exam_type", 1), ("is_deleted", 1), ("difficulty", 1)]
    )
    await db.questions.create_index(
        [("exam_type", 1), ("subject", 1), ("topic", 1)]
    )
    await db.questions.create_index([("tags", 1)])

    # Test sessions and attempts
    await db.test_sessions.create_index([("user_id", 1), ("status", 1)])
    await db.attempts.create_index([("user_id", 1), ("submitted_at", -1)])

    # Per-question answer log powers all analytics aggregations
    await db.answer_log.create_index([("user_id", 1), ("topic", 1)])
    await db.answer_log.create_index([("user_id", 1), ("subject", 1)])
    await db.answer_log.create_index([("user_id", 1), ("submitted_at", -1)])


async def close_db() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None

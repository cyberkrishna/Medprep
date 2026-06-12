from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from ..core.deps import get_current_user, require_admin
from ..database import get_db
from ..models.schemas import ImportReport, QuestionCreate, QuestionUpdate
from ..services.importer import import_questions

router = APIRouter(prefix="/api/questions", tags=["questions"])


def _oid(question_id: str) -> ObjectId:
    try:
        return ObjectId(question_id)
    except InvalidId:
        raise HTTPException(status_code=404, detail="Question not found.")


def _serialize(doc: dict) -> dict:
    doc["question_id"] = str(doc.pop("_id"))
    return doc


@router.get("/meta")
async def question_meta(user: dict = Depends(get_current_user)):
    """Distinct subjects/topics per exam — powers test-creation filters."""
    db = get_db()
    pipeline = [
        {"$match": {"is_deleted": False}},
        {
            "$group": {
                "_id": "$exam_type",
                "subjects": {"$addToSet": "$subject"},
                "topics": {"$addToSet": "$topic"},
                "languages": {"$addToSet": "$language"},
                "count": {"$sum": 1},
            }
        },
    ]
    rows = await db.questions.aggregate(pipeline).to_list(length=50)
    return {
        r["_id"]: {
            "subjects": sorted(r["subjects"]),
            "topics": sorted(r["topics"]),
            "languages": sorted(x for x in r["languages"] if x),
            "count": r["count"],
        }
        for r in rows
    }


# ---------- Admin endpoints ----------

@router.post("", status_code=201)
async def create_question(body: QuestionCreate, admin: dict = Depends(require_admin)):
    db = get_db()
    option_keys = {o.key for o in body.options}
    if any(c not in option_keys for c in body.correct_answers):
        raise HTTPException(422, "correct_answers must reference existing option keys.")
    now = datetime.now(timezone.utc)
    doc = body.model_dump(mode="json")
    doc.update(created_by=admin["_id"], created_at=now, updated_at=now, is_deleted=False)
    result = await db.questions.insert_one(doc)
    return {"question_id": str(result.inserted_id)}


@router.get("")
async def search_questions(
    admin: dict = Depends(require_admin),
    exam_type: str | None = None,
    subject: str | None = None,
    topic: str | None = None,
    difficulty: str | None = None,
    q: str | None = Query(None, description="Text search in question_text"),
    include_deleted: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    db = get_db()
    query: dict = {}
    if not include_deleted:
        query["is_deleted"] = False
    if exam_type:
        query["exam_type"] = exam_type
    if subject:
        query["subject"] = subject
    if topic:
        query["topic"] = topic
    if difficulty:
        query["difficulty"] = difficulty
    if q:
        query["question_text"] = {"$regex": q, "$options": "i"}

    total = await db.questions.count_documents(query)
    docs = (
        await db.questions.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(limit)
        .to_list(length=limit)
    )
    return {"total": total, "items": [_serialize(d) for d in docs]}


@router.get("/{question_id}")
async def get_question(question_id: str, admin: dict = Depends(require_admin)):
    db = get_db()
    doc = await db.questions.find_one({"_id": _oid(question_id)})
    if doc is None:
        raise HTTPException(404, "Question not found.")
    return _serialize(doc)


@router.patch("/{question_id}")
async def update_question(
    question_id: str, body: QuestionUpdate, admin: dict = Depends(require_admin)
):
    db = get_db()
    changes = {k: v for k, v in body.model_dump(mode="json").items() if v is not None}
    if not changes:
        raise HTTPException(422, "No fields to update.")
    changes["updated_at"] = datetime.now(timezone.utc)
    result = await db.questions.update_one({"_id": _oid(question_id)}, {"$set": changes})
    if result.matched_count == 0:
        raise HTTPException(404, "Question not found.")
    return {"updated": True}


@router.delete("/{question_id}")
async def soft_delete_question(question_id: str, admin: dict = Depends(require_admin)):
    db = get_db()
    result = await db.questions.update_one(
        {"_id": _oid(question_id)},
        {"$set": {"is_deleted": True, "updated_at": datetime.now(timezone.utc)}},
    )
    if result.matched_count == 0:
        raise HTTPException(404, "Question not found.")
    return {"deleted": True}


@router.post("/import", response_model=ImportReport)
async def bulk_import(
    file: UploadFile = File(...), admin: dict = Depends(require_admin)
):
    if not file.filename or not file.filename.lower().endswith((".csv", ".xlsx")):
        raise HTTPException(422, "Upload a .csv or .xlsx file.")
    data = await file.read()
    return await import_questions(get_db(), data, file.filename, admin["_id"])

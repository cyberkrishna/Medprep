from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..core.deps import require_admin
from ..database import get_db

router = APIRouter(prefix="/api/admin", tags=["admin"])


class UserRoleUpdate(BaseModel):
    role: str


@router.get("/users")
async def list_users(_: dict = Depends(require_admin)):
    db = get_db()
    users = await db.users.find({}, {"password_hash": 0}).to_list(None)
    return [
        {
            "user_id": str(u["_id"]),
            "name": u.get("name", ""),
            "email": u.get("email", ""),
            "role": u.get("role", "student"),
            "profile_image": u.get("profile_image", ""),
            "created_at": u.get("created_at"),
            "last_login": u.get("last_login"),
        }
        for u in users
    ]


@router.patch("/users/{user_id}")
async def update_user_role(
    user_id: str,
    body: UserRoleUpdate,
    _: dict = Depends(require_admin),
):
    if body.role not in ("student", "admin"):
        raise HTTPException(422, "Role must be 'student' or 'admin'.")
    db = get_db()
    result = await db.users.update_one(
        {"_id": ObjectId(user_id)}, {"$set": {"role": body.role}}
    )
    if result.matched_count == 0:
        raise HTTPException(404, "User not found.")
    return {"updated": True}


@router.delete("/users/{user_id}")
async def delete_user(user_id: str, admin: dict = Depends(require_admin)):
    if admin["_id"] == user_id:
        raise HTTPException(400, "Cannot delete your own account.")
    db = get_db()
    result = await db.users.delete_one({"_id": ObjectId(user_id)})
    if result.deleted_count == 0:
        raise HTTPException(404, "User not found.")
    return {"deleted": True}

"""Manage accounts and list committed operations. Never record passwords or tokens."""
from typing import Literal

from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

import auth

router = APIRouter()


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(Form):
    real_name: str = Field(min_length=1, max_length=50)
    department: str = Field(max_length=80)
    email: str = Field(max_length=160, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Password(Form):
    current: SecretStr = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=8, max_length=128)


class Access(Form):
    role: Literal["admin", "maintainer", "viewer"]
    is_active: bool
    version: str


def admin(request):
    if request.state.user["role"] != "admin":
        raise HTTPException(403, "需要管理员权限。")


@router.get("/users")
def users(request: Request):
    admin(request)
    with auth.database() as db:
        return db.execute("""
            SELECT id,username,real_name,department,role,is_active,last_login,
                   xmin::text AS version FROM "UserInfo" ORDER BY id
        """).fetchall()


@router.put("/users/{uid}")
def change_access(uid: int, body: Access, request: Request):
    admin(request)
    actor = request.state.user
    if actor["id"] == uid:
        raise HTTPException(409, "请由其他管理员调整你的账号。")
    with auth.database() as db:
        # Serialize administrative changes before rechecking the operator.
        db.execute("SELECT pg_advisory_xact_lock(4125638)")
        auth.lock_actor(db, request, {"admin"})
        row = db.execute('SELECT username,role,is_active,xmin::text AS version '
                         'FROM "UserInfo" WHERE id=%s FOR UPDATE', (uid,)).fetchone()
        if not row:
            raise HTTPException(404, "用户不存在。")
        if row["version"] != body.version:
            raise HTTPException(409, "账号已变化，请刷新后重试。")
        db.execute('UPDATE "UserInfo" SET role=%s,is_active=%s WHERE id=%s',
                   (body.role, body.is_active, uid))
        if not body.is_active:
            db.execute('DELETE FROM "UserSession" WHERE user_id=%s', (uid,))
        roles = {"admin": "管理员", "maintainer": "维护人员", "viewer": "普通用户"}
        changes = []
        if row["role"] != body.role:
            changes.append(f"{roles[row['role']]} → {roles[body.role]}")
        if row["is_active"] != body.is_active:
            changes.append("启用账号" if body.is_active else "停用账号")
        if changes:
            auth.log(db, actor, "权限调整", row["username"], "，".join(changes))
    return {"ok": True}


@router.put("/auth/me")
def profile(body: Profile, request: Request):
    if not body.real_name.strip():
        raise HTTPException(422, "请填写姓名。")
    user = request.state.user
    with auth.database() as db:
        auth.lock_actor(db, request)
        db.execute('UPDATE "UserInfo" SET real_name=%s,department=%s,email=%s WHERE id=%s',
                   (body.real_name.strip(), body.department.strip(), body.email.strip(), user["id"]))
        auth.log(db, user, "个人资料", user["username"], "更新个人资料")
    return {"ok": True}


@router.put("/auth/password")
def password(body: Password, request: Request):
    user = request.state.user
    auth.limit(user["username"])
    new = body.password.get_secret_value()
    old = body.current.get_secret_value()
    auth.validate_password(new)
    if old == new:
        raise HTTPException(422, "新密码与原密码相同。")
    with auth.database() as db:
        auth.lock_actor(db, request)
        hashed = db.execute('SELECT password_hash FROM "UserInfo" WHERE id=%s',
                            (user["id"],)).fetchone()["password_hash"]
        try:
            auth.hasher.verify(hashed, old)
        except VerificationError:
            raise HTTPException(403, "当前密码错误。") from None
        db.execute('UPDATE "UserInfo" SET password_hash=%s WHERE id=%s',
                   (auth.hasher.hash(new), user["id"]))
        db.execute('DELETE FROM "UserSession" WHERE user_id=%s', (user["id"],))
        auth.log(db, user, "修改密码", user["username"], "已注销全部会话")
    return {"ok": True}


@router.get("/logs")
def logs(request: Request, keyword: str = Query("", max_length=80),
         action: str = Query("", max_length=40), page: int = Query(1, ge=1, le=1000000)):
    admin(request)
    with auth.database() as db:
        rows = db.execute("""
            SELECT id,actor,action,target,description,created_at,count(*) OVER() AS total
            FROM "OperationLog"
            WHERE (%s::text='' OR action=%s)
              AND strpos(lower(actor||' '||target||' '||description),lower(%s)) > 0
            ORDER BY id DESC LIMIT 20 OFFSET %s
        """, (action, action, keyword.strip(), (page-1)*20)).fetchall()
    return {"rows": rows, "total": rows[0]["total"] if rows else 0}

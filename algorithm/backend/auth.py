"""Personal sessions behind the gateway's independent service credential."""
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import compare_digest
from threading import Lock
from time import monotonic
from uuid import uuid4

import jwt
import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Request
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, SecretStr

router = APIRouter(prefix="/auth")
key = Path("/etc/traffic-api/session-key").read_bytes().strip()
invite = Path("/etc/traffic-api/initial-code").read_bytes().strip()
if min(len(key), len(invite)) < 24:
    raise RuntimeError("Invalid credentials configuration")
hasher = PasswordHasher()
dummy_hash = hasher.hash(str(uuid4()))
attempts = deque()
lock = Lock()


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,32}$")
    password: SecretStr = Field(min_length=1, max_length=128)


class Register(Login):
    real_name: str = Field(min_length=1, max_length=50)
    department: str = Field(default="", max_length=80)
    email: str = Field(default="", max_length=160, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")
    invitation: SecretStr = SecretStr("")


def limit(name):
    # One Uvicorn process serves all desktop clients.
    with lock:
        now = monotonic()
        while attempts and attempts[0][0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 60 or sum(n == name for _, n in attempts) >= 8:
            raise HTTPException(429, "操作过于频繁，请一分钟后重试。")
        attempts.append((now, name))


def database():
    return psycopg.connect(row_factory=dict_row, connect_timeout=4)


def validate_password(password):
    if len(password.strip()) < 8 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise HTTPException(422, "密码至少 8 位，包含字母和数字。")


def log(db, user, action, target, description):
    db.execute('INSERT INTO "OperationLog"(actor_id,actor,action,target,description) '
               'VALUES (%s,%s,%s,%s,%s)',
               (user["id"], user["username"], action, target, description))


def lock_actor(db, request, roles=None):
    row = db.execute('SELECT u.role FROM "UserInfo" u JOIN "UserSession" s ON s.user_id=u.id '
                     'WHERE u.id=%s AND u.is_active AND s.id=%s AND s.expires_at>now() FOR UPDATE OF u',
                     (request.state.user["id"], request.state.sid)).fetchone()
    if not row:
        raise HTTPException(401, "会话失效，请重新登录。")
    if roles and row["role"] not in roles:
        raise HTTPException(403, "当前账号没有此操作权限。")


def issue(user, sid):
    now = datetime.now(timezone.utc)
    claims = dict(sub=str(user["id"]), sid=str(sid), iat=now, exp=now + timedelta(minutes=30))
    return {"access": jwt.encode(claims, key, algorithm="HS256"),
            "user": {k: user[k] for k in ("id", "username", "role", "real_name", "department", "email")}}


def authorize(request: Request):
    path = request.url.path
    if path in ("/health", "/auth/register", "/auth/login"):
        return
    denied = HTTPException(401, "登录已失效，请重新登录。")
    try:
        claims = jwt.decode(request.headers.get("X-Session", ""), key, algorithms=["HS256"],
                            options={"require": ["exp", "sub", "sid"]})
    except jwt.InvalidTokenError:
        raise denied from None
    with database() as db:
        user = db.execute("""
            SELECT u.id,username,real_name,department,role,email
            FROM "UserInfo" u JOIN "UserSession" s ON s.user_id=u.id
            WHERE s.id=%s AND u.id=%s AND u.is_active AND s.expires_at>now()
        """, (claims["sid"], claims["sub"])).fetchone()
    if not user:
        raise denied
    request.state.user = user
    request.state.sid = claims["sid"]
    if path.startswith("/equipment") and request.method in ("POST", "PUT", "DELETE"):
        if user["role"] == "viewer" or (request.method == "DELETE" and user["role"] != "admin"):
            raise HTTPException(403, "当前账号没有此操作权限。")


@router.post("/register", status_code=201)
def register(body: Register):
    name = body.username.lower()
    limit(name)
    password = body.password.get_secret_value()
    if not body.real_name.strip():
        raise HTTPException(422, "请填写姓名。")
    validate_password(password)
    code = body.invitation.get_secret_value().strip()
    if code and not compare_digest(code.encode(), invite):
        raise HTTPException(403, "管理员邀请码无效。")
    hashed = hasher.hash(password)
    with database() as db:
        if code:
            db.execute("SELECT pg_advisory_xact_lock(4125638)")
            if db.execute("""SELECT 1 FROM "UserInfo" WHERE role='admin'""").fetchone():
                raise HTTPException(409, "初始管理员已注册，请留空邀请码。")
        created = db.execute("""
            INSERT INTO "UserInfo" (username,password_hash,real_name,department,email,role)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(username) DO NOTHING RETURNING id,username
        """, (name, hashed, body.real_name.strip(), body.department.strip(),
              body.email.strip(), "admin" if code else "viewer")).fetchone()
        if not created:
            raise HTTPException(409, "用户名已被使用。")
        log(db, created, "注册", name, "创建账号")
    return {"username": name}


@router.post("/login")
def login(body: Login):
    name = body.username.lower()
    limit(name)
    with database() as db:
        user = db.execute('SELECT * FROM "UserInfo" WHERE username=%s FOR UPDATE', (name,)).fetchone()
        try:
            hasher.verify(user["password_hash"] if user else dummy_hash, body.password.get_secret_value())
        except VerificationError:
            raise HTTPException(401, "用户名或密码错误。") from None
        if not user or not user["is_active"]:
            raise HTTPException(401, "账号不可用。")
        sid = uuid4()
        db.execute('DELETE FROM "UserSession" WHERE expires_at<=now()')
        db.execute('INSERT INTO "UserSession"(id,user_id) VALUES (%s,%s)', (sid,user["id"]))
        db.execute('UPDATE "UserInfo" SET last_login=now() WHERE id=%s', (user["id"],))
        log(db, user, "登录", name, "登录系统")
        return issue(user, sid)


@router.get("/me")
def me(request: Request):
    return request.state.user


@router.post("/refresh")
def refresh(request: Request):
    return issue(request.state.user, request.state.sid)


@router.post("/logout")
def logout(request: Request):
    with database() as db:
        db.execute('DELETE FROM "UserSession" WHERE id=%s', (request.state.sid,))
        user = request.state.user
        log(db, user, "退出", user["username"], "退出登录")
    return {"ok": True}

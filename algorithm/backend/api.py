"""Traffic equipment API. Connection parameters come from libpq environment variables."""
from datetime import date, datetime
from pathlib import Path
from secrets import compare_digest
from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Security, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
import auth
import management
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg import sql
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, field_validator

TOKEN = Path("/etc/traffic-api/token").read_bytes().strip()
if len(TOKEN) < 32:
    raise RuntimeError("Missing API token")
bearer = HTTPBearer(auto_error=False)


def authenticate(request: Request, credential: HTTPAuthorizationCredentials | None = Security(bearer)):
    if credential is None or not compare_digest(credential.credentials.encode(), TOKEN):
        raise HTTPException(401, "需要有效的访问令牌", headers={"WWW-Authenticate": "Bearer"})
    auth.authorize(request)


app = FastAPI(title="高速公路机电设备管理 API", dependencies=[Depends(authenticate)])
app.include_router(auth.router)
app.include_router(management.router)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    if request.url.path.startswith("/auth/"):
        return JSONResponse({"detail": "请核对用户名、密码长度和邮箱格式。"}, status_code=422)
    return await request_validation_exception_handler(request, exc)


def connection(request: Request):
    with psycopg.connect(row_factory=dict_row, connect_timeout=4) as db:
        writing = request.method in ("POST", "PUT", "DELETE")
        if writing:
            roles = {"admin"} if request.method == "DELETE" else {"admin", "maintainer"}
            auth.lock_actor(db, request, roles)
        yield db
        if writing:
            ids = request.path_params
            created = db.execute("SELECT lastval() AS id").fetchone()["id"] if request.method == "POST" else None
            name = "养护" if "/maintenance" in request.url.path else "设备"
            action = {"POST": "新增", "PUT": "修改", "DELETE": "删除"}[request.method]
            target = f"设备 #{ids.get('eid', created)}"
            if name == "养护":
                target += f" / 养护 #{ids.get('mid', created)}"
            auth.log(db, request.state.user, action+name, target, action+name+"记录")



DB = Annotated[psycopg.Connection, Depends(connection, scope="function")]
RequiredText = Annotated[str, Field(min_length=1)]
EQUIPMENT = sql.Identifier("EquipmentInfo")
HISTORY = sql.Identifier("MaintainInfo")
Version = Annotated[str | None, Header(alias="If-Match")]


@app.get("/snapshot")
def snapshot(db: DB, request: Request, revision: int | None = Header(None, alias="X-Revision")):
    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    current = db.execute('SELECT revision FROM "SyncRevision"').fetchone()["revision"]
    if current == revision:
        return {"unchanged": True, "revision": current, "user": request.state.user}
    return {
        "revision": current, "user": request.state.user,
        "equipment": db.execute('SELECT *, xmin::text AS version FROM "EquipmentInfo" ORDER BY id').fetchall(),
        "maintenance": db.execute('SELECT *, xmin::text AS version FROM "MaintainInfo" ORDER BY id').fetchall(),
    }


def check_version(db, table, row_id, version, owner=None):
    if version is None:
        return
    query = sql.SQL("SELECT xmin::text AS version FROM {} WHERE id=%s").format(table)
    args = [row_id]
    if owner is not None:
        query += sql.SQL(" AND equipment_id=%s")
        args.append(owner)
    current = one(db.execute(query + sql.SQL(" FOR UPDATE"), args))
    if current["version"] != version:
        raise HTTPException(409, "其他客户端已修改记录，请关闭编辑窗口并刷新后重试。")


class Record(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Equipment(Record):
    equipment_no: RequiredText
    name: RequiredText
    highway: RequiredText
    system_category: Literal["监控", "通信", "收费"]
    equipment_type: RequiredText
    location: RequiredText
    model: str | None = ""
    manufacturer: str | None = ""
    commissioned_on: date | None = None
    status: str | None = "在用"
    remarks: str | None = ""

    @field_validator("equipment_no")
    @classmethod
    def normalize(cls, value):
        return value.upper()

    @field_validator("commissioned_on", mode="before")
    @classmethod
    def blank_date(cls, value):
        return None if value == "" else value


class Maintenance(Record):
    maintained_at: datetime
    kind: RequiredText
    content: RequiredText
    operator: str | None = ""
    result: str | None = ""

    @field_validator("maintained_at")
    @classmethod
    def local_time(cls, value):
        if value.tzinfo or value.microsecond:
            raise ValueError("请使用精确到秒的本地时间")
        return value


@app.exception_handler(psycopg.Error)
async def database_error(request, exc):
    if isinstance(exc, psycopg.errors.UniqueViolation):
        return JSONResponse({"detail": "设备编号已存在"}, status_code=409)
    if isinstance(exc, psycopg.errors.ForeignKeyViolation):
        return JSONResponse({"detail": "关联设备不存在或设备仍有养护记录"}, status_code=409)
    if isinstance(exc, (psycopg.DataError, psycopg.IntegrityError)):
        return JSONResponse({"detail": "数据格式或约束错误"}, status_code=422)
    return JSONResponse({"detail": "数据库请求失败"}, status_code=503)


def one(cursor):
    row = cursor.fetchone()
    if row is None:
        raise HTTPException(404, "记录不存在")
    return row


def write(db, table, body, row_id=None, owner=None):
    values = body.model_dump()
    if row_id is None:
        if owner is not None:
            values["equipment_id"] = owner
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(
            table, sql.SQL(",").join(map(sql.Identifier, values)),
            sql.SQL(",").join(map(sql.Placeholder, values)))
    else:
        assignments = sql.SQL(",").join(
            sql.SQL("{}={}").format(sql.Identifier(k), sql.Placeholder(k)) for k in values)
        query = sql.SQL("UPDATE {} SET {} WHERE id=%(id)s").format(table, assignments)
        values["id"] = row_id
        if owner is not None:
            query += sql.SQL(" AND equipment_id=%(owner)s")
            values["owner"] = owner
        query += sql.SQL(" RETURNING *")
    return one(db.execute(query, values))


@app.get("/health")
def health(db: DB):
    db.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/equipment")
def equipment(db: DB, number: str = "", name: str = "", highway: str = "", kind: str = "",
              order: Literal["equipment_no", "name"] = "equipment_no", desc: bool = False):
    filters = []
    args = []
    for condition, value in (("upper(btrim(equipment_no))=%s", number.strip().upper()),
                             ("strpos(name,%s)>0", name.strip()),
                             ("highway=%s", highway), ("equipment_type=%s", kind)):
        if value:
            filters.append(condition)
            args.append(value)
    where = " AND ".join(filters) or "TRUE"
    direction = "DESC" if desc else "ASC"
    return db.execute(f'SELECT * FROM "EquipmentInfo" WHERE {where} '
                      f'ORDER BY "{order}" COLLATE "C" {direction}, id', args).fetchall()


@app.get("/equipment/{eid}")
def detail(eid: int, db: DB):
    return one(db.execute('SELECT * FROM "EquipmentInfo" WHERE id=%s', (eid,)))


@app.post("/equipment", status_code=201)
def add_equipment(body: Equipment, db: DB):
    return write(db, EQUIPMENT, body)


@app.put("/equipment/{eid}")
def edit_equipment(eid: int, body: Equipment, db: DB, version: Version = None):
    check_version(db, EQUIPMENT, eid, version)
    return write(db, EQUIPMENT, body, eid)


@app.delete("/equipment/{eid}")
def delete_equipment(eid: int, db: DB, version: Version = None):
    check_version(db, EQUIPMENT, eid, version)
    return one(db.execute('DELETE FROM "EquipmentInfo" WHERE id=%s RETURNING id', (eid,)))


@app.get("/equipment/{eid}/maintenance")
def history(eid: int, db: DB, desc: bool = True):
    direction = "DESC" if desc else "ASC"
    return db.execute(f'SELECT * FROM "MaintainInfo" WHERE equipment_id=%s '
                      f'ORDER BY maintained_at {direction}, id {direction}', (eid,)).fetchall()


@app.post("/equipment/{eid}/maintenance", status_code=201)
def add_record(eid: int, body: Maintenance, db: DB):
    return write(db, HISTORY, body, owner=eid)


@app.put("/equipment/{eid}/maintenance/{mid}")
def edit_record(eid: int, mid: int, body: Maintenance, db: DB, version: Version = None):
    check_version(db, HISTORY, mid, version, eid)
    return write(db, HISTORY, body, mid, eid)


@app.delete("/equipment/{eid}/maintenance/{mid}")
def delete_record(eid: int, mid: int, db: DB, version: Version = None):
    check_version(db, HISTORY, mid, version, eid)
    return one(db.execute('DELETE FROM "MaintainInfo" WHERE id=%s AND equipment_id=%s RETURNING id',
                          (mid, eid)))


@app.get("/totals")
def totals(db: DB, road: Annotated[str, Query(min_length=1)], kind: str = ""):
    if kind:
        return db.execute('SELECT %s::text AS equipment_type, count(*) AS total FROM "EquipmentInfo" '
                          'WHERE highway=%s AND equipment_type=%s', (kind, road, kind)).fetchall()
    return db.execute('SELECT equipment_type, count(*) AS total FROM "EquipmentInfo" '
                      'WHERE highway=%s GROUP BY equipment_type ORDER BY equipment_type', (road,)).fetchall()


@app.get("/options/{field}")
def options(field: Literal["highway", "equipment_type"], db: DB):
    return [row[field] for row in db.execute(
        f'SELECT DISTINCT "{field}" FROM "EquipmentInfo" ORDER BY "{field}"')]

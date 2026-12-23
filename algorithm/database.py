"""SQLite 持久化与查询。"""
import sqlite3
import sys
from pathlib import Path

# 单文件版解压目录在退出后会被清理，数据始终保存在程序目录下。
ROOT = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[1])
DB_PATH = ROOT / "data" / "traffic.db"
E_FIELDS = ("equipment_no", "name", "highway", "system_category", "equipment_type",
            "location", "model", "manufacturer", "commissioned_on", "status", "remarks")
M_FIELDS = ("maintained_at", "kind", "content", "operator", "result")


class Database:
    def __init__(self, path=DB_PATH):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS EquipmentInfo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                equipment_no TEXT NOT NULL UNIQUE COLLATE NOCASE,
                name TEXT NOT NULL, highway TEXT NOT NULL,
                system_category TEXT NOT NULL CHECK(system_category IN ('监控','通信','收费')),
                equipment_type TEXT NOT NULL, location TEXT NOT NULL,
                model TEXT, manufacturer TEXT, commissioned_on TEXT,
                status TEXT, remarks TEXT
            );
            CREATE TABLE IF NOT EXISTS MaintainInfo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                equipment_id INTEGER NOT NULL REFERENCES EquipmentInfo(id) ON DELETE RESTRICT,
                maintained_at TEXT NOT NULL, kind TEXT NOT NULL, content TEXT NOT NULL,
                operator TEXT, result TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_group ON EquipmentInfo(highway,equipment_type);
            CREATE INDEX IF NOT EXISTS idx_time ON MaintainInfo(equipment_id,maintained_at);
        """)

    def equipment(self, number="", name="", highway="", kind="", order="equipment_no", desc=False):
        if order not in ("equipment_no", "name"):
            raise ValueError("排序字段无效")
        sql = "SELECT * FROM EquipmentInfo WHERE 1=1"
        args = []
        for criterion, value in (("equipment_no=?", number), ("instr(name,?)>0", name),
                                 ("highway=?", highway), ("equipment_type=?", kind)):
            if value:
                sql += " AND " + criterion
                args.append(value)
        direction = "DESC" if desc else "ASC"
        return self.conn.execute(f"{sql} ORDER BY {order} {direction}, id", args).fetchall()

    def history(self, eid, desc=True):
        direction = "DESC" if desc else "ASC"
        return self.conn.execute(f"""SELECT * FROM MaintainInfo WHERE equipment_id=?
            ORDER BY maintained_at {direction}, id {direction}""", (eid,)).fetchall()

    def totals(self, road, kind=""):
        if kind:
            return self.conn.execute("""SELECT ? AS equipment_type, COUNT(*) AS total
                FROM EquipmentInfo WHERE highway=? AND equipment_type=?""",
                (kind, road, kind)).fetchall()
        return self.conn.execute("""SELECT equipment_type, COUNT(*) AS total
            FROM EquipmentInfo WHERE highway=? GROUP BY equipment_type ORDER BY equipment_type""",
            (road,)).fetchall()

    def choices(self, field):
        if field not in ("highway", "equipment_type"):
            raise ValueError("无效的分类字段")
        return [r[0] for r in self.conn.execute(
            f"SELECT DISTINCT {field} FROM EquipmentInfo ORDER BY {field}")]

    def save(self, values, row_id=None, owner=None):
        # 表名、列名只来自程序常量。养护操作同时限定所属设备。
        table, fields = ("EquipmentInfo", E_FIELDS) if owner is None else (
            "MaintainInfo", M_FIELDS)
        args = [values[k] for k in fields]
        if row_id is None:
            if owner is not None:
                fields = fields + ("equipment_id",)
                args.append(owner)
            placeholders = ",".join("?" for _ in args)
            return self.conn.execute(
                f"INSERT INTO {table} ({','.join(fields)}) VALUES ({placeholders})", args).lastrowid
        sets = ",".join(f"{key}=?" for key in fields)
        sql = f"UPDATE {table} SET {sets} WHERE id=?"
        args.append(row_id)
        if owner is not None:
            sql += " AND equipment_id=?"
            args.append(owner)
        if not self.conn.execute(sql, args).rowcount:
            raise ValueError("记录不存在，请刷新。")
        return row_id

    def delete(self, row_id, owner=None):
        if owner is None:
            cur = self.conn.execute("DELETE FROM EquipmentInfo WHERE id=?", (row_id,))
        else:
            cur = self.conn.execute("DELETE FROM MaintainInfo WHERE id=? AND equipment_id=?",
                                    (row_id, owner))
        if not cur.rowcount:
            raise ValueError("记录不存在，请刷新。")

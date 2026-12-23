"""设备、养护和统计业务规则。"""
import sqlite3
from datetime import datetime
from database import E_FIELDS, M_FIELDS

SYSTEMS = ("监控", "通信", "收费")


def clean(data, fields, required):
    values = {key: data.get(key, "").strip() for key in fields}
    if not all(values[key] for key in fields[:required]):
        raise ValueError("请填写全部带 * 的必填项。")
    return values


def date_text(value, fmt):
    try:
        parsed = datetime.strptime(value, fmt)
    except ValueError:
        raise ValueError("日期或时间无效，请检查年月日及时间格式。") from None
    return parsed.isoformat(" ", timespec="seconds") if "%H" in fmt else parsed.date().isoformat()


class Service:
    def __init__(self, db):
        self.db = db

    def save_equipment(self, data, row_id=None):
        v = clean(data, E_FIELDS, 6)
        v["equipment_no"] = number = v["equipment_no"].upper()
        if v["system_category"] not in SYSTEMS:
            raise ValueError("请选择监控、通信或收费系统。")
        if v["commissioned_on"]:
            v["commissioned_on"] = date_text(v["commissioned_on"], "%Y-%m-%d")
        try:
            with self.db.conn:
                return self.db.save(v, row_id)
        except sqlite3.IntegrityError as exc:
            if "EquipmentInfo.equipment_no" in str(exc):
                raise ValueError(f"设备编号 {number} 已存在，请更换编号。") from exc
            raise

    def save_history(self, eid, data, row_id=None):
        if eid is None:
            raise ValueError("请先选择设备。")
        v = clean(data, M_FIELDS, 3)
        v["maintained_at"] = date_text(v["maintained_at"], "%Y-%m-%d %H:%M:%S")
        try:
            with self.db.conn:
                return self.db.save(v, row_id, eid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("关联设备不存在。") from exc

    def remove(self, row_id, owner=None):
        try:
            with self.db.conn:
                self.db.delete(row_id, owner)
        except sqlite3.IntegrityError as exc:
            raise ValueError("该设备有养护历史，不能删除。请先查看养护记录。") from exc

    def search(self, number="", name="", **filters):
        return self.db.equipment(number.strip().upper(), name.strip(), **filters)

    def history(self, eid, desc=True):
        return self.db.history(eid, desc)

    def options(self, field):
        return self.db.choices(field)

    def totals(self, road, kind=""):
        return self.db.totals(road, kind) if road else []

    def demo(self):
        # 演示数据整批提交，空库以外拒绝加载。
        with self.db.conn:
            if self.search():
                raise ValueError("仅空设备库可加载示例。")
            for no, road, system, kind, place in [
                ("JK-001", "甲高速", "监控", "摄像机", "K12+300 上行"),
                ("JK-002", "甲高速", "监控", "摄像机", "K15+600 下行"),
                ("TX-001", "甲高速", "通信", "光传输设备", "东站机房"),
                ("SF-001", "甲高速", "收费", "车道控制器", "东站入口 1"),
                ("JK-003", "乙高速", "监控", "摄像机", "K32+100 上行")]:
                eid = self.db.save(dict(zip(E_FIELDS, (no, kind, road, system, kind, place,
                                                       "", "", "2025-05-01", "在用", "示例"))))
                if no == "JK-001":
                    for day, task in (("12", "清洁镜头"), ("02", "检查供电")):
                        self.db.save(dict(zip(M_FIELDS, (f"2026-12-{day} 10:00:00",
                                                        "巡检", task, "张工", "正常"))), owner=eid)

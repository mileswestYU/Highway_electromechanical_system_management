"""独立临时库的回归测试，安装 PySide6 后同时运行离屏界面测试。"""
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from database import Database, DB_PATH
from services import Service


class Tests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=DB_PATH.parent)
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.db = Database(self.path)
        self.addCleanup(self.db.conn.close)
        self.s = Service(self.db)
        self.s.demo()
        self.row = dict(self.s.search(number="jk-001")[0])
        self.eid = self.row["id"]

    def test_search_duplicate(self):
        self.assertEqual(len(self.s.search(name="摄像")), 3)
        self.assertEqual(len(self.s.search(number="JK")), 0)
        self.assertFalse(self.s.search(name="' OR 1=1"))
        for key in (None, self.s.search(number="JK-002")[0]["id"]):
            with self.assertRaisesRegex(ValueError, "已存在"):
                self.s.save_equipment(dict(self.row, equipment_no=" jk-001 "), key)
        with self.assertRaises(ValueError):
            self.s.demo()
        self.assertEqual(len(self.s.search()), 5)

    def test_edit_and_reopen(self):
        self.s.save_equipment(dict(self.row, equipment_no=" jk-008 ", location="新位置"), self.eid)
        rec = dict(self.s.history(self.eid)[0])
        self.s.save_history(self.eid, dict(rec, result="已修复"), rec["id"])
        self.db.conn.close()
        db = Database(self.path)
        self.addCleanup(db.conn.close)
        self.assertEqual(db.equipment(number="JK-008")[0]["location"], "新位置")
        self.assertEqual(db.history(self.eid)[0]["result"], "已修复")

    def test_delete(self):
        with self.assertRaisesRegex(ValueError, "养护历史"):
            self.s.remove(self.eid)
        other = self.s.save_equipment(dict(self.row, equipment_no="abc"))
        rec = self.s.save_history(other, dict(self.s.history(self.eid)[0]))
        with self.assertRaises(ValueError):
            self.s.remove(rec, self.eid)
        self.s.remove(rec, other)
        self.s.remove(other)
        self.assertFalse(self.s.search(number="ABC"))
        self.assertEqual(len(self.s.history(self.eid)), 2)

    def test_counts(self):
        self.assertEqual(sum(r["total"] for r in self.s.totals("甲高速")), 4)
        for road, kind, count in [("甲高速", "摄像机", 2), ("乙高速", "摄像机", 1),
                                  ("乙高速", "车道控制器", 0)]:
            self.assertEqual(self.s.totals(road, kind)[0]["total"], count)
            self.assertEqual(len(self.s.search(highway=road, kind=kind)), count)

    def test_sort(self):
        for desc in (True, False):
            for field in ("equipment_no", "name"):
                items = [r[field] for r in self.s.search(order=field, desc=desc)]
                self.assertEqual(items, sorted(items, reverse=desc))
            times = [r["maintained_at"] for r in self.s.history(self.eid, desc)]
            self.assertEqual(times, sorted(times, reverse=desc))

    def test_invalid(self):
        for bad in ({"name": " "}, {"commissioned_on": "2026-02-29"}, {"system_category": "其他"}):
            with self.assertRaises(ValueError):
                self.s.save_equipment(dict(self.row, **bad), self.eid)
        with self.assertRaises(ValueError):
            self.s.save_history(999, dict(self.s.history(self.eid)[0]))

    @unittest.skipUnless(find_spec("PySide6"), "需要 PySide6")
    def test_empty_window_and_form(self):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication, QMessageBox
        from PySide6.QtTest import QTest
        from PySide6.QtCore import QPoint, Qt
        from ui import Window, Editor
        app = QApplication.instance() or QApplication([])
        db = Database(":memory:")
        self.addCleanup(db.conn.close)
        w = Window(Service(db))
        self.addCleanup(w.close)
        w.show()
        app.processEvents()
        self.assertFalse(w.add_record.isEnabled())
        self.assertTrue(w.demo_btn.isEnabled())
        dialog = Editor(w, w.service)
        for field, value in (("equipment_no", "zz-01"), ("name", "测速仪"),
                             ("location", "K1+200")):
            dialog.inputs[field].setText(value)
        dialog.inputs["highway"].setCurrentText("丙高速")
        dialog.inputs["equipment_type"].setCurrentText("测速仪")
        with patch.object(QMessageBox, "warning") as warning:
            dialog.save()
            warning.assert_not_called()
            duplicate = Editor(w, w.service, w.service.search()[0])
            duplicate.row_id = None
            duplicate.save()
            warning.assert_called_once()
        w.refresh(dialog.row_id)
        self.assertEqual(w.grid.item(0, 0).text(), "ZZ-01")
        self.assertFalse(w.demo_btn.isEnabled())
        w.service.remove(dialog.row_id)
        w.refresh()
        w.demo_btn.click()
        self.assertEqual(w.grid.rowCount(), 5)
        header = w.grid.horizontalHeader()
        QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton,
                         pos=QPoint(25, header.height() // 2))
        self.assertEqual(w.grid.item(0, 0).text(), "TX-001")
        w.tabs.setCurrentIndex(2)
        w.road.setCurrentText("甲高速")
        w.kind.setCurrentText("摄像机")
        self.assertEqual(w.groups.item(0, 1).text(), "2")
        w.drill(0, 1)
        self.assertEqual(w.grid.rowCount(), 2)

    @unittest.skipUnless(find_spec("PySide6"), "需要 PySide6")
    def test_window(self):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication, QMessageBox, QDialogButtonBox
        from ui import Window, Editor
        app = QApplication.instance() or QApplication([])
        w = Window(self.s)
        self.addCleanup(w.close)
        w.show()
        app.processEvents()
        w.keyword.setText("摄像机")
        w.search()
        self.assertEqual(w.grid.rowCount(), 3)
        w.grid.selectRow(0)
        w.open_history()
        self.assertEqual(w.records.rowCount(), 2)
        w.sort_time(0)
        self.assertIn("12-02", w.records.item(0, 0).text())

        def fill_and_save(dialog):
            dialog.inputs["content"].setPlainText("检查摄像机供电")
            buttons = dialog.findChild(QDialogButtonBox)
            for button in buttons.buttons():
                if buttons.buttonRole(button) == QDialogButtonBox.ButtonRole.AcceptRole:
                    button.click()
                    break
            return dialog.result()

        with patch.object(Editor, "exec", new=fill_and_save):
            w.add_record.click()
        self.assertEqual(len(self.s.history(self.eid)), 3)
        self.assertEqual(w.records.rowCount(), 3)
        self.assertEqual(w.records.item(w.records.currentRow(), 2).text(), "检查摄像机供电")
        w.tabs.setCurrentIndex(0)
        w.grid.selectRow(1)
        for answer, count in [(QMessageBox.StandardButton.No, 3), (QMessageBox.StandardButton.Yes, 2)]:
            with patch.object(QMessageBox, "question", return_value=answer):
                w.delete()
            self.assertEqual(w.grid.rowCount(), count)


if __name__ == "__main__":
    unittest.main(verbosity=2)

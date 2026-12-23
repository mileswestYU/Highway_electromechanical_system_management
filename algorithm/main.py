"""从任意工作目录启动桌面程序。"""
import sys
import sqlite3
from database import Database, DB_PATH
from services import Service


def main():
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        if "--classic" in sys.argv:
            from ui import Window
        else:
            from window import WebWindow as Window, INDEX
    except ModuleNotFoundError as exc:
        if exc.name != "PySide6":
            raise
        sys.exit("请在 traffic 环境的项目根目录执行 python -m pip install -r algorithm/requirements.txt")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    if "--classic" not in sys.argv and not INDEX.is_file():
        QMessageBox.critical(None, "缺少前端文件", "请在 algorithm/frontend 执行 npm ci 和 npm run build。")
        return 1
    if "--local" not in sys.argv:
        from remote import RemoteService
        service = RemoteService()
        if "--classic" in sys.argv:
            from login import sign_in
            if not sign_in(service):
                service.close()
                return 0
        window = Window(service)
        window.show()
        try:
            return app.exec()
        finally:
            service.close()
    try:
        db = Database()
    except (sqlite3.Error, OSError) as exc:
        QMessageBox.critical(None, "无法打开数据库", f"{DB_PATH}\n{exc}")
        return 1
    try:
        window = Window(Service(db))
        window.show()
        return app.exec()
    finally:
        db.conn.close()


if __name__ == "__main__":
    sys.exit(main())

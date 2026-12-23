"""Host the bundled Vue application and expose the desktop operations it needs."""
import json
import sqlite3
from pathlib import Path

from PySide6.QtCore import QThread, QCoreApplication, QObject, QTimer, QUrl, Signal, Slot, Qt
from PySide6.QtWidgets import QMainWindow, QMessageBox, QLabel
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

from ui import STYLE

INDEX = Path(__file__).resolve().parent / "frontend" / "dist" / "index.html"


class LocalPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main_frame):
        return url.isLocalFile() and Path(url.toLocalFile()).resolve() == INDEX


class Bridge(QObject):
    report = Signal(str, str)
    snapshot = Signal(str)
    status = Signal(str, str)
    completed = Signal(str, int, int)

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    @Slot()
    def ready(self):
        self.window.startup.stop()
        self.window.refresh()
        self.window.show_status()

    @Slot()
    def sync(self):
        if self.window.remote:
            self.window.enqueue("sync")
        else:
            self.window.refresh()
            self.window.show_status()

    reply = Signal(str, str)

    @Slot(str, str)
    def submit(self, command, payload):
        QTimer.singleShot(0, lambda: self.window.perform(command, payload))


class WebWindow(QMainWindow):
    def __init__(self, service):
        super().__init__()
        self.service = service
        self.remote = getattr(service, "remote", False)
        self.revision = 0
        self.busy = False
        self.setWindowTitle("高速公路机电设备信息管理系统")
        self.setMinimumSize(820, 590)
        self.resize(1320, 830)
        self.setStyleSheet(STYLE)
        self.connection = QLabel("正在连接" if self.remote else "本地模式")
        self.view = QWebEngineView()
        self.setCentralWidget(self.view)
        page = LocalPage(self.view)
        self.view.setPage(page)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        self.channel = QWebChannel(page)
        self.bridge = Bridge(self)
        self.channel.registerObject("desktop", self.bridge)
        page.setWebChannel(self.channel)
        self.startup = QTimer(self)
        self.startup.setSingleShot(True)
        self.startup.timeout.connect(self.fallback)
        self.startup.start(15000)
        page.renderProcessTerminated.connect(lambda *_: self.startup.start(100))
        self.view.loadFinished.connect(lambda ok: None if ok else self.startup.start(100))
        self.view.load(QUrl.fromLocalFile(str(INDEX)))
        if self.remote:
            from worker import Worker
            self.thread = QThread(self)
            self.worker = Worker()
            self.worker.moveToThread(self.thread)
            self.dispatch.connect(self.worker.run)
            self.shutdown.connect(self.worker.stop)
            self.worker.done.connect(self.finished)
            self.thread.finished.connect(self.worker.deleteLater)
            self.thread.start()
            QCoreApplication.instance().aboutToQuit.connect(self.stop)
            self.clock = QTimer(self)
            self.clock.timeout.connect(lambda: self.enqueue("poll"))
            self.pending = 0
            self.logged = False

    dispatch = Signal(str, str)
    shutdown = Signal()

    def stop(self):
        if self.thread.isRunning():
            self.clock.stop()
            self.shutdown.emit()
            self.thread.wait()

    def enqueue(self, cmd, payload="{}"):
        if cmd in ("sync", "poll") and self.pending:
            return
        self.pending += 1
        self.dispatch.emit(cmd, payload)

    @Slot(str, object)
    def finished(self, cmd, result):
        self.pending -= 1
        error = result.pop("error", "")
        status = result.pop("status", None)
        result.pop("saved", None)
        if status:
            self.connection.setText(status)
            self.connection.setToolTip(error or "远程 PostgreSQL · 每 5 秒检查更新")
        completed = result.pop("completed", None)
        if "report" in result:
            self.bridge.report.emit(cmd, json.dumps(result.pop("report"), ensure_ascii=False))
        if "user" in result:
            self.logged = bool(result["user"])
            if self.logged:
                self.clock.start(5000)
            else:
                self.clock.stop()
            self.bridge.snapshot.emit(json.dumps(result, ensure_ascii=False))
        self.show_status()
        if completed:
            self.bridge.completed.emit(cmd, *completed)
        if cmd not in ("poll", "sync"):
            self.bridge.reply.emit(cmd, error)

    def fallback(self):
        if not self.isVisible():
            return
        from ui import Window
        if self.remote:
            self.stop()
            if not self.service.user:
                from login import sign_in
                if not sign_in(self.service, self):
                    self.close()
                    return
        self.classic = Window(self.service)
        self.classic.show()
        self.classic.statusBar().showMessage("网页渲染进程启动失败，已切换至原生界面。", 12000)
        self.close()

    def show_status(self):
        self.bridge.status.emit(self.connection.text(), self.connection.toolTip())

    def refresh(self):
        self.revision += 1
        records = self.service.db.conn.execute(
            "SELECT * FROM MaintainInfo ORDER BY maintained_at DESC, id DESC")
        self.bridge.snapshot.emit(json.dumps({
            "equipment": [dict(r) for r in self.service.search()],
            "history": [dict(r) for r in records],
            "user": self.service.user if self.remote else None,
            "remote": self.remote, "revision": self.revision,
        }, ensure_ascii=False))

    def perform(self, command, payload):
        if self.remote:
            self.enqueue(command, payload)
            return
        if self.busy:
            return
        self.busy = True
        error = ""
        try:
            fields = json.loads(payload)
            if command == "demo" and not self.remote:
                self.service.demo()
                self.refresh()
                return
            row_id, owner = fields["id"] or None, fields["owner"] or None
            if row_id and fields["revision"] != self.revision:
                raise ValueError("列表已更新，请重新打开核对后再提交。")
            if command == "delete" and row_id:
                self.service.remove(row_id, owner)
            elif command == "edit" and owner:
                row_id = self.service.save_history(owner, fields["body"], row_id)
            elif command == "edit":
                row_id = self.service.save_equipment(fields["body"], row_id)
            else:
                raise ValueError("无效操作")
            self.refresh()
            self.bridge.completed.emit(command, row_id, owner or 0)
        except (ValueError, OSError, KeyError, TypeError, sqlite3.Error) as exc:
            error = str(exc)
        finally:
            self.busy = False
            self.bridge.reply.emit(command, error)

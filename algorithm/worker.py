"""Serialize desktop network I/O in one Qt thread, including SSH startup."""
import json
import subprocess
import time

from PySide6.QtCore import QObject, QThread, Signal, Slot
from remote import RemoteService


class Worker(QObject):
    done = Signal(str, object)
    service = None
    revision = None
    published = None

    @Slot()
    def stop(self):
        if self.service:
            self.service.close()
            self.service = None
        QThread.currentThread().quit()

    def request(self, method, path, body=None, version=None):
        self.service.send(method, path, body, version)
        return self.service.receive()

    def snapshot(self, result):
        data = self.request("GET", "/snapshot", version=self.revision)
        user = self.service.user = data["user"]
        self.revision = data["revision"]
        if not data.get("unchanged"):
            history = data["maintenance"]
            for row in history:
                row["maintained_at"] = row["maintained_at"].replace("T", " ")
            history.sort(key=lambda row: (row["maintained_at"], row["id"]), reverse=True)
            result.update(equipment=data["equipment"], history=history)
        if self.published != user or "equipment" in result:
            result.update(user=user, revision=self.revision)
            self.published = user
        result["status"] = "已同步 " + time.strftime("%H:%M:%S")

    def execute(self, cmd, fields, result):
        service = self.service
        if cmd in ("login", "register", "logout", "health"):
            if service.session and cmd != "logout":
                raise ValueError("当前账号已登录")
            service.account(cmd, fields)
            if cmd == "login":
                self.snapshot(result)
            return
        if not service.session:
            raise ValueError("请重新登录。")
        if time.monotonic() >= service.renew_at:
            service.account("refresh")
        if cmd in ("users", "logs"):
            result["report"] = self.request("GET", "/" + cmd, fields)
            return
        if cmd in ("profile", "password", "access"):
            path = {"profile": "/auth/me", "password": "/auth/password"}.get(cmd)
            if cmd == "access":
                path = "/users/" + str(int(fields.pop("id")))
            self.request("PUT", path, fields)
            if cmd == "password":
                service.clear_session()
                return
            if cmd == "access":
                return
            result["saved"] = True
        elif cmd in ("edit", "delete"):
            rid, owner = int(fields["id"]), int(fields["owner"])
            version = fields.get("version")
            if (rid and not version) or (cmd == "delete" and not rid):
                raise ValueError("请刷新并重新打开记录。")
            path = "/equipment"
            if owner:
                path += f"/{owner}/maintenance"
            if rid:
                path += f"/{rid}"
            method = "DELETE" if cmd == "delete" else ("PUT" if rid else "POST")
            row = self.request(method, path, None if cmd == "delete" else fields["body"], version)
            result.update(saved=True, completed=(row["id"], owner))
        elif cmd not in ("poll", "sync"):
            raise ValueError("无效操作")
        self.snapshot(result)

    @Slot(str, str)
    def run(self, cmd, payload):
        result = {}
        try:
            if self.service is None:
                self.service = RemoteService()
            self.execute(cmd, json.loads(payload), result)
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
            if self.service:
                self.service.proc.kill()
                self.service.proc.waitForFinished(1000)
            result["status"] = "离线 · 重试中"
            result["error"] = "连接中断，请恢复连接并核对结果后再操作。"
        except ValueError as exc:
            result["error"] = str(exc)
        except Exception:
            result["error"] = "处理响应失败，请检查客户端及服务器版本。"
        if result.get("saved") and result.pop("error", None):
            result["status"] = "已保存 · 待同步"
        if cmd == "login" and result.get("error") and self.service:
            self.service.clear_session()
        if not self.service or not self.service.session:
            self.revision = self.published = None
            result.update(user=None, equipment=[], history=[], revision=1)
            result.setdefault("status", "请登录")
        self.done.emit(cmd, result)

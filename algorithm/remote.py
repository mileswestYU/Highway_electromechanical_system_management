"""Remote desktop service. Cache only the last confirmed server snapshot in RAM."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import QApplication

from database import Database, E_FIELDS, M_FIELDS, ROOT
from services import Service


class RemoteService(Service):
    remote = True

    def __init__(self):
        super().__init__(Database(":memory:"))
        self.proc = QProcess()
        self.directory = ROOT / "data" / "remote"
        self.key_dir = tempfile.TemporaryDirectory()
        self.key = Path(self.key_dir.name) / "identity"
        self.snapshot = None
        self.versions = {}
        self.pending = False
        self.next_poll = 0
        self.online = False

        self.session = ""
        self.user = None
        self.renew_at = 0

    def clear_session(self):
        self.user = None
        self.session = ""
        self.online = self.pending = False
        self.apply_snapshot({"equipment": [], "maintenance": []})
        self.snapshot = None
        if hasattr(self, "window"):
            self.window.connection.setText("请登录")
            self.window.refresh()

    def account(self, operation, fields=None):
        if operation not in ("login", "register", "refresh", "logout", "health"):
            raise ValueError("无效操作")
        try:
            if self.pending:
                self.pending = False
                self.receive()
            if operation == "health":
                self.send("GET", "/health")
            else:
                self.send("POST", "/auth/" + operation, fields)
            reply = self.receive()
            if operation in ("login", "refresh"):
                self.user = reply["user"]
                self.session = reply["access"]
                self.renew_at = time.monotonic() + 1200
                self.next_poll = 0
            return self.user
        except (OSError, subprocess.SubprocessError) as exc:
            self.proc.kill()
            self.proc.waitForFinished(1000)
            raise ValueError("无法连接服务器，请检查网络与客户端密钥。") from exc
        finally:
            if operation == "logout":
                self.clear_session()

    def prepare_key(self):
        # Windows OpenSSH checks the private key against the current user's SID.
        if not self.key.exists():
            if os.name == "nt":
                opts = dict(creationflags=subprocess.CREATE_NO_WINDOW, stderr=subprocess.STDOUT)
                user = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"], **opts)
                sid = re.search(rb"S-1-[0-9-]+", user).group().decode()
                subprocess.check_output(["icacls", self.key_dir.name, "/inheritance:r",
                                         "/grant:r", f"*{sid}:(OI)(CI)F"], **opts)
            shutil.copyfile(self.directory / "client_key", self.key)
            if os.name == "nt":
                subprocess.check_output(["icacls", str(self.key), "/inheritance:r",
                                         "/grant:r", f"*{sid}:F", "/remove", "*S-1-3-4"], **opts)
            else:
                self.key.chmod(0o600)

    def send(self, method, path, body=None, version=None):
        if self.proc.state() == QProcess.ProcessState.NotRunning:
            # Keep the deployment address outside source control and the EXE.
            host = os.environ.get("TRAFFIC_SSH_HOST", "").strip()
            if not host:
                config = self.directory / "host.txt"
                if config.is_file():
                    host = config.read_text(encoding="utf-8-sig").strip()
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", host):
                raise ValueError("请配置 data/remote/host.txt 中的服务器域名或 IPv4 地址。")
            self.prepare_key()
            self.proc.setWorkingDirectory(str(self.directory))
            self.proc.start("ssh", [
                "-T", "-F", os.devnull, "-i", str(self.key), "-o", "BatchMode=yes",
                "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", "UserKnownHostsFile=known_hosts", "-o", "ConnectTimeout=6",
                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
                f"traffic-client@{host}"])
            if not self.proc.waitForStarted(2000):
                raise OSError("请检查 OpenSSH 客户端")
        message = dict(method=method, path=path, body=body, version=version, session=self.session)
        payload = json.dumps(message).encode() + b"\n"
        if len(payload) > 1048576:
            raise ValueError("提交内容过长，请精简后重试。")
        if self.proc.write(payload) != len(payload):
            raise OSError("发送失败")
        self.deadline = time.monotonic() + 10

    def receive(self):
        while not self.proc.canReadLine():
            remaining = int(1000 * (self.deadline - time.monotonic()))
            if remaining <= 0 or not self.proc.waitForReadyRead(remaining):
                reason = bytes(self.proc.readAllStandardError()).decode(errors="replace")
                raise OSError(reason.strip() or "连接超时")
        reply = json.loads(bytes(self.proc.readLine()))
        if reply["status"] == 401 and self.session:
            self.clear_session()
        if reply["status"] >= 500:
            raise OSError("远程接口暂不可用")
        if reply["status"] >= 400:
            detail = reply["data"].get("detail")
            raise ValueError(detail if isinstance(detail, str) else "请核对必填项、日期和时间格式。")
        return reply["data"]

    def apply_snapshot(self, data):
        if "user" in data:
            self.user = data["user"]
        if data == self.snapshot:
            return False
        versions = {}
        with self.db.conn as db:
            db.execute("DELETE FROM MaintainInfo")
            db.execute("DELETE FROM EquipmentInfo")
            for name, table, fields in (
                ("equipment", "EquipmentInfo", ("id", *E_FIELDS)),
                ("maintenance", "MaintainInfo", ("id", "equipment_id", *M_FIELDS)),
            ):
                for row in data[name]:
                    if name == "maintenance":
                        row = dict(row, maintained_at=row["maintained_at"].replace("T", " "))
                    versions[(row.get("equipment_id"), row["id"])] = row["version"]
                    db.execute(f"INSERT INTO {table} ({','.join(fields)}) VALUES "
                               f"({','.join('?' for _ in fields)})", [row[k] for k in fields])
        self.versions = versions
        self.snapshot = data
        return True

    def attach(self, window):
        self.window = window
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.poll)
        self.timer.start(200)
        self.poll()

    def disconnect(self, error):
        self.online = self.pending = False
        self.proc.kill()
        self.proc.waitForFinished(1000)
        self.window.connection.setText("离线 · 重试中")
        self.window.connection.setToolTip(str(error))
        self.next_poll = time.monotonic() + 5

    def poll(self, force=False):
        if not self.session or QApplication.activeModalWidget():
            return
        try:
            if not self.pending:
                if not force and time.monotonic() < self.next_poll:
                    return
                if time.monotonic() >= self.renew_at:
                    self.account("refresh")
                self.send("GET", "/snapshot")
                self.pending = True
            if not self.proc.canReadLine() and time.monotonic() < self.deadline:
                if self.proc.state() != QProcess.ProcessState.NotRunning:
                    return
            self.pending = False
            changed = self.apply_snapshot(self.receive())
            self.online = True
            self.next_poll = time.monotonic() + 5
            self.window.connection.setText("已同步 " + time.strftime("%H:%M:%S"))
            self.window.connection.setToolTip("远程 PostgreSQL · 每 5 秒自动同步")
            if changed:
                self.window.refresh()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.disconnect(exc)

    def write(self, body, row_id, owner):
        if not self.online:
            raise ValueError("尚未连接服务器，请在同步成功后提交。")
        path = "/equipment"
        if owner is not None:
            path += f"/{owner}/maintenance"
        version = None
        if row_id is not None:
            path += f"/{row_id}"
            version = self.versions.get((owner, row_id))
            if not version:
                raise ValueError("记录已变更，请刷新。")
        method = "DELETE" if body is None else ("POST" if row_id is None else "PUT")
        try:
            # Drain an earlier poll without replacing the editor's original version.
            if self.pending:
                self.pending = False
                self.receive()
            self.send(method, path, body, version)
            result = self.receive()
        except OSError as exc:
            self.disconnect(exc)
            raise ValueError("连接中断，提交结果待确认。请恢复连接并核对记录后再操作。") from exc
        finally:
            self.next_poll = 0
        try:
            self.send("GET", "/snapshot")
            self.apply_snapshot(self.receive())
        except (OSError, ValueError) as exc:
            self.disconnect(exc)
        return result["id"]

    def save_equipment(self, data, row_id=None):
        return self.write(data, row_id, None)

    def save_history(self, eid, data, row_id=None):
        if eid is None:
            raise ValueError("请先选择设备。")
        return self.write(data, row_id, eid)

    def remove(self, row_id, owner=None):
        self.write(None, row_id, owner)

    def close(self):
        if hasattr(self, "timer"):
            self.timer.stop()
        self.proc.close()
        self.key_dir.cleanup()
        self.db.conn.close()

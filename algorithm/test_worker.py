"""Offline checks for the Qt worker's conditional synchronization."""
import json
import unittest
from unittest.mock import Mock

from worker import Worker


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.worker = Worker()
        self.service = self.worker.service = Mock(session="test", renew_at=float("inf"))
        self.events = []
        self.worker.done.connect(lambda cmd, value: self.events.append(value))
        self.user = {"id": 1, "role": "maintainer"}
        self.changed = {"user": self.user, "revision": 4, "equipment": [],
                        "maintenance": [{"maintained_at": "2026-12-23T12:00:00", "id": 8}]}
        self.unchanged = {"user": self.user, "revision": 4, "unchanged": True}

    def test_conditional_request_and_role_change(self):
        self.service.receive.side_effect = [
            self.changed, self.unchanged, dict(self.unchanged, user={"id": 1, "role": "viewer"})]
        for _ in range(3):
            self.worker.run("poll", "{}")
        first, second, third = self.events
        self.assertEqual(first["history"][0]["maintained_at"], "2026-12-23 12:00:00")
        self.service.send.assert_called_with("GET", "/snapshot", None, 4)
        self.assertEqual(set(second), {"status"})
        self.assertNotIn("equipment", third)
        self.assertEqual(third["user"]["role"], "viewer")

    def test_stale_row_does_not_retry(self):
        self.service.receive.side_effect = ValueError("记录已更新")
        self.worker.run("edit", json.dumps(dict(id=2, owner=3, version="17", body={})))
        self.service.send.assert_called_once_with("PUT", "/equipment/3/maintenance/2", {}, "17")
        self.assertIn("error", self.events[0])

    def test_missing_version_blocks_delete(self):
        self.worker.run("delete", json.dumps(dict(id=2, owner=0)))
        self.service.send.assert_not_called()
        self.assertIn("error", self.events[0])

    def test_saved_then_disconnected(self):
        self.service.receive.side_effect = [{"id": 9}, OSError()]
        self.worker.run("edit", json.dumps(dict(id=0, owner=0, body={})))
        self.assertEqual(self.events[0]["completed"], (9, 0))
        self.assertEqual(self.events[0]["status"], "已保存 · 待同步")
        self.assertNotIn("error", self.events[0])

    def test_revoked_session_clears_data(self):
        def revoke():
            self.service.session = ""
            raise ValueError("登录已失效")
        self.service.receive.side_effect = revoke
        self.worker.run("poll", "{}")
        self.assertIsNone(self.events[0]["user"])
        self.assertEqual(self.events[0]["equipment"], [])
        self.assertEqual(self.events[0]["history"], [])


if __name__ == "__main__":
    unittest.main()

"""Run: py -3 -m unittest discover -v (works offline without Coze credentials)."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from coze_local_backend import CozeClient, LocalServer
from memory_store import MemoryStore, MemoryValidationError


class FakeCoze:
    bot_id = "bot-test"

    def __init__(self):
        self.calls = []

    def chat(self, client_id, message, conversation_id, new_conversation, memory_context="", role_id=None):
        self.calls.append((client_id, message, conversation_id, new_conversation, memory_context))
        return {"reply": "Coze模拟响应：" + message, "conversation_id": "123456789", "bot_id": self.bot_id}


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "memories.sqlite3"
        self.store = MemoryStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_off_by_default(self):
        self.assertFalse(self.store.enabled("user-a"))
        with self.assertRaises(MemoryValidationError):
            self.store.add("user-a", "我喜欢散步")

    def test_save_restart_search_delete(self):
        self.store.set_enabled("user-a", True)
        row = self.store.add("user-a", "我烦躁的时候喜欢散步", "有效方法")
        self.assertIn("散步", self.store.retrieve("user-a", "我烦躁时怎样更舒服？"))
        after_restart = MemoryStore(self.path)
        self.assertEqual(after_restart.list("user-a")[0]["id"], row["id"])
        self.assertEqual(len(after_restart.list("user-b")), 0)
        after_restart.update("user-a", row["id"], "我烦躁的时候喜欢听白噪音", "有效方法")
        self.assertIn("白噪音", after_restart.list("user-a")[0]["content"])
        self.assertTrue(after_restart.delete("user-a", row["id"]))
        self.assertEqual(after_restart.list("user-a"), [])

    def test_disable_keeps_data_but_blocks_injection(self):
        self.store.set_enabled("user-a", True)
        self.store.add("user-a", "我喜欢安静的音乐", "偏好")
        self.store.set_enabled("user-a", False)
        self.assertEqual(len(self.store.list("user-a")), 1)
        self.assertNotIn("音乐", self.store.retrieve("user-a", "我喜欢什么音乐"))

    def test_per_user_isolation_and_clear(self):
        self.store.set_enabled("user-a", True)
        self.store.set_enabled("user-b", True)
        self.store.add("user-a", "我喜欢爵士乐", "偏好")
        self.store.add("user-b", "我喜欢民谣", "偏好")
        self.assertEqual(self.store.delete_all("user-a"), 1)
        self.assertEqual(len(self.store.list("user-b")), 1)
        self.assertNotIn("民谣", self.store.retrieve("user-a", "音乐"))

    def test_no_unrelated_memory_on_hello(self):
        self.store.set_enabled("user-a", True)
        self.store.add("user-a", "我喜欢高山徒步", "偏好")
        self.assertNotIn("高山徒步", self.store.retrieve("user-a", "你好"))


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = FakeCoze()
        self.store = MemoryStore(Path(self.tmp.name) / "memory.sqlite3")
        self.server = LocalServer(("127.0.0.1", 0), self.client, self.store)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.tmp.cleanup()

    def fetch(self, method, path, data=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        payload = json.dumps(data, ensure_ascii=False).encode("utf8") if data is not None else None
        conn.request(method, path, body=payload, headers={"Content-Type": "application/json"})
        r = conn.getresponse()
        result = r.status, json.loads(r.read().decode("utf8"))
        conn.close()
        return result

    def test_full_consent_and_chat_flow(self):
        self.assertEqual(self.fetch("GET", "/memory/settings?client_id=alice")[1]["enabled"], False)
        status, data = self.fetch("POST", "/memories", {"client_id": "alice", "content": "我烦躁时喜欢散步", "category": "有效方法"})
        self.assertEqual(status, 400)
        status, _ = self.fetch("POST", "/memory/settings", {"client_id": "alice", "enabled": True})
        self.assertEqual(status, 200)
        status, data = self.fetch("POST", "/memories", {"client_id": "alice", "content": "我烦躁时喜欢散步", "category": "有效方法"})
        self.assertEqual(status, 201)
        row_id = data["memory"]["id"]
        self.assertEqual(self.fetch("GET", "/memories?client_id=alice")[1]["memories"][0]["id"], row_id)
        status, data = self.fetch("POST", "/chat", {"client_id": "alice", "message": "我烦躁时做什么？", "new_conversation": True})
        self.assertEqual(status, 200)
        self.assertEqual(data["reply"], "Coze模拟响应：我烦躁时做什么？")
        self.assertIn("散步", self.client.calls[-1][-1])
        status, _ = self.fetch("POST", "/memory/settings", {"client_id": "alice", "enabled": False})
        self.assertEqual(status, 200)
        self.fetch("POST", "/chat", {"client_id": "alice", "message": "我烦躁时做什么？"})
        self.assertNotIn("散步", self.client.calls[-1][-1])
        self.assertEqual(self.fetch("DELETE", "/memories?client_id=alice")[1]["deleted"], 1)

    def test_update_delete_one_and_identity_isolation(self):
        self.fetch("POST", "/memory/settings", {"client_id": "alice", "enabled": True})
        _, result = self.fetch("POST", "/memories", {"client_id": "alice", "content": "我喜欢喝茶"})
        identity = result["memory"]["id"]
        self.assertEqual(self.fetch("DELETE", f"/memories/{identity}?client_id=bob")[0], 404)
        self.assertEqual(self.fetch("PUT", f"/memories/{identity}", {"client_id":"alice", "content": "我喜欢喝温水", "category":"偏好"})[0], 200)
        self.assertEqual(self.fetch("DELETE", f"/memories/{identity}?client_id=alice")[1]["deleted"], 1)

    def test_upstream_custom_variable(self):
        c = CozeClient("fake-token", "bot-test")
        calls = []

        def _mock_request(method, path, *, query=None, body=None):
            calls.append((method, path, query, body))
            if path == "/v3/chat":
                return {"data": {"id": "11", "conversation_id": "22", "status": "completed", "bot_id": body["bot_id"]}}
            return {"data": [{"role":"assistant", "type":"answer", "content":"收到"}]}
        c._request = _mock_request
        self.assertEqual(c.chat("alice", "我怎么放松？", None, True, "用户喜欢散步")["reply"], "收到")
        self.assertEqual(calls[0][3]["custom_variables"]["long_term_memory"], "用户喜欢散步")
        self.assertEqual(calls[0][3]["additional_messages"][-1]["content"], "我怎么放松？")


if __name__ == "__main__":
    unittest.main(verbosity=2)

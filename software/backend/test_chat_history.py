"""Offline contract tests: no internet or real Coze token required."""
from __future__ import annotations
import http.client
import json
import tempfile
import threading
import unittest
import uuid
from pathlib import Path

from chat_history_store import ChatHistoryStore
from coze_local_backend import CozeClient, LocalServer
from memory_store import MemoryStore, MemoryValidationError


class FakeCoze:
    bot_id = "fake-bot"

    def __init__(self):
        self.calls = []

    def chat(self, client_id, message, conversation_id, new_conversation, memory_context="", role_id=None):
        self.calls.append((client_id, message, conversation_id, new_conversation, memory_context))
        if message == "FAIL":
            raise RuntimeError("fake failure")
        return {"reply": "回答：" + message, "conversation_id": conversation_id or "9081726354", "bot_id": self.bot_id}

    def suggest_memories(self, client_id, message):
        return [{"category": "偏好", "content": "用户烦躁时喜欢散步十分钟"}]


class HistoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "memory.sqlite3"
        self.mem = MemoryStore(self.path)
        self.history = ChatHistoryStore(self.path)
        self.id = str(uuid.uuid4())

    def tearDown(self):
        self.tmp.cleanup()

    def test_store_restart_isolation_and_delete(self):
        self.history.ensure_session("alice", self.id, "最近我的课程作业很多。真的有点烦")
        self.history.append("alice", self.id, "user", "最近我的课程作业很多")
        self.history.append("alice", self.id, "assistant", "我们可以一步步拆解", "12345678")
        self.assertEqual(len(self.history.list_sessions("alice")), 1)
        self.assertEqual(self.history.list_sessions("bob"), [])
        with self.assertRaises(MemoryValidationError):
            self.history.get_session("bob", self.id)
        with self.assertRaises(MemoryValidationError):
            self.history.ensure_session("bob", self.id)
        again = ChatHistoryStore(self.path)
        self.assertEqual(again.ensure_session("alice", self.id), "12345678")
        self.assertEqual(len(again.get_session("alice", self.id)["messages"]), 2)
        self.assertFalse(again.delete_session("bob", self.id))
        self.assertTrue(again.delete_session("alice", self.id))
        self.assertEqual(again.list_sessions("alice"), [])
        self.assertEqual(self.mem.list("alice"), [])

    def test_optin_candidate_review_and_disable(self):
        self.assertFalse(self.mem.auto_suggest_enabled("alice"))
        with self.assertRaises(MemoryValidationError):
            self.mem.set_auto_suggest("alice", True)
        self.mem.set_enabled("alice", True)
        self.mem.set_auto_suggest("alice", True)
        self.assertEqual(self.mem.queue_candidates("alice", [{"content": "我烦躁时喜欢散步", "category": "偏好"}]), 1)
        self.assertEqual(self.mem.queue_candidates("alice", [{"content": "我烦躁时喜欢散步", "category": "偏好"}]), 0)
        first = self.mem.list_candidates("alice")[0]
        self.assertEqual(self.mem.list("alice"), [])  # never auto-promote
        self.assertTrue(self.mem.review_candidate("alice", first["id"], True))
        self.assertEqual(len(self.mem.list("alice")), 1)
        self.assertEqual(self.mem.list_candidates("alice"), [])
        self.mem.set_enabled("alice", False)
        self.assertFalse(self.mem.auto_suggest_enabled("alice"))
        self.assertEqual(self.mem.queue_candidates("alice", [{"content": "我喜欢慢跑", "category": "偏好"}]), 0)


class HistoryEndpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = FakeCoze()
        self.server = LocalServer(("127.0.0.1", 0), self.fake,
                                  MemoryStore(Path(self.tmp.name) / "memory.sqlite3"))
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
        body = json.dumps(data, ensure_ascii=False).encode() if data is not None else None
        conn.request(method, path, body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        result = response.status, json.loads(response.read().decode())
        conn.close()
        return result

    def test_chat_reuse_history_resume_and_delete(self):
        sid = str(uuid.uuid4())
        body = {"client_id": "alice", "session_id": sid, "message": "我最近有些烦躁"}
        status, r1 = self.fetch("POST", "/chat", body)
        self.assertEqual(status, 200)
        self.assertEqual(r1["session_id"], sid)
        body["message"] = "你还记得吗？"
        status, r2 = self.fetch("POST", "/chat", body)
        self.assertEqual(status, 200)
        self.assertEqual(self.fake.calls[-1][2], "9081726354")
        self.assertFalse(self.fake.calls[-1][3])
        status, info = self.fetch("GET", "/sessions?client_id=alice")
        self.assertEqual(status, 200)
        self.assertEqual(len(info["sessions"]), 1)
        self.assertEqual(info["sessions"][0]["message_count"], 4)
        status, detail = self.fetch("GET", f"/sessions/{sid}?client_id=alice")
        self.assertEqual(status, 200)
        self.assertEqual([m["role"] for m in detail["messages"]], ["user", "assistant", "user", "assistant"])
        self.assertEqual(self.fetch("GET", f"/sessions/{sid}?client_id=bob")[0], 400)
        self.assertEqual(self.fetch("DELETE", f"/sessions/{sid}?client_id=bob")[0], 404)
        self.assertEqual(self.fetch("DELETE", f"/sessions/{sid}?client_id=alice")[0], 200)
        self.assertEqual(self.fetch("GET", "/sessions?client_id=alice")[1]["sessions"], [])

    def test_memory_retrieval_across_independent_chat_sessions(self):
        self.fetch("POST", "/memory/settings", {"client_id": "alice", "enabled": True})
        self.fetch("POST", "/memories", {"client_id": "alice", "content": "我烦躁时喜欢散步十分钟", "category": "有效方法"})
        sid1 = str(uuid.uuid4())
        sid2 = str(uuid.uuid4())
        self.fetch("POST", "/chat", {"client_id":"alice", "session_id":sid1, "message":"你好"})
        self.fetch("POST", "/chat", {"client_id":"alice", "session_id":sid2,
            "message":"我烦躁时做什么更合适？"})
        self.assertIn("散步", self.fake.calls[-1][-1])
        self.assertTrue(self.fake.calls[-1][3])  # New Coze conversation.
        self.assertIsNone(self.fake.calls[-1][2])
        self.assertEqual(len(self.fetch("GET", "/sessions?client_id=alice")[1]["sessions"]), 2)

    def test_suggestions_api_explicit_consent(self):
        self.assertFalse(self.fetch("GET", "/memory/auto-suggest?client_id=alice")[1]["enabled"])
        self.assertEqual(self.fetch("POST", "/memory/auto-suggest", {"client_id":"alice", "enabled":True})[0], 400)
        self.fetch("POST", "/memory/settings", {"client_id":"alice", "enabled":True})
        self.assertTrue(self.fetch("POST", "/memory/auto-suggest", {"client_id":"alice", "enabled":True})[1]["enabled"])
        self.assertEqual(self.fetch("GET", "/memory/candidates?client_id=alice")[1]["candidates"], [])
        self.server.memory_store.queue_candidates("alice", [{"category":"有效方法", "content":"我心烦时喜欢走路"}])
        candidate = self.fetch("GET", "/memory/candidates?client_id=alice")[1]["candidates"][0]
        self.assertEqual(self.fetch("GET", "/memories?client_id=alice")[1]["memories"], [])
        self.assertEqual(self.fetch("POST", f"/memory/candidates/{candidate['id']}",
                          {"client_id": "alice", "accept": True})[0], 200)
        self.assertEqual(len(self.fetch("GET", "/memories?client_id=alice")[1]["memories"]), 1)


class ModelExtractionTests(unittest.TestCase):
    def test_json_candidate_and_bad_response(self):
        client = CozeClient("test-token", "test-bot")
        client.chat = lambda *args, **kwargs: {"reply": '[{"content":"我烦躁时喜欢散步","category":"偏好"}]'}
        self.assertEqual(client.suggest_memories("alice", "我心烦时更喜欢散步"),
                         [{"content":"我烦躁时喜欢散步", "category":"偏好"}])
        client.chat = lambda *args, **kwargs: {"reply": "非常感谢你告诉我"}
        self.assertEqual(client.suggest_memories("alice", "我心烦时更喜欢散步"), [])



if __name__ == "__main__":
    unittest.main(verbosity=2)

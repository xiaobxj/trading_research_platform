import queue
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from workbench import maintenance, store
from worker.codex import Session as CodexSession

CATALOG = [
    {
        "id": "a",
        "is_default": True,
        "default_effort": "low",
        "efforts": ["low", "high"],
    },
    {"id": "b", "is_default": False, "default_effort": "medium", "efforts": ["medium"]},
]


class MaintenanceChat(unittest.TestCase):
    def test_interactive_turn(self):
        progress = threading.Event()
        done = threading.Event()
        writes = []
        incoming = queue.Queue()
        context = {"turnId": "turn", "threadId": "thread"}
        questions = [
            {"id": "mode", "question": "选哪项？", "options": [{"label": "甲"}]},
            {"id": "text", "question": "补充说明？", "isSecret": True},
        ]

        class Session(CodexSession):
            def __init__(self, cwd, cancel, notify):
                self.cancelled = cancel
                self.messages = incoming
                self.number = 0

            def open(self, *args, **kwargs):
                return "thread"

            def send(self, obj):
                writes.append(obj)
                if obj.get("method") == "turn/start":
                    # Both JSON-RPC peers can use the same numeric request ID.
                    incoming.put(
                        {
                            "method": "item/tool/requestUserInput",
                            "id": obj["id"],
                            "params": {
                                **context,
                                "isBlocking": True,
                                "questions": questions,
                            },
                        }
                    )
                    incoming.put({"id": obj["id"], "result": {"turn": {"id": "turn"}}})
                    incoming.put(
                        {
                            "method": "item/tool/requestUserInput",
                            "id": 55,
                            "params": {
                                **context,
                                "isBlocking": False,
                                "questions": questions[:1],
                            },
                        }
                    )
                    incoming.put(
                        {
                            "method": "serverRequest/resolved",
                            "params": {**context, "requestId": 55},
                        }
                    )
                    incoming.put(
                        {"method": "other/request", "id": 99, "params": context}
                    )
                if obj.get("id") == 99:
                    progress.set()
                if "result" in obj:
                    incoming.put(
                        {
                            "method": "turn/completed",
                            "params": {
                                **context,
                                "turn": {"id": "turn", "status": "completed"},
                            },
                        }
                    )

            def close(self):
                pass

        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(store, "HOME", Path(d)),
            patch.object(maintenance, "Session", Session),
            patch.object(maintenance, "models", return_value=CATALOG),
        ):
            store.init()
            maintenance.init()
            chat = maintenance.create()
            key = chat["id"]
            turn = maintenance.run

            def run(*args):
                try:
                    turn(*args)
                finally:
                    done.set()

            with patch.object(maintenance, "run", run):
                maintenance.send(key, "讨论方案")
            try:
                self.assertTrue(progress.wait(2))
                (request,) = maintenance.detail(key)["pending_questions"]
                self.assertTrue(request["blocking"])
                token = request["id"]
                with self.assertRaises(ValueError):
                    maintenance.answer(key, token, {"mode": "乙", "text": "私密"})
                maintenance.answer(key, token, {"mode": "甲", "text": "私密"})
                with self.assertRaises(ValueError):
                    maintenance.answer(key, token, {})
                self.assertTrue(done.wait(2))
                self.assertIn(
                    {
                        "id": 1,
                        "result": {
                            "answers": {
                                "mode": {"answers": ["甲"]},
                                "text": {"answers": ["私密"]},
                            }
                        },
                    },
                    writes,
                )
                result = maintenance.detail(key)
                self.assertEqual(result["status"], "idle")
                self.assertEqual(result["pending_questions"], [])
                self.assertNotIn("私密", str(result["messages"]))
            finally:
                if not done.is_set():
                    maintenance.stop(key)
                    done.wait(2)

    def test_remove_chat_and_messages(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(store, "HOME", Path(d)),
            patch.object(maintenance, "models", return_value=CATALOG),
        ):
            store.init()
            maintenance.init()
            chat = maintenance.create(title="待移除")
            other = maintenance.create(title="保留")
            key = chat["id"]
            maintenance.record(chat, "message", "assistant", "第一条回复")
            maintenance.record(other, "message", "assistant", "另一段对话")
            with patch.dict(maintenance.ACTIVE, {key: threading.Event()}):
                with self.assertRaisesRegex(ValueError, "当前轮次"):
                    maintenance.remove(key)
            with patch.object(maintenance, "PUBLISHING", {key}):
                with self.assertRaisesRegex(ValueError, "正在保存"):
                    maintenance.remove(key)
            self.assertEqual(len(maintenance.detail(key)["messages"]), 1)
            maintenance.remove(key)
            maintenance.remove(key)
            maintenance.init()
            with self.assertRaises(KeyError):
                maintenance.detail(key)
            self.assertEqual(store.items(maintenance.KIND), [other])
            self.assertEqual(maintenance.detail(other["id"])["messages"][0]["text"], "另一段对话")
            with store.db() as db:
                self.assertEqual(db.execute("SELECT chat FROM chat_messages").fetchall(), [(other["id"],)])
            maintenance.remove(other["id"])
            self.assertEqual(store.items(maintenance.KIND), [])

    def test_selection_history_and_resume(self):
        opened = []
        turns = []

        class Session:
            def __init__(self, *args):
                pass

            def open(self, cwd, thread_id, *, model, maintenance):
                opened.append((cwd, thread_id, model, maintenance))
                return "native-thread"

            def turn(self, thread_id, prompt, *, model, effort, on_event, on_started, on_user_input):
                turns.append((model, effort))
                on_started()
                on_event("item/agentMessage/delta", {"itemId": "1", "delta": "开"})
                on_event(
                    "item/completed",
                    {"item": {"id": "1", "type": "agentMessage", "text": "开发就绪"}},
                )

            def close(self):
                pass

        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(store, "HOME", Path(d)),
            patch.object(maintenance, "models", return_value=CATALOG),
            patch.object(maintenance, "Session", Session),
            patch.object(threading.Thread, "start", lambda self: self.run()),
        ):
            store.init()
            maintenance.init()
            chat = maintenance.create(effort="high")
            with self.assertRaises(ValueError):
                maintenance.send(chat["id"], "修改工作台", model="b", effort="high")
            self.assertEqual(maintenance.detail(chat["id"])["messages"], [])
            maintenance.send(chat["id"], "读取项目")
            maintenance.send(chat["id"], "继续", model="b")
            result = maintenance.detail(chat["id"])
            self.assertEqual(turns, [("a", "high"), ("b", "medium")])
            self.assertEqual(
                opened,
                [
                    (store.ROOT, None, "a", True),
                    (store.ROOT, "native-thread", "b", True),
                ],
            )
            self.assertEqual(result["status"], "idle")
            self.assertEqual(
                [m["text"] for m in result["messages"]],
                ["读取项目", "开发就绪", "继续", "开发就绪"],
            )
            maintenance.save(store.get(maintenance.KIND, chat["id"]), status="running")
            maintenance.init()
            self.assertEqual(maintenance.detail(chat["id"])["status"], "interrupted")

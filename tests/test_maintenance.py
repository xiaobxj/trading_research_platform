import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from workbench import maintenance, store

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
    def test_selection_history_and_resume(self):
        opened = []
        turns = []

        class Session:
            def __init__(self, *args):
                pass

            def open(self, cwd, thread_id, *, model, maintenance):
                opened.append((cwd, thread_id, model, maintenance))
                return "native-thread"

            def turn(self, thread_id, prompt, *, model, effort, on_event, on_started):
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

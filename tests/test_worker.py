import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from workbench import store
from worker import manager
from skillhub import registry


class ReportContract(unittest.TestCase):
    def test_skill_snapshot_feedback_and_resume(self):
        responses = [
            {"rationale": "研究第一轮", "content": "第一份交付", "finish": False},
            {"rationale": "补充细节", "content": "第二份交付", "finish": True},
            {"conclusion": "完成"},
            {"rationale": "按后续意见修改", "content": "第三份交付", "finish": True},
            {"conclusion": "续接完成"},
        ]
        threads = []
        prompts = []

        class TestSession:
            def __init__(self, *args):
                pass

            def open(self, cwd, thread_id):
                threads.append(thread_id)
                return "test-thread"

            def turn(self, thread_id, prompt, schema):
                prompts.append(prompt)
                return responses.pop(0)

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with (
                patch.object(store, "HOME", root / "state"),
                patch.object(registry, "SKILLS", root / "skills"),
                patch.object(registry, "PROFILES", root / "profiles"),
                patch.object(manager, "Session", TestSession),
            ):
                store.init()
                registry.put_skill("quality", "初版规范")
                registry.put_worker("qa", ["quality"], workflow="report")
                # Control thread scheduling while exercising the real persistence/loop.
                with patch.object(threading.Thread, "start", lambda self: self.run()):
                    t = manager.submit(
                        "检查数据", "qa", max_rounds=2, inputs={"observations": 7}
                    )
                    registry.put_skill("quality", "新版规范")
                    manager.resume(t["id"], "请按原规范继续")
                details = manager.task_detail(t["id"])
                self.assertEqual(
                    ["第一份交付", "第二份交付", "第三份交付"],
                    [a["content"] for a in details["artifacts"]],
                )
                self.assertEqual(details["status"], "completed")
                self.assertEqual(details["rounds"], 3)
                self.assertEqual([None, "test-thread"], threads)
                self.assertIn("report-001.md", prompts[1])
                self.assertIn("初版规范", prompts[3])
                self.assertNotIn("新版规范", prompts[3])

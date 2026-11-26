import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from workbench import store
from worker import manager, workflows
from worker.executors import EXECUTORS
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
            name = "测试执行器"

            def __init__(self, *args):
                pass

            def open(self, cwd, thread_id):
                threads.append(thread_id)
                self.reference = (
                    cwd / "skills/quality/references/rules.md"
                ).read_bytes()
                return "test-thread"

            def turn(self, thread_id, prompt, schema):
                if self.reference != b"original rules":
                    raise AssertionError("任务必须使用提交时的资源")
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
                patch.object(workflows, "DEFINITIONS", root / "definitions"),
                patch.dict(EXECUTORS, {"test": TestSession}),
            ):
                store.init()
                registry.put_skill("quality", "初版规范")
                reference = registry.SKILLS / "quality/references/rules.md"
                store.atomic(reference, b"original rules")
                registry.put_skill("style", "按项目列出")
                self.assertEqual(workflows.definitions(), [])
                workflows.put_definition("audit", "质量审阅", "report", "核对覆盖天数")
                self.assertIn("audit", [w["id"] for w in workflows.definitions()])
                registry.put_worker(
                    "qa", ["quality", "style", "quality"], "audit", "test"
                )
                # Control thread scheduling while exercising the real persistence/loop.
                with patch.object(threading.Thread, "start", lambda self: self.run()):
                    t = manager.submit(
                        "检查数据", "qa", max_rounds=2, inputs={"observations": 7}
                    )
                    registry.put_skill("quality", "新版规范")
                    reference.write_bytes(b"changed rules")
                    workflows.put_definition("audit", "质量审阅", "report", "复核资料")
                    registry.put_worker("qa", ["style"], "audit")
                    manager.resume(t["id"], "请按原规范继续")
                details = manager.task_detail(t["id"])
                self.assertEqual(
                    ["第一份交付", "第二份交付", "第三份交付"],
                    [a["content"] for a in details["artifacts"]],
                )
                self.assertEqual(details["status"], "completed")
                self.assertEqual(details["rounds"], 3)
                first, second = details["executions"]
                self.assertNotEqual(first["id"], second["id"])
                self.assertEqual(
                    [
                        (e["kind"], e["instruction"], e["rounds"], e["result"])
                        for e in (first, second)
                    ],
                    [
                        ("submit", "检查数据", 2, "完成"),
                        ("continue", "请按原规范继续", 1, "续接完成"),
                    ],
                )
                for record in details["executions"]:
                    self.assertEqual("completed", record["status"])
                    self.assertGreaterEqual(record["finished_at"], record["created_at"])
                self.assertEqual([None, "test-thread"], threads)
                self.assertIn("report-001.md", prompts[1])
                self.assertIn("初版规范", prompts[3])
                self.assertIn("skills/quality/SKILL.md", prompts[3])
                self.assertNotIn("新版规范", prompts[3])
                self.assertEqual(["quality", "style"], details["profile"]["skills"])
                self.assertIn("按项目列出", prompts[3])
                self.assertIn("核对覆盖天数", prompts[3])
                self.assertNotIn("复核资料", prompts[3])
                self.assertEqual("test", details["profile"]["executor"])
                with self.assertRaisesRegex(ValueError, "执行器"):
                    registry.put_worker("qa", ["style"], "audit", "missing")

    def test_legacy_task_and_unsuccessful_executions(self):
        with tempfile.TemporaryDirectory() as d, patch.object(store, "HOME", Path(d)):
            store.init()
            key = "task-old"
            store.save(
                "tasks",
                dict(
                    id=key,
                    goal="原目标",
                    workflow="report",
                    rounds=4,
                    status="completed",
                    result="旧结论",
                    created_at=store.now(),
                    updated_at=store.now(),
                ),
            )
            old = manager.task_detail(key)["executions"][0]
            self.assertEqual(old["kind"], "legacy")
            with patch.object(threading.Thread, "start"):
                manager.resume(key, "取消这次")
                with self.assertRaises(ValueError):
                    manager.resume(key, "重复提交")
                manager.cancel(key)
                manager.execute(key, "取消这次", manager.ACTIVE[key])
                manager.resume(key, "中断这次")
                manager.ACTIVE.pop(key)  # Simulate a fresh service process.
                manager.interrupt_stale()
            with patch.object(
                threading.Thread, "start", side_effect=RuntimeError("启动失败")
            ):
                with self.assertRaisesRegex(RuntimeError, "启动失败"):
                    manager.resume(key, "最后一次")
            records = manager.task_detail(key)["executions"]
            self.assertEqual(records[0], old)
            self.assertEqual(
                [r["status"] for r in records[1:]],
                ["cancelled", "interrupted", "failed"],
            )
            self.assertTrue(
                all(r["rounds"] == 0 and r["finished_at"] for r in records[1:])
            )
            self.assertNotIn(key, manager.ACTIVE)

    def test_retired_workflow_keeps_history(self):
        with tempfile.TemporaryDirectory() as d, patch.object(store, "HOME", Path(d)):
            store.init()
            task = dict(
                id="task-old",
                workflow="old_flow",
                goal="旧任务",
                rounds=2,
                workflow_definition={"handler": "strategy_research"},
                status="completed",
                result="旧结果",
                created_at=store.now(),
            )
            store.save("tasks", task)
            self.assertFalse(manager.task_detail(task["id"])["can_resume"])
            with self.assertRaisesRegex(ValueError, "协议已移除"):
                manager.resume(task["id"], "再试一次")
            self.assertEqual(store.get("tasks", task["id"]), task)

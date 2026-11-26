import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from skillhub import registry
from strategy import library
from workbench import maintenance, store
from worker.codex import Session


class SkillPackages(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(registry, "SKILLS", root / "library"))
        self.enterContext(patch.object(library, "DIR", root / "strategies"))
        self.enterContext(patch.object(store, "HOME", root / "state"))
        store.init()
        maintenance.init()

    def test_directory_versions_and_portable_task_snapshot(self):
        saved = registry.put_skill("review", "入口")
        self.assertEqual(saved["version"], store.fingerprint("入口".encode()))
        folder = registry.SKILLS / "review"
        asset = folder / "assets" / "nested" / "图.bin"
        store.atomic(asset, b"\xff\x01\x00")
        script = folder / "scripts" / "run.sh"
        store.atomic(script, b"#!/bin/sh\nexit 0\n")
        before = registry.skills()[0]["version"]
        script.chmod(0o755)
        after = registry.skills()[0]["version"]
        self.assertNotEqual(after, before)
        self.assertEqual(registry.put_skill("review", "入口")["version"], after)
        self.assertEqual(registry.resource("review", "assets/nested/图.bin"), asset)
        with self.assertRaises(KeyError):
            registry.resource("review", "../SKILL.md")

        dest = store.HOME / "tasks" / "task-1" / "skills"
        skills = registry.snapshot(["review"], dest)
        self.assertEqual(skills, registry.skills())
        self.assertEqual((dest / "review/scripts/run.sh").stat().st_mode & 0o111, 0o111)
        asset.write_bytes(b"changed")
        changed = registry.skills()[0]["version"]
        self.assertNotEqual(after, changed)
        asset.rename(asset.with_suffix(".dat"))
        self.assertNotEqual(changed, registry.skills()[0]["version"])

        self.assertEqual(
            (dest / "review/assets/nested/图.bin").read_bytes(), b"\xff\x01\x00"
        )

    def test_invalid_package_is_not_partially_saved(self):
        registry.put_skill("review", "原版")
        (registry.SKILLS / "review" / "link").symlink_to(store.HOME)
        before = registry.SKILLS / "review/SKILL.md"
        with self.assertRaisesRegex(ValueError, "符号链接"):
            registry.put_skill("review", "新版")
        self.assertEqual(before.read_text(), "原版")
        dest = store.HOME / "snapshot"
        with self.assertRaisesRegex(ValueError, "符号链接"):
            registry.snapshot(["review"], dest)
        self.assertFalse(dest.exists())

    def test_creator_conversation_and_publish(self):
        self.check_creator_conversation("skill-creator")

    def test_strategy_create_snapshot_and_publish(self):
        self.check_creator_conversation("strategy-create")

    def test_strategy_creation_repair_and_restart(self):
        registry.put_skill("strategy-create", "策略规则")
        with (
            patch.object(maintenance, "selection", return_value=("m", "low")),
            patch.object(maintenance, "Session") as session_type,
            patch.object(threading.Thread, "start", lambda self: self.run()),
        ):
            session = session_type.return_value
            session.open.side_effect = lambda cwd, *a, **kw: setattr(session, "cwd", cwd) or "thread"
            session.skill_list.side_effect = lambda cwd: {"skills": [{
                "name":"strategy-create", "enabled":True, "path":str(cwd / ".creator/strategy-create/SKILL.md")
            }]}
            code = "def target(bars, position, params):\n    return position\n"
            valid = library.source(library.definition(code, "目标等于当前仓位", []))
            draft = iter([code, valid])
            session.turn.side_effect = lambda *a, **kw: store.atomic(session.cwd / "strategy.py", next(draft).encode())
            chat = maintenance.start_strategy("hold", "保持当前仓位")
            detail = maintenance.detail(chat["id"])
            self.assertIn("PARAMETERS", detail["publish_error"])
            self.assertTrue(detail["can_publish"])
            self.assertEqual(library.strategies(), [])
            self.assertFalse((session.cwd / "import.txt").exists())
            maintenance.send(chat["id"], "补齐规则和参数")
            spec = library.get("hold")
            detail = store.get(maintenance.KIND, chat["id"])
            self.assertEqual(detail["published_version"], spec["version"])
            maintenance.save(detail, status="publishing", published_version=None)
            maintenance.init()
            self.assertEqual(maintenance.detail(chat["id"])["published_version"], spec["version"])
            library.put("hold", code, description="之后保存的版本", parameters=[])
            with self.assertRaisesRegex(ValueError, "已存在"):
                library.publish_draft("hold", session.cwd / "strategy.py")
            self.assertEqual(library.get("hold")["description"], "之后保存的版本")
            self.assertFalse((registry.SKILLS / "hold").exists())
            with self.assertRaisesRegex(ValueError, "策略页"):
                maintenance.start_skill("wrong", "创建策略", creator="strategy-create")

    def test_strategy_creator_must_load_the_selected_package(self):
        with patch.object(maintenance, "selection", return_value=("m", "low")):
            with self.assertRaises(ValueError):
                maintenance.start_strategy("example", "创建策略")
            self.assertEqual(store.items(maintenance.KIND), [])
            registry.put_skill("strategy-create", "策略规则")
            with (
                patch.object(maintenance, "Session") as session_type,
                patch.object(threading.Thread, "start", lambda self: self.run()),
            ):
                session = session_type.return_value
                session.skill_list.return_value = {
                    "skills": [
                        {
                            "name": "strategy-create",
                            "enabled": True,
                            "path": "/other/SKILL.md",
                        },
                        {"name": "skill-creator", "enabled": True, "scope": "system"},
                    ]
                }
                chat = maintenance.start_strategy("example", "创建策略")
                session.turn.assert_not_called()
                self.assertEqual(maintenance.detail(chat["id"])["status"], "failed")
                self.assertFalse((registry.SKILLS / "example").exists())
                self.assertEqual(library.strategies(), [])

    def check_creator_conversation(self, name):
        inputs = []
        starts = []
        creator = {
            "name": "skill-creator",
            "enabled": True,
            "scope": "system",
            "path": "/codex/skills/.system/skill-creator/SKILL.md",
        }
        local = name == "strategy-create"
        if local:
            registry.put_skill(
                name, "---\nname: strategy-create\ndescription: 策略规则\n---\n"
            )
            store.atomic(registry.SKILLS / name / "references/rules.md", b"v1")

        class LocalSession(Session):
            def __init__(self, cwd, *args):
                self.cwd = cwd
                self.cancelled = threading.Event()
                self.root = None

            def send(self, msg):
                pass

            def call(self, method, params, pending=None):
                if method == "skills/extraRoots/set":
                    self.root = Path(params["extraRoots"][0])
                if method == "skills/list":
                    entries = [creator]
                    if self.root is not None:
                        entries.extend(
                            {
                                "name": p.parent.name,
                                "path": str(p),
                                "enabled": True,
                                "scope": "repo",
                            }
                            for p in self.root.glob("*/SKILL.md")
                        )
                    return {"data": [{"skills": entries, "errors": []}]}
                if method.startswith("thread/"):
                    starts.append((method, self.cwd, params))
                    return {"thread": {"id": "thread-1"}}
                if method == "turn/start":
                    inputs.append(params["input"])
                    if len(inputs) == 1 and not local:
                        store.atomic(
                            self.cwd / ".draft/review/SKILL.md",
                            b"---\nname: review\ndescription: Work in progress.\n---\n",
                        )
                    if len(inputs) == 2 and local:
                        store.atomic(self.cwd / "strategy.py", (self.cwd / "import.txt").read_bytes())
                    elif len(inputs) == 2:
                        folder = self.cwd / "review"
                        store.atomic(
                            folder / "SKILL.md",
                            b"---\nname: review\ndescription: Test.\n---\n",
                        )
                        store.atomic(folder / "references/rules.md", b"rules")
                        store.atomic(folder / "agents/openai.yaml", b"interface: {}")
                    pending.append(
                        {
                            "method": "turn/completed",
                            "params": {"turn": {"id": "turn-1", "status": "completed"}},
                        }
                    )
                    return {"turn": {"id": "turn-1"}}
                return {}

            def close(self):
                pass

        models = [
            {"id": "m", "efforts": ["low"], "default_effort": "low", "is_default": True}
        ]
        with (
            patch.object(maintenance, "Session", LocalSession),
            patch.object(maintenance, "models", return_value=models),
            patch.object(threading.Thread, "start", lambda self: self.run()),
        ):
            if local:
                code = 'def target(bars, position, params):\n    return params["size"]\n'
                parameters = [{"name":"size","type":"integer","default":2,"description":"目标手数"}]
                spec = library.definition(code, "目标仓位等于 size 手", parameters)
                chat = maintenance.start_strategy("review", source=library.source(spec))
            else:
                chat = maintenance.start_skill("review", "为质量审阅创建技能")
            key = chat["id"]
            self.assertFalse((registry.SKILLS / "review").exists())
            self.assertFalse((library.DIR / "review.py").exists())
            self.assertFalse(maintenance.detail(key)["can_publish"])
            with self.assertRaisesRegex(ValueError, "草稿"):
                maintenance.publish_skill(key)
            if local:
                entry = maintenance.chat_cwd(chat) / ".creator" / name / "SKILL.md"
                self.assertEqual(
                    chat["creator_version"],
                    registry.package(registry.SKILLS / name)["version"],
                )
                store.atomic(registry.SKILLS / name / "references/rules.md", b"v2")
                self.assertEqual(
                    (entry.parent / "references/rules.md").read_bytes(), b"v1"
                )
            maintenance.send(key, "加入团队规则")
            self.assertEqual([s[0] for s in starts], ["thread/start", "thread/resume"])
            self.assertEqual(starts[0][1], store.HOME / ("strategy-drafts" if local else "skill-drafts") / key)
            self.assertEqual(starts[0][2]["sandbox"], "workspace-write")
            for turn in inputs:
                self.assertIn(
                    {
                        "type": "skill",
                        "path": str(entry) if local else creator["path"],
                        "name": name,
                    },
                    turn,
                )
            for _, _, params in starts:
                self.assertIn("$" + name, params["developerInstructions"])

            published = store.get(maintenance.KIND, key)
            if local:
                self.assertEqual(library.strategies(), [{"id":"review", **spec}])
                signal = library.compile_signal(library.get("review")["code"])
                self.assertEqual(signal([], 0, library.resolve_params(parameters, {})), 2)
                self.assertEqual(published["published_version"], spec["version"])
                self.assertEqual(maintenance.publish(key), published)
                self.assertFalse((registry.SKILLS / "review").exists())
                with self.assertRaisesRegex(ValueError, "已存在"):
                    maintenance.start_strategy("review", "创建同名策略")
                return
            skill = registry.package(registry.SKILLS / "review")
            self.assertEqual(published["published_version"], skill["version"])
            self.assertEqual(maintenance.publish_skill(key), published)
            self.assertEqual(
                [f["path"] for f in skill["files"]],
                ["SKILL.md", "agents/openai.yaml", "references/rules.md"],
            )
            with self.assertRaisesRegex(ValueError, "已存在"):
                maintenance.start_skill("review", "再次创建")

    def test_auto_publish_after_success_and_recoverable_validation_error(self):
        with (
            patch.object(maintenance, "selection", return_value=("m", "low")),
            patch.object(maintenance, "Session") as session_type,
            patch.object(threading.Thread, "start", lambda self: self.run()),
            patch.object(
                maintenance,
                "validate_created_skill",
                side_effect=[ValueError("技能名称不符"), None],
            ) as validate,
        ):
            chat = maintenance.create(skill_id="review")
            key = chat["id"]
            entry = maintenance.chat_cwd(chat) / "review/SKILL.md"
            store.atomic(entry, b"draft")
            session = session_type.return_value
            session.open.return_value = "thread"
            session.skill_list.return_value = {
                "skills": [
                    {"name": "skill-creator", "enabled": True, "scope": "system"}
                ]
            }
            session.turn.side_effect = lambda *a, **kw: maintenance.stop(key)
            maintenance.send(key, "创建")
            self.assertEqual(maintenance.detail(key)["status"], "interrupted")
            session.turn.side_effect = RuntimeError("本轮失败")
            maintenance.send(key, "继续")
            self.assertEqual(maintenance.detail(key)["status"], "failed")
            validate.assert_not_called()
            self.assertEqual(registry.skills(), [])

            session.turn.side_effect = None
            maintenance.send(key, "完成草稿")
            detail = maintenance.detail(key)
            self.assertTrue(detail["can_publish"])
            self.assertEqual(detail["publish_error"], "技能名称不符")
            self.assertEqual(detail["messages"][-1]["role"], "error")
            self.assertEqual(registry.skills(), [])
            store.atomic(entry, b"corrected")
            maintenance.send(key, "修正名称")
            (skill,) = registry.skills()
            self.assertEqual(skill["content"], "corrected")
            self.assertEqual(
                maintenance.detail(key)["published_version"], skill["version"]
            )

    def test_resume_publication_after_package_was_installed(self):
        with (
            patch.object(maintenance, "selection", return_value=("m", "low")),
            patch.object(maintenance, "validate_created_skill"),
        ):
            chat = maintenance.create(skill_id="review")
            folder = maintenance.chat_cwd(chat) / "review"
            store.atomic(folder / "SKILL.md", b"original")
            skill = registry.publish(folder, maintenance.validate_created_skill)
            maintenance.save(chat, status="publishing")
            maintenance.init()
            detail = maintenance.detail(chat["id"])
            self.assertEqual(detail["status"], "idle")
            self.assertEqual(detail["published_version"], skill["version"])
            self.assertEqual(registry.skills(), [skill])

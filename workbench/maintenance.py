"""Persistent conversations for Codex to develop this checkout."""

import os
import re
import shutil
import threading
import time
from concurrent.futures import Future, InvalidStateError
from contextlib import closing
from pathlib import Path

from skillhub import registry
from strategy import library
from workbench import store
from worker.codex import Cancelled, Session

KIND = "maintenance_chats"
LOCK = threading.RLock()
ACTIVE = {}
QUESTIONS = {}
PUBLISHING = set()
MODEL_LOCK = threading.Lock()
model_cache = []
models_expire = 0.0
STRATEGY_CREATOR = "strategy-create"


def init():
    with store.db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS chat_messages(
            seq INTEGER PRIMARY KEY, chat TEXT NOT NULL, item TEXT NOT NULL,
            role TEXT NOT NULL, text TEXT NOT NULL, time TEXT NOT NULL,
            model TEXT NOT NULL, effort TEXT NOT NULL, UNIQUE(chat,item))""")
    for chat in store.items(KIND):
        if chat["status"] == "publishing":
            # The package may already have been renamed into place before a restart.
            PUBLISHING.add(chat["id"])
            _finish_publish(chat)
        elif chat["status"] in ("running", "cancelling"):
            record(
                chat, store.uid("restart"), "activity", "服务已重新启动，可以继续对话。"
            )
            save(chat, status="interrupted")


def models():
    global model_cache, models_expire
    with MODEL_LOCK:
        if model_cache and time.monotonic() < models_expire:
            return model_cache
        rows = []
        with closing(Session(store.ROOT, threading.Event(), lambda _: None)) as s:
            s.deadline = time.monotonic() + 30
            s.initialize()
            cursor = None
            while True:
                result = s.call("model/list", {"limit": 100, "cursor": cursor})
                for m in result["data"]:
                    if m.get("hidden"):
                        continue
                    levels = [
                        v["reasoningEffort"] for v in m["supportedReasoningEfforts"]
                    ]
                    if levels:
                        rows.append(
                            dict(
                                id=m["model"],
                                label=m["displayName"],
                                efforts=levels,
                                default_effort=m["defaultReasoningEffort"],
                                is_default=m["isDefault"],
                            )
                        )
                cursor = result.get("nextCursor")
                if not cursor:
                    break
        if not rows:
            raise ValueError("当前 Codex 未返回支持推理强度选择的模型")
        model_cache = rows
        models_expire = time.monotonic() + 60
        return rows


def selection(model, effort):
    catalog = models()
    if model is None:
        match = next((m for m in catalog if m["is_default"]), catalog[0])
    else:
        match = next((m for m in catalog if m["id"] == model), None)
    if not match:
        raise ValueError("当前 Codex 不支持所选模型")
    effort = match["default_effort"] if effort is None else effort
    if effort not in match["efforts"]:
        raise ValueError("所选模型不支持该推理强度")
    return match["id"], effort


def save(chat, **changes):
    return store.save(KIND, {**chat, **changes, "updated_at": store.now()})


def create(model=None, effort=None, title="工作台开发", *, skill_id=None):
    context = {}
    if skill_id is not None:
        if (
            not isinstance(skill_id, str)
            or len(skill_id) > 63
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill_id)
        ):
            raise ValueError("Skill ID 使用 1–63 位小写字母、数字和单连字符")
        if os.path.lexists(registry.SKILLS / skill_id):
            raise ValueError(f"Skill ID 已存在：{skill_id}")
        context["skill_id"] = skill_id
    return save(_new_chat(title, model, effort, **context))


def _new_chat(title, model=None, effort=None, **context):
    model, effort = selection(model, effort)
    if not isinstance(title, str) or not 0 < len(title.strip()) <= 120:
        raise ValueError("对话标题应为 1–120 字")
    return dict(
        id=store.uid("chat"),
        title=title.strip(),
        model=model,
        effort=effort,
        thread_id=None,
        created_at=store.now(),
        status="idle",
        **context,
    )


def start_strategy(key, brief="", source=None):
    key = store.slug(key)
    if os.path.lexists(library.DIR / f"{key}.py"):
        raise ValueError(f"策略 ID 已存在：{key}")
    if not isinstance(brief, str) or len(brief) > 64000:
        raise ValueError("策略说明最多 64000 字")
    if source is not None and (
        not isinstance(source, str) or not source.strip() or len(source) > 64000
    ):
        raise ValueError("导入文件须为非空文本，最多 64000 字")
    if not brief.strip() and source is None:
        raise ValueError("请填写策略规则，或选择要导入的策略文件")
    operation = "导入" if source is not None else "创建"
    chat = _new_chat(f"{operation}策略 · {key}", strategy_id=key, creator=STRATEGY_CREATOR)
    folder = chat_cwd(chat)
    folder.mkdir(parents=True)
    try:
        (package,) = registry.snapshot([STRATEGY_CREATOR], folder / ".creator")
        if source is not None:
            store.atomic(folder / "import.txt", source.encode())
        save(chat, creator_version=package["version"])
    except Exception:
        shutil.rmtree(folder)
        raise
    return send(chat["id"], brief.strip() or "请导入 import.txt 中的策略。")


def chat_cwd(chat):
    if chat.get("strategy_id"):
        return store.HOME / "strategy-drafts" / chat["id"]
    if chat.get("skill_id"):
        return store.HOME / "skill-drafts" / chat["id"]
    return store.ROOT


def _draft_ready(chat):
    if chat.get("strategy_id"):
        return (chat_cwd(chat) / "strategy.py").is_file()
    skill_id = chat.get("skill_id")
    return bool(skill_id) and (chat_cwd(chat) / skill_id / "SKILL.md").is_file()


def start_skill(skill_id, brief, creator="skill-creator"):
    if creator != "skill-creator":
        raise ValueError("请在策略页使用 strategy-create 创建策略")
    if skill_id is None:
        raise ValueError("请填写 Skill ID")
    if not isinstance(brief, str) or not 0 < len(brief.strip()) <= 64000:
        raise ValueError("请填写技能用途（最多 64000 字）")
    chat = create(title=f"创建 Skill · {skill_id}", skill_id=skill_id)
    return send(chat["id"], brief)


def validate_created_skill(folder):
    with closing(Session(folder.parent, threading.Event(), lambda _: None)) as session:
        session.deadline = time.monotonic() + 30
        session.initialize()
        catalog = session.skill_list(folder.parent, extra_root=folder.parent)
    entry = (folder / "SKILL.md").resolve()
    for skill in catalog["skills"]:
        if Path(skill["path"]).resolve() == entry:
            if skill["name"] != folder.name:
                raise ValueError("SKILL.md 的 name 须与 Skill ID 相同")
            return
    problem = next(
        (e["message"] for e in catalog["errors"] if Path(e["path"]).resolve() == entry),
        "请检查 SKILL.md 的 name 和 description",
    )
    raise ValueError(f"Codex 未能加载技能包：{problem}")


def _begin_publish(chat):
    # Called under LOCK, before a new turn can take ownership of the draft.
    chat = save(chat, status="publishing", publish_error=None)
    PUBLISHING.add(chat["id"])
    return chat


def _finish_publish(chat):
    key = chat["id"]
    destination = "策略库" if chat.get("strategy_id") else "Skill Hub"
    try:
        if chat.get("strategy_id"):
            artifact = library.publish_draft(chat["strategy_id"], chat_cwd(chat) / "strategy.py")
        else:
            source = chat_cwd(chat) / chat["skill_id"]
            artifact = registry.publish(source, validate_created_skill)
    except Exception as exc:
        error = str(exc) or type(exc).__name__
        changes = {"publish_error": error}
        role, note = "error", f"保存到{destination}失败：{error}"
    else:
        changes = {"published_version": artifact["version"], "publish_error": None}
        role, note = "activity", f"已保存到 {destination}：{artifact['id']}"
    with LOCK:
        try:
            record(chat, store.uid("event"), role, note)
            return save(chat, status="idle", **changes)
        finally:
            PUBLISHING.discard(key)


def publish(key):
    with LOCK:
        chat = store.get(KIND, key)
        if not (chat.get("skill_id") or chat.get("strategy_id")):
            raise ValueError("请选择创作会话")
        if chat.get("published_version"):
            return chat
        if key in PUBLISHING:
            raise ValueError("草稿正在保存")
        if key in ACTIVE or chat["status"] != "idle":
            raise ValueError("请先完成当前创作轮次")
        if not _draft_ready(chat):
            raise ValueError("草稿尚未完成，请继续创作对话")
        chat = _begin_publish(chat)
    result = _finish_publish(chat)
    if result.get("publish_error"):
        raise ValueError(result["publish_error"])
    return result


publish_skill = publish


def record(chat, item, role, text):
    with store.db() as db:
        db.execute(
            """INSERT INTO chat_messages(chat,item,role,text,time,model,effort)
                      VALUES (?,?,?,?,?,?,?) ON CONFLICT(chat,item) DO UPDATE SET text=excluded.text""",
            (chat["id"], item, role, text, store.now(), chat["model"], chat["effort"]),
        )


def detail(key):
    with LOCK:
        chat = store.get(KIND, key)
        chat["cwd"] = str(chat_cwd(chat))
        chat["pending_questions"] = [
            request for request, future in QUESTIONS.get(key, {}).values()
            if not future.done() and chat["status"] == "running"
        ]
        if chat.get("skill_id") or chat.get("strategy_id"):
            chat["can_publish"] = (
                chat["status"] == "idle"
                and not chat.get("published_version")
                and _draft_ready(chat)
            )
        with store.db() as db:
            cursor = db.execute(
                "SELECT role,text,time,model,effort FROM chat_messages WHERE chat=? ORDER BY seq",
                (key,),
            )
            fields = [col[0] for col in cursor.description]
            chat["messages"] = [dict(zip(fields, row)) for row in cursor]
        return chat


def ask(chat, params):
    questions = params.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError("问题列表为空")
    ids = set()
    for q in questions:
        if (
            not isinstance(q, dict)
            or not isinstance(q.get("id"), str)
            or not q["id"]
            or q["id"] in ids
        ):
            raise ValueError("问题缺少唯一 ID")
        ids.add(q["id"])
        if not isinstance(q.get("question"), str) or not q["question"]:
            raise ValueError("问题缺少正文")
        options = q.get("options")
        if options is not None and (
            not isinstance(options, list)
            or any(
                not isinstance(o, dict) or not isinstance(o.get("label"), str)
                for o in options
            )
        ):
            raise ValueError("问题选项无效")
    with LOCK:
        key = chat["id"]
        if key not in ACTIVE or ACTIVE[key].is_set():
            raise Cancelled()
        token = store.uid("question")
        request = dict(
            id=token, questions=questions, blocking=params.get("isBlocking", True)
        )
        future = Future()
        record(chat, token, "assistant", "\n\n".join(q["question"] for q in questions))
        QUESTIONS.setdefault(key, {})[token] = (request, future)
        return future


def answer(key, token, answers):
    with LOCK:
        pending = QUESTIONS.get(key, {}).get(token) if isinstance(token, str) else None
        if (
            not pending
            or pending[1].done()
            or key not in ACTIVE
            or ACTIVE[key].is_set()
        ):
            raise ValueError("这个提问已结束，请查看当前会话")
        request, future = pending
        questions = request["questions"]
        if not isinstance(answers, dict) or set(answers) != {
            q["id"] for q in questions
        }:
            raise ValueError("请回答每个问题")
        reply = {}
        transcript = []
        for q in questions:
            value = answers[q["id"]]
            if not isinstance(value, str) or not value.strip():
                raise ValueError("回答不能为空")
            if (
                q.get("options")
                and not q.get("isOther")
                and value not in [o["label"] for o in q["options"]]
            ):
                raise ValueError("请选择提供的选项")
            reply[q["id"]] = {"answers": [value]}
            transcript.append(
                f"{q['question']}\n{'（已隐藏）' if q.get('isSecret') else value}"
            )
        try:
            future.set_result({"answers": reply})
        except InvalidStateError:
            raise ValueError("这个提问已结束，请查看当前会话") from None
        record(store.get(KIND, key), token + "/answer", "user", "\n\n".join(transcript))
        del QUESTIONS[key][token]
        return {"id": token}


def send(key, message, model=None, effort=None):
    if not isinstance(message, str) or not 0 < len(message.strip()) <= 64000:
        raise ValueError("消息应为 1–64000 字")
    with LOCK:
        chat = store.get(KIND, key)
        if key in ACTIVE:
            raise ValueError("请等待当前轮次结束或点击停止")
        if key in PUBLISHING:
            raise ValueError("草稿正在保存")
        if chat.get("published_version"):
            raise ValueError("本会话的产物已入库")
        if model is None:
            model = chat["model"]
        if effort is None and model == chat["model"]:
            effort = chat["effort"]
        model, effort = selection(model, effort)
        cancel = threading.Event()
        turn_key = store.uid("turn")
        chat.pop("publish_error", None)
        chat = save(chat, status="running", model=model, effort=effort)
        record(chat, turn_key, "user", message)
        ACTIVE[key] = cancel
        threading.Thread(
            target=run, args=(chat, turn_key, message, cancel), daemon=True
        ).start()
        return chat


def stop(key):
    with LOCK:
        chat = store.get(KIND, key)
        if key not in ACTIVE:
            raise ValueError("当前没有运行中的轮次")
        ACTIVE[key].set()
        return save(chat, status="cancelling")


def remove(key):
    with LOCK:
        if key in ACTIVE:
            raise ValueError("请先中断执行或等待当前轮次结束，再移除会话")
        if key in PUBLISHING:
            raise ValueError("草稿正在保存，请稍后再移除会话")
        with store.db() as db:
            db.execute("DELETE FROM objects WHERE kind=? AND id=?", (KIND, key))
            db.execute("DELETE FROM chat_messages WHERE chat=?", (key,))
    return {"id": key}


def run(chat, turn_key, message, cancel):
    key = chat["id"]
    drafts = {}
    last_write = {}

    def event(method, p):
        item = p.get("item", {})
        item_id = item.get("id") or p.get("itemId")
        if not item_id:
            return
        token = turn_key + "/" + item_id
        if method == "item/agentMessage/delta":
            drafts[token] = drafts.get(token, "") + p.get("delta", "")
            if time.monotonic() - last_write.get(token, 0) > 0.4:
                record(chat, token, "assistant", drafts[token])
                last_write[token] = time.monotonic()
        elif method in ("item/started", "item/completed"):
            done = method == "item/completed"
            if item["type"] == "agentMessage" and done:
                text = item.get("text") or drafts.get(token)
                drafts.pop(token, None)
                if text:
                    record(chat, token, "assistant", text)
            elif item["type"] == "commandExecution":
                exit_code = item.get("exitCode")
                label = (
                    f"命令已结束（{exit_code}）"
                    if done and exit_code is not None
                    else ("命令已结束" if done else "执行命令")
                )
                record(chat, token, "activity", f"{label}\n{item.get('command', '')}")
            elif item["type"] == "fileChange":
                paths = "\n".join(
                    c["path"] for c in item.get("changes", []) if "path" in c
                )
                record(
                    chat,
                    token,
                    "activity",
                    f"文件变更 · {item.get('status', '')}\n{paths}",
                )

    status = "idle"
    note = ""
    try:
        cwd = chat_cwd(chat)
        cwd.mkdir(parents=True, exist_ok=True)
        with closing(
            Session(
                cwd,
                cancel,
                lambda text: record(chat, store.uid("event"), "activity", text),
            )
        ) as session:
            skill_id = chat.get("skill_id")
            strategy_id = chat.get("strategy_id")
            creator = STRATEGY_CREATOR if strategy_id else "skill-creator"
            mode = {"skill_id": skill_id} if skill_id else {"maintenance": True}
            if strategy_id:
                mode = {"strategy_id": strategy_id}
            thread_id = session.open(
                cwd, chat["thread_id"], model=chat["model"], **mode
            )
            turn_options = {}
            if strategy_id or skill_id:
                catalog = session.skill_list(cwd)
                creators = [
                    s
                    for s in catalog["skills"]
                    if s["name"] == creator and s["enabled"]
                ]
                if strategy_id:
                    entry = (cwd / ".creator" / creator / "SKILL.md").resolve()
                    creators = [
                        s for s in creators if Path(s["path"]).resolve() == entry
                    ]
                if not creators:
                    raise ValueError(f"本机 Codex 未能加载已启用的 {creator}")
                turn_options["skill"] = next(
                    (s for s in creators if s.get("scope") == "system"), creators[0]
                )

            def started():
                with LOCK:
                    save(store.get(KIND, key), thread_id=thread_id)

            session.turn(
                thread_id,
                message,
                model=chat["model"],
                effort=chat["effort"],
                on_event=event,
                on_started=started,
                on_user_input=lambda params: ask(chat, params),
                **turn_options,
            )
    except Cancelled:
        status, note = "interrupted", "本轮已停止。"
    except Exception as exc:
        status, note = "failed", str(exc) or type(exc).__name__
    finally:
        with LOCK:
            for _, future in QUESTIONS.pop(key, {}).values():
                future.cancel()
            if cancel.is_set():
                status, note = "interrupted", "本轮已停止。"
            for token, text in drafts.items():
                if text:
                    record(chat, token, "assistant", text)
            if note:
                record(chat, store.uid("event"), "activity", note)
            chat = store.get(KIND, key)
            if status == "idle" and _draft_ready(chat):
                chat = _begin_publish(chat)
            else:
                chat = save(chat, status=status)
            ACTIVE.pop(key, None)
    if chat["status"] == "publishing":
        _finish_publish(chat)

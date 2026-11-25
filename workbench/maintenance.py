"""Persistent conversations for Codex to develop this checkout."""

import threading
import time
from contextlib import closing

from workbench import store
from worker.codex import Cancelled, Session

KIND = "maintenance_chats"
LOCK = threading.RLock()
ACTIVE = {}
MODEL_LOCK = threading.Lock()
model_cache = []
models_expire = 0.0


def init():
    with store.db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS chat_messages(
            seq INTEGER PRIMARY KEY, chat TEXT NOT NULL, item TEXT NOT NULL,
            role TEXT NOT NULL, text TEXT NOT NULL, time TEXT NOT NULL,
            model TEXT NOT NULL, effort TEXT NOT NULL, UNIQUE(chat,item))""")
    for chat in store.items(KIND):
        if chat["status"] in ("running", "cancelling"):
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


def create(model=None, effort=None, title="工作台开发"):
    model, effort = selection(model, effort)
    if not isinstance(title, str) or not 0 < len(title.strip()) <= 120:
        raise ValueError("对话标题应为 1–120 字")
    return save(
        dict(
            id=store.uid("chat"),
            title=title.strip(),
            model=model,
            effort=effort,
            thread_id=None,
            created_at=store.now(),
            status="idle",
        )
    )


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
        with store.db() as db:
            cursor = db.execute(
                "SELECT role,text,time,model,effort FROM chat_messages WHERE chat=? ORDER BY seq",
                (key,),
            )
            fields = [col[0] for col in cursor.description]
            chat["messages"] = [dict(zip(fields, row)) for row in cursor]
        return chat


def send(key, message, model=None, effort=None):
    if not isinstance(message, str) or not 0 < len(message.strip()) <= 64000:
        raise ValueError("消息应为 1–64000 字")
    with LOCK:
        chat = store.get(KIND, key)
        if key in ACTIVE:
            raise ValueError("请等待当前轮次结束或点击停止")
        if model is None:
            model = chat["model"]
        if effort is None and model == chat["model"]:
            effort = chat["effort"]
        model, effort = selection(model, effort)
        cancel = threading.Event()
        turn_key = store.uid("turn")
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
        with closing(
            Session(
                store.ROOT,
                cancel,
                lambda text: record(chat, store.uid("event"), "activity", text),
            )
        ) as session:
            thread_id = session.open(
                store.ROOT, chat["thread_id"], model=chat["model"], maintenance=True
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
            )
    except Cancelled:
        status, note = "interrupted", "本轮已停止。"
    except Exception as exc:
        status, note = "failed", str(exc) or type(exc).__name__
    finally:
        with LOCK:
            if cancel.is_set():
                status, note = "interrupted", "本轮已停止。"
            for token, text in drafts.items():
                if text:
                    record(chat, token, "assistant", text)
            if note:
                record(chat, store.uid("event"), "activity", note)
            save(store.get(KIND, key), status=status)
            ACTIVE.pop(key, None)

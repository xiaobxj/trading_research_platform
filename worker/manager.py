import json
import shutil
import threading
import subprocess
from worker.workflows import WORKFLOWS, SUMMARY, get_definition
from skillhub import registry
from workbench import store
from .codex import Cancelled
from .executors import executor_for

LOCK = threading.RLock()
ACTIVE = {}


def update(key, **fields):
    with LOCK:
        task = store.get("tasks", key)
        task.update(fields, updated_at=store.now())
        if task.get("executions"):
            execution = task["executions"][-1]
            execution.update(
                status=task["status"],
                rounds=task["rounds"] - execution["round_offset"],
                result=task["result"],
            )
            if task["status"] not in ("queued", "running", "cancelling"):
                execution["finished_at"] = task["updated_at"]
        return store.save("tasks", task)


def execution_history(task):
    if "executions" in task:
        return task["executions"]
    return [
        dict(
            id=task["id"],
            kind="legacy",
            instruction=task["goal"],
            created_at=task["created_at"],
            finished_at=task.get("updated_at")
            if task["status"] not in ("queued", "running", "cancelling")
            else None,
            status=task["status"],
            rounds=task["rounds"],
            result=task.get("result", ""),
        )
    ]


def task_handler(task):
    definition = task.get("workflow_definition") or {}
    return definition.get("handler", task.get("workflow"))


def task_detail(key):
    task = store.get("tasks", key)
    task["executions"] = execution_history(task)
    task["events"] = store.events(key)
    task["can_resume"] = task_handler(task) in WORKFLOWS
    folder = store.HOME / "tasks" / task["id"]
    task["artifacts"] = [
        {"round": int(p.stem.split("-")[-1]), "content": p.read_text()}
        for p in sorted(folder.glob("report-*.md"))
    ]
    return task


def interrupt_stale():
    for t in store.items("tasks"):
        if t["status"] in ("queued", "running", "cancelling"):
            update(t["id"], status="interrupted", result="服务重启，可以继续此会话")
            store.event(t["id"], "服务重启，已保留完成的轮次")


def submit(goal, worker_id, *, max_rounds=2, inputs=None):
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 16000:
        raise ValueError("请填写研究目标（最多 16000 字）")
    rounds = int(max_rounds)
    if not 1 <= rounds <= 20:
        raise ValueError("轮数须为 1–20")
    profile = next((w for w in registry.workers() if w["id"] == worker_id), None)
    if not profile:
        raise ValueError("Worker 不存在")
    executor_for(profile.get("executor", "codex"))
    workflow = profile.get("workflow")
    definition = get_definition(workflow, legacy=True)
    inputs = {} if inputs is None else inputs
    if (
        not isinstance(inputs, dict)
        or len(json.dumps(inputs, ensure_ascii=False, allow_nan=False)) > 32000
    ):
        raise ValueError("inputs 需要 JSON 对象且不超过 32000 字")
    dataset_id = inputs.get("dataset_id")
    if dataset_id:
        store.get("datasets", dataset_id)
    key = store.uid("task")
    folder = store.HOME / "tasks" / key
    task = dict(
        schema_version=1,
        id=key,
        goal=goal.strip(),
        worker_id=worker_id,
        profile=profile,
        workflow=workflow,
        workflow_definition=definition,
        inputs=inputs,
        dataset_id=dataset_id,
        max_rounds=rounds,
        status="queued",
        executions=[],
        rounds=0,
        created_at=store.now(),
        thread_id=None,
        result="",
    )
    folder.mkdir(parents=True)
    try:
        task["skills"] = registry.snapshot(profile["skills"], folder / "skills")
    except Exception:
        shutil.rmtree(folder)
        raise
    return launch(task, goal)


def launch(task, message):
    key = task["id"]
    with LOCK:
        if key in ACTIVE:
            raise ValueError("任务正在运行")
        history = execution_history(task)
        first = not history
        now = store.now()
        history.append(
            dict(
                id=store.uid("execution"),
                kind="submit" if first else "continue",
                instruction=message,
                created_at=now,
                finished_at=None,
                round_offset=task["rounds"],
                rounds=0,
                status="queued",
                result="",
            )
        )
        task.update(executions=history, updated_at=now, status="queued", result="")
        try:
            t = store.save("tasks", task)
        except Exception:
            if first:
                shutil.rmtree(store.HOME / "tasks" / key)
            raise
        cancel = threading.Event()
        ACTIVE[key] = cancel
        try:
            store.event(key, message)
            threading.Thread(
                target=execute, args=(key, message, cancel), daemon=True
            ).start()
        except Exception as exc:
            ACTIVE.pop(key, None)
            update(key, status="failed", result=str(exc))
            raise
        return t


def resume(key, message):
    if not isinstance(message, str) or not message.strip() or len(message) > 16000:
        raise ValueError("请填写后续指令")
    with LOCK:
        task = store.get("tasks", key)
        if task["status"] in ("queued", "running", "cancelling"):
            raise ValueError("请等待当前任务结束")
        if task_handler(task) not in WORKFLOWS:
            raise ValueError("该历史任务使用的工作流协议已移除")
        return launch(task, message)


def cancel(key):
    with LOCK:
        if key not in ACTIVE:
            raise ValueError("任务当前未运行")
        ACTIVE[key].set()
        return update(key, status="cancelling")


def execute(key, message, stop):
    session = None
    status, result = "failed", ""
    try:
        with LOCK:
            if stop.is_set():
                raise Cancelled()
            t = update(key, status="running")
        folder = store.HOME / "tasks" / key
        folder.mkdir(parents=True, exist_ok=True)
        definition = t.get("workflow_definition") or get_definition(
            t.get("workflow"), legacy=True
        )
        workflow = WORKFLOWS[definition["handler"]](t, folder)
        executor = executor_for(t.get("profile", {}).get("executor", "codex"))
        session = executor(folder, stop, lambda m: store.event(key, m))
        thread_id = session.open(folder, t["thread_id"])
        update(key, thread_id=thread_id)
        instructions = "\n\n".join(
            f"skills/{s['id']}/SKILL.md（相对路径均从此文件所在目录解析）\n{s['content']}"
            if "files" in s
            else s["content"]
            for s in t["skills"]
        )
        prompt = (
            f"研究目标：{t['goal']}\n本次指令：{message}\n已固定的 skills：\n{instructions}\n"
            f"附加输入：{json.dumps(t.get('inputs', {}), ensure_ascii=False)}\n"
            + workflow.instructions()
        )
        if definition["instructions"]:
            prompt += "\n工作流说明：\n" + definition["instructions"]
        outcomes = []
        for offset in range(t["max_rounds"]):
            if stop.is_set():
                raise Cancelled()
            n = t["rounds"] + offset + 1
            store.event(key, f"第 {n} 轮 · {executor.name} 正在{workflow.label}")
            proposal = session.turn(thread_id, prompt, workflow.schema)
            if stop.is_set():
                raise Cancelled()
            store.event(key, proposal["rationale"])
            try:
                outcome = {"round": n, **workflow.apply(n, proposal)}
            except (ValueError, TimeoutError, subprocess.TimeoutExpired) as exc:
                outcome = {"round": n, "error": str(exc)}
                store.event(key, f"本轮失败：{exc}")
            outcomes.append(outcome)
            update(key, rounds=n)
            if proposal["finish"] and "error" not in outcome:
                break
            prompt = (
                "本轮实际输出："
                + json.dumps(outcome, ensure_ascii=False)
                + "。请基于此反馈继续下一轮任务。"
            )
        if stop.is_set():
            raise Cancelled()
        if not any("error" not in o for o in outcomes):
            raise ValueError("本次轮数预算内未成功产生交付物")
        final = session.turn(
            thread_id,
            workflow.summary(outcomes),
            SUMMARY,
        )
        result = final["conclusion"]
        status = "completed"
    except Cancelled:
        status, result = "cancelled", "任务已取消"
    except Exception as exc:
        result = str(exc) or type(exc).__name__
    finally:
        if session:
            try:
                session.close()
            except OSError:
                pass
        with LOCK:
            if stop.is_set():
                status, result = "cancelled", "任务已取消，已完成的交付物已保存"
            update(key, status=status, result=result)
            store.event(key, result)
            ACTIVE.pop(key, None)

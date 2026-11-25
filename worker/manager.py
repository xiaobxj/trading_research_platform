import json
import threading
import subprocess
from worker.workflows import WORKFLOWS, SUMMARY
from skillhub import registry
from workbench import store
from .codex import Session, Cancelled

LOCK = threading.RLock()
ACTIVE = {}


def update(key, **fields):
    with LOCK:
        return store.save(
            "tasks", {**store.get("tasks", key), **fields, "updated_at": store.now()}
        )


def task_detail(key):
    task = store.get("tasks", key)
    task["events"] = store.events(key)
    task["runs"] = [r for r in reversed(store.items("runs")) if r["task_id"] == key]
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


def submit(goal, worker_id, baseline_run_id=None, max_rounds=2, inputs=None):
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 16000:
        raise ValueError("请填写研究目标（最多 16000 字）")
    rounds = int(max_rounds)
    if not 1 <= rounds <= 20:
        raise ValueError("轮数须为 1–20")
    profile = next((w for w in registry.workers() if w["id"] == worker_id), None)
    if not profile:
        raise ValueError("Worker 不存在")
    workflow = profile.get("workflow", "strategy_research")
    if workflow not in WORKFLOWS or (
        workflow == "strategy_research" and not baseline_run_id
    ):
        raise ValueError("策略研究需要基线回测，报告任务可直接提供输入")
    inputs = {} if inputs is None else inputs
    if (
        not isinstance(inputs, dict)
        or len(json.dumps(inputs, ensure_ascii=False, allow_nan=False)) > 32000
    ):
        raise ValueError("inputs 需要 JSON 对象且不超过 32000 字")
    baseline = store.get("runs", baseline_run_id) if baseline_run_id else {}
    dataset_id = baseline.get("dataset_id") or inputs.get("dataset_id")
    if dataset_id:
        store.get("datasets", dataset_id)
    skills = {s["id"]: s for s in registry.skills()}
    task = dict(
        schema_version=1,
        id=store.uid("task"),
        goal=goal.strip(),
        worker_id=worker_id,
        profile=profile,
        skills=[skills[k] for k in profile["skills"]],
        workflow=workflow,
        inputs=inputs,
        baseline_run_id=baseline_run_id,
        dataset_id=dataset_id,
        max_rounds=rounds,
        status="queued",
        rounds=0,
        created_at=store.now(),
        thread_id=None,
        result="",
    )
    store.save("tasks", task)
    return launch(task["id"], goal)


def launch(key, message):
    with LOCK:
        if key in ACTIVE:
            raise ValueError("任务正在运行")
        t = update(key, status="queued", result="")
        cancel = threading.Event()
        ACTIVE[key] = cancel
        store.event(key, message)
        threading.Thread(
            target=execute, args=(key, message, cancel), daemon=True
        ).start()
        return t


def resume(key, message):
    if not isinstance(message, str) or not message.strip() or len(message) > 16000:
        raise ValueError("请填写后续指令")
    with LOCK:
        if store.get("tasks", key)["status"] in ("queued", "running", "cancelling"):
            raise ValueError("请等待当前任务结束")
        return launch(key, message)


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
        t = update(key, status="running")
        folder = store.HOME / "tasks" / key
        folder.mkdir(parents=True, exist_ok=True)
        workflow = WORKFLOWS[t.get("workflow", "strategy_research")](t, folder)
        session = Session(folder, stop, lambda m: store.event(key, m))
        thread_id = session.open(folder, t["thread_id"])
        update(key, thread_id=thread_id)
        instructions = "\n\n".join(s["content"] for s in t["skills"])
        prompt = (
            f"研究目标：{t['goal']}\n本次指令：{message}\n已固定的 skills：\n{instructions}\n"
            f"附加输入：{json.dumps(t.get('inputs', {}), ensure_ascii=False)}\n"
            + workflow.instructions()
        )
        outcomes = []
        for offset in range(t["max_rounds"]):
            if stop.is_set():
                raise Cancelled()
            n = t["rounds"] + offset + 1
            store.event(key, f"第 {n} 轮 · Codex 正在{workflow.label}")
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
                status, result = "cancelled", "任务已取消，已完成的回测已保存"
            update(key, status=status, result=result)
            store.event(key, result)
            ACTIVE.pop(key, None)

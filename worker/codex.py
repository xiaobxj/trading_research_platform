"""Small JSON-RPC client for the local Codex App Server over stdio."""

import json
import os
import queue
import shutil
import subprocess
import threading
import time
from itertools import chain
from urllib.request import getproxies


class Cancelled(Exception):
    pass


class Session:
    name = "Codex"

    def __init__(self, cwd, cancelled, notify):
        binary = os.environ.get("VOID_CODEX") or shutil.which("codex")
        if not binary:
            raise ValueError("未找到 codex，请安装 CLI 或设置 VOID_CODEX")
        env = os.environ.copy()
        for scheme, url in getproxies().items():
            if scheme in ("http", "https") and scheme + "_proxy" not in env:
                env.setdefault(scheme.upper() + "_PROXY", url)
        self.proc = subprocess.Popen(
            [binary, "app-server", "--listen", "stdio://"],
            cwd=cwd,
            env=env,
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self.messages = queue.Queue()
        self.cancelled = cancelled
        self.notify = notify
        self.number = 0
        self.user_inputs = {}
        self.deadline = time.monotonic() + 420

        def reader():
            try:
                for line in self.proc.stdout:
                    try:
                        self.messages.put(json.loads(line))
                    except ValueError:
                        continue
            finally:
                self.messages.put(None)

        threading.Thread(target=reader, daemon=True).start()

    def send(self, obj):
        self.proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def recv(self):
        while True:
            if self.cancelled.is_set():
                raise Cancelled()
            for request_id, (answer, blocking) in list(self.user_inputs.items()):
                if answer.done():
                    del self.user_inputs[request_id]
                    if not answer.cancelled():
                        self.send({"id": request_id, "result": answer.result()})
                    self.deadline = time.monotonic() + 1200
                elif blocking:
                    self.deadline = time.monotonic() + 1200
            if time.monotonic() >= self.deadline:
                raise TimeoutError("等待 Codex App Server 响应超时")
            try:
                msg = self.messages.get(timeout=0.25)
            except queue.Empty:
                continue
            if msg is None:
                raise RuntimeError("Codex app-server 已断开")
            return msg

    def reject_request(self, request_id):
        self.send({"id": request_id, "error": {"code": -32601, "message": "Unsupported server request"}})

    def call(self, method, params, pending=None):
        self.number += 1
        self.send({"id": self.number, "method": method, "params": params})
        while True:
            msg = self.recv()
            if "method" in msg and "id" in msg:
                if pending is not None and msg["method"] == "item/tool/requestUserInput":
                    pending.append(msg)
                else:
                    self.reject_request(msg["id"])
                continue
            if msg.get("id") == self.number:
                if "error" in msg:
                    raise RuntimeError(str(msg["error"].get("message", msg["error"])))
                return msg["result"]
            if pending is not None and "method" in msg:
                pending.append(msg)

    def initialize(self, interactive=False):
        self.call(
            "initialize",
            {
                **({"capabilities": {"experimentalApi": True}} if interactive else {}),
                "clientInfo": {
                    "name": "void_workbench",
                    "title": "VOID Research",
                    "version": "0.1.0",
                }
            },
        )
        self.send({"method": "initialized", "params": {}})

    def skill_list(self, cwd, *, extra_root=None):
        if extra_root is not None:
            self.call("skills/extraRoots/set", {"extraRoots": [str(extra_root)]})
        return self.call("skills/list", {"cwds": [str(cwd)], "forceReload": True})[
            "data"
        ][0]

    def open(
        self, cwd, thread_id, *, model=None, maintenance=False, skill_id=None,
        strategy_id=None,
    ):
        interactive = bool(maintenance or skill_id or strategy_id)
        self.initialize(interactive=interactive)
        if strategy_id:
            self.call(
                "skills/extraRoots/set", {"extraRoots": [os.path.join(cwd, ".creator")]}
            )
        options = {
            "cwd": str(cwd),
            "sandbox": "workspace-write" if interactive else "read-only",
            "approvalPolicy": "never",
        }
        if model:
            options["model"] = model
        if interactive:
            options["config"] = {"features.default_mode_request_user_input": True}
        method = "thread/resume" if thread_id else "thread/start"
        if thread_id:
            options["threadId"] = thread_id
        if strategy_id:
            options["developerInstructions"] = (
                f"请使用本轮指定的 $strategy-create 创建工作台策略 {strategy_id}。"
                "若当前目录含 import.txt，按文本读取原策略，保留信号条件与参数含义。验证时使用转换后的受限函数。"
                "结合用户说明生成完整的 strategy.py。未完成的稿件使用其他文件名。"
                "strategy.py 首先用模块说明字符串写形式化规则，其次定义字面量列表 PARAMETERS，"
                "每项包含 name、type（integer/number/boolean）、default、description，无参数时用 []。"
                "最后只定义 target(bars, position, params)，用已收盘 K 线与当前仓位计算整数目标手数。"
                "实现使用受限 Python 表达式，不导入模块。完成后平台会校验并自动保存到策略库。用中文回复。"
            )
        elif skill_id:
            options["developerInstructions"] = (
                f"你正在帮助用户通过 $skill-creator 创建可复用的 Codex Skill {skill_id}。"
                f"在当前工作目录创建技能包。需要跨轮保留的未完成稿放在 .draft/{skill_id}/。"
                "SKILL.md 的 YAML 头部包含与目录名一致的 name 和描述使用场景的 description。"
                "正文写明执行用户所述任务的方法，按实际用途添加脚本、参考资料和资产。"
                f"完成并验证后将整个包放在当前工作目录的 {skill_id}/ 下。"
                "本轮成功结束时，工作台会检查并自动将这个目录保存到 Skill Hub。用中文回复。"
            )
        elif maintenance:
            options["developerInstructions"] = (
                "你是 VOID 量化研究工作台的开发助手，当前工作目录是这套工作台的源码仓库。"
                "根据用户每轮消息讨论或实现对工作台本身的改动，可在本仓库读取、编辑源码、运行测试。"
                "用中文说明改动和验证结果。当前对话由本机工作台服务承载，重启服务会中断当前轮次。"
            )
        else:
            options["developerInstructions"] = (
                "You are a quantitative research worker. Perform the task from the supplied data. "
                "Return the requested structured response. You may consult resources and use helpers "
                "in the assigned skill snapshots when needed. Do not read unrelated files."
            )
        if interactive:
            options["developerInstructions"] += "需要用户作出选择或补充信息时，可以调用 request_user_input 提问。"
        response = self.call(method, options)
        return response["thread"]["id"]

    def turn(
        self,
        thread_id,
        prompt,
        schema=None,
        *,
        model=None,
        effort="low",
        on_event=None,
        on_started=None,
        on_user_input=None,
        skill=None,
    ):
        self.deadline = time.monotonic() + 420
        self.user_inputs = {}
        options = {
            "threadId": thread_id,
            "input": [{"type": "text", "text": prompt}],
            "effort": effort,
        }
        if skill:
            options["input"].append(
                {"type": "skill", "name": skill["name"], "path": skill["path"]}
            )
        if schema is not None:
            options["outputSchema"] = schema
        if model:
            options["model"] = model
        early = []
        turn_id = self.call("turn/start", options, early)["turn"]["id"]
        answer = ""
        error = ""
        try:
            if on_started:
                on_started()
            for msg in chain(early, iter(self.recv, None)):
                method = msg.get("method", "")
                p = msg.get("params", {})
                if (
                    p.get("threadId", thread_id) != thread_id
                    or p.get("turnId", turn_id) != turn_id
                ):
                    if "id" in msg and "method" in msg:
                        self.reject_request(msg["id"])
                    continue
                if "method" in msg and "id" in msg:
                    if method == "item/tool/requestUserInput" and on_user_input:
                        try:
                            future = on_user_input(p)
                        except ValueError as exc:
                            self.send(
                                {
                                    "id": msg["id"],
                                    "error": {"code": -32602, "message": str(exc)},
                                }
                            )
                        else:
                            self.user_inputs[msg["id"]] = (
                                future,
                                p.get("isBlocking", True),
                            )
                    else:
                        self.reject_request(msg["id"])
                    continue
                if method == "serverRequest/resolved":
                    pending_input = self.user_inputs.pop(p.get("requestId"), None)
                    if pending_input:
                        pending_input[0].cancel()
                if on_event:
                    # Coding turns can run for a long time while commands and edits are progressing.
                    self.deadline = time.monotonic() + 1200
                    on_event(method, p)
                if method == "item/completed":
                    item = p.get("item", {})
                    if item.get("type") == "agentMessage":
                        answer = item.get("text", "")
                elif method == "error":
                    error = str(p.get("error", {}).get("message", "Codex 请求失败"))
                    self.notify(error)
                elif method == "turn/completed" and p["turn"]["id"] == turn_id:
                    turn = p["turn"]
                    if turn.get("status") != "completed":
                        raise RuntimeError(
                            str(
                                (turn.get("error") or {}).get("message")
                                or error
                                or turn.get("status")
                            )
                        )
                    if schema is not None:
                        if not answer:
                            raise RuntimeError("Codex 未返回结构化答复")
                        return json.loads(answer)
                    return answer
        except (Cancelled, TimeoutError):
            # Interrupt the active turn before releasing this app-server connection.
            self.number += 1
            self.send(
                {
                    "id": self.number,
                    "method": "turn/interrupt",
                    "params": {"threadId": thread_id, "turnId": turn_id},
                }
            )
            raise
        finally:
            for future, _ in self.user_inputs.values():
                future.cancel()
            self.user_inputs.clear()

    def close(self):
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.proc.stdout.close()

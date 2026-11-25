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
        while time.monotonic() < self.deadline:
            if self.cancelled.is_set():
                raise Cancelled()
            try:
                msg = self.messages.get(timeout=0.25)
            except queue.Empty:
                continue
            if msg is None:
                raise RuntimeError("Codex app-server 已断开")
            if "method" in msg and "id" in msg:
                self.send(
                    {
                        "id": msg["id"],
                        "error": {
                            "code": -32601,
                            "message": "Interactive tools unavailable in this worker",
                        },
                    }
                )
                continue
            return msg
        raise TimeoutError("等待 Codex App Server 响应超时")

    def call(self, method, params, pending=None):
        self.number += 1
        self.send({"id": self.number, "method": method, "params": params})
        while True:
            msg = self.recv()
            if msg.get("id") == self.number:
                if "error" in msg:
                    raise RuntimeError(str(msg["error"].get("message", msg["error"])))
                return msg["result"]
            if pending is not None and "method" in msg:
                pending.append(msg)

    def initialize(self):
        self.call(
            "initialize",
            {
                "clientInfo": {
                    "name": "void_workbench",
                    "title": "VOID Research",
                    "version": "0.1.0",
                }
            },
        )
        self.send({"method": "initialized", "params": {}})

    def open(self, cwd, thread_id, *, model=None, maintenance=False):
        self.initialize()
        options = {
            "cwd": str(cwd),
            "sandbox": "workspace-write" if maintenance else "read-only",
            "approvalPolicy": "never",
        }
        if model:
            options["model"] = model
        method = "thread/resume" if thread_id else "thread/start"
        if thread_id:
            options["threadId"] = thread_id
        if maintenance:
            options["developerInstructions"] = (
                "你是 VOID 量化研究工作台的开发助手，当前工作目录是这套工作台的源码仓库。"
                "根据用户每轮消息讨论或实现对工作台本身的改动，可在本仓库读取、编辑源码、运行测试。"
                "用中文说明改动和验证结果。当前对话由本机工作台服务承载，重启服务会中断当前轮次。"
            )
        elif not thread_id:
            options["developerInstructions"] = (
                "You are a quantitative research worker. Perform the task from the supplied data. "
                "Return the requested structured response directly. Do not use tools or read unrelated files."
            )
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
    ):
        self.deadline = time.monotonic() + 420
        options = {
            "threadId": thread_id,
            "input": [{"type": "text", "text": prompt}],
            "effort": effort,
        }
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
                    continue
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

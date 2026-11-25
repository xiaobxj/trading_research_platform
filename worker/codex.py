"""Small JSON-RPC client for the local Codex App Server over stdio."""

import json
import os
import queue
import shutil
import subprocess
import threading
import time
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
        raise TimeoutError("Codex 本轮等待超过 7 分钟")

    def call(self, method, params):
        self.number += 1
        self.send({"id": self.number, "method": method, "params": params})
        while True:
            msg = self.recv()
            if msg.get("id") == self.number:
                if "error" in msg:
                    raise RuntimeError(str(msg["error"].get("message", msg["error"])))
                return msg["result"]

    def open(self, cwd, thread_id):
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
        options = {"cwd": str(cwd), "sandbox": "read-only", "approvalPolicy": "never"}
        if thread_id:
            response = self.call("thread/resume", {**options, "threadId": thread_id})
        else:
            response = self.call(
                "thread/start",
                {
                    **options,
                    "developerInstructions": "You are a quantitative research worker. Perform the task from the supplied data. "
                    "Return the requested structured response directly. Do not use tools or read unrelated files.",
                },
            )
        return response["thread"]["id"]

    def turn(self, thread_id, prompt, schema):
        self.deadline = time.monotonic() + 420
        self.call(
            "turn/start",
            {
                "threadId": thread_id,
                "input": [{"type": "text", "text": prompt}],
                "effort": "low",
                "outputSchema": schema,
            },
        )
        answer = ""
        error = ""
        while True:
            msg = self.recv()
            method = msg.get("method", "")
            p = msg.get("params", {})
            if method == "item/completed":
                item = p.get("item", {})
                if item.get("type") == "agentMessage":
                    answer = item.get("text", "")
            elif method == "error":
                error = str(p.get("error", {}).get("message", "Codex 请求失败"))
                self.notify(error)
            elif method == "turn/completed":
                turn = p["turn"]
                if turn.get("status") != "completed":
                    raise RuntimeError(
                        str(
                            (turn.get("error") or {}).get("message")
                            or error
                            or turn.get("status")
                        )
                    )
                if not answer:
                    raise RuntimeError("Codex 未返回结构化答复")
                return json.loads(answer)

    def close(self):
        self.proc.stdin.close()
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

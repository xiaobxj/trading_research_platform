import fcntl
import json
import logging
import mimetypes
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
import duckdb

from database import catalog as data
from skillhub import registry
from strategy import library
from workbench import maintenance, store
from worker import manager, workflows
from worker.executors import EXECUTORS

ASSETS = Path(__file__).parent / "static"


def overview():
    cat = data.catalog(limit=0)
    datasets = [
        {k: v for k, v in d.items() if k != "rolls"} for d in store.items("datasets")
    ]
    tasks = [
        {
            k: v
            for k, v in t.items()
            if k not in ("skills", "profile", "workflow_definition")
        }
        for t in store.items("tasks")
    ]
    for task in tasks:
        task["executions"] = manager.execution_history(task)
    return dict(
        datasets=datasets,
        tasks=tasks,
        skills=registry.skills(),
        strategy_creator=maintenance.STRATEGY_CREATOR,
        skill_package_version=2,
        workers=registry.workers(),
        workflows=workflows.definitions(),
        executors=[
            {"id": key, "name": executor.name} for key, executor in EXECUTORS.items()
        ],
        strategies=library.strategies(),
        strategy_definition_version=1,
        source_root=str(store.source_root()),
        catalog={"files": cat["total"], "periods": cat["periods"]},
    )


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status, body, kind):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def reply(self, value, status=200):
        self.send_body(
            status,
            json.dumps(
                value, ensure_ascii=False, allow_nan=False, default=str
            ).encode(),
            "application/json; charset=utf-8",
        )

    def dispatch(self, post=False):
        request = urlparse(self.path)
        path = unquote(request.path)
        args = {k: v[-1] for k, v in parse_qs(request.query).items()}
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host", "") not in hosts:
            return self.reply({"error": "仅支持本机访问"}, 403)
        if post:
            origin = self.headers.get("Origin")
            if (
                origin and origin not in {"http://" + h for h in hosts}
            ) or self.headers.get_content_type() != "application/json":
                return self.reply({"error": "需要同源 JSON 请求"}, 403)
            length = int(self.headers.get("Content-Length", 0))
            if length < 0 or length > 256000:
                return self.reply({"error": "请求体过大"}, 413)
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("需要 JSON 对象")
            fields = path.strip("/").split("/")
            if path == "/api/maintenance":
                return self.reply(maintenance.create(**body), 201)
            if len(fields) == 4 and fields[:2] == ["api", "maintenance"]:
                if fields[3] == "turn":
                    return self.reply(maintenance.send(fields[2], **body), 202)
                if fields[3] == "answer":
                    return self.reply(
                        maintenance.answer(
                            fields[2], body.get("request_id"), body.get("answers")
                        )
                    )
                if fields[3] == "cancel":
                    return self.reply(maintenance.stop(fields[2]))
                if fields[3] == "remove":
                    return self.reply(maintenance.remove(fields[2]))
                if fields[3] == "publish":
                    return self.reply(maintenance.publish(fields[2]))
            if path == "/api/import":
                return self.reply(data.load_dataset(**body), 201)
            if path == "/api/tasks":
                return self.reply(manager.submit(**body), 202)
            if path == "/api/skills":
                return self.reply(registry.put_skill(body["id"], body["content"]))
            if path == "/api/skills/create":
                return self.reply(
                    maintenance.start_skill(
                        body.get("id"), body.get("brief"), body.get("creator", "skill-creator")
                    ),
                    202,
                )
            if path == "/api/strategies/create":
                return self.reply(maintenance.start_strategy(
                    body.get("id"), body.get("brief", ""), body.get("source"),
                ), 202)
            if path == "/api/strategies":
                metadata = {
                    k: body[k] for k in ("description", "parameters") if k in body
                }
                return self.reply(library.put(body["id"], body["code"], **metadata))
            if path == "/api/workers":
                return self.reply(
                    registry.put_worker(
                        body["id"],
                        body["skills"],
                        body.get("workflow"),
                        body.get("executor", "codex"),
                    )
                )
            if path == "/api/workflows":
                return self.reply(
                    workflows.put_definition(
                        body["id"], body["name"], body["handler"], body["instructions"]
                    )
                )
            if len(fields) == 4 and fields[:2] == ["api", "tasks"]:
                if fields[3] == "continue":
                    return self.reply(manager.resume(fields[2], body["message"]), 202)
                if fields[3] == "cancel":
                    return self.reply(manager.cancel(fields[2]))
        elif path == "/api/maintenance":
            return self.reply(
                {"cwd": str(store.ROOT), "chats": store.items(maintenance.KIND)}
            )
        elif path == "/api/maintenance/models":
            return self.reply({"models": maintenance.models()})
        elif (
            path.startswith("/api/maintenance/")
            and len(path.strip("/").split("/")) == 3
        ):
            return self.reply(maintenance.detail(path.split("/")[-1]))
        elif path == "/api/state":
            return self.reply(overview())
        elif path == "/api/skills":
            return self.reply(registry.skills())
        elif path == "/api/strategies":
            return self.reply(library.strategies())
        elif path.startswith("/api/skills/"):
            fields = path.strip("/").split("/")
            if len(fields) == 4 and fields[3] == "file":
                file = registry.resource(fields[2], args.get("path"))
                return self.send_body(
                    200, file.read_bytes(), "application/octet-stream"
                )
        elif path == "/api/health":
            return self.reply({"service": "void", "status": "ok", "schema_version": 1})
        elif path == "/api/catalog":
            return self.reply(
                data.catalog(
                    period=args.get("period", ""),
                    q=args.get("q", ""),
                    offset=max(0, int(args.get("offset", 0))),
                    limit=min(2000, max(0, int(args.get("limit", 250)))),
                )
            )
        elif path.startswith("/api/tasks/"):
            return self.reply(manager.task_detail(path.split("/")[-1]))
        elif path.startswith("/api/datasets/"):
            fields = path.strip("/").split("/")
            if len(fields) == 4 and fields[3] == "rows":
                return self.reply(data.query(fields[2], **args))
            if len(fields) == 3:
                return self.reply(store.get("datasets", fields[2]))
        elif path in ("/", "/index.html", "/style.css", "/app.js"):
            f = ASSETS / ("index.html" if path == "/" else path[1:])
            return self.send_body(
                200,
                f.read_bytes(),
                (mimetypes.guess_type(str(f))[0] or "application/octet-stream")
                + "; charset=utf-8",
            )
        self.reply({"error": "未找到资源"}, 404)

    def handle_request(self, post):
        try:
            self.dispatch(post)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (KeyError, FileNotFoundError) as e:
            self.reply({"error": str(e)}, 404)
        except (
            ValueError,
            TypeError,
            duckdb.Error,
            subprocess.TimeoutExpired,
            OverflowError,
        ) as e:
            self.reply({"error": str(e)}, 400)
        except Exception:
            logging.exception("Request failed")
            self.reply({"error": "服务端异常，请查看服务日志"}, 500)

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)


def serve(port=8768):
    store.init()
    owner = (store.HOME / "service.lock").open("a")
    try:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("这个数据目录已有工作台服务")
    server = ThreadingHTTPServer(("127.0.0.1", int(port)), Handler)
    manager.interrupt_stale()
    maintenance.init()
    print(f"VOID 工作台 http://127.0.0.1:{port}", flush=True)
    server.serve_forever()

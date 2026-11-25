import argparse
import json
from pathlib import Path
from backtest import engine, exchange
from dashboard.server import serve
from database import catalog
from workbench import store


def main():
    p = argparse.ArgumentParser(description="VOID 本地量化研究工作台")
    commands = p.add_subparsers(dest="cmd", required=True)
    server = commands.add_parser("serve")
    server.add_argument("--port", type=int, default=8768)
    imp = commands.add_parser("import")
    imp.add_argument("--source-root")
    imp.add_argument("--relative-path", default="")
    imp.add_argument("--period")
    imp.add_argument("--multiplier", type=float)
    imp.add_argument("--tick-size", type=float)
    run = commands.add_parser("run")
    run.add_argument("--dataset-id", required=True)
    run.add_argument("--strategy-id", default="breakout")
    run.add_argument("--params", type=json.loads, default={})
    run.add_argument("--name")
    run.add_argument("--start")
    run.add_argument("--end")
    run.add_argument("--capital", type=float, default=1000000)
    run.add_argument("--fee", type=float, default=10)
    run.add_argument("--slippage", type=float, default=1)
    export = commands.add_parser("export")
    export.add_argument("run_id")
    export.add_argument("output", type=Path)
    replay = commands.add_parser("replay")
    replay.add_argument("report", type=Path)
    show = commands.add_parser("show")
    show.add_argument("kind", choices=["runs", "datasets", "tasks"])
    show.add_argument("id", nargs="?")
    args = vars(p.parse_args())
    cmd = args.pop("cmd")
    store.init()
    if cmd == "serve":
        return serve(**args)
    if cmd == "import":
        obj = catalog.load_dataset(**args)
        obj = {k: v for k, v in obj.items() if k != "rolls"}
    elif cmd == "run":
        obj = engine.run(**args)
    elif cmd == "export":
        # Exclusive create protects a teammate's previously saved experiment report.
        with args["output"].open("x", encoding="utf-8") as f:
            json.dump(exchange.export_run(args["run_id"]), f, ensure_ascii=False)
        obj = {"output": str(args["output"])}
    elif cmd == "replay":
        obj = exchange.replay(json.loads(args["report"].read_text()))
    else:
        obj = (
            store.get(args["kind"], args["id"])
            if args["id"]
            else store.items(args["kind"])
        )
    print(json.dumps(obj, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

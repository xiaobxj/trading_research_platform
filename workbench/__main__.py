import argparse
import json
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
    show = commands.add_parser("show")
    show.add_argument("kind", choices=["datasets", "tasks"])
    show.add_argument("id", nargs="?")
    args = vars(p.parse_args())
    cmd = args.pop("cmd")
    store.init()
    if cmd == "serve":
        return serve(**args)
    if cmd == "import":
        obj = catalog.load_dataset(**args)
        obj = {k: v for k, v in obj.items() if k != "rolls"}
    else:
        obj = (
            store.get(args["kind"], args["id"])
            if args["id"]
            else store.items(args["kind"])
        )
    print(json.dumps(obj, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

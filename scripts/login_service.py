"""Install or remove this checkout's macOS login service."""

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = "local.void.quant-workbench"
PLIST = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
DOMAIN = f"gui/{os.getuid()}"
TARGET = DOMAIN + "/" + LABEL


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "remove", "status"])
    parser.add_argument("--port", default=8768, type=int)
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("此登录启动器适用于 macOS")
    running = (
        subprocess.run(["launchctl", "print", TARGET], capture_output=True).returncode
        == 0
    )
    if args.action == "status":
        print("loaded" if running else "unloaded")
        return
    old = None
    if PLIST.exists():
        old = plistlib.loads(PLIST.read_bytes())
        if old.get("WorkingDirectory") != str(ROOT):
            parser.error("另一个工作目录已经安装了同名服务")
    if args.action == "remove":
        if running:
            subprocess.run(["launchctl", "bootout", TARGET], check=True)
        PLIST.unlink(missing_ok=True)
        return
    python = ROOT / ".venv" / "bin" / "python"
    if not python.exists():
        parser.error("请先运行 uv sync --frozen")
    logs = ROOT / ".void" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    env = {"PATH": os.environ["PATH"], "PYTHONUNBUFFERED": "1"}
    if shutil.which("codex"):
        env["VOID_CODEX"] = shutil.which("codex")
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    config = dict(
        Label=LABEL,
        WorkingDirectory=str(ROOT),
        ProgramArguments=[
            str(python),
            "-m",
            "workbench",
            "serve",
            "--port",
            str(args.port),
        ],
        EnvironmentVariables=env,
        RunAtLoad=True,
        KeepAlive=True,
        ThrottleInterval=10,
        StandardOutPath=str(logs / "server.log"),
        StandardErrorPath=str(logs / "server-error.log"),
    )
    if running and old == config:
        subprocess.run(["launchctl", "kickstart", "-k", TARGET], check=True)
    else:
        if running:
            subprocess.run(["launchctl", "bootout", TARGET], check=True)
        staged = PLIST.with_suffix(".tmp")
        staged.write_bytes(plistlib.dumps(config))
        staged.replace(PLIST)
        for delay in (0, 0.25, 0.5, 1, 2, 4):
            time.sleep(delay)
            boot = subprocess.run(
                ["launchctl", "bootstrap", DOMAIN, str(PLIST)],
                capture_output=True,
                text=True,
            )
            if boot.returncode == 0:
                break
        else:
            raise SystemExit(boot.stderr.strip())

    print(f"http://127.0.0.1:{args.port}")


if __name__ == "__main__":
    main()

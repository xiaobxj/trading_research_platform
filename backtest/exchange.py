"""Portable, self-contained run report and replay contract."""

from backtest import engine
from workbench import store

FORMAT = "void.research-run.v1"


def export_run(run_id):
    run = engine.detail(run_id)
    ds = store.get("datasets", run["dataset_id"])
    report = {
        "format": FORMAT,
        "engine_version": "bar-v1",
        "run": run,
        "dataset": {k: v for k, v in ds.items() if k != "rolls"},
    }
    if run["task_id"]:
        task = store.get("tasks", run["task_id"])
        report["research"] = {
            k: task[k] for k in ("id", "goal", "profile", "skills", "baseline_run_id")
        }
    return report


def replay(report):
    if report.get("format") != FORMAT or report.get("engine_version") != "bar-v1":
        raise ValueError("不支持的实验文件版本")
    saved = report["run"]
    dataset = store.get("datasets", saved["dataset_id"])
    if (
        dataset["source_sha256"] != report["dataset"]["source_sha256"]
        or store.fingerprint(saved["code"].encode()) != saved["strategy_version"]
    ):
        raise ValueError("数据或策略内容与实验指纹不一致")
    fields = (
        "dataset_id",
        "strategy_id",
        "code",
        "params",
        "capital",
        "fee",
        "slippage",
        "start",
        "end",
    )
    actual = engine.run(name=saved["name"] + " · 复现", **{k: saved[k] for k in fields})
    return {
        "run_id": actual["id"],
        "original_id": saved["id"],
        "metrics_match": actual["metrics"] == saved["metrics"],
        "metrics": actual["metrics"],
    }

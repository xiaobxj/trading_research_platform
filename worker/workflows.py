"""Worker task contracts. The session manager handles lifecycle; each workflow owns its I/O."""

import json

from backtest import engine
from workbench import store


def shape(fields):
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


SUMMARY = shape({"conclusion": {"type": "string"}})


class StrategyResearch:
    schema = shape(
        {
            "rationale": {"type": "string"},
            "code": {"type": "string"},
            "finish": {"type": "boolean"},
        }
    )
    label = "生成候选策略"

    def __init__(self, task, folder):
        self.task = task
        self.folder = folder
        self.base = engine.detail(task["baseline_run_id"])
        previous = [r for r in store.items("runs") if r["task_id"] == task["id"]]
        self.last = engine.detail(previous[0]["id"]) if previous else self.base

    def instructions(self):
        return (
            "平台会应用你返回的完整 Python 代码并实际回测，返回结果供下一轮决策。不要调用工具。"
            "只定义 target(bars, position, params)，输出整数目标手数。bars 包含至当前收盘的历史列表，"
            "每行有 open/high/low/close/volume/symbol/time。支持简单 Python 数值表达式、列表切片、"
            "max/min/sum/len/int/float/abs/range 和生成式，禁止 import 和其他库。策略应有界回看。"
            "每轮修改策略代码。rationale 用中文简述改动，finish 表示本次回测后建议结束。\n"
            f"数据：{self.base['dataset_name']}；原基线指标：{json.dumps(self.base['metrics'])}；"
            f"参数：{json.dumps(self.base['params'])}\n当前代码：\n{self.last['code']}\n当前指标：{json.dumps(self.last['metrics'])}"
        )

    def apply(self, n, proposal):
        code = proposal["code"]
        store.atomic(self.folder / f"strategy-{n:03d}.py", code.encode())
        if code.strip() == self.last["code"].strip():
            raise ValueError("候选代码与上一轮完全相同")
        fields = (
            "dataset_id",
            "strategy_id",
            "params",
            "capital",
            "fee",
            "slippage",
            "start",
            "end",
        )
        run = engine.run(
            **{k: self.base[k] for k in fields},
            code=code,
            task_id=self.task["id"],
            name=f"研究 {self.task['id'][-4:]} · 第 {n} 轮",
        )
        self.last = {**run, "code": code}
        store.event(
            self.task["id"],
            f"回测 {run['id']} · 收益 {run['metrics']['return_pct']}% · 回撤 {run['metrics']['max_drawdown_pct']}%",
        )
        return {
            "run_id": run["id"],
            "metrics": run["metrics"],
            "rationale": proposal["rationale"],
        }

    def summary(self, outcomes):
        return "请用中文简短对照基线和实测结果，说明局限与样本内性质。" + json.dumps(
            {"baseline": self.base["metrics"], "rounds": outcomes}, ensure_ascii=False
        )


class Report:
    schema = shape(
        {
            "rationale": {"type": "string"},
            "content": {"type": "string"},
            "finish": {"type": "boolean"},
        }
    )
    label = "撰写报告"

    def __init__(self, task, folder):
        self.task = task
        self.folder = folder

    def instructions(self):
        context = {}
        if self.task.get("baseline_run_id"):
            context["baseline"] = store.get("runs", self.task["baseline_run_id"])
        if self.task.get("dataset_id"):
            ds = store.get("datasets", self.task["dataset_id"])
            context["dataset"] = {k: v for k, v in ds.items() if k != "rolls"}
        return (
            "按用户的 skill 与任务目标生成 Markdown 交付物。以提供的输入和参考材料为依据；"
            "rationale 解释本轮工作，content 是完整交付物，finish 表示目标是否达成。"
            "已关联的记录：" + json.dumps(context, ensure_ascii=False)
        )

    def apply(self, n, proposal):
        content = proposal["content"].strip()
        if not content:
            raise ValueError("交付物为空")
        store.atomic(self.folder / f"report-{n:03d}.md", content.encode())
        store.event(self.task["id"], f"已保存第 {n} 轮报告")
        return {"artifact": f"report-{n:03d}.md", "rationale": proposal["rationale"]}

    def summary(self, outcomes):
        return "用中文概述本次交付物、证据和仍待确认的内容。"


WORKFLOWS = {"strategy_research": StrategyResearch, "report": Report}

"""Worker task contracts. The session manager handles lifecycle; each workflow owns its I/O."""

import json

from workbench import store


def shape(fields):
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


SUMMARY = shape({"conclusion": {"type": "string"}})


class Report:
    name = "研究报告"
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


WORKFLOWS = {"report": Report}
DEFINITIONS = store.ROOT / "worker" / "definitions"


def define(key, name, handler, instructions):
    store.slug(key)
    if not isinstance(handler, str) or handler not in WORKFLOWS:
        raise ValueError("请选择已注册的工作流协议")
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 100:
        raise ValueError("工作流名称须为 1–100 字")
    if not isinstance(instructions, str) or len(instructions) > 16000:
        raise ValueError("工作流说明最多 16000 字")
    return dict(
        id=key,
        name=name.strip(),
        handler=handler,
        instructions=instructions.strip(),
    )


def get_definition(key, *, legacy=False):
    store.slug(key)
    if legacy and key == "report":
        return define(key, WORKFLOWS[key].name, key, "")
    path = DEFINITIONS / f"{key}.json"
    if not path.is_file():
        raise ValueError(f"工作流不存在：{key}")
    spec = json.loads(path.read_text())
    return define(key, spec["name"], spec["handler"], spec["instructions"])


def definitions():
    result = []
    for path in sorted(DEFINITIONS.glob("*.json")):
        spec = json.loads(path.read_text())
        # Keep retired definitions visible so their owners can edit and reuse them.
        result.append(
            dict(
                id=path.stem,
                name=spec["name"],
                handler=spec["handler"],
                instructions=spec["instructions"],
                available=spec["handler"] in WORKFLOWS,
            )
        )
    return result


def put_definition(key, name, handler, instructions):
    spec = define(key, name, handler, instructions)
    if key in WORKFLOWS:
        raise ValueError("该 ID 为执行协议保留")
    store.atomic(
        DEFINITIONS / f"{key}.json",
        (json.dumps(spec, ensure_ascii=False, indent=2) + "\n").encode(),
    )
    return spec

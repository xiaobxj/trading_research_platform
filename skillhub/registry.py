import json
from workbench import store

SKILLS = store.ROOT / "skillhub" / "skills"
PROFILES = store.ROOT / "worker" / "profiles"


def skills():
    return [
        {
            "id": p.parent.name,
            "content": p.read_text(),
            "version": store.fingerprint(p.read_bytes()),
        }
        for p in sorted(SKILLS.glob("*/SKILL.md"))
    ]


def put_skill(key, content):
    store.slug(key)
    if not isinstance(content, str) or not content.strip() or len(content) > 60000:
        raise ValueError("Skill 内容为空或过长")
    store.atomic(SKILLS / key / "SKILL.md", content.encode())
    return {"id": key, "version": store.fingerprint(content.encode())}


def workers():
    return [json.loads(p.read_text()) for p in sorted(PROFILES.glob("*.json"))]


def put_worker(key, selected, workflow="strategy_research"):
    store.slug(key)
    if workflow not in ("strategy_research", "report"):
        raise ValueError("不支持的 worker 工作流")
    available = {s["id"] for s in skills()}
    if (
        not isinstance(selected, list)
        or not selected
        or any(s not in available for s in selected)
    ):
        raise ValueError("请选择已存在的 skill")
    spec = {
        "schema_version": 1,
        "id": key,
        "executor": "codex",
        "workflow": workflow,
        "skills": list(dict.fromkeys(selected)),
    }
    store.atomic(
        PROFILES / (key + ".json"),
        (json.dumps(spec, ensure_ascii=False, indent=2) + "\n").encode(),
    )
    return spec

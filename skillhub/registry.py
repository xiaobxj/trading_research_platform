import hashlib
import json
import os
import shutil
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

from workbench import store
from worker.executors import executor_for
from worker.workflows import get_definition

SKILLS = store.ROOT / "skillhub" / "skills"
PROFILES = store.ROOT / "worker" / "profiles"
LOCK = threading.RLock()
IGNORE = shutil.ignore_patterns(".git", ".DS_Store", "__pycache__", "*.pyc")


def _files(folder):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"无效的 Skill 目录：{folder.name}")
    children = sorted(folder.iterdir())
    ignored = IGNORE(folder, [p.name for p in children])
    for p in children:
        if p.name in ignored:
            continue
        if p.is_symlink():
            raise ValueError(f"Skill 包不支持符号链接：{p.name}")
        if p.is_dir():
            yield from _files(p)
        elif p.is_file():
            yield p
        else:
            raise ValueError(f"Skill 包只支持普通文件：{p.name}")


@lru_cache(maxsize=2048)
def _resource_digest(path, identity):
    # The catalog is polled by the dashboard. Rehash only changed resources.
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def package(folder, destination=None, *, entry_override=None):
    """Describe a directory package, optionally taking a byte-for-byte snapshot."""
    files = []
    content = entry_override
    for source in _files(folder):
        path = source.relative_to(folder).as_posix()
        if path == "SKILL.md" and entry_override is not None:
            continue
        target = source
        if destination is not None:
            target = destination / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        stat = target.stat()
        if path == "SKILL.md":
            entry = target.read_bytes()
            content = entry.decode("utf-8")
            digest = store.fingerprint(entry)
        else:
            identity = (
                stat.st_dev,
                stat.st_ino,
                stat.st_size,
                stat.st_mtime_ns,
                stat.st_ctime_ns,
            )
            digest = _resource_digest(target, identity)
        files.append(
            {
                "path": path,
                "sha256": digest,
                "size": stat.st_size,
                "executable": bool(stat.st_mode & 0o111),
            }
        )
    if not content or not content.strip():
        raise ValueError(f"{folder.name} 缺少有效的 SKILL.md")
    if entry_override is not None:
        raw = entry_override.encode()
        files.append(
            {
                "path": "SKILL.md",
                "sha256": store.fingerprint(raw),
                "size": len(raw),
                "executable": False,
            }
        )
    manifest = sorted(files, key=lambda f: f["path"])
    if len(manifest) == 1 and not manifest[0]["executable"]:
        version = manifest[0]["sha256"]  # Preserve existing single-file versions.
    else:
        version = store.fingerprint(json.dumps(manifest, sort_keys=True).encode())
    return {
        "schema_version": 2,
        "id": folder.name,
        "content": content,
        "files": manifest,
        "version": version,
    }


def skills():
    with LOCK:
        result = []
        for p in sorted(SKILLS.glob("*/SKILL.md")):
            if p.parent.name.startswith("."):
                continue
            try:
                result.append(package(p.parent))
            except (ValueError, OSError) as exc:
                result.append({"id": p.parent.name, "package_error": str(exc)})
        return result


def resource(key, path):
    folder = SKILLS / store.slug(key)
    for p in _files(folder):
        if p.relative_to(folder).as_posix() == path:
            return p
    raise KeyError("未找到技能包文件")


def put_skill(key, content):
    store.slug(key)
    if not isinstance(content, str) or not content.strip() or len(content) > 60000:
        raise ValueError("Skill 内容为空或过长")
    with LOCK:
        folder = SKILLS / key
        if folder.is_symlink():
            raise ValueError("Skill 目录不能是符号链接")
        folder.mkdir(parents=True, exist_ok=True)
        candidate = package(folder, entry_override=content)
        store.atomic(folder / "SKILL.md", content.encode())
        return {"id": key, "version": candidate["version"]}


def snapshot(keys, destination):
    """Make all selected packages visible together, before the task is queued."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with LOCK, tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "skills"
        stage.mkdir()
        result = [package(SKILLS / store.slug(k), stage / k) for k in keys]
        stage.rename(destination)
        return result


def publish(source, validate):
    key = store.slug(source.name)
    SKILLS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".draft-", dir=SKILLS) as tmp:
        stage = Path(tmp) / key
        result = package(source, stage)
        validate(stage)
        with LOCK:
            if os.path.lexists(SKILLS / key):
                if package(SKILLS / key)["version"] == result["version"]:
                    return result
                raise ValueError(f"Skill ID 已存在：{key}")
            stage.rename(SKILLS / key)
    return result


def workers():
    return [json.loads(p.read_text()) for p in sorted(PROFILES.glob("*.json"))]


def put_worker(key, selected, workflow=None, executor="codex"):
    store.slug(key)
    executor_for(executor)
    if not workflow:
        raise ValueError("请选择工作流")
    get_definition(workflow)
    available = {s["id"] for s in skills() if "package_error" not in s}
    if (
        not isinstance(selected, list)
        or not selected
        or any(not isinstance(s, str) or s not in available for s in selected)
    ):
        raise ValueError("请选择已存在的 skill")
    spec = {
        "schema_version": 1,
        "id": key,
        "executor": executor,
        "workflow": workflow,
        "skills": list(dict.fromkeys(selected)),
    }
    store.atomic(
        PROFILES / (key + ".json"),
        (json.dumps(spec, ensure_ascii=False, indent=2) + "\n").encode(),
    )
    return spec

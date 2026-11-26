from .codex import Session


EXECUTORS = {"codex": Session}


def executor_for(key):
    if not isinstance(key, str) or key not in EXECUTORS:
        raise ValueError(f"不支持的执行器：{key}")
    return EXECUTORS[key]

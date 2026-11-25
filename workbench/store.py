"""Local metadata store. Large immutable artifacts live next to the database."""

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get("VOID_HOME", ROOT / ".void")).resolve()
DEFAULT_SOURCE = Path.home() / "futures-data" / "data"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def uid(prefix):
    return prefix + "-" + uuid.uuid4().hex[:12]


def fingerprint(value):
    return hashlib.sha256(value).hexdigest()


def slug(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value
    ):
        raise ValueError("标识须为 1–64 位字母、数字、下划线或连字符")
    return value


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, path)


@contextmanager
def db():
    HOME.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(HOME / "workbench.sqlite", timeout=30)
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    with db() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute(
            "CREATE TABLE IF NOT EXISTS objects (kind TEXT, id TEXT, value TEXT NOT NULL, PRIMARY KEY(kind,id))"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, task TEXT,time TEXT,message TEXT)"
        )
        con.execute("CREATE INDEX IF NOT EXISTS task_events ON events(task,seq)")


def save(kind, obj):
    with db() as con:
        con.execute(
            "INSERT OR REPLACE INTO objects VALUES(?,?,?)",
            (kind, obj["id"], json.dumps(obj, ensure_ascii=False, allow_nan=False)),
        )
    return obj


def get(kind, key):
    with db() as con:
        row = con.execute(
            "SELECT value FROM objects WHERE kind=? AND id=?", (kind, key)
        ).fetchone()
    if row is None:
        raise KeyError(f"{kind}/{key}")
    return json.loads(row[0])


def items(kind):
    with db() as con:
        return [
            json.loads(r[0])
            for r in con.execute(
                "SELECT value FROM objects WHERE kind=? ORDER BY rowid DESC", (kind,)
            )
        ]


def event(task, message):
    with db() as con:
        con.execute(
            "INSERT INTO events(task,time,message) VALUES(?,?,?)",
            (task, now(), str(message)[:12000]),
        )


def events(task):
    with db() as con:
        return [
            dict(seq=n, time=t, message=m)
            for n, t, m in con.execute(
                "SELECT seq,time,message FROM events WHERE task=? ORDER BY seq", (task,)
            )
        ]


def source_root():
    try:
        return Path(get("settings", "source")["path"])
    except KeyError:
        return DEFAULT_SOURCE

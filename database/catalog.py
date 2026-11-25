"""Versioned offline market data, with a directory adapter for the Tq exports."""

import csv
import hashlib
import json
import math
import os
import shutil
import tempfile
from pathlib import Path

import duckdb
from workbench import store

CATALOG_FIELDS = (
    "exchange",
    "product",
    "symbol",
    "period",
    "source",
    "rows",
    "first_cst",
    "last_cst",
    "path",
)
PRICES = ("open", "high", "low", "close")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def catalog(root=None, period="", q="", limit=250, offset=0):
    root = Path(root or store.source_root())
    manifest = root / "覆盖清单.csv"
    rows = read_csv(manifest) if manifest.is_file() else []
    periods = sorted({r["period"] for r in rows})
    query = q.casefold()
    chosen = [
        {k: r.get(k, "") for k in CATALOG_FIELDS}
        for r in rows
        if (not period or r["period"] == period)
        and query in (r["symbol"] + " " + r["path"]).casefold()
    ]
    return {
        "files": chosen[offset : offset + limit],
        "periods": periods,
        "total": len(chosen),
    }


def safe_path(root, relative):
    path = (root / relative).resolve()
    if (
        not path.is_relative_to(root)
        or not path.is_file()
        or not path.name.endswith((".csv", ".csv.gz"))
    ):
        raise ValueError("请选择数据目录内已发布的 CSV 或 CSV.gz")
    return path


def roll_map(file, root):
    """Pin the old-contract execution price at the first open of the new contract."""
    schedule = safe_path(
        root, str(file.relative_to(root)).replace("前复权", "换月明细")
    )
    rolls = read_csv(schedule)
    mapping = {}
    cached = {}
    for r in rolls:
        time, old = r["effective_at"], r["old_symbol"]
        if r["confirmed_at"] > time or time in mapping:
            raise ValueError("换月确认时间或换月记录重复")
        if old not in cached:
            path = safe_path(
                root, str(file.parents[2].relative_to(root) / "tqsdk" / (old + ".csv"))
            )
            cached[old] = {row["dt"]: row["open"] for row in read_csv(path)}
        if time not in cached[old]:
            raise ValueError(f"{old} 缺少换月开盘价 {time}")
        mapping[time] = {**r, "old_open": float(cached[old][time])}
    return mapping


def sql_literal(s):
    return "'" + str(s).replace("'", "''") + "'"


def load_dataset(
    source_root=None,
    relative_path="",
    period=None,
    multiplier=None,
    tick_size=None,
    timezone="Asia/Shanghai",
):
    root = Path(source_root or store.source_root()).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("行情根目录不存在")
    if not relative_path:
        choices = sorted(root.glob("SHFE/au/60m/derived/v2/*前复权*.csv"))
        if not choices:
            raise ValueError("未找到沪金 60m 主连，可从文件目录选择或填写相对文件路径")
        relative_path = str(choices[-1].relative_to(root))
    file = safe_path(root, relative_path)
    parts = file.relative_to(root).parts
    period = period or (parts[2] if len(parts) >= 4 else None)
    if not period:
        raise ValueError("请指定周期 period")
    is_au = parts[:2] == ("SHFE", "au")
    multiplier = float(multiplier if multiplier is not None else (1000 if is_au else 1))
    tick_size = float(tick_size if tick_size is not None else (0.02 if is_au else 0.01))
    if not all(math.isfinite(n) and n > 0 for n in (tick_size, multiplier)):
        raise ValueError("乘数和最小价位必须为正数")
    derived = "前复权" in file.name and "derived" in parts
    rolls = roll_map(file, root) if derived else {}
    kind = "tick" if period == "tick" else "bar"
    directory = store.HOME / "datasets"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        # Stage once so hashing and conversion always read identical bytes.
        copied = Path(temp) / file.name
        with file.open("rb") as src, copied.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        with copied.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        spec = dict(
            schema_version=1,
            source_sha256=digest,
            period=period,
            kind=kind,
            timezone=timezone,
            multiplier=multiplier,
            tick_size=tick_size,
            rolls=rolls,
            path=str(file.relative_to(root)),
        )
        key = "ds-" + store.fingerprint(json.dumps(spec, sort_keys=True).encode())[:20]
        parquet = directory / (key + ".parquet")
        with duckdb.connect() as con:
            con.execute("SET TimeZone = ?", [timezone])
            con.execute(
                "CREATE TEMP TABLE feed AS SELECT * FROM read_csv(?,header=true,sample_size=-1)",
                [str(copied)],
            )
            cols = {r[0] for r in con.execute("DESCRIBE feed").fetchall()}
            required = {"dt", "symbol", "volume"} | (
                set(PRICES) if kind == "bar" else {"last_price", "id"}
            )
            if required - cols:
                raise ValueError("缺少字段 " + ", ".join(sorted(required - cols)))
            if derived and not {"raw_" + p for p in PRICES} <= cols:
                raise ValueError("主连必须包含原始成交价")
            timestamp_type = next(
                row[1]
                for row in con.execute("DESCRIBE feed").fetchall()
                if row[0] == "dt"
            )
            if timestamp_type != "DATE" and not timestamp_type.startswith("TIMESTAMP"):
                raise ValueError("dt 应为统一格式的日期或时间戳")
            checks = [
                "dt IS NULL",
                "symbol IS NULL",
                "volume < 0",
                "volume IS NULL",
                "NOT isfinite(volume::DOUBLE)",
            ]
            if kind == "tick":
                checks += [
                    "id IS NULL",
                    "last_price IS NULL",
                    "NOT isfinite(last_price::DOUBLE)",
                ]
            if kind == "bar":
                fields = ["raw_" + p if derived else p for p in PRICES]
                checks += [
                    f"{p} IS NULL OR NOT isfinite(CAST({p} AS DOUBLE))" for p in fields
                ]
                op, hi, lo, cl = fields
                checks += [f"{hi}<greatest({op},{lo},{cl}) OR {lo}>least({op},{cl})"]
            if con.execute(
                "SELECT count(*) FROM feed WHERE " + " OR ".join(checks)
            ).fetchone()[0]:
                raise ValueError("行情存在无效价格、成交量或时间")
            group = "symbol,id" if kind == "tick" else "dt"
            if con.execute(
                f"SELECT 1 FROM feed GROUP BY {group} HAVING count(*)>1 LIMIT 1"
            ).fetchone():
                raise ValueError("重复行情记录；每个 K 线数据集应为一条合约或连续序列")
            count, start, end = con.execute(
                "SELECT count(*), min(dt)::VARCHAR,max(dt)::VARCHAR FROM feed"
            ).fetchone()
            if count == 0:
                raise ValueError("数据文件为空")
            if not parquet.exists():
                out = Path(temp) / "snapshot.parquet"
                con.execute(
                    "COPY (SELECT * FROM feed ORDER BY dt"
                    + (",id" if kind == "tick" else "")
                    + ") TO "
                    + sql_literal(out)
                    + " (FORMAT PARQUET, COMPRESSION ZSTD)"
                )
                os.replace(out, parquet)
        issues = root / "缺口核对.csv"
        meta = {
            **spec,
            "id": key,
            "name": "沪金主连 · 60 分钟"
            if derived
            else file.name.split(".csv")[0] + " · " + period,
            "created_at": store.now(),
            "rows": count,
            "start": start,
            "end": end,
            "derived": derived,
            "quality": {"rows_validated": count, "roll_count": len(rolls)},
        }
        if issues.exists() and len(parts) >= 4:
            rows = [
                r
                for r in read_csv(issues)
                if r["period"] == period
                and (derived or r["symbol"] == file.name.split("_")[0].split(".csv")[0])
                and start[:10] <= r["trade_date"] <= end[:10]
            ]
            meta["quality"]["source_audit"] = {
                s: sum(r["status"] == s for r in rows)
                for s in {r["status"] for r in rows}
            }
        try:
            meta = store.get("datasets", key)
        except KeyError:
            store.save("datasets", meta)
        store.save("settings", {"id": "source", "path": str(root)})
        return meta


def snapshot(key):
    return store.HOME / "datasets" / (store.slug(key) + ".parquet")


def query(key, start=None, end=None, symbol=None, limit=500):
    store.get("datasets", key)
    terms, args = [], [str(snapshot(key))]
    for column, op, value in (
        ("dt", ">=", start),
        ("dt", "<", end),
        ("symbol", "=", symbol),
    ):
        if value:
            terms.append(column + op + "?")
            args.append(value)
    with duckdb.connect() as con:
        cur = con.execute(
            "SELECT * FROM read_parquet(?)"
            + (" WHERE " + " AND ".join(terms) if terms else "")
            + " ORDER BY dt"
            + (",id" if store.get("datasets", key)["kind"] == "tick" else "")
            + " LIMIT ?",
            [*args, max(1, min(10000, int(limit)))],
        )
        names = [r[0] for r in cur.description]
        return [dict(zip(names, row)) for row in cur.fetchall()]

"""Single-stream, next-tradable-open futures/bar simulator."""

import gzip
import json
import math
import subprocess
import sys

import duckdb
from database.catalog import snapshot
from strategy.library import compile_signal, DIR
from workbench import store


def simulate(dataset, code, params, capital, fee, slippage, start=None, end=None):
    signal = compile_signal(code)
    if not isinstance(params, dict) or not all(
        isinstance(v, (int, float, bool)) and math.isfinite(v) for v in params.values()
    ):
        raise ValueError("策略参数须为有限数值或布尔值")
    if (
        not all(math.isfinite(v) for v in (capital, fee, slippage))
        or capital <= 0
        or min(fee, slippage) < 0
    ):
        raise ValueError("初始资金须为正，费用和滑点须为非负有限数")
    if dataset["kind"] != "bar":
        raise ValueError("此引擎使用 K 线撮合，Tick 可在数据目录查询")
    factor, tick = dataset["multiplier"], dataset["tick_size"]
    with duckdb.connect() as con:
        terms, args = [], [str(snapshot(dataset["id"]))]
        for op, val in ((">=", start), ("<", end)):
            if val:
                terms.append("dt" + op + "?")
                args.append(val)
        cur = con.execute(
            "SELECT * FROM read_parquet(?)"
            + (" WHERE " + " AND ".join(terms) if terms else "")
            + " ORDER BY dt",
            args,
        )
        names = [d[0] for d in cur.description]
        data = cur.fetchall()
    if len(data) < 2:
        raise ValueError("评估区间至少需要两根 K 线")
    rolls = dataset.get("rolls", {})
    previous_symbol = None
    mark = None
    position = desired = 0
    balance = peak = capital
    drawdown = costs = adjustment = 0.0
    fills, equity, history, orders = [], [], [], []

    def fill(time, symbol, qty, raw, reason):
        nonlocal balance, costs
        friction = abs(qty) * (fee + slippage * tick * factor)
        balance -= friction
        costs += friction
        price = raw + math.copysign(slippage * tick, qty)
        fills.append(
            dict(
                time=time,
                symbol=symbol,
                qty=qty,
                price=round(price, 8),
                fee=round(abs(qty) * fee, 6),
                reason=reason,
            )
        )

    for record in data:
        row = dict(zip(names, record))
        t, sym = str(row["dt"]), row["symbol"]
        raw = {
            p: float(row[("raw_" if dataset["derived"] else "") + p])
            for p in ("open", "high", "low", "close")
        }
        tradeable = row["volume"] > 0
        if previous_symbol and previous_symbol != sym:
            roll = rolls.get(t)
            if not roll or (roll["old_symbol"], roll["new_symbol"]) != (
                previous_symbol,
                sym,
            ):
                raise ValueError(f"{t} 合约切换缺少已确认的换月记录")
            adjustment -= float(roll["new_minus_old"])
            if position:
                balance += position * (roll["old_open"] - mark) * factor
                fill(t, previous_symbol, -position, roll["old_open"], "roll_close")
            position = 0
            if desired and tradeable:
                fill(t, sym, desired, raw["open"], "roll_open")
                position = desired
        else:
            if mark is not None:
                balance += position * (raw["open"] - mark) * factor
            if desired != position and tradeable:
                fill(t, sym, desired - position, raw["open"], "signal")
                position = desired
        balance += position * (raw["close"] - raw["open"]) * factor
        peak = max(peak, balance)
        drawdown = max(drawdown, (peak - balance) / peak * 100)
        equity.append(dict(time=t, equity=round(balance, 4), position=position))
        history.append(
            dict(
                time=t,
                symbol=sym,
                volume=float(row["volume"]),
                **{k: v + adjustment for k, v in raw.items()},
            )
        )
        target = signal(history, position, params)
        if (
            type(target) not in (int, float)
            or not math.isfinite(target)
            or not float(target).is_integer()
            or abs(target) > 100000
        ):
            raise ValueError("target 必须返回有限的整数目标仓位")
        if target != desired:
            orders.append(dict(signal_bar=t, symbol=sym, target=int(target)))
        desired = int(target)
        previous_symbol, mark = sym, raw["close"]
    return dict(
        metrics=dict(
            return_pct=round((balance / capital - 1) * 100, 5),
            max_drawdown_pct=round(drawdown, 5),
            trades=len(fills),
            end_equity=round(balance, 2),
            costs=round(costs, 2),
            bars=len(data),
        ),
        equity=equity,
        fills=fills,
        orders=orders,
    )


def run(
    dataset_id,
    strategy_id="breakout",
    name=None,
    params=None,
    capital=1000000,
    fee=10,
    slippage=1,
    start=None,
    end=None,
    code=None,
    task_id=None,
):
    ds = store.get("datasets", dataset_id)
    key = store.slug(strategy_id)
    code = code if code is not None else (DIR / (key + ".py")).read_text()
    compile_signal(code)
    params = {} if params is None else params
    request = dict(
        dataset=ds,
        code=code,
        params=params,
        capital=float(capital),
        fee=float(fee),
        slippage=float(slippage),
        start=start,
        end=end,
    )
    # A strategy may consume excess CPU; the service and other sessions stay responsive.
    proc = subprocess.run(
        [sys.executable, "-m", "backtest.runner"],
        cwd=store.ROOT,
        input=json.dumps(request),
        text=True,
        capture_output=True,
        timeout=120,
    )
    if proc.returncode:
        raise ValueError(proc.stderr.strip()[-1500:] or "策略运行失败")
    result = json.loads(proc.stdout)
    rid = store.uid("run")
    info = dict(
        schema_version=1,
        id=rid,
        name=name or key,
        strategy_id=key,
        strategy_version=store.fingerprint(code.encode()),
        dataset_id=dataset_id,
        dataset_name=ds["name"],
        created_at=store.now(),
        metrics=result["metrics"],
        task_id=task_id,
        params=params,
        capital=float(capital),
        fee=float(fee),
        slippage=float(slippage),
        start=start,
        end=end,
    )
    detail = {**info, "code": code, **result}
    store.atomic(
        store.HOME / "runs" / (rid + ".json.gz"),
        gzip.compress(
            json.dumps(detail, ensure_ascii=False, allow_nan=False).encode(),
            compresslevel=3,
        ),
    )
    return store.save("runs", info)


def detail(key):
    store.get("runs", key)
    path = store.HOME / "runs" / (store.slug(key) + ".json.gz")
    with gzip.open(path, "rt") as f:
        return json.load(f)

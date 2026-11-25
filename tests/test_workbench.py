import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backtest import engine
from database import catalog
from strategy.library import compile_signal
from workbench import store

HEAD = ["dt", "symbol", "open", "high", "low", "close", "volume"]


class Contracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        home = self.root / "state"
        for ctx in (
            patch.object(store, "HOME", home),
            patch.dict(os.environ, {"VOID_HOME": str(home)}),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        store.init()

    def write(self, name, header, rows):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        return path

    def test_next_open_and_immutable_snapshot(self):
        rows = [
            [f"2024-01-0{n} 09:00:00", "EX.A", o, o + 2, o - 1, o + 1, v]
            for n, o, v in [(1, 10, 3), (2, 20, 0), (3, 30, 8)]
        ]
        p = self.write("bars.csv", HEAD, rows)
        ds = catalog.load_dataset(
            self.root, p.name, period="1d", multiplier=5, tick_size=1
        )
        code = "def target(bars, position, params):\n    return 1\n"
        r = engine.run(ds["id"], code=code, capital=1000, fee=2, slippage=1)
        detail = engine.detail(r["id"])
        self.assertEqual(1, r["metrics"]["trades"])
        self.assertEqual(998, r["metrics"]["end_equity"])
        self.assertEqual(31, detail["fills"][0]["price"])
        self.assertEqual(
            ds["id"],
            catalog.load_dataset(
                self.root, p.name, period="1d", multiplier=5, tick_size=1
            )["id"],
        )
        rows[0][5] = 12
        self.write(p.name, HEAD, rows)
        ds2 = catalog.load_dataset(
            self.root, p.name, period="1d", multiplier=5, tick_size=1
        )
        self.assertNotEqual(ds["id"], ds2["id"])
        self.assertEqual(11, catalog.query(ds["id"], limit=1)[0]["close"])

    def test_roll_uses_both_raw_opens(self):
        times = [f"2024-01-0{n} 09:00:00" for n in range(1, 4)]
        directory = "SHFE/au/60m/derived/v2/"
        adjusted = [
            [t, s, v + off, v + off + 1, v + off - 1, v + off, 10, v, v + 1, v - 1, v]
            for t, s, v, off in zip(
                times, ["SHFE.auA", "SHFE.auA", "SHFE.auB"], [10, 11, 101], [90, 90, 0]
            )
        ]
        self.write(
            directory + "test前复权.csv",
            HEAD + ["raw_open", "raw_high", "raw_low", "raw_close"],
            adjusted,
        )
        self.write(
            directory + "test换月明细.csv",
            [
                "effective_at",
                "confirmed_at",
                "old_symbol",
                "new_symbol",
                "new_minus_old",
            ],
            [[times[2], times[1], "SHFE.auA", "SHFE.auB", 90]],
        )
        self.write(
            "SHFE/au/60m/tqsdk/SHFE.auA.csv",
            HEAD,
            [[times[2], "SHFE.auA", 12, 12, 12, 12, 3]],
        )
        ds = catalog.load_dataset(self.root, directory + "test前复权.csv", multiplier=1)
        r = engine.simulate(
            ds,
            "def target(bars, position, params):\n    return int(bars[-1]['close'] < 20)",
            {},
            100,
            0,
            0,
        )
        self.assertEqual(r["metrics"]["end_equity"], 101)
        self.assertEqual([x["price"] for x in r["fills"]], [11, 12, 101])
        self.assertEqual(
            [x["reason"] for x in r["fills"]], ["signal", "roll_close", "roll_open"]
        )
        self.assertEqual(r["orders"][-1]["target"], 1)

    def test_reject_duplicates_and_unsafe_signal(self):
        row = ["2020-01-01", "A", 1, 2, 1, 1, 4]
        self.write("duplicate.csv", HEAD, [row, row])
        with self.assertRaisesRegex(ValueError, "重复"):
            catalog.load_dataset(self.root, "duplicate.csv", period="1d")
        with self.assertRaises(ValueError):
            compile_signal(
                "def target(bars, position, params):\n    return open('example')"
            )
        with self.assertRaises(ValueError):
            catalog.safe_path(self.root, "../outside.csv")


if __name__ == "__main__":
    unittest.main()

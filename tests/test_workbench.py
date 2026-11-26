import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from database import catalog
from strategy import library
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

    def test_immutable_dataset_snapshot(self):
        rows = [
            [f"2024-01-0{n} 09:00:00", "EX.A", o, o + 2, o - 1, o + 1, v]
            for n, o, v in [(1, 10, 3), (2, 20, 0), (3, 30, 8)]
        ]
        p = self.write("bars.csv", HEAD, rows)
        ds = catalog.load_dataset(
            self.root, p.name, period="1d", multiplier=5, tick_size=1
        )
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

    def test_import_roll_schedule(self):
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
        self.assertEqual(ds["quality"]["roll_count"], 1)
        self.assertEqual(next(iter(ds["rolls"].values()))["old_open"], 12)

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

    def test_strategy_definition_and_legacy_upgrade(self):
        code = "\n# implementation\ndef target(bars, position, params):\n    return position\n"
        params = [
            dict(name="size", type="integer", default=1, description="手数"),
            dict(name="weight", type="number", default=0.5, description="权重"),
            dict(name="active", type="boolean", default=False, description="启用"),
        ]
        with patch.object(library, "DIR", self.root / "strategies"):
            legacy = library.put("example", code)
            self.assertIsNone(legacy["parameters"])
            self.assertEqual(library.resolve_params(None, {"old": 0}), {"old": 0})
            spec = library.put(
                "example", code, description="目标 = position", parameters=params
            )
            self.assertEqual(library.strategies(), [spec])
            self.assertEqual(
                library.resolve_params(params, {"weight": 0}),
                {"size": 1, "weight": 0, "active": False},
            )
            for overrides in (
                {"typo": 1},
                {"size": True},
                {"size": 0.5},
                {"weight": float("inf")},
                {"active": 1},
            ):
                with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                    library.resolve_params(params, overrides)
            for invalid in (
                [params[0], params[0]],
                [{**params[0], "default": False}],
                {},
            ):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    library.put("example", code, description="规则", parameters=invalid)
            with self.assertRaises(ValueError):
                library.put("example", code, description=" ", parameters=[])
            with self.assertRaises(ValueError):
                library.put(
                    "example", "not a function", description="规则", parameters=[]
                )
            self.assertEqual(library.get("example"), spec)
            updated = library.put("example", code + "# edit\n")
            self.assertEqual(updated["parameters"], params)
            self.assertEqual(updated["description"], spec["description"])
            self.assertNotEqual(updated["version"], spec["version"])
            self.assertEqual(library.get("example"), updated)

    def test_hand_edited_parameter_error_can_be_corrected(self):
        code = 'def target(bars, position, params):\n    return params["手数"]\n'
        with patch.object(library, "DIR", self.root):
            (self.root / "manual.py").write_text(
                '"目标 = 手数"\nPARAMETERS = missing\n\n' + code
            )
            entry = library.strategies()[0]
            self.assertIn("definition_error", entry)
            self.assertEqual(entry["code"], code)
            with self.assertRaises(ValueError):
                library.get("manual")
            param = {
                "name": "手数",
                "type": "integer",
                "default": 1,
                "description": "目标手数",
            }
            saved = library.put(
                "manual", code, description=entry["description"], parameters=[param]
            )
            self.assertEqual(library.strategies(), [saved])

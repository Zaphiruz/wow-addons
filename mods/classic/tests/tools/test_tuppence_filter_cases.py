"""Tests for tools/tuppence_filter_cases.py and the case file it writes.
Run: python -m unittest discover -s mods/classic/tests/tools"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]  # mods/classic
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import tuppence_filter_cases  # noqa: E402
from test_tuppence_export import SCHEMA, check  # noqa: E402

CASES = ROOT / "data" / "tuppence_filter_cases.json"


def by_typed(cases, typed):
    found = [c for c in cases if c.get("typed") == typed]
    assert len(found) == 1, f"{len(found)} cases typed {typed!r}"
    return found[0]


class FilterCasesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = tuppence_filter_cases.build()
        cls.saved = json.loads(CASES.read_text(encoding="utf-8"))

    def test_the_file_in_the_repository_is_what_the_addon_gives_today(self):
        self.assertEqual(CASES.read_text(encoding="utf-8"), tuppence_filter_cases.text_of(self.made),
                         "run python mods/classic/tools/tuppence_filter_cases.py and commit the file")

    def test_it_says_what_it_is(self):
        made = self.made
        self.assertEqual((made["format"], made["filterVersion"]), ("tuppence-filter-cases", 1))
        self.assertEqual((made["game"], made["realm"]), ("era", "Whitemane"))
        self.assertIsInstance(made["about"], list)

    def test_its_data_is_an_export_that_fits_the_schema(self):
        export = self.made["export"]
        check(export, SCHEMA)
        self.assertEqual([(r["game"], r["realm"]) for r in export["realms"]], [("era", "Whitemane")])
        realm = export["realms"][0]
        self.assertEqual(len(realm["items"]), 14)
        self.assertLessEqual(len(realm["items"]), 16, "every row must fit in the window, where the rows are read from")
        houses = {}
        for price in realm["prices"]:
            houses.setdefault((price["id"], price["suffix"]), set()).add(price["house"])
        self.assertIn({"H"}, houses.values(), "an item at one house")
        self.assertIn({"H", "A", "S"}, houses.values(), "and one at all three")
        self.assertTrue(any(p["quantity"] is None for p in realm["prices"]), "a quantity that wasn't counted")
        self.assertTrue(any(i["name"] is None and i["classId"] is not None for i in realm["items"]), "a nameless item")
        self.assertTrue(any(i["name"] is not None and i["classId"] is None for i in realm["items"]), "an item with no class")
        self.assertTrue(any(p["from"] == "quick" for p in realm["prices"]) and realm["gone"], "a quick scan's marks")
        self.assertTrue(export["favourites"] and export["watch"] and len(export["groups"]) == 2 and export["queries"])
        self.assertIsNone(export["addonVersion"], "no version, so a release doesn't change the file")

    def test_every_filter_in_it_fits_the_schema(self):
        count = 0
        for case in self.made["typed"] + self.made["rows"]:
            for f in case["filters"]:
                check(f, SCHEMA["$defs"]["filter"], f"filter of {case.get('typed')!r}")
                count += 1
        self.assertGreater(count, 80)

    def test_typed_cases_cover_the_grammar(self):
        typed = self.made["typed"]
        self.assertGreater(len(typed), 55)
        for case in typed:
            self.assertEqual(sorted(case), ["errors", "filters", "searchText", "typed"])
        self.assertEqual(by_typed(typed, "price@horde:1g-5g")["filters"], [
            {"kind": "number", "field": "price", "op": "range", "value": 10000, "to": 50000, "at": "H", "not": False}])
        self.assertEqual(by_typed(typed, "spread>.25")["filters"], by_typed(typed, "spread>25%")["filters"])
        self.assertEqual(by_typed(typed, "spread>.25")["filters"][0]["field"], "spreadPercent")
        self.assertEqual(by_typed(typed, "not watch")["filters"], [
            {"kind": "list", "list": "watch", "group": None, "not": True}])
        self.assertEqual(by_typed(typed, 'group:"alchemy mats"')["filters"], [
            {"kind": "list", "list": "group", "group": "Alchemy mats", "not": False}])
        self.assertEqual([(f["classId"], f["subClassId"]) for f in by_typed(typed, "cloth")["filters"]], [(4, 1), (7, 5)],
                         "a word that names two sub-classes gives both")
        linen = by_typed(typed, "qty<500 -herb linen")
        self.assertEqual((len(linen["filters"]), linen["searchText"], linen["errors"]), (2, "linen", []))
        refused = by_typed(typed, "price<5")
        self.assertEqual((refused["filters"], refused["searchText"], len(refused["errors"])), ([], "price<5", 1))
        self.assertIn("a price needs its coins", refused["errors"][0])
        self.assertGreaterEqual(sum(1 for c in typed if c["errors"]), 10)

    def test_row_cases_give_the_rows_the_addon_shows(self):
        rows = self.made["rows"]
        self.assertGreater(len(rows), 60)
        items = {(i["id"], i["suffix"]) for i in self.made["export"]["realms"][0]["items"]}
        for case in rows:
            self.assertEqual(sorted(case), ["expectedRows", "filters", "searchText", "sort", "typed"])
            self.assertIn(case["sort"]["column"], ("name", "H", "A", "S", "spread", "spreadPercent"))
            self.assertIsInstance(case["sort"]["descending"], bool)
            shown = [tuple(r) for r in case["expectedRows"]]
            self.assertEqual(len(shown), len(set(shown)), "no row twice")
            self.assertTrue(set(shown) <= items, "only items of the data set")
        self.assertTrue(any(not c["expectedRows"] for c in rows), "a case that shows nothing")
        self.assertTrue(any(c["searchText"] for c in rows), "a case with a search")
        self.assertEqual({c["sort"]["column"] for c in rows}, {"name", "H", "A", "S", "spread", "spreadPercent"})

    def test_rows_worked_out_by_hand_agree(self):
        """Not taken from the addon: each list was worked out from the data set."""
        rows = [c for c in self.made["rows"] if c["sort"] == {"column": "name", "descending": False} and not c["searchText"]]
        want = {
            "": [[12360, 0], [9778, 845], [9778, 589], [13463, 0], [13447, 0], [60001, 0], [2589, 0], [4338, 0],
                 [31337, 0], [13478, 0], [14047, 0], [10002, 0], [12359, 0], [19019, 0]],
            "fav": [[9778, 845], [2589, 0], [31337, 0]],
            "houses:3": [[13463, 0], [2589, 0]],
            "-spread>=0c": [[9778, 589], [4338, 0], [13478, 0], [19019, 0]],
            "qty@alliance<100": [[12360, 0], [9778, 589], [13447, 0], [60001, 0], [12359, 0], [19019, 0]],
            "fav watch": [[12360, 0], [9778, 845], [13463, 0], [60001, 0], [2589, 0], [31337, 0]],
            "uncommon quality>=rare": [],
            "name:item": [[60001, 0]],
        }
        for typed, expected in want.items():
            self.assertEqual(by_typed(rows, typed)["expectedRows"], expected, typed)

    def test_the_command_checks_the_file(self):
        import io
        said = io.StringIO()
        self.assertEqual(tuppence_filter_cases.main(["--check"], out=said), 0, said.getvalue())


if __name__ == "__main__":
    unittest.main()

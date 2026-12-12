"""Tests for tools/tuppence_export.py. Run: python -m unittest discover -s mods/classic/tests/tools"""
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]  # mods/classic
sys.path.insert(0, str(ROOT / "tools"))
import tuppence_export  # noqa: E402

SCHEMA = json.loads((ROOT / "data" / "tuppence_export.schema.json").read_text(encoding="utf-8"))
NOW = 1797087600

# A saved file as the game writes one. Horde: a whole scan, with two items a
# quick scan has read since. Alliance: a scan from before quantities were
# counted. Shared: quick scans only. The Forever realm has no name.
SAVED = r'''
TuppenceDB = {
["v"] = 2,
["addon"] = "0.4.1",
["debug"] = false,
["kinds"] = {
["era"] = {
["i"] = {
[2589] = 7005,
[9778] = 4006,
[13463] = 7009,
[13478] = 9006,
[77777] = -3,
[77] = "y",
["x"] = 5,
},
["c"] = {
[7] = "Trade Goods",
[4] = "Armor",
[9] = "Recipe",
},
["s"] = {
[7005] = "Cloth",
[4006] = "Shields",
[7009] = 12,
},
},
["forever"] = "junk",
},
["fav"] = {
[2589] = true,
["9778:845"] = true,
[424242] = true,
[999] = false,
},
["watch"] = {
[13463] = true,
},
["groups"] = {
{
["name"] = "Alchemy mats",
["items"] = {
[13463] = true,
[2589] = true,
},
}, -- [1]
{
["name"] = "Empty \"one\"",
["items"] = {
},
}, -- [2]
},
["sets"] = {
{
["name"] = "Cheap herbs",
["filters"] = {
{
["k"] = "cat",
["class"] = 7,
["sub"] = 9,
}, -- [1]
{
["k"] = "num",
["f"] = "price",
["op"] = "<",
["v"] = 5000,
["at"] = "H",
}, -- [2]
{
["k"] = "banana",
}, -- [3]
},
}, -- [1]
{
["name"] = "Watched",
["filters"] = {
{
["k"] = "list",
["list"] = "watch",
}, -- [1]
{
["k"] = "num",
["f"] = "price",
["op"] = "~",
["v"] = 5,
}, -- [2]
},
}, -- [2]
},
["window"] = {
["sort"] = {
},
["filters"] = {
{
["k"] = "num",
["f"] = "houses",
["op"] = ">=",
["v"] = 2,
}, -- [1]
{
["k"] = "cat",
["class"] = 4,
["no"] = true,
}, -- [2]
{
["k"] = "list",
["list"] = "fav",
}, -- [3]
{
["k"] = "list",
["list"] = "g:Alchemy mats",
["no"] = true,
}, -- [4]
{
["k"] = "house",
["m"] = "S",
}, -- [5]
{
["k"] = "name",
["text"] = "cloth",
}, -- [6]
{
["k"] = "num",
["f"] = "qty",
["op"] = "range",
["v"] = 10,
["v2"] = 500,
["at"] = "sum",
}, -- [7]
{
["k"] = "num",
["f"] = "pct",
["op"] = ">",
["v"] = 25,
}, -- [8]
{
["k"] = "num",
["f"] = "quality",
["op"] = "=",
["v"] = 3,
}, -- [9]
{
["k"] = "num",
["f"] = "spread",
["op"] = ">=",
["v"] = 500,
["at"] = "H",
}, -- [10]
{
["k"] = "num",
["f"] = "price",
["op"] = "range",
["v"] = 100,
}, -- [11]
{
["k"] = "house",
["m"] = "X",
}, -- [12]
},
},
["realms"] = {
["era|Whitemane"] = {
["names"] = {
[2589] = "1Linen Cloth",
[13463] = "1Dreamfoil",
["9778:845"] = "2Bandit Buckler of the Bear",
[19019] = "5Thunderfury",
[14047] = "1Runecloth",
},
["H"] = {
["at"] = 1797000000,
["n"] = 5120,
["qat"] = 1797080000,
["w"] = {
[2589] = 26,
[14047] = 310,
[13463] = 2900,
["9778:845"] = 4800,
["14047:0"] = 311,
[5] = "x",
["junk"] = 4,
[555] = 0,
},
["wq"] = {
[2589] = 7000,
[14047] = -3,
},
["g"] = {
[14047] = 1797080000,
["9778:589"] = 1797070000,
[2589] = 1797080000,
[5] = "soon",
["junk"] = 1797080000,
},
["p"] = {
[2589] = 24,
[13463] = 3000,
["9778:845"] = 5000,
[77777] = 12,
},
["q"] = {
[2589] = 6930,
[13463] = 300,
["9778:845"] = 1,
},
["t"] = {
[2589] = 1797080000,
[77777] = 1797079000,
[13463] = "soon",
},
},
["A"] = {
["at"] = 1796990000,
["n"] = 40,
["p"] = {
[2589] = 31,
[13463] = "dear",
[0] = 5,
["junk"] = 5,
[555] = 0,
},
},
["S"] = {
["at"] = 0,
["n"] = 0,
["qat"] = 1797085000,
["p"] = {
[13463] = 4500,
},
["q"] = {
[13463] = 40,
},
["t"] = {
[13463] = 1797085000,
},
["g"] = {
[2589] = 1797085000,
},
["w"] = {
[13463] = 4400,
},
},
["seq"] = 7,
["ledger"] = {
{
["n"] = 3,
["at"] = 1797086000,
["left"] = 29.5,
["k"] = "sold",
["m"] = "H",
["who"] = "Horde Auction House",
["i"] = 2589,
["name"] = "Linen Cloth",
["c"] = 20,
["p"] = 500,
["b"] = 500,
["d"] = 30,
["f"] = 25,
}, -- [1]
{
["n"] = 4,
["at"] = 1797086000,
["left"] = 29.75,
["k"] = "bought",
["who"] = "Blackwater Auction House",
["i"] = "9778:845",
["name"] = "Bandit Buckler of the Bear",
["c"] = 1,
["p"] = 5000,
["b"] = 6000,
["d"] = 99,
}, -- [2]
{
["n"] = 5,
["at"] = 1797086100,
["left"] = 31,
["k"] = "expired",
["m"] = "A",
["who"] = "Alliance Auction House",
["i"] = 13463,
["name"] = "Dreamfoil",
["c"] = 3,
["p"] = 77,
}, -- [3]
{
["n"] = 7,
["at"] = 1797086200,
["k"] = "cancelled",
["m"] = "X",
["name"] = "Thorium Bar",
}, -- [4]
{
["n"] = 11,
["at"] = 1797086150,
["k"] = "stolen",
}, -- [5]
{
["at"] = 1797086150,
["k"] = "sold",
}, -- [6]
"junk", -- [7]
{
["n"] = 6,
["at"] = 1797086150,
["left"] = "x",
["k"] = "expired",
["name"] = 5,
["c"] = -2,
}, -- [8]
{
["n"] = 0,
["at"] = 1797086150,
["k"] = "sold",
}, -- [9]
{
["n"] = 8,
["at"] = -5,
["k"] = "sold",
}, -- [10]
{
["n"] = 9,
["k"] = "sold",
}, -- [11]
{
["n"] = 10,
["at"] = 1797086300,
["k"] = "bought",
["name"] = "",
["p"] = -4,
["b"] = 6000,
}, -- [12]
},
},
["forever|"] = {
["names"] = {
[2589] = "1Linen Cloth",
},
["H"] = {
["at"] = 1797001000,
["n"] = 20,
["p"] = {
[2589] = 20,
},
["q"] = {
[2589] = 20,
},
},
["A"] = "gone",
},
["era|Empty"] = {
["names"] = {
},
["ledger"] = {
{
["n"] = 1,
["at"] = 1797000500,
["left"] = 30,
["k"] = "sold",
["name"] = "Runecloth",
["p"] = 300,
["b"] = 300,
["d"] = 3,
["f"] = 15,
}, -- [1]
},
["H"] = {
["at"] = 1797000000,
["n"] = 3,
["p"] = "none",
},
},
["era|Odd"] = "x",
["retail|Elsewhere"] = {
["names"] = {
},
["ledger"] = {
{
["n"] = 1,
["at"] = 1797000600,
["k"] = "sold",
["name"] = "Runecloth",
}, -- [1]
},
["H"] = {
["at"] = 1797000000,
["n"] = 1,
["p"] = {
[2589] = 24,
},
},
},
["nobar"] = {
["ledger"] = {
{
["n"] = 1,
["at"] = 1797000600,
["k"] = "sold",
["name"] = "Runecloth",
}, -- [1]
},
["H"] = {
["at"] = 1797000000,
["n"] = 1,
["p"] = {
[2589] = 24,
},
},
},
["junk"] = 5,
},
}
'''


def check(value, schema, where="export", strict=True):
    """A small JSON Schema check, for the parts of the standard the schema
    uses. strict also refuses a field the schema doesn't name, which the
    schema itself allows: the export must not grow fields nobody described."""
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[1]
        check(value, SCHEMA["$defs"][name], where, strict)
    if "oneOf" in schema:
        fits = 0
        for option in schema["oneOf"]:
            try:
                check(value, option, where, strict)
                fits += 1
            except AssertionError:
                pass
        assert fits == 1, f"{where}: fits {fits} of the choices, not one: {value!r}"
    if "const" in schema:
        assert value == schema["const"] and type(value) is type(schema["const"]), f"{where}: {value!r} is not {schema['const']!r}"
    if "enum" in schema:
        assert value in schema["enum"], f"{where}: {value!r} is not one of {schema['enum']}"
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        is_kind = {
            "object": isinstance(value, dict), "array": isinstance(value, list), "string": isinstance(value, str),
            "boolean": isinstance(value, bool), "null": value is None,
            "integer": isinstance(value, int) and not isinstance(value, bool),
            "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        }
        assert any(is_kind[k] for k in kinds), f"{where}: {value!r} is not {schema['type']}"
    if "minimum" in schema and isinstance(value, (int, float)) and not isinstance(value, bool):
        assert value >= schema["minimum"], f"{where}: {value!r} is under {schema['minimum']}"
    if isinstance(value, dict) and ("properties" in schema or "required" in schema):
        for key in schema.get("required", []):
            assert key in value, f"{where}: no {key}"
        for key, inner in value.items():
            if key in schema.get("properties", {}):
                check(inner, schema["properties"][key], f"{where}.{key}", strict)
            else:
                assert not strict, f"{where}: {key} isn't in the schema"
    if isinstance(value, list) and "items" in schema:
        for i, inner in enumerate(value):
            check(inner, schema["items"], f"{where}[{i}]", strict)


def export(text=SAVED, **options):
    return tuppence_export.export(tuppence_export.read_saved_text(text), NOW, **options)


def realm(out, game, name):
    return next(r for r in out["realms"] if r["game"] == game and r["realm"] == name)


def rows(r, house=None):
    return {(p["id"], p["suffix"], p["house"]): p for p in r["prices"] if house in (None, p["house"])}


class SchemaTest(unittest.TestCase):
    def test_the_export_fits_the_schema_and_has_no_field_the_schema_leaves_out(self):
        check(export(), SCHEMA)

    def test_an_export_of_the_lists_alone_fits_too(self):
        check(export(lists_only=True), SCHEMA)

    def test_what_is_written_to_a_file_fits_once_read_back(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = pathlib.Path(folder) / "Tuppence.lua", pathlib.Path(folder) / "out.json"
            source.write_text(SAVED, encoding="utf-8")
            os.utime(source, (NOW - 500, NOW - 500))
            said = io.StringIO()
            code = tuppence_export.main([str(source), "-o", str(target)], out=said, now=NOW)
            self.assertEqual(code, 0, said.getvalue())
            written = json.loads(target.read_text(encoding="utf-8"))
            check(written, SCHEMA)
            self.assertEqual(written["exportedAt"], NOW)
            self.assertEqual(written["savedAt"], NOW - 500)
            self.assertNotIn(folder.replace("\\", "/").rsplit("/", 1)[1], target.read_text(encoding="utf-8"),
                             "where the saved file was is no part of the export")
            self.assertIn("7 prices in 2 realms", said.getvalue())
            self.assertIn("7 sales and purchases", said.getvalue())

    def test_the_check_itself_notices_a_broken_export(self):
        out = export()
        del out["realms"][0]["prices"][0]["at"]
        with self.assertRaises(AssertionError):
            check(out, SCHEMA)
        out = export()
        out["realms"][0]["prices"][0]["price"] = "24"
        with self.assertRaises(AssertionError):
            check(out, SCHEMA)
        out = export()
        out["filtersInUse"][0]["kind"] = "banana"
        with self.assertRaises(AssertionError):
            check(out, SCHEMA)
        out = export()
        out["extra"] = 1
        with self.assertRaises(AssertionError):
            check(out, SCHEMA)
        check(out, SCHEMA, strict=False)     # the schema itself lets a new field by

    def test_the_schema_names_every_part_it_points_to(self):
        text = json.dumps(SCHEMA)
        for name in SCHEMA["$defs"]:
            self.assertIn(f'"#/$defs/{name}"', text, f"{name} is defined and used")
        self.assertEqual(SCHEMA["properties"]["version"]["const"], tuppence_export.VERSION)

    def test_an_export_from_before_the_later_fields_still_fits(self):
        out = export()
        for name in ("addonVersion", "filterVersion", "ledger"):
            del out[name]
        for r in out["realms"]:
            del r["categories"], r["gone"], r["earlier"]
            for i in r["items"]:
                del i["classId"], i["subClassId"]
        check(out, SCHEMA)


class PricesTest(unittest.TestCase):
    def setUp(self):
        self.out = export()
        self.era = realm(self.out, "era", "Whitemane")

    def test_the_top_says_what_the_file_is(self):
        out = self.out
        self.assertEqual((out["format"], out["version"], out["exportedAt"], out["dataVersion"]),
                         ("tuppence-export", 1, NOW, 2))
        self.assertEqual((out["addonVersion"], out["filterVersion"]), ("0.4.1", 1))
        self.assertIsNone(out["savedAt"], "not known without the file")

    def test_realms_are_split_into_game_and_name_and_ones_without_prices_are_left_out(self):
        self.assertEqual([(r["game"], r["realm"]) for r in self.out["realms"]], [("era", "Whitemane"), ("forever", "")])

    def test_every_price_has_the_time_it_was_read(self):
        got = rows(self.era)
        self.assertEqual(got[(2589, 0, "H")], {"id": 2589, "suffix": 0, "house": "H", "price": 24, "quantity": 6930,
                                                "at": 1797080000, "from": "quick"})
        self.assertEqual(got[(77777, 0, "H")]["at"], 1797079000, "each quick-scanned item has its own time")
        self.assertEqual(got[(9778, 845, "H")], {"id": 9778, "suffix": 845, "house": "H", "price": 5000, "quantity": 1,
                                                  "at": 1797000000, "from": "scan"})
        self.assertEqual((got[(13463, 0, "H")]["at"], got[(13463, 0, "H")]["from"]), (1797000000, "scan"),
                         "a time that is no number is passed over")
        self.assertEqual((got[(13463, 0, "S")]["at"], got[(13463, 0, "S")]["from"]), (1797085000, "quick"))

    def test_a_price_from_before_quantities_were_counted_has_none(self):
        self.assertEqual(rows(self.era)[(2589, 0, "A")], {"id": 2589, "suffix": 0, "house": "A", "price": 31,
                                                           "quantity": None, "at": 1796990000, "from": "scan"})
        self.assertIsNone(rows(self.era)[(77777, 0, "H")]["quantity"], "nor one the scan didn't count")

    def test_prices_that_make_no_sense_are_left_out(self):
        self.assertEqual(sorted(rows(self.era, "A")), [(2589, 0, "A")])
        self.assertEqual(len(self.era["prices"]), 6)

    def test_rows_come_in_a_fixed_order(self):
        self.assertEqual([(p["id"], p["suffix"], p["house"]) for p in self.era["prices"]],
                         [(2589, 0, "H"), (2589, 0, "A"), (9778, 845, "H"), (13463, 0, "H"), (13463, 0, "S"),
                          (77777, 0, "H")])

    def test_each_house_says_when_it_was_read(self):
        houses = {h["house"]: h for h in self.era["houses"]}
        self.assertEqual(houses["H"], {"house": "H", "scannedAt": 1797000000, "quickAt": 1797080000, "lots": 5120, "items": 4})
        self.assertEqual(houses["A"], {"house": "A", "scannedAt": 1796990000, "quickAt": None, "lots": 40, "items": 1})
        self.assertEqual(houses["S"], {"house": "S", "scannedAt": None, "quickAt": 1797085000, "lots": 0, "items": 1},
                         "a house that has only had quick scans was never read in full")
        self.assertEqual([h["house"] for h in self.era["houses"]], ["H", "A", "S"])
        self.assertEqual([h["house"] for h in realm(self.out, "forever", "")["houses"]], ["H"], "a broken house is left out")

    def test_a_long_list_comes_in_order_of_item_number_then_suffix(self):
        numbers = [((n * 7919) % 500) + 1 for n in range(60)]
        lines = "".join(f"[{n}] = {n + 5},\n" for n in numbers) + "".join(f'["{n}:{s}"] = 9,\n' for n in (40, 7) for s in (12, -3))
        out = export('TuppenceDB = {\n["realms"] = {\n["era|Whitemane"] = {\n["H"] = {\n["at"] = 100,\n["p"] = {\n' + lines
                     + '},\n},\n["A"] = {\n["at"] = 90,\n["p"] = {\n' + lines + "},\n},\n},\n},\n}\n")
        check(out, SCHEMA)
        r = out["realms"][0]
        want = sorted([(n, 0) for n in numbers] + [(40, 12), (40, -3), (7, 12), (7, -3)])
        self.assertEqual([(i["id"], i["suffix"]) for i in r["items"]], want)
        self.assertEqual([(p["id"], p["suffix"], p["house"]) for p in r["prices"]],
                         [(n, s, h) for n, s in want for h in ("H", "A")])
        self.assertEqual(r["houses"][0]["lots"], 0, "a house with no count of lots has none")

    def test_priced_items_are_listed_once_with_their_names(self):
        self.assertEqual(self.era["items"], [
            {"id": 2589, "suffix": 0, "name": "Linen Cloth", "quality": 1, "classId": 7, "subClassId": 5},
            {"id": 9778, "suffix": 845, "name": "Bandit Buckler of the Bear", "quality": 2, "classId": 4, "subClassId": 6},
            {"id": 13463, "suffix": 0, "name": "Dreamfoil", "quality": 1, "classId": 7, "subClassId": 9},
            {"id": 77777, "suffix": 0, "name": None, "quality": None, "classId": None, "subClassId": None},
        ])

    def test_the_categories_of_the_priced_items_come_with_their_names(self):
        self.assertEqual(self.era["categories"], [
            {"classId": 4, "name": "Armor", "subClasses": [{"subClassId": 6, "name": "Shields"}]},
            {"classId": 7, "name": "Trade Goods", "subClasses": [{"subClassId": 5, "name": "Cloth"},
                                                                 {"subClassId": 9, "name": None}]},
        ], "not the category of an item with no price, and no name that isn't text")

    def test_a_game_with_no_saved_categories_has_none(self):
        forever = realm(self.out, "forever", "")
        self.assertEqual(forever["categories"], [])
        self.assertEqual(forever["items"], [{"id": 2589, "suffix": 0, "name": "Linen Cloth", "quality": 1,
                                             "classId": None, "subClassId": None}],
                         "Classic Era's categories aren't Forever's")
        self.assertEqual(forever["gone"], [])

    def test_class_zero_and_sub_class_zero_are_categories_too(self):
        out = export('TuppenceDB = {\n["kinds"] = {\n["forever"] = {\n["i"] = {\n[13447] = 2,\n[6948] = 15000,\n[5] = 1.5,\n},\n'
                     '["c"] = {\n[0] = "Consumable",\n[15] = 3,\n},\n["s"] = {\n[2] = "Elixir",\n[15000] = "Junk",\n},\n},\n},\n'
                     '["realms"] = {\n["forever|"] = {\n["H"] = {\n["at"] = 100,\n["p"] = {\n[13447] = 9,\n[6948] = 1,\n[5] = 1,\n},\n},\n},\n},\n}\n')
        check(out, SCHEMA)
        r = out["realms"][0]
        self.assertEqual([(i["id"], i["classId"], i["subClassId"]) for i in r["items"]],
                         [(5, None, None), (6948, 15, 0), (13447, 0, 2)])
        self.assertEqual(r["categories"], [
            {"classId": 0, "name": "Consumable", "subClasses": [{"subClassId": 2, "name": "Elixir"}]},
            {"classId": 15, "name": None, "subClasses": [{"subClassId": 0, "name": "Junk"}]},
        ])

    def test_the_whole_scans_reading_of_what_a_quick_scan_replaced(self):
        self.assertEqual(self.era["earlier"], [
            {"id": 2589, "suffix": 0, "house": "H", "price": 26, "quantity": 7000, "at": 1797000000, "from": "scan"},
            {"id": 14047, "suffix": 0, "house": "H", "price": 310, "quantity": None, "at": 1797000000, "from": "scan"},
        ], "in order; none for a house that was never read whole, nor a price that makes no sense")
        # A reading is named by (house, id, suffix, at): no earlier row has the name of a price row or of another.
        prices = {(p["house"], p["id"], p["suffix"], p["at"]) for p in self.era["prices"]}
        self.assertIn(("H", 13463, 0, 1797000000), prices, "a price the whole scan read, whatever the saved file says of it")
        self.assertIn(("H", 9778, 845, 1797000000), prices)
        names = [(e["house"], e["id"], e["suffix"], e["at"]) for e in self.era["earlier"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertFalse(prices & set(names))
        self.assertEqual(realm(self.out, "forever", "")["earlier"], [])

    def test_an_earlier_row_never_has_a_price_rows_name(self):
        def earlier(quick):
            out = export('TuppenceDB = {\n["realms"] = {\n["era|Whitemane"] = {\n["H"] = {\n["at"] = 100,\n["p"] = {\n'
                         '[2589] = 24,\n[4338] = 5,\n},\n["t"] = {\n[2589] = %d,\n},\n["w"] = {\n[2589] = 20,\n'
                         '[4338] = 4,\n["4338:0"] = 3,\n[13463] = 7,\n["13463:0"] = 8,\n},\n},\n},\n},\n}\n' % quick)
            check(out, SCHEMA)
            return [(e["id"], e["price"], e["at"]) for e in out["realms"][0]["earlier"]]
        self.assertEqual(earlier(200), [(2589, 20, 100), (13463, 7, 100)],
                         "not the one the whole scan still prices; of two saved for one item, the same one each time")
        self.assertEqual(earlier(100), [(13463, 7, 100)], "nor one whose quick scan was in the whole scan's own second")

    def test_the_players_own_sales_and_purchases(self):
        rows = self.out["ledger"]
        self.assertEqual([(r["game"], r["realm"], r["n"]) for r in rows],
                         [("era", "Empty", 1), ("era", "Whitemane", 3), ("era", "Whitemane", 4), ("era", "Whitemane", 5),
                          ("era", "Whitemane", 6), ("era", "Whitemane", 7), ("era", "Whitemane", 10)],
                         "by game, realm and number; a realm with no prices still has its ledger; rows that are none are left out")
        self.assertEqual(rows[1], {
            "n": 3, "game": "era", "realm": "Whitemane", "kind": "sold", "house": "H", "sender": "Horde Auction House",
            "id": 2589, "suffix": 0, "name": "Linen Cloth", "quantity": 20, "price": 500, "buyout": 500, "deposit": 30,
            "fee": 25, "readAt": 1797086000, "daysLeft": 29.5, "sentAt": 1797086000 - 43200})
        self.assertEqual(rows[2], {
            "n": 4, "game": "era", "realm": "Whitemane", "kind": "bought", "house": None,
            "sender": "Blackwater Auction House", "id": 9778, "suffix": 845, "name": "Bandit Buckler of the Bear",
            "quantity": 1, "price": 5000, "buyout": 6000, "deposit": None, "fee": None, "readAt": 1797086000,
            "daysLeft": 29.75, "sentAt": 1797086000 - 21600}, "a purchase has no deposit or cut, whatever was saved")
        self.assertEqual((rows[3]["kind"], rows[3]["price"], rows[3]["buyout"], rows[3]["house"], rows[3]["sentAt"]),
                         ("expired", None, None, "A", None), "no price for one that ran out; no guess from 31 days left")
        self.assertEqual(rows[4], {
            "n": 6, "game": "era", "realm": "Whitemane", "kind": "expired", "house": None, "sender": None,
            "id": None, "suffix": None, "name": None, "quantity": None, "price": None, "buyout": None,
            "deposit": None, "fee": None, "readAt": 1797086150, "daysLeft": None, "sentAt": None},
            "a name, a count and days that make no sense are nothing")
        self.assertEqual((rows[6]["name"], rows[6]["price"], rows[6]["buyout"]), (None, None, 6000), "nor a price below nothing")
        self.assertEqual(rows[5], {
            "n": 7, "game": "era", "realm": "Whitemane", "kind": "cancelled", "house": None, "sender": None,
            "id": None, "suffix": None, "name": "Thorium Bar", "quantity": None, "price": None, "buyout": None,
            "deposit": None, "fee": None, "readAt": 1797086200, "daysLeft": None, "sentAt": None})
        self.assertEqual(rows[0]["sentAt"], 1797000500, "a letter with all 30 days left was sent just then")

    def test_items_a_quick_scan_looked_for_and_did_not_find(self):
        self.assertEqual(self.era["gone"], [
            {"id": 2589, "suffix": 0, "house": "S", "at": 1797085000, "name": "Linen Cloth"},
            {"id": 9778, "suffix": 589, "house": "H", "at": 1797070000, "name": None},
            {"id": 14047, "suffix": 0, "house": "H", "at": 1797080000, "name": "Runecloth"},
        ], "in order, and not an item that has a price at that house")


class ListsTest(unittest.TestCase):
    def setUp(self):
        self.out = export()

    def test_favourites_and_the_watch_list(self):
        self.assertEqual(self.out["favourites"], [
            {"id": 2589, "suffix": 0, "name": "Linen Cloth"},
            {"id": 9778, "suffix": 845, "name": "Bandit Buckler of the Bear"},
            {"id": 424242, "suffix": 0, "name": None},
        ])
        self.assertEqual(self.out["watch"], [{"id": 13463, "suffix": 0, "name": "Dreamfoil"}])

    def test_groups_keep_their_order_and_their_names_as_typed(self):
        self.assertEqual(self.out["groups"], [
            {"name": "Alchemy mats", "items": [{"id": 2589, "suffix": 0, "name": "Linen Cloth"},
                                               {"id": 13463, "suffix": 0, "name": "Dreamfoil"}]},
            {"name": 'Empty "one"', "items": []},
        ])

    def test_saved_filters_are_queries_and_one_that_makes_no_sense_is_dropped(self):
        self.assertEqual(self.out["queries"], [{"name": "Cheap herbs", "filters": [
            {"kind": "category", "classId": 7, "subClassId": 9, "not": False},
            {"kind": "number", "field": "price", "op": "<", "value": 5000, "to": None, "at": "H", "not": False},
        ]}, {"name": "Watched", "filters": [
            {"kind": "list", "list": "watch", "group": None, "not": False},
        ]}])

    def test_every_kind_of_filter_in_use(self):
        self.assertEqual(self.out["filtersInUse"], [
            {"kind": "number", "field": "houses", "op": ">=", "value": 2, "to": None, "at": None, "not": False},
            {"kind": "category", "classId": 4, "subClassId": None, "not": True},
            {"kind": "list", "list": "favourites", "group": None, "not": False},
            {"kind": "list", "list": "group", "group": "Alchemy mats", "not": True},
            {"kind": "house", "house": "S", "not": False},
            {"kind": "name", "text": "cloth", "not": False},
            {"kind": "number", "field": "quantity", "op": "range", "value": 10, "to": 500, "at": "sum", "not": False},
            {"kind": "number", "field": "spreadPercent", "op": ">", "value": 25, "to": None, "at": None, "not": False},
            {"kind": "number", "field": "quality", "op": "=", "value": 3, "to": None, "at": None, "not": False},
            {"kind": "number", "field": "spread", "op": ">=", "value": 500, "to": None, "at": None, "not": False},
        ])

    def test_a_price_or_quantity_filter_with_no_house_is_for_any_house(self):
        out = export(SAVED.replace('["v"] = 5000,\n["at"] = "H",', '["v"] = 5000,'))
        self.assertEqual(out["queries"][0]["filters"][1]["at"], "any")
        out = export(SAVED.replace('["v2"] = 500,\n["at"] = "sum",', '["v2"] = 500,\n["at"] = "moon",'))
        self.assertEqual(out["filtersInUse"][6]["at"], "any")
        out = export(SAVED.replace('["v"] = 5000,\n["at"] = "H",', '["v"] = 5000,\n["at"] = "sum",'))
        self.assertEqual(out["queries"][0]["filters"][1]["at"], "any", "prices aren't added up")

    def test_the_lists_alone(self):
        out = export(lists_only=True)
        self.assertEqual(out["realms"], [])
        self.assertEqual(len(out["ledger"]), 7, "the ledger is no price list: it stays")
        self.assertEqual(out["watch"], [{"id": 13463, "suffix": 0, "name": "Dreamfoil"}], "names still come from the saved file")
        self.assertEqual(len(out["queries"]), 2)


class ReadingTest(unittest.TestCase):
    def test_a_first_login_with_nothing_saved(self):
        out = export("TuppenceDB = {\n}\n")
        check(out, SCHEMA)
        self.assertEqual((out["realms"], out["favourites"], out["groups"], out["queries"], out["filtersInUse"], out["dataVersion"]),
                         ([], [], [], [], [], None))
        self.assertEqual((out["addonVersion"], out["filterVersion"]), (None, 1), "a file from before the version was saved")
        self.assertEqual(out["ledger"], [])
        self.assertIsNone(export('TuppenceDB = {\n["addon"] = 5,\n}\n')["addonVersion"])

    def test_a_file_that_is_not_tuppences_says_so(self):
        with self.assertRaises(tuppence_export.NotSaved):
            export("GanderDB = {\n}\n")

    def test_the_saved_file_is_read_with_nothing_to_reach_out_with(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = pathlib.Path(folder) / "made.txt"
            lua = 'TuppenceDB = {}\nlocal f = io.open([[%s]], "w") f:write("x") f:close()\n' % marker
            with self.assertRaises(tuppence_export.NotSaved):
                export(lua)
            self.assertFalse(marker.exists(), "a saved file can't write files")

    def test_a_missing_file_is_an_error_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            target = pathlib.Path(folder) / "out.json"
            said = io.StringIO()
            code = tuppence_export.main([str(pathlib.Path(folder) / "none.lua"), "-o", str(target)], out=said, now=NOW)
            self.assertEqual(code, 1)
            self.assertFalse(target.exists())
            self.assertIn("can't read the saved file for out.json", said.getvalue())
            self.assertNotIn(pathlib.Path(folder).name, said.getvalue(), "where the saved file was isn't printed")

    def test_the_lists_alone_from_the_command(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = pathlib.Path(folder) / "Tuppence.lua", pathlib.Path(folder) / "out.json"
            source.write_text(SAVED, encoding="utf-8")
            said = io.StringIO()
            self.assertEqual(tuppence_export.main([str(source), "-o", str(target), "--lists-only", "--indent", "2"],
                                                  out=said, now=NOW), 0)
            text = target.read_text(encoding="utf-8")
            written = json.loads(text)
            self.assertEqual(written["realms"], [])
            self.assertEqual(len(written["favourites"]), 3)
            self.assertIn('\n  "format": "tuppence-export"', text, "indented as asked")
            self.assertIn("0 prices in 0 realms, 3 favourites, 1 watched, 2 groups, 2 saved filters, 7 sales", said.getvalue())

    def test_with_no_file_named_it_looks_in_the_game_folders(self):
        with tempfile.TemporaryDirectory() as folder:
            game = pathlib.Path(folder)
            for sub, account in (("_forever_", "ONE"), ("_classic_era_", "ONE"), ("_classic_era_", "TWO")):
                saved = game / sub / "WTF" / "Account" / account / "SavedVariables"
                saved.mkdir(parents=True)
                (saved / "Tuppence.lua").write_text(SAVED, encoding="utf-8")
            target = game / "out"
            said = io.StringIO()
            code = tuppence_export.main(["--game-dir", str(game), "--out-dir", str(target)], out=said, now=NOW)
            self.assertEqual(code, 0, said.getvalue())
            self.assertEqual(sorted(p.name for p in target.iterdir()),
                             ["tuppence-export-era-2.json", "tuppence-export-era.json", "tuppence-export-forever.json"])
            for path in target.iterdir():
                check(json.loads(path.read_text(encoding="utf-8")), SCHEMA)
                self.assertNotIn("ONE", path.read_text(encoding="utf-8"), "no account name in the export")
            self.assertNotIn("ONE", said.getvalue(), "nor in what is printed")
            self.assertNotIn("TWO", said.getvalue())

    def test_with_no_saved_file_anywhere_it_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            said = io.StringIO()
            code = tuppence_export.main(["--game-dir", folder, "--out-dir", folder], out=said, now=NOW)
            self.assertEqual(code, 1)
            self.assertIn("no saved file", said.getvalue())


if __name__ == "__main__":
    unittest.main()

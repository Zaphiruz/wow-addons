"""Writes the filter cases a program outside the game can test itself against.

Usage: python tuppence_filter_cases.py           write mods/classic/data/tuppence_filter_cases.json
       python tuppence_filter_cases.py --check   say whether that file is what the addon gives today

Tuppence's filters are described in mods/classic/data/tuppence_filters.md.
This makes the same thing as data: a small fixed set of prices and lists
(as a tuppence-export), what the addon makes of typed words, and the rows
its price window shows for sets of filters. Nothing in the file is worked
out here: the real Tuppence.lua runs against the tests' fake game
(tests/tuppence/run_tests.py), the words are typed into its search box, and
the rows are read off its window. Needs the lupa package (pip install lupa).
"""
import argparse
import importlib.util
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import tuppence_export  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent  # mods/classic
ADDON = ROOT / "Tuppence" / "Tuppence.lua"
MOCK = ROOT / "tests" / "tuppence" / "run_tests.py"
CASES = ROOT / "data" / "tuppence_filter_cases.json"
NOW = 1700000100      # the fake game's clock when a case runs

ABOUT = [
    "Cases for programs that apply Tuppence's filters outside the game. See tuppence_filters.md beside this file.",
    "Made by mods/classic/tools/tuppence_filter_cases.py from the addon's real code: don't edit it by hand.",
    "export: a small data set in the tuppence-export format. Every case is about its one realm.",
    "typed: text typed into the price window's search box with Enter pressed. filters is what was added to an "
    "empty set, searchText is what stayed in the box (quote marks and all: they are taken out when names are "
    "searched), errors is a line for each word that couldn't be read (match how many there are, not the wording).",
    "rows: for a set of filters, a search text and an order, the rows the window shows, each as [id, suffix]. "
    "typed is how the set was made, or null when it was put in place as saved filters. sort.column is name, a "
    "house (its price), spread or spreadPercent. A row with no value for the column comes last, and equal rows "
    "go by id, then suffix.",
    "Category and group words are read against this data set's categories and groups, in English.",
]

# The data set, and what reads a case off the addon's window. Runs after the
# tests' fake game has been set up.
SETUP = r'''
TOC_VERSION = nil                 -- no version in the file, so a release doesn't change it
item(60001, "Late Name", 1, false, 7, 9)      -- its name never arrives: an item without a name
local T = time()

function dataset()
  return {
    v = 2,
    fav = { [2589] = true, ["9778:845"] = true, [31337] = true },
    watch = { [13463] = true, [12360] = true, [60001] = true },
    groups = {
      { name = "Alchemy mats", items = { [13463] = true, [13447] = true, [13478] = true } },
      { name = "Bars", items = { [12359] = true, [12360] = true } },
    },
    sets = {
      { name = "Cheap cloth", filters = { { k = "cat", class = 7, sub = 5 },
                                          { k = "num", f = "price", op = "<", v = 500, at = "any" } } },
    },
    window = { filters = {}, sort = {} },
    realms = { ["era|Whitemane"] = {
      names = {
        [2589] = "1Linen Cloth", [14047] = "1Runecloth", [4338] = "1Mageweave Cloth", [12359] = "1Thorium Bar",
        [12360] = "2Arcanite Bar", ["9778:845"] = "2Bandit Buckler of the Bear",
        ["9778:589"] = "2Bandit Buckler of the Monkey", [13463] = "1Dreamfoil", [13447] = "1Elixir of the Sages",
        [13478] = "2Recipe: Elixir of the Sages", [10002] = "2Shadoweave Pants", [19019] = "3Thunderfury",
        [31337] = "4Mystery Box",             -- the game knows no such item: a name and no category
      },
      -- Read whole two hours ago; a quick scan half an hour ago read the linen
      -- and found no Thunderfury.
      H = { at = T - 7200, n = 7242, qat = T - 1800,
            p = { [2589] = 24, [14047] = 300, [4338] = 450, [12359] = 9000, ["9778:845"] = 5000, [13463] = 3000,
                  [13447] = 5989, [10002] = 120000, [31337] = 150, [60001] = 77 },
            q = { [2589] = 6930, [14047] = 800, [4338] = 120, [12359] = 60, ["9778:845"] = 1, [13463] = 300,
                  [13447] = 25, [10002] = 1, [31337] = 5 },
            t = { [2589] = T - 1800 }, g = { [19019] = T - 1800 } },
      -- Five days old, and two of its quantities weren't counted.
      A = { at = T - 5 * 86400, n = 681,
            p = { [2589] = 31, [14047] = 420, [12359] = 9000, [12360] = 250000, ["9778:589"] = 6200, [13463] = 2400,
                  [13447] = 6100, [10002] = 95000, [19019] = 9999999, [60001] = 99 },
            q = { [2589] = 410, [12359] = 75, [12360] = 3, ["9778:589"] = 2, [13463] = 150, [13447] = 30,
                  [19019] = 1, [60001] = 9 } },
      S = { at = T - 86400, n = 60,
            p = { [2589] = 40, [12360] = 310000, ["9778:845"] = 7500, [13463] = 4500, [13478] = 173999, [31337] = 150 },
            q = { [2589] = 12, [12360] = 1, ["9778:845"] = 1, [13463] = 40, [13478] = 1, [31337] = 5 } },
    } },
  }
end

-- One case: the saved filters and order put in place, the addon loaded, its
-- window opened, the words typed and Enter pressed, then the search typed.
function runCase(records, sortKey, reverse, typed, searching)
  local saved = dataset()
  if records then saved.window.filters = records end
  saved.window.sort = { key = sortKey, reverse = reverse }
  login(saved)
  cmd("")
  must(TuppenceWindow:IsShown(), "the window didn't open")
  out = {}
  if typed then TuppenceWindow.search:Enter(typed) end
  if searching then TuppenceWindow.search:Type(searching) end
  local keys, lines = {}, {}
  for _, row in ipairs(TuppenceWindow.table.rows) do
    if row:IsShown() then keys[#keys + 1] = tostring(row.item.key) end
  end
  for i, line in ipairs(out) do lines[i] = plain(line) end
  return TuppenceDB.window.filters, TuppenceWindow.search:GetText() or "", keys, lines, TuppenceDB
end
'''

TYPED = [
    # qualities
    "rare", "blue", "poor", "quality>=rare", "quality<uncommon", "q:2-3", "quality:rare", "q=4", "uncommon epic",
    # prices and quantities
    "price<2g50s", "price<=2.5g", "price:1g", "price@horde:1g-5g", "price@any<1s", "price@shared>1g",
    "qty<1,000", "quantity>=500", "amount>100", "qty@all>=500", "qty@total:10-500", "qty@goblin<5",
    "qty@alliance<100",
    # spreads and houses
    "spread>5s", "delta>1g", "spread>25%", "spread>.25", "spread>1", "spread>30", "spread:10%-50%",
    "spread:1s-1g", "houses>=2", "houses:3", "houses=1",
    # houses, lists, groups
    "horde", "-goblin", "!alliance", "neutral", "fav", "favorites", "not watch", "watchlist",
    'group:"alchemy mats"', "group:bars", "bars", "-bars", "Bar",
    # categories
    "herbs", "herb", "cat:tradegoods/herb", "tradegoods", 'cat:"trade goods"', "armor", "armor/cloth", "cloth",
    "-cloth", "cat:cloth", "recipe", "shields",
    # names
    "name:cloth", '"linen cloth"', '-"linen cloth"', 'name:"linen cloth"', "linen", "-linen", "Linen Cloth",
    "not", "not linen",
    # several at once
    "qty<500 -herb linen", "rare fav horde", "price<1g price<2g", "fav -fav",
    # words that can't be read
    "price<5", "price@all<5s", "spread@horde>5s", "level>5", "qty<abc", "qty<1.5", "houses>=4", "price<<5s",
    "qty@moon<5", "spread:5s-25%", "price:5g-1g", "group:nosuch", "cat:nosuch", "quality>=shiny", "price<5s qty<x",
]

NAME_UP = ("name", False)
# (typed, saved filter records, search text, (column, descending))
ROWS = [
    # no filters, every order
    ("", None, None, NAME_UP), ("", None, None, ("name", True)), ("", None, None, ("H", False)),
    ("", None, None, ("H", True)), ("", None, None, ("A", False)), ("", None, None, ("A", True)),
    ("", None, None, ("S", False)), ("", None, None, ("S", True)), ("", None, None, ("spread", True)),
    ("", None, None, ("spread", False)), ("", None, None, ("spreadPercent", True)),
    ("", None, None, ("spreadPercent", False)),
    # one filter
    ("rare", None, None, NAME_UP), ("quality>=uncommon", None, None, NAME_UP), ("quality<rare", None, None, NAME_UP),
    ("-quality<rare", None, None, NAME_UP), ("q:2-3", None, None, NAME_UP),
    ("price<1s", None, None, NAME_UP), ("price@horde:1s-1g", None, None, NAME_UP), ("price:50c-5s", None, None, NAME_UP),
    ("price@shared>1g", None, None, NAME_UP), ("-price@shared>1g", None, None, NAME_UP),
    ("qty<100", None, None, NAME_UP), ("qty@alliance<100", None, None, NAME_UP),
    ("-qty@alliance<100", None, None, NAME_UP), ("qty@all>=500", None, None, NAME_UP),
    ("qty@all:10-60", None, None, NAME_UP), ("qty:400-500", None, None, NAME_UP),
    ("spread>5s", None, None, NAME_UP), ("spread>25%", None, None, NAME_UP), ("spread>=0c", None, None, NAME_UP),
    ("-spread>=0c", None, None, NAME_UP), ("spread:0c-0c", None, None, NAME_UP), ("spread:2%-40%", None, None, NAME_UP),
    ("houses:1", None, None, NAME_UP), ("houses>=2", None, None, NAME_UP), ("houses:3", None, None, NAME_UP),
    ("horde", None, None, NAME_UP), ("-alliance", None, None, NAME_UP), ("goblin", None, None, NAME_UP),
    ("fav", None, None, NAME_UP), ("-fav", None, None, NAME_UP), ("watch", None, None, NAME_UP),
    ("bars", None, None, NAME_UP), ('group:"alchemy mats"', None, None, NAME_UP),
    ("herbs", None, None, NAME_UP), ("tradegoods", None, None, NAME_UP), ("-tradegoods", None, None, NAME_UP),
    ("cloth", None, None, NAME_UP), ("-cloth", None, None, NAME_UP), ("armor/cloth", None, None, NAME_UP),
    ("name:cloth", None, None, NAME_UP), ("-linen", None, None, NAME_UP), ("name:item", None, None, NAME_UP),
    ("name:elixir", None, None, NAME_UP),
    # together
    ("fav watch", None, None, NAME_UP), ("-fav -watch", None, None, NAME_UP), ("fav bars", None, None, NAME_UP),
    ("uncommon rare", None, None, NAME_UP), ("uncommon quality>=rare", None, None, NAME_UP),
    ("common -rare", None, None, NAME_UP), ("cloth fav", None, None, NAME_UP), ("herbs armor", None, None, NAME_UP),
    ("tradegoods -herbs", None, None, NAME_UP), ("horde alliance", None, None, NAME_UP),
    ("horde -alliance", None, None, NAME_UP), ("houses>=2 spread>25%", None, None, NAME_UP),
    ("tradegoods price<1g qty@all>=100", None, None, NAME_UP), ("name:elixir -recipe", None, None, NAME_UP),
    ("watch -horde", None, None, NAME_UP), ("fav common tradegoods", None, None, NAME_UP),
    ("price<1s price@alliance>25c", None, None, NAME_UP),
    # a search with and without filters
    ("linen", None, None, NAME_UP), ("Bandit Buckler", None, None, NAME_UP), ("fav cloth linen", None, None, NAME_UP),
    ("", None, "ELIXIR", NAME_UP), ("", None, "of the", NAME_UP), ("tradegoods", None, "bar", NAME_UP),
    ("", None, "nothing like this", NAME_UP), ('"elixir of"', None, None, NAME_UP),
    # filters in other orders
    ("tradegoods", None, None, ("H", False)), ("tradegoods", None, None, ("spread", True)),
    ("houses>=2", None, None, ("spreadPercent", True)), ("houses>=2", None, None, ("spreadPercent", False)),
    ("alliance", None, None, ("A", True)), ("-horde", None, None, ("H", False)), ("goblin", None, None, ("S", False)),
    ("fav watch", None, None, ("spread", False)),
    # saved filters that typing can't make
    (None, [{"k": "list", "list": "g:Nosuch"}], None, NAME_UP),
    (None, [{"k": "list", "list": "g:Nosuch", "no": True}], None, NAME_UP),
    (None, [{"k": "list", "list": "g:bars"}, {"k": "list", "list": "g:Nosuch"}], None, NAME_UP),
    (None, [{"k": "list", "list": "g:ALCHEMY MATS"}], None, NAME_UP),
    (None, [{"k": "cat", "class": 4}, {"k": "cat", "class": 7, "sub": 9}, {"k": "cat", "class": 0, "sub": 2, "no": True}],
     None, NAME_UP),
    (None, [{"k": "cat", "class": 99}], None, NAME_UP),
    (None, [{"k": "num", "f": "quality", "op": "=", "v": 1}, {"k": "num", "f": "quality", "op": "=", "v": 3},
            {"k": "num", "f": "quality", "op": "=", "v": 2, "no": True}], None, NAME_UP),
    (None, [{"k": "num", "f": "pct", "op": "=", "v": 67}], None, NAME_UP),
    (None, [{"k": "num", "f": "pct", "op": "range", "v": 24, "v2": 50}], None, NAME_UP),
    (None, [{"k": "num", "f": "price", "op": "range", "v": 30, "v2": 100, "at": "any"}], None, NAME_UP),
    (None, [{"k": "num", "f": "price", "op": "range", "v": 30, "v2": 100, "at": "any", "no": True}], None, NAME_UP),
    (None, [{"k": "num", "f": "qty", "op": "=", "v": 1, "at": "any"}], None, NAME_UP),
    (None, [{"k": "num", "f": "qty", "op": ">", "v": 400, "at": "sum"},
            {"k": "num", "f": "houses", "op": "<", "v": 3}], None, NAME_UP),
    (None, [{"k": "house", "m": "H"}, {"k": "house", "m": "A"}, {"k": "house", "m": "S"}], None, NAME_UP),
    (None, [{"k": "name", "text": "of the"}, {"k": "name", "text": "bear", "no": True}], None, NAME_UP),
    (None, [{"k": "num", "f": "spread", "op": "<=", "v": 111}], None, ("spread", True)),
]

COLUMN = {"name": "name", "H": "H", "A": "A", "S": "S", "spread": "spread", "spreadPercent": "pct"}
DOWN_FIRST = ("spread", "pct")      # the window's columns that start largest first


def mock():
    """The fake game the addon's tests use: its Lua, and the guard on the game's globals."""
    spec = importlib.util.spec_from_file_location("tuppence_mock", MOCK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.MOCK, module.GUARD


def runner():
    """A function that runs one case against a fresh game and addon."""
    from lupa import lua51
    fake, guard = mock()
    addon = ADDON.read_text(encoding="utf-8")

    def run(typed=None, records=None, search=None, sort=("name", False)):
        lua = lua51.LuaRuntime()
        lua.globals().ADDON_SRC = addon
        lua.execute(fake)
        lua.execute(guard)
        lua.execute(SETUP)
        key = COLUMN[sort[0]]
        reverse = sort[1] != (key in DOWN_FIRST)
        given = lua.eval("function(text) return loadstring('return ' .. text)() end")(lua_text(records)) if records else None
        filters, left, keys, lines, db = lua.globals().runCase(given, key, reverse, typed, search)
        made = []
        for record in tuppence_export.as_list(tuppence_export.lua_to_python(filters)):
            f = tuppence_export.filter_of(record)
            if f is None:
                raise ValueError(f"the addon kept a filter the export doesn't know: {record}")
            made.append(f)
        rows = [list(tuppence_export.item_of(int(k) if k.isdigit() else k)) for k in lua_list(keys)]
        said = [line.split("Tuppence: ", 1)[-1] for line in lua_list(lines)]
        return made, left, rows, said, tuppence_export.lua_to_python(db)

    return run


def lua_list(table):
    return [table[i] for i in range(1, len(table) + 1)]


def lua_text(value):
    """Plain Python values as Lua source, for the saved filters of a case."""
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k} = {lua_text(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "{" + ", ".join(lua_text(v) for v in value) + "}"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    return repr(value)


def build():
    """The whole case file, as plain values."""
    run = runner()
    _, _, _, _, db = run()
    typed = []
    for text in TYPED:
        filters, left, _, said = run(typed=text)[:4]
        typed.append({"typed": text, "filters": filters, "searchText": left, "errors": said})
    rows = []
    for text, records, search, sort in ROWS:
        filters, left, shown, said = run(typed=text or None, records=records, search=search, sort=sort)[:4]
        if said:
            raise ValueError(f"a row case couldn't be read: {text!r}: {said}")
        rows.append({"typed": text, "filters": filters, "searchText": left,
                     "sort": {"column": sort[0], "descending": sort[1]}, "expectedRows": shown})
    return {
        "format": "tuppence-filter-cases", "filterVersion": tuppence_export.FILTER_VERSION, "about": ABOUT,
        "game": "era", "realm": "Whitemane",
        "export": tuppence_export.export(db, NOW), "typed": typed, "rows": rows,
    }


def text_of(value, indent=0):
    """JSON with a line for each small thing: a case or a price row reads across."""
    flat = json.dumps(value, ensure_ascii=False)
    pad = " " * indent
    if len(flat) + indent <= 150 or not isinstance(value, (dict, list)) or not value:
        return flat + ("\n" if indent == 0 else "")
    inner = " " * (indent + 1)
    if isinstance(value, dict):
        parts = [inner + json.dumps(k, ensure_ascii=False) + ": " + text_of(v, indent + 1) for k, v in value.items()]
        body = "{\n" + ",\n".join(parts) + "\n" + pad + "}"
    else:
        body = "[\n" + ",\n".join(inner + text_of(v, indent + 1) for v in value) + "\n" + pad + "]"
    return body + ("\n" if indent == 0 else "")


def main(argv=None, out=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(description="Write Tuppence's filter cases from the addon's own code.")
    p.add_argument("--check", action="store_true", help="only say whether the file is up to date")
    args = p.parse_args(argv)
    made = build()
    text = text_of(made)
    if args.check:
        same = CASES.is_file() and CASES.read_text(encoding="utf-8") == text
        print("the filter cases are up to date." if same else
              "the filter cases are not what the addon gives now: run tuppence_filter_cases.py and commit the file.",
              file=out)
        return 0 if same else 1
    with open(CASES, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"{CASES}: {len(made['typed'])} typed cases, {len(made['rows'])} row cases.", file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

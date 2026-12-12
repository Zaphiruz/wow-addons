"""Writes what Tuppence has saved as JSON, for a program outside the game.

Usage: python tuppence_export.py                       every saved file found in the game's folders,
                                                       to mods/classic/dist/tuppence-export-<game>.json
       python tuppence_export.py Tuppence.lua -o x.json   one saved file, to the file named
       add --lists-only                                the favourites, watch list, groups and saved
                                                       filters without the prices
       add --indent 2                                  spread over lines, to read by eye

The JSON is described by mods/classic/data/tuppence_export.schema.json: the
latest price of every item at each auction house with the time it was read,
each item's category in the game, the player's lists and saved filters, and
the player's own sales and purchases as the addon read them from the mail.
How the filters work is in mods/classic/data/tuppence_filters.md. The game writes its saved file at a
/reload or a logout, so that is as new as an export can be. Needs the lupa
package (pip install lupa).

Nothing about where the saved file was (its folder has the account's name)
goes into the export or is printed.
"""
import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent  # mods/classic
OUT_DIR = ROOT / "dist"
GAME_DIR = pathlib.Path(r"D:\Battle.net\Games\World of Warcraft")
# Game folder -> the name Tuppence saves that game's realms under.
FOLDERS = {"_forever_": "forever", "_classic_era_": "era"}
VERSION = 1
FILTER_VERSION = 1    # goes up when a kind of filter, a field, an op or an at value is added
HOUSES = ("H", "A", "S")
FIELDS = {"qty": "quantity", "price": "price", "spread": "spread", "pct": "spreadPercent", "houses": "houses",
          "quality": "quality"}
OPS = ("<", "<=", ">", ">=", "=")
PLACES = ("any", "H", "A", "S", "sum")
KINDS = ("sold", "bought", "expired", "cancelled")
LETTER_DAYS = 30      # how long an auction house letter is taken to last (not checked in game)


class NotSaved(Exception):
    """The file isn't one of Tuppence's saved files, or can't be read as one."""


def lua_to_python(value):
    if hasattr(value, "items"):  # a Lua table
        return {lua_to_python(k): lua_to_python(v) for k, v in value.items()}
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def read_saved_text(text):
    """TuppenceDB from a saved file's text, as plain Python values. The file is
    Lua, so it runs in a bare Lua state with nothing to reach out with."""
    from lupa import lua51
    lua = lua51.LuaRuntime(register_eval=False, register_builtins=False)
    lua.execute("os, io, require, dofile, loadfile, load, loadstring, package, debug, python = nil")
    try:
        lua.execute(text)
    except Exception as err:  # lupa raises its own kinds
        raise NotSaved(f"it isn't a saved file the game wrote ({str(err).splitlines()[0][:80]})") from None
    saved = lua.globals().TuppenceDB
    if saved is None or not hasattr(saved, "items"):
        raise NotSaved("there is no TuppenceDB in it")
    return lua_to_python(saved)


def whole(value):
    """A whole number from a saved number, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(round(value))


def item_of(key):
    """(item number, suffix) from an item as Tuppence keys it: 2589, or "9778:845"."""
    if isinstance(key, int) and not isinstance(key, bool):
        return (key, 0) if key > 0 else None
    if isinstance(key, str):
        number, colon, suffix = key.partition(":")
        if colon and number.isdigit() and suffix.lstrip("-").isdigit() and suffix.count("-") <= 1 and int(number) > 0:
            return int(number), int(suffix)
    return None


def as_list(table):
    """A Lua list's values in order (lupa gives it as {1: ..., 2: ...})."""
    if not isinstance(table, dict):
        return []
    return [table[i] for i in sorted(k for k in table if isinstance(k, int) and not isinstance(k, bool))]


def named(saved):
    """(name, quality) from a saved name: the quality's digit, then the name."""
    if isinstance(saved, str) and len(saved) > 1 and saved[0].isdigit():
        return saved[1:], int(saved[0])
    return None, None


def table(value):
    return value if isinstance(value, dict) else {}


def kinds_of(db, game):
    """One game's saved categories: {item number: (class, sub-class)}, {class: name}
    and {(class, sub-class): name}. The addon saves a category as class * 1000 + sub-class."""
    saved = table(table(db.get("kinds")).get(game))
    def number(value):
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0
    items = {n: divmod(code, 1000) for n, code in table(saved.get("i")).items() if number(code)}
    classes = {c: text for c, text in table(saved.get("c")).items() if number(c) and isinstance(text, str)}
    subs = {divmod(code, 1000): text for code, text in table(saved.get("s")).items() if number(code) and isinstance(text, str)}
    return items, classes, subs


def realm_of(key, saved, lists_only, db):
    game, bar, name = key.partition("|") if isinstance(key, str) else ("", "", "")
    if not bar or game not in FOLDERS.values() or not isinstance(saved, dict):
        return None
    names = table(saved.get("names"))
    houses, prices, gone, earlier, seen = [], [], [], [], set()
    for house in HOUSES:
        entry = saved.get(house)
        at = whole(entry.get("at")) if isinstance(entry, dict) else None
        if at is None or not isinstance(entry.get("p"), dict):
            continue
        counts = entry.get("q") if isinstance(entry.get("q"), dict) else {}
        own = entry.get("t") if isinstance(entry.get("t"), dict) else {}
        quick_at = whole(entry.get("qat"))
        rows, priced, taken = 0, set(), set()
        for item_key, copper in entry["p"].items():
            item, price = item_of(item_key), whole(copper)
            if not item or price is None or price < 1:
                continue
            read = whole(own.get(item_key))
            if read is None and at <= 0:
                continue                     # a price with no time at all: nothing to say when it was true
            quantity = whole(counts.get(item_key))
            prices.append({"id": item[0], "suffix": item[1], "house": house, "price": price,
                           "quantity": quantity if quantity is not None and quantity >= 0 else None,
                           "at": read if read is not None else at, "from": "quick" if read is not None else "scan"})
            seen.add((item[0], item[1], item_key))
            priced.add(item_key)
            taken.add((item[0], item[1], prices[-1]["at"]))
            rows += 1
        counted = table(entry.get("wq"))
        # (In a fixed order, so that of two saved under one item the same one is always kept.)
        for item_key, copper in sorted(table(entry.get("w")).items() if at > 0 else (), key=lambda pair: str(pair[0])):
            item, price = item_of(item_key), whole(copper)
            # A reading is named by its house, item and time: an earlier row never has a price row's name
            # or another earlier row's, whatever the saved file holds.
            if item and price is not None and price >= 1 and (item[0], item[1], at) not in taken:
                taken.add((item[0], item[1], at))
                quantity = whole(counted.get(item_key))
                earlier.append({"id": item[0], "suffix": item[1], "house": house, "price": price,
                                "quantity": quantity if quantity is not None and quantity >= 0 else None,
                                "at": at, "from": "scan"})
        for item_key, when in table(entry.get("g")).items():
            item, since = item_of(item_key), whole(when)
            if item and since is not None and since > 0 and item_key not in priced:
                gone.append({"id": item[0], "suffix": item[1], "house": house, "at": since,
                             "name": named(names.get(item_key))[0]})
        houses.append({"house": house, "scannedAt": at if at > 0 else None, "quickAt": quick_at,
                       "lots": max(whole(entry.get("n")) or 0, 0), "items": rows})
    if not houses or lists_only:
        return None
    kinds, class_names, sub_names = kinds_of(db, game)
    items, used = [], {}
    for number, suffix, item_key in sorted(seen):
        name_of, quality = named(names.get(item_key))
        class_id, sub_id = kinds.get(number, (None, None))
        items.append({"id": number, "suffix": suffix, "name": name_of, "quality": quality,
                      "classId": class_id, "subClassId": sub_id})
        if class_id is not None:
            used.setdefault(class_id, set()).add(sub_id)
    categories = [{"classId": c, "name": class_names.get(c),
                   "subClasses": [{"subClassId": sub, "name": sub_names.get((c, sub))} for sub in sorted(used[c])]}
                  for c in sorted(used)]
    order = lambda row: (row["id"], row["suffix"], HOUSES.index(row["house"]))
    prices.sort(key=order)
    gone.sort(key=order)
    earlier.sort(key=order)
    return {"game": game, "realm": name, "houses": houses, "items": items, "categories": categories,
            "prices": prices, "earlier": earlier, "gone": gone}


def ledger_of(key, saved):
    """A realm's ledger rows in the export's words: the player's own sales and purchases."""
    game, bar, name = key.partition("|") if isinstance(key, str) else ("", "", "")
    if not bar or game not in FOLDERS.values() or not isinstance(saved, dict):
        return []
    rows = []
    for row in as_list(saved.get("ledger")):
        if not isinstance(row, dict):
            continue
        number, read, kind = whole(row.get("n")), whole(row.get("at")), row.get("k")
        if number is None or number < 1 or read is None or read < 0 or kind not in KINDS:
            continue
        def copper(field, kinds=("sold", "bought")):
            value = whole(row.get(field))
            return value if kind in kinds and value is not None and value >= 0 else None
        item = item_of(row.get("i"))
        left = row.get("left") if isinstance(row.get("left"), (int, float)) and not isinstance(row.get("left"), bool) else None
        quantity = whole(row.get("c"))
        rows.append({
            "n": number, "game": game, "realm": name, "kind": kind,
            "house": row.get("m") if row.get("m") in HOUSES else None,
            "sender": row["who"] if isinstance(row.get("who"), str) and row["who"] else None,
            "id": item[0] if item else None, "suffix": item[1] if item else None,
            "name": row["name"] if isinstance(row.get("name"), str) and row["name"] else None,
            "quantity": quantity if quantity is not None and quantity >= 0 else None,
            "price": copper("p"), "buyout": copper("b"), "deposit": copper("d", ("sold",)), "fee": copper("f", ("sold",)),
            "readAt": read, "daysLeft": left,
            "sentAt": read - round((LETTER_DAYS - left) * 86400) if left is not None and 0 < left <= LETTER_DAYS else None,
        })
    return sorted(rows, key=lambda r: r["n"])


def filter_of(f):
    """One of the addon's filter records in the export's words, or None for
    one that makes no sense (the addon drops those too)."""
    if not isinstance(f, dict):
        return None
    turned = f.get("no") is True
    kind = f.get("k")
    if kind == "cat" and whole(f.get("class")) is not None and (f.get("sub") is None or whole(f.get("sub")) is not None):
        return {"kind": "category", "classId": whole(f["class"]), "subClassId": whole(f.get("sub")), "not": turned}
    if kind == "list" and isinstance(f.get("list"), str):
        if f["list"] in ("fav", "watch"):
            return {"kind": "list", "list": "favourites" if f["list"] == "fav" else "watch", "group": None, "not": turned}
        if f["list"].startswith("g:") and len(f["list"]) > 2:
            return {"kind": "list", "list": "group", "group": f["list"][2:], "not": turned}
    if kind == "house" and f.get("m") in HOUSES:
        return {"kind": "house", "house": f["m"], "not": turned}
    if kind == "name" and isinstance(f.get("text"), str) and f["text"]:
        return {"kind": "name", "text": f["text"].lower(), "not": turned}
    if kind == "num" and f.get("f") in FIELDS and isinstance(f.get("v"), (int, float)) and not isinstance(f.get("v"), bool):
        op, upper = f.get("op"), None
        if op == "range":
            upper = f.get("v2")
            if isinstance(upper, bool) or not isinstance(upper, (int, float)):
                return None
        elif op not in OPS:
            return None
        where = None
        if f["f"] in ("qty", "price"):
            where = f.get("at")
            if where not in PLACES or (where == "sum" and f["f"] != "qty"):
                where = "any"
        return {"kind": "number", "field": FIELDS[f["f"]], "op": op, "value": f["v"], "to": upper, "at": where,
                "not": turned}
    return None


def filters_of(table):
    return [f for f in (filter_of(record) for record in as_list(table)) if f]


def export(db, now, saved_at=None, lists_only=False):
    """The export, as plain values ready for json.dump."""
    realms, names, ledger = [], {}, []
    saved_realms = db.get("realms") if isinstance(db.get("realms"), dict) else {}
    for key in sorted(k for k in saved_realms if isinstance(k, str)):
        saved = saved_realms[key]
        for item_key, name in (saved.get("names") if isinstance(saved, dict) and isinstance(saved.get("names"), dict) else {}).items():
            names.setdefault(item_key, named(name)[0])
        ledger.extend(ledger_of(key, saved))
        realm = realm_of(key, saved, lists_only, db)
        if realm:
            realms.append(realm)

    def items_of(table):
        found = []
        for item_key, on in (table.items() if isinstance(table, dict) else ()):
            item = item_of(item_key)
            if item and on is True:
                found.append({"id": item[0], "suffix": item[1], "name": names.get(item_key)})
        return sorted(found, key=lambda i: (i["id"], i["suffix"]))

    groups = [{"name": g["name"], "items": items_of(g.get("items"))}
              for g in as_list(db.get("groups")) if isinstance(g, dict) and isinstance(g.get("name"), str) and g["name"]]
    queries = [{"name": s["name"], "filters": filters_of(s.get("filters"))}
               for s in as_list(db.get("sets")) if isinstance(s, dict) and isinstance(s.get("name"), str) and s["name"]]
    window = db.get("window") if isinstance(db.get("window"), dict) else {}
    return {
        "format": "tuppence-export", "version": VERSION, "exportedAt": int(now), "savedAt": saved_at,
        "dataVersion": whole(db.get("v")),
        "addonVersion": db["addon"] if isinstance(db.get("addon"), str) and db["addon"] else None,
        "filterVersion": FILTER_VERSION, "realms": realms, "ledger": ledger,
        "favourites": items_of(db.get("fav")), "watch": items_of(db.get("watch")), "groups": groups,
        "queries": queries, "filtersInUse": filters_of(window.get("filters")),
    }


def export_file(source, target, now, lists_only, indent):
    """Reads one saved file and writes its export. Returns the export."""
    try:
        text = source.read_text(encoding="utf-8", errors="replace")
        saved_at = int(source.stat().st_mtime)
    except OSError as err:
        raise NotSaved(err.strerror or "it can't be opened") from None
    data = export(read_saved_text(text), now, saved_at, lists_only)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))
        f.write("\n")
    return data


def default_sources(game_dir):
    """(game, saved file) for every account's Tuppence file under the game's folders."""
    found = []
    for folder, game in FOLDERS.items():
        for path in sorted((pathlib.Path(game_dir) / folder / "WTF" / "Account").glob("*/SavedVariables/Tuppence.lua")):
            found.append((game, path))
    return found


def main(argv=None, out=None, now=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(description="Export Tuppence's saved prices and lists as JSON.")
    p.add_argument("saved", nargs="?", help="a saved file: WTF/Account/<account>/SavedVariables/Tuppence.lua")
    p.add_argument("-o", "--output", help="the JSON file to write, with a saved file named")
    p.add_argument("--game-dir", default=str(GAME_DIR), help="where the games are installed, when no saved file is named")
    p.add_argument("--out-dir", default=str(OUT_DIR), help="where the exports go, when no saved file is named")
    p.add_argument("--lists-only", action="store_true", help="leave the prices out")
    p.add_argument("--indent", type=int, default=None, help="spaces to indent the JSON by")
    args = p.parse_args(argv)
    now = now if now is not None else time.time()

    if args.saved:
        jobs = [(pathlib.Path(args.saved), pathlib.Path(args.output or "tuppence-export.json"))]
    else:
        jobs, used = [], {}
        for game, path in default_sources(args.game_dir):
            used[game] = used.get(game, 0) + 1          # a second account of one game is -2: no account names
            tail = "" if used[game] == 1 else f"-{used[game]}"
            jobs.append((path, pathlib.Path(args.out_dir) / f"tuppence-export-{game}{tail}.json"))
        if not jobs:
            print("no saved file of Tuppence's was found in the game's folders. Name one, or log in and out once "
                  "with the addon on.", file=out)
            return 1

    failed = 0
    for source, target in jobs:
        try:
            data = export_file(source, target, now, args.lists_only, args.indent)
        except NotSaved as err:
            failed += 1
            print(f"can't read the saved file for {target.name}: {err}", file=out)
            continue
        rows = sum(len(r["prices"]) for r in data["realms"])
        print(f"{target}: {rows} prices in {len(data['realms'])} realms, {len(data['favourites'])} favourites, "
              f"{len(data['watch'])} watched, {len(data['groups'])} groups, {len(data['queries'])} saved filters, "
              f"{len(data['ledger'])} sales and purchases.", file=out)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

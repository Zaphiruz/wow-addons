"""Makes Shipshape's list of what class trainers sell, and at which level.

  python shipshape_spells.py                       data/shipshape_spells.json -> Shipshape/ShipshapeSpells.lua
  python shipshape_spells.py take <game> <file>... Wowhead's lists for one game -> data/shipshape_spells.json,
                                                   then the Lua file. <game> is classic or forever.

Shipshape/ShipshapeSpells.lua is generated: never edit it by hand.

Where the lists come from: Wowhead refuses scripts, so open
https://www.wowhead.com/<game>/spells/abilities/priest in a browser, paste
tools/shipshape_spells.js into its console and save the text it gives as a
file (several files for one game are fine: they are joined). That text is,
for each class, each spell name a trainer sells with every row of that name:
spell number, rank, level, price in copper, and whether a trainer sells it.

What `take` makes of a spell's rows is a ladder of steps, lowest rank first:

- A rank a trainer sells is one step: its number, level and price. Other
  rows of the same rank are copies the game uses elsewhere and are dropped.
- A rank no trainer sells is kept without a price: the first rank you start
  with or get from a talent, or a last rank that drops as a book. Shipshape
  needs them to tell which rank you have, and never offers them.
- A row with no rank number, when no trainer sells it and there is no
  rank 1, is where the ladder starts (on Forever some abilities come from
  elsewhere and only their later ranks are sold). Otherwise it is dropped.
- A spell with one step has no rank to speak of (a rogue's "Instant Poison
  II" is a spell of its own, which Wowhead calls rank 2).
- A ladder of several steps whose first is sold above rank 1 is left out:
  nothing says who has the rank before it (a hunter's Growl, whose first
  ranks the pet comes with).
"""
import json
import pathlib
import re
import sys
from urllib.parse import unquote

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "shipshape_spells.json"
LUA = ROOT / "Shipshape" / "ShipshapeSpells.lua"
GAMES = ("classic", "forever")
CLASSES = ("WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "SHAMAN", "MAGE", "WARLOCK", "DRUID")


class SpellsError(Exception):
    pass


def parse(text):
    """The text the browser snippet gives -> {CLASS: [(name, [row, ...]), ...]}.
    A row is (id, rank, level, cost, sold): rank 0 for none, cost -1 for none."""
    out = {}
    for part in text.strip().split("$"):
        cls, eq, body = part.partition("=")
        cls = cls.strip().upper()
        if not eq or cls not in CLASSES:
            raise SpellsError("not a class block: %r" % part[:40])
        groups = []
        for rec in body.split("!"):
            name, tilde, ranks = rec.partition("~")
            if not tilde:
                raise SpellsError("%s: not a spell: %r" % (cls, rec[:40]))
            rows = []
            for r in ranks.split("_"):
                f = r.split(".")
                if len(f) != 5:
                    raise SpellsError("%s %s: not a row: %r" % (cls, unquote(name), r))
                rows.append((int(f[0]), 0 if f[1] == "x" else int(f[1]), int(f[2]), int(f[3]), f[4] == "1"))
            groups.append((unquote(name), rows))
        if cls in out:
            raise SpellsError("%s is there twice" % cls)
        out[cls] = groups
    return out


def ladder(rows):
    """One spell's rows -> its steps, or None when no trainer sells any of it.
    A step is {"ids": [...], "rank": n, "level": n, "cost": n or None}."""
    def sold(r):
        return r[4] and r[3] >= 0 and r[2] > 0

    ranked = {}
    plain = []
    for r in rows:
        if r[1] > 0:
            ranked.setdefault(r[1], []).append(r)
        else:
            plain.append(r)
    steps = []
    for r in sorted((r for r in plain if sold(r)), key=lambda r: (r[2], r[0])):
        # A spell without ranks that a trainer sells. Two of one name are
        # two spells, and the caller gets a ladder for each.
        steps.append({"ids": [r[0]], "rank": 0, "level": r[2], "cost": r[3]})
    if steps and ranked:
        raise SpellsError("a spell sold both with and without ranks")
    if steps:
        return [[s] for s in steps]
    if not any(sold(r) for rs in ranked.values() for r in rs):
        return None
    out = []
    if 1 not in ranked and plain:
        # Where the ladder starts when the first rank isn't a numbered one.
        out.append({"ids": sorted(r[0] for r in plain), "rank": 0,
                    "level": max(0, min(r[2] for r in plain)), "cost": None})
    for n in sorted(ranked):
        got = sorted((r for r in ranked[n] if sold(r)), key=lambda r: r[0])
        if got:
            out.append({"ids": [got[0][0]], "rank": n, "level": got[0][2], "cost": got[0][3]})
        else:
            rs = ranked[n]
            out.append({"ids": sorted(r[0] for r in rs), "rank": n,
                        "level": max(0, min(r[2] for r in rs)), "cost": None})
    if len(out) == 1:
        out[0]["rank"] = 0
    elif out[0]["cost"] is not None and out[0]["rank"] > 1:
        return None
    return [out]


def build(parsed):
    """{CLASS: [(name, rows)]} -> {CLASS: [{"name", "steps"}]}, by first level sold, then name."""
    out = {}
    for cls in CLASSES:
        if cls not in parsed:
            raise SpellsError("no %s in the lists" % cls)
        spells = []
        for name, rows in parsed[cls]:
            try:
                ladders = ladder(rows)
            except SpellsError as e:
                raise SpellsError("%s %s: %s" % (cls, name, e))
            for steps in ladders or []:
                spells.append({"name": name, "steps": steps})
        if not spells:
            raise SpellsError("nothing sold to %s" % cls)
        spells.sort(key=lambda s: (min(st["level"] for st in s["steps"] if st["cost"] is not None), s["name"]))
        out[cls] = spells
    return out


def dump(data):
    """The JSON file's text: one spell on a line, so a change shows as a line."""
    lines = ["{"]
    for gi, game in enumerate(GAMES):
        lines.append('  "%s": {' % game)
        classes = [c for c in CLASSES if c in data.get(game, {})]
        for ci, cls in enumerate(classes):
            lines.append('    "%s": [' % cls)
            spells = data[game][cls]
            for si, s in enumerate(spells):
                lines.append("      " + json.dumps(s, ensure_ascii=False, separators=(", ", ": "))
                             + ("," if si < len(spells) - 1 else ""))
            lines.append("    ]" + ("," if ci < len(classes) - 1 else ""))
        lines.append("  }" + ("," if gi < len(GAMES) - 1 else ""))
    lines.append("}")
    return "\n".join(lines) + "\n"


def check(data):
    """Refuses data the addon couldn't read."""
    for game in GAMES:
        for cls, spells in data.get(game, {}).items():
            if cls not in CLASSES:
                raise SpellsError("%s: unknown class %s" % (game, cls))
            seen = {}
            for s in spells:
                steps = s["steps"]
                if not steps or not any(st["cost"] is not None for st in steps):
                    raise SpellsError("%s %s %s: nothing sold" % (game, cls, s["name"]))
                for st in steps:
                    if not st["ids"]:
                        raise SpellsError("%s %s %s: a step without a spell number" % (game, cls, s["name"]))
                    for i in st["ids"]:
                        if not isinstance(i, int) or i <= 0:
                            raise SpellsError("%s %s %s: bad spell number %r" % (game, cls, s["name"], i))
                        if i in seen:
                            raise SpellsError("%s %s: spell %d is in %s and %s" % (game, cls, i, seen[i], s["name"]))
                        seen[i] = s["name"]
                    if st["cost"] is not None and (st["cost"] < 0 or st["level"] <= 0):
                        raise SpellsError("%s %s %s: sold without a level or price" % (game, cls, s["name"]))


def lua(data):
    """The Lua file's text. A class is one string: spells apart by ';', steps
    by ',', a step is ids:rank:level:cost, ids apart by '/', no cost when no
    trainer sells it."""
    check(data)
    lines = [
        "-- Generated by tools/shipshape_spells.py from data/shipshape_spells.json.",
        "-- Never edit by hand. What each class's trainer sells: for every spell its",
        "-- ranks, lowest first, as ids:rank:level:cost (cost in copper, empty when",
        "-- no trainer sells that rank). Shipshape.lua reads the player's class only.",
        "ShipshapeSpells = {",
    ]
    for game in GAMES:
        lines.append("  %s = {" % game)
        for cls in CLASSES:
            spells = data.get(game, {}).get(cls)
            if not spells:
                continue
            text = ";".join(
                ",".join("%s:%d:%d:%s" % ("/".join(str(i) for i in st["ids"]), st["rank"], st["level"],
                                           "" if st["cost"] is None else st["cost"]) for st in s["steps"])
                for s in spells)
            if not re.fullmatch(r"[0-9:;,/]+", text):
                raise SpellsError("%s %s: unexpected character in the list" % (game, cls))
            lines.append('    %s = "%s",' % (cls, text))
        lines.append("  },")
    lines.append("}")
    return "\n".join(lines) + "\n"


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def main(argv):
    if argv[:1] == ["take"]:
        if len(argv) < 3 or argv[1] not in GAMES:
            sys.exit(__doc__)
        text = "$".join(pathlib.Path(p).read_text(encoding="utf-8").strip() for p in argv[2:])
        data = load() if DATA.is_file() else {}
        data[argv[1]] = build(parse(text))
        check(data)
        DATA.write_text(dump(data), encoding="utf-8", newline="\n")
        print("%s: %s" % (DATA.name, ", ".join(
            "%s %d spells" % (c, len(data[argv[1]][c])) for c in CLASSES)))
    elif argv:
        sys.exit(__doc__)
    data = load()
    LUA.write_text(lua(data), encoding="utf-8", newline="\n")
    print("%s: %d bytes" % (LUA.name, LUA.stat().st_size))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except SpellsError as e:
        sys.exit("shipshape_spells: %s" % e)

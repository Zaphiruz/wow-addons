"""Makes Shipshape's list of how much each buff gives, so an item whose buff
is no better than one you already have isn't asked for.

  python shipshape_buffs.py                          data/shipshape_buffs.json -> Shipshape/ShipshapeBuffs.lua
  python shipshape_buffs.py fetch <game> <build> <folder>
                                                     the game's tables, from wago.tools, into a folder
  python shipshape_buffs.py take <game> <folder>     those tables -> data/shipshape_buffs.json, then the Lua
                                                     file. <game> is classic or forever.

Shipshape/ShipshapeBuffs.lua is generated: never edit it by hand.

Where it comes from: the game's own data tables, which wago.tools publishes
for each build as CSV (https://wago.tools/db2/<Table>/csv?build=<build>, the
builds are listed at https://wago.tools/api/builds: wow_classic_era and
wowf). The tables stay out of the repository and are untrusted data: run
this with `python -I`.

What a buff gives is the effects of its spell that put an aura on you, each
turned into what it raises (`keys` below: a stat, armor, a resistance, spell
damage of a school, healing, attack power, health, mana, regeneration,
critical strike) and how much. An aura of every stat (Mark of the Wild) or
of several schools counts for each of them.

Two kinds of spell are kept:

- A buff: a spell that isn't passive and lasts a minute or more (or until
  cancelled, as an aura does), with at least one effect on the list.
- What an item casts (the item's "Use:"), for items whose buff can be
  compared. Food casts an eating spell that gives its buff through another
  spell, which is followed (two steps at most). Such a spell is marked
  "item": it only stands for the item, and doesn't count when it is on you
  (it is the eating itself). An effect an item's buff has that can't be
  compared (Enlarge's size; a dummy aside) is kept as "x", so the item is
  never taken to be matched.

An amount the tables can't give is "?" with the number of the effect: the
game is asked for it from the buff on you. That is Forever's food buff (one
Well Fed spell for every level of food: the food passes its amount on),
and anything that grows with a level.
"""
import csv
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "shipshape_buffs.json"
LUA = ROOT / "Shipshape" / "ShipshapeBuffs.lua"
GAMES = ("classic", "forever")
SHARED = ("SpellName", "SpellEffect", "SpellMisc", "SpellDuration", "ItemEffect")
TABLES = {"classic": SHARED, "forever": SHARED + ("ItemXItemEffect",)}

PASSIVE = 0x40               # the first attribute's bit for "always on"
LONG = 60000                 # a buff lasts at least this many milliseconds, or -1: until cancelled
AURA_EFFECTS = {"6", "35", "65", "119", "128", "129"}  # put an aura on you, or on your party or raid
IGNORED = {"0", "4"}         # no aura, and a dummy one: nothing to compare
PASS_ON = "227"              # a periodic trigger that passes its amount to the spell it casts
SCHOOLS = (1, 2, 4, 8, 16, 32, 64)


class BuffsError(Exception):
    pass


def keys(aura, misc, period=0):
    """What an aura raises, as keys: a list, empty when it can't be compared.
    A tick of mana (24) or health (8) every 5 seconds counts as so much in 5
    seconds, as Mageblood's does."""
    misc = int(misc)
    if aura in ("24", "8"):
        if int(period) != 5000 or aura == "24" and misc != 0:
            return []
        return ["m5"] if aura == "24" else ["h5"]
    if aura == "29":  # a stat; -1 is every stat
        return ["s%d" % s for s in range(5)] if misc == -1 else (["s%d" % misc] if 0 <= misc <= 4 else [])
    if aura in ("22", "558"):  # resistances, armor being the first school
        return [("ar" if b == 1 else "r%d" % b) for b in SCHOOLS if misc & b]
    if aura == "674":  # Forever's armor
        return ["ar"] if misc & 1 else []
    if aura == "13":  # damage done, by school
        return ["d%d" % b for b in SCHOOLS if misc & b]
    return {"135": ["he"], "99": ["ap"], "124": ["ra"], "34": ["hp"], "35": ["mp"], "418": ["mp"],
            "85": ["m5"], "84": ["h5"], "161": ["hc"], "52": ["cr"], "290": ["cr"], "57": ["sc"]}.get(aura, [])


def read_tables(folder, game):
    out = {}
    for name in TABLES[game]:
        path = pathlib.Path(folder) / (name + ".csv")
        if not path.is_file():
            raise BuffsError("no %s in %s (run fetch first)" % (path.name, folder))
        with open(path, encoding="utf-8", newline="") as f:
            out[name] = list(csv.DictReader(f))
        if not out[name]:
            raise BuffsError("%s is empty" % path.name)
    return out


def num(v):
    try:
        return float(v or 0)
    except ValueError:
        raise BuffsError("not a number: %r" % v)


def build(t, game):
    """The tables -> {spell: {"name", "gives": {key: amount or "?N"}, "item": bool}}."""
    names = {r["ID"]: r["Name_lang"] for r in t["SpellName"]}
    lasts = {r["ID"]: int(num(r["Duration"])) for r in t["SpellDuration"]}
    misc = {}
    for r in t["SpellMisc"]:
        if r.get("DifficultyID", "0") == "0":
            misc[r["SpellID"]] = r
    effects = {}
    for r in t["SpellEffect"]:
        if r.get("DifficultyID", "0") == "0":
            effects.setdefault(r["SpellID"], []).append(r)
    for es in effects.values():
        es.sort(key=lambda e: int(e["EffectIndex"]))

    def amount(e):
        if game == "classic":
            fixed = num(e.get("EffectRealPointsPerLevel")) == 0
            return num(e["EffectBasePoints"]) + num(e["EffectDieSides"]), fixed
        return num(e["EffectBasePointsF"]), num(e.get("ScalingClass")) == 0

    def long(spell):
        m = misc.get(spell)
        if not m or int(num(m["Attributes_0"])) & PASSIVE:
            return False
        d = lasts.get(m["DurationIndex"], 0)
        return d >= LONG or d == -1

    # Spells that get their amount from the spell that casts them.
    passes = set()
    for es in effects.values():
        for e in es:
            if e["EffectAura"] == PASS_ON and e["EffectTriggerSpell"] not in ("", "0"):
                passes.add(e["EffectTriggerSpell"])

    def own(spell, passed=None):
        """What a spell's own auras give: {key: amount}, with "x" for what can't be compared."""
        gives = {}
        for e in effects.get(spell, []):
            if e["Effect"] not in AURA_EFFECTS or e["EffectAura"] in IGNORED or e["EffectAura"] == PASS_ON:
                continue
            ks = keys(e["EffectAura"], e["EffectMiscValue_0"], num(e.get("EffectAuraPeriod")))
            if not ks:
                gives["x"] = 1
                continue
            n, fixed = amount(e)
            if passed is not None:
                n, fixed = passed, True
            elif spell in passes:
                fixed = False
            if not fixed:
                n = "?%d" % (int(e["EffectIndex"]) + 1)
            elif n <= 0:
                continue
            for k in ks:
                old = gives.get(k, 0)
                gives[k] = n if isinstance(n, str) or isinstance(old, str) else old + n
        return gives

    def through(spell, depth):
        """What the buffs a spell casts give: {key: amount}."""
        gives = {}
        for e in effects.get(spell, []):
            to = e["EffectTriggerSpell"]
            if to in ("", "0") or to == spell:
                continue
            passed = None
            if e["EffectAura"] == PASS_ON:
                n, fixed = amount(e)
                passed = n if fixed and n > 0 else None
            if long(to):
                got = own(to, passed)
            elif depth < 2:
                got = through(to, depth + 1)
            else:
                got = {}
            gives.update(got)
        return gives

    out = {}
    for spell in effects:
        if spell in names and long(spell):
            gives = own(spell)
            gives.pop("x", None)
            if gives:
                out[spell] = {"name": names[spell], "gives": gives, "item": False}

    if game == "classic":
        item_spells = {r["SpellID"] for r in t["ItemEffect"] if r["TriggerType"] == "0"}
    else:
        used = {r["ItemEffectID"] for r in t["ItemXItemEffect"]}
        item_spells = {r["SpellID"] for r in t["ItemEffect"] if r["TriggerType"] == "0" and r["ID"] in used}
    for spell in item_spells:
        if spell not in names:
            continue
        if long(spell):
            gives = own(spell)
            if any(k != "x" for k in gives):
                out[spell] = {"name": names[spell], "gives": gives, "item": False}
        else:
            gives = through(spell, 1)
            if any(k != "x" for k in gives):
                out[spell] = {"name": names[spell], "gives": gives, "item": True}
    return out


def dump(data):
    """The JSON file: one line for each spell, so a new build's changes read easily."""
    lines = ["{", '  "builds": %s,' % json.dumps(data.get("builds", {}), sort_keys=True)]
    games = [g for g in GAMES if g in data]
    for gi, game in enumerate(games):
        lines.append('  "%s": {' % game)
        spells = sorted(data[game], key=int)
        for i, s in enumerate(spells):
            lines.append("    %s: %s%s" % (json.dumps(s), json.dumps(data[game][s], sort_keys=True),
                                          "," if i < len(spells) - 1 else ""))
        lines.append("  }%s" % ("," if gi < len(games) - 1 else ""))
    lines.append("}")
    return "\n".join(lines) + "\n"


def packed(spells):
    """One game's spells as the Lua file has them: spell=key:amount,... with
    @ before the first key of one that only stands for an item."""
    out = []
    for s in sorted(spells, key=int):
        b = spells[s]
        gives = ",".join("%s:%s" % (k, v if isinstance(v, str) else "%g" % v) for k, v in sorted(b["gives"].items()))
        out.append("%s=%s%s" % (s, "@" if b["item"] else "", gives))
    return ";".join(out)


def lua(data):
    builds = data.get("builds", {})
    lines = [
        "-- How much each buff gives, for Shipshape: an item isn't asked for while a buff",
        "-- on you gives as much of everything the item's would. Made by",
        "-- tools/shipshape_buffs.py from data/shipshape_buffs.json and the game's own",
        "-- tables (%s): never edit it by hand." % ", ".join("%s %s" % (g, builds.get(g, "?")) for g in GAMES),
        "-- Each is spell=key:amount,...; @ marks a spell that only stands for an item",
        "-- (food's eating), and ?N an amount read from the Nth number of the buff on you.",
        "ShipshapeBuffs = {",
    ]
    for game in GAMES:
        if game in data:
            lines.append('  %s = "%s",' % (game, packed(data[game])))
    lines.append("}")
    return "\n".join(lines) + "\n"


def check(data):
    for game in GAMES:
        for s, b in data.get(game, {}).items():
            if not re.fullmatch(r"\d+", s) or not b["gives"]:
                raise BuffsError("%s: spell %s gives nothing" % (game, s))
            for k, v in b["gives"].items():
                if not re.fullmatch(r"[a-z][a-z0-9]*", k):
                    raise BuffsError("%s: spell %s: no such key %r" % (game, s, k))
                if not (isinstance(v, (int, float)) and v > 0 or isinstance(v, str) and re.fullmatch(r"\?\d+", v)):
                    raise BuffsError("%s: spell %s: %s is %r" % (game, s, k, v))


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def fetch(game, build_number, folder):
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if not re.fullmatch(r"[0-9.]+", build_number):
        raise BuffsError("not a build number: %r" % build_number)
    for name in TABLES[game]:
        url = "https://wago.tools/db2/%s/csv?build=%s" % (name, build_number)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=300) as r:
            body = r.read()
        if body[:1] == b"{":
            raise BuffsError("%s: %s" % (name, body[:200].decode("utf-8", "replace")))
        (folder / (name + ".csv")).write_bytes(body)
        print("%s: %d bytes" % (name, len(body)))
    (folder / "build.txt").write_text(build_number + "\n", encoding="utf-8")


def main(argv):
    if argv[:1] == ["fetch"]:
        if len(argv) != 4 or argv[1] not in GAMES:
            sys.exit(__doc__)
        fetch(argv[1], argv[2], argv[3])
        return
    if argv[:1] == ["take"]:
        if len(argv) != 3 or argv[1] not in GAMES:
            sys.exit(__doc__)
        game, folder = argv[1], pathlib.Path(argv[2])
        built = build(read_tables(folder, game), game)
        data = load() if DATA.is_file() else {}
        data[game] = built
        stamp = folder / "build.txt"
        data.setdefault("builds", {})[game] = stamp.read_text(encoding="utf-8").strip() if stamp.is_file() else "?"
        check(data)
        DATA.write_text(dump(data), encoding="utf-8", newline="\n")
        print("%s: %s %d spells (%d for items)" % (DATA.name, game, len(built), sum(b["item"] for b in built.values())))
    elif argv:
        sys.exit(__doc__)
    data = load()
    check(data)
    LUA.write_text(lua(data), encoding="utf-8", newline="\n")
    print("%s: %d bytes" % (LUA.name, LUA.stat().st_size))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except BuffsError as e:
        sys.exit("shipshape_buffs: %s" % e)

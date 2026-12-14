"""Makes Pantry's list of what restores health and mana, for its macros.

  python pantry_items.py                       data/pantry_items.json -> Pantry/PantryItems.lua
  python pantry_items.py take <game> <file>... Wowhead's tooltips for one game -> data/pantry_items.json,
                                               then the Lua file. <game> is classic or forever.

Pantry/PantryItems.lua is generated: never edit it by hand.

Where the list comes from: Wowhead refuses scripts, so open
https://www.wowhead.com/<game>/items/consumables/food-and-drinks in a browser,
paste tools/pantry_items.js into its console and save the text it gives as a
file (several files for one game are fine: they are joined). Each line of
that text is one item: its number, the list it was on, and its tooltip with
" | " between the lines.

What `take` keeps, by what the tooltip's one "Use:" line says and nothing
more. An item whose line says anything else is left out, so anything with a
catch never gets into a macro:

- food:    "Restores N health over S sec. Must remain seated while eating."
- water:   "Restores N mana over S sec. Must remain seated while drinking."
           An item that restores both at once is in both lists.
           Food and drink may also give a buff, in the words of BUFF below.
           That is marked "fed", or "skill" when all it raises is Fishing or
           Herbalism.
- potion:  on the potions list, "Restores N to M health." with a cooldown.
- mana:    the same for mana.
- stone:   a Healthstone: "Instantly restores N life."
- bandage: on the bandages list, "Heals N damage over S sec."

Left out on purpose: food that restores a share of your health (its worth
depends on who eats it), food that also makes you drunk, food and drink with
a buff that asks for more than a level (Blessed Sunfruit: the Argent Dawn),
potions that restore both health and mana, potions and bandages for
battlegrounds only, and potions that hurt you afterwards.

For each item the Lua file has its number, the level it needs, how much it
restores (the middle of a range, rounded), and whether it is conjured or has
a buff.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "pantry_items.json"
LUA = ROOT / "Pantry" / "PantryItems.lua"
GAMES = ("classic", "forever")
KINDS = ("food", "water", "potion", "mana", "stone", "bandage")
PAGES = ("food-and-drinks", "potions", "bandages", "name:Healthstone")

N = r"([\d,]+(?:\.\d+)?)"
# The buff some food and drink gives, after what it restores.
BUFF = (r"(?P<buff> If you spend at least \d+ sec(?:onds)? (?:eating|drinking),? you will become well fed and gain [^.]+\."
        r"(?: Additionally, experience gained from kills is increased by \d+%\.)?"
        r"| Also increases your \w+ by \d+ for \d+ min\."
        r"| Also restores \d+ (?:mana|health) every \d+ seconds for \d+ min\."
        r"| If you eat for \d+ seconds will also increase your \w+ by \d+ for \d+ min\.)?$")
SKILL = re.compile(r"\b(?:Fishing|Herbalism) skill\b", re.I)
FOOD = re.compile((r"^Use: Restores %s health over [\d.]+ sec\. Must remain seated while eating\." % N) + BUFF, re.I)
WATER = re.compile((r"^Use: Restores %s mana over [\d.]+ sec\. Must remain seated while drinking\." % N) + BUFF, re.I)
BOTH = re.compile((r"^Use: Restores %s health and %s mana over [\d.]+ sec\. Must remain seated while (?:eating|drinking)\." % (N, N)) + BUFF, re.I)
HEALTH = re.compile(r"^Use: Restores %s(?: to %s)? health\. \(\d+ Min Cooldown\)$" % (N, N))
MANA = re.compile(r"^Use: Restores %s(?: to %s)? mana\. \(\d+ Min Cooldown\)$" % (N, N))
STONE = re.compile(r"^Use: Instantly restores %s life\. \(\d+ Min Cooldown\)$" % N)
BANDAGE = re.compile(r"^Use: Heals %s damage over [\d.]+ sec\.$" % N)
# Names the game's makers left in for testing.
JUNK = re.compile(r"\[PH\]|\bDEP\b|\bTest\b|^OLD|Deprecated|^Monster - ")


class ItemsError(Exception):
    pass


def number(text):
    return float(text.replace(",", ""))


def amount(lo, hi=None):
    """How much it restores: the middle of a range, rounded half up."""
    lo = number(lo)
    hi = number(hi) if hi else lo
    return int((lo + hi) / 2 + 0.5)


def parse(text):
    """The text the browser snippet gives -> {kind: [item, ...]}.
    An item is {"id", "name", "level", "amount", "conjured"}, and "buff"
    ("fed" or "skill") for food and drink that gives one."""
    out = {k: {} for k in KINDS}
    seen = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        f = line.split("\t")
        if len(f) != 3 or not f[0].isdigit() or f[1] not in PAGES:
            raise ItemsError("not an item: %r" % line[:60])
        seen += 1
        item, page = int(f[0]), f[1]
        parts = [p.strip() for p in f[2].split("|")]
        parts = [p for p in parts if p]
        if not parts:
            raise ItemsError("item %d has no tooltip" % item)
        name = parts[0]
        if JUNK.search(name):
            continue
        uses = [p for p in parts if p.startswith("Use:")]
        if len(uses) != 1:
            continue
        use = uses[0]
        level = 1
        for p in parts:
            m = re.match(r"^Requires Level (\d+)$", p)
            if m:
                level = int(m.group(1))

        def keep(kind, n, buff=None):
            if n < 1:
                raise ItemsError("%s (%d) restores nothing" % (name, item))
            kept = {"id": item, "name": name, "level": level, "amount": n,
                    "conjured": "Conjured Item" in parts}
            if buff:
                if any(p.startswith("Requires ") and not re.match(r"^Requires Level \d+$", p) for p in parts):
                    return
                kept["buff"] = "skill" if SKILL.search(buff) else "fed"
            out[kind][item] = kept

        if page == "food-and-drinks":
            m = FOOD.match(use)
            if m:
                keep("food", amount(m.group(1)), m.group("buff"))
            m = WATER.match(use)
            if m:
                keep("water", amount(m.group(1)), m.group("buff"))
            m = BOTH.match(use)
            if m:
                keep("food", amount(m.group(1)), m.group("buff"))
                keep("water", amount(m.group(2)), m.group("buff"))
        elif page == "potions":
            m = HEALTH.match(use)
            if m:
                keep("potion", amount(m.group(1), m.group(2)))
            m = MANA.match(use)
            if m:
                keep("mana", amount(m.group(1), m.group(2)))
        elif page == "name:Healthstone":
            m = STONE.match(use)
            if m:
                keep("stone", amount(m.group(1)))
        elif page == "bandages":
            m = BANDAGE.match(use)
            if m:
                keep("bandage", amount(m.group(1)))
    if not seen:
        raise ItemsError("no items in that text")
    result = {}
    for k in KINDS:
        if not out[k]:
            raise ItemsError("nothing for %s: is a list missing from that text?" % k)
        result[k] = sorted(out[k].values(), key=lambda x: (x["level"], x["amount"], x["id"]))
    return result


def packed(items):
    """One kind's items as the Lua file writes them: id:level:amount, then :c
    after a conjured one, :b after one with a buff and :f after one whose buff
    only helps a skill such as Fishing. For one that is conjured and has a
    buff (Forever's Expiring Crab Cake) the buff is what counts."""
    def mark(i):
        return {"fed": ":b", "skill": ":f"}.get(i.get("buff"), ":c" if i["conjured"] else "")
    return ";".join("%d:%d:%d%s" % (i["id"], i["level"], i["amount"], mark(i)) for i in items)


def lua(data):
    lines = [
        "-- What restores health and mana, for Pantry's macros.",
        "-- Generated by tools/pantry_items.py from data/pantry_items.json: never edit it by hand.",
        "-- Each item is id:level:amount, with :c after a conjured one, :b after food or",
        "-- drink with a buff, and :f after one whose buff only helps a skill (Fishing).",
        "PantryItems = {",
    ]
    for game in GAMES:
        if game not in data:
            continue  # the first `take` of two: the other game comes next
        lines.append("  %s = {" % game)
        for kind in KINDS:
            lines.append('    %s = "%s",' % (kind, packed(data[game][kind])))
        lines.append("  },")
    lines.append("}")
    return "\n".join(lines) + "\n"


def write_lua():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    LUA.write_text(lua(data), encoding="utf-8", newline="\n")
    return data


def main(argv):
    if len(argv) >= 3 and argv[0] == "take":
        game = argv[1]
        if game not in GAMES:
            raise ItemsError("the game is classic or forever, not %r" % game)
        text = "\n".join(pathlib.Path(p).read_text(encoding="utf-8") for p in argv[2:])
        data = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}
        data[game] = parse(text)
        DATA.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    elif argv:
        raise ItemsError("usage: pantry_items.py [take <game> <file>...]")
    data = write_lua()
    for game in GAMES:
        if game in data:
            print(game + ": " + ", ".join("%d %s" % (len(data[game][k]), k) for k in KINDS))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except ItemsError as e:
        sys.exit("pantry_items: %s" % e)

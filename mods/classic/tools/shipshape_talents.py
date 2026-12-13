"""Makes Shipshape's list of what each talent changes on which spells.

  python shipshape_talents.py                          data/shipshape_talents.json -> Shipshape/ShipshapeTalents.lua
  python shipshape_talents.py fetch <game> <build> <folder>
                                                       the game's tables, from wago.tools, into a folder
  python shipshape_talents.py take <game> <folder>     those tables -> data/shipshape_talents.json, then the Lua
                                                       file. <game> is classic or forever.

Shipshape/ShipshapeTalents.lua is generated: never edit it by hand.

Where it comes from: the game's own data tables, which wago.tools publishes
for each build as CSV (https://wago.tools/db2/<Table>/csv?build=<build>, the
builds are listed at https://wago.tools/api/builds: wow_classic_era and
wowf). The tables stay out of the repository; the JSON file is what `take`
made of them.

How a talent says what it changes: a talent's spell has effects of two
kinds, "add to a number" (aura 107) and "add a percentage to a number" (aura
108). Each names the number (cast time, cooldown, cost, damage...) and has a
mask of four numbers. Every spell has a family (its class) and a mask of its
own, and the talent changes the spells of its family whose mask shares a bit
with the effect's. Only the class's own spells are kept: the ones on its
skill lines, which is what its spellbook holds (without the passive ones,
and on Classic Era without Season of Discovery's, numbered from 398196).

- Classic Era: a talent is a row of the Talent table, each rank a spell of
  its own with that rank's numbers. Its key is the row's number, which is
  what the game calls the talent's ID.
- Forever: a talent is a trait definition on the class's tree, with one
  spell. The numbers of its ranks are the points of a curve; a talent of
  one rank has the spell's own number. Its key is that spell's number.

What is left out, and `take` says each one: a talent you have to cast (the
change only holds while it is up), a talent that changes no number (it
reacts to something), and a kind of number this tool has no word for. A
change to damage, healing, crit or cast time skips a spell it can't mean
(a buff has no damage; a spell cast at once has no cast time).

`take` also reads each talent's text and says which of the class's spells it
names that the tables didn't give it. That is a list to read, not an error:
the text names spells for other reasons too.
"""
import csv
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "shipshape_talents.json"
LUA = ROOT / "Shipshape" / "ShipshapeTalents.lua"
GAMES = ("classic", "forever")
CLASSES = ("WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "SHAMAN", "MAGE", "WARLOCK", "DRUID")
CLASS_BIT = {"WARRIOR": 1, "PALADIN": 2, "HUNTER": 4, "ROGUE": 8, "PRIEST": 16, "SHAMAN": 64, "MAGE": 128,
             "WARLOCK": 256, "DRUID": 1024}
SHARED = ("SpellName", "Spell", "SpellEffect", "SpellClassOptions", "SpellMisc", "SpellPower", "SkillLine",
          "SkillRaceClassInfo", "SkillLineAbility")
TABLES = {
    "classic": SHARED + ("Talent", "TalentTab"),
    "forever": SHARED + ("SkillLineXTraitTree", "TraitNode", "TraitNodeXTraitNodeEntry", "TraitNodeEntry",
                         "TraitDefinition", "TraitDefinitionEffectPoints", "CurvePoint"),
}

FLAT, PCT = 107, 108
PASSIVE = 0x40            # the first attribute's bit for "always on"
CLASS_SKILLS = "7"        # the skill line category of a class's own spells
# Classic Era's tables also hold Season of Discovery's spells, which a
# Classic Era character can't have. They are numbered from 398196 up, and
# the highest spell of Classic Era's own classes is 31018.
SEASONAL_FROM = 300000
# The number an effect changes -> the word for it and what a flat amount is
# counted in. "spell" and "part" take their word from what the spell does.
OPS = {
    0: ("spell", ""), 1: ("duration", "ms"), 2: ("threat", ""), 3: ("part", ""), 4: ("charges", ""),
    5: ("range", "yd"), 6: ("radius", "yd"), 7: ("crit chance", "%"), 8: ("all", ""),
    9: ("pushback resistance", "%"), 10: ("cast time", "ms"), 11: ("cooldown", "ms"), 12: ("part", ""),
    14: ("cost", "power"), 15: ("crit damage", "%"), 16: ("hit chance", "%"), 17: ("targets", ""),
    18: ("chance", "%"), 19: ("time between ticks", "ms"), 21: ("global cooldown", "ms"), 22: ("over time", ""),
    23: ("part", ""), 28: ("dispel resistance", "%"),
}
PART = {3: 0, 12: 1, 23: 2}
POWERS = {0: "mana", 1: "rage", 2: "focus", 3: "energy"}  # rage is counted in tenths
DAMAGE_EFFECTS, HEAL_EFFECTS = {2, 9, 17, 31, 58, 121}, {10, 67, 75}
DAMAGE_AURAS, HEAL_AURAS, TRIGGER_AURA = {3, 53, 89}, {8}, 23
AREA_EFFECTS = {27, 179}  # a spell that leaves an area on the ground; on Forever another spell does its work

LABEL = re.compile(r"[a-z]+( [a-z]+)*")
VALUE = re.compile(r"[+-]\d+(\.\d+)?(%|s| min| yd)?")


class TalentsError(Exception):
    pass


def read_tables(folder, game):
    out = {}
    for name in TABLES[game]:
        path = pathlib.Path(folder) / (name + ".csv")
        if not path.is_file():
            raise TalentsError("no %s in %s (run fetch first)" % (path.name, folder))
        with open(path, encoding="utf-8", newline="") as f:
            out[name] = list(csv.DictReader(f))
        if not out[name]:
            raise TalentsError("%s is empty" % path.name)
    return out


def number(v):
    """+5, -0.5, +2.25: the sign always, and no more decimals than it needs."""
    text = ("%+.2f" % v).rstrip("0").rstrip(".")
    return "+0" if text in ("+", "-", "-0") else text


def amount(kind, unit, v):
    if kind == PCT or unit == "%":
        return number(v) + "%"
    if unit == "ms":
        secs = v / 1000.0
        if abs(secs) >= 60 and secs % 60 == 0:
            return number(secs / 60) + " min"
        return number(secs) + "s"
    if unit == "yd":
        return number(v) + " yd"
    return number(v)


class Game:
    """One game's tables, indexed the way the questions are asked."""

    def __init__(self, tables, game):
        self.game = game
        self.names = {int(r["ID"]): r["Name_lang"] for r in tables["SpellName"]}
        self.texts = {int(r["ID"]): r["Description_lang"] or "" for r in tables["Spell"]}
        self.misc = {int(r["SpellID"]): r for r in tables["SpellMisc"] if r["DifficultyID"] == "0"}
        self.family = {}
        for r in tables["SpellClassOptions"]:
            self.family[int(r["SpellID"])] = (
                int(r["SpellClassSet"]), tuple(int(r["SpellClassMask_%d" % i]) & 0xFFFFFFFF for i in range(4)))
        self.effects = {}
        for r in tables["SpellEffect"]:
            if r["DifficultyID"] == "0":
                self.effects.setdefault(int(r["SpellID"]), []).append(r)
        for rows in self.effects.values():
            rows.sort(key=lambda r: int(r["EffectIndex"]))
        self.power = {}
        self.priced = set()  # spells the player pays for: at least one whole point of something
        for r in tables["SpellPower"]:
            if int(r["ManaCost"]) > 0 or float(r["PowerCostPct"]) > 0:
                self.power.setdefault(int(r["SpellID"]), int(r["PowerType"]))
                # Rage is counted in tenths: the hidden half of Execute "costs" a tenth.
                if float(r["PowerCostPct"]) > 0 or int(r["ManaCost"]) >= (10 if r["PowerType"] == "1" else 1):
                    self.priced.add(int(r["SpellID"]))
        lines = {r["ID"] for r in tables["SkillLine"] if r["CategoryID"] == CLASS_SKILLS}
        bit_class = {bit: cls for cls, bit in CLASS_BIT.items()}
        self.line_class = {r["SkillID"]: bit_class[int(r["ClassMask"])] for r in tables["SkillRaceClassInfo"]
                           if r["SkillID"] in lines and int(r["ClassMask"]) in bit_class}
        self.spells = {cls: set() for cls in CLASSES}  # what each class's spellbook can hold
        for r in tables["SkillLineAbility"]:
            cls = self.line_class.get(r["SkillLine"])
            # Passive spells are the talents themselves and hidden helpers: no
            # tooltip of theirs is one the player reads a talent's change on.
            spell = int(r["Spell"])
            if cls and spell in self.names and not self.passive(spell) and not (
                    game == "classic" and spell >= SEASONAL_FROM):
                self.spells[cls].add(spell)

    def points(self, e):
        if self.game == "classic":
            return int(e["EffectBasePoints"]) + int(e["EffectDieSides"])
        return float(e["EffectBasePointsF"])

    def passive(self, spell):
        row = self.misc.get(spell)
        return bool(row) and bool(int(row["Attributes_0"]) & PASSIVE)

    def instant(self, spell):
        row = self.misc.get(spell)
        return not row or int(row["CastingTimeIndex"]) <= 1

    def word(self, e, deep=True):
        """What one effect of a spell does: ("damage" or "healing" or None, over time?)."""
        effect, aura = int(e["Effect"]), int(e["EffectAura"])
        if effect in DAMAGE_EFFECTS:
            return "damage", False
        if effect in HEAL_EFFECTS:
            return "healing", False
        if aura in DAMAGE_AURAS:
            return "damage", True
        if aura in HEAL_AURAS:
            return "healing", True
        if aura == TRIGGER_AURA and deep:
            # A channelled spell does its work through the spell it sets off.
            for t in self.effects.get(int(e["EffectTriggerSpell"]), []):
                w, _ = self.word(t, False)
                if w:
                    return w, True
        return None, False

    def words(self, spell, over_time=False):
        got = set()
        for e in self.effects.get(spell, []):
            w, periodic = self.word(e)
            if w and (periodic or not over_time):
                got.add(w)
        return " and ".join(sorted(got))

    def gain(self, effects):
        """The one thing these effects give you (rage, energy, mana), or None."""
        powers = {int(e["EffectMiscValue_0"]) for e in effects if int(e["Effect"]) == 30 or int(e["EffectAura"]) == 24}
        if len(powers) == 1 and min(powers) in POWERS:
            return min(powers)

    def area(self, spell):
        return any(int(e["Effect"]) in AREA_EFFECTS for e in self.effects.get(spell, []))

    def label(self, op, kind, spell, text=""):
        """The words for one change on one spell and what its amount counts in,
        or None when the change can't mean anything for that spell. `text` is
        the talent's own, for a spell whose effects don't say what it does."""
        what, unit = OPS[op]
        said = [w for w, part in (("damage", "damage"), ("healing", "heal")) if part in text.lower()]
        said = said[0] if len(said) == 1 else ""
        if what == "spell":
            what = self.words(spell) or (self.area(spell) and (said or "damage"))
        elif what == "all":
            what = self.words(spell)
            if not what:
                power = self.gain(self.effects.get(spell, []))
                if power is not None:
                    return POWERS[power], "rage" if power == 1 else ""
                what = "effect"
        elif what == "over time":
            what = self.words(spell, True) or (self.area(spell) and (said or "damage"))
            what = what and what + " over time"
        elif what == "part":
            part = [e for e in self.effects.get(spell, []) if int(e["EffectIndex"]) == PART[op]]
            if part and not self.word(part[0])[0] and self.gain(part) is not None:
                power = self.gain(part)
                return POWERS[power], "rage" if power == 1 else ""
            what = part and (self.word(part[0])[0] or "effect")
        elif what in ("crit chance", "crit damage"):
            if not self.words(spell) and not self.area(spell):
                return None
        elif what == "cast time":
            if self.instant(spell):
                return None
        elif what == "cost":
            if spell not in self.power:
                return None
            if kind == FLAT:
                power = self.power[spell]
                if power not in POWERS:
                    return None
                return POWERS[power] + " cost", "rage" if power == 1 else ""
            unit = ""
        if not what:
            return None
        return what, unit


def talents_of(tables, g):
    """Each talent of the game as (class, key, name, text, spell, [the spell of each rank] or None,
    {effect index: [amount for each rank]} or None, ranks)."""
    out = []
    if g.game == "classic":
        bit_class = {bit: cls for cls, bit in CLASS_BIT.items()}
        tabs = {r["ID"]: bit_class.get(int(r["ClassMask"])) for r in tables["TalentTab"]}
        for t in tables["Talent"]:
            cls = tabs.get(t["TabID"])
            ranks = [int(t["SpellRank_%d" % i]) for i in range(9) if int(t["SpellRank_%d" % i])]
            if cls and ranks:
                out.append((cls, int(t["ID"]), g.names.get(ranks[0], ""), g.texts.get(ranks[0], ""), ranks[0], ranks,
                            None, len(ranks)))
        return out
    tree_class = {r["TraitTreeID"]: g.line_class.get(r["SkillLineID"]) for r in tables["SkillLineXTraitTree"]}
    defs = {r["ID"]: r for r in tables["TraitDefinition"]}
    entries = {r["ID"]: r for r in tables["TraitNodeEntry"]}
    nodes = {r["ID"]: r for r in tables["TraitNode"]}
    curves = {}
    for r in tables["CurvePoint"]:
        curves.setdefault(r["CurveID"], []).append((float(r["Pos_0"]), float(r["Pos_1"])))
    points = {}
    for r in tables["TraitDefinitionEffectPoints"]:
        points.setdefault(r["TraitDefinitionID"], {})[int(r["EffectIndex"])] = (r["OperationType"], r["CurveID"])
    for x in sorted(tables["TraitNodeXTraitNodeEntry"], key=lambda r: (int(r["TraitNodeID"]), int(r["TraitNodeEntryID"]))):
        node, entry = nodes.get(x["TraitNodeID"]), entries.get(x["TraitNodeEntryID"])
        cls = node and tree_class.get(node["TraitTreeID"])
        d = entry and defs.get(entry["TraitDefinitionID"])
        if not cls or not d or not int(d["SpellID"]):
            continue
        spell, ranks = int(d["SpellID"]), max(1, int(entry["MaxRanks"]))
        by_rank = {}
        for index, (op, curve) in points.get(d["ID"], {}).items():
            pts = sorted(curves.get(curve, []))
            if op != "0" or not pts:
                by_rank[index] = None  # worked out some other way than "the curve's number"
                continue
            by_rank[index] = [at(pts, r) for r in range(1, ranks + 1)]
        out.append((cls, spell, d.get("OverrideName_lang") or g.names.get(spell, ""),
                    d.get("OverrideDescription_lang") or g.texts.get(spell, ""), spell, None, by_rank, ranks))
    return out


def at(pts, x):
    """A curve's height at x: its points are joined by straight lines."""
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x1 != x0 else y1
    return pts[-1][1]


def named(text, names):
    """The names found in a text as whole words, the longest first, so "Heal"
    isn't found inside "Greater Heal"."""
    found = []
    for name in sorted(names, key=lambda n: (-len(n), n)):
        pattern = r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])"
        if re.search(pattern, text):
            found.append(name)
            text = re.sub(pattern, " ", text)
    return sorted(found)


def build(tables, game):
    """The game's tables -> ({CLASS: [talent]}, notes). A talent is {"name", "key",
    "spell", "changes"}; a change is {"label", "values", "spells"}: the amount at
    each rank as text, and the spells as {"name", "ids"}. Notes say what was left out."""
    g = Game(tables, game)
    out = {cls: [] for cls in CLASSES}
    notes, seen = [], {}
    for cls, key, name, text, spell, rank_spells, by_rank, ranks in talents_of(tables, g):
        who = "%s %s" % (cls, name or spell)
        if (cls, key) in seen:
            continue  # the same talent at two places on the tree
        seen[(cls, key)] = True
        book = {}    # spell name -> every spell of the class with that name
        for s in g.spells[cls]:
            book.setdefault(g.names[s], set()).add(s)
        mentioned = named(text, set(book) - {name})
        effects = [e for e in g.effects.get(spell, []) if int(e["EffectAura"]) in (FLAT, PCT)
                   and any(int(e["EffectSpellClassMask_%d" % i]) for i in range(4))]
        if not name:
            notes.append("%s: left out, it has no name" % who)
            continue
        if not effects:
            if mentioned:
                notes.append("%s: changes no number; its text names %s" % (who, ", ".join(mentioned)))
            continue
        if not g.passive(spell):
            notes.append("%s: left out, it is cast (its change only holds while it is up)" % who)
            continue
        family = g.family.get(spell, (0,))[0]
        found = {}   # (label, values) -> {spell name: set of ids}, in the order first met
        order = []
        sums = {}    # (label, values) -> the amounts as numbers
        for position, e in enumerate(effects):
            kind, op, index = int(e["EffectAura"]), int(e["EffectMiscValue_0"]), int(e["EffectIndex"])
            if op not in OPS:
                notes.append("%s: no word for the number it changes (%d)" % (who, op))
                continue
            if rank_spells:
                amounts = []
                for r in rank_spells:
                    same = [x for x in g.effects.get(r, []) if int(x["EffectIndex"]) == index
                            and int(x["EffectAura"]) == kind and int(x["EffectMiscValue_0"]) == op]
                    amounts.append(g.points(same[0]) if same else None)
            elif index in by_rank:
                amounts = by_rank[index] or [None]
            else:
                amounts = [g.points(e)] * ranks
            if any(a is None for a in amounts):
                notes.append("%s: a change is left out, its ranks don't all have it" % who)
                continue
            if not any(amounts):
                continue
            mask = [int(e["EffectSpellClassMask_%d" % i]) & 0xFFFFFFFF for i in range(4)]
            here = []
            for s in sorted(g.spells[cls]):
                fam = g.family.get(s)
                if not fam or fam[0] != family or not any(a & b for a, b in zip(mask, fam[1])):
                    continue
                got = g.label(op, kind, s, text)
                if not got:
                    continue
                label, unit = got
                scale = 0.1 if unit == "rage" and kind == FLAT else 1  # the game counts rage in tenths
                values = tuple(amount(kind, unit, a * scale) for a in amounts)
                sums[(label, values)] = (kind, tuple(amounts))
                here.append(((label, values), s))
            for k, s in sorted(here, key=lambda x: (x[0][0], x[1])):
                if k not in found:
                    found[k] = {}
                    order.append(k)
                found[k].setdefault(g.names[s], set()).add(s)
        # Two changes of one number that add up to nothing say nothing (Classic
        # Era's Booming Voice has a cost change and its opposite).
        for i, a in enumerate(order):
            for b in order[i + 1:]:
                if a[0] == b[0] and sums[a][0] == sums[b][0] and all(x + y == 0 for x, y in zip(sums[a][1], sums[b][1])):
                    for spell_name in set(found[a]) & set(found[b]):
                        del found[a][spell_name]
                        del found[b][spell_name]
        # Damage and the same amount of damage over time is one thing to say.
        for (label, values) in list(found):
            if not label.endswith(" over time"):
                continue
            plain = label[:-len(" over time")]
            for spell_name in list(found[(label, values)]):
                if any(spell_name in found.get((other, values), {}) for other in (plain, "damage and healing")):
                    del found[(label, values)][spell_name]
        # A spell's work is often done by a hidden spell of the same name, and
        # that is the one a talent's mask has: Prayer of Mending's healing, each
        # bolt of Penance, Holy Shock's two halves. The tooltip the player reads
        # is the cast spell's, so a change to a hidden spell is said on all of
        # the class's spells of its name. Hidden means it costs nothing: two
        # spells of one name that each have a cost (a bear's Swipe and a cat's)
        # are two spells of the player's own, and stay apart.
        changes = []
        for k in order:
            if found[k]:
                changes.append({"label": k[0], "values": list(k[1]), "spells": [
                    {"name": n, "ids": sorted(ids | book[n] if any(i not in g.priced for i in ids) else ids)}
                    for n, ids in sorted(found[k].items())]})
        given = {s["name"] for c in changes for s in c["spells"]}
        missing = [m for m in mentioned if m not in given]
        if missing:
            notes.append("%s: its text names %s; the tables give it %s" % (
                who, ", ".join(missing), ", ".join(sorted(given)) or "nothing"))
        if changes:
            out[cls].append({"name": name, "key": key, "spell": spell, "changes": changes})
    for cls in CLASSES:
        out[cls].sort(key=lambda t: (t["name"], t["key"]))
    return out, notes


def dump(data):
    """The JSON file's text: one talent on a line, so a change shows as a line."""
    lines = ["{", '  "builds": %s,' % json.dumps(data.get("builds", {}), sort_keys=True)]
    for gi, game in enumerate(GAMES):
        lines.append('  "%s": {' % game)
        classes = [c for c in CLASSES if c in data.get(game, {})]
        for ci, cls in enumerate(classes):
            lines.append('    "%s": [' % cls)
            talents = data[game][cls]
            for ti, t in enumerate(talents):
                lines.append("      " + json.dumps(t, ensure_ascii=False, separators=(", ", ": "))
                             + ("," if ti < len(talents) - 1 else ""))
            lines.append("    ]" + ("," if ci < len(classes) - 1 else ""))
        lines.append("  }" + ("," if gi < len(GAMES) - 1 else ""))
    lines.append("}")
    return "\n".join(lines) + "\n"


def check(data):
    """Refuses data the addon couldn't read."""
    def whole(v):
        return isinstance(v, int) and not isinstance(v, bool) and v > 0

    for game in GAMES:
        for cls, talents in data.get(game, {}).items():
            if cls not in CLASSES:
                raise TalentsError("%s: unknown class %s" % (game, cls))
            keys = set()
            for t in talents:
                who = "%s %s %s" % (game, cls, t.get("name"))
                if not whole(t.get("key")) or not whole(t.get("spell")):
                    raise TalentsError("%s: bad key or spell number" % who)
                if t["key"] in keys:
                    raise TalentsError("%s: its key is there twice" % who)
                keys.add(t["key"])
                if not t.get("changes"):
                    raise TalentsError("%s: no changes" % who)
                ranks = len(t["changes"][0]["values"])
                for c in t["changes"]:
                    if not LABEL.fullmatch(c["label"]):
                        raise TalentsError("%s: the addon can't read the label %r" % (who, c["label"]))
                    if not c["values"] or len(c["values"]) != ranks:
                        raise TalentsError("%s: not one amount for each rank" % who)
                    for v in c["values"]:
                        if not VALUE.fullmatch(v):
                            raise TalentsError("%s: the addon can't read the amount %r" % (who, v))
                    if not c["spells"]:
                        raise TalentsError("%s: a change of no spell" % who)
                    for s in c["spells"]:
                        if not s["ids"] or not all(whole(i) for i in s["ids"]):
                            raise TalentsError("%s: bad spell numbers for %s" % (who, s.get("name")))


def packed(talents):
    """One class as a string: the sets of spells, then '#', then the talents.
    A set is the numbers of one spell's ranks apart by '/', sets apart by ','.
    Talents are apart by ';': key:spell, then each change after a '|' as
    label~amounts~sets, the amounts (one for each rank) apart by '/' and the
    sets as their places in the list, from 1, apart by ','."""
    sets, place, parts = [], {}, []
    for t in talents:
        text = "%d:%d" % (t["key"], t["spell"])
        for c in t["changes"]:
            at_ = []
            for s in c["spells"]:
                ids = "/".join(str(i) for i in s["ids"])
                if ids not in place:
                    sets.append(ids)
                    place[ids] = len(sets)
                at_.append(str(place[ids]))
            text += "|%s~%s~%s" % (c["label"], "/".join(c["values"]), ",".join(at_))
        parts.append(text)
    return ",".join(sets) + "#" + ";".join(parts)


def lua(data):
    check(data)
    builds = data.get("builds", {})
    lines = [
        "-- Generated by tools/shipshape_talents.py from data/shipshape_talents.json.",
        "-- Never edit by hand. What each talent changes on which spells, from the",
        "-- game's own tables (%s)." % ", ".join("%s %s" % (g, builds.get(g, "?")) for g in GAMES),
        "-- A class is one string: its sets of spells (one spell's ranks apart by '/',",
        "-- sets apart by ','), then '#', then its talents apart by ';'. A talent is",
        "-- key:spell and, after each '|', a change as label~amounts~sets: the amount at",
        "-- each rank apart by '/', and the sets by their place in the list. The",
        "-- key is the talent's ID on Classic Era and its spell on Forever.",
        "ShipshapeTalents = {",
    ]
    for game in GAMES:
        lines.append("  %s = {" % game)
        for cls in CLASSES:
            talents = data.get(game, {}).get(cls)
            if not talents:
                continue
            text = packed(talents)
            if not re.fullmatch(r"[0-9a-z:;,/|~#+. %-]+", text):
                raise TalentsError("%s %s: unexpected character in the list" % (game, cls))
            lines.append('    %s = "%s",' % (cls, text))
        lines.append("  },")
    lines.append("}")
    return "\n".join(lines) + "\n"


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def fetch(game, build, folder):
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if not re.fullmatch(r"[0-9.]+", build):
        raise TalentsError("not a build number: %r" % build)
    for name in TABLES[game]:
        url = "https://wago.tools/db2/%s/csv?build=%s" % (name, build)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=300) as r:
            body = r.read()
        if body[:1] == b"{":
            raise TalentsError("%s: %s" % (name, body[:200].decode("utf-8", "replace")))
        (folder / (name + ".csv")).write_bytes(body)
        print("%s: %d bytes" % (name, len(body)))
    (folder / "build.txt").write_text(build + "\n", encoding="utf-8")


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
        built, notes = build(read_tables(folder, game), game)
        data = load() if DATA.is_file() else {}
        data[game] = built
        stamp = folder / "build.txt"
        data.setdefault("builds", {})[game] = stamp.read_text(encoding="utf-8").strip() if stamp.is_file() else "?"
        check(data)
        DATA.write_text(dump(data), encoding="utf-8", newline="\n")
        for n in notes:
            print("  " + n)
        print("%s: %s" % (DATA.name, ", ".join("%s %d talents" % (c, len(built[c])) for c in CLASSES)))
    elif argv:
        sys.exit(__doc__)
    data = load()
    LUA.write_text(lua(data), encoding="utf-8", newline="\n")
    print("%s: %d bytes" % (LUA.name, LUA.stat().st_size))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except TalentsError as e:
        sys.exit("shipshape_talents: %s" % e)

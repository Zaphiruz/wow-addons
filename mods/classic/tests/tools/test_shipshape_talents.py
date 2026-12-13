"""Tests for tools/shipshape_talents.py and the data file it writes.
Run: python -m unittest discover -s mods/classic/tests/tools"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]  # mods/classic
sys.path.insert(0, str(ROOT / "tools"))
import shipshape_talents as st  # noqa: E402

PCT, FLAT = 108, 107


class Fake:
    """A few rows of the game's tables, with only the columns the tool reads.
    It starts with a priest (family 6) whose spells are on skill line 56."""

    def __init__(self, game):
        self.game = game
        self.t = {name: [] for name in st.TABLES[game]}
        self.class_("PRIEST", 16, 56)
        self.n = 900000

    def class_(self, name, bit, line):
        self.t["SkillLine"].append({"ID": str(line), "CategoryID": "7"})
        self.t["SkillRaceClassInfo"].append({"SkillID": str(line), "ClassMask": str(bit)})
        if self.game == "classic":
            self.t["TalentTab"].append({"ID": str(line + 1000), "ClassMask": str(bit)})
        else:
            self.t["SkillLineXTraitTree"].append({"SkillLineID": str(line), "TraitTreeID": str(line + 1000)})

    def spell(self, id, name, family=6, mask=(0, 0, 0, 0), effects=(), line=56, passive=False, cast=1,
              power=None, cost=0, text=""):
        t = self.t
        t["SpellName"].append({"ID": str(id), "Name_lang": name})
        t["Spell"].append({"ID": str(id), "Description_lang": text})
        t["SpellMisc"].append({"SpellID": str(id), "DifficultyID": "0", "Attributes_0": "64" if passive else "0",
                               "CastingTimeIndex": str(cast)})
        if family:
            row = {"SpellID": str(id), "SpellClassSet": str(family)}
            for i in range(4):
                row["SpellClassMask_%d" % i] = str(mask[i])
            t["SpellClassOptions"].append(row)
        if power is not None:
            t["SpellPower"].append({"SpellID": str(id), "PowerType": str(power), "ManaCost": str(cost), "PowerCostPct": "0"})
        if line:
            t["SkillLineAbility"].append({"SkillLine": str(line), "Spell": str(id)})
        for i, e in enumerate(effects):
            self.effect(id, i, **e)

    def effect(self, spell, index, effect=6, aura=0, misc=0, points=0, mask=(0, 0, 0, 0), trigger=0):
        row = {"SpellID": str(spell), "DifficultyID": "0", "EffectIndex": str(index), "Effect": str(effect),
               "EffectAura": str(aura), "EffectMiscValue_0": str(misc), "EffectTriggerSpell": str(trigger)}
        for i in range(4):
            row["EffectSpellClassMask_%d" % i] = str(mask[i])
        if self.game == "classic":
            row["EffectBasePoints"], row["EffectDieSides"] = str(points - 1), "1"
        else:
            row["EffectBasePointsF"] = str(points)
        self.t["SpellEffect"].append(row)

    def talent(self, key, name, changes, ranks=None, family=6, passive=True, line=56, text=""):
        """changes: (aura, op, [value for each rank], mask). On Classic Era each
        rank is a spell (`ranks`); on Forever one spell (`key`) has a curve."""
        t = self.t
        count = len(changes[0][2])
        if self.game == "classic":
            ranks = ranks or [key * 10 + i for i in range(count)]
            for r, spell in enumerate(ranks):
                self.spell(spell, name, family=family, line=0, passive=passive, text=text,
                           effects=[dict(aura=a, misc=op, points=v[r], mask=m) for a, op, v, m in changes])
            row = {"ID": str(key), "TabID": str(line + 1000)}
            for i in range(9):
                row["SpellRank_%d" % i] = str(ranks[i]) if i < len(ranks) else "0"
            t["Talent"].append(row)
            return
        self.spell(key, name, family=family, line=0, passive=passive, text=text,
                   effects=[dict(aura=a, misc=op, points=v[-1], mask=m) for a, op, v, m in changes])
        self.n += 1
        n = str(self.n)
        t["TraitDefinition"].append({"ID": n, "SpellID": str(key), "OverrideName_lang": ""})
        t["TraitNodeEntry"].append({"ID": n, "TraitDefinitionID": n, "MaxRanks": str(count)})
        t["TraitNode"].append({"ID": n, "TraitTreeID": str(line + 1000)})
        t["TraitNodeXTraitNodeEntry"].append({"TraitNodeID": n, "TraitNodeEntryID": n})
        for i, (_, _, values, _) in enumerate(changes):
            if count == 1:
                continue  # a talent of one rank has no curve: its number is the spell's own
            t["TraitDefinitionEffectPoints"].append({"TraitDefinitionID": n, "EffectIndex": str(i), "OperationType": "0",
                                                      "CurveID": n + str(i)})
            for r, v in enumerate(values):
                t["CurvePoint"].append({"CurveID": n + str(i), "Pos_0": str(r + 1) + ".0", "Pos_1": str(float(v))})

    def build(self):
        return st.build(self.t, self.game)


HEAL, DAMAGE, DOT, HOT = dict(effect=10), dict(effect=2), dict(aura=3), dict(aura=8)


def both(test):
    def run(self):
        for game in st.GAMES:
            with self.subTest(game=game):
                test(self, Fake(game))
    return run


def changes_of(fake, talent=0):
    data, _ = fake.build()
    return [(c["label"], " ".join(c["values"]), [s["name"] for s in c["spells"]])
            for c in data["PRIEST"][talent]["changes"]]


class BuildTest(unittest.TestCase):
    @both
    def test_a_talent_changes_the_class_spells_its_mask_matches(self, f):
        f.class_("MAGE", 128, 6)
        f.spell(139, "Renew", mask=(64, 0, 0, 0), effects=[HOT])
        f.spell(6074, "Renew", mask=(64, 0, 0, 0), effects=[HOT])
        f.spell(2050, "Lesser Heal", mask=(0, 4, 0, 0), effects=[HEAL])       # another mask
        f.spell(122, "Frost Nova", family=3, mask=(64, 0, 0, 0), line=6)       # a mage's spell with the same mask
        f.spell(30000, "Renew", mask=(64, 0, 0, 0), effects=[HOT], line=0)     # a copy no class has
        f.talent(406, "Improved Renew", [(PCT, 8, [5, 10, 15], (64, 0, 0, 0))], ranks=[14908, 15020, 17191])
        data, notes = f.build()
        self.assertEqual(data["MAGE"], [])
        self.assertEqual(data["PRIEST"], [{
            "name": "Improved Renew", "key": 406, "spell": 14908 if f.game == "classic" else 406,
            "changes": [{"label": "healing", "values": ["+5%", "+10%", "+15%"],
                         "spells": [{"name": "Renew", "ids": [139, 6074]}]}],
        }])

    @both
    def test_a_change_to_a_hidden_spell_of_the_same_name_is_the_cast_spells_too(self, f):
        # Prayer of Mending: the spell you cast only starts it, and a hidden
        # spell of the same name does the healing. A talent's mask has the
        # hidden one; the tooltip the player reads is the cast one's.
        f.spell(33076, "Prayer of Mending", mask=(0, 32, 0, 0), effects=[dict(effect=3)], power=0, cost=210)
        f.spell(33110, "Prayer of Mending", mask=(0, 0, 0, 8), effects=[HEAL])
        f.spell(139, "Renew", mask=(64, 0, 0, 0), effects=[HOT])
        f.spell(44000, "Prayer of Mending", mask=(0, 0, 0, 8), effects=[HEAL], line=0)  # a copy no class has
        f.talent(900, "Twin Disciplines", [(PCT, 0, [1, 2], (0, 0, 0, 8))])
        f.talent(901, "Mental Agility", [(PCT, 14, [3, 6], (0, 32, 0, 0))])
        data, _ = f.build()
        self.assertEqual([(t["name"], t["changes"]) for t in data["PRIEST"]], [
            ("Mental Agility", [{"label": "cost", "values": ["+3%", "+6%"],
                                 "spells": [{"name": "Prayer of Mending", "ids": [33076]}]}]),
            ("Twin Disciplines", [{"label": "healing", "values": ["+1%", "+2%"],
                                   "spells": [{"name": "Prayer of Mending", "ids": [33076, 33110]}]}]),
        ])

    @both
    def test_two_spells_you_cast_with_one_name_stay_apart(self, f):
        # A bear's Swipe costs rage and a cat's costs energy: two spells of the
        # player's own, and a talent for one says nothing of the other.
        f.spell(779, "Swipe", mask=(1, 0, 0, 0), effects=[DAMAGE], power=1, cost=200)
        f.spell(41128, "Swipe", mask=(2, 0, 0, 0), effects=[DAMAGE], power=3, cost=50)
        f.talent(900, "Savage Fury", [(PCT, 0, [10, 20], (1, 0, 0, 0))])
        self.assertEqual(f.build()[0]["PRIEST"][0]["changes"][0]["spells"], [{"name": "Swipe", "ids": [779]}])

    @both
    def test_a_tenth_of_a_point_of_rage_is_no_cost(self, f):
        # Execute is cast as one spell and hits as another, which "costs" a tenth of a point.
        f.spell(5308, "Execute", mask=(1, 0, 0, 0), effects=[dict(effect=3)], power=1, cost=150)
        f.spell(20647, "Execute", mask=(2, 0, 0, 0), effects=[DAMAGE], power=1, cost=1)
        f.talent(900, "Impale", [(PCT, 15, [10, 20], (2, 0, 0, 0))])
        self.assertEqual(f.build()[0]["PRIEST"][0]["changes"][0]["spells"], [{"name": "Execute", "ids": [5308, 20647]}])

    @both
    def test_the_word_comes_from_what_the_spell_does(self, f):
        m = (1, 0, 0, 0)
        f.spell(585, "Smite", mask=m, effects=[DAMAGE])
        f.spell(2054, "Heal", mask=m, effects=[HEAL])
        f.spell(15237, "Holy Nova", mask=m, effects=[DAMAGE, HEAL])
        f.spell(1243, "Power Word: Fortitude", mask=m, effects=[dict(aura=29)])
        f.spell(15407, "Mind Flay", mask=m, effects=[dict(aura=23, trigger=77)])
        f.spell(77, "Mind Flay", family=0, line=0, effects=[DAMAGE])
        f.talent(1, "Everything", [(PCT, 8, [10], m)])
        f.talent(2, "Damage", [(PCT, 0, [10], m)])
        self.assertEqual(changes_of(f, 1), [
            ("damage", "+10%", ["Mind Flay", "Smite"]),
            ("damage and healing", "+10%", ["Holy Nova"]),
            ("effect", "+10%", ["Power Word: Fortitude"]),
            ("healing", "+10%", ["Heal"]),
        ])
        # A change to damage says nothing about a spell that does none.
        self.assertEqual(changes_of(f, 0), [
            ("damage", "+10%", ["Mind Flay", "Smite"]),
            ("damage and healing", "+10%", ["Holy Nova"]),
            ("healing", "+10%", ["Heal"]),
        ])

    @both
    def test_a_spell_that_leaves_an_area_is_taken_at_the_talents_word(self, f):
        # On Forever another spell does the area's work, so the spell itself says nothing.
        m = (1, 0, 0, 0)
        f.spell(4010, "Blizzard", mask=m, effects=[dict(effect=179), dict(aura=226)])
        f.spell(1243, "Power Word: Fortitude", mask=m, effects=[dict(aura=29)])
        f.talent(1, "Colder", [(PCT, 0, [5, 10], m), (PCT, 22, [5, 10], m), (FLAT, 7, [1, 2], m)],
                 text="Increases the damage of your Blizzard spell by $s1%.")
        f.talent(2, "Kinder", [(PCT, 22, [5, 10], m)], text="Increases the healing of your Blizzard spell by $s1%.")
        self.assertEqual(changes_of(f, 0), [("damage", "+5% +10%", ["Blizzard"]), ("crit chance", "+1% +2%", ["Blizzard"])])
        self.assertEqual(changes_of(f, 1), [("healing over time", "+5% +10%", ["Blizzard"])])

    @both
    def test_a_passive_spell_is_not_one_a_talent_is_read_on(self, f):
        m = (1, 0, 0, 0)
        f.spell(585, "Smite", mask=m, effects=[DAMAGE])
        f.spell(9999, "Smite (Passive)", mask=m, effects=[DAMAGE], passive=True)
        f.talent(1, "Sharp", [(PCT, 0, [5], m)])
        self.assertEqual(changes_of(f), [("damage", "+5%", ["Smite"])])

    def test_classic_era_leaves_out_season_of_discovery_spells(self):
        m = (1, 0, 0, 0)
        for game, want in (("classic", ["Smite"]), ("forever", ["Quick Smite", "Smite"])):
            f = Fake(game)
            f.spell(585, "Smite", mask=m, effects=[DAMAGE])
            f.spell(400001, "Quick Smite", mask=m, effects=[DAMAGE])
            f.talent(1, "Sharp", [(PCT, 0, [5], m)])
            self.assertEqual(changes_of(f), [("damage", "+5%", want)], game)

    @both
    def test_times_are_in_seconds_and_minutes(self, f):
        f.spell(8092, "Mind Blast", mask=(1, 0, 0, 0), effects=[DAMAGE], cast=5)
        f.spell(586, "Fade", mask=(2, 0, 0, 0))
        f.spell(589, "Shadow Word: Pain", mask=(4, 0, 0, 0), effects=[DOT])
        f.talent(1, "A", [(FLAT, 11, [-500, -1000, -2500], (1, 0, 0, 0)), (FLAT, 10, [-100, -200, -300], (1, 0, 0, 0))])
        f.talent(2, "B", [(FLAT, 11, [-60000, -90000, -120000], (2, 0, 0, 0))])
        f.talent(3, "C", [(FLAT, 1, [3000, 6000], (4, 0, 0, 0)), (PCT, 1, [10, 20], (4, 0, 0, 0))])
        self.assertEqual(changes_of(f, 0), [("cooldown", "-0.5s -1s -2.5s", ["Mind Blast"]),
                                            ("cast time", "-0.1s -0.2s -0.3s", ["Mind Blast"])])
        self.assertEqual(changes_of(f, 1), [("cooldown", "-1 min -90s -2 min", ["Fade"])])
        self.assertEqual(changes_of(f, 2), [("duration", "+3s +6s", ["Shadow Word: Pain"]),
                                            ("duration", "+10% +20%", ["Shadow Word: Pain"])])

    @both
    def test_a_cast_time_change_skips_a_spell_cast_at_once(self, f):
        f.spell(8092, "Mind Blast", mask=(1, 0, 0, 0), cast=5)
        f.spell(586, "Fade", mask=(1, 0, 0, 0), cast=1)
        f.talent(1, "A", [(FLAT, 10, [-500], (1, 0, 0, 0))])
        self.assertEqual(changes_of(f), [("cast time", "-0.5s", ["Mind Blast"])])

    @both
    def test_damage_and_its_damage_over_time_are_said_once(self, f):
        m = (1, 0, 0, 0)
        f.spell(14914, "Holy Fire", mask=m, effects=[DAMAGE, DOT])
        f.spell(589, "Shadow Word: Pain", mask=m, effects=[DOT])
        f.spell(139, "Renew", mask=(2, 0, 0, 0), effects=[HOT])
        f.talent(1, "Searing Light", [(PCT, 0, [5, 10], m), (PCT, 22, [5, 10], m)])
        f.talent(2, "Slow Burn", [(PCT, 22, [5, 10], (3, 0, 0, 0))])
        self.assertEqual(changes_of(f, 0), [("damage", "+5% +10%", ["Holy Fire", "Shadow Word: Pain"])])
        self.assertEqual(changes_of(f, 1), [("damage over time", "+5% +10%", ["Holy Fire", "Shadow Word: Pain"]),
                                            ("healing over time", "+5% +10%", ["Renew"])])

    @both
    def test_a_cost_is_named_for_what_the_spell_costs(self, f):
        m = (1, 0, 0, 0)
        f.spell(78, "Heroic Strike", mask=m, power=1, cost=150)
        f.spell(1752, "Sinister Strike", mask=m, power=3, cost=45)
        f.spell(2054, "Heal", mask=m, power=0, cost=155)
        f.spell(586, "Fade", mask=m)  # costs nothing
        f.talent(1, "Cheaper", [(FLAT, 14, [-10, -20, -30], m)])
        f.talent(2, "Cheaper by part", [(PCT, 14, [-5, -10], m)])
        self.assertEqual(changes_of(f, 0), [("energy cost", "-10 -20 -30", ["Sinister Strike"]),
                                            ("mana cost", "-10 -20 -30", ["Heal"]),
                                            ("rage cost", "-1 -2 -3", ["Heroic Strike"])])
        self.assertEqual(changes_of(f, 1), [("cost", "-5% -10%", ["Heal", "Heroic Strike", "Sinister Strike"])])

    @both
    def test_what_a_spell_gives_you_is_named(self, f):
        m = (1, 0, 0, 0)
        f.spell(100, "Charge", mask=m, effects=[dict(effect=96), dict(effect=30, misc=1)])
        f.spell(2687, "Bloodrage", mask=(2, 0, 0, 0), effects=[dict(effect=30, misc=1), dict(aura=24, misc=1)])
        f.spell(1454, "Life Tap", mask=(4, 0, 0, 0), effects=[dict(effect=3), dict(effect=30, misc=0)])
        f.talent(1, "Improved Charge", [(FLAT, 8, [30, 60], m)])
        f.talent(2, "Improved Bloodrage", [(FLAT, 3, [20, 50], (2, 0, 0, 0))])
        f.talent(3, "Improved Life Tap", [(PCT, 12, [10, 20], (4, 0, 0, 0)), (FLAT, 3, [1, 2], (4, 0, 0, 0))])
        self.assertEqual(changes_of(f, 1), [("rage", "+3 +6", ["Charge"])])
        self.assertEqual(changes_of(f, 0), [("rage", "+2 +5", ["Bloodrage"])])
        self.assertEqual(changes_of(f, 2), [("mana", "+10% +20%", ["Life Tap"]), ("effect", "+1 +2", ["Life Tap"])])

    @both
    def test_a_change_and_its_opposite_say_nothing(self, f):
        m = (1, 0, 0, 0)
        f.spell(6673, "Battle Shout", mask=m, power=1, cost=100)
        f.talent(1, "Booming Voice", [(PCT, 1, [10, 20], m), (PCT, 14, [-20, -40], m), (PCT, 14, [20, 40], m)])
        self.assertEqual(changes_of(f), [("duration", "+10% +20%", ["Battle Shout"])])

    @both
    def test_a_talent_you_have_to_cast_is_left_out(self, f):
        f.spell(585, "Smite", mask=(1, 0, 0, 0), effects=[DAMAGE])
        f.talent(1, "Inner Focus", [(PCT, 14, [-100], (1, 0, 0, 0))], passive=False)
        f.talent(2, "Reactive", [(42, 0, [0], (0, 0, 0, 0))])
        data, notes = f.build()
        self.assertEqual(data["PRIEST"], [])
        self.assertTrue(any("Inner Focus" in n for n in notes), notes)

    @both
    def test_one_part_of_a_spell_is_named_for_that_part(self, f):
        m = (1, 0, 0, 0)
        f.spell(15237, "Holy Nova", mask=m, effects=[DAMAGE, HEAL, dict(aura=29)])
        f.spell(585, "Smite", mask=m, effects=[DAMAGE])
        f.talent(1, "Parts", [(PCT, 3, [10], m), (PCT, 12, [20], m), (FLAT, 23, [3], m)])
        self.assertEqual(changes_of(f), [("damage", "+10%", ["Holy Nova", "Smite"]), ("healing", "+20%", ["Holy Nova"]),
                                         ("effect", "+3", ["Holy Nova"])])

    @both
    def test_chances_ranges_and_the_rest(self, f):
        m = (1, 0, 0, 0)
        f.spell(585, "Smite", mask=m, effects=[DAMAGE], cast=5)
        f.talent(1, "All", [(FLAT, 7, [1, 2], m), (FLAT, 16, [2, 4], m), (PCT, 5, [10, 20], m), (FLAT, 5, [3, 6], m),
                            (PCT, 2, [-10, -20], m), (PCT, 9, [35, 70], m), (PCT, 15, [50, 100], m),
                            (FLAT, 21, [-250, -500], m), (PCT, 99, [1, 2], m)])
        data, notes = f.build()
        self.assertEqual([(c["label"], " ".join(c["values"])) for c in data["PRIEST"][0]["changes"]], [
            ("crit chance", "+1% +2%"), ("hit chance", "+2% +4%"), ("range", "+10% +20%"), ("range", "+3 yd +6 yd"),
            ("threat", "-10% -20%"), ("pushback resistance", "+35% +70%"), ("crit damage", "+50% +100%"),
            ("global cooldown", "-0.25s -0.5s")])
        self.assertTrue(any("99" in n for n in notes), notes)

    def test_forever_reads_a_talent_of_one_rank_from_its_spell(self):
        f = Fake("forever")
        f.spell(585, "Smite", mask=(1, 0, 0, 0), effects=[DAMAGE])
        f.talent(7, "Sharp", [(FLAT, 7, [5], (1, 0, 0, 0))])
        self.assertEqual(changes_of(f), [("crit chance", "+5%", ["Smite"])])

    def test_forever_names_a_talent_by_its_definition(self):
        f = Fake("forever")
        f.spell(585, "Smite", mask=(1, 0, 0, 0), effects=[DAMAGE])
        f.talent(7, "Hidden Name", [(FLAT, 7, [5], (1, 0, 0, 0))])
        f.t["TraitDefinition"][0]["OverrideName_lang"] = "Sharp"
        self.assertEqual(f.build()[0]["PRIEST"][0]["name"], "Sharp")

    @both
    def test_the_spells_a_talents_text_names(self, f):
        f.spell(139, "Renew", mask=(64, 0, 0, 0), effects=[HOT])
        f.spell(2054, "Heal", mask=(1, 0, 0, 0), effects=[HEAL])
        f.spell(2060, "Greater Heal", mask=(2, 0, 0, 0), effects=[HEAL])
        f.talent(1, "Improved Renew", [(PCT, 8, [5], (64, 0, 0, 0))],
                 text="Increases the amount healed by your Renew and Greater Heal spells by $s1%.")
        data, notes = f.build()
        # "Heal" is only there as part of "Greater Heal", and Renew is given.
        self.assertTrue(any("Improved Renew" in n and "names Greater Heal;" in n for n in notes), notes)


class LuaTest(unittest.TestCase):
    DATA = {"PRIEST": [
        {"name": "Improved Renew", "key": 406, "spell": 14908,
         "changes": [{"label": "healing", "values": ["+5%", "+10%", "+15%"], "spells": [{"name": "Renew", "ids": [139, 6074]}]}]},
        {"name": "Mental Agility", "key": 341, "spell": 14520,
         "changes": [{"label": "cost", "values": ["-2%", "-4%"],
                      "spells": [{"name": "Fade", "ids": [586]}, {"name": "Renew", "ids": [139, 6074]}]},
                     {"label": "range", "values": ["+3 yd", "+6 yd"], "spells": [{"name": "Fade", "ids": [586]}]}]},
    ]}

    def test_a_class_is_its_spells_then_its_talents(self):
        text = st.lua({"builds": {"classic": "1.15.9.1"}, "classic": self.DATA, "forever": {}})
        self.assertIn('    PRIEST = "139/6074,586#406:14908|healing~+5%/+10%/+15%~1;'
                      '341:14520|cost~-2%/-4%~2,1|range~+3 yd/+6 yd~2",\n', text)
        self.assertIn("ShipshapeTalents = {", text)
        self.assertIn("1.15.9.1", text)

    def test_what_the_addon_could_not_read_is_refused(self):
        import copy
        for path, bad in ((("changes", 0, "label"), "a|b"), (("changes", 0, "label"), "a~b"),
                          (("changes", 0, "values"), ["+5%", "+10 %"]), (("changes", 0, "values"), []),
                          (("changes", 0, "spells"), []), (("key",), 0), (("spell",), "x")):
            data = copy.deepcopy(self.DATA)
            at = data["PRIEST"][0]
            for step in path[:-1]:
                at = at[step]
            at[path[-1]] = bad
            with self.assertRaises(st.TalentsError, msg=str((path, bad))):
                st.lua({"classic": data, "forever": {}})
        data = copy.deepcopy(self.DATA)
        data["PRIEST"][1]["changes"][1]["values"] = ["+3 yd"]  # a talent's changes have one number for each rank
        with self.assertRaises(st.TalentsError):
            st.lua({"classic": data, "forever": {}})


class FileTest(unittest.TestCase):
    """The data in the repository: a few talents read off the game's own text."""

    @classmethod
    def setUpClass(cls):
        cls.data = st.load()

    def talent(self, game, cls, name):
        found = [t for t in self.data[game][cls] if t["name"] == name]
        self.assertEqual(len(found), 1, "%s %s %s" % (game, cls, name))
        return [(c["label"], " ".join(c["values"]), [s["name"] for s in c["spells"]]) for c in found[0]["changes"]]

    def test_the_lua_file_is_what_the_tool_makes_of_the_data(self):
        self.assertEqual(st.LUA.read_text(encoding="utf-8"), st.lua(self.data),
                         "run python mods/classic/tools/shipshape_talents.py and commit the file")

    def test_every_class_is_there_in_both_games(self):
        for game in st.GAMES:
            for cls in st.CLASSES:
                self.assertGreater(len(self.data[game][cls]), 15, "%s %s" % (game, cls))

    def test_classic_era_talents(self):
        t = lambda cls, name: self.talent("classic", cls, name)  # noqa: E731
        self.assertEqual(t("PRIEST", "Improved Renew"), [("healing", "+5% +10% +15%", ["Renew"])])
        self.assertEqual(t("PRIEST", "Improved Mind Blast"), [("cooldown", "-0.5s -1s -1.5s -2s -2.5s", ["Mind Blast"])])
        self.assertEqual(t("PRIEST", "Improved Shadow Word: Pain"), [("duration", "+3s +6s", ["Shadow Word: Pain"])])
        self.assertEqual(t("PRIEST", "Improved Mana Burn"), [("cast time", "-0.25s -0.5s", ["Mana Burn"])])
        self.assertEqual(t("PRIEST", "Improved Prayer of Healing"), [("cost", "-10% -20%", ["Prayer of Healing"])])
        self.assertEqual(t("MAGE", "Improved Fireball"), [("cast time", "-0.1s -0.2s -0.3s -0.4s -0.5s", ["Fireball"])])
        self.assertEqual(t("MAGE", "Improved Frost Nova"), [("cooldown", "-2s -4s", ["Frost Nova"])])
        self.assertEqual(t("WARRIOR", "Improved Heroic Strike"), [("rage cost", "-1 -2 -3", ["Heroic Strike"])])
        self.assertEqual(t("ROGUE", "Improved Sinister Strike"), [("energy cost", "-3 -5", ["Sinister Strike"])])
        self.assertEqual(t("WARRIOR", "Improved Charge"), [("rage", "+3 +6", ["Charge"])])
        self.assertEqual(t("WARRIOR", "Booming Voice"), [("duration", "+10% +20% +30% +40% +50%", ["Battle Shout", "Demoralizing Shout"]),
                                                         ("radius", "+10% +20% +30% +40% +50%", ["Battle Shout", "Demoralizing Shout"])])
        self.assertEqual(t("HUNTER", "Hawk Eye")[0][:2], ("range", "+2 yd +4 yd +6 yd"))
        # It reacts to a crit and changes no number of a spell, so it isn't listed.
        self.assertEqual([x for x in self.data["classic"]["WARLOCK"] if x["name"] == "Improved Shadow Bolt"], [])

    def test_a_wide_talent_lists_many_spells(self):
        (label, values, spells), = self.talent("classic", "PRIEST", "Mental Agility")
        self.assertEqual((label, values), ("cost", "-2% -4% -6% -8% -10%"))
        for name in ("Renew", "Power Word: Shield", "Shadow Word: Pain", "Fade"):
            self.assertIn(name, spells)
        for name in ("Greater Heal", "Smite", "Mind Blast"):
            self.assertNotIn(name, spells)

    def test_forever_talents(self):
        t = lambda cls, name: self.talent("forever", cls, name)  # noqa: E731
        self.assertEqual(t("PRIEST", "Improved Renew"), [("healing over time", "+5% +10% +15%", ["Renew"])])
        self.assertEqual(t("PRIEST", "Improved Mind Blast"), [("cooldown", "-0.5s -1s -1.5s -2s -2.5s", ["Mind Blast"])])

    def ids(self, game, cls, name, label, spell):
        talent, = [t for t in self.data[game][cls] if t["name"] == name]
        change, = [c for c in talent["changes"] if c["label"] == label]
        return [s["ids"] for s in change["spells"] if s["name"] == spell][0]

    def test_the_spell_you_cast_has_what_its_hidden_spell_gets(self):
        # Forever's Prayer of Mending is cast as 401859 (and its ranks) and heals
        # as 401863; Penance is cast as 402174 and hits as 402284. A priest with
        # Twin Disciplines saw nothing of it on Prayer of Mending (0.12.0).
        mending = self.ids("forever", "PRIEST", "Twin Disciplines", "healing", "Prayer of Mending")
        for spell in (401859, 1240826, 1240827, 401863):
            self.assertIn(spell, mending)
        self.assertIn(402174, self.ids("forever", "PRIEST", "Twin Disciplines", "damage", "Penance"))
        self.assertIn(402174, self.ids("forever", "PRIEST", "Twin Disciplines", "healing", "Penance"))
        # Classic Era's Lightning Shield is cast as 324 and strikes as 26364.
        self.assertIn(324, self.ids("classic", "SHAMAN", "Improved Lightning Shield", "damage", "Lightning Shield"))

        for game in st.GAMES:
            self.assertIn(5308, self.ids(game, "WARRIOR", "Impale", "crit damage", "Execute"))
        # Forever's cat has a Swipe of its own (411128): the bear's talents aren't its.
        self.assertNotIn(411128, self.ids("forever", "DRUID", "Ferocity", "rage cost", "Swipe"))

    def test_a_talent_is_found_once_by_its_key_and_by_its_name(self):
        for game in st.GAMES:
            for cls in st.CLASSES:
                talents = self.data[game][cls]
                self.assertEqual(len({t["key"] for t in talents}), len(talents), "%s %s keys" % (game, cls))
                self.assertEqual(len({t["name"] for t in talents}), len(talents), "%s %s names" % (game, cls))


if __name__ == "__main__":
    unittest.main()

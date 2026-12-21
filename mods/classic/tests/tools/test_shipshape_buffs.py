"""Tests for tools/shipshape_buffs.py and the data file it writes.
Run: python -m unittest discover -s mods/classic/tests/tools"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]  # mods/classic
sys.path.insert(0, str(ROOT / "tools"))
import shipshape_buffs as sb  # noqa: E402

HOUR, SHORT, FOREVER = "1", "2", "3"  # duration rows: an hour, 20 seconds, until cancelled


class Fake:
    """A few rows of the game's tables, with only the columns the tool reads."""

    def __init__(self, game):
        self.game = game
        self.t = {name: [] for name in sb.TABLES[game]}
        self.t["SpellDuration"] = [{"ID": HOUR, "Duration": "3600000"}, {"ID": SHORT, "Duration": "20000"},
                                   {"ID": FOREVER, "Duration": "-1"}]
        self.n = 0

    def spell(self, id, name, lasts=HOUR, passive=False, effects=()):
        self.t["SpellName"].append({"ID": str(id), "Name_lang": name})
        self.t["SpellMisc"].append({"SpellID": str(id), "DifficultyID": "0", "Attributes_0": "64" if passive else "0",
                                    "DurationIndex": lasts})
        for i, e in enumerate(effects):
            self.effect(id, i, **e)
        return self

    def effect(self, spell, index, effect=6, aura=0, misc=0, points=0, trigger=0, period=0, scaled=False):
        row = {"SpellID": str(spell), "DifficultyID": "0", "EffectIndex": str(index), "Effect": str(effect),
               "EffectAura": str(aura), "EffectMiscValue_0": str(misc), "EffectTriggerSpell": str(trigger),
               "EffectAuraPeriod": str(period)}
        if self.game == "classic":
            row["EffectBasePoints"], row["EffectDieSides"] = str(points - 1), "1"
            row["EffectRealPointsPerLevel"] = "1.5" if scaled else "0"
        else:
            row["EffectBasePointsF"], row["ScalingClass"] = str(points), "-1" if scaled else "0"
        self.t["SpellEffect"].append(row)

    def item(self, item, spell):
        self.n += 1
        if self.game == "classic":
            self.t["ItemEffect"].append({"ID": str(self.n), "SpellID": str(spell), "TriggerType": "0",
                                         "ParentItemID": str(item)})
        else:
            self.t["ItemEffect"].append({"ID": str(self.n), "SpellID": str(spell), "TriggerType": "0"})
            self.t["ItemXItemEffect"].append({"ItemEffectID": str(self.n), "ItemID": str(item)})
        return self

    def build(self):
        return sb.build(self.t, self.game)


def gives(built, spell):
    b = built.get(str(spell))
    return b and (b["gives"], b["item"])


class Keys(unittest.TestCase):
    def test_what_auras_raise(self):
        self.assertEqual(sb.keys("29", "3"), ["s3"])
        self.assertEqual(sb.keys("29", "-1"), ["s0", "s1", "s2", "s3", "s4"])
        self.assertEqual(sb.keys("22", "1"), ["ar"])
        self.assertEqual(sb.keys("22", "126"), ["r2", "r4", "r8", "r16", "r32", "r64"])
        self.assertEqual(sb.keys("674", "1"), ["ar"])
        self.assertEqual(sb.keys("13", "32"), ["d32"])
        self.assertEqual(sb.keys("85", "0"), ["m5"])
        self.assertEqual(sb.keys("24", "0", 5000), ["m5"], "mana every 5 seconds")
        self.assertEqual(sb.keys("24", "0", 2000), [], "every 2 seconds isn't per 5")
        self.assertEqual(sb.keys("8", "1", 5000), ["h5"])
        self.assertEqual(sb.keys("61", "0"), [], "a size can't be compared")


class Build(unittest.TestCase):
    def test_buffs_in_both_games(self):
        for game in sb.GAMES:
            f = Fake(game)
            f.spell(10157, "Arcane Intellect", effects=[{"aura": 29, "misc": 3, "points": 31}])
            f.spell(9885, "Mark of the Wild", effects=[{"aura": 29, "misc": -1, "points": 12},
                                                         {"aura": 22, "misc": 1, "points": 285}])
            f.spell(10293, "Devotion Aura", lasts=FOREVER, effects=[{"effect": 35, "aura": 22, "misc": 1, "points": 735}])
            f.spell(20000, "Passive Intellect", passive=True, effects=[{"aura": 29, "misc": 3, "points": 50}])
            f.spell(20001, "Short Intellect", lasts=SHORT, effects=[{"aura": 29, "misc": 3, "points": 50}])
            f.spell(20002, "Curse", effects=[{"aura": 29, "misc": 3, "points": -5}])
            f.spell(6673, "Battle Shout", effects=[{"aura": 99, "points": 20, "scaled": True}])
            b = f.build()
            self.assertEqual(gives(b, 10157), ({"s3": 31}, False), game)
            self.assertEqual(gives(b, 9885)[0], {"s0": 12, "s1": 12, "s2": 12, "s3": 12, "s4": 12, "ar": 285}, game)
            self.assertEqual(gives(b, 10293), ({"ar": 735}, False), "an aura lasts until cancelled")
            for spell in (20000, 20001, 20002):
                self.assertIsNone(gives(b, spell), "passive, short and taking away: %d" % spell)
            self.assertEqual(gives(b, 6673), ({"ap": "?1"}, False), "an amount that grows: asked of the buff on you")

    def test_an_item_keeps_what_cant_be_compared(self):
        f = Fake("classic")
        f.spell(8212, "Enlarge", effects=[{"aura": 29, "misc": 0, "points": 8}, {"aura": 61, "points": 30}]).item(6662, 8212)
        f.spell(17538, "Elixir of the Mongoose", effects=[{"aura": 29, "misc": 1, "points": 25}, {"aura": 52, "points": 2},
                                                          {"aura": 4, "points": 1}]).item(13452, 17538)
        f.spell(7178, "Water Breathing", effects=[{"aura": 82}]).item(5996, 7178)
        b = f.build()
        self.assertEqual(gives(b, 8212), ({"s0": 8, "x": 1}, False))
        self.assertEqual(gives(b, 17538), ({"s1": 25, "cr": 2}, False), "a dummy is no catch")
        self.assertIsNone(gives(b, 7178), "nothing to compare")

    def test_food_is_followed_to_its_buff(self):
        f = Fake("classic")
        f.spell(5004, "Food", lasts=SHORT, effects=[{"aura": 84, "points": 61}, {"aura": 23, "trigger": 19709}]).item(724, 5004)
        f.spell(19709, "Well Fed", lasts=HOUR, effects=[{"aura": 29, "misc": 2, "points": 8}, {"aura": 29, "misc": 4, "points": 8}])
        f.spell(25690, "Brain Food", lasts="0", effects=[{"effect": 64, "trigger": 25703}]).item(21072, 25690)
        f.spell(25703, "Brain Food", lasts=SHORT, effects=[{"aura": 85, "points": 134}, {"aura": 23, "trigger": 25694}])
        f.spell(25694, "Well Fed", effects=[{"aura": 24, "points": 3, "period": 5000}])
        b = f.build()
        self.assertEqual(gives(b, 5004), ({"s2": 8, "s4": 8}, True), "the eating spell stands for the item")
        self.assertEqual(gives(b, 19709), ({"s2": 8, "s4": 8}, False))
        self.assertEqual(gives(b, 25690), ({"m5": 3}, True), "two steps")

    def test_forever_food_passes_its_amount_on(self):
        f = Fake("forever")
        f.spell(1248392, "Nutritious Food", lasts=SHORT,
                effects=[{"effect": 64, "trigger": 1127}, {"aura": 227, "points": 10, "trigger": 1248421}]).item(4457, 1248392)
        f.spell(1127, "Food", lasts=SHORT, effects=[{"aura": 84, "points": 203}])
        f.spell(1248421, "Well Fed", effects=[{"aura": 29, "misc": 3, "points": 1}])
        b = f.build()
        self.assertEqual(gives(b, 1248392), ({"s3": 10}, True))
        self.assertEqual(gives(b, 1248421), ({"s3": "?1"}, False), "the same Well Fed for every food: read in game")


class Files(unittest.TestCase):
    def test_packed(self):
        spells = {"10157": {"name": "Arcane Intellect", "gives": {"s3": 31.0}, "item": False},
                  "5004": {"name": "Food", "gives": {"s2": 8.0, "s4": 8.0}, "item": True},
                  "1248421": {"name": "Well Fed", "gives": {"s3": "?1"}, "item": False}}
        self.assertEqual(sb.packed(spells), "5004=@s2:8,s4:8;10157=s3:31;1248421=s3:?1")

    def test_check_refuses_nonsense(self):
        for bad in ({"1": {"name": "", "gives": {}, "item": False}}, {"1": {"name": "", "gives": {"S3": 1}, "item": False}},
                    {"1": {"name": "", "gives": {"s3": 0}, "item": False}}, {"1": {"name": "", "gives": {"s3": "?"}, "item": False}}):
            with self.assertRaises(sb.BuffsError):
                sb.check({"classic": bad})

    def test_the_lua_file_is_what_the_data_makes(self):
        data = sb.load()
        sb.check(data)
        self.assertEqual(sb.LUA.read_text(encoding="utf-8"), sb.lua(data), "run tools/shipshape_buffs.py")
        for game in sb.GAMES:
            self.assertEqual(data[game]["10157"]["gives"], {"s3": 31}, game + ": Arcane Intellect")
            self.assertEqual(data[game]["8098"]["gives"], {"s3": 12}, game + ": Scroll of Intellect III")
        self.assertEqual(data["forever"]["1248421"]["gives"], {"s3": "?1"})


if __name__ == "__main__":
    unittest.main()

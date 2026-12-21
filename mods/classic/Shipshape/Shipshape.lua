-- Shipshape: a small window that lists the buffs your group is missing and
-- the items in your bags you still have to use (weapon oil, elixirs, food),
-- one row each. A click casts the buff on the next person who needs it, or
-- uses the item. What is asked for comes in categories; each has a page
-- under Shipshape in Options > AddOns, and the minimap button switches a
-- whole category on or off.
local ADDON = ...

local db, cdb               -- ShipshapeDB (the account), ShipshapeCharDB (this character)
local category, panel
local debugging = false
local switchDebug           -- switches debug on or off, from /shipshape debug or the settings page

local function say(fmt, ...) print("|cff8fd18fShipshape|r: " .. format(fmt, ...)) end
local function dbg(fmt, ...) if debugging then say("|cff999999" .. fmt .. "|r", ...) end end

-- Forever hides some values from addons at restricted moments ("secret
-- values"). They can't be compared or used as keys, so anything that might
-- be one is checked first. Classic Era has no issecretvalue.
local function isSecret(v) return issecretvalue ~= nil and issecretvalue(v) end

-- Several parts of the addon listen to the same event, so each event has a
-- list of handlers. W is what one part offers the others.
local HANDLERS = {}
local function on(event, fn)
  local list = HANDLERS[event]
  if not list then
    list = {}
    HANDLERS[event] = list
  end
  list[#list + 1] = fn
end
local W = {}

---------------------------------------------------------------------------
-- The buffs each class can give
---------------------------------------------------------------------------
-- ids are spell numbers of the buff (any rank; for priests every rank,
-- lowest first); name is the English name, tried when none of the numbers
-- is known. groupIds / groupName are the version that buffs a whole party
-- or class, cast with a right click. self marks a buff only for you. skip
-- lists classes that have no use for it. off marks one that starts
-- unticked. weapon marks one that goes on your main hand weapon.
--
-- set names buffs that replace each other (armors, aspects, auras, a
-- paladin's blessings): each person gets the first one of the set that is
-- ticked, learned and of use to them, and no row for the others.
--
-- The numbers were checked against Wowhead's Classic and Forever lists
-- (5 Dec 2026). Forever has no Salvation, Sanctuary or Light.
local CASTERS = { MAGE = true, PRIEST = true, WARLOCK = true }
local NO_MANA = { WARRIOR = true, ROGUE = true }
local CLASS_BUFFS = {
  PRIEST = {
    { key = "fort", name = "Power Word: Fortitude", ids = { 1243, 1244, 1245, 2791, 10937, 10938 },
      groupName = "Prayer of Fortitude", groupIds = { 21562, 21564 } },
    { key = "spirit", name = "Divine Spirit", ids = { 14752, 14818, 14819, 27841 },
      groupName = "Prayer of Spirit", groupIds = { 27681 } },
    { key = "shadow", name = "Shadow Protection", ids = { 976, 10957, 10958 },
      groupName = "Prayer of Shadow Protection", groupIds = { 27683 } },
    { key = "fear", name = "Fear Ward", ids = { 6346 } },
    { key = "inner", name = "Inner Fire", ids = { 588, 7128, 602, 1006, 10951, 10952 }, self = true },
    { key = "touch", name = "Touch of Weakness", ids = { 2652, 19261, 19262, 19264, 19265, 19266 }, self = true },
    { key = "shadowguard", name = "Shadowguard", ids = { 18137 }, self = true },
  },
  MAGE = {
    { key = "intellect", name = "Arcane Intellect", ids = { 1459 },
      groupName = "Arcane Brilliance", groupIds = { 23028 } },
    { key = "dampen", name = "Dampen Magic", ids = { 604 }, off = true },
    { key = "amplify", name = "Amplify Magic", ids = { 1008 }, off = true },
    { key = "magearmor", name = "Mage Armor", ids = { 6117 }, self = true, set = "armor" },
    { key = "icearmor", name = "Ice Armor", ids = { 7302 }, self = true, set = "armor" },
    { key = "frostarmor", name = "Frost Armor", ids = { 168 }, self = true, set = "armor" },
  },
  DRUID = {
    { key = "mark", name = "Mark of the Wild", ids = { 1126 }, groupName = "Gift of the Wild", groupIds = { 21849 } },
    { key = "thorns", name = "Thorns", ids = { 467 }, off = true },
    { key = "omen", name = "Omen of Clarity", ids = { 16864 }, self = true },
  },
  PALADIN = {
    { key = "might", name = "Blessing of Might", ids = { 19740 }, set = "blessing", skip = CASTERS,
      groupName = "Greater Blessing of Might", groupIds = { 25782 } },
    { key = "wisdom", name = "Blessing of Wisdom", ids = { 19742 }, set = "blessing", skip = NO_MANA,
      groupName = "Greater Blessing of Wisdom", groupIds = { 25894 } },
    { key = "kings", name = "Blessing of Kings", ids = { 20217 }, set = "blessing",
      groupName = "Greater Blessing of Kings", groupIds = { 25898 } },
    { key = "salvation", name = "Blessing of Salvation", ids = { 1038 }, set = "blessing",
      groupName = "Greater Blessing of Salvation", groupIds = { 25895 } },
    { key = "sanctuary", name = "Blessing of Sanctuary", ids = { 20911 }, set = "blessing",
      groupName = "Greater Blessing of Sanctuary", groupIds = { 25899 } },
    { key = "light", name = "Blessing of Light", ids = { 19977 }, set = "blessing",
      groupName = "Greater Blessing of Light", groupIds = { 25890 } },
    { key = "fury", name = "Righteous Fury", ids = { 25780 }, self = true, off = true },
    { key = "devotion", name = "Devotion Aura", ids = { 465 }, self = true, set = "aura" },
    { key = "retribution", name = "Retribution Aura", ids = { 7294 }, self = true, set = "aura" },
    { key = "concentration", name = "Concentration Aura", ids = { 19746 }, self = true, set = "aura" },
    { key = "sanctity", name = "Sanctity Aura", ids = { 20218 }, self = true, set = "aura" },
    { key = "shadowaura", name = "Shadow Resistance Aura", ids = { 19876 }, self = true, set = "aura", off = true },
    { key = "frostaura", name = "Frost Resistance Aura", ids = { 19888 }, self = true, set = "aura", off = true },
    { key = "fireaura", name = "Fire Resistance Aura", ids = { 19891 }, self = true, set = "aura", off = true },
  },
  WARLOCK = {
    { key = "breath", name = "Unending Breath", ids = { 5697 }, off = true },
    { key = "demonarmor", name = "Demon Armor", ids = { 706 }, self = true, set = "armor" },
    { key = "demonskin", name = "Demon Skin", ids = { 687 }, self = true, set = "armor" },
    { key = "detect3", name = "Detect Greater Invisibility", ids = { 11743 }, self = true, set = "detect", off = true },
    { key = "detect2", name = "Detect Invisibility", ids = { 2970 }, self = true, set = "detect", off = true },
    { key = "detect1", name = "Detect Lesser Invisibility", ids = { 132 }, self = true, set = "detect", off = true },
  },
  HUNTER = {
    { key = "trueshot", name = "Trueshot Aura", ids = { 19506 }, self = true },
    { key = "hawk", name = "Aspect of the Hawk", ids = { 13165 }, self = true, set = "aspect" },
    { key = "monkey", name = "Aspect of the Monkey", ids = { 13163 }, self = true, set = "aspect" },
    { key = "cheetah", name = "Aspect of the Cheetah", ids = { 5118 }, self = true, set = "aspect", off = true },
    { key = "pack", name = "Aspect of the Pack", ids = { 13159 }, self = true, set = "aspect", off = true },
    { key = "wild", name = "Aspect of the Wild", ids = { 20043 }, self = true, set = "aspect", off = true },
    { key = "beast", name = "Aspect of the Beast", ids = { 13161 }, self = true, set = "aspect", off = true },
  },
  SHAMAN = {
    { key = "waterbreathing", name = "Water Breathing", ids = { 131 }, off = true },
    { key = "waterwalking", name = "Water Walking", ids = { 546 }, off = true },
    { key = "lightning", name = "Lightning Shield", ids = { 324 }, self = true },
    { key = "windfury", name = "Windfury Weapon", ids = { 8232 }, self = true, set = "imbue", weapon = true },
    { key = "flametongue", name = "Flametongue Weapon", ids = { 8024 }, self = true, set = "imbue", weapon = true },
    { key = "rockbiter", name = "Rockbiter Weapon", ids = { 8017 }, self = true, set = "imbue", weapon = true },
    { key = "frostbrand", name = "Frostbrand Weapon", ids = { 8033 }, self = true, set = "imbue", weapon = true },
  },
  WARRIOR = {
    { key = "shout", name = "Battle Shout", ids = { 6673 }, self = true, off = true },
  },
}
-- The order the classes come in on the buff pages, after your own.
local CLASS_ORDER = { "WARRIOR", "PALADIN", "HUNTER", "PRIEST", "SHAMAN", "MAGE", "WARLOCK", "DRUID" }
-- The roles a buff for others can be kept to, as the game names them.
local ROLES = { "TANK", "HEALER", "DAMAGER" }
local ROLE_LABEL = { TANK = "Tank", HEALER = "Healer", DAMAGER = "Damage" }
local playerClass = ""      -- your class as the game's code has it ("PRIEST")
local classBuffs = {}       -- this character's list from the table above
local buffsOf = { others = {}, self = {} }  -- the same buffs by who they are for
local className = ""        -- the class as the game writes it ("Priest")

---------------------------------------------------------------------------
-- The items Shipshape knows
---------------------------------------------------------------------------
-- Item numbers of both games, from Wowhead's Classic and Forever lists
-- (5 Dec 2026). An item in your bags that is on one of these gets a row
-- while what it gives isn't on you. Items of the other game never match.
local ITEM_KINDS = {
  { key = "weapon", title = "Weapon oils and stones", ids = {
    -- sharpening stones and weightstones
    2862, 2863, 2871, 7964, 12404, 18262, 23122, 3239, 3240, 3241, 7965, 12643, 211845, 237810, 238241, 287978, 287980,
    -- oils
    3824, 3829, 20744, 20745, 20746, 20747, 20748, 20749, 20750, 23123, 211848, 238234, 287979,
    -- a rogue's poisons
    2892, 2893, 8984, 8985, 20844, 3775, 3776, 5237, 6951, 9186, 5654, 6947, 6949, 6950, 8926, 8927, 8928,
    10918, 10920, 10921, 10922, 217345, 217346, 217347, 226374, 234444 } },
  { key = "elixir", title = "Elixirs and flasks", ids = {
    2454, 2457, 2458, 3382, 3383, 3388, 3389, 3390, 3391, 3825, 3826, 3828, 5996, 5997, 6373, 6662, 8410, 8411, 8412,
    8423, 8424, 8827, 8949, 8951, 9088, 9154, 9155, 9179, 9187, 9206, 9224, 9233, 9264, 10592, 12820, 13445, 13447,
    13452, 13453, 13454, 13510, 13511, 13512, 13513, 17708, 18294, 20004, 20007, 20079, 20080, 20081, 21546,
    -- Forever's own
    246948, 247754, 247755, 250327, 250328, 250329, 250330, 250331, 250332, 250333, 250334, 250335, 250336, 250337,
    250338, 250339, 250340, 250341, 250342, 250343, 250344, 250345, 250346, 250347, 250348, 250349, 250350, 250351,
    250353, 250354, 274273, 274274, 274275, 274276 } },
  { key = "protect", title = "Protection potions", ids = {
    6048, 6049, 6050, 6051, 6052, 13456, 13457, 13458, 13459, 13460, 13461, 3384, 9036 } },
  { key = "scroll", title = "Scrolls", ids = {
    954, 955, 1180, 1181, 1477, 1478, 1711, 1712, 2289, 2290, 3012, 3013, 4419, 4421, 4422, 4424, 4425, 4426,
    10305, 10306, 10307, 10308, 10309, 10310 } },
  { key = "food", title = "Buff food", ids = {} },  -- filled from FOOD below, for the game being played
}

-- Food that leaves a buff, by what the buff gives: the two games give the
-- same food different buffs, so each has its own lists. On the food page a
-- whole group is ticked or unticked, not each food.
local FOOD_GROUPS = {
  { key = "staspi", title = "Stamina and Spirit" }, { key = "stamina", title = "Stamina" },
  { key = "strength", title = "Strength" }, { key = "agility", title = "Agility" },
  { key = "intellect", title = "Intellect" }, { key = "spirit", title = "Spirit" },
  { key = "attack", title = "Attack power" }, { key = "spell", title = "Spell damage" },
  { key = "healing", title = "Healing" }, { key = "crit", title = "Critical strike" },
  { key = "mana", title = "Mana regeneration" }, { key = "health", title = "Health regeneration" },
  { key = "fishing", title = "Fishing skill" }, { key = "misc", title = "Other" },
}
local FOOD = {
  classic = {
    staspi = { 724, 1017, 1082, 2680, 2683, 2684, 2687, 2888, 3220, 3662, 3663, 3664, 3665, 3666, 3726, 3727, 3728,
               3729, 4457, 5472, 5474, 5476, 5477, 5479, 5480, 5525, 5527, 6038, 6888, 7806, 7807, 7808, 11584, 12209,
               12210, 12211, 12212, 12213, 12214, 12215, 12216, 12218, 12224, 13851, 16971, 17197, 17198, 17199, 17222,
               18045, 20074, 20516, 21254 },
    stamina = { 13927, 13934, 21023 },
    strength = { 13810, 20452 },
    agility = { 13928 },
    intellect = { 18254 },
    spirit = { 13929 },
    mana = { 13931, 21072, 21217 },
    health = { 13932 },
  },
  forever = {
    staspi = { 7806, 7807, 7808, 11584, 16971, 17197, 17198, 20516, 21254 },
    stamina = { 3663, 3665, 3666, 3729, 5472, 5474, 5479, 5525, 5526, 5527, 6038, 6888, 12213, 12214, 12215, 12218,
                16766, 17222, 21023, 250068, 250078, 250080, 250081, 263509, 268912, 268913 },
    strength = { 724, 2681, 2685, 2687, 2888, 3220, 3726, 5480, 6890, 20452, 250065, 250070, 250071, 250074, 274976 },
    agility = { 1017, 2680, 2684, 3662, 3664, 3727, 3728, 12209, 12212, 13851, 18045, 20074, 250069, 250072, 287973 },
    intellect = { 1082, 2682, 2683, 4457, 5477, 12210, 12216, 12224, 18254, 250066, 250067, 250073, 250075, 250076,
                  250077, 250079, 263512 },
    spirit = { 249871, 249872, 249873, 249874, 249875, 249876 },
    attack = { 787, 4592, 6290, 8364, 13927, 13932, 13934 },
    spell = { 5095, 6887, 13931, 13933, 13935, 21072, 21217, 274971 },
    healing = { 249865, 249866, 249867, 249868, 249869, 249870 },
    crit = { 13928, 13929, 287974 },
    fishing = { 4593, 4594, 5476, 6316, 8957, 13930 },
    misc = { 733, 10841, 238638, 267341, 286152 },
  },
}
local onForever = (select(4, GetBuildInfo()) or 0) >= 16000
local FOOD_GROUP = {}       -- item number -> the key of its food group, in this game
for group, ids in pairs(onForever and FOOD.forever or FOOD.classic) do
  for _, id in ipairs(ids) do
    FOOD_GROUP[id] = group
    tinsert(ITEM_KINDS[#ITEM_KINDS].ids, id)
  end
end
-- The buffs food leaves. Most are called Well Fed; the rest are known by
-- their numbers (Increased Stamina, Agility, Spirit and Intellect, Mana and
-- Health Regeneration, Blessed Sunfruit). Any one on you means you have eaten.
local WELL_FED = 19705
local FOOD_BUFFS = { 18191, 18192, 18193, 18194, 18222, 22730, 18125 }

-- How much buffs give, from ShipshapeBuffs.lua (made by tools/shipshape_buffs.py
-- from the game's own tables): spell number -> what it raises and by how much,
-- as { { key, amount }, ... }. item = true marks a spell that only stands for
-- an item (food's eating), not a buff on you. An amount the list can't give
-- is read from the buff on you: its index-th number. Read when first needed.
local buffList             -- spell number -> its text in the list
local buffGiven = {}       -- spell number -> what it gives, or false
local function buffGives(spell)
  if type(spell) ~= "number" then return nil end
  if buffGiven[spell] ~= nil then return buffGiven[spell] or nil end
  if not buffList then
    buffList = {}
    local text = type(ShipshapeBuffs) == "table" and ShipshapeBuffs[onForever and "forever" or "classic"]
    if type(text) == "string" then
      for id, gives in text:gmatch("(%d+)=([^;]+)") do buffList[tonumber(id)] = gives end
    end
  end
  local text, gives = buffList[spell], false
  if text then
    gives = { item = text:sub(1, 1) == "@" }
    for key, n in text:gmatch("(%w+):([%d.?]+)") do
      local index = n:match("^%?(%d+)$")
      gives[#gives + 1] = { key = key, amount = tonumber(n), index = index and tonumber(index) }
    end
    if #gives == 0 then gives = false end
  end
  buffGiven[spell] = gives
  return gives or nil
end

local ITEM_KIND = {}        -- item number -> the kind above it belongs to
for _, kind in ipairs(ITEM_KINDS) do
  for _, id in ipairs(kind.ids) do ITEM_KIND[id] = kind end
end

-- Everything Shipshape can ask for comes in categories. Each has its own
-- page in the settings, its own on/off switch and its own "when".
local CATS = {
  { key = "others", title = "Buffs for others" },
  { key = "self", title = "Buffs for yourself" },
}
for _, kind in ipairs(ITEM_KINDS) do CATS[#CATS + 1] = kind end
CATS[#CATS + 1] = { key = "other", title = "Other items" }
local WHEN = { "solo", "party", "raid" }

local MAX_ITEMS = 8         -- items you can add yourself (Other items)
local MAX_PEOPLE = 10       -- people the window has a block for at once
local MAX_ICONS = 80        -- icons the window can show at once
local MAIN_HAND = 16        -- the inventory slot of the main hand weapon

---------------------------------------------------------------------------
-- Settings
---------------------------------------------------------------------------
local MINUTES = { 0, 1, 2, 3, 5, 10 }
local SIZES = { 0.8, 0.9, 1, 1.1, 1.25, 1.5 }
local DEFAULT_AT = { "CENTER", 300, 60 }

local function minutesLabel(m)
  if m == 0 then return "Never" end
  return m == 1 and "1 minute" or (m .. " minutes")
end
local function sizeLabel(s) return format("%d%%", s * 100 + 0.5) end

local function oneOf(list, v)
  for _, x in ipairs(list) do if x == v then return true end end
  return false
end

-- A category as it starts out. Buffs are asked for everywhere, items only
-- inside a dungeon or raid. Version 0.1.0 had one "show the window" choice
-- for everything (ShipshapeDB.where), which each category takes over.
local function defaultCat(key, itemsEverywhere)
  local buffs = key == "others" or key == "self"
  local c = { on = true, solo = true, party = true, raid = true, instance = not buffs, picks = {} }
  if key == "other" and itemsEverywhere then c.instance = false end
  if db.where == "group" then c.solo = false end
  if db.where == "instance" then c.instance = true end
  return c
end

local function loadSettings()
  if type(ShipshapeDB) ~= "table" then ShipshapeDB = {} end
  if type(ShipshapeCharDB) ~= "table" then ShipshapeCharDB = {} end
  db, cdb = ShipshapeDB, ShipshapeCharDB
  if not oneOf(MINUTES, db.minutes) then db.minutes = 2 end
  if not oneOf(SIZES, db.scale) then db.scale = 1 end
  if db.hideInFight ~= false then db.hideInFight = true end
  db.pets = db.pets == true
  if db.theirs ~= false then db.theirs = true end  -- show buffs other players cast, greyed
  if db.trainTip ~= false then db.trainTip = true end  -- spell tooltips list every rank
  if db.trainSay ~= false then db.trainSay = true end  -- and a level-up says what is new there
  if db.talentTip ~= false then db.talentTip = true end  -- tooltips say what your talents change
  local at = db.at
  if type(at) ~= "table" or type(at[1]) ~= "string" or type(at[2]) ~= "number" or type(at[3]) ~= "number" then
    db.at = { DEFAULT_AT[1], DEFAULT_AT[2], DEFAULT_AT[3] }
  end
  if type(db.minimap) ~= "table" then db.minimap = {} end
  if type(db.minimap.hide) ~= "boolean" then db.minimap.hide = false end
  if type(db.minimap.angle) ~= "number" then db.minimap.angle = 170 end  -- left of the minimap
  db.debug = db.debug == true
  debugging = db.debug

  if type(cdb.dungeon) ~= "table" then cdb.dungeon = {} end
  -- Roles a buff is not for: roles[buff][role] = false. Anything else is dropped.
  local roles = {}
  if type(cdb.roles) == "table" then
    for key, saved in pairs(cdb.roles) do
      if type(key) == "string" and type(saved) == "table" then
        for _, role in ipairs(ROLES) do
          if saved[role] == false then
            roles[key] = roles[key] or {}
            roles[key][role] = false
          end
        end
      end
    end
  end
  cdb.roles = roles
  -- Version 0.1.0 kept "only in a dungeon or raid" on each item you added;
  -- now the Other items category has it. It starts as those items had it.
  local items, seen, everywhere = {}, {}, false
  if type(cdb.items) == "table" then
    for _, it in ipairs(cdb.items) do
      if type(it) == "table" and type(it.id) == "number" and not seen[it.id] and #items < MAX_ITEMS then
        seen[it.id] = true
        items[#items + 1] = { id = it.id, weapon = it.weapon == true }
        if it.dungeon == false then everywhere = true end
      end
    end
  end
  cdb.items = items

  if type(cdb.cats) ~= "table" then cdb.cats = {} end
  for _, cat in ipairs(CATS) do
    local start = defaultCat(cat.key, everywhere)
    local c = cdb.cats[cat.key]
    if type(c) ~= "table" then
      c = start
      cdb.cats[cat.key] = c
    end
    for _, field in ipairs({ "on", "solo", "party", "raid", "instance" }) do
      if type(c[field]) ~= "boolean" then c[field] = start[field] end
    end
    local picks = {}
    if type(c.picks) == "table" then
      for k, v in pairs(c.picks) do
        if type(v) == "boolean" then picks[k] = v end
      end
    end
    c.picks = picks
  end
end

-- Whether one buff or item of a category is ticked. Unticked ones are
-- remembered as false, ticked ones as true; anything else starts as the
-- list says (off marks one that starts unticked).
local function picked(cat, key, off)
  local v = cdb.cats[cat].picks[key]
  if v == nil then return not off end
  return v
end

-- Whether a category is asked for right now: switched on, and ticked for
-- being alone, in a party or in a raid, and inside an instance if it wants one.
local function catOpen(key, dungeon)
  local c = cdb.cats[key]
  if not c.on then return false end
  local now = IsInRaid() and "raid" or (IsInGroup() and "party" or "solo")
  return c[now] and (not c.instance or dungeon)
end

---------------------------------------------------------------------------
-- What the game knows: spells, items, buffs
---------------------------------------------------------------------------
-- Both games have the C_ versions; the older global names are a fallback.
local function spellName(id)
  if C_Spell and C_Spell.GetSpellName then return C_Spell.GetSpellName(id) end
  if GetSpellInfo then return (GetSpellInfo(id)) end
end
local function spellIcon(id)
  if C_Spell and C_Spell.GetSpellInfo then
    local info = C_Spell.GetSpellInfo(id)
    return info and info.iconID
  end
  if GetSpellInfo then
    local _, _, icon = GetSpellInfo(id)
    return icon
  end
end
-- A spell asked for by name is only found when the player has it.
local function castable(name)
  if C_Spell and C_Spell.GetSpellInfo then
    local info = C_Spell.GetSpellInfo(name)
    if info then return info.name, info.iconID end
  elseif GetSpellInfo then
    local found, _, icon = GetSpellInfo(name)
    return found, icon
  end
end
local function knows(id)
  if C_SpellBook and C_SpellBook.IsSpellKnown then return C_SpellBook.IsSpellKnown(id) end
  if IsPlayerSpell then return IsPlayerSpell(id) end
  if IsSpellKnown then return IsSpellKnown(id) end
  return false
end
-- Whether a spell reaches a unit. When the game can't say, it counts as yes.
local function inRange(name, unit)
  local check = C_Spell and C_Spell.IsSpellInRange
  if not check then return true end
  local ok, reach = pcall(check, name, unit)
  return not (ok and not isSecret(reach) and reach == false)
end

-- The name and icon a set of spell numbers goes by for this player, or nil
-- when they haven't learned it. The highest rank known gives the name.
local function learned(ids, english)
  for i = #ids, 1, -1 do
    local id = ids[i]
    if knows(id) then
      local name = spellName(id)
      if name then return name, spellIcon(id) end
    end
  end
  -- A higher rank than the ones listed goes by the same name, in whatever
  -- language the game is in.
  for _, id in ipairs(ids) do
    local name = spellName(id)
    if name then
      local found, icon = castable(name)
      if found then return found, icon end
    end
  end
  return castable(english)
end

-- A buff of this class as the player has it: { name, icon, group }, or nil.
local function resolve(buff)
  local name, icon = learned(buff.ids, buff.name)
  if not name then return nil end
  local group
  if buff.groupIds then
    group = learned(buff.groupIds, buff.groupName)
    if group == name then group = nil end
  end
  return { name = name, icon = icon, group = group }
end

-- The name to show for a buff that isn't learned.
local function gameName(buff)
  for _, id in ipairs(buff.ids) do
    local name = spellName(id)
    if name then return name end
  end
  return buff.name
end

local function itemName(id)
  if C_Item and C_Item.GetItemNameByID then return C_Item.GetItemNameByID(id) end
  if GetItemInfo then return (GetItemInfo(id)) end
end
local function itemIcon(id)
  if C_Item and C_Item.GetItemIconByID then return C_Item.GetItemIconByID(id) end
  if GetItemInfoInstant then
    local _, _, _, _, icon = GetItemInfoInstant(id)
    return icon
  end
end
-- What using the item casts: its name and number. The buff it leaves goes
-- by those, which isn't always the item's own name.
local function itemSpell(id)
  local get = (C_Item and C_Item.GetItemSpell) or GetItemSpell
  if get then return get(id) end
end
local function itemCount(id)
  local get = (C_Item and C_Item.GetItemCount) or GetItemCount
  return get and get(id) or 0
end
-- The game marks oils and sharpening stones as "item enhancement".
local function forWeapon(id)
  local get = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
  if not get then return false end
  local _, _, _, _, _, class, sub = get(id)
  return class == 0 and sub == 6
end
-- Ask the game to load an item's details, once. An item number of the
-- other game isn't asked for: there is nothing to load.
local requested = {}
local function requestItem(id)
  if requested[id] then return end
  requested[id] = true
  if not (C_Item and C_Item.RequestLoadItemDataByID) then return end
  if C_Item.DoesItemExistByID and not C_Item.DoesItemExistByID(id) then return end
  pcall(C_Item.RequestLoadItemDataByID, id)
end

-- What is in your bags: item number -> how many. nil when the game has no
-- way to look (then only the items you added yourself are found).
local function carried()
  local C = C_Container
  if not (C and C.GetContainerNumSlots and C.GetContainerItemInfo) then return nil end
  local have = {}
  for bag = 0, 5 do  -- the backpack, four bags, and Forever's reagent bag
    local ok, slots = pcall(C.GetContainerNumSlots, bag)
    for slot = 1, (ok and type(slots) == "number") and slots or 0 do
      local okInfo, info = pcall(C.GetContainerItemInfo, bag, slot)
      if okInfo and type(info) == "table" and not isSecret(info.itemID) and type(info.itemID) == "number" then
        local n = info.stackCount
        have[info.itemID] = (have[info.itemID] or 0) + ((not isSecret(n) and type(n) == "number") and n or 1)
      end
    end
  end
  return have
end

-- The buffs on a unit, by name and by spell number: each { left, dur } in
-- seconds, left = math.huge for one that doesn't run out. One the game says
-- another player cast also has theirs = true and by, the caster's name;
-- where the game doesn't say who cast it, it counts as your own. nil when
-- the game hides the buffs (Forever, in a fight).
local function aurasOf(unit)
  local get = C_UnitAuras and C_UnitAuras.GetAuraDataByIndex
  local byName, byId = {}, {}
  if not get then return byName, byId end
  for i = 1, 40 do
    local ok, a = pcall(get, unit, i, "HELPFUL")
    if not ok or a == nil then break end
    if isSecret(a) then return nil end
    local name, id, dur, ends = a.name, a.spellId, a.duration, a.expirationTime
    if isSecret(name) or isSecret(id) or isSecret(dur) or isSecret(ends) then return nil end
    local entry = { left = math.huge, name = name }
    -- The numbers that go with it, for a buff whose amount only the game knows.
    local pts = a.points
    if type(pts) == "table" and not isSecret(pts) then
      entry.points = {}
      for k, v in ipairs(pts) do
        if isSecret(v) then break end
        entry.points[k] = v
      end
    end
    if type(dur) == "number" and dur > 0 and type(ends) == "number" and ends > 0 then
      entry.left, entry.dur = ends - GetTime(), dur
    end
    local by = a.sourceUnit
    if not isSecret(by) and type(by) == "string" and by ~= "player" then
      -- In a raid your own buffs can come back under your raid name.
      local okSame, same = true, false
      if UnitIsUnit then okSame, same = pcall(UnitIsUnit, by, "player") end
      if okSame and not isSecret(same) and not same then
        entry.theirs = true
        local okName, who = pcall(UnitName, by)
        if okName and not isSecret(who) and type(who) == "string" then entry.by = who end
      end
    end
    if type(name) == "string" then byName[name] = entry end
    if type(id) == "number" then byId[id] = entry end
  end
  return byName, byId
end

-- Seconds the main hand's enchant has left, or nil when it has none.
-- Classic Era answers for both hands at once; Forever is asked per slot and
-- answers with a list.
local function weaponLeft()
  if C_Item and C_Item.GetWeaponEnchantInfo then
    local ok, list = pcall(C_Item.GetWeaponEnchantInfo, 0)
    if not ok or type(list) ~= "table" then return nil end
    if list.hasEnchant ~= nil then list = { list } end
    for _, e in ipairs(list) do
      if type(e) == "table" and not isSecret(e.hasEnchant) and e.hasEnchant then
        local ms = e.timeLeft
        return (not isSecret(ms) and type(ms) == "number") and ms / 1000 or math.huge
      end
    end
    return nil
  end
  if GetWeaponEnchantInfo then
    local has, ms = GetWeaponEnchantInfo()
    if has then return type(ms) == "number" and ms / 1000 or math.huge end
  end
end

-- Whether a buff with this much time left should be asked for again. A
-- short buff isn't asked for until its last quarter.
local function runningOut(left, dur)
  if db.minutes <= 0 then return false end
  local limit = db.minutes * 60
  if dur and dur > 0 then limit = math.min(limit, dur / 4) end
  return left < limit
end

-- A group member's role: "TANK", "HEALER" or "DAMAGER", then what the game
-- itself said and whether a raid's Main Tank mark made the difference. nil
-- when the game hides it. Forever gives every party member a role; where
-- the game gives none, a raid's Main Tank mark makes a tank and everyone
-- else counts as damage.
local function roleOf(unit)
  local said = "NONE"
  if UnitGroupRolesAssigned then
    local ok, role = pcall(UnitGroupRolesAssigned, unit)
    if ok and isSecret(role) then return nil end
    if ok and type(role) == "string" then said = role end
  end
  if said == "TANK" or said == "HEALER" or said == "DAMAGER" then return said, said, false end
  if IsInRaid() and GetPartyAssignment then
    local ok, marked = pcall(GetPartyAssignment, "MAINTANK", unit)
    if ok and not isSecret(marked) and marked then return "TANK", said, true end
  end
  return "DAMAGER", said, false
end

local function inDungeon()
  local inside, kind = IsInInstance()
  return inside and (kind == "party" or kind == "raid") or false
end

---------------------------------------------------------------------------
-- What your talents change
---------------------------------------------------------------------------
-- ShipshapeTalents.lua (made by tools/shipshape_talents.py from the game's
-- own tables, one set for each game) has, for every talent of a class that
-- changes a number of a spell, what it changes, by how much at each rank
-- and on which spells. A spell's tooltip gets a line for each change a
-- talent you have points in makes to it, and a talent's tooltip in the
-- talent window lists the spells it changes. Without the file both stay
-- silent. A talent is known by its key: the talent's ID on Classic Era, its
-- spell on Forever. One the game numbers differently is found by its name.
do
  local parsed                -- this class's list, read once your class is known
  local mine, mineAt          -- what the game said of your talents, and when
  local why                   -- why it said nothing, for debug
  local hooked = false        -- whether a talent's tooltip can be added to
  local lastSaid              -- the talent debug last wrote about
  local headed = setmetatable({}, { __mode = "k" })   -- tooltips that have our name now
  local cleared = setmetatable({}, { __mode = "k" })  -- tooltips that tell us when they are emptied
  local WHITE, GREEN, GOLD, GREY = { 1, 1, 1 }, { 0.5, 0.9, 0.5 }, { 1, 0.82, 0 }, { 0.6, 0.6, 0.6 }
  local STALE = 30            -- seconds the game's answer is kept, should it never say talents changed
  local WHOLE = 6             -- a talent's tooltip lists this many spells whole; over that, one fewer and a count

  -- A blank line and our name, so the lines stand apart from what other
  -- addons have put above them: once for each time a tooltip is filled. A
  -- tooltip that can't say when it is emptied gets them every time.
  function W.heading(tip)
    if headed[tip] then return end
    if not cleared[tip] and tip.HookScript then
      cleared[tip] = pcall(tip.HookScript, tip, "OnTooltipCleared", function(t) headed[t] = nil end) or nil
    end
    headed[tip] = cleared[tip]
    tip:AddLine(" ")
    tip:AddLine("Shipshape", GOLD[1], GOLD[2], GOLD[3])
  end

  -- The file's string for your class: its sets of spells, a '#', its talents.
  local function read()
    if parsed then return parsed end
    local t = { list = {}, byKey = {}, bySpell = {} }
    local _, class = UnitClass("player")
    if type(class) ~= "string" then return t end
    parsed = t
    local all = type(ShipshapeTalents) == "table" and ShipshapeTalents[onForever and "forever" or "classic"]
    local text = type(all) == "table" and all[class]
    if type(text) ~= "string" then return t end
    local setsText, talentsText = text:match("^([%d/,]*)#(.*)$")
    if not setsText then return t end
    local sets = {}
    for set in setsText:gmatch("[^,]+") do
      local ids = {}
      for id in set:gmatch("%d+") do ids[#ids + 1] = tonumber(id) end
      sets[#sets + 1] = ids
    end
    for one in talentsText:gmatch("[^;]+") do
      local key, spell, rest = one:match("^(%d+):(%d+)(.*)$")
      if key then
        local talent = { key = tonumber(key), spell = tonumber(spell), changes = {} }
        for label, values, at in rest:gmatch("|([^~|]+)~([^~|]+)~([%d,]+)") do
          local c = { label = label, values = {}, sets = {} }
          for v in values:gmatch("[^/]+") do c.values[#c.values + 1] = v end
          for i in at:gmatch("%d+") do
            local set = sets[tonumber(i)]
            if set and #set > 0 then c.sets[#c.sets + 1] = set end
          end
          if #c.values > 0 and #c.sets > 0 then
            talent.changes[#talent.changes + 1] = c
            for _, set in ipairs(c.sets) do
              for _, id in ipairs(set) do
                local hits = t.bySpell[id]
                if not hits then
                  hits = {}
                  t.bySpell[id] = hits
                end
                hits[#hits + 1] = { talent = talent, change = c }
              end
            end
          end
        end
        if #talent.changes > 0 then
          t.list[#t.list + 1] = talent
          t.byKey[talent.key] = talent
        end
      end
    end
    return t
  end

  -- A talent goes by the name of its spell.
  local function nameOf(talent)
    if not talent.name then talent.name = spellName(talent.spell) end
    return talent.name
  end
  local function byName(name)
    if isSecret(name) or type(name) ~= "string" then return end
    for _, talent in ipairs(read().list) do
      if nameOf(talent) == name then return talent end
    end
  end

  -- What the game says of your talents now: how many it listed (seen), how
  -- many have points (spent) and how many of those are in the file (listed,
  -- named of them found by name), the points in each talent of the file
  -- (rank) and every talent it listed by its key (all).
  local function ask()
    local got = { seen = 0, spent = 0, listed = 0, named = 0, rank = {}, all = {} }
    local t = read()
    local function note(key, name, rank)
      if isSecret(key) or type(key) ~= "number" then key = nil end
      if isSecret(name) or type(name) ~= "string" then name = nil end
      if isSecret(rank) or type(rank) ~= "number" then rank = nil end
      got.seen = got.seen + 1
      if key then got.all[key] = { name = name, rank = rank } end
      local talent = key and t.byKey[key]
      local found = talent or byName(name)
      if rank and rank > 0 then
        got.spent = got.spent + 1
        if found then got.listed = got.listed + 1 end
        if found and not talent then got.named = got.named + 1 end
      end
      if found and rank then got.rank[found] = rank end
    end
    why = nil
    local spec = C_SpecializationInfo
    local ok, err
    if onForever then
      -- Forever's talents are a tree of traits: a node has an entry, the
      -- entry a definition, and the definition the talent's spell.
      local tr = C_Traits
      if not (tr and tr.GetConfigInfo and tr.GetTreeNodes and tr.GetNodeInfo and tr.GetEntryInfo and tr.GetDefinitionInfo) then
        why = "this game has no calls for traits"
        return got
      end
      ok, err = pcall(function()
        local group = spec and spec.GetActiveSpecGroup and spec.GetActiveSpecGroup()
        if isSecret(group) or type(group) ~= "number" then group = 1 end
        local config = spec and spec.GetCombatConfigIDForSpecGroup and spec.GetCombatConfigIDForSpecGroup(group)
        if not config and C_ClassTalents and C_ClassTalents.GetActiveConfigID then config = C_ClassTalents.GetActiveConfigID() end
        if isSecret(config) or type(config) ~= "number" then
          why = "the game named no set of talents"
          return
        end
        local info = tr.GetConfigInfo(config)
        for _, tree in ipairs(type(info) == "table" and info.treeIDs or {}) do
          for _, node in ipairs(tr.GetTreeNodes(tree) or {}) do
            local n = tr.GetNodeInfo(config, node)
            local entry = type(n) == "table" and ((n.activeEntry and n.activeEntry.entryID) or (n.entryIDs and n.entryIDs[1]))
            local e = entry and tr.GetEntryInfo(config, entry)
            local d = type(e) == "table" and e.definitionID and tr.GetDefinitionInfo(e.definitionID)
            if type(d) == "table" then
              local id, name = d.spellID, d.overrideName
              if not name and not isSecret(id) and type(id) == "number" then name = spellName(id) end
              note(id, name, n.activeRank)
            end
          end
        end
      end)
    else
      local info = spec and spec.GetTalentInfo
      if not info and not GetTalentInfo then
        why = "this game has no calls for talents"
        return got
      end
      ok, err = pcall(function()
        local group = spec and spec.GetActiveSpecGroup and spec.GetActiveSpecGroup()
        if isSecret(group) or type(group) ~= "number" then group = nil end
        local tabs = GetNumTalentTabs and GetNumTalentTabs()
        if isSecret(tabs) or type(tabs) ~= "number" then tabs = 0 end
        for tab = 1, tabs do
          local count = GetNumTalents and GetNumTalents(tab)
          if isSecret(count) or type(count) ~= "number" then count = 0 end
          for i = 1, count do
            if info then
              local r = info({ specializationIndex = tab, talentIndex = i, groupIndex = group, isInspect = false, isPet = false })
              if not isSecret(r) and type(r) == "table" then note(r.talentID, r.name, r.rank) end
            else
              local name, _, _, _, rank = GetTalentInfo(tab, i)
              note(nil, name, rank)
            end
          end
        end
      end)
    end
    if not ok then why = "asking failed: " .. tostring(err) end
    return got
  end

  -- The same, kept until the game says talents changed. Before the game has
  -- your talents it lists none, and then it is asked again next time.
  local function myTalents()
    local now = GetTime and GetTime() or 0
    if mine and now - mineAt < STALE then return mine end
    local got = ask()
    if got.seen > 0 then
      mine, mineAt = got, now
    else
      mine = nil
    end
    return got
  end
  local function forget() mine = nil end
  for _, e in ipairs({ "CHARACTER_POINTS_CHANGED", "PLAYER_TALENT_UPDATE", "ACTIVE_TALENT_GROUP_CHANGED", "TRAIT_CONFIG_UPDATED" }) do
    on(e, forget)
  end

  -- What the talents you have points in change on a spell, for its tooltip:
  -- a list of { left, right }. A talent's name and points come once, over
  -- every change it makes. Empty when no talent of yours changes the spell,
  -- or the box is unticked.
  function W.talentLines(id)
    local out = {}
    if not db or not db.talentTip then return out end
    local hits = read().bySpell[id]
    if not hits then return out end
    local rank, last = myTalents().rank, nil
    for _, h in ipairs(hits) do
      local r = rank[h.talent]
      if r and r > 0 then
        local values = h.change.values
        r = math.min(r, #values)
        out[#out + 1] = {
          h.talent ~= last and format("%s (%d/%d)", nameOf(h.talent) or "A talent", r, #values) or " ",
          values[r] .. " " .. h.change.label,
        }
        last = h.talent
      end
    end
    return out
  end

  -- Adds those lines: the talent in white, what it changes in green.
  function W.talentTip(tip, lines)
    for _, l in ipairs(lines) do
      if tip.AddDoubleLine then
        tip:AddDoubleLine(l[1], l[2], WHITE[1], WHITE[2], WHITE[3], GREEN[1], GREEN[2], GREEN[3])
      else
        tip:AddLine(l[1] == " " and l[2] or (l[1] .. ": " .. l[2]), GREEN[1], GREEN[2], GREEN[3])
      end
    end
  end

  -- A talent's own tooltip in the talent window: each spell it changes and
  -- by how much at the rank you have. Without a point it is the first rank,
  -- in grey. `rank` is given when the window knows it (Forever, which counts
  -- a rank you picked and haven't learned yet).
  local function onTalentTip(tip, key, rank)
    if isSecret(key) or type(key) ~= "number" or type(tip) ~= "table" then return end
    if tip.IsForbidden and tip:IsForbidden() then return end
    if not db or not db.talentTip or not tip.AddLine then return end
    local got = myTalents()
    local seen = got.all[key]
    local talent = read().byKey[key] or (seen and byName(seen.name))
    if isSecret(rank) or type(rank) ~= "number" then
      rank = (talent and got.rank[talent]) or (seen and seen.rank) or 0
    end
    local rows = {}
    for _, c in ipairs(talent and talent.changes or {}) do
      local text = c.values[math.max(1, math.min(rank, #c.values))] .. " " .. c.label
      for _, set in ipairs(c.sets) do
        -- Any rank of the spell gives its name.
        local name
        for _, id in ipairs(set) do
          name = spellName(id)
          if name then break end
        end
        if name then rows[#rows + 1] = { name, text } end
      end
    end
    if debugging and key ~= lastSaid then
      lastSaid = key
      dbg("talent %d (%s), %d point%s: %s", key, (talent and nameOf(talent)) or (seen and seen.name) or "no name", rank,
        rank == 1 and "" or "s", talent and format("%d line%s", #rows, #rows == 1 and "" or "s") or "not in the list")
    end
    if #rows == 0 then return end
    W.heading(tip)
    local left, right = WHITE, GREEN
    if rank < 1 then
      left, right = GREY, GREY
      tip:AddLine("With one point:", GREY[1], GREY[2], GREY[3])
    end
    local show = #rows > WHOLE and WHOLE - 1 or #rows
    for i = 1, show do
      if tip.AddDoubleLine then
        tip:AddDoubleLine(rows[i][1], rows[i][2], left[1], left[2], left[3], right[1], right[2], right[3])
      else
        tip:AddLine(rows[i][1] .. ": " .. rows[i][2], right[1], right[2], right[3])
      end
    end
    if #rows > show then tip:AddLine(format("and %d more", #rows - show), GREY[1], GREY[2], GREY[3]) end
    -- The tooltip was drawn before these lines: draw it again, to fit them.
    if tip.Show then tip:Show() end
  end
  local function safely(...)
    local ok, err = pcall(onTalentTip, ...)
    if not ok then dbg("a talent's tooltip: %s", tostring(err)) end
  end

  -- Classic Era's talent window fills its tooltip with SetTalent(talent,
  -- inspecting, pet, set): someone else's talents and a pet's aren't yours.
  if GameTooltip and type(GameTooltip.SetTalent) == "function" and hooksecurefunc then
    hooked = pcall(hooksecurefunc, GameTooltip, "SetTalent", function(tip, id, inspect, pet)
      if inspect or pet then return end
      safely(tip, id)
    end)
  end
  -- Forever's builds the tooltip line by line and then tells whoever
  -- listens, with the talent's button: its spell, and the node it stands on.
  if EventRegistry and EventRegistry.RegisterCallback then
    local listening = pcall(EventRegistry.RegisterCallback, EventRegistry, "TalentDisplay.TooltipCreated",
      function(_, button, tip)
        if type(button) ~= "table" then return end
        local node = button.GetNodeInfo and button:GetNodeInfo()
        safely(tip, button.GetSpellID and button:GetSpellID(), type(node) == "table" and node.currentRank or nil)
      end, W)
    hooked = hooked or listening
  end

  -- For /shipshape debug. The game is asked afresh.
  function W.talentState()
    local t, got = read(), ask()
    return format("Talents: %d in the list for your class (%s); the game shows %d of yours, %d with points, %d of those in the list%s%s. Talent tooltips: %s.",
      #t.list, onForever and "Forever" or "Classic Era", got.seen, got.spent, got.listed,
      got.named > 0 and format(" (%d found by name, not by number)", got.named) or "",
      why and (" (" .. why .. ")") or "", hooked and "hooked" or "this game gave no way to add to them")
  end
end

---------------------------------------------------------------------------
-- What the trainer sells
---------------------------------------------------------------------------
-- ShipshapeSpells.lua (made by tools/shipshape_spells.py from Wowhead's
-- lists, one for each game) has every spell a class's trainer sells as a
-- ladder of steps, lowest rank first. A step is { ids, rank, level, sold }:
-- sold is false for a rank no trainer sells (the first rank of a talent, a
-- last rank that drops as a book), rank is 0 for a spell without ranks.
-- The file has each sold step's price too, which nothing shows: the player
-- asked for the levels only. The next thing to buy is the step after the highest one
-- you have, so a talent's later ranks are only offered once you have it.
-- A spell's tooltip lists every step, with that one marked, and a level-up
-- says in chat what became available. Without the file both stay silent.
do
  local ladders               -- this class's ladders, read once your class is known
  local ladderOf = {}         -- spell number -> its ladder
  local leveledTo = 0         -- PLAYER_LEVEL_UP comes before UnitLevel moves
  local lastSaid              -- the spell debug last wrote about
  local GREEN, GOLD, GREY = { 0.5, 0.9, 0.5 }, { 1, 0.82, 0 }, { 0.6, 0.6, 0.6 }

  local function read()
    if ladders then return ladders end
    local _, class = UnitClass("player")
    if type(class) ~= "string" then return {} end
    ladders = {}
    local all = type(ShipshapeSpells) == "table" and ShipshapeSpells[onForever and "forever" or "classic"]
    local text = type(all) == "table" and all[class]
    if type(text) ~= "string" then return ladders end
    for spell in text:gmatch("[^;]+") do
      local steps = {}
      for step in spell:gmatch("[^,]+") do
        local ids, rank, lvl, cost = step:match("^([%d/]+):(%d+):(%d+):(%d*)$")
        if ids then
          local st = { ids = {}, rank = tonumber(rank), level = tonumber(lvl), sold = cost ~= "" }
          for id in ids:gmatch("%d+") do
            st.ids[#st.ids + 1] = tonumber(id)
            ladderOf[tonumber(id)] = steps
          end
          steps[#steps + 1] = st
        end
      end
      if #steps > 0 then ladders[#ladders + 1] = steps end
    end
    return ladders
  end

  local function myLevel()
    local l = UnitLevel and UnitLevel("player")
    if isSecret(l) or type(l) ~= "number" then l = 0 end
    return math.max(l, leveledTo)
  end

  -- The highest step you have, 0 for none. Having a later rank counts for
  -- the earlier ones: the game doesn't always list those as known.
  local function haveOf(steps)
    for i = #steps, 1, -1 do
      for _, id in ipairs(steps[i].ids) do
        if knows(id) then return i end
      end
    end
    return 0
  end

  -- The step the trainer sells you next, or nil.
  local function nextStep(steps)
    local st = steps[haveOf(steps) + 1]
    if st and st.sold then return st end
  end

  -- "A", "A and B", "A, B and C".
  local function inWords(t)
    if #t < 2 then return t[1] or "" end
    return table.concat(t, ", ", 1, #t - 1) .. " and " .. t[#t]
  end

  -- The ladder a spell number is on, for one number or a list of them.
  local function ladderFor(id)
    read()
    if type(id) ~= "table" then return ladderOf[id] end
    for _, i in ipairs(id) do
      if ladderOf[i] then return ladderOf[i] end
    end
  end

  -- The level the rank you would cast is learned at, or nil when nothing
  -- says: the highest step you have on the trainer's list, and for a spell
  -- that isn't on it (a group's version that comes from a book) what the
  -- game says for its name.
  function W.learnedAt(ids, name)
    local steps = ladderFor(ids)
    if steps then
      for i = #steps, 1, -1 do
        for _, id in ipairs(steps[i].ids) do
          if knows(id) then return steps[i].level end
        end
      end
    end
    local ask = C_Spell and C_Spell.GetSpellLevelLearned
    if not ask then return nil end
    local ok, l = pcall(ask, name)
    if ok and not isSecret(l) and type(l) == "number" then return l end
  end

  -- The next thing to buy in one line, and whether the trainer has it now.
  -- Nil when there is nothing more to buy, or the box is unticked.
  function W.trainLine(id)
    if not db or not db.trainTip then return end
    local steps = ladderFor(id)
    local st = steps and nextStep(steps)
    if not st then return end
    local ready = st.level <= myLevel()
    if st.rank > 0 then
      return ready and format("Rank %d at your trainer now", st.rank) or format("Rank %d at level %d", st.rank, st.level), ready
    end
    return ready and "At your trainer now" or format("Learn at level %d", st.level), ready
  end

  -- Adds that line to a tooltip: gold when you can buy it now, grey before.
  -- Shipshape's own icons have it, and so has a spell without ranks.
  function W.trainTip(tip, id)
    local line, ready = W.trainLine(id)
    if not line then return end
    local c = ready and GOLD or GREY
    tip:AddLine(line, c[1], c[2], c[3])
    return line
  end

  -- Every rank of a spell for its tooltip, lowest first: the rank and the
  -- level it is learned at, and beside it "learned" (green), "at your
  -- trainer now" (gold) for the one you can buy, or "not from a trainer"
  -- for a rank that is a talent or a book. A rank still to come has its
  -- level and nothing more. Returns how many lines that made.
  local function rankTip(tip, steps)
    local have, lvl = haveOf(steps), myLevel()
    for i, st in ipairs(steps) do
      local left = st.level > 0 and format("Rank %d (level %d)", st.rank, st.level) or format("Rank %d", st.rank)
      local right, c = nil, GREY
      if i <= have then
        right, c = "learned", GREEN
      elseif not st.sold then
        right = "not from a trainer"
      elseif i == have + 1 and st.level <= lvl then
        right, c = "at your trainer now", GOLD
      end
      if not right then
        tip:AddLine(left, c[1], c[2], c[3])
      elseif tip.AddDoubleLine then
        tip:AddDoubleLine(left, right, c[1], c[2], c[3], c[1], c[2], c[3])
      else
        tip:AddLine(left .. ": " .. right, c[1], c[2], c[3])
      end
    end
    return #steps
  end

  -- The game's tooltip of a spell, in the spellbook or on a bar. `from` is
  -- " in a macro" for a macro that shows the spell, for debug.
  local function onSpellTip(tip, id, from)
    if isSecret(id) or type(id) ~= "number" or type(tip) ~= "table" then return end
    if tip.IsForbidden and tip:IsForbidden() then return end
    if not db or not tip.AddLine then return end
    local said
    -- What your talents change on it comes first, over the ranks.
    local talents = W.talentLines(id)
    local steps = db.trainTip and ladderFor(id)
    local ranks = steps and steps[1].rank > 0
    if #talents > 0 or ranks or W.trainLine(id) then W.heading(tip) end
    W.talentTip(tip, talents)
    if db.trainTip then
      if ranks then
        local n = rankTip(tip, steps)
        said = format("%d rank%s listed, %s", n, n == 1 and "" or "s", W.trainLine(id) or "nothing more to buy")
      else
        said = W.trainTip(tip, id)
      end
    end
    from = from or ""
    if debugging and id .. from ~= lastSaid then
      lastSaid = id .. from
      said = said or (not db.trainTip and "the list of ranks is switched off")
        or (ladderFor(id) and "nothing more to buy") or "not on your trainer's list"
      if #talents > 0 then said = format("%d talent line%s, %s", #talents, #talents == 1 and "" or "s", said) end
      dbg("spell %d%s: %s", id, from, said)
    end
  end

  -- The game's tooltip of a macro on a bar. It is a kind of its own, so the
  -- call for spells doesn't run for it: what the macro shows is in the first
  -- line of the tooltip's data, as a kind (an item or a spell) and a number.
  local function onMacroTip(tip, data)
    local lines = not isSecret(data) and type(data) == "table" and data.lines
    local line = not isSecret(lines) and type(lines) == "table" and lines[1]
    local kind, id
    if not isSecret(line) and type(line) == "table" then kind, id = line.tooltipType, line.tooltipID end
    if not isSecret(kind) and not isSecret(id) and kind == Enum.TooltipDataType.Spell and type(id) == "number" then
      return onSpellTip(tip, id, " in a macro")
    end
    if not debugging then return end
    local function word(v) return isSecret(v) and "hidden" or v == nil and "none" or tostring(v) end
    local found = format("kind %s, number %s", word(kind), word(id))
    if found ~= lastSaid then
      lastSaid = found
      dbg("a macro's tooltip shows no spell (%s)", found)
    end
  end

  -- Both games fill tooltips through TooltipDataProcessor (Blizzard's
  -- TooltipDataHandler.lua is the same file in each); the script hook is
  -- for a client that doesn't have it.
  local hooked = false
  local macros = "this game gave no way to add to them"
  if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType
    and Enum.TooltipDataType.Spell then
    hooked = pcall(TooltipDataProcessor.AddTooltipPostCall, Enum.TooltipDataType.Spell, function(tip, data)
      if type(data) == "table" then onSpellTip(tip, data.id) end
    end)
    if hooked and Enum.TooltipDataType.Macro
      and pcall(TooltipDataProcessor.AddTooltipPostCall, Enum.TooltipDataType.Macro, onMacroTip) then
      macros = "hooked"
    end
  end
  if not hooked and GameTooltip and GameTooltip.HookScript and GameTooltip.GetSpell then
    -- This script runs for a macro that shows a spell as well.
    hooked = pcall(GameTooltip.HookScript, GameTooltip, "OnTooltipSetSpell", function(tip)
      local _, id = tip:GetSpell()
      onSpellTip(tip, id)
    end)
    if hooked then macros = "the same hook" end
  end

  -- For /shipshape debug.
  function W.trainState()
    return format("Trainer's list: %d spells for your class (%s). Spell tooltips: %s. Macro tooltips: %s.", #read(),
      onForever and "Forever" or "Classic Era", hooked and "hooked" or "this game gave no way to add to them", macros)
  end

  on("PLAYER_LEVEL_UP", function(newLevel)
    if not isSecret(newLevel) and type(newLevel) == "number" then leveledTo = newLevel end
    if not db.trainSay then return end
    local lvl = myLevel()
    local new, older = {}, 0
    for _, steps in ipairs(read()) do
      local st = nextStep(steps)
      if st and st.level == lvl then
        local name = spellName(st.ids[1])
        if name then
          new[#new + 1] = st.rank > 0 and format("%s (Rank %d)", name, st.rank) or name
        end
      elseif st and st.level < lvl then
        older = older + 1
      end
    end
    if #new == 0 then return end
    table.sort(new)
    say("at level %d your trainer has %s.%s", lvl, inWords(new),
      older > 0 and format(" %d more from earlier levels.", older) or "")
  end)
end

---------------------------------------------------------------------------
-- The window
---------------------------------------------------------------------------
-- Three frames: the mover (a bar you drag, only there while moving), the
-- holder (which the game itself hides in a fight, if you want that) and the
-- window. The window has a card for each person: a dark backing with a
-- stripe in their class's colour, their name, and beneath it an icon for
-- each thing they are missing, and a grey one for each buff another player
-- gave them that you could give yourself. The icons are the game's
-- secure cast buttons, so they and everything they sit in can only be
-- changed outside a fight: in one, the window keeps what it showed when
-- the fight began.
local window, holder, mover
local icons, heads = {}, {}
local watched = {}          -- the units whose buffs matter
local moving = false
local driven = false        -- whether the game is hiding the holder in fights
local shownAs = ""          -- what is wanted in words, to tell when it changes

do
  local WIDTH, ROW = 210, 20  -- the bar you drag
  local STEP, HEAD = 24, 13   -- an icon with its gap, and a name's line
  local PER_ROW = 8           -- icons side by side before a next line
  local MIN_WIDTH = 70
  local STRIPE = 3            -- the class-coloured edge of a card
  local LEFT, RIGHT = 8, 6    -- where a card's icons start, and the room after them
  local GAP = 3               -- between one card and the next
  local KIND_GAP = 6          -- more room between one kind of thing and the next
  -- The order of the kinds on a card: what you cast first (on yourself, then
  -- the buffs you give everyone), then the kinds of item, then your own items.
  local RANK = { self = 1, others = 2 }
  for i, kind in ipairs(ITEM_KINDS) do RANK[kind.key] = 2 + i end
  RANK.other = 3 + #ITEM_KINDS
  local cards = {}            -- { back, stripe } for each person the window holds
  local moreBack              -- the backing of the line below
  local NAMES = 3             -- names written out in debug before "+N"
  local more                  -- the line that says how many people didn't fit

  local function minutesLeft(left) return math.max(1, math.ceil(left / 60)) end

  -- Everyone whose buffs count, you first.
  local function roster()
    local list = { "player" }
    local function add(unit)
      if UnitExists(unit) and not UnitIsUnit(unit, "player") then list[#list + 1] = unit end
    end
    if IsInRaid() then
      for i = 1, 40 do add("raid" .. i) end
      if db.pets then
        add("pet")
        for i = 1, 40 do add("raidpet" .. i) end
      end
    else
      for i = 1, 4 do add("party" .. i) end
      if db.pets then
        add("pet")
        for i = 1, 4 do add("partypet" .. i) end
      end
    end
    return list
  end

  -- The buffs food leaves, as the game names them: Well Fed by name (many
  -- spells share it), the others by their numbers.
  local function fed(mine)
    local has = mine.byName[spellName(WELL_FED) or "Well Fed"]
    for _, id in ipairs(FOOD_BUFFS) do has = has or mine.byId[id] end
    return has
  end

  -- The most each thing is raised by one buff on you, and which buff that
  -- is: { key -> amount }, { key -> name }. A buff about to run out doesn't
  -- count.
  local function raised(mine)
    local most, by = {}, {}
    for id, e in pairs(mine.byId) do
      local gives = not runningOut(e.left, e.dur) and buffGives(id)
      if gives and not gives.item then
        for _, g in ipairs(gives) do
          local n = g.amount or (e.points and e.points[g.index])
          if g.key ~= "x" and type(n) == "number" and n > (most[g.key] or 0) then
            most[g.key], by[g.key] = n, e.name
          end
        end
      end
    end
    return most, by
  end

  -- The name of a buff on you that gives at least as much of everything the
  -- spell would, or nil. Something the list can't compare ("x") is never
  -- matched.
  local function matchedBy(spell, mine)
    local gives = buffGives(spell)
    if not gives then return nil end
    if not mine.most then mine.most, mine.mostBy = raised(mine) end
    for _, g in ipairs(gives) do
      if g.key == "x" or not g.amount or (mine.most[g.key] or 0) < g.amount then return nil end
    end
    return mine.mostBy[gives[1].key]
  end

  -- The row for an item in your bags, or nil when what it gives is on you,
  -- or a buff on you gives as much (mine.matched then says so, for debug).
  -- how is "weapon" for one that goes on your main hand, "food" for food.
  local function itemRow(id, count, how, mine)
    local name = itemName(id)
    if not name then
      requestItem(id)
      return nil
    end
    local row = { title = name, icon = itemIcon(id), count = "", item = id, bags = count }
    if how == "weapon" then
      if not (GetInventoryItemID and GetInventoryItemID("player", MAIN_HAND)) then return nil end
      local left = weaponLeft()
      if left and not runningOut(left) then return nil end
      row.names, row.slot = "your weapon", MAIN_HAND
      row.who = { { name = "your weapon", left = left } }
      return row
    end
    local has
    if how == "food" then
      has = fed(mine)
    else
      local cast, spell = itemSpell(id)
      if not cast then
        requestItem(id)
        return nil
      end
      has = (spell and mine.byId[spell]) or mine.byName[cast]
    end
    if has and not runningOut(has.left, has.dur) then return nil end
    local _, spell = itemSpell(id)
    local by = not isSecret(spell) and matchedBy(spell, mine)
    if by then
      mine.matched = mine.matched or {}
      mine.matched[#mine.matched + 1] = format("%s (%s)", name, by)
      return nil
    end
    row.names = "you"
    row.who = { { name = "you", left = has and has.left } }
    return row
  end

  -- Names for debug: the first few, then how many more.
  local function named(names)
    local text = table.concat(names, ", ", 1, math.min(#names, NAMES))
    if #names > NAMES then text = text .. " +" .. (#names - NAMES) end
    return text
  end

  -- A buff doesn't land on someone more than BELOW levels under the level
  -- its rank is learned at: the game says "Target is too low level" and the
  -- cast still costs the global cooldown. That is Classic Era's rule (seen
  -- in game with /cast); that Forever has the same one is a guess.
  local BELOW = 10
  -- Someone's level, or nil when the game doesn't say.
  local function levelOf(unit)
    if not UnitLevel then return nil end
    local l = UnitLevel(unit)
    if isSecret(l) or type(l) ~= "number" or l < 1 then return nil end
    return l
  end
  local function tooLow(names, title, need)
    return format("%s for %s (learned at %d)", table.concat(names, ", "), title, need)
  end

  -- What is missing right now, buff by buff and then item by item, or nil
  -- when the game won't say what buffs people have. Each is { title, icon,
  -- count, names, cat, who = { { unit, at, class, name, far, left } }, then
  -- what a click does: spell and group, or item and slot }. at is a person's
  -- place in the group, you first; cat is the category it comes from.
  -- Someone who has the buff from another player is in who as well, with
  -- theirs = true and by, the caster's name: their icon is grey, and a
  -- click casts your own over it. missing counts the ones without it.
  -- Someone too low level for the rank you have isn't in who at all, and
  -- someone too low for the group's version only has noGroup = true: their
  -- icon has no right-click. want.low says who was left out, for debug.
  local function wanted()
    local want = { low = {} }
    if UnitIsDeadOrGhost("player") then return want end
    local dungeon = inDungeon()
    local open, any = {}, false
    for _, cat in ipairs(CATS) do
      open[cat.key] = catOpen(cat.key, dungeon)
      any = any or open[cat.key]
    end
    if not any then
      watched = {}
      return want
    end

    -- Other people's buffs are only read when buffs for others are asked for.
    local units, auras = {}, {}
    for _, unit in ipairs(open.others and roster() or { "player" }) do
      if unit == "player" or (not UnitIsDeadOrGhost(unit) and UnitIsConnected(unit)) then
        local byName, byId = aurasOf(unit)
        if not byName then return nil end
        units[#units + 1] = unit
        auras[unit] = { byName = byName, byId = byId }
      end
    end
    watched = {}
    for _, unit in ipairs(units) do watched[unit] = true end
    -- Roles only matter for buffs you give others.
    local roles = {}
    if open.others then
      for _, unit in ipairs(units) do
        roles[unit] = roleOf(unit)
        if not roles[unit] then return nil end
      end
    end

    local taken = {}  -- taken[set][unit]: a buff of that set is already asked for (or not needed) there
    for _, target in ipairs({ "others", "self" }) do
      for _, buff in ipairs(open[target] and buffsOf[target] or {}) do
        local found = picked(target, buff.key, buff.off) and (not cdb.dungeon[buff.key] or dungeon) and resolve(buff)
        if found then
          local who = {}
          local need = W.learnedAt(buff.ids, found.name)
          local groupNeed = found.group and W.learnedAt(buff.groupIds, found.group)
          local low, lowGroup = {}, {}
          for at, unit in ipairs(units) do
            local _, class = UnitClass(unit)
            local fits = (unit == "player" or not buff.self) and not (buff.skip and class and buff.skip[class])
            local kept = not buff.self and cdb.roles[buff.key]
            if kept and kept[roles[unit]] == false then fits = false end
            -- Too low for one of a set leaves them the next of the set.
            local lvl = fits and unit ~= "player" and levelOf(unit)
            local short = (lvl and need and lvl + BELOW < need) or false
            local noGroup = (lvl and groupNeed and lvl + BELOW < groupNeed) or nil
            if short then fits = false end
            if fits and buff.set then
              taken[buff.set] = taken[buff.set] or {}
              if taken[buff.set][unit] then fits = false end
              taken[buff.set][unit] = true
            end
            if fits or short then
              local a = auras[unit]
              local has
              if buff.weapon then
                local left = weaponLeft()
                has = left and { left = left }
                if not (GetInventoryItemID and GetInventoryItemID("player", MAIN_HAND)) then has = { left = math.huge } end
              else
                has = a.byName[found.name] or (found.group and a.byName[found.group])
                if not has then
                  for _, id in ipairs(buff.ids) do has = has or a.byId[id] end
                  for _, id in ipairs(buff.groupIds or {}) do has = has or a.byId[id] end
                end
                -- Of buffs you put on yourself that replace each other, any
                -- one that is ticked will do.
                if not has and buff.set and buff.self then
                  for _, other in ipairs(buffsOf.self) do
                    if other.set == buff.set and picked("self", other.key, other.off) then
                      has = has or a.byName[gameName(other)]
                    end
                  end
                end
              end
              local lacks = not has or runningOut(has.left, has.dur)
              local name = unit == "player" and "you" or (UnitName(unit)) or "?"
              if short then
                -- Debug names the ones who would have had an icon.
                if lacks then low[#low + 1] = format("%s (level %d)", name, lvl) end
              elseif lacks or (db.theirs and has.theirs) then
                if noGroup then lowGroup[#lowGroup + 1] = format("%s (level %d)", name, lvl) end
                who[#who + 1] = { unit = unit, at = at, class = class, name = name,
                                  far = unit ~= "player" and not inRange(found.name, unit), left = has and has.left,
                                  theirs = not lacks or nil, by = not lacks and has.by or nil, noGroup = noGroup }
              end
            end
          end
          if #low > 0 then want.low[#want.low + 1] = tooLow(low, found.name, need) end
          if #lowGroup > 0 then want.low[#want.low + 1] = tooLow(lowGroup, found.group, groupNeed) end
          if #who > 0 then
            local lacking, lent = {}, {}
            for _, p in ipairs(who) do tinsert(p.theirs and lent or lacking, p.name) end
            local text = named(lacking)
            if #lent > 0 then text = (text ~= "" and text .. "; " or "") .. "from others: " .. named(lent) end
            want[#want + 1] = { title = found.name, icon = found.icon, names = text, who = who, missing = #lacking,
                                count = (not buff.self and #units > 1 and #lacking > 0) and tostring(#lacking) or "",
                                spell = found.name, group = found.group, cat = target, ids = buff.ids }
          end
        end
      end
    end

    -- Items: the ones on Shipshape's lists that are in your bags, by kind
    -- and then by name, and last the ones you added yourself (which are
    -- never listed twice).
    local mine = auras.player
    local own = {}
    for _, it in ipairs(cdb.items) do own[it.id] = true end
    local itemsOpen = false
    for _, kind in ipairs(ITEM_KINDS) do itemsOpen = itemsOpen or open[kind.key] end
    local have = itemsOpen and carried() or nil  -- the bags are only looked through when it matters
    local byKind = {}
    for id, count in pairs(have or {}) do
      local kind = ITEM_KIND[id]
      if kind and open[kind.key] and not own[id] and picked(kind.key, FOOD_GROUP[id] or id) then
        local row = itemRow(id, count, (kind.key == "weapon" and "weapon") or (kind.key == "food" and "food") or nil, mine)
        if row then
          row.cat = kind.key
          byKind[kind.key] = byKind[kind.key] or {}
          tinsert(byKind[kind.key], row)
        end
      end
    end
    for _, kind in ipairs(ITEM_KINDS) do
      local found = byKind[kind.key] or {}
      table.sort(found, function(a, b)
        local x, y = a.title:lower(), b.title:lower()
        if x ~= y then return x < y end
        return a.item < b.item
      end)
      for _, row in ipairs(found) do want[#want + 1] = row end
    end
    if open.other then
      for _, it in ipairs(cdb.items) do
        local count = itemCount(it.id)
        if picked("other", it.id) and (count > 0 or not itemName(it.id)) then
          local row = itemRow(it.id, count, it.weapon and "weapon" or nil, mine)
          if row and count > 0 then
            row.cat = "other"
            want[#want + 1] = row
          end
        end
      end
    end
    want.matched = mine.matched
    return want
  end

  local function attr(row, key, value)
    if row:GetAttribute(key) ~= value then row:SetAttribute(key, value) end
  end

  -- A name in its class's colour, as the game has them.
  local function inClassColour(name, class)
    local colour = class and type(RAID_CLASS_COLORS) == "table" and RAID_CLASS_COLORS[class]
    local code = type(colour) == "table" and colour.colorStr
    if type(code) ~= "string" then return name end
    return "|c" .. code .. name .. "|r"
  end

  -- What is missing, person by person: you first, then the group in its own
  -- order. Each block is { at, class, label, icons = { { want, who } } }. What you
  -- use yourself (items) is in your block. A block's icons are in the order
  -- of their kinds; within a kind what is missing comes before what someone
  -- else gave, each as they were found.
  local function blocksOf(want)
    local list, byUnit = {}, {}
    for _, w in ipairs(want) do
      for _, p in ipairs(w.who) do
        local unit = p.unit or "player"
        local block = byUnit[unit]
        if not block then
          local mine = unit == "player"
          local class = mine and playerClass or p.class
          block = { at = mine and 1 or p.at, icons = {}, class = class,
                    label = inClassColour(mine and "you" or p.name, class) }
          byUnit[unit] = block
          list[#list + 1] = block
        end
        block.icons[#block.icons + 1] = { want = w, who = p, nth = #block.icons + 1 }
      end
    end
    for _, block in ipairs(list) do
      table.sort(block.icons, function(a, b)
        local x, y = RANK[a.want.cat] or 99, RANK[b.want.cat] or 99
        if x ~= y then return x < y end
        if (a.who.theirs == true) ~= (b.who.theirs == true) then return b.who.theirs == true end
        return a.nth < b.nth
      end)
    end
    table.sort(list, function(a, b) return a.at < b.at end)
    return list
  end

  -- Where something in the window goes: across and down from its top left
  -- corner. It is only moved when that changes.
  local function place(region, x, y)
    local at = x .. ":" .. y
    if region.at == at then return end
    region:ClearAllPoints()
    region:SetPoint("TOPLEFT", window, "TOPLEFT", x, -y)
    region.at = at
  end

  -- A class's colour as numbers: grey when the game has none for it.
  local function classRGB(class)
    local c = class and type(RAID_CLASS_COLORS) == "table" and RAID_CLASS_COLORS[class]
    if type(c) == "table" and type(c.r) == "number" and type(c.g) == "number" and type(c.b) == "number" then
      return c.r, c.g, c.b
    end
    return 0.6, 0.6, 0.6
  end

  -- A backing goes right across the window, y down from its top and h high.
  -- Like everything else, it is only moved when that changes.
  local function lay(back, y, h)
    local at = y .. ":" .. h
    if back.at ~= at then
      back:ClearAllPoints()
      back:SetPoint("TOPLEFT", window, "TOPLEFT", 0, -y)
      back:SetPoint("TOPRIGHT", window, "TOPRIGHT", 0, -y)
      back:SetHeight(h)
      back.at = at
    end
    back:Show()
  end

  -- Put the cards on screen. Only ever called outside a fight.
  -- True while the last look before a fight is taken (see the icons' buttons).
  local fightComing = false

  local function show(want)
    local blocks = blocksOf(want)
    local y, used, reach, people, width = 0, 0, 0, 0, MIN_WIDTH
    for i, head in ipairs(heads) do
      local block, card = blocks[i], cards[i]
      if block and used < #icons then
        people = i
        local top = y
        head:SetText(block.label)
        place(head, LEFT + 1, y + 3)
        head:Show()
        local wide = (head.GetUnboundedStringWidth or head.GetStringWidth)(head)
        if type(wide) == "number" then width = math.max(width, LEFT + 1 + wide + RIGHT) end
        y = y + 3 + HEAD + 1
        -- Icons go across until a line is as long as PER_ROW of them, with
        -- more room where one kind ends and the next begins (but never at
        -- the start of a line).
        local x, line, last = LEFT, 0, nil
        for _, it in ipairs(block.icons) do
          if used < #icons then
            used = used + 1
            local b, w, p = icons[used], it.want, it.who
            if last and w.cat ~= last then x = x + KIND_GAP end
            if x + STEP > LEFT + PER_ROW * STEP then x, line = LEFT, line + 1 end
            place(b, x, y + line * STEP)
            reach = math.max(reach, x + STEP - 2)
            x = x + STEP
            last = w.cat
            b.icon:SetTexture(w.icon)
            -- Someone out of reach: the icon is there, but faint. A buff
            -- another player gave: grey, and less faint.
            b.icon:SetAlpha(p.far and 0.35 or (p.theirs and 0.7 or 1))
            b.icon:SetDesaturated((p.far or p.theirs) and true or false)
            -- Someone out of range can't be buffed, so their button takes
            -- no click. In a fight a button can't be switched on or off, so
            -- as one starts they are all switched on: whoever comes close
            -- during the fight can be buffed, and for the others the game
            -- itself says they are too far.
            b.off = p.far == true and not fightComing
            b:SetEnabled(not b.off)
            b.tip = it
            if w.item then
              attr(b, "*type1", "item")
              attr(b, "*item1", "item:" .. w.item)
              attr(b, "*spell1", nil)
              attr(b, "target-slot", w.slot)
              attr(b, "unit", "player")
              attr(b, "*type2", nil)
              attr(b, "*spell2", nil)
            else
              attr(b, "*type1", "spell")
              attr(b, "*spell1", w.spell)
              attr(b, "*item1", nil)
              attr(b, "target-slot", nil)
              attr(b, "unit", p.unit)
              local group = not p.noGroup and w.group or nil
              attr(b, "*type2", group and "spell" or nil)
              attr(b, "*spell2", group)
            end
            b:Show()
          end
        end
        y = y + (line + 1) * STEP + 2
        local r, g, b = classRGB(block.class)
        card.stripe:SetColorTexture(r, g, b, 1)
        card.stripe:Show()
        lay(card.back, top, y - top)
        y = y + GAP
      else
        head:Hide()
        card.back:Hide()
        card.stripe:Hide()
      end
    end
    for i = used + 1, #icons do
      local b = icons[i]
      b.tip = nil
      if b:IsShown() then b:Hide() end
    end
    local left = #blocks - people
    if left > 0 then
      more:SetText(left == 1 and "and 1 more person" or format("and %d more people", left))
      place(more, LEFT + 1, y + 2)
      more:Show()
      lay(moreBack, y, HEAD + 4)
      y = y + HEAD + 4
    else
      more:Hide()
      moreBack:Hide()
      y = y - GAP
    end
    window.want = want  -- what the icons were made from
    if used > 0 then
      window:SetSize(math.max(width, reach + RIGHT), y)
      window:Show()
    else
      window:Hide()
    end
  end

  -- Everyone's role in words, for debug: what Shipshape takes them for and
  -- what the game said. nil when buffs for others aren't asked for.
  function W.rolesInWords()
    if not catOpen("others", inDungeon()) then return nil end
    local t = {}
    for _, unit in ipairs(roster()) do
      local role, said, marked = roleOf(unit)
      t[#t + 1] = format("%s %s (the game says %s%s)", unit == "player" and "you" or (UnitName(unit)) or "?",
        role and ROLE_LABEL[role] or "hidden", tostring(said), marked and ", main tank" or "")
    end
    return table.concat(t, ", ")
  end

  -- What is missing in words, for debug.
  local function inWords(want)
    local t = {}
    for i, w in ipairs(want) do
      t[i] = w.title .. (w.count ~= "" and (" " .. w.count) or "") .. ": " .. w.names
    end
    local words = #t == 0 and "nothing is missing" or table.concat(t, "; ")
    if want.low and #want.low > 0 then words = words .. "; too low level: " .. table.concat(want.low, "; ") end
    if want.matched then words = words .. "; a buff on you gives as much: " .. table.concat(want.matched, ", ") end
    return words
  end

  -- Look again at who is missing what. In a fight nothing may be changed,
  -- so it waits for the fight to end.
  function W.refresh()
    if not window or InCombatLockdown() then return end
    local want = wanted()
    if not want then
      dbg("the game is hiding buffs right now: the window stays as it was")
      return
    end
    show(want)
    -- The first look after login is kept quiet: login prints one line at most.
    local words = inWords(want)
    if words ~= shownAs then
      if shownAs ~= "" then dbg("%s", words) end
      shownAs = words
    end
  end

  -- Many events arrive in a burst (a group buff lands on five people), so a
  -- look is asked for and done once, a moment later.
  local asked = false
  function W.soon()
    if asked then return end
    asked = true
    C_Timer.After(0.1, function()
      asked = false
      W.refresh()
    end)
  end

  -- Nothing tells an addon that someone walked into range or that a buff
  -- got down to its last minutes, so it also looks every few seconds.
  local function tick()
    W.refresh()
    C_Timer.After(3, tick)
  end

  local function showTip(b)
    local it = b.tip
    if not it then return end
    local w, p = it.want, it.who
    GameTooltip:SetOwner(b, "ANCHOR_RIGHT")
    GameTooltip:SetText(w.title, 1, 1, 1)
    local line = p.name
    if p.far then
      line = line .. " (out of range)"
    elseif p.theirs then
      line = line .. " (from " .. (p.by or "someone else")
      if p.left and p.left ~= math.huge then line = line .. format(", %d min left", minutesLeft(p.left)) end
      line = line .. ")"
    elseif p.left and p.left ~= math.huge then
      line = line .. format(" (%d min left)", minutesLeft(p.left))
    end
    GameTooltip:AddLine(line, 1, 0.82, 0)
    if w.item then
      GameTooltip:AddLine(format("%d in your bags", w.bags), 0.7, 0.7, 0.7)
      GameTooltip:AddLine(w.slot and "Click: use it on your weapon" or "Click: use it", 0.5, 0.9, 0.5)
    else
      local missing = w.missing or #w.who
      if missing > 1 and not p.theirs then GameTooltip:AddLine(format("%d people are missing it", missing), 0.7, 0.7, 0.7) end
      if b.off then
        GameTooltip:AddLine("Come closer to cast it", 0.7, 0.7, 0.7)
      else
        GameTooltip:AddLine((p.theirs and "Click: cast your own on " or "Click: cast on ") .. p.name, 0.5, 0.9, 0.5)
        if w.group and not p.noGroup then GameTooltip:AddLine("Right-click: " .. w.group, 0.5, 0.9, 0.5) end
      end
      if w.ids then W.trainTip(GameTooltip, w.ids) end
    end
    GameTooltip:Show()
  end
  local function hideTip(row)
    if GameTooltip:IsOwned(row) then GameTooltip:Hide() end
  end

  -- Let the game hide the holder in a fight, or stop it doing so.
  function W.applyDriver()
    if not holder or InCombatLockdown() then return end
    if db.hideInFight and not driven then
      RegisterStateDriver(holder, "visibility", "[combat] hide; show")
      driven = true
    elseif not db.hideInFight and driven then
      UnregisterStateDriver(holder, "visibility")
      driven = false
      holder:Show()
    end
  end

  function W.applyScale()
    if not holder or InCombatLockdown() then return end
    if holder:GetScale() ~= db.scale then holder:SetScale(db.scale) end
  end

  local function stopMoving()
    if not moving then return end
    moving = false
    mover:EnableMouse(false)
    mover:Hide()
    if panel then panel.move:SetText("Move the window") end
  end

  -- Start or stop moving the window. Returns whether it is being moved.
  function W.move()
    if moving then
      stopMoving()
      return false
    end
    if not mover or InCombatLockdown() then
      say("the window can't be moved in a fight.")
      return false
    end
    moving = true
    mover:EnableMouse(true)
    mover:Show()
    if panel then panel.move:SetText("Done moving") end
    return true
  end
  -- The game tells addons a fight is starting just before it locks the
  -- frames: the last chance to end a move and bring the window up to date.
  on("PLAYER_REGEN_DISABLED", function()
    stopMoving()
    fightComing = true
    local ok, err = pcall(W.refresh)
    fightComing = false
    if not ok then error(err, 0) end
  end)

  function W.build()
    if window or InCombatLockdown() then return end
    mover = CreateFrame("Frame", "ShipshapeMover", UIParent)
    mover:SetSize(WIDTH, 16)
    mover:SetPoint(db.at[1], UIParent, db.at[1], db.at[2], db.at[3])
    mover:SetFrameStrata("HIGH")
    mover:SetMovable(true)
    mover:SetClampedToScreen(true)
    mover:RegisterForDrag("LeftButton")
    local bar = mover:CreateTexture(nil, "BACKGROUND")
    bar:SetAllPoints()
    bar:SetColorTexture(0.2, 0.6, 0.2, 0.9)
    local label = mover:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    label:SetPoint("CENTER")
    label:SetText("Shipshape: drag me")
    mover:SetScript("OnDragStart", function(self)
      if not InCombatLockdown() then self:StartMoving() end
    end)
    mover:SetScript("OnDragStop", function(self)
      self:StopMovingOrSizing()
      local point, _, _, x, y = self:GetPoint()
      db.at = { point, x, y }
    end)
    mover:EnableMouse(false)
    mover:Hide()

    holder = CreateFrame("Frame", "ShipshapeHolder", UIParent)
    holder:SetSize(WIDTH, ROW)
    holder:SetPoint("TOPLEFT", mover, "BOTTOMLEFT", 0, -2)
    holder:SetScale(db.scale)

    window = CreateFrame("Frame", "ShipshapeWindow", holder)
    window:SetPoint("TOPLEFT", holder, "TOPLEFT", 0, 0)
    window:SetSize(WIDTH, ROW + 6)
    window:Hide()

    -- The window itself has no backing: each person's card has its own.
    local function backing()
      local back = window:CreateTexture(nil, "BACKGROUND")
      back:SetColorTexture(0.04, 0.04, 0.05, 0.8)
      back:Hide()
      return back
    end
    moreBack = backing()
    for i = 1, MAX_PEOPLE do
      local back = backing()
      local stripe = window:CreateTexture(nil, "BORDER")
      stripe:SetPoint("TOPLEFT", back, "TOPLEFT", 0, 0)
      stripe:SetPoint("BOTTOMLEFT", back, "BOTTOMLEFT", 0, 0)
      stripe:SetWidth(STRIPE)
      stripe:Hide()
      cards[i] = { back = back, stripe = stripe }
      local head = window:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
      head:SetJustifyH("LEFT")
      head:SetWordWrap(false)
      head:Hide()
      heads[i] = head
    end
    more = window:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    more:Hide()
    for i = 1, MAX_ICONS do
      local b = CreateFrame("Button", "ShipshapeIcon" .. i, window, "SecureActionButtonTemplate")
      b:SetSize(STEP - 2, STEP - 2)
      -- Whether the press or the release casts is the player's own setting,
      -- so the button takes both and the game acts on one of them.
      b:RegisterForClicks("AnyUp", "AnyDown")
      -- A button that is switched off (its person is out of range) still shows its tooltip.
      if b.SetMotionScriptsWhileDisabled then b:SetMotionScriptsWhileDisabled(true) end
      b:SetHighlightTexture("Interface\\Buttons\\ButtonHilight-Square", "ADD")
      -- A black square with the picture a pixel inside it, and the picture's
      -- own rounded border cut off.
      b.edge = b:CreateTexture(nil, "BACKGROUND")
      b.edge:SetAllPoints()
      b.edge:SetColorTexture(0, 0, 0, 1)
      b.icon = b:CreateTexture(nil, "ARTWORK")
      b.icon:SetPoint("TOPLEFT", 1, -1)
      b.icon:SetPoint("BOTTOMRIGHT", -1, 1)
      b.icon:SetTexCoord(0.08, 0.92, 0.08, 0.92)
      b:SetScript("OnEnter", showTip)
      b:SetScript("OnLeave", hideTip)
      b:Hide()
      icons[i] = b
    end
    window.icons, window.heads, window.more = icons, heads, more
    window.cards, window.moreBack = cards, moreBack
    C_Timer.After(3, tick)
  end

  -- Everything that had to wait for a fight to end.
  function W.settle()
    W.build()
    W.applyDriver()
    W.applyScale()
    W.refresh()
  end

  on("PLAYER_REGEN_ENABLED", W.settle)
  on("UNIT_AURA", function(unit)
    if watched[unit] then W.soon() end
  end)
  on("UNIT_INVENTORY_CHANGED", function(unit)
    if unit == "player" then W.soon() end
  end)
  on("GET_ITEM_INFO_RECEIVED", function(id)
    local ours = ITEM_KIND[id] ~= nil
    for _, it in ipairs(cdb.items) do ours = ours or it.id == id end
    if not ours then return end
    W.soon()
    W.pagesSoon()
  end)
  for _, event in ipairs({ "GROUP_ROSTER_UPDATE", "PLAYER_ENTERING_WORLD", "ZONE_CHANGED_NEW_AREA", "SPELLS_CHANGED",
                           "UNIT_PET", "UNIT_CONNECTION", "PLAYER_DEAD", "PLAYER_ALIVE", "PLAYER_UNGHOST",
                           "BAG_UPDATE_DELAYED", "PLAYER_EQUIPMENT_CHANGED", "PLAYER_ROLES_ASSIGNED" }) do
    on(event, function() W.soon() end)
  end
end

-- A setting changed: apply it now, or say that it waits for the fight.
local function changed()
  if InCombatLockdown() then
    say("that takes effect when the fight ends.")
    return
  end
  W.settle()
end

---------------------------------------------------------------------------
-- Items you add yourself (the Other items category)
---------------------------------------------------------------------------
local function itemText(id, link) return link or ("[" .. (itemName(id) or ("item " .. id)) .. "]") end

-- Add an item to this character's list. Returns what to tell the player.
local function addItem(id, link)
  for _, it in ipairs(cdb.items) do
    if it.id == id then return format("%s is already on your list.", itemText(id, link)) end
  end
  if ITEM_KIND[id] then
    return format("Shipshape already knows %s: it is on the %s page in the settings.", itemText(id, link), ITEM_KIND[id].title)
  end
  if #cdb.items >= MAX_ITEMS then return format("the list holds %d items. Remove one first.", MAX_ITEMS) end
  if not itemName(id) then
    requestItem(id)
    return "the game doesn't know that item yet. Try again in a moment."
  end
  if not itemSpell(id) then return format("%s can't be used, so there is nothing to ask for.", itemText(id, link)) end
  local weapon = forWeapon(id)
  cdb.items[#cdb.items + 1] = { id = id, weapon = weapon }
  local msg = format("added %s to Other items.%s The Other items page in the settings says when it is asked for.",
    itemText(id, link), weapon and " It goes on your weapon." or "")
  if InCombatLockdown() then msg = msg .. " It shows up when the fight ends." end
  W.settle()
  W.refreshPanel()
  return msg
end

local function removeItem(id, link)
  for i, it in ipairs(cdb.items) do
    if it.id == id then
      tremove(cdb.items, i)
      cdb.cats.other.picks[id] = nil
      W.settle()
      W.refreshPanel()
      return format("removed %s.", itemText(id, link))
    end
  end
  return format("%s isn't on your list.", itemText(id, link))
end

---------------------------------------------------------------------------
-- Settings: the main page (Options > AddOns > Shipshape) and, under it, a
-- page for each category
---------------------------------------------------------------------------
-- A category's page has its switch, when it is asked for (alone, in a
-- party, in a raid; only inside a dungeon or raid), and a list with a tick
-- for each buff, item or group of food. The dropdowns are Shipshape's own:
-- one menu frame, filled for whichever button opened it. Blizzard's
-- dropdown templates differ between the games.
local GOLD = "|cffffd100"
local buildPanel
local pages = {}            -- category key -> its page
local shownCats = {}        -- the categories this character has, in order

do
  local WIDTH = 600
  local MENU_WIDTH, MENU_LINE, MENU_ITEMS = 180, 18, 8
  local VISIBLE, ROW_HEIGHT = 14, 22  -- list rows on a page
  local ROLE_X, ROLE_STEP = 250, 46   -- where a row's role boxes start, and how far apart they are
  local ARROW = "Interface\\Buttons\\UI-ScrollBar-ScrollDownButton-Up"
  local GREY = "|cff999999"
  local menu, catcher

  local function closeMenu()
    if not menu then return end
    menu:Hide()
    catcher:Hide()
    menu.owner = nil
  end

  -- Open the menu under a button, or close it if that button has it open.
  -- choices is a list of { value, label }; pick is called with the value.
  local function openMenu(owner, choices, current, pick)
    if menu:IsShown() and menu.owner == owner then
      closeMenu()
      return
    end
    menu.owner, menu.pick = owner, pick
    for i, item in ipairs(menu.items) do
      local choice = choices[i]
      if choice then
        item.value = choice[1]
        item:SetText(choice[1] == current and (GOLD .. choice[2] .. "|r") or choice[2])
        item:Show()
      else
        item:Hide()
      end
    end
    menu:SetSize(MENU_WIDTH, math.min(#choices, MENU_ITEMS) * MENU_LINE + 8)
    menu:ClearAllPoints()
    menu:SetPoint("TOPLEFT", owner, "BOTTOMLEFT", 0, -2)
    catcher:Show()
    menu:Show()
  end

  local function buildMenu()
    catcher = CreateFrame("Button", nil, UIParent)
    catcher:SetAllPoints(UIParent)
    catcher:SetFrameStrata("FULLSCREEN_DIALOG")
    catcher:SetFrameLevel(100)
    catcher:RegisterForClicks("AnyUp")
    catcher:SetScript("OnClick", closeMenu)
    catcher:Hide()

    menu = CreateFrame("Frame", nil, UIParent)
    menu:SetFrameStrata("FULLSCREEN_DIALOG")
    menu:SetFrameLevel(110)
    menu:SetClampedToScreen(true)
    menu:EnableMouse(true)
    menu:SetSize(MENU_WIDTH, MENU_LINE + 8)
    menu:Hide()
    local edge = menu:CreateTexture(nil, "BACKGROUND")
    edge:SetAllPoints()
    edge:SetColorTexture(0.6, 0.5, 0.2, 1)
    local back = menu:CreateTexture(nil, "BORDER")
    back:SetPoint("TOPLEFT", 1, -1)
    back:SetPoint("BOTTOMRIGHT", -1, 1)
    back:SetColorTexture(0.05, 0.05, 0.05, 1)
    menu.items = {}
    for i = 1, MENU_ITEMS do
      local item = CreateFrame("Button", nil, menu)
      item:SetSize(MENU_WIDTH - 8, MENU_LINE)
      item:SetPoint("TOPLEFT", 4, -4 - (i - 1) * MENU_LINE)
      item:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
      item:SetNormalFontObject("GameFontHighlightSmall")
      item:SetText(" ")
      local label = item:GetFontString()
      if type(label) == "table" then
        label:ClearAllPoints()
        label:SetPoint("LEFT", 6, 0)
        label:SetPoint("RIGHT", -6, 0)
        label:SetJustifyH("LEFT")
      end
      item:SetScript("OnClick", function(self)
        local pick, value = menu.pick, self.value
        closeMenu()
        if pick then pick(value) end
      end)
      item:Hide()
      menu.items[i] = item
    end
  end

  -- A button that looks like a dropdown: its text is the current choice.
  local function dropdown(parent, width)
    local b = CreateFrame("Button", nil, parent)
    b:SetSize(width, 20)
    local edge = b:CreateTexture(nil, "BACKGROUND")
    edge:SetAllPoints()
    edge:SetColorTexture(0.4, 0.4, 0.4, 1)
    local back = b:CreateTexture(nil, "BORDER")
    back:SetPoint("TOPLEFT", 1, -1)
    back:SetPoint("BOTTOMRIGHT", -1, 1)
    back:SetColorTexture(0.08, 0.08, 0.08, 1)
    local arrow = b:CreateTexture(nil, "ARTWORK")
    arrow:SetSize(16, 16)
    arrow:SetPoint("RIGHT", -1, 0)
    arrow:SetTexture(ARROW)
    b:SetNormalFontObject("GameFontHighlightSmall")
    b:SetText(" ")
    local label = b:GetFontString()
    if type(label) == "table" then
      label:ClearAllPoints()
      label:SetPoint("LEFT", 6, 0)
      label:SetPoint("RIGHT", -18, 0)
      label:SetJustifyH("LEFT")
    end
    return b
  end

  local function heading(parent, words, y)
    local h = parent:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    h:SetPoint("TOPLEFT", 16, y)
    h:SetText(words)
    return h
  end

  local function words(parent, text, x, y, font)
    local s = parent:CreateFontString(nil, "ARTWORK", font or "GameFontHighlight")
    s:SetPoint("TOPLEFT", x, y)
    s:SetText(text)
    return s
  end

  -- A tick box with its words (kept as box.label); click(checked) runs when
  -- it is clicked.
  local function tick(parent, text, x, y, click, small)
    local box = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
    box:SetPoint("TOPLEFT", x, y)
    if small then box:SetSize(22, 22) end
    box:SetScript("OnClick", function(self) click(self:GetChecked() and true or false) end)
    box.label = parent:CreateFontString(nil, "ARTWORK", small and "GameFontHighlightSmall" or "GameFontHighlight")
    box.label:SetPoint("LEFT", box, "RIGHT", 2, 0)
    box.label:SetText(text)
    return box
  end

  local function button(parent, text, width, click)
    local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
    b:SetSize(width, 22)
    b:SetText(text)
    b:SetScript("OnClick", click)
    return b
  end

  -- A class's name in its colour, as the game has them.
  local function classHeading(class)
    local name = type(LOCALIZED_CLASS_NAMES_MALE) == "table" and LOCALIZED_CLASS_NAMES_MALE[class]
    if type(name) ~= "string" then name = class:sub(1, 1) .. class:sub(2):lower() end
    local colour = type(RAID_CLASS_COLORS) == "table" and RAID_CLASS_COLORS[class]
    local code = type(colour) == "table" and colour.colorStr
    if type(code) ~= "string" then return name end
    return "|c" .. code .. name .. "|r"
  end

  -- What a page lists: each entry is { key, label, icon, checked, extra,
  -- roles }. A buff page has every class's buffs under a heading
  -- ({ heading, label }), yours first; another class's are locked: there to
  -- see, with boxes that can't be clicked.
  local function buffEntries(target)
    local list = {}
    local function add(class)
      local mine, first = class == playerClass, true
      for _, buff in ipairs(CLASS_BUFFS[class] or {}) do
        if (buff.self and "self" or "others") == target then
          if first then
            list[#list + 1] = { heading = true, label = classHeading(class) }
            first = false
          end
          local e = { key = buff.key, icon = spellIcon(buff.ids[1]), extra = false, checked = not buff.off }
          local off = mine and cdb.roles[buff.key] or {}
          if target == "others" then
            e.roles = {}
            for _, role in ipairs(ROLES) do e.roles[role] = off[role] ~= false end
          end
          if mine then
            local found = resolve(buff)
            e.icon = found and found.icon or e.icon
            e.label = found and found.name or (gameName(buff) .. " " .. GREY .. "(not learned)|r")
            e.checked, e.extra = picked(target, buff.key, buff.off), cdb.dungeon[buff.key] == true
          else
            e.locked, e.label = true, GREY .. gameName(buff) .. "|r"
          end
          list[#list + 1] = e
        end
      end
    end
    add(playerClass)
    for _, class in ipairs(CLASS_ORDER) do
      if class ~= playerClass then add(class) end
    end
    return list
  end

  -- Every item of the kind that this game has, by name.
  local function itemEntries(kind)
    local list = {}
    for _, id in ipairs(kind.ids) do
      local name = itemName(id)
      if name then
        list[#list + 1] = { key = id, label = name, icon = itemIcon(id), checked = picked(kind.key, id) }
      else
        requestItem(id)
      end
    end
    table.sort(list, function(a, b)
      local x, y = a.label:lower(), b.label:lower()
      if x ~= y then return x < y end
      return a.key < b.key
    end)
    return list
  end

  -- Food is ticked by what it gives, not one by one.
  local function foodEntries()
    local counts, list = {}, {}
    for _, group in pairs(FOOD_GROUP) do counts[group] = (counts[group] or 0) + 1 end
    for _, group in ipairs(FOOD_GROUPS) do
      if counts[group.key] then
        local n = counts[group.key]
        list[#list + 1] = { key = group.key, checked = picked("food", group.key),
                            label = format("%s (%s)", group.title, n == 1 and "1 food" or (n .. " foods")),
                            -- A search also finds the group by a food in it.
                            more = function(text)
                              for id, key in pairs(FOOD_GROUP) do
                                if key == group.key then
                                  local name = itemName(id)
                                  if not name then
                                    requestItem(id)
                                  elseif name:lower():find(text, 1, true) then
                                    return true
                                  end
                                end
                              end
                              return false
                            end }
      end
    end
    return list
  end

  local function otherEntries()
    local list = {}
    for _, it in ipairs(cdb.items) do
      if not itemName(it.id) then requestItem(it.id) end
      list[#list + 1] = { key = it.id, label = itemName(it.id) or ("Item " .. it.id), icon = itemIcon(it.id),
                          checked = picked("other", it.id), extra = it.weapon }
    end
    return list
  end

  -- Words as the player reads them: no colour codes, small letters.
  local function bare(s) return (s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")):lower() end

  -- A page's lines, or with letters in its search box only the lines that
  -- have them. A class's heading stays over what was found under it, and a
  -- class's name finds all its buffs.
  local function listed(page)
    local entries, text = page.spec.entries(), page.filter
    if text == "" then return entries end
    local out, head, whole = {}, nil, false
    for _, e in ipairs(entries) do
      if e.heading then
        head, whole = e, bare(e.label):find(text, 1, true) ~= nil
      elseif whole or bare(e.label):find(text, 1, true) or (e.more and e.more(text)) then
        if head then
          out[#out + 1] = head
          head = nil
        end
        out[#out + 1] = e
      end
    end
    return out
  end

  local function fillPage(page)
    local c = cdb.cats[page.key]
    for _, field in ipairs({ "on", "solo", "party", "raid", "instance" }) do page[field]:SetChecked(c[field]) end
    local entries, searching = listed(page), page.filter ~= ""
    local last = math.max(0, #entries - VISIBLE)
    if page.offset > last then page.offset = last end
    for i, row in ipairs(page.rows) do
      local e = entries[page.offset + i]
      row.entry = e
      if e then
        -- A heading is only its words; a locked line's boxes can't be clicked.
        local boxes, free = not e.heading, not e.locked
        row.icon:SetTexture(e.icon)
        row.icon:SetShown(boxes)
        row.name:SetText(e.label)
        row.tick:SetChecked(e.checked)
        row.tick:SetShown(boxes)
        row.tick:SetEnabled(free)
        if row.extra then
          row.extra:SetChecked(e.extra == true)
          row.extra:SetShown(boxes)
          row.extra.label:SetShown(boxes)
          row.extra:SetEnabled(free)
        end
        for role, box in pairs(row.roles or {}) do
          box:SetChecked(e.roles ~= nil and e.roles[role])
          box:SetShown(boxes)
          box:SetEnabled(free)
        end
        row.frame:Show()
      else
        row.frame:Hide()
      end
    end
    if #entries == 0 then
      page.range:SetText(searching and format('Nothing found for "%s".', (page.typed:gsub("|", "||"))) or page.spec.empty or "")
    else
      page.range:SetText(format(searching and "%d to %d of %d found" or "%d to %d of %d",
        page.offset + 1, math.min(page.offset + VISIBLE, #entries), #entries))
    end
    -- With a search, the two buttons are for what it found.
    if not page.spec.add then
      page.all:SetText(searching and "Tick found" or "Tick all")
      page.none:SetText(searching and "Untick found" or "Untick all")
    end
    page.up:SetEnabled(page.offset > 0)
    page.down:SetEnabled(page.offset < last)
  end

  function W.refreshPanel()
    if not panel then return end
    panel.minutes:SetText(minutesLabel(db.minutes))
    panel.size:SetText(sizeLabel(db.scale))
    panel.fight:SetChecked(db.hideInFight)
    panel.pets:SetChecked(db.pets)
    panel.theirs:SetChecked(db.theirs)
    panel.trainTip:SetChecked(db.trainTip)
    panel.trainSay:SetChecked(db.trainSay)
    panel.talentTip:SetChecked(db.talentTip)
    panel.move:SetText(moving and "Done moving" or "Move the window")
    panel.minimap:SetChecked(not db.minimap.hide)
    panel.debug:SetChecked(debugging)
    for _, cat in ipairs(shownCats) do
      local page = pages[cat.key]
      if page:IsVisible() then fillPage(page) end
    end
  end

  -- Item names arrive from the game one by one: the pages are redrawn once.
  local asked = false
  function W.pagesSoon()
    if asked then return end
    asked = true
    C_Timer.After(0.2, function()
      asked = false
      W.refreshPanel()
    end)
  end
  on("SPELLS_CHANGED", function() W.pagesSoon() end)  -- a buff was learned

  -- The item on the mouse goes on the list.
  local function takeCursor()
    local kind, id, link = GetCursorInfo()
    if kind ~= "item" or type(id) ~= "number" then
      say("pick up an item from your bags first, then click here with it.")
      return
    end
    ClearCursor()
    say("%s", addItem(id, link))
  end

  local function buildPage(cat, spec)
    local page = CreateFrame("Frame")
    page.name = cat.title
    page.key, page.spec, page.offset = cat.key, spec, 0
    page.filter, page.typed = "", ""  -- the search: in small letters, and as it was typed
    local title = page:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOPLEFT", 16, -16)
    title:SetText("Shipshape: " .. cat.title)

    local function flag(field, text, x, y)
      page[field] = tick(page, text, x, y, function(v)
        cdb.cats[cat.key][field] = v
        changed()
      end)
    end
    flag("on", "Ask for these", 14, -44)
    words(page, "When you are", 20, -80)
    flag("solo", "alone", 120, -74)
    flag("party", "in a party", 220, -74)
    flag("raid", "in a raid", 350, -74)
    flag("instance", "Only inside a dungeon or raid", 14, -102)

    local function tickAll(v)
      for _, e in ipairs(listed(page)) do
        if not (e.heading or e.locked) then spec.pick(e, v) end
      end
      fillPage(page)
      changed()
    end
    if spec.add then
      page.drop = button(page, "Add the item on your mouse", 200, spec.add)
      page.drop:SetPoint("TOPLEFT", 16, -138)
      page.drop:SetScript("OnReceiveDrag", spec.add)
    else
      page.all = button(page, "Tick all", 100, function() tickAll(true) end)
      page.all:SetPoint("TOPLEFT", 16, -138)
      page.none = button(page, "Untick all", 100, function() tickAll(false) end)
      page.none:SetPoint("TOPLEFT", 122, -138)
      -- The game's own search box. Its script for typing shows its grey hint
      -- and its clear button, so ours is hooked on, not set in its place.
      page.search = CreateFrame("EditBox", nil, page, "SearchBoxTemplate")
      page.search:SetSize(180, 20)
      page.search:SetPoint("TOPLEFT", WIDTH - 200, -48)
      page.search:SetAutoFocus(false)
      page.search:SetMaxLetters(40)
      page.search:HookScript("OnTextChanged", function(self)
        local typed = strtrim(self:GetText() or "")
        if typed:lower() == page.filter then return end
        page.typed, page.filter, page.offset = typed, typed:lower(), 0
        if page:IsVisible() then fillPage(page) end
      end)
    end
    if spec.note then
      local note = words(page, spec.note, 230, -136, "GameFontDisableSmall")
      note:SetWidth(WIDTH - 240)
      note:SetJustifyH("LEFT")
    end

    -- A page with role boxes has their names over the list, which starts lower.
    local top = spec.role and -186 or -170
    if spec.role then
      for i, role in ipairs(ROLES) do
        local head = words(page, ROLE_LABEL[role], 14 + ROLE_X + (i - 1) * ROLE_STEP + 11, -170, "GameFontNormalSmall")
        head:ClearAllPoints()
        head:SetPoint("TOP", page, "TOPLEFT", 14 + ROLE_X + (i - 1) * ROLE_STEP + 11, -170)
      end
    end
    page.rows = {}
    for i = 1, VISIBLE do
      local frame = CreateFrame("Frame", nil, page)
      frame:SetSize(WIDTH - 20, ROW_HEIGHT)
      frame:SetPoint("TOPLEFT", 14, top - (i - 1) * ROW_HEIGHT)
      local row = { frame = frame }
      row.tick = tick(frame, "", 0, 0, function(v)
        if row.entry then spec.pick(row.entry, v) end
        changed()
      end, true)
      if spec.role then
        row.roles = {}
        for n, role in ipairs(ROLES) do
          row.roles[role] = tick(frame, "", ROLE_X + (n - 1) * ROLE_STEP, 0, function(v)
            if row.entry then spec.role(row.entry, role, v) end
            changed()
          end, true)
        end
      end
      row.icon = frame:CreateTexture(nil, "ARTWORK")
      row.icon:SetSize(18, 18)
      row.icon:SetPoint("LEFT", 28, 0)
      row.name = frame:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
      row.name:SetPoint("LEFT", row.icon, "RIGHT", 6, 0)
      row.name:SetWidth(spec.role and 190 or 250)
      row.name:SetJustifyH("LEFT")
      row.name:SetWordWrap(false)
      if spec.extraLabel then
        row.extra = tick(frame, spec.extraLabel, spec.role and 392 or 312, 0, function(v)
          if row.entry then spec.extra(row.entry, v) end
          changed()
        end, true)
      end
      if spec.remove then
        row.remove = button(frame, "Remove", 70, function()
          if row.entry then spec.remove(row.entry) end
        end)
        row.remove:SetPoint("RIGHT", frame, "RIGHT", -4, 0)
      end
      frame:Hide()
      page.rows[i] = row
    end

    -- The list is longer than the page: the mouse wheel and two buttons move it.
    function page.scroll(by)
      page.offset = math.max(0, page.offset + by)
      fillPage(page)
    end
    page.up = button(page, "Up", 60, function() page.scroll(-VISIBLE) end)
    page.up:SetPoint("TOPLEFT", 16, top - 4 - VISIBLE * ROW_HEIGHT)
    page.down = button(page, "Down", 60, function() page.scroll(VISIBLE) end)
    page.down:SetPoint("TOPLEFT", 82, top - 4 - VISIBLE * ROW_HEIGHT)
    page.range = words(page, "", 154, top - 9 - VISIBLE * ROW_HEIGHT, "GameFontDisableSmall")
    page:EnableMouseWheel(true)
    page:SetScript("OnMouseWheel", function(_, delta) page.scroll(-3 * delta) end)
    -- The settings window shows a page when it is picked and hides it after.
    page:Hide()
    page:SetScript("OnShow", function() fillPage(page) end)
    -- A search is for one look at the page: the next time it shows everything.
    page:SetScript("OnHide", function()
      page.typed, page.filter, page.offset = "", "", 0
      if not spec.add then page.search:SetText("") end
    end)
    pages[cat.key] = page
    return page
  end

  local function buffSpec(target)
    local spec = {
      entries = function() return buffEntries(target) end,
      pick = function(e, v) cdb.cats[target].picks[e.key] = v end,
      extraLabel = "only inside a dungeon or raid",
      extra = function(e, v) cdb.dungeon[e.key] = v or nil end,
      note = "Of buffs that replace each other (armors, aspects, auras) you are asked for the first that is ticked, "
        .. "and any ticked one will do. Other classes' buffs are listed to see.",
    }
    if target == "others" then
      -- Unticked roles are remembered; a buff with every role ticked isn't.
      spec.role = function(e, role, v)
        local off = cdb.roles[e.key] or {}
        if v then off[role] = nil else off[role] = false end
        cdb.roles[e.key] = next(off) ~= nil and off or nil
      end
      spec.note = "Tick the roles each buff is for. Of blessings, each person gets the first that is ticked for them. "
        .. "Other classes' buffs are listed to see."
    end
    return spec
  end

  local function itemSpec(kind)
    if kind.key == "food" then
      return {
        entries = foodEntries,
        pick = function(e, v) cdb.cats.food.picks[e.key] = v end,
        note = "An icon shows for food in your bags from a ticked group, while you have no food buff.",
      }
    end
    return {
      entries = function() return itemEntries(kind) end,
      pick = function(e, v) cdb.cats[kind.key].picks[e.key] = v end,
      note = "An icon shows for a ticked item that is in your bags, while what it gives isn't on you.",
    }
  end

  local OTHER_SPEC = {
    entries = otherEntries,
    pick = function(e, v) cdb.cats.other.picks[e.key] = v end,
    extraLabel = "on my weapon",
    extra = function(e, v)
      for _, it in ipairs(cdb.items) do
        if it.id == e.key then it.weapon = v end
      end
    end,
    remove = function(e) say("%s", removeItem(e.key)) end,
    add = takeCursor,
    empty = "Nothing added yet.",
    note = "For anything that isn't on Shipshape's own lists. /shipshape add with a shift-clicked item does the same.",
  }

  function buildPanel()
    panel = CreateFrame("Frame")
    panel.name = "Shipshape"
    local title = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOPLEFT", 16, -16)
    title:SetText("Shipshape")
    local intro = words(panel, "What is asked for, and when, is set on the pages under Shipshape in the list on the left: "
      .. "one for each kind of buff and item.", 16, -44, "GameFontHighlight")
    intro:SetWidth(WIDTH - 30)
    intro:SetJustifyH("LEFT")

    heading(panel, "The window", -92)
    words(panel, "Ask again under", 20, -118)
    panel.minutes = dropdown(panel, 160)
    panel.minutes:SetPoint("TOPLEFT", 150, -114)
    panel.minutes:SetScript("OnClick", function(self)
      local choices = {}
      for _, m in ipairs(MINUTES) do choices[#choices + 1] = { m, minutesLabel(m) } end
      openMenu(self, choices, db.minutes, function(m)
        db.minutes = m
        W.refreshPanel()
        changed()
      end)
    end)
    words(panel, "Size", 20, -144)
    panel.size = dropdown(panel, 160)
    panel.size:SetPoint("TOPLEFT", 150, -140)
    panel.size:SetScript("OnClick", function(self)
      local choices = {}
      for _, s in ipairs(SIZES) do choices[#choices + 1] = { s, sizeLabel(s) } end
      openMenu(self, choices, db.scale, function(s)
        db.scale = s
        W.refreshPanel()
        changed()
      end)
    end)
    panel.fight = tick(panel, "Hide it in a fight", 14, -172, function(v)
      db.hideInFight = v
      changed()
    end)
    panel.pets = tick(panel, "Count pets", 14, -198, function(v)
      db.pets = v
      changed()
    end)
    panel.theirs = tick(panel, "Show buffs from other players, greyed out (a click casts your own)", 14, -224, function(v)
      db.theirs = v
      changed()
    end)
    panel.move = button(panel, "Move the window", 160, function() W.move() end)
    panel.move:SetPoint("TOPLEFT", 18, -258)

    heading(panel, "Your trainer", -302)
    panel.trainTip = tick(panel, "Spell tooltips list every rank, with its level and whether you have it", 14, -318, function(v)
      db.trainTip = v
    end)
    panel.trainSay = tick(panel, "At a level-up, say in chat what the trainer has now", 14, -344, function(v)
      db.trainSay = v
    end)

    panel.talentTip = tick(panel, "Spell and talent tooltips say what your talents change", 14, -370, function(v)
      db.talentTip = v
    end)

    heading(panel, "The minimap button", -414)
    panel.minimap = tick(panel, "Show the minimap button", 14, -430, function(v) W.showMinimap(v) end)
    local hint = words(panel, "Left-click it for a list that switches each kind on and off. /shipshape minimap hides and shows it too.",
      44, -458, "GameFontDisableSmall")
    hint:SetWidth(WIDTH - 60)
    hint:SetJustifyH("LEFT")

    panel.debug = tick(panel, "Debug messages", 14, -490, function(v) switchDebug(v) end)

    buildMenu()
    panel.menu, panel.catcher = menu, catcher
    panel:SetScript("OnShow", W.refreshPanel)
    panel:SetScript("OnHide", closeMenu)

    -- A class with no buffs of one kind (a rogue has none at all) has no page for it.
    for _, cat in ipairs(CATS) do
      local spec
      if cat.key == "others" or cat.key == "self" then
        if #buffsOf[cat.key] > 0 then spec = buffSpec(cat.key) end
      elseif cat.key == "other" then
        spec = OTHER_SPEC
      else
        spec = itemSpec(cat)
      end
      if spec then
        buildPage(cat, spec)
        shownCats[#shownCats + 1] = cat
      end
    end
    panel.pages = pages

    if Settings and Settings.RegisterCanvasLayoutCategory then
      category = Settings.RegisterCanvasLayoutCategory(panel, "Shipshape")
      if Settings.RegisterCanvasLayoutSubcategory then
        for _, cat in ipairs(shownCats) do
          Settings.RegisterCanvasLayoutSubcategory(category, pages[cat.key], cat.title)
        end
      end
      Settings.RegisterAddOnCategory(category)
    end
    W.refreshPanel()
  end
end

---------------------------------------------------------------------------
-- Commands
---------------------------------------------------------------------------
local HELP = {
  "/shipshape  -  open the settings",
  "/shipshape add [item]  -  ask for an item that isn't on Shipshape's own lists; with no item, list the ones you added",
  "/shipshape remove [item]  -  take an item you added off the list",
  "/shipshape move  -  move the window, and again when you're done",
  "/shipshape minimap  -  hide the minimap button, or show it again",
  "/shipshape debug  -  print what Shipshape sees and why it holds back",
}

-- Open the settings window at our page. The game blocks addons from opening
-- it during combat (and blames the addon), so in a fight it waits and opens
-- when the fight ends.
local settingsWaiting = false

local function openSettings()
  if not category then
    say("the settings window isn't available here.")
  elseif InCombatLockdown() then
    settingsWaiting = true
    say("the settings can't be opened in a fight. They'll open when it ends.")
  else
    settingsWaiting = false
    pcall(Settings.OpenToCategory, category:GetID())
  end
end
on("PLAYER_REGEN_ENABLED", function()
  if settingsWaiting then openSettings() end
end)

---------------------------------------------------------------------------
-- The minimap button
---------------------------------------------------------------------------
-- Left-click opens one flat list of the categories, each with a tick: a
-- click on a line switches that category on or off, and the list stays
-- open. Right-click opens the settings. The button sits on the minimap's
-- edge at ShipshapeDB.minimap.angle (degrees, 0 = right, 90 = top) and can
-- be dragged around it.
do
  local ICON = "Interface\\Icons\\Spell_Holy_WordFortitude"
  local LINE, LIST_WIDTH, TOP = 20, 220, 24
  local button, quickList, catcher

  local function refreshList()
    for i, row in ipairs(quickList.rows) do
      row.check:SetShown(cdb.cats[shownCats[i].key].on)
    end
  end

  local function closeList()
    if quickList then quickList:Hide() end
  end

  local function toggleList()
    if quickList:IsShown() then
      closeList()
      return
    end
    refreshList()
    quickList:ClearAllPoints()
    quickList:SetPoint("TOPRIGHT", button, "BOTTOMLEFT", 6, 6)
    catcher:Show()
    quickList:Show()
  end

  local function buildList()
    -- Covers the screen while the list is open, so a click anywhere else closes it.
    catcher = CreateFrame("Button", nil, UIParent)
    catcher:SetAllPoints(UIParent)
    catcher:SetFrameStrata("FULLSCREEN_DIALOG")
    catcher:SetFrameLevel(100)
    catcher:RegisterForClicks("AnyUp")
    catcher:SetScript("OnClick", closeList)
    catcher:Hide()

    quickList = CreateFrame("Frame", "ShipshapeQuickList", UIParent)
    quickList:SetFrameStrata("FULLSCREEN_DIALOG")
    quickList:SetFrameLevel(110)
    quickList:SetClampedToScreen(true)
    quickList:EnableMouse(true)
    quickList:SetSize(LIST_WIDTH, TOP + #shownCats * LINE + 6)
    quickList.catcher = catcher
    quickList:SetScript("OnHide", function() catcher:Hide() end)
    quickList:Hide()
    tinsert(UISpecialFrames, "ShipshapeQuickList")  -- Escape closes it

    local edge = quickList:CreateTexture(nil, "BACKGROUND")
    edge:SetAllPoints()
    edge:SetColorTexture(0.6, 0.5, 0.2, 1)
    local back = quickList:CreateTexture(nil, "BORDER")
    back:SetPoint("TOPLEFT", 1, -1)
    back:SetPoint("BOTTOMRIGHT", -1, 1)
    back:SetColorTexture(0.05, 0.05, 0.05, 1)
    local title = quickList:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    title:SetPoint("TOPLEFT", 8, -6)
    title:SetText("Shipshape: ask for")

    quickList.rows = {}
    for i, cat in ipairs(shownCats) do
      local row = CreateFrame("Button", nil, quickList)
      row:SetSize(LIST_WIDTH - 8, LINE)
      row:SetPoint("TOPLEFT", 4, -TOP - (i - 1) * LINE)
      row:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
      local box = row:CreateTexture(nil, "ARTWORK")
      box:SetTexture("Interface\\Buttons\\UI-CheckBox-Up")
      box:SetSize(LINE, LINE)
      box:SetPoint("LEFT", 0, 0)
      row.check = row:CreateTexture(nil, "OVERLAY")
      row.check:SetTexture("Interface\\Buttons\\UI-CheckBox-Check")
      row.check:SetSize(LINE, LINE)
      row.check:SetPoint("LEFT", 0, 0)
      row.label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      row.label:SetPoint("LEFT", box, "RIGHT", 4, 0)
      row.label:SetJustifyH("LEFT")
      row.label:SetText(cat.title)
      row:SetScript("OnClick", function()
        local c = cdb.cats[cat.key]
        c.on = not c.on
        refreshList()
        W.refreshPanel()
        changed()
      end)
      quickList.rows[i] = row
    end
  end

  local function place()
    local angle = math.rad(db.minimap.angle)
    local radius = (Minimap:GetWidth() or 140) / 2 + 5
    button:ClearAllPoints()
    button:SetPoint("CENTER", Minimap, "CENTER", math.cos(angle) * radius, math.sin(angle) * radius)
  end

  -- While dragging: keep the button on the edge, towards the mouse.
  local function followCursor()
    local cx, cy = Minimap:GetCenter()
    local x, y = GetCursorPosition()
    local scale = Minimap:GetEffectiveScale() or 1
    if not (cx and cy and x and y) or scale == 0 then return end
    db.minimap.angle = math.deg(math.atan2(y / scale - cy, x / scale - cx))
    place()
  end

  local function showTip(self)
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:SetText("Shipshape")
    for _, cat in ipairs(shownCats) do
      if cdb.cats[cat.key].on then
        GameTooltip:AddLine(cat.title .. ": on", 1, 1, 1)
      else
        GameTooltip:AddLine(cat.title .. ": off", 0.6, 0.6, 0.6)
      end
    end
    GameTooltip:AddLine("Left-click: switch these on or off", 0.5, 0.8, 1)
    GameTooltip:AddLine("Right-click: settings", 0.5, 0.8, 1)
    GameTooltip:AddLine("Drag: move around the minimap", 0.5, 0.8, 1)
    GameTooltip:Show()
  end

  function W.buildMinimap()
    if type(Minimap) ~= "table" then return end
    buildList()
    local b = CreateFrame("Button", "ShipshapeMinimapButton", Minimap)
    b:SetSize(31, 31)
    b:SetFrameStrata("MEDIUM")
    b:SetFrameLevel(8)
    b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    b:RegisterForDrag("LeftButton")
    b:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")

    local back = b:CreateTexture(nil, "BACKGROUND")
    back:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
    back:SetSize(20, 20)
    back:SetPoint("TOPLEFT", 7, -5)
    local icon = b:CreateTexture(nil, "ARTWORK")
    icon:SetTexture(ICON)
    icon:SetTexCoord(0.05, 0.95, 0.05, 0.95)
    icon:SetSize(17, 17)
    icon:SetPoint("TOPLEFT", 7, -6)
    local border = b:CreateTexture(nil, "OVERLAY")
    border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
    border:SetSize(53, 53)
    border:SetPoint("TOPLEFT")

    b:SetScript("OnClick", function(_, which)
      if which == "RightButton" then
        closeList()
        openSettings()
      else
        toggleList()
      end
    end)
    b:SetScript("OnDragStart", function(self)
      closeList()
      self:SetScript("OnUpdate", followCursor)
    end)
    b:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
    b:SetScript("OnEnter", showTip)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)

    button = b
    place()
    W.showMinimap()
  end

  -- Show or hide the button: on, off, or as saved when nothing is said.
  -- Returns whether there is a button at all.
  function W.showMinimap(show)
    if show ~= nil then db.minimap.hide = not show end
    if button then
      button:SetShown(not db.minimap.hide)
      if db.minimap.hide then closeList() end
    end
    W.refreshPanel()
    return button ~= nil
  end
end

-- The item in what was typed: its number, and its link if one was given.
local function typedItem(rest)
  local link = rest:match("|c.-|Hitem:.-|h.-|h|r") or rest:match("|Hitem:.-|h.-|h")
  local id = tonumber(rest:match("item:(%d+)")) or tonumber(rest)
  return id, link
end

local function listItems()
  if #cdb.items == 0 then
    say("nothing added yet. Shipshape has its own lists of oils, elixirs, potions, scrolls and food; "
      .. "for anything else, type /shipshape add and shift-click the item into the chat line.")
    return
  end
  for _, it in ipairs(cdb.items) do
    say("%s%s", itemText(it.id), it.weapon and ", on your weapon" or "")
  end
  say("To add another, type /shipshape add and shift-click an item into the chat line.")
end

-- Debug is saved for the account: it stays on over a /reload, until it is
-- switched off again.
function switchDebug(on)
  debugging = on and true or false
  db.debug = debugging
  if panel then panel.debug:SetChecked(debugging) end
  say("debug %s.", debugging and "on" or "off")
  if not debugging then return end
  local found = {}
  for _, buff in ipairs(classBuffs) do
    local r = resolve(buff)
    if r then
      found[#found + 1] = r.name .. (r.group and (" (group: " .. r.group .. ")") or "")
    else
      found[#found + 1] = gameName(buff) .. ": not learned"
    end
  end
  say("%s. Buffs: %s.", className ~= "" and className or "Class unknown", #found > 0 and table.concat(found, "; ") or "none for this class")
  local inside, kind = IsInInstance()
  local dungeon = inDungeon()
  say("You are %s, %s a dungeon or raid. The game says: in an instance %s (%s), in a fight %s. In a fight the window is %s.",
    IsInRaid() and "in a raid" or (IsInGroup() and "in a party" or "alone"), dungeon and "inside" or "not inside",
    inside and "yes" or "no", tostring(kind), InCombatLockdown() and "yes" or "no", db.hideInFight and "hidden" or "kept")
  local open, closed = {}, {}
  for _, cat in ipairs(shownCats) do
    if catOpen(cat.key, dungeon) then
      open[#open + 1] = cat.title
    else
      closed[#closed + 1] = cat.title .. (cdb.cats[cat.key].on and "" or " (switched off)")
    end
  end
  say("Asked for now: %s. Not now: %s.", #open > 0 and table.concat(open, ", ") or "nothing",
    #closed > 0 and table.concat(closed, ", ") or "nothing")
  local roles = W.rolesInWords()
  if roles then say("Roles: %s.", roles) end
  local have = carried()
  if not have then
    say("This game gives no way to look in your bags: only items you added yourself are found.")
  else
    local known = {}
    for id in pairs(have) do
      local kind = ITEM_KIND[id]
      if kind then known[#known + 1] = format("%s (%s)", itemName(id) or ("item " .. id), kind.title) end
    end
    table.sort(known)
    say("In your bags, from Shipshape's lists: %s.", #known > 0 and table.concat(known, ", ") or "nothing")
  end
  say("%s", W.trainState())
  say("%s", W.talentState())
  W.refresh()
  say("Now: %s.", shownAs ~= "" and shownAs or "not looked yet")
end

SLASH_SHIPSHAPE1 = "/shipshape"
SlashCmdList.SHIPSHAPE = function(msg)
  if not (db and panel) then
    say("didn't finish loading. Try /reload, and check for errors.")
    return
  end
  msg = strtrim(msg or "")
  local word, rest = msg:match("^(%S*)%s*(.-)$")
  word = word:lower()
  if word == "" then
    openSettings()
  elseif word == "add" or word == "remove" then
    local id, link = typedItem(rest)
    if not id then
      if word == "add" then listItems() else say("type /shipshape remove and shift-click the item into the chat line.") end
    elseif word == "add" then
      say("%s", addItem(id, link))
    else
      say("%s", removeItem(id, link))
    end
  elseif word == "move" then
    if W.move() then say("Drag the green bar where you want the window, then type /shipshape move again.") end
  elseif word == "minimap" then
    local show = db.minimap.hide
    if not W.showMinimap(show) then
      say("there is no minimap here to put a button on.")
    elseif show then
      say("the minimap button is showing.")
    else
      say("the minimap button is hidden. /shipshape minimap brings it back.")
    end
  elseif word == "debug" then
    switchDebug(not debugging)
  elseif word == "help" then
    for _, line in ipairs(HELP) do say("%s", line) end
  else
    say("no command called %s. Type /shipshape help for commands.", word)
  end
end

---------------------------------------------------------------------------
-- Startup
---------------------------------------------------------------------------
local events = CreateFrame("Frame")
pcall(events.RegisterEvent, events, "ADDON_LOADED")
pcall(events.RegisterEvent, events, "PLAYER_LOGIN")
for e in pairs(HANDLERS) do pcall(events.RegisterEvent, events, e) end

events:SetScript("OnEvent", function(_, event, ...)
  if event == "ADDON_LOADED" then
    if ... == ADDON then loadSettings() end
  elseif event == "PLAYER_LOGIN" then
    if not db then return end
    local name, class = UnitClass("player")
    className = type(name) == "string" and name or ""
    playerClass = type(class) == "string" and class or ""
    classBuffs = CLASS_BUFFS[class] or {}
    for _, buff in ipairs(classBuffs) do
      tinsert(buffsOf[buff.self and "self" or "others"], buff)
    end
    -- Version 0.1.0 kept the buffs you had unticked in one list.
    if type(cdb.off) == "table" then
      for _, buff in ipairs(classBuffs) do
        if cdb.off[buff.key] then cdb.cats[buff.self and "self" or "others"].picks[buff.key] = false end
      end
    end
    cdb.off = nil
    buildPanel()
    local built, err = pcall(W.buildMinimap)  -- an extra: Shipshape works without it
    if not built then dbg("no minimap button: %s", tostring(err)) end
    -- After a /reload in a fight the window is made when the fight ends.
    W.settle()
    if debugging then say("debug is on. /shipshape debug or the settings page switches it off.") end
  elseif db and panel then
    -- Some values are hidden on Forever and error when tested, so each
    -- handler runs under pcall: a hidden value is skipped.
    for _, fn in ipairs(HANDLERS[event]) do
      local ok, err = pcall(fn, ...)
      if not ok then dbg("%s: %s", event, tostring(err)) end
    end
  end
end)

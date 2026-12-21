"""Mock-game tests for Shipshape. Usage: python run_tests.py <path to Shipshape.lua>"""
import pathlib
import sys
from lupa import lua51

ADDON = open(sys.argv[1], encoding="utf-8").read()
SPELLS_FILE = pathlib.Path(sys.argv[1]).parent / "ShipshapeSpells.lua"
SPELLS_LUA = SPELLS_FILE.read_text(encoding="utf-8")
TALENTS_FILE = pathlib.Path(sys.argv[1]).parent / "ShipshapeTalents.lua"
TALENTS_LUA = TALENTS_FILE.read_text(encoding="utf-8")
BUFFS_LUA = (pathlib.Path(sys.argv[1]).parent / "ShipshapeBuffs.lua").read_text(encoding="utf-8")
GUARD = (pathlib.Path(__file__).parent.parent / "guard_globals.lua").read_text(encoding="utf-8")

MOCK = r'''
out, events = {}, {}
function print(...) local t = {} for i = 1, select("#", ...) do t[#t+1] = tostring(select(i, ...)) end out[#out+1] = table.concat(t, " ") end
format, tinsert, tremove = string.format, table.insert, table.remove
function strtrim(s) return (s:gsub("^%s+", ""):gsub("%s+$", "")) end
SlashCmdList = {}
UISpecialFrames = {}
StaticPopupDialogs = {}
now = 100
function GetTime() return now end

timers = {}
C_Timer = { After = function(d, fn) table.insert(timers, { at = now + d, fn = fn }) end }
function advance(seconds)
  local stop = now + seconds
  while true do
    local nextIdx
    for i, t in ipairs(timers) do
      if t.at <= stop and (not nextIdx or t.at < timers[nextIdx].at) then nextIdx = i end
    end
    if not nextIdx then break end
    local t = table.remove(timers, nextIdx)
    if t.at > now then now = t.at end
    t.fn()
  end
  now = stop
end

-- The addon calls the game under pcall, which would swallow an error raised
-- here. So when it does something the game punishes, that is remembered and
-- the scenario fails at its end.
violations = {}
function must(cond, msg) if not cond then table.insert(violations, msg); error(msg, 2) end end

-- Which game: 11509 is Classic Era, 16001 is Forever.
tocVersion = 11509
function GetBuildInfo() return "1.15.9", "60000", "Nov 1 2026", tocVersion end

-- Hidden values (Forever, in a fight).
SECRET = setmetatable({}, { __index = function() error("read a secret value") end })
function issecretvalue(v) return rawequal(v, SECRET) end

-- Spells the game has. dur is how long the buff lasts, in seconds; group
-- marks the version that buffs a whole party.
SPELLS = {}
local function spell(name, dur, ids, group)
  for _, id in ipairs(ids) do SPELLS[id] = { name = name, dur = dur, group = group } end
end
spell("Power Word: Fortitude", 1800, { 1243, 1244, 1245, 2791, 10937, 10938 })
spell("Prayer of Fortitude", 3600, { 21562, 21564 }, true)
spell("Divine Spirit", 1800, { 14752, 14818, 14819, 27841 })
spell("Prayer of Spirit", 3600, { 27681 }, true)
spell("Shadow Protection", 600, { 976, 10957, 10958 })
spell("Prayer of Shadow Protection", 1200, { 27683 }, true)
spell("Fear Ward", 600, { 6346 })
spell("Inner Fire", 600, { 588, 7128, 602, 1006, 10951, 10952 })
spell("Touch of Weakness", 120, { 2652, 19261, 19262, 19264, 19265, 19266 })
spell("Arcane Intellect", 1800, { 1459, 10157 })
spell("Arcane Brilliance", 3600, { 23028 }, true)
spell("Dampen Magic", 600, { 604 })
spell("Mage Armor", 1800, { 6117 }); spell("Ice Armor", 1800, { 7302 }); spell("Frost Armor", 1800, { 168 })
spell("Blessing of Might", 300, { 19740 }); spell("Blessing of Wisdom", 300, { 19742 }); spell("Blessing of Kings", 300, { 20217 })
spell("Devotion Aura", 0, { 465 }); spell("Retribution Aura", 0, { 7294 })
spell("Trueshot Aura", 1800, { 19506 })
spell("Aspect of the Hawk", 0, { 13165 }); spell("Aspect of the Monkey", 0, { 13163 }); spell("Aspect of the Cheetah", 0, { 5118 })
spell("Lightning Shield", 600, { 324 })
spell("Windfury Weapon", 0, { 8232 }); spell("Rockbiter Weapon", 0, { 8017 })
SPELLS[8232].enchants, SPELLS[8017].enchants = true, true  -- these go on your weapon, not on you
spell("Battle Shout", 120, { 6673 })
-- What food leaves: Well Fed (many spells share the name) or a buff of its own.
spell("Well Fed", 900, { 19705, 24799, 1248421 })
spell("Increased Agility", 600, { 18192 })
spell("Food", 0, { 433 })
spell("Fire Protection", 3600, { 17543 })
spell("Strength", 1800, { 12179 })
spell("Intellect", 1800, { 8098 })
spell("Greater Agility", 3600, { 11334 })
spell("Mark of the Wild", 1800, { 9885 })
spell("Enlarge", 3600, { 8212 })
spell("Nutritious Food", 0, { 1248392 })
-- Spells that are here for what the trainer sells, not for their buffs.
spell("Renew", 15, { 139, 6074, 6075, 6076, 6077, 6078, 10927, 10928, 10929, 25315 })
spell("Power Word: Shield", 30, { 17, 592 })
spell("Shadow Word: Pain", 18, { 589, 594 })
spell("Fade", 10, { 586, 9578 })
spell("Mind Blast", 0, { 8092 })
spell("Resurrection", 0, { 2006 })
spell("Lesser Heal", 0, { 2050, 2052, 2053 })
spell("Smite", 0, { 585, 591 })
spell("Mind Flay", 3, { 15407, 17311, 17312 })
spell("Levitate", 120, { 1706 })
known = {}
function learn(...) for _, id in ipairs({ ... }) do assert(SPELLS[id], "no spell " .. id); known[id] = true end end
function forget(...) for _, id in ipairs({ ... }) do known[id] = nil end end
local function knownByName(name)
  for id in pairs(known) do if SPELLS[id] and SPELLS[id].name == name then return id end end
end
local function byName(name)
  for id, s in pairs(SPELLS) do if s.name == name then return s end end
end
C_Spell = {
  GetSpellInfo = function(x)
    local id = type(x) == "number" and x or knownByName(x)
    local s = id and SPELLS[id]
    if s then return { name = s.name, iconID = "icon:" .. s.name, spellID = id } end
  end,
  GetSpellName = function(x) local s = SPELLS[x]; return s and s.name end,
  GetSpellLevelLearned = function(x)
    if secretLevels then return SECRET end
    local id = type(x) == "number" and x or knownByName(x)
    return id and LEARNED_AT[id] or 0
  end,
  IsSpellInRange = function(name, unit)
    rangeChecks = rangeChecks + 1
    local u = units[unit]
    if not u or not knownByName(name) then return nil end
    return not u.far
  end,
}
rangeChecks = 0
secretLevels = false
LEARNED_AT = { [1243] = 1, [1244] = 12, [1245] = 24, [2791] = 36, [10937] = 48, [10938] = 60,
               [21562] = 48, [21564] = 60, [27681] = 60, [27683] = 56, [23028] = 56 }
C_SpellBook = { IsSpellKnown = function(id) return known[id] == true end }

-- You and your group. units[token] = { name, class, auras, dead, offline,
-- far (out of casting range) }.
units, grouped, raid, fighting = {}, false, false, false
inInstance, instanceType = false, "none"
function me(class) units = { player = { name = "Zaph", class = class or "PRIEST", auras = {} } }; grouped, raid = false, false end
function join(unit, name, class, o)
  local u = o or {}
  u.name, u.class, u.auras = name, class or "WARRIOR", {}
  units[unit] = u
  grouped = true
  fire("GROUP_ROSTER_UPDATE")
end
-- A raid: you are one of its members, as raid1.
function raidUp() raid, grouped = true, true; units.raid1 = units.player; fire("GROUP_ROSTER_UPDATE") end
function leave(unit) units[unit] = nil; fire("GROUP_ROSTER_UPDATE") end
function enter(kind) inInstance, instanceType = kind ~= "none", kind; fire("PLAYER_ENTERING_WORLD", false, false); fire("ZONE_CHANGED_NEW_AREA") end
function UnitExists(u) return units[u] ~= nil end
function UnitName(u) local x = units[u]; if x then return x.name end end
function UnitClass(u) local x = units[u]; if x then return x.class:sub(1, 1) .. x.class:sub(2):lower(), x.class end end
function UnitIsUnit(a, b) return units[a] ~= nil and units[a] == units[b] end
function UnitIsDeadOrGhost(u) local x = units[u]; return x ~= nil and x.dead == true end
function UnitIsConnected(u) local x = units[u]; return x ~= nil and not x.offline end
function UnitIsVisible(u) local x = units[u]; return x ~= nil and not x.gone end
function IsInGroup() return grouped end
function IsInRaid() return raid end
function GetNumGroupMembers()
  local n = 0
  for token in pairs(units) do
    if raid and token:find("^raid%d") then n = n + 1 end
    if not raid and (token == "player" or token:find("^party%d")) then n = n + 1 end
  end
  return grouped and n or 0
end
function IsInInstance() return inInstance, instanceType end
-- Roles: a unit's role is "TANK", "HEALER" or "DAMAGER" (Forever always gives
-- a party member one), or nothing at all (Classic Era). mainTank is a raid's
-- Main Tank mark.
secretRoles = false
function UnitGroupRolesAssigned(u)
  if secretRoles then return SECRET end
  local x = units[u]
  return x and x.role or "NONE"
end
function GetPartyAssignment(what, u)
  assert(what == "MAINTANK", "asked for a raid mark the mock doesn't know: " .. tostring(what))
  local x = units[u]
  return x ~= nil and x.mainTank == true
end
RAID_CLASS_COLORS = {
  WARRIOR = { colorStr = "ffc69b6d" }, PALADIN = { colorStr = "fff48cba" }, HUNTER = { colorStr = "ffaad372" },
  ROGUE = { colorStr = "fffff468" }, PRIEST = { colorStr = "ffffffff" }, SHAMAN = { colorStr = "ff0070dd" },
  MAGE = { colorStr = "ff3fc7eb" }, WARLOCK = { colorStr = "ff8788ee" }, DRUID = { colorStr = "ffff7c0a" },
}
-- The game gives each colour as numbers too.
for _, c in pairs(RAID_CLASS_COLORS) do
  c.r, c.g, c.b = tonumber(c.colorStr:sub(3, 4), 16) / 255, tonumber(c.colorStr:sub(5, 6), 16) / 255, tonumber(c.colorStr:sub(7, 8), 16) / 255
end
LOCALIZED_CLASS_NAMES_MALE = { WARRIOR = "Warrior", PALADIN = "Paladin", HUNTER = "Hunter", ROGUE = "Rogue", PRIEST = "Priest",
                               SHAMAN = "Shaman", MAGE = "Mage", WARLOCK = "Warlock", DRUID = "Druid" }
function InCombatLockdown() return fighting end

-- Buffs. auraReads counts how often the addon asks.
auraReads, secretAuras, secretSource, secretPoints = 0, false, false, false
C_UnitAuras = {
  GetAuraDataByIndex = function(unit, i, filter)
    assert(filter == "HELPFUL", "asked for auras that aren't buffs: " .. tostring(filter))
    auraReads = auraReads + 1
    local u = units[unit]
    local a = u and u.auras[i]
    if not a then return nil end
    if secretAuras then return { name = SECRET, spellId = SECRET, duration = SECRET, expirationTime = SECRET } end
    local by = a.by
    if secretSource and by then by = SECRET end
    local points = a.points
    if secretPoints and points then points = SECRET end
    return { name = a.name, spellId = a.id, duration = a.dur, expirationTime = a.ends, sourceUnit = by, points = points }
  end,
}
-- A unit gets a buff; left is the minutes it has left (its full time if not given).
local function lowestId(name)
  local low
  for id, s in pairs(SPELLS) do if s.name == name and (not low or id < low) then low = id end end
  return low
end
function buff(unit, name, left, id, by)
  local s = assert(byName(name), "no spell called " .. name)
  local u = assert(units[unit], "nobody is " .. unit)
  for i = #u.auras, 1, -1 do if u.auras[i].name == name then table.remove(u.auras, i) end end
  table.insert(u.auras, { name = name, id = id or lowestId(name), dur = s.dur, ends = now + (left and left * 60 or s.dur), by = by })
  fire("UNIT_AURA", unit)
end
-- The numbers the game gives with a buff on a unit (Forever's Well Fed: how much).
function auraPoints(unit, name, list)
  for _, a in ipairs(units[unit].auras) do if a.name == name then a.points = list end end
  fire("UNIT_AURA", unit)
end
-- The same, and the game says who cast it: by is the caster's unit. A buff
-- given with buff() has no caster the game will name.
function buffBy(unit, name, by, left) buff(unit, name, left, nil, by) end
function unbuff(unit, name)
  local u = units[unit]
  for i = #u.auras, 1, -1 do if u.auras[i].name == name then table.remove(u.auras, i) end end
  fire("UNIT_AURA", unit)
end
-- Everyone in the group has every buff a priest can give.
function allBuffed()
  local done = {}
  for token, u in pairs(units) do
    if not done[u] then
      done[u] = true
      for _, n in ipairs({ "Power Word: Fortitude", "Divine Spirit", "Shadow Protection", "Fear Ward" }) do buff(token, n) end
    end
  end
  buff("player", "Inner Fire")
  buff("player", "Touch of Weakness")
end

-- Items. spell is what using the item casts, and the buff it leaves has
-- that name (not always the item's). weapon marks one that goes on a
-- weapon; sub is the game's consumable kind (2 elixir, 6 item enhancement).
spell("Elixir of the Mongoose", 3600, { 17538 })
spell("Health II", 3600, { 3593 })
spell("Brilliant Wizard Oil", 1800, { 25122 })
spell("Greater Arcane Elixir", 3600, { 17539 })
ITEMS = {
  [13452] = { name = "Elixir of the Mongoose", spell = 17538, sub = 2 },
  [3825] = { name = "Elixir of Fortitude", spell = 3593, sub = 2 },
  [13454] = { name = "Greater Arcane Elixir", spell = 17539, sub = 2 },
  [20749] = { name = "Brilliant Wizard Oil", spell = 25122, sub = 6, weapon = true },
  [18262] = { name = "Elemental Sharpening Stone", spell = 25122, sub = 0, weapon = true },
  [2589] = { name = "Linen Cloth", class = 7, sub = 5 },
}
-- More from Shipshape's own lists: a potion, an oil, a poison, food, and every scroll.
ITEMS[13457] = { name = "Greater Fire Protection Potion", spell = 17543, sub = 1 }
ITEMS[3829] = { name = "Frost Oil", spell = 25122, sub = 6, weapon = true }
ITEMS[2892] = { name = "Deadly Poison", spell = 25122, sub = 0, weapon = true }
ITEMS[13928] = { name = "Grilled Squid", spell = 433, sub = 5, buff = "Increased Agility" }
ITEMS[12218] = { name = "Monster Omelet", spell = 433, sub = 5, buff = "Well Fed", buffId = 24799 }
ITEMS[13930] = { name = "Filet of Redgill", spell = 433, sub = 5, buff = "Well Fed", buffId = 24799 }
SCROLLS = { 954, 955, 1180, 1181, 1477, 1478, 1711, 1712, 2289, 2290, 3012, 3013, 4419, 4421, 4422, 4424, 4425, 4426,
            10305, 10306, 10307, 10308, 10309, 10310 }
for i, id in ipairs(SCROLLS) do ITEMS[id] = { name = format("Scroll %02d", i), spell = 12179, sub = 4 } end
ITEMS[4419].spell = 8098  -- Scroll of Intellect III

-- How much buffs give (ShipshapeBuffs.lua). Scenarios use this short list unless they set another.
BUFFS_SRC = [[ShipshapeBuffs = {
  classic = "433=@s1:10;1243=s2:3;1459=s3:2;8098=s3:12;8212=s0:8,x:1;9885=s0:12,s1:12,s2:12,s3:12,s4:12;10157=s3:31;11334=s1:25;12179=s0:17;17538=cr:2,s1:25",
  forever = "1248392=@s3:10;1248421=s3:?1;8098=s3:12;10157=s3:31",
}]]
-- Items that are on none of Shipshape's lists.
for i = 1, 9 do ITEMS[9000 + i] = { name = "Elixir number " .. i, spell = 17538, sub = 2 } end
ITEMS[9101] = { name = "Strange Oil", spell = 25122, sub = 6, weapon = true }
ITEMS[9102] = { name = "Odd Stone", spell = 25122, sub = 0, weapon = true }
-- bag is the backpack and bag2 the bag next to it: item number -> how many.
bag, bag2, unloaded, secretBags = {}, {}, {}, false
local function slotsOf(b)
  local t = b == 0 and bag or (b == 1 and bag2 or {})
  local ids = {}
  for id, n in pairs(t) do if n > 0 then ids[#ids + 1] = id end end
  table.sort(ids)
  return ids, t
end
bagReads = 0  -- how often the addon looks into a bag
C_Container = {
  GetContainerNumSlots = function(b) bagReads = bagReads + 1; return #slotsOf(b) + 2 end,
  GetContainerItemInfo = function(b, slot)
    local ids, t = slotsOf(b)
    local id = ids[slot]
    if not id then return nil end
    if secretBags then return { itemID = SECRET, stackCount = SECRET } end
    return { itemID = id, stackCount = t[id] }
  end,
}
function link(id) return "|cffffffff|Hitem:" .. id .. "::::::::60:::::|h[" .. ITEMS[id].name .. "]|h|r" end
function have(id, n) bag[id] = n; fire("BAG_UPDATE_DELAYED") end
-- The game hears about an item it didn't have the details of.
function arrive(id) unloaded[id] = nil; fire("GET_ITEM_INFO_RECEIVED", id, true) end
local function itemID(x) return type(x) == "number" and x or tonumber(tostring(x):match("item:(%d+)")) end
C_Item = {
  GetItemCount = function(x) local id = itemID(x); return (bag[id] or 0) + (bag2[id] or 0) end,
  DoesItemExistByID = function(x) return ITEMS[itemID(x)] ~= nil end,
  GetItemNameByID = function(x) local id = itemID(x); local it = ITEMS[id]; if it and not unloaded[id] then return it.name end end,
  GetItemIconByID = function(x) local it = ITEMS[itemID(x)]; return it and ("icon:" .. it.name) end,
  GetItemSpell = function(x)
    local id = itemID(x)
    local it = ITEMS[id]
    if it and it.spell and not unloaded[id] then return SPELLS[it.spell].name, it.spell end
  end,
  GetItemInfoInstant = function(x)
    local id = itemID(x)
    local it = ITEMS[id]
    if it then return id, "Consumable", "Other", "", "icon:" .. it.name, it.class or 0, it.sub or 0 end
  end,
  RequestLoadItemDataByID = function(x) table.insert(asked, itemID(x)) end,
}
asked = {}
-- Your main hand weapon and what is on it: enchant = seconds it has left.
mainHand, enchant = 944, nil
function GetInventoryItemID(unit, slot) if unit == "player" and slot == 16 then return mainHand end end
function GetWeaponEnchantInfo()
  if enchant and enchant > now then return true, (enchant - now) * 1000, 0, 2628, false, 0, 0, 0 end
  return false, 0, 0, 0, false, 0, 0, 0
end
function oil(minutes) enchant = minutes and (now + minutes * 60) or nil; fire("UNIT_INVENTORY_CHANGED", "player") end
-- What the mouse is carrying.
cursor = nil
function GetCursorInfo() if cursor then return cursor[1], cursor[2], cursor[3] end end
function ClearCursor() cursor = nil end
function carry(id) cursor = { "item", id, link(id) } end
-- World of Warcraft: Forever: a weapon's enchants are asked for by slot.
function forever()
  tocVersion = 16001
  -- Talents are a tree of traits: a node has an entry, the entry a
  -- definition, and the definition the talent's spell.
  C_SpecializationInfo.GetTalentInfo = function() return nil end
  C_SpecializationInfo.GetCombatConfigIDForSpecGroup = function(group)
    must(group == 1, "asked for the talents of a set that isn't the active one")
    return 77
  end
  C_Traits = {
    GetConfigInfo = function(config)
      must(config == 77, "asked about a set of talents that isn't yours")
      return { ID = 77, treeIDs = { 1114 } }
    end,
    GetTreeNodes = function(tree)
      must(tree == 1114, "asked for a tree that isn't yours")
      talentAsks = talentAsks + 1
      local t = {}
      for i in ipairs(TALENTS) do t[i] = 5000 + i end
      return t
    end,
    GetNodeInfo = function(config, node)
      local t = TALENTS[node - 5000]
      must(config == 77 and t, "asked about a node that isn't there")
      return { ID = node, activeRank = secretRanks and SECRET or t.rank, currentRank = t.rank, ranksPurchased = t.rank,
               entryIDs = { node + 1000 }, activeEntry = t.rank > 0 and { entryID = node + 1000, rank = t.rank } or nil }
    end,
    GetEntryInfo = function(config, entry)
      local t = TALENTS[entry - 6000]
      must(config == 77 and t, "asked about an entry that isn't there")
      return { definitionID = entry + 1000, maxRanks = t.max }
    end,
    GetDefinitionInfo = function(def)
      local t = TALENTS[def - 7000]
      must(t, "asked about a definition that isn't there")
      return { spellID = t.key }
    end,
  }
  ITEMS[250327] = { name = "Elixir of Tomorrow", spell = 17539, sub = 2 }  -- one of Forever's own
  GetWeaponEnchantInfo = nil
  C_Item.GetWeaponEnchantInfo = function(slot)
    assert(slot == 0, "asked about another weapon slot: " .. tostring(slot))
    if enchant and enchant > now then return { { hasEnchant = true, timeLeft = (enchant - now) * 1000, charges = 0, enchantID = 2628 } } end
    return {}
  end
end

-- Frames. A frame made from the game's cast-button template is protected,
-- and so is every frame it sits in or hangs from: in a fight the game
-- blocks an addon from showing, hiding, moving, sizing or re-aiming those.
local noop = function() end
local widgetMT = { __index = function() return noop end }
local function protected(w)
  if w.protected then return true end
  for _, d in ipairs(w.dependents) do if protected(d) then return true end end
  return false
end
local function guard(w, what) must(not (fighting and protected(w)), what .. " on a protected frame in a fight") end
function widget(kind, name, parent, template)
  local w = setmetatable({ kind = kind, name = name, parent = parent, template = template, scripts = {}, attrs = {},
                           dependents = {}, protected = false, shown = true, text = "", checked = false, enabled = true, alpha = 1,
                           scale = 1, moving = false, mouse = false, texture = "" }, widgetMT)
  if template and template:find("SecureActionButtonTemplate", 1, true) then
    local f = w
    while f and f ~= UIParent do f.protected = true; f = f.parent end
  end
  function w:SetScript(s, fn) self.scripts[s] = fn end
  -- A hooked script runs after the frame's own, which stays.
  function w:HookScript(s, fn)
    self.hooks = rawget(self, "hooks") or {}
    self.hooks[s] = self.hooks[s] or {}
    table.insert(self.hooks[s], fn)
  end
  function w:Fire(s, ...)
    if self.scripts[s] then self.scripts[s](self, ...) end
    for _, fn in ipairs((rawget(self, "hooks") or {})[s] or {}) do fn(self, ...) end
  end
  function w:SetAutoFocus(v) self.autoFocus = v end
  function w:SetMaxLetters(n) self.maxLetters = n end
  -- The player types into an edit box.
  function w:Type(t)
    assert(self.kind == "EditBox", "typing into something that isn't a text box")
    local limit = rawget(self, "maxLetters")
    if limit and limit > 0 and #t > limit then t = t:sub(1, limit) end
    self.text = t
    self:Fire("OnTextChanged", true)
  end
  function w:GetScript(s) return self.scripts[s] end
  function w:RegisterEvent(e) events[e] = self end
  function w:SetText(t)
    local before = self.text
    self.text = t == nil and "" or tostring(t)
    -- A text box tells its scripts when code changes what it holds.
    if self.kind == "EditBox" and self.text ~= before then self:Fire("OnTextChanged", false) end
  end
  function w:GetText() return self.text end
  function w:SetTexture(t) self.texture = t end
  function w:SetColorTexture(r, g, b, a) self.colour = { r, g, b, a } end
  function w:SetTexCoord(...) self.coords = { ... } end
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:Show() guard(self, "Show"); self.shown = true; if self.scripts.OnShow then self.scripts.OnShow(self) end end
  function w:Hide() guard(self, "Hide"); self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end
  function w:SetShown(v) if v then self:Show() else self:Hide() end end
  function w:IsShown() return self.shown end
  function w:IsVisible()
    local f = self
    while f do
      if not f.shown then return false end
      f = rawget(f, "parent")
    end
    return true
  end
  function w:SetAlpha(a) self.alpha = a end
  function w:SetDesaturated(v) self.grey = not not v end
  function w:GetAlpha() return self.alpha end
  function w:SetScale(v) guard(self, "SetScale"); self.scale = v end
  function w:GetScale() return self.scale end
  function w:SetSize(x, y) guard(self, "SetSize"); self.width, self.height = x, y end
  function w:SetWidth(x) guard(self, "SetWidth"); self.width = x end
  function w:SetHeight(y) guard(self, "SetHeight"); self.height = y end
  function w:EnableMouse(v) guard(self, "EnableMouse"); self.mouse = not not v end
  function w:SetAttribute(k, v) guard(self, "SetAttribute"); self.attrs[k] = v end
  function w:GetAttribute(k) return self.attrs[k] end
  function w:RegisterForClicks(...) self.clicks = { ... } end
  function w:CreateFontString(n) return widget("FontString", n, self) end
  function w:CreateTexture(n) return widget("Texture", n, self) end
  function w:SetEnabled(v) guard(self, "SetEnabled"); self.enabled = not not v end
  function w:SetMotionScriptsWhileDisabled(v) self.motionOff = v == true end
  function w:IsEnabled() return self.enabled end
  function w:SetPoint(point, a, b, c, d)
    guard(self, "SetPoint")
    self.placed = (rawget(self, "placed") or 0) + 1
    if type(a) == "table" then
      table.insert(a.dependents, self)
      self.point = { point, a, b, c, d }
    elseif type(a) == "number" then
      self.point = { point, nil, point, a, b }
    else
      self.point = { point, a, b, c, d }
    end
    -- Every corner it is held by, for what is held by more than one.
    local all = rawget(self, "points") or {}
    all[point] = self.point
    self.points = all
  end
  function w:SetAllPoints(a) guard(self, "SetAllPoints"); if type(a) == "table" then table.insert(a.dependents, self) end end
  function w:ClearAllPoints() guard(self, "ClearAllPoints"); self.point = nil; self.points = nil end
  function w:GetPoint() local p = self.point or { "CENTER", nil, "CENTER", 0, 0 }; return p[1], p[2], p[3], p[4], p[5] end
  function w:StartMoving() guard(self, "StartMoving"); self.moving = true end
  function w:StopMovingOrSizing() self.moving = false end
  function w:Click(button)
    if not self.enabled or not self.shown then return end
    if self.kind == "CheckButton" then self.checked = not self.checked end
    if self.scripts.OnClick then self.scripts.OnClick(self, button or "LeftButton") end
  end
  -- The player drags the frame somewhere and lets go.
  function w:Drag(point, x, y)
    if self.scripts.OnDragStart then self.scripts.OnDragStart(self) end
    self.point = { point, nil, point, x, y }
    if self.scripts.OnDragStop then self.scripts.OnDragStop(self) end
  end
  return w
end
function CreateFrame(kind, name, parent, template)
  local w = widget(kind, name, parent, template)
  -- The game's search box has its own script for typing: it hides the grey
  -- "Search" hint and shows the clear button. An addon must hook it, not replace it.
  if template == "SearchBoxTemplate" then
    w.Instructions = widget("FontString", nil, w)
    w.scripts.OnTextChanged = function(self) self.templateSaw = self.text end
  end
  if name then _G[name] = w end
  return w
end
UIParent = widget("Frame", "UIParent")
Minimap = widget("Frame", "Minimap")
function Minimap:GetCenter() return 100, 100 end
function Minimap:GetWidth() return 140 end
function Minimap:GetEffectiveScale() return 1 end
cursorX, cursorY = 0, 0
function GetCursorPosition() return cursorX, cursorY end

-- The game shows and hides a frame by a rule, even in a fight.
drivers = {}
function RegisterStateDriver(f, state, rule)
  must(not fighting, "RegisterStateDriver in a fight")
  must(state == "visibility" and rule == "[combat] hide; show", "a visibility rule the mock doesn't know: " .. tostring(rule))
  drivers[f] = true
  f.shown = true
end
function UnregisterStateDriver(f, state)
  must(not fighting, "UnregisterStateDriver in a fight")
  drivers[f] = nil
end
-- A fight starts: the game tells addons first, then locks protected frames.
function fight() fire("PLAYER_REGEN_DISABLED"); fighting = true; for f in pairs(drivers) do f.shown = false end end
function peace() fighting = false; for f in pairs(drivers) do f.shown = true end; fire("PLAYER_REGEN_ENABLED") end

-- The game's tooltip.
GameTooltip = { lines = {}, colours = {}, shown = false }
function GameTooltip:SetOwner(owner, anchor) self.owner, self.lines, self.colours = owner, {}, {} end
function GameTooltip:ClearLines() self.lines, self.colours = {}, {} end
function GameTooltip:SetText(t) self.lines, self.colours = { t }, {} end
function GameTooltip:AddLine(t, r, g, b)
  must(type(t) == "string" and t ~= "", "AddLine without a text")
  table.insert(self.lines, t); self.colour = { r, g, b }; self.colours[#self.lines] = self.colour
end
-- A line with a text at each side: written here as "left - right".
function GameTooltip:AddDoubleLine(l, r, lr, lg, lb, rr, rg, rb)
  must(type(l) == "string" and l ~= "" and type(r) == "string" and r ~= "", "AddDoubleLine wants a text at each side")
  table.insert(self.lines, l .. " - " .. r)
  self.colour = { lr, lg, lb, right = { rr, rg, rb } }
  self.colours[#self.lines] = self.colour
end
-- The game's own tooltip of a spell. Both games run every addon's "post
-- call" for spells once the tooltip is filled; older clients ran the
-- tooltip's OnTooltipSetSpell script instead.
Enum = { TooltipDataType = { Item = 0, Spell = 1, Macro = 25 } }
tipCalls = {}
TooltipDataProcessor = {
  AddTooltipPostCall = function(kind, fn)
    tipCalls[kind] = tipCalls[kind] or {}
    table.insert(tipCalls[kind], fn)
  end,
}
GameTooltip.hooks = {}
function GameTooltip:HookScript(script, fn)
  self.hooks[script] = self.hooks[script] or {}
  table.insert(self.hooks[script], fn)
end
function GameTooltip:GetSpell() return self.spellName, self.spellID end
-- Lines an addon adds to the game's tooltip come under a blank line and the
-- addon's name. This checks that, keeps the name's line in tipHeader (nil
-- when the addon added nothing) and takes the two lines out of `lines`, so
-- what is left reads as the addon's own lines. `first` is where the addon's
-- lines start. A header with no line under it fails too.
takenFrom = setmetatable({}, { __mode = "k" })
function takeHeader(lines, first)
  if takenFrom[lines] then return end
  tipHeader = nil
  if #lines < first then return end
  local all = {}
  for i, l in ipairs(lines) do all[i] = tostring(l) end
  if lines[first] ~= " " or #lines < first + 2 or plain(lines[first + 1]) ~= "Shipshape" then
    error("the addon's lines don't come under a blank line and its name: " .. table.concat(all, " | "), 3)
  end
  takenFrom[lines] = true
  tipHeader = lines[first + 1]
  table.remove(lines, first)
  table.remove(lines, first)
end
-- The same for Shipshape's lines under a spell's or a macro's name; the
-- name's colour is kept in tipHeaderColour.
function takeSpellHeader()
  tipHeaderColour = nil
  takeHeader(GameTooltip.lines, 2)
  if not tipHeader then return end
  tipHeaderColour = GameTooltip.colours[3]
  for i = 2, #GameTooltip.lines + 2 do GameTooltip.colours[i] = GameTooltip.colours[i + 2] end
end
-- The mouse goes over a spell in the spellbook or on a bar: the tooltip's lines.
function spellTip(id)
  local sp = SPELLS[id]
  GameTooltip.owner, GameTooltip.shown = "a spell", true
  emptyTip(sp and sp.name or ("spell " .. tostring(id)))
  GameTooltip.spellName, GameTooltip.spellID = sp and sp.name, id
  for _, fn in ipairs(tipCalls[Enum.TooltipDataType.Spell] or {}) do fn(GameTooltip, { type = Enum.TooltipDataType.Spell, id = id }) end
  for _, fn in ipairs(GameTooltip.hooks.OnTooltipSetSpell or {}) do fn(GameTooltip) end
  takeSpellHeader()
  local t = {}
  for _, l in ipairs(GameTooltip.lines) do t[#t + 1] = plain(l) end
  return list(t)
end
-- The mouse goes over a macro on a bar. Its tooltip is a kind of its own
-- ("Macro"), so the calls for spells don't run: what the macro shows is in
-- the data's first line, as a kind (item or spell) and a number. Older
-- clients ran OnTooltipSetSpell for a macro that shows a spell. `data`
-- replaces what the game hands over, for the odd shapes.
function macroTip(id, kind, data)
  local kinds = Enum.TooltipDataType
  kind = kind or kinds.Spell
  local sp = SPELLS[id]
  local name = sp and sp.name or ("spell " .. tostring(id))
  local spell = kind == kinds.Spell
  GameTooltip.owner, GameTooltip.shown = "a macro", true
  emptyTip(name)
  GameTooltip.spellName, GameTooltip.spellID = spell and name or nil, spell and id or nil
  data = data or { type = kinds.Macro, lines = { { leftText = name, tooltipType = kind, tooltipID = id } } }
  for _, fn in ipairs(tipCalls[kinds.Macro or "none"] or {}) do fn(GameTooltip, data) end
  if spell then
    for _, fn in ipairs(GameTooltip.hooks.OnTooltipSetSpell or {}) do fn(GameTooltip) end
  end
  takeSpellHeader()
  local t = {}
  for _, l in ipairs(GameTooltip.lines) do t[#t + 1] = plain(l) end
  return list(t)
end
-- A colour in a word. A two-sided line with two colours gives both.
local function colourName(c)
  if not c or type(c[1]) ~= "number" then return "none" end
  local name
  if c[1] == 0.5 and c[2] == 0.9 and c[3] == 0.5 then name = "green"
  elseif c[1] == 1 and c[2] == 0.82 and c[3] == 0 then name = "gold"
  elseif c[1] == c[2] and c[2] == c[3] then name = "grey"
  else name = format("%s %s %s", tostring(c[1]), tostring(c[2]), tostring(c[3])) end
  if c.right then
    local right = colourName(c.right)
    if right ~= name then name = name .. "/" .. right end
  end
  return name
end
-- The colour of the tooltip's last added line.
function tipColour() return colourName(GameTooltip.colour) end
-- Line n under a spell's name in its tooltip, with its colour: "text [colour]".
function rankLine(id, n)
  spellTip(id)
  local text = GameTooltip.lines[n + 1]
  if not text then return "no line " .. n end
  return plain(text) .. " [" .. colourName(GameTooltip.colours[n + 1]) .. "]"
end
-- How many lines a spell's tooltip has under its name.
function rankCount(id) spellTip(id); return #GameTooltip.lines - 1 end
-- The same two for a macro that shows the spell.
function macroLine(id, n)
  macroTip(id)
  local text = GameTooltip.lines[n + 1]
  if not text then return "no line " .. n end
  return plain(text) .. " [" .. colourName(GameTooltip.colours[n + 1]) .. "]"
end
function macroCount(id, kind) macroTip(id, kind); return #GameTooltip.lines - 1 end

function colourOf(c) return colourName(c) end
-- Talents. TALENTS is what your talent window holds: each { key, name, rank,
-- max, tab, spell }. `key` is what the game knows the talent by: its ID on
-- Classic Era, its spell on Forever. Classic Era is asked by tab and place;
-- Forever is asked for its tree of traits. talentAsks counts how often the
-- addon went through the lot.
TALENTS, talentAsks = {}, 0
secretRanks = false
function talent(key, spell, name, rank, max, tab)
  SPELLS[spell] = SPELLS[spell] or { name = name }
  local t = { key = key, spell = spell, name = name, rank = rank, max = max, tab = tab or 1 }
  table.insert(TALENTS, t)
  return t
end
local function talentBy(key)
  for _, t in ipairs(TALENTS) do if t.key == key then return t end end
end
function points(key, rank) talentBy(key).rank = rank end
function GetNumTalentTabs() return 3 end
function GetNumTalents(tab)
  local n = 0
  for _, t in ipairs(TALENTS) do if t.tab == tab then n = n + 1 end end
  return n
end
C_SpecializationInfo = {
  GetActiveSpecGroup = function() return 1 end,
  GetTalentInfo = function(q)
    must(type(q) == "table" and type(q.specializationIndex) == "number" and type(q.talentIndex) == "number",
      "GetTalentInfo wants a table with the tab and the place")
    if q.talentIndex == 1 and q.specializationIndex == 1 then talentAsks = talentAsks + 1 end
    local n = 0
    for _, t in ipairs(TALENTS) do
      if t.tab == q.specializationIndex then
        n = n + 1
        if n == q.talentIndex then
          return { talentID = t.key, name = t.name, rank = secretRanks and SECRET or t.rank, maxRank = t.max, tier = 1, column = n }
        end
      end
    end
  end,
}
function hooksecurefunc(obj, name, fn)
  local old = obj[name]
  must(type(old) == "function", "hooksecurefunc on something that isn't a function: " .. tostring(name))
  obj[name] = function(...)
    local r = { old(...) }
    fn(...)
    return unpack(r)
  end
end
-- A tooltip is emptied before it is filled again, and says so.
function emptyTip(first)
  GameTooltip.lines, GameTooltip.colours, GameTooltip.colour = { first }, {}, nil
  for _, fn in ipairs(GameTooltip.hooks.OnTooltipCleared or {}) do fn(GameTooltip) end
end
-- Classic Era's talent window fills its tooltip with SetTalent. Whether the
-- game also runs the calls for spells on it isn't known: talentSpellCalls
-- switches that on.
talentSpellCalls = false
function GameTooltip:SetTalent(id, inspect, pet, group)
  local t = talentBy(id)
  must(t, "SetTalent for a talent that isn't there: " .. tostring(id))
  emptyTip(t.name)
  table.insert(self.lines, format("Rank %d/%d", t.rank, t.max))
  table.insert(self.lines, "What the talent does.")
  if talentSpellCalls then
    for _, fn in ipairs(tipCalls[Enum.TooltipDataType.Spell] or {}) do fn(self, { type = Enum.TooltipDataType.Spell, id = t.spell }) end
  end
end
rawSetTalent = GameTooltip.SetTalent
-- Forever's talent window builds the tooltip itself and then tells whoever
-- listens, with the button the tooltip is for.
EventRegistry = { callbacks = {} }
function EventRegistry:RegisterCallback(event, fn, owner)
  must(type(event) == "string" and type(fn) == "function", "RegisterCallback wants an event and a function")
  must(type(owner) == "table", "RegisterCallback wants an owner")
  self.callbacks[event] = self.callbacks[event] or {}
  table.insert(self.callbacks[event], { fn, owner })
end
function EventRegistry:TriggerEvent(event, ...)
  for _, c in ipairs(self.callbacks[event] or {}) do c[1](c[2], ...) end
end
-- The mouse goes over a talent in the talent window: the tooltip's lines.
-- `pending` is a rank picked but not yet learned (Forever's window shows it).
function talentTip(key, inspect, pending)
  local t = talentBy(key)
  GameTooltip.owner, GameTooltip.shown = "a talent", true
  if tocVersion >= 16000 then
    emptyTip(t.name)
    table.insert(GameTooltip.lines, format("Rank %d/%d", t.rank, t.max))
    table.insert(GameTooltip.lines, "What the talent does.")
    local button = { nodeInfo = { activeRank = t.rank, currentRank = pending or t.rank } }
    function button:GetSpellID() return t.key end
    function button:GetNodeInfo() return self.nodeInfo end
    EventRegistry:TriggerEvent("TalentDisplay.TooltipCreated", button, GameTooltip)
  else
    GameTooltip:SetTalent(key, inspect or false, false, 1)
  end
  tipColours, tipRaw = {}, {}
  takeHeader(GameTooltip.lines, 4)
  local out = {}
  for i, l in ipairs(GameTooltip.lines) do
    out[i] = plain(l)
    tipRaw[i] = GameTooltip.colours[tipHeader and i >= 4 and i + 2 or i]
    tipColours[i] = colourOf(tipRaw[i])
  end
  return list(out)
end

-- Your level. At a level-up the event comes first and UnitLevel moves after.
level = 60
function UnitLevel(u)
  if u == "player" then return level end
  local x = units[u]
  if x then return x.level or 60 end
end
function levelUp(n) fire("PLAYER_LEVEL_UP", n); level = n end
function GameTooltip:Show() self.shown = true end
function GameTooltip:Hide() self.shown = false; self.owner = nil end
function GameTooltip:IsOwned(f) return self.owner == f end

-- The game's settings window.
categories, opened = {}, nil
subpages, subOrder = {}, {}  -- the pages under Shipshape: title -> frame, and the titles in order
Settings = {
  RegisterCanvasLayoutCategory = function(frame, name)
    local c = { frame = frame, name = name, id = 77 }
    function c:GetID() return self.id end
    table.insert(categories, c)
    return c
  end,
  RegisterCanvasLayoutSubcategory = function(parent, frame, name)
    must(parent == categories[1], "a page under a category that isn't Shipshape's")
    must(not frame.shown, "a page is shown by the settings window, not before")
    subpages[name] = frame
    table.insert(subOrder, name)
    return { frame = frame, name = name }
  end,
  RegisterAddOnCategory = function(c) c.registered = true end,
  OpenToCategory = function(id)
    must(not fighting, "opened the settings in combat: the game blocks that and blames the addon")
    opened = id
  end,
}

function fire(e, ...) local f = events[e]; if f then f.scripts.OnEvent(f, e, ...) end end
function login(saved, char)
  ShipshapeDB, ShipshapeCharDB = saved, char
  events, timers, categories, drivers = {}, {}, {}, {}
  subpages, subOrder = {}, {}
  tipCalls, GameTooltip.hooks = {}, {}
  if EventRegistry then EventRegistry.callbacks = {} end
  GameTooltip.SetTalent = rawSetTalent
  ShipshapeSpells = nil
  if SPELLS_SRC then assert(loadstring(SPELLS_SRC, "ShipshapeSpells.lua"))() end
  ShipshapeTalents = nil
  if TALENTS_SRC then assert(loadstring(TALENTS_SRC, "ShipshapeTalents.lua"))() end
  ShipshapeBuffs = nil
  if BUFFS_SRC then assert(loadstring(BUFFS_SRC, "ShipshapeBuffs.lua"))() end
  assert(loadstring(ADDON_SRC, "Shipshape.lua"))("Shipshape")
  fire("ADDON_LOADED", "Shipshape")
  fire("PLAYER_LOGIN")
  fire("PLAYER_ENTERING_WORLD", true, false)
end
-- Log in as a priest who knows one rank of every buff, and Prayer of Fortitude.
function priest(saved, char)
  me("PRIEST")
  learn(1244, 21562, 14752, 976, 6346, 588, 2652)
  login(saved, char)
end
function cmd(s) out = {}; SlashCmdList.SHIPSHAPE(s); return plain(table.concat(out, "\n")) end
function printed() return plain(table.concat(out, "\n")) end
function ok(c, m) if not c then error("FAIL: " .. tostring(m), 2) end end
function list(t) return table.concat(t, " | ") end
function panel() return categories[1].frame end
-- Text without colours and link codes: a link reads as [Its Name].
function plain(s) return (s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|H.-|h", ""):gsub("|h", "")) end

-- The rows the player can see, top to bottom.
function visible() return ShipshapeHolder ~= nil and ShipshapeHolder.shown and ShipshapeWindow.shown end
-- The window is a block for each person: their name over an icon for each
-- thing they are missing. What is where is read from where the game was
-- told to put it: across and down from the window's top left corner.
local function spot(f)
  local p = rawget(f, "point")
  ok(p and p[1] == "TOPLEFT" and p[2] == ShipshapeWindow and p[3] == "TOPLEFT", "something in the window isn't placed from its top left corner")
  return p[4], -p[5]
end
function shownIcons()
  local t = {}
  if not visible() then return t end
  for _, b in ipairs(ShipshapeWindow.icons) do if b.shown then t[#t + 1] = b end end
  table.sort(t, function(a, b)
    local ax, ay = spot(a)
    local bx, by = spot(b)
    if ay ~= by then return ay < by end
    return ax < bx
  end)
  return t
end
local function pictured(b) return (b.icon.texture:gsub("^icon:", "")) end
-- The cards on screen, top to bottom: a dark backing behind each person's
-- name and icons, with a stripe down its left edge. Each is { y, h, back,
-- stripe }.
local GAP = 3
function shownCards()
  local t = {}
  if not visible() then return t end
  local win = ShipshapeWindow
  for _, c in ipairs(win.cards) do
    if c.back.shown then
      local pts = rawget(c.back, "points") or {}
      local l, r = pts.TOPLEFT, pts.TOPRIGHT
      ok(l and r and l[2] == win and r[2] == win and l[3] == "TOPLEFT" and r[3] == "TOPRIGHT" and l[4] == 0 and r[4] == 0 and l[5] == r[5],
        "a card doesn't reach from the window's left edge to its right")
      ok(c.stripe.shown, "a card without its stripe")
      t[#t + 1] = { y = -l[5], h = c.back.height, back = c.back, stripe = c.stripe }
    else
      ok(not c.stripe.shown, "a stripe without its card")
    end
  end
  table.sort(t, function(a, b) return a.y < b.y end)
  return t
end
-- The card that something at y, h tall, lies wholly on.
local function cardAt(cards, y, h)
  for _, c in ipairs(cards) do
    if y >= c.y and y + h <= c.y + c.h then return c end
  end
end
-- Whose block an icon is in: the name nearest above it.
local function ownerOf(b)
  local _, y = spot(b)
  local best, bestY
  for _, h in ipairs(ShipshapeWindow.heads) do
    if h.shown then
      local _, hy = spot(h)
      if hy < y and (not bestY or hy > bestY) then best, bestY = h, hy end
    end
  end
  ok(best, "an icon with no name over it")
  return plain(best:GetText()), bestY
end
-- "you: Inner Fire, Touch of Weakness; Brilliant Wizard Oil | Bob: Power
-- Word: Fortitude (far)", with a semicolon where the gap between two icons
-- is wider than usual (one kind of thing ends and the next begins) and a
-- slash where a block's icons go on to a next line. Half a second passes
-- first.
function blocks()
  advance(0.5)
  local win = ShipshapeWindow
  local t, at, taken = {}, {}, {}
  local cards = shownCards()
  for _, b in ipairs(shownIcons()) do
    local x, y = spot(b)
    local who, headY = ownerOf(b)
    local card = cardAt(cards, y, b.height)
    ok(card and card == cardAt(cards, headY, 10), "an icon isn't on the card its person's name is on")
    ok(x >= 3, "an icon covers its card's stripe")
    ok(not taken[x .. ":" .. y], "two icons in one place")
    taken[x .. ":" .. y] = true
    ok(x >= 0 and x + b.width <= win.width and y + b.height <= win.height, "an icon sticks out of the window")
    local block = at[headY]
    if not block then
      block = { name = who, words = "" }
      at[headY] = block
      t[#t + 1] = block
    end
    local sep = ""
    local kind = rawget(b, "tip") and b.tip.want.cat
    ok(type(kind) == "string", "an icon that doesn't know what kind of thing it is")
    if block.words ~= "" then
      if block.y ~= y then
        sep = " / "
        ok(x == block.left, "a new line of icons doesn't start where the first did")
      else
        ok(x - block.x == 24 or x - block.x == 30, "two icons " .. (x - block.x) .. " apart")
        sep = x - block.x > 24 and "; " or ", "
        ok((sep == "; ") == (kind ~= block.kind), "a wider gap that isn't between two kinds of thing, or two kinds with no wider gap")
      end
    else
      block.left = x
    end
    ok(x + b.width <= block.left + 8 * 24 - 2, "a line of icons is longer than eight icons")
    block.y, block.x, block.kind = y, x, kind
    -- Out of reach: faint and grey. Someone else's buff: grey, less faint.
    local who = b.tip.who
    local far, theirs = who.far == true, who.theirs == true
    ok(b.icon.alpha == (far and 0.35 or theirs and 0.7 or 1), "an icon as faint as " .. tostring(b.icon.alpha))
    ok((rawget(b.icon, "grey") == true) == (far or theirs), "an icon is grey for no reason, or not grey when it should be")
    ok(fighting or (b.enabled == false) == far, "a button is off for someone in reach, or on for someone out of it")
    block.words = block.words .. sep .. pictured(b) .. (far and " (far)" or theirs and " (theirs)" or "")
  end
  local out, low = {}, 0
  for i, block in ipairs(t) do
    out[i] = block.name .. ": " .. block.words
    low = math.max(low, block.y + 22)
  end
  if visible() then
    local names = 0
    for _, h in ipairs(win.heads) do
      if h.shown then
        local _, hy = spot(h)
        names = names + 1
        local under = cardAt(cards, hy, 10)
        ok(under, "a name with no card behind it")
        ok(under and hy >= under.y + 2, "a name touches the top edge of its card")
        if not at[hy] then out[#out + 1] = plain(h:GetText()) .. ": nothing" end
      end
    end
    ok(#cards == names, #cards .. " cards for " .. names .. " people")
    local bottom = 0
    for i, c in ipairs(cards) do
      ok(c.y == (i == 1 and 0 or bottom + GAP), "the cards aren't one under the other with a gap between: " .. c.y)
      bottom = c.y + c.h
    end
    local back = win.moreBack
    ok(back.shown == win.more.shown, "the line for the people who didn't fit and its backing don't come and go together")
    if win.more.shown then
      local _, my = spot(win.more)
      ok(my >= low and my + 10 <= win.height, "the line for the people who didn't fit isn't under the last block")
      local pts = rawget(back, "points") or {}
      ok(pts.TOPLEFT and pts.TOPRIGHT and pts.TOPLEFT[2] == win and pts.TOPRIGHT[2] == win and pts.TOPLEFT[4] == 0 and pts.TOPRIGHT[4] == 0,
        "the backing of the last line doesn't reach across the window")
      local y = -pts.TOPLEFT[5]
      ok(y == bottom + GAP and my >= y and my + 10 <= y + back.height, "the last line isn't on its backing, a gap under the last card")
      bottom = y + back.height
      out[#out + 1] = plain(win.more:GetText())
    end
    ok(#cards == 0 or win.height == bottom, "the window is " .. tostring(win.height) .. " high and what is in it " .. bottom)
  end
  return list(out)
end
-- The cards in words: "you 0-43 1.00 1.00 1.00 | Bob 46-89 0.78 0.61 0.43",
-- each with where it starts and ends down the window and its stripe's colour.
function cards()
  advance(0.5)
  local t = {}
  for _, c in ipairs(shownCards()) do
    local name = "?"
    for _, h in ipairs(ShipshapeWindow.heads) do
      if h.shown then
        local _, hy = spot(h)
        if hy >= c.y and hy < c.y + c.h then name = plain(h:GetText()) end
      end
    end
    local col = rawget(c.stripe, "colour") or {}
    t[#t + 1] = format("%s %d-%d %.2f %.2f %.2f", name, c.y, c.y + c.h, col[1] or -1, col[2] or -1, col[3] or -1)
  end
  return list(t)
end
function iconFor(who, title)
  for _, b in ipairs(shownIcons()) do
    if pictured(b) == title and ownerOf(b) == who then return b end
  end
  error("no " .. title .. " under " .. who .. ": " .. blocks(), 2)
end
-- The same seen buff by buff, as most of these tests were written: one row
-- for each buff or item with who is missing it. Every icon must sit under
-- the name of the person it is for and show the right picture.
function shownRows()
  local t, by = {}, {}
  if not visible() then return t end
  for _, b in ipairs(shownIcons()) do
    local tip = rawget(b, "tip")
    ok(tip, "an icon with nothing behind it")
    local unit = tip.who.unit
    local name = (unit == nil or unit == "player") and "you" or tip.who.name
    ok(ownerOf(b) == name, "an icon for " .. name .. " sits under " .. ownerOf(b))
    ok(b.icon.texture == tip.want.icon, "an icon shows the wrong picture")
    ok((b.icon.alpha < 1) == (tip.who.far == true or tip.who.theirs == true), "an icon is dimmed for someone in reach, or not for someone out of it")
    if not by[tip.want] then by[tip.want] = { want = tip.want, icons = {} } end
    table.insert(by[tip.want].icons, b)
  end
  for _, w in ipairs(rawget(ShipshapeWindow, "want") or {}) do
    if by[w] then t[#t + 1] = by[w] end
  end
  return t
end
-- As words: "Power Word: Fortitude 2: Bob, Alice". Half a second passes first.
function rows()
  advance(0.5)
  local t = {}
  for _, r in ipairs(shownRows()) do
    local w = r.want
    ok(#r.icons == #w.who or ShipshapeWindow.more.shown or #shownIcons() == #ShipshapeWindow.icons,
      "icons for " .. #r.icons .. " of the " .. #w.who .. " missing " .. w.title)
    t[#t + 1] = pictured(r.icons[1]) .. (w.count ~= "" and (" " .. w.count) or "") .. ": " .. plain(w.names)
  end
  return list(t)
end
-- A row's icon for the first person in reach, or for the first person.
local function rowIcon(i)
  local r = shownRows()[i]
  ok(r, "no row " .. i)
  for _, b in ipairs(r.icons) do if b.icon.alpha == 1 then return b end end
  return r.icons[1]
end
-- The player clicks a row: the game casts what the button is set to, on who
-- it is set to, and the buff lands if they are in range.
casts = {}
local press
function click(i, button) press(rowIcon(i), button) end
function clickIcon(who, title, button) press(iconFor(who, title), button) end
function press(r, button)
  local down, up = false, false
  for _, c in ipairs(r.clicks or {}) do if c == "AnyDown" then down = true elseif c == "AnyUp" then up = true end end
  ok(down and up, "the row must take the press and the release: which one casts is the player's setting")
  if r.enabled == false then table.insert(casts, "nothing: the button is switched off"); return end
  local n = button == "RightButton" and "2" or "1"
  local kind, name, unit = r.attrs["*type" .. n], r.attrs["*spell" .. n], r.attrs.unit
  if kind == "item" then
    local id = tonumber(tostring(r.attrs["*item" .. n]):match("^item:(%d+)$"))
    ok(id and ITEMS[id], "the row's item isn't written as item:<number>: " .. tostring(r.attrs["*item" .. n]))
    local slot = r.attrs["target-slot"]
    table.insert(casts, ITEMS[id].name .. " on " .. (slot and ("slot " .. slot) or tostring(unit)))
    if (bag[id] or 0) < 1 then return end
    if ITEMS[id].weapon then
      -- Without a slot to aim at, the game waits for a click on a weapon.
      if slot ~= 16 or not mainHand then return end
      bag[id] = bag[id] - 1
      oil(30)
    else
      bag[id] = bag[id] - 1
      buff("player", ITEMS[id].buff or SPELLS[ITEMS[id].spell].name, nil, ITEMS[id].buffId)
    end
    fire("BAG_UPDATE_DELAYED")
    return
  end
  ok(r.attrs["target-slot"] == nil, "a spell row still aims at a weapon slot")
  if kind ~= "spell" or not name then table.insert(casts, "nothing"); return end
  table.insert(casts, name .. " on " .. tostring(unit))
  local s, u = byName(name), units[unit]
  if s and u and knownByName(name) and not u.far then
    if s.enchants then
      oil(30)
    elseif s.group then
      local done = {}
      for token, x in pairs(units) do if not done[x] and not x.far then done[x] = true; buff(token, name, nil, nil, "player") end end
    else
      buff(unit, name, nil, nil, "player")
    end
  end
end
function lastCast() return casts[#casts] end
-- The mouse goes over a row: the tooltip's lines.
local function over(r)
  if r.enabled == false and r.motionOff ~= true then return "" end
  if r.scripts.OnEnter then r.scripts.OnEnter(r) end
  if not GameTooltip.shown then return "" end
  local t = {}
  for _, l in ipairs(GameTooltip.lines) do t[#t + 1] = plain(l) end
  return list(t)
end
function hover(i) return over(rowIcon(i)) end
function hoverIcon(who, title) return over(iconFor(who, title)) end
function unhover(i) local r = rowIcon(i); if r.scripts.OnLeave then r.scripts.OnLeave(r) end end
-- What the open menu offers, top to bottom.
function menu()
  local t = {}
  if not panel().menu:IsShown() then return t end
  for _, item in ipairs(panel().menu.items) do
    if item:IsShown() then t[#t + 1] = plain(item:GetText()) end
  end
  return t
end
function choose(label)
  for _, item in ipairs(panel().menu.items) do
    if item:IsShown() and plain(item:GetText()) == label then item:Click() return end
  end
  error("no '" .. label .. "' in the menu: " .. list(menu()), 2)
end
function pick(dropdown, label) dropdown:Click(); choose(label) end
-- The settings window shows one page at a time: open the one with this title.
function page(title)
  local p = subpages[title]
  ok(p, "no page called " .. title .. ": " .. list(subOrder))
  for _, other in pairs(subpages) do if other ~= p and other.shown then other:Hide() end end
  p:Show()
  return p
end
local function pageRows(title)
  local p = subpages[title]
  ok(p and p:IsVisible(), "the " .. title .. " page isn't open")
  local t = {}
  for _, row in ipairs(p.rows) do if row.frame.shown then t[#t + 1] = row end end
  return t
end
-- The list on an open page, top to bottom: "[x] Name", with " [+]" when the
-- line's second box is ticked. Only the lines you can tick: class headings
-- and other classes' buffs are left out (catalog shows those).
function lines(title)
  local t = {}
  for _, row in ipairs(pageRows(title)) do
    if not (row.entry.heading or row.entry.locked) then
      t[#t + 1] = (row.tick.checked and "[x] " or "[ ] ") .. plain(row.name:GetText()) .. ((row.extra and row.extra.checked) and " [+]" or "")
    end
  end
  return list(t)
end
-- Everything on an open page: "# Priest" for a class heading, "- Name" for
-- another class's buff (its boxes can't be clicked), and "[x] Name THD" for
-- your own, with a letter for each role box that is ticked.
function catalog(title)
  local t = {}
  for _, row in ipairs(pageRows(title)) do
    local name = plain(row.name:GetText())
    if row.entry.heading then
      ok(not row.tick.shown and not row.icon.shown, "a heading has no box and no picture")
      t[#t + 1] = "# " .. name
    elseif row.entry.locked then
      ok(not row.tick.enabled, "another class's buff can be ticked")
      t[#t + 1] = "- " .. name
    else
      ok(row.tick.shown and row.tick.enabled, "your own buff can't be ticked")
      local words = (row.tick.checked and "[x] " or "[ ] ") .. name
      if row.roles then
        words = words .. " " .. (row.roles.TANK.checked and "T" or "-") .. (row.roles.HEALER.checked and "H" or "-") .. (row.roles.DAMAGER.checked and "D" or "-")
      end
      t[#t + 1] = words .. ((row.extra and row.extra.checked) and " [+]" or "")
    end
  end
  return list(t)
end
-- The player types in an open page's search box.
function search(title, text)
  local p = subpages[title]
  ok(p and p:IsVisible(), "the " .. title .. " page isn't open")
  local box = rawget(p, "search")
  ok(box and box.shown, "the " .. title .. " page has no search box")
  box:Type(text)
end
function roleLine(title, label, role) line(title, label).roles[role]:Click() end
function line(title, label)
  for _, row in ipairs(pageRows(title)) do
    if plain(row.name:GetText()) == label then return row end
  end
  error("no '" .. label .. "' on the " .. title .. " page: " .. lines(title), 3)
end
function tickLine(title, label) line(title, label).tick:Click() end
-- Everyone in the group has every priest buff but Fear Ward.
function wardless()
  allBuffed()
  local done = {}
  for token, u in pairs(units) do
    if not done[u] then
      done[u] = true
      unbuff(token, "Fear Ward")
    end
  end
  buff("player", "Fear Ward")
end
function extraLine(title, label) line(title, label).extra:Click() end
function removeLine(title, label) line(title, label).remove:Click() end
-- The list under the minimap button: "[x] Buffs for others | ...", "" when closed.
function quick()
  local t = {}
  if not (ShipshapeQuickList and ShipshapeQuickList.shown) then return "" end
  for _, row in ipairs(ShipshapeQuickList.rows) do
    t[#t + 1] = (row.check.shown and "[x] " or "[ ] ") .. row.label:GetText()
  end
  return list(t)
end
function flip(words)
  for _, row in ipairs(ShipshapeQuickList.rows) do
    if row.label:GetText() == words then row:Click() return end
  end
  error("no '" .. words .. "' in the list: " .. quick(), 2)
end
-- The mouse goes over the minimap button: the tooltip's lines.
function tip()
  ShipshapeMinimapButton.scripts.OnEnter(ShipshapeMinimapButton)
  local t = {}
  for _, l in ipairs(GameTooltip.lines) do t[#t + 1] = plain(l) end
  return list(t)
end
'''

SCENARIOS = {
# ---- the window -----------------------------------------------------------
"alone, a priest sees the buffs missing on themself": r'''
  priest()
  ok(rows() == "Power Word: Fortitude: you | Divine Spirit: you | Shadow Protection: you | Fear Ward: you | Inner Fire: you | Touch of Weakness: you", rows())
''',
"a row lists who is missing the buff, with how many": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR")
  join("party2", "Alice", "MAGE")
  buff("party1", "Shadow Protection"); buff("party1", "Fear Ward"); buff("party1", "Divine Spirit")
  buff("party2", "Shadow Protection"); buff("party2", "Fear Ward"); buff("party2", "Divine Spirit")
  ok(rows() == "Power Word: Fortitude 2: Bob, Alice", rows())
  unbuff("player", "Power Word: Fortitude")
  ok(rows() == "Power Word: Fortitude 3: you, Bob, Alice", rows())
''',
"the window is gone when nobody is missing anything": r'''
  priest()
  allBuffed()
  ok(rows() == "" and not ShipshapeWindow.shown, "nothing to do, nothing on screen: " .. rows())
  unbuff("player", "Inner Fire")
  ok(rows() == "Inner Fire: you", rows())
  buff("player", "Inner Fire")
  ok(rows() == "" and not ShipshapeWindow.shown, "and it goes again")
''',
"a click casts on the next person missing it, until the row is gone": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "MAGE")
  for _, u in ipairs({ "party1", "party2" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Divine Spirit") end
  ok(rows() == "Power Word: Fortitude 2: Bob, Alice", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on party1", lastCast())
  ok(rows() == "Power Word: Fortitude 1: Alice", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on party2", lastCast())
  ok(rows() == "", "everyone has it: " .. rows())
''',
"a right click casts the group version": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "MAGE")
  for _, u in ipairs({ "party1", "party2" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Divine Spirit") end
  ok(rows() == "Power Word: Fortitude 2: Bob, Alice", rows())
  click(1, "RightButton")
  ok(lastCast() == "Prayer of Fortitude on party1", lastCast())
  ok(rows() == "", "the prayer counts as Fortitude for everyone: " .. rows())
''',
"without the group version a right click does nothing": r'''
  priest()
  allBuffed()
  unbuff("player", "Divine Spirit")
  ok(rows() == "Divine Spirit: you", rows())
  click(1, "RightButton")
  ok(lastCast() == "nothing", "Prayer of Spirit isn't learned: " .. lastCast())
  click(1)
  ok(lastCast() == "Divine Spirit on player", lastCast())
''',
"a buff you haven't learned has no row": r'''
  me("PRIEST")
  learn(1243, 588)
  login()
  ok(rows() == "Power Word: Fortitude: you | Inner Fire: you", rows())
''',
"learning a buff adds its row": r'''
  me("PRIEST")
  learn(1243)
  login()
  ok(rows() == "Power Word: Fortitude: you", rows())
  learn(588)
  fire("SPELLS_CHANGED")
  ok(rows() == "Power Word: Fortitude: you | Inner Fire: you", rows())
''',
"any rank of a buff counts as knowing it": r'''
  me("PRIEST")
  learn(10938)
  login()
  ok(rows() == "Power Word: Fortitude: you", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on player", "cast by name, so the game picks the rank: " .. lastCast())
''',
"a game in another language finds the buffs by their numbers": r'''
  for _, s in pairs(SPELLS) do s.name = "DE " .. s.name end
  priest()
  ok(rows() == "DE Power Word: Fortitude: you | DE Divine Spirit: you | DE Shadow Protection: you | DE Fear Ward: you | DE Inner Fire: you | DE Touch of Weakness: you", rows())
  click(1, "RightButton")
  ok(lastCast() == "DE Prayer of Fortitude on player", lastCast())
  ok(not rows():find("Fortitude", 1, true), "and knows the prayer's buff by the game's name for it: " .. rows())
''',
"Divine Spirit is asked for on everyone, warriors and rogues too": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR"); join("party2", "Rita", "ROGUE"); join("party3", "Alice", "MAGE")
  for _, u in ipairs({ "party1", "party2", "party3" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Power Word: Fortitude") end
  ok(rows() == "Divine Spirit 3: Bob, Rita, Alice", rows())
''',
"buffs for yourself are never asked for on others": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "PRIEST")
  for _, n in ipairs({ "Power Word: Fortitude", "Divine Spirit", "Shadow Protection", "Fear Ward" }) do buff("party1", n) end
  ok(rows() == "", "Bob's Inner Fire is Bob's business: " .. rows())
''',
"the dead and the offline are left out": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR", { dead = true })
  join("party2", "Alice", "MAGE", { offline = true })
  join("party3", "Carl", "HUNTER")
  ok(rows() == "Power Word: Fortitude 1: Carl | Divine Spirit 1: Carl | Shadow Protection 1: Carl | Fear Ward 1: Carl", rows())
''',
"someone out of range is listed, but the click goes to someone in range": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true })
  join("party2", "Alice", "MAGE")
  for _, u in ipairs({ "party1", "party2" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Divine Spirit") end
  ok(rows() == "Power Word: Fortitude 2: Bob, Alice", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on party2", "Alice is the one in reach: " .. lastCast())
  ok(rows() == "Power Word: Fortitude 1: Bob", rows())
  click(1)
  ok(lastCast() == "nothing: the button is switched off", "only Bob is left, and he is too far to click: " .. lastCast())
''',
"someone walking into range is picked up without any event": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true })
  join("party2", "Alice", "MAGE", { far = true })
  for _, u in ipairs({ "party1", "party2" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Divine Spirit") end
  ok(blocks() == "Bob: Power Word: Fortitude (far) | Alice: Power Word: Fortitude (far)", "nobody in reach: " .. blocks())
  units.party2.far = false
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude (far) | Alice: Power Word: Fortitude", "Alice came close: " .. blocks())
  clickIcon("Bob", "Power Word: Fortitude")
  ok(lastCast() == "nothing: the button is switched off", "a faint icon takes no click: " .. tostring(lastCast()))
  ok(blocks() == "Bob: Power Word: Fortitude (far) | Alice: Power Word: Fortitude", blocks())
''',
"more than three names are counted, not listed": r'''
  priest()
  allBuffed()
  for i, n in ipairs({ "Bob", "Alice", "Carl", "Dora" }) do
    join("party" .. i, n, "MAGE")
    buff("party" .. i, "Shadow Protection"); buff("party" .. i, "Fear Ward"); buff("party" .. i, "Divine Spirit")
  end
  ok(rows() == "Power Word: Fortitude 4: Bob, Alice, Carl +1", rows())
''',
"a buff about to run out counts as missing": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "MAGE")
  for _, n in ipairs({ "Divine Spirit", "Shadow Protection", "Fear Ward" }) do buff("party1", n) end
  buff("party1", "Power Word: Fortitude", 1.5)
  ok(rows() == "Power Word: Fortitude 1: Bob", "a minute and a half left, under the two minutes: " .. rows())
  buff("party1", "Power Word: Fortitude", 5)
  ok(rows() == "", "five minutes is plenty: " .. rows())
''',
"a buff running down is noticed without any event": r'''
  priest()
  allBuffed()
  buff("player", "Power Word: Fortitude", 3)
  ok(rows() == "", rows())
  advance(70)
  ok(rows() == "Power Word: Fortitude: you", "under two minutes now: " .. rows())
''',
"a short buff isn't nagged about for its whole life": r'''
  priest()
  allBuffed()
  ok(rows() == "", "Touch of Weakness lasts two minutes and is fresh: " .. rows())
  buff("player", "Touch of Weakness", 0.4)
  ok(rows() == "Touch of Weakness: you", "its last quarter: " .. rows())
''',
"running out can be switched off": r'''
  priest({ minutes = 0 })
  allBuffed()
  buff("player", "Power Word: Fortitude", 0.2)
  ok(rows() == "", "only a missing buff counts: " .. rows())
  unbuff("player", "Power Word: Fortitude")
  ok(rows() == "Power Word: Fortitude: you", rows())
''',
"pets count only when you say so": r'''
  priest()
  allBuffed()
  join("party1", "Carl", "HUNTER")
  for _, n in ipairs({ "Power Word: Fortitude", "Divine Spirit", "Shadow Protection", "Fear Ward" }) do buff("party1", n) end
  join("partypet1", "Fang", "WARRIOR")
  buff("partypet1", "Shadow Protection"); buff("partypet1", "Fear Ward"); buff("partypet1", "Divine Spirit")
  ok(rows() == "", "pets are off to start with: " .. rows())
  panel().pets:Click()
  ok(ShipshapeDB.pets == true, "saved")
  ok(rows() == "Power Word: Fortitude 1: Fang", rows())
''',
"in a raid everyone is counted, and you only once": r'''
  priest()
  allBuffed()
  raidUp()
  join("raid2", "Bob", "WARRIOR"); join("raid3", "Alice", "MAGE")
  for _, u in ipairs({ "raid2", "raid3" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Divine Spirit") end
  unbuff("player", "Power Word: Fortitude")
  ok(rows() == "Power Word: Fortitude 3: you, Bob, Alice", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on player", lastCast())
''',
"someone leaving the group leaves the row": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "MAGE")
  ok(rows():find("Bob", 1, true), rows())
  leave("party1")
  ok(rows() == "", rows())
''',
"a dead priest has nothing to cast": r'''
  priest()
  ok(rows() ~= "", "alive: rows")
  units.player.dead = true
  fire("PLAYER_DEAD")
  ok(rows() == "" and not ShipshapeWindow.shown, "dead: " .. rows())
  units.player.dead = false
  fire("PLAYER_UNGHOST")
  ok(rows() ~= "", "back")
''',
"a class with no buffs has no buff pages, and no errors": r'''
  me("ROGUE")
  login()
  ok(rows() == "", rows())
  join("party1", "Bob", "MAGE")
  ok(rows() == "" and printed() == "", "quiet: " .. printed())
  ok(list(subOrder) == "Weapon oils and stones | Elixirs and flasks | Protection potions | Scrolls | Buff food | Other items", list(subOrder))
  me("WARRIOR")
  login()
  ok(subOrder[1] == "Buffs for yourself" and subOrder[2] == "Weapon oils and stones", "a warrior has a buff for himself only: " .. list(subOrder))
  priest()
  ok(list(subOrder) == "Buffs for others | Buffs for yourself | Weapon oils and stones | Elixirs and flasks | Protection potions | Scrolls | Buff food | Other items", list(subOrder))
''',
"buffs on someone who isn't in your group are not read": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "MAGE")
  rows()
  local before = auraReads
  units.target = { name = "Stranger", class = "MAGE", auras = {} }
  fire("UNIT_AURA", "target")
  fire("UNIT_AURA", "nameplate3")
  advance(1)
  ok(auraReads == before, "a stranger's buffs changed: nothing to look at")
  fire("UNIT_AURA", "party1")
  advance(1)
  ok(auraReads > before, "a group member's did")
''',
"a burst of buff changes is looked at once": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "MAGE")
  rows()
  local before = auraReads
  for i = 1, 20 do fire("UNIT_AURA", "party1") end
  advance(1)
  local once = auraReads - before
  before = auraReads
  fire("UNIT_AURA", "party1")
  advance(1)
  ok(auraReads - before == once, "twenty changes cost the same as one: " .. once .. " and " .. (auraReads - before))
''',

# ---- where it shows -------------------------------------------------------
"version 0.1.0's 'in a group' choice carries over to every category": r'''
  priest({ where = "group" })
  ok(rows() == "", "alone: " .. rows())
  join("party1", "Bob", "MAGE")
  ok(rows() ~= "", "in a group")
  leave("party1"); grouped = false; fire("GROUP_ROSTER_UPDATE")
  ok(rows() == "", "alone again: " .. rows())
  local p = page("Buffs for others")
  ok(p.solo.checked == false and p.party.checked == true and p.raid.checked == true, "the boxes say so")
  ok(page("Buff food").solo.checked == false, "on every page")
  page("Buffs for others").solo:Click()
  ok(rows():find("Fortitude", 1, true), "and alone can be ticked again: " .. rows())
''',
"version 0.1.0's 'in a dungeon or raid' choice carries over to every category": r'''
  priest({ where = "instance" })
  join("party1", "Bob", "MAGE")
  ok(rows() == "", "outside: " .. rows())
  enter("party")
  ok(rows() ~= "", "in a dungeon")
  enter("none")
  ok(rows() == "", "outside again: " .. rows())
  enter("raid")
  ok(rows() ~= "", "in a raid")
  enter("pvp")
  ok(rows() == "", "a battleground is neither: " .. rows())
  ok(page("Buffs for others").instance.checked == true and page("Buffs for yourself").instance.checked == true, "the boxes say so")
''',

# ---- only in a dungeon ----------------------------------------------------
"a buff can be kept for dungeons and raids": r'''
  priest()
  allBuffed()
  unbuff("player", "Fear Ward"); unbuff("player", "Inner Fire")
  page("Buffs for others")
  ok(lines("Buffs for others") == "[x] Power Word: Fortitude | [x] Divine Spirit | [x] Shadow Protection | [x] Fear Ward", "not to start with: " .. lines("Buffs for others"))
  extraLine("Buffs for others", "Fear Ward")
  ok(ShipshapeCharDB.dungeon.fear == true, "saved")
  ok(rows() == "Inner Fire: you", "Fear Ward waits for a dungeon: " .. rows())
  enter("party")
  ok(rows() == "Fear Ward: you | Inner Fire: you", rows())
  enter("none")
  ok(rows() == "Inner Fire: you", rows())
  priest(ShipshapeDB, ShipshapeCharDB)
  page("Buffs for others")
  ok(lines("Buffs for others") == "[x] Power Word: Fortitude | [x] Divine Spirit | [x] Shadow Protection | [x] Fear Ward [+]", "remembered: " .. lines("Buffs for others"))
  extraLine("Buffs for others", "Fear Ward")
  ok(ShipshapeCharDB.dungeon.fear == nil and rows():find("Fear Ward", 1, true), "and unticked again: " .. rows())
''',

# ---- items ----------------------------------------------------------------
"an elixir in your bags is asked for in a dungeon, and a click uses it": r'''
  priest()
  allBuffed()
  have(13452, 2)
  ok(rows() == "", "items wait for a dungeon or raid: " .. rows())
  enter("party")
  ok(rows() == "Elixir of the Mongoose: you", rows())
  click(1)
  ok(lastCast() == "Elixir of the Mongoose on player", lastCast())
  ok(bag[13452] == 1, "one used")
  ok(rows() == "", "the buff is on: " .. rows())
  unbuff("player", "Elixir of the Mongoose")
  ok(rows() == "Elixir of the Mongoose: you", "and it asks again when it's gone: " .. rows())
''',
"an item's buff is known by what the item casts, not by the item's name": r'''
  priest()
  allBuffed()
  have(3825, 1)
  enter("party")
  ok(rows() == "Elixir of Fortitude: you", rows())
  buff("player", "Health II")
  ok(rows() == "", "Health II is the elixir's buff: " .. rows())
''',
"a scroll isn't asked for while a buff on you gives as much": r'''
  priest()
  allBuffed()
  have(4419, 1)
  enter("party")
  ok(rows() == "Scroll 13: you", rows())
  buff("player", "Arcane Intellect", nil, 10157)
  ok(rows() == "", "Arcane Intellect gives 31, the scroll 12: " .. rows())
  buff("player", "Arcane Intellect", nil, 1459)
  ok(rows() == "Scroll 13: you", "rank 1 gives 2: " .. rows())
  buff("player", "Arcane Intellect", 1, 10157)
  ok(rows() == "Scroll 13: you", "about to run out: " .. rows())
  join("party1", "Bob", "MAGE")
  unbuff("player", "Arcane Intellect")
  local u = units.player
  table.insert(u.auras, { name = "Arcane Intellect", id = 10157, dur = 1800, ends = now + 1800, by = "party1" })
  fire("UNIT_AURA", "player")
  ok(not rows():find("Scroll 13", 1, true), "cast by someone else counts too: " .. rows())
''',
"an item is only left out when everything it gives is matched": r'''
  ITEMS[6662] = { name = "Elixir of Giant Growth", spell = 8212, sub = 2 }
  priest()
  allBuffed()
  have(13452, 1); have(6662, 1)
  enter("party")
  ok(rows() == "Elixir of Giant Growth: you | Elixir of the Mongoose: you", rows())
  buff("player", "Greater Agility")
  buff("player", "Mark of the Wild")
  ok(rows() == "Elixir of Giant Growth: you | Elixir of the Mongoose: you",
     "the mongoose's crit and the giant's size aren't matched: " .. rows())
  buff("player", "Elixir of the Mongoose")
  ok(rows() == "Elixir of Giant Growth: you", rows())
''',
"food isn't asked for while a buff on you gives as much as its own": r'''
  priest()
  allBuffed()
  have(13928, 1)
  enter("party")
  ok(rows() == "Grilled Squid: you", rows())
  buff("player", "Food")
  ok(rows() == "Grilled Squid: you", "eating isn't a buff that matches: " .. rows())
  buff("player", "Greater Agility")
  ok(rows() == "", "25 Agility is more than the squid's 10: " .. rows())
''',
"Forever: how much Well Fed gives is read from the buff": r'''
  forever()
  priest()
  allBuffed()
  have(4419, 1)
  enter("party")
  ok(rows() == "Scroll 13: you", rows())
  buff("player", "Well Fed", nil, 1248421)
  ok(rows() == "Scroll 13: you", "the game didn't say how much: " .. rows())
  auraPoints("player", "Well Fed", { 20 })
  ok(rows() == "", "20 Intellect: " .. rows())
  auraPoints("player", "Well Fed", { 5 })
  ok(rows() == "Scroll 13: you", "5 Intellect: " .. rows())
  secretPoints = true
  auraPoints("player", "Well Fed", { 20 })
  ok(rows() == "Scroll 13: you", "hidden numbers match nothing: " .. rows())
''',
"debug says which item a buff on you matches": r'''
  priest()
  allBuffed()
  have(4419, 1); have(13452, 1)
  enter("party")
  cmd("debug")
  out = {}
  buff("player", "Arcane Intellect", nil, 10157)
  advance(4)
  local o = printed()
  ok(o:find("Elixir of the Mongoose: you; a buff on you gives as much: Scroll 13 (Arcane Intellect)", 1, true), o)
''',
"the real list matches scrolls and food in both games": r'''
  BUFFS_SRC = REAL_BUFFS_SRC
  for _, game in ipairs({ "classic", "forever" }) do
    if game == "forever" then forever() end
    priest()
    allBuffed()
    have(4419, 1)
    enter("party")
    ok(rows() == "Scroll 13: you", game .. ": " .. rows())
    buff("player", "Arcane Intellect", nil, 10157)
    ok(rows() == "", game .. ": " .. rows())
    unbuff("player", "Arcane Intellect")
    if game == "forever" then
      buff("player", "Well Fed", nil, 1248421)
      auraPoints("player", "Well Fed", { 12 })
      ok(rows() == "", "Forever's Intellect food: " .. rows())
    end
  end
''',
"an item's buff about to run out is asked for again": r'''
  priest()
  allBuffed()
  have(13452, 2)
  enter("party")
  buff("player", "Elixir of the Mongoose", 30)
  ok(rows() == "", rows())
  buff("player", "Elixir of the Mongoose", 1)
  ok(rows() == "Elixir of the Mongoose: you", rows())
''',
"an item is used on you, whoever the row was aimed at before": r'''
  priest()
  allBuffed()
  have(13452, 1)
  enter("party")
  buff("player", "Elixir of the Mongoose")
  join("party1", "Bob", "MAGE")
  for _, n in ipairs({ "Divine Spirit", "Shadow Protection", "Fear Ward" }) do buff("party1", n) end
  ok(rows() == "Power Word: Fortitude 1: Bob", rows())
  buff("party1", "Power Word: Fortitude")
  unbuff("player", "Elixir of the Mongoose")
  ok(rows() == "Elixir of the Mongoose: you", rows())
  click(1)
  ok(lastCast() == "Elixir of the Mongoose on player", lastCast())
''',
"an item you have none of has no row": r'''
  priest()
  allBuffed()
  enter("party")
  ok(rows() == "", "none in the bags: " .. rows())
  have(13452, 1)
  ok(rows() == "Elixir of the Mongoose: you", rows())
  click(1)
  unbuff("player", "Elixir of the Mongoose")
  ok(rows() == "", "the last one is used: " .. rows())
''',
"weapon oil goes on your weapon": r'''
  priest()
  allBuffed()
  have(20749, 3)
  enter("party")
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
  click(1)
  ok(lastCast() == "Brilliant Wizard Oil on slot 16", lastCast())
  ok(rows() == "" and bag[20749] == 2, "oiled: " .. rows())
  oil(1)
  ok(rows() == "Brilliant Wizard Oil: your weapon", "about to wear off: " .. rows())
  oil(nil)
  mainHand = nil
  fire("UNIT_INVENTORY_CHANGED", "player")
  ok(rows() == "", "no weapon in hand, nothing to oil: " .. rows())
''',
"weapon oil wearing off is noticed without any event": r'''
  priest()
  allBuffed()
  have(20749, 3)
  enter("party")
  enchant = now + 180
  ok(rows() == "", rows())
  advance(90)
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
''',
"an item you add can be asked for everywhere, and told it goes on a weapon": r'''
  priest()
  allBuffed()
  have(9102, 2)
  local o = cmd("add " .. link(9102))
  ok(o:find("[Odd Stone]", 1, true) and o:find("Other items", 1, true), o)
  local p = page("Other items")
  ok(lines("Other items") == "[x] Odd Stone", "it didn't know this one is for a weapon: " .. lines("Other items"))
  ok(rows() == "" and p.instance.checked == true, "only in a dungeon or raid to start with: " .. rows())
  p.instance:Click()
  ok(rows() == "Odd Stone: you", "everywhere now: " .. rows())
  click(1)
  ok(rows() == "Odd Stone: you", "used like a potion it does nothing: " .. rows())
  extraLine("Other items", "Odd Stone")
  ok(lines("Other items") == "[x] Odd Stone [+]", lines("Other items"))
  ok(rows() == "Odd Stone: your weapon", rows())
  click(1)
  ok(lastCast() == "Odd Stone on slot 16" and rows() == "", lastCast() .. " / " .. rows())
  oil(nil)
  tickLine("Other items", "Odd Stone")
  ok(rows() == "" and ShipshapeCharDB.cats.other.picks[9102] == false, "unticked, it isn't asked for: " .. rows())
  priest(ShipshapeDB, ShipshapeCharDB)
  page("Other items")
  ok(lines("Other items") == "[ ] Odd Stone [+]", "kept for this character: " .. lines("Other items"))
''',
"an item is added by dropping it on the Other items page": r'''
  priest()
  local p = page("Other items")
  ok(lines("Other items") == "" and p.range:GetText() == "Nothing added yet.", lines("Other items") .. " / " .. p.range:GetText())
  carry(9001)
  p.drop:Click()
  ok(lines("Other items") == "[x] Elixir number 1" and p.range:GetText() == "1 to 1 of 1", lines("Other items") .. " / " .. p.range:GetText())
  ok(cursor == nil, "the item is put back")
  out = {}
  p.drop:Click()
  ok(printed():find("pick up an item", 1, true), "nothing on the mouse: " .. printed())
  cursor = { "spell", 5 }
  out = {}
  p.drop:Click()
  ok(printed():find("pick up an item", 1, true) and lines("Other items") == "[x] Elixir number 1", printed())
  carry(9002)
  p.drop.scripts.OnReceiveDrag(p.drop)
  ok(lines("Other items") == "[x] Elixir number 1 | [x] Elixir number 2", "let go of on the button: " .. lines("Other items"))
''',
"an item is removed from the page or by command": r'''
  priest()
  cmd("add " .. link(9001)); cmd("add " .. link(9101))
  page("Other items")
  ok(lines("Other items") == "[x] Elixir number 1 | [x] Strange Oil [+]", lines("Other items"))
  tickLine("Other items", "Elixir number 1")
  removeLine("Other items", "Elixir number 1")
  ok(lines("Other items") == "[x] Strange Oil [+]", lines("Other items"))
  ok(ShipshapeCharDB.cats.other.picks[9001] == nil, "its tick goes with it")
  local o = cmd("remove " .. link(9101))
  ok(o:find("[Strange Oil]", 1, true) and lines("Other items") == "", o .. " / " .. lines("Other items"))
  o = cmd("remove " .. link(9101))
  ok(o:find("isn't on your list", 1, true), o)
''',
"what can't be added says why": r'''
  priest()
  local o = cmd("add")
  ok(o:find("shift-click", 1, true), "no item given: " .. o)
  o = cmd("add " .. link(2589))
  ok(o:find("can't be used", 1, true) and #ShipshapeCharDB.items == 0, o)
  o = cmd("add " .. link(13452))
  ok(o:find("already knows", 1, true) and o:find("Elixirs and flasks", 1, true) and #ShipshapeCharDB.items == 0, "one of its own: " .. o)
  cmd("add " .. link(9001))
  o = cmd("add " .. link(9001))
  ok(o:find("already on your list", 1, true) and #ShipshapeCharDB.items == 1, o)
  for i = 2, 8 do cmd("add " .. link(9000 + i)) end
  ok(#ShipshapeCharDB.items == 8, "eight fit: " .. #ShipshapeCharDB.items)
  o = cmd("add " .. link(9009))
  ok(o:find("8 items", 1, true) and #ShipshapeCharDB.items == 8, o)
''',
"/shipshape add with no item lists yours": r'''
  priest()
  local o = cmd("add")
  ok(o:find("nothing added yet", 1, true) and o:find("its own lists", 1, true), o)
  cmd("add " .. link(9001)); cmd("add " .. link(9101))
  o = cmd("add")
  ok(o:find("[Elixir number 1]", 1, true) and o:find("[Strange Oil], on your weapon", 1, true), o)
''',
"an item the game hasn't loaded yet gets its row once it has": r'''
  me("PRIEST")
  learn(1244)
  unloaded[13452], unloaded[9001] = true, true
  bag[13452], bag[9001] = 1, 1
  inInstance, instanceType = true, "party"
  login(nil, { items = { { id = 9001, dungeon = true } } })
  buff("player", "Power Word: Fortitude")
  ok(rows() == "", "nothing known about them yet: " .. rows())
  ok(#asked == 2 and list(asked):find("13452", 1, true) and list(asked):find("9001", 1, true), "the game is asked for both: " .. list(asked))
  advance(10)
  ok(#asked == 2, "and only once: " .. list(asked))
  arrive(13452)
  ok(rows() == "Elixir of the Mongoose: you", rows())
  arrive(9001)
  ok(rows() == "Elixir of the Mongoose: you | Elixir number 1: you", rows())
''',
"the tooltip for an item says how many are left": r'''
  priest()
  allBuffed()
  have(20749, 3); have(13452, 1)
  bag2[13452] = 2
  enter("party")
  oil(1)
  ok(rows() == "Brilliant Wizard Oil: your weapon | Elixir of the Mongoose: you", rows())
  ok(hover(1) == "Brilliant Wizard Oil | your weapon (1 min left) | 3 in your bags | Click: use it on your weapon", hover(1))
  ok(hover(2) == "Elixir of the Mongoose | you | 3 in your bags | Click: use it", "counted over both bags: " .. hover(2))
''',
"a row turned from an item into a spell forgets the item": r'''
  priest()
  allBuffed()
  have(20749, 3)
  enter("party")
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
  unbuff("player", "Inner Fire")
  ok(rows() == "Inner Fire: you | Brilliant Wizard Oil: your weapon", rows())
  click(1)
  ok(lastCast() == "Inner Fire on player", lastCast())
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
  click(1)
  ok(lastCast() == "Brilliant Wizard Oil on slot 16", lastCast())
''',
"an item added in a fight shows up after it": r'''
  priest({ hideInFight = false })
  allBuffed()
  have(9001, 1)
  enter("party")
  fight()
  local o = cmd("add " .. link(9001))
  ok(o:find("when the fight ends", 1, true), o)
  ok(rows() == "" and #violations == 0, rows() .. table.concat(violations, "; "))
  peace()
  ok(rows() == "Elixir number 1: you", rows())
''',
"a saved item list that makes no sense is tidied": r'''
  priest(nil, { items = { "oil", { id = "x" }, { id = 9001, weapon = "yes", dungeon = 0 }, { id = 9001 }, { id = 9101, weapon = true, dungeon = true } } })
  page("Other items")
  ok(lines("Other items") == "[x] Elixir number 1 | [x] Strange Oil [+]", lines("Other items"))
  allBuffed()
  have(9001, 1)
  enter("party")
  ok(rows() == "Elixir number 1: you", "and the elixir isn't taken for a weapon oil: " .. rows())
''',
"Forever: a weapon's enchant is read the new way": r'''
  forever()
  priest()
  allBuffed()
  have(20749, 2)
  enter("party")
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
  click(1)
  ok(rows() == "", "oiled: " .. rows())
  oil(1)
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
''',
"a class with no buffs still gets its items": r'''
  me("ROGUE")
  login()
  have(18262, 1); have(2892, 5)
  enter("party")
  ok(rows() == "Deadly Poison: your weapon | Elemental Sharpening Stone: your weapon", rows())
''',

# ---- fights ---------------------------------------------------------------
"the window is hidden in a fight and comes back after": r'''
  priest()
  ok(rows() ~= "", "before")
  fight()
  ok(rows() == "", "in a fight: " .. rows())
  peace()
  ok(rows() ~= "", "after")
''',
"nothing protected is touched in a fight": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "MAGE")
  for _, n in ipairs({ "Divine Spirit", "Shadow Protection", "Fear Ward" }) do buff("party1", n) end
  ok(rows() == "Power Word: Fortitude 1: Bob", rows())
  fight()
  unbuff("player", "Inner Fire")
  join("party2", "Alice", "MAGE")
  fire("SPELLS_CHANGED")
  advance(10)
  ok(#violations == 0, "left alone in the fight: " .. table.concat(violations, "; "))
  peace()
  ok(rows() == "Power Word: Fortitude 2: Bob, Alice | Divine Spirit 1: Alice | Shadow Protection 1: Alice | Fear Ward 1: Alice | Inner Fire: you", rows())
''',
"it can stay on screen in a fight, frozen": r'''
  priest({ hideInFight = false })
  allBuffed()
  join("party1", "Bob", "MAGE")
  for _, n in ipairs({ "Divine Spirit", "Shadow Protection", "Fear Ward" }) do buff("party1", n) end
  ok(rows() == "Power Word: Fortitude 1: Bob", rows())
  fight()
  unbuff("player", "Inner Fire")
  ok(rows() == "Power Word: Fortitude 1: Bob", "as it was when the fight began: " .. rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on party1", "and it still casts: " .. lastCast())
  peace()
  ok(rows() == "Inner Fire: you", rows())
''',
"the window is brought up to date as a fight starts": r'''
  priest({ hideInFight = false })
  allBuffed()
  rows()
  unbuff("player", "Inner Fire")
  fight()
  ok(rows() == "Inner Fire: you", "the buff dropped a blink before the fight: " .. rows())
''',
"hidden buff data in a fight changes nothing": r'''
  priest({ hideInFight = false })
  allBuffed()
  unbuff("player", "Inner Fire")
  ok(rows() == "Inner Fire: you", rows())
  secretAuras = true
  fire("UNIT_AURA", "player")
  ok(rows() == "Inner Fire: you", "what it can't read, it doesn't guess: " .. rows())
  ok(printed() == "", "and no errors: " .. printed())
  secretAuras = false
  buff("player", "Inner Fire")
  ok(rows() == "", rows())
''',
"logging in during a fight waits for it to end": r'''
  me("PRIEST")
  learn(1244, 588)
  fighting = true
  login()
  advance(5)
  ok(#violations == 0, table.concat(violations, "; "))
  ok(rows() == "", "nothing yet: " .. rows())
  peace()
  ok(rows() == "Power Word: Fortitude: you | Inner Fire: you", rows())
''',
"a setting changed in a fight takes effect after it": r'''
  priest({ hideInFight = false })
  ok(rows():find("Inner Fire", 1, true), rows())
  page("Buffs for yourself")
  fight()
  tickLine("Buffs for yourself", "Inner Fire")
  ok(printed():find("when the fight ends", 1, true), "it says it's waiting: " .. printed())
  ok(rows():find("Inner Fire", 1, true), "still there in the fight")
  peace()
  ok(not rows():find("Inner Fire", 1, true), "gone after: " .. rows())
''',
"hiding in a fight can be switched off and on": r'''
  priest()
  ok(drivers[ShipshapeHolder], "the game hides it in a fight")
  panel().fight:Click()
  ok(ShipshapeDB.hideInFight == false and not drivers[ShipshapeHolder], "not any more")
  fight()
  ok(rows() ~= "", "it stays")
  panel().fight:Click()
  ok(ShipshapeDB.hideInFight == true and not drivers[ShipshapeHolder], "ticked in a fight: it waits")
  peace()
  ok(drivers[ShipshapeHolder], "and takes effect after")
''',

# ---- the tooltip ----------------------------------------------------------
"hovering an icon says what it is, who it is for, and what a click does": r'''
  priest()
  ShipshapeDB.trainTip = false  -- the trainer's line has its own scenarios
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true }); join("party2", "Alice", "MAGE")
  for _, u in ipairs({ "party1", "party2" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Divine Spirit") end
  buff("party2", "Power Word: Fortitude", 1)
  rows()
  local tip = hoverIcon("Bob", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Bob (out of range) | 2 people are missing it | Come closer to cast it", tip)
  tip = hoverIcon("Alice", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Alice (1 min left) | 2 people are missing it | Click: cast on Alice | Right-click: Prayer of Fortitude", tip)
  unhover(1)
  ok(not GameTooltip.shown, "gone when the mouse leaves")
''',
"the tooltip for your own buff": r'''
  priest()
  ShipshapeDB.trainTip = false  -- the trainer's line has its own scenarios
  allBuffed()
  unbuff("player", "Inner Fire")
  rows()
  ok(hover(1) == "Inner Fire | you | Click: cast on you", hover(1))
''',

# ---- settings -------------------------------------------------------------
"each buff has a tick box, kept for this character": r'''
  priest()
  page("Buffs for others")
  ok(lines("Buffs for others") == "[x] Power Word: Fortitude | [x] Divine Spirit | [x] Shadow Protection | [x] Fear Ward", lines("Buffs for others"))
  tickLine("Buffs for others", "Shadow Protection")
  page("Buffs for yourself")
  ok(lines("Buffs for yourself") == "[x] Inner Fire | [x] Touch of Weakness | [x] Shadowguard (not learned)", lines("Buffs for yourself"))
  tickLine("Buffs for yourself", "Touch of Weakness")
  ok(rows() == "Power Word: Fortitude: you | Divine Spirit: you | Fear Ward: you | Inner Fire: you", rows())
  ok(ShipshapeCharDB.cats.others.picks.shadow == false and ShipshapeCharDB.cats.self.picks.touch == false, "saved")
  priest(ShipshapeDB, ShipshapeCharDB)
  page("Buffs for others")
  ok(lines("Buffs for others") == "[x] Power Word: Fortitude | [x] Divine Spirit | [ ] Shadow Protection | [x] Fear Ward", "remembered: " .. lines("Buffs for others"))
  ok(rows() == "Power Word: Fortitude: you | Divine Spirit: you | Fear Ward: you | Inner Fire: you", rows())
  tickLine("Buffs for others", "Shadow Protection")
  ok(rows():find("Shadow Protection", 1, true) and ShipshapeCharDB.cats.others.picks.shadow == true, "ticked again")
''',
"a buff you haven't learned says so on the page": r'''
  me("PRIEST")
  learn(1243)
  login()
  page("Buffs for others")
  ok(lines("Buffs for others") == "[x] Power Word: Fortitude | [x] Divine Spirit (not learned) | [x] Shadow Protection (not learned) | [x] Fear Ward (not learned)", lines("Buffs for others"))
  learn(6346)
  fire("SPELLS_CHANGED")
  advance(0.5)
  ok(lines("Buffs for others") == "[x] Power Word: Fortitude | [x] Divine Spirit (not learned) | [x] Shadow Protection (not learned) | [x] Fear Ward",
    "learned while the page is open: " .. lines("Buffs for others"))
''',
"the minutes before a buff counts as running out are a choice": r'''
  priest()
  allBuffed()
  buff("player", "Power Word: Fortitude", 4)
  panel():Show()
  ok(panel().minutes:GetText() == "2 minutes", panel().minutes:GetText())
  panel().minutes:Click()
  ok(list(menu()) == "Never | 1 minute | 2 minutes | 3 minutes | 5 minutes | 10 minutes", list(menu()))
  choose("5 minutes")
  ok(ShipshapeDB.minutes == 5, "saved")
  ok(rows() == "Power Word: Fortitude: you", "four minutes left is under five: " .. rows())
''',
"the size is a choice on the page": r'''
  priest()
  panel():Show()
  ok(panel().size:GetText() == "100%", panel().size:GetText())
  pick(panel().size, "125%")
  ok(ShipshapeDB.scale == 1.25 and ShipshapeHolder.scale == 1.25, "saved and applied")
  fight()
  pick(panel().size, "80%")
  ok(ShipshapeHolder.scale == 1.25 and printed():find("when the fight ends", 1, true), "not in a fight: " .. printed())
  peace()
  ok(ShipshapeHolder.scale == 0.8, "after it")
''',
"the window is moved from the settings page, and stays put": r'''
  priest()
  panel():Show()
  ok(not ShipshapeMover.shown, "no handle until asked")
  ok(panel().move:GetText() == "Move the window", panel().move:GetText())
  panel().move:Click()
  ok(ShipshapeMover.shown and panel().move:GetText() == "Done moving", "the handle shows")
  ShipshapeMover:Drag("TOPLEFT", 40, -60)
  panel().move:Click()
  ok(not ShipshapeMover.shown and panel().move:GetText() == "Move the window", "done")
  ok(ShipshapeDB.at[1] == "TOPLEFT" and ShipshapeDB.at[2] == 40 and ShipshapeDB.at[3] == -60, "saved")
  priest(ShipshapeDB)
  local point, _, _, x, y = ShipshapeMover:GetPoint()
  ok(point == "TOPLEFT" and x == 40 and y == -60, "put back there at login")
''',
"moving stops when a fight starts, and can't start in one": r'''
  priest()
  local o = cmd("move")
  ok(o:find("Drag", 1, true), o)
  ok(ShipshapeMover.shown and ShipshapeMover.mouse, "moving")
  fight()
  ok(not ShipshapeMover.shown and not ShipshapeMover.mouse, "the fight ended it")
  o = cmd("move")
  ok(o:find("fight", 1, true), o)
  ok(not ShipshapeMover.shown and #violations == 0, table.concat(violations, "; "))
''',
"the window can't be dragged unless you asked to move it": r'''
  priest()
  rows()
  ok(ShipshapeMover.mouse == false, "the handle takes no mouse")
  ok(ShipshapeWindow.scripts.OnDragStart == nil and ShipshapeHolder.scripts.OnDragStart == nil, "and the window has no drag of its own")
''',
"/shipshape opens the settings, after the fight if there is one": r'''
  priest()
  cmd("")
  ok(opened == 77, "opened")
  opened = nil
  fight()
  ok(cmd(""):find("fight", 1, true) and opened == nil, "not in a fight")
  peace()
  ok(opened == 77, "when it ends")
''',
"/shipshape help lists every command": r'''
  priest()
  local h = cmd("help")
  for _, c in ipairs({ "/shipshape  ", "/shipshape add", "/shipshape remove", "/shipshape move", "/shipshape minimap", "/shipshape debug" }) do ok(h:find(c, 1, true), "help lacks " .. c .. ": " .. h) end
''',
"an unknown command says so": r'''
  priest()
  local o = cmd("dance")
  ok(o:find("no command called dance", 1, true) and o:find("/shipshape help", 1, true), o)
''',
"/shipshape debug says what it found": r'''
  me("PRIEST")
  learn(1244, 21562, 588)
  login()
  join("party1", "Bob", "MAGE")
  have(13452, 1); have(2589, 4)
  page("Buffs for yourself").on:Click()
  local o = cmd("debug")
  ok(o:find("debug on", 1, true), o)
  ok(o:find("Priest.", 1, true) and o:find("Power Word: Fortitude", 1, true) and o:find("Prayer of Fortitude", 1, true), "the buffs it knows: " .. o)
  ok(o:find("Fear Ward: not learned", 1, true), "and those it doesn't: " .. o)
  ok(o:find("You are in a party, not inside a dungeon or raid", 1, true), "where you are: " .. o)
  ok(o:find("Asked for now: Buffs for others.", 1, true), "what is asked for: " .. o)
  ok(o:find("Buffs for yourself (switched off)", 1, true) and o:find(", Elixirs and flasks,", 1, true), "and what isn't: " .. o)
  ok(o:find("Elixir of the Mongoose (Elixirs and flasks)", 1, true) and not o:find("Linen Cloth", 1, true), "what it knows in the bags: " .. o)
  ok(o:find("Bob", 1, true), "who is missing what: " .. o)
  out = {}
  buff("party1", "Power Word: Fortitude")
  advance(1)
  ok(printed():find("Power Word: Fortitude", 1, true), "and says when that changes: " .. printed())
''',
"debug is saved, shown on the settings page, and says so at login": r'''
  priest()
  cmd("debug")
  ok(ShipshapeDB.debug == true, "saved")
  out = {}
  priest(ShipshapeDB)
  local o = printed()
  ok(o:find("debug is on", 1, true) and o:find("/shipshape debug", 1, true), o)
  ok(select(2, o:gsub("\n", "\n")) == 0, "one line at login: " .. o)
  panel():Show()
  ok(panel().debug.checked == true, "the box is ticked")
  ok(cmd("debug"):find("debug off"), "off")
  ok(panel().debug.checked == false, "the box follows the command")
  panel().debug:Click()
  ok(ShipshapeDB.debug == true, "and the command follows the box")
''',
"login prints nothing unless debug is on": r'''
  out = {}
  priest()
  rows()
  ok(printed() == "", printed())
  priest({ debug = "yes" })
  ok(ShipshapeDB.debug == false and printed() == "", "a debug value that isn't on or off counts as off")
''',
"saved settings that make no sense are put right": r'''
  priest({ where = "moon", minutes = "lots", scale = 40, at = "there", hideInFight = "maybe", pets = 3, minimap = "no" },
         { off = "all", dungeon = 5, cats = { others = "x", self = { on = "y", solo = 1, picks = { inner = "no", touch = false } }, food = { picks = 7 } } })
  ok(ShipshapeDB.minutes == 2 and ShipshapeDB.scale == 1, "defaults")
  ok(ShipshapeDB.hideInFight == true and ShipshapeDB.pets == false, "boxes")
  ok(type(ShipshapeDB.at) == "table" and ShipshapeDB.minimap.hide == false and ShipshapeDB.minimap.angle == 170, "tables")
  local c = ShipshapeCharDB.cats
  ok(c.others.on == true and c.others.instance == false and c.self.on == true and c.self.solo == true and c.elixir.instance == true, "categories")
  ok(c.self.picks.inner == nil and c.self.picks.touch == false and type(c.food.picks) == "table", "ticks")
  ok(ShipshapeCharDB.off == nil and type(ShipshapeCharDB.dungeon) == "table", "the old list is gone")
  ok(rows() == "Power Word: Fortitude: you | Divine Spirit: you | Shadow Protection: you | Fear Ward: you | Inner Fire: you", "and it works: " .. rows())
''',
"/shipshape says so if loading failed": r'''
  priest()
  events = {}
  assert(loadstring(ADDON_SRC, "Shipshape.lua"))("Shipshape")
  ok(cmd("move"):find("didn't finish loading"), cmd("move"))
''',
"a game missing the newer functions still loads": r'''
  me("PRIEST")
  learn(1244, 588)
  local info = C_Spell.GetSpellInfo
  GetSpellInfo = function(x) local i = info(x); if i then return i.name, nil, i.iconID end end
  IsPlayerSpell = C_SpellBook.IsSpellKnown
  C_Spell, C_SpellBook, issecretvalue = nil, nil, nil
  GetItemCount, GetItemSpell, GetItemInfoInstant = C_Item.GetItemCount, C_Item.GetItemSpell, C_Item.GetItemInfoInstant
  local nameOf, iconOf = C_Item.GetItemNameByID, C_Item.GetItemIconByID
  GetItemInfo = function(x) local n = nameOf(x); if n then return n, link(x), 1, 1, 1, "", "", 1, "", iconOf(x) end end
  C_Item = nil
  C_Container = nil
  login()
  bag[9001], bag[13454] = 1, 1
  cmd("add " .. link(9001))
  inInstance, instanceType = true, "party"
  fire("ZONE_CHANGED_NEW_AREA")
  ok(rows() == "Power Word: Fortitude: you | Inner Fire: you | Elixir number 1: you", "with no way to look in the bags, only what you added: " .. rows())
  ok(cmd("debug"):find("no way to look in your bags", 1, true), "and debug says so")
  cmd("debug")
  inInstance, instanceType = false, "none"
  fire("ZONE_CHANGED_NEW_AREA")
  ok(rows() == "Power Word: Fortitude: you | Inner Fire: you", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on player", lastCast())
''',
"Forever: buffs are found by name when their numbers differ": r'''
  tocVersion = 16001
  SPELLS = { [900001] = { name = "Power Word: Fortitude", dur = 3600 }, [900002] = { name = "Inner Fire", dur = 1800 },
             [900003] = { name = "Fear Ward", dur = 180 }, [900004] = { name = "Prayer of Fortitude", dur = 3600, group = true } }
  me("PRIEST")
  learn(900001, 900002, 900003, 900004)
  login()
  ok(rows() == "Power Word: Fortitude: you | Fear Ward: you | Inner Fire: you", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on player", lastCast())
  ok(rows() == "Fear Ward: you | Inner Fire: you", rows())
  unbuff("player", "Power Word: Fortitude")
  ok(rows() == "Power Word: Fortitude: you | Fear Ward: you | Inner Fire: you", rows())
  click(1, "RightButton")
  ok(lastCast() == "Prayer of Fortitude on player", lastCast())
  ok(rows() == "Fear Ward: you | Inner Fire: you", "the prayer's buff counts, by its name: " .. rows())
''',
# ---- when a category is asked for ---------------------------------------------
"each category says when it is asked for: alone, in a party, in a raid": r'''
  priest()
  ok(rows():find("Fortitude", 1, true) and rows():find("Inner Fire", 1, true), rows())
  local p = page("Buffs for others")
  ok(p.solo.checked and p.party.checked and p.raid.checked and not p.instance.checked, "buffs start out everywhere")
  p.solo:Click()
  ok(ShipshapeCharDB.cats.others.solo == false, "saved for this character")
  ok(rows() == "Inner Fire: you | Touch of Weakness: you", "alone, only your own buffs: " .. rows())
  join("party1", "Bob", "MAGE")
  ok(rows():find("Power Word: Fortitude 2: you, Bob", 1, true), "in a party: " .. rows())
  p.party:Click()
  ok(not rows():find("Fortitude", 1, true), "not in a party either now: " .. rows())
  leave("party1")
  raidUp(); join("raid2", "Bob", "MAGE")
  ok(rows():find("Power Word: Fortitude 2: you, Bob", 1, true), "in a raid: " .. rows())
  p.raid:Click()
  ok(rows() == "Inner Fire: you | Touch of Weakness: you", "nowhere: " .. rows())
  priest(ShipshapeDB, ShipshapeCharDB)
  p = page("Buffs for others")
  ok(not p.solo.checked and not p.party.checked and not p.raid.checked and p.on.checked, "remembered")
''',
"a category can be kept for dungeons and raids": r'''
  priest()
  local p = page("Buffs for yourself")
  p.instance:Click()
  ok(ShipshapeCharDB.cats.self.instance == true, "saved")
  ok(not rows():find("Inner Fire", 1, true) and rows():find("Fortitude", 1, true), "outside: " .. rows())
  enter("party")
  ok(rows():find("Inner Fire", 1, true), "in a dungeon: " .. rows())
  enter("pvp")
  ok(not rows():find("Inner Fire", 1, true), "a battleground is neither: " .. rows())
  enter("raid")
  ok(rows():find("Inner Fire", 1, true), "in a raid: " .. rows())
''',
"a category can be switched off, and then nobody else's buffs are read": r'''
  priest()
  join("party1", "Bob", "MAGE")
  rows()
  local before = auraReads
  fire("UNIT_AURA", "player")
  advance(0.2)
  local both = auraReads - before
  local p = page("Buffs for others")
  ok(p.on.checked == true, "on to start with")
  p.on:Click()
  ok(ShipshapeCharDB.cats.others.on == false, "saved")
  ok(rows() == "Inner Fire: you | Touch of Weakness: you", rows())
  before = auraReads
  fire("UNIT_AURA", "player")
  advance(0.2)
  ok(auraReads - before < both, "only your own buffs are looked at: " .. (auraReads - before) .. " against " .. both)
  before = auraReads
  fire("UNIT_AURA", "party1")
  advance(0.2)
  ok(auraReads == before, "and Bob's changing means nothing")
  p.on:Click()
  ok(rows():find("Bob", 1, true), "on again: " .. rows())
''',
"with every category off nothing is read at all": r'''
  priest()
  ShipshapeMinimapButton:Click()
  for _, title in ipairs(subOrder) do flip(title) end
  ok(rows() == "" and not ShipshapeWindow.shown, rows())
  local before = auraReads
  advance(10)
  ok(auraReads == before, "no buffs looked at")
''',
"items start out only inside a dungeon or raid, and that can be unticked": r'''
  priest()
  allBuffed()
  have(13452, 1)
  ok(rows() == "", rows())
  local p = page("Elixirs and flasks")
  ok(p.instance.checked == true and p.on.checked == true, "the box says so")
  p.instance:Click()
  ok(rows() == "Elixir of the Mongoose: you", "everywhere: " .. rows())
  p.solo:Click()
  ok(rows() == "", "but not alone: " .. rows())
  join("party1", "Bob", "MAGE")
  allBuffed()
  ok(rows() == "Elixir of the Mongoose: you", "in a party: " .. rows())
''',
"version 0.1.0's items keep where they were asked for": r'''
  priest(nil, { items = { { id = 9001, dungeon = false }, { id = 9002, dungeon = true } } })
  allBuffed()
  have(9001, 1)
  ok(rows() == "Elixir number 1: you", "one was asked for everywhere, so they still are: " .. rows())
  ok(page("Other items").instance.checked == false and page("Elixirs and flasks").instance.checked == true, "only the items you added")
  priest(ShipshapeDB, ShipshapeCharDB)
  ok(page("Other items").instance.checked == false, "and it stays that way")
  priest(nil, { items = { { id = 9001, dungeon = true } } })
  allBuffed()
  ok(rows() == "", "one that waited for a dungeon still does: " .. rows())
  enter("party")
  ok(rows() == "Elixir number 1: you", rows())
''',
"version 0.1.0's unticked buffs stay unticked": r'''
  priest(nil, { off = { shadow = true, touch = true } })
  ok(rows() == "Power Word: Fortitude: you | Divine Spirit: you | Fear Ward: you | Inner Fire: you", rows())
  ok(ShipshapeCharDB.off == nil and ShipshapeCharDB.cats.others.picks.shadow == false and ShipshapeCharDB.cats.self.picks.touch == false, "moved to the categories")
''',

# ---- Shipshape's own lists ----------------------------------------------------------
"what is in your bags from Shipshape's lists is asked for, by kind and then by name": r'''
  priest()
  allBuffed()
  have(13452, 1); have(3825, 1); have(20749, 1); have(18262, 1); have(13457, 1); have(10310, 1); have(12218, 1); have(2589, 3); have(9001, 1)
  enter("party")
  ok(rows() == "Brilliant Wizard Oil: your weapon | Elemental Sharpening Stone: your weapon | Elixir of Fortitude: you | Elixir of the Mongoose: you | Greater Fire Protection Potion: you | Scroll 24: you | Monster Omelet: you", rows())
''',
"an item can be unticked on its kind's page": r'''
  priest()
  allBuffed()
  have(13452, 1); have(3825, 1)
  enter("party")
  ok(rows() == "Elixir of Fortitude: you | Elixir of the Mongoose: you", rows())
  page("Elixirs and flasks")
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose | [x] Greater Arcane Elixir", "what the game has of the list, by name: " .. lines("Elixirs and flasks"))
  tickLine("Elixirs and flasks", "Elixir of Fortitude")
  ok(ShipshapeCharDB.cats.elixir.picks[3825] == false, "saved")
  ok(rows() == "Elixir of the Mongoose: you", rows())
  priest(ShipshapeDB, ShipshapeCharDB)
  allBuffed()
  page("Elixirs and flasks")
  ok(lines("Elixirs and flasks") == "[ ] Elixir of Fortitude | [x] Elixir of the Mongoose | [x] Greater Arcane Elixir", "remembered: " .. lines("Elixirs and flasks"))
  ok(rows() == "Elixir of the Mongoose: you", rows())
  tickLine("Elixirs and flasks", "Elixir of Fortitude")
  ok(rows() == "Elixir of Fortitude: you | Elixir of the Mongoose: you", "ticked again: " .. rows())
''',
"a page can tick or untick its whole list": r'''
  priest()
  allBuffed()
  have(13452, 1); have(3825, 1)
  enter("party")
  local p = page("Elixirs and flasks")
  p.none:Click()
  ok(lines("Elixirs and flasks") == "[ ] Elixir of Fortitude | [ ] Elixir of the Mongoose | [ ] Greater Arcane Elixir", lines("Elixirs and flasks"))
  ok(rows() == "", rows())
  p.all:Click()
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose | [x] Greater Arcane Elixir", lines("Elixirs and flasks"))
  ok(rows() == "Elixir of Fortitude: you | Elixir of the Mongoose: you", rows())
''',
"a long list is moved with two buttons and the mouse wheel": r'''
  priest()
  local p = page("Scrolls")
  ok(p.range:GetText() == "1 to 14 of 24", p.range:GetText())
  local l = lines("Scrolls")
  ok(l:find("[x] Scroll 01 |", 1, true) == 1 and l:find("Scroll 14", 1, true) and not l:find("Scroll 15", 1, true), l)
  ok(not p.up:IsEnabled() and p.down:IsEnabled(), "at the top")
  p.down:Click()
  ok(p.range:GetText() == "11 to 24 of 24", p.range:GetText())
  ok(p.up:IsEnabled() and not p.down:IsEnabled(), "at the bottom")
  p.scripts.OnMouseWheel(p, 1)
  ok(p.range:GetText() == "8 to 21 of 24", "the wheel moves three lines: " .. p.range:GetText())
  p.scripts.OnMouseWheel(p, -1)
  ok(p.range:GetText() == "11 to 24 of 24", "and back: " .. p.range:GetText())
  p.up:Click()
  ok(p.range:GetText() == "1 to 14 of 24", p.range:GetText())
  p.scripts.OnMouseWheel(p, 1)
  ok(p.range:GetText() == "1 to 14 of 24", "no further than the top: " .. p.range:GetText())
  p.down:Click()
  tickLine("Scrolls", "Scroll 24")
  ok(ShipshapeCharDB.cats.scroll.picks[10310] == false and ShipshapeCharDB.cats.scroll.picks[954] == nil, "a tick is for the line it is on")
  ok(lines("Scrolls"):find("[ ] Scroll 24", 1, true), lines("Scrolls"))
''',
"an item of the other game isn't on the list": r'''
  unloaded[13454] = true
  priest()
  page("Elixirs and flasks")
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose", lines("Elixirs and flasks"))
  ok(#asked == 1 and asked[1] == 13454, "only an item this game has is asked for: " .. list(asked))
  arrive(13454)
  advance(0.5)
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose | [x] Greater Arcane Elixir", "the open page takes it in: " .. lines("Elixirs and flasks"))
  forever()
  priest()
  page("Elixirs and flasks")
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose | [x] Elixir of Tomorrow | [x] Greater Arcane Elixir", "Forever has its own: " .. lines("Elixirs and flasks"))
''',
"an item you added in 0.1.0 that Shipshape now knows is asked for once": r'''
  priest(nil, { items = { { id = 20749, weapon = true, dungeon = true } } })
  allBuffed()
  have(20749, 2)
  enter("party")
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
  page("Other items")
  ok(lines("Other items") == "[x] Brilliant Wizard Oil [+]", "it stays where you put it: " .. lines("Other items"))
''',
"the bags are only looked through when a kind of item is asked for": r'''
  priest()
  have(13452, 1)
  advance(10)
  ok(bagReads == 0, "outside a dungeon no kind of item is asked for: " .. bagReads)
  enter("party")
  advance(1)
  ok(bagReads > 0, "inside one they are")
''',
"bags the game hides are not guessed at": r'''
  priest()
  allBuffed()
  have(13452, 1)
  enter("party")
  ok(rows() == "Elixir of the Mongoose: you", rows())
  secretBags = true
  fire("BAG_UPDATE_DELAYED")
  ok(rows() == "" and printed() == "", "nothing to go on, and no errors: " .. rows() .. printed())
''',

# ---- food ---------------------------------------------------------------------
"food is asked for while you have no food buff, whatever it is called": r'''
  priest()
  allBuffed()
  have(13928, 2); have(12218, 2); have(13930, 1)
  enter("party")
  ok(rows() == "Grilled Squid: you | Monster Omelet: you", "the filet gives nothing in Classic Era: " .. rows())
  click(1)
  ok(rows() == "", "the squid's buff isn't called Well Fed, and still counts: " .. rows())
  unbuff("player", "Increased Agility")
  ok(rows() == "Grilled Squid: you | Monster Omelet: you", rows())
  click(2)
  ok(rows() == "", "Well Fed, by its name: " .. rows())
  buff("player", "Well Fed", 1, 24799)
  ok(rows() == "Grilled Squid: you | Monster Omelet: you", "about to run out: " .. rows())
''',
"food is ticked by what it gives": r'''
  priest()
  allBuffed()
  have(13928, 2); have(12218, 1)
  enter("party")
  page("Buff food")
  local l = lines("Buff food")
  ok(l:find("[x] Stamina and Spirit (53 foods)", 1, true) == 1 and l:find("[x] Agility (1 food)", 1, true), l)
  ok(not l:find("Fishing", 1, true) and not l:find("Critical", 1, true), "only what food gives in this game: " .. l)
  tickLine("Buff food", "Agility (1 food)")
  ok(ShipshapeCharDB.cats.food.picks.agility == false, "saved by what it gives")
  ok(rows() == "Monster Omelet: you", rows())
  priest(ShipshapeDB, ShipshapeCharDB)
  allBuffed()
  ok(rows() == "Monster Omelet: you", "remembered: " .. rows())
''',
"Forever: the same food gives something else": r'''
  forever()
  priest()
  allBuffed()
  have(13928, 1); have(13930, 1)
  enter("party")
  ok(rows() == "Filet of Redgill: you | Grilled Squid: you", rows())
  page("Buff food")
  local l = lines("Buff food")
  ok(l:find("[x] Critical strike (3 foods)", 1, true) and l:find("[x] Fishing skill (6 foods)", 1, true), l)
  tickLine("Buff food", "Fishing skill (6 foods)")
  ok(rows() == "Grilled Squid: you", rows())
  tickLine("Buff food", "Critical strike (3 foods)")
  ok(rows() == "", "the squid gives critical strike here: " .. rows())
''',

# ---- other classes ----------------------------------------------------------------
"a mage is asked for one armor, the first that is ticked and learned": r'''
  me("MAGE")
  learn(1459, 6117, 7302, 168, 604)
  login()
  ok(rows() == "Arcane Intellect: you | Mage Armor: you", "one armor, and Dampen Magic starts unticked: " .. rows())
  buff("player", "Frost Armor")
  ok(rows() == "Arcane Intellect: you", "any ticked armor will do: " .. rows())
  unbuff("player", "Frost Armor")
  page("Buffs for yourself")
  ok(lines("Buffs for yourself") == "[x] Mage Armor | [x] Ice Armor | [x] Frost Armor", lines("Buffs for yourself"))
  tickLine("Buffs for yourself", "Mage Armor")
  ok(rows() == "Arcane Intellect: you | Ice Armor: you", "the next one: " .. rows())
  buff("player", "Mage Armor")
  ok(rows() == "Arcane Intellect: you | Ice Armor: you", "an armor you unticked doesn't count: " .. rows())
  page("Buffs for others")
  ok(lines("Buffs for others") == "[x] Arcane Intellect | [ ] Dampen Magic | [ ] Amplify Magic (not learned)", lines("Buffs for others"))
  tickLine("Buffs for others", "Dampen Magic")
  ok(rows() == "Arcane Intellect: you | Dampen Magic: you | Ice Armor: you", rows())
  known = {}
  me("MAGE")
  learn(168)
  login()
  ok(rows() == "Frost Armor: you", "a young mage has only Frost Armor: " .. rows())
''',
"a mage's group buff is on the right click": r'''
  me("MAGE")
  learn(1459, 23028)
  login()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "PRIEST")
  ok(rows() == "Arcane Intellect 3: you, Bob, Alice", "the warrior is asked for too: " .. rows())
  click(1, "RightButton")
  ok(lastCast() == "Arcane Brilliance on player" and rows() == "", lastCast() .. " / " .. rows())
''',
"a paladin gives each person one blessing": r'''
  me("PALADIN")
  learn(19740, 19742, 20217, 465, 7294)
  login()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "MAGE")
  ok(rows() == "Blessing of Might 2: you, Bob | Blessing of Wisdom 1: Alice | Devotion Aura: you", rows())
  click(1)
  ok(rows() == "Blessing of Might 1: Bob | Blessing of Wisdom 1: Alice | Devotion Aura: you", rows())
  buff("player", "Retribution Aura")
  ok(rows() == "Blessing of Might 1: Bob | Blessing of Wisdom 1: Alice", "any aura will do: " .. rows())
  page("Buffs for others")
  ok(lines("Buffs for others"):find("[x] Blessing of Might | [x] Blessing of Wisdom | [x] Blessing of Kings | [x] Blessing of Salvation (not learned)", 1, true) == 1, lines("Buffs for others"))
  tickLine("Buffs for others", "Blessing of Might"); tickLine("Buffs for others", "Blessing of Wisdom")
  ok(rows() == "Blessing of Kings 3: you, Bob, Alice", "Kings is next in line: " .. rows())
''',
"a hunter is asked for one aspect": r'''
  me("HUNTER")
  learn(13165, 13163, 5118, 19506)
  login()
  ok(rows() == "Trueshot Aura: you | Aspect of the Hawk: you", rows())
  buff("player", "Aspect of the Monkey")
  ok(rows() == "Trueshot Aura: you", "the Monkey is ticked too: " .. rows())
  unbuff("player", "Aspect of the Monkey")
  buff("player", "Aspect of the Cheetah")
  ok(rows() == "Trueshot Aura: you | Aspect of the Hawk: you", "the Cheetah starts unticked: " .. rows())
  page("Buffs for yourself")
  tickLine("Buffs for yourself", "Aspect of the Cheetah")
  ok(rows() == "Trueshot Aura: you", "ticked, it will do: " .. rows())
''',
"a shaman's weapon buff is known by the weapon, not by a buff": r'''
  me("SHAMAN")
  learn(324, 8232, 8017)
  login()
  ok(rows() == "Lightning Shield: you | Windfury Weapon: you", rows())
  click(2)
  ok(lastCast() == "Windfury Weapon on player" and rows() == "Lightning Shield: you", lastCast() .. " / " .. rows())
  oil(1)
  ok(rows() == "Lightning Shield: you | Windfury Weapon: you", "about to wear off: " .. rows())
  oil(nil)
  mainHand = nil
  fire("UNIT_INVENTORY_CHANGED", "player")
  ok(rows() == "Lightning Shield: you", "no weapon in hand, nothing to put it on: " .. rows())
''',
"a buff that starts unticked is there to tick": r'''
  me("WARRIOR")
  learn(6673)
  login()
  ok(rows() == "", rows())
  page("Buffs for yourself")
  ok(lines("Buffs for yourself") == "[ ] Battle Shout", lines("Buffs for yourself"))
  tickLine("Buffs for yourself", "Battle Shout")
  ok(rows() == "Battle Shout: you" and ShipshapeCharDB.cats.self.picks.shout == true, rows())
  page("Buffs for yourself").none:Click()
  ok(rows() == "", rows())
  page("Buffs for yourself").all:Click()
  ok(rows() == "Battle Shout: you", "Tick all ticks it too: " .. rows())
''',

# ---- the minimap button -------------------------------------------------------------
"the minimap button lists the categories, each with a tick": r'''
  priest()
  local b = ShipshapeMinimapButton
  ok(b and b:IsShown() and b.parent == Minimap, "no button on the minimap")
  local x, y = b.point[4], b.point[5]
  ok(b.point[2] == Minimap and math.abs(math.sqrt(x * x + y * y) - 75) < 1, "on the edge: " .. tostring(x) .. ", " .. tostring(y))
  ok(quick() == "", "no list until it is clicked")
  b:Click()
  ok(quick() == "[x] Buffs for others | [x] Buffs for yourself | [x] Weapon oils and stones | [x] Elixirs and flasks | [x] Protection potions | [x] Scrolls | [x] Buff food | [x] Other items", quick())
  flip("Buffs for yourself")
  ok(quick():find("[ ] Buffs for yourself", 1, true), "the list stays open, and the tick is gone: " .. quick())
  ok(ShipshapeCharDB.cats.self.on == false, "saved")
  ok(rows() == "Power Word: Fortitude: you | Divine Spirit: you | Shadow Protection: you | Fear Ward: you", rows())
  flip("Buffs for yourself")
  ok(rows():find("Inner Fire", 1, true) and quick():find("[x] Buffs for yourself", 1, true), "and on again")
  b:Click()
  ok(quick() == "", "a second click closes it")
  b:Click()
  ShipshapeQuickList.catcher:Click()
  ok(quick() == "" and not ShipshapeQuickList.catcher.shown, "and so does a click anywhere else")
''',
"the minimap list and a category's page agree": r'''
  priest()
  local p = page("Elixirs and flasks")
  ShipshapeMinimapButton:Click()
  flip("Elixirs and flasks")
  ok(p.on.checked == false, "the open page follows the list")
  ShipshapeMinimapButton:Click()
  p.on:Click()
  ShipshapeMinimapButton:Click()
  ok(quick():find("[x] Elixirs and flasks", 1, true), "and the list follows the page: " .. quick())
''',
"a class with no buffs has a shorter minimap list": r'''
  me("ROGUE")
  login()
  ShipshapeMinimapButton:Click()
  ok(quick() == "[x] Weapon oils and stones | [x] Elixirs and flasks | [x] Protection potions | [x] Scrolls | [x] Buff food | [x] Other items", quick())
''',
"the minimap button's tooltip says what is on": r'''
  priest()
  page("Scrolls").on:Click()
  local t = tip()
  ok(t:find("Shipshape", 1, true) == 1 and t:find("Scrolls: off", 1, true) and t:find("Buff food: on", 1, true), t)
  ok(t:find("Left-click", 1, true) and t:find("Right-click: settings", 1, true) and t:find("Drag", 1, true), t)
  ShipshapeMinimapButton.scripts.OnLeave(ShipshapeMinimapButton)
  ok(not GameTooltip.shown, "gone when the mouse leaves")
''',
"a right click on the minimap button opens the settings, after the fight if there is one": r'''
  priest()
  ShipshapeMinimapButton:Click()
  ShipshapeMinimapButton:Click("RightButton")
  ok(opened == 77 and quick() == "", "settings open, list closed")
  opened = nil
  fight()
  out = {}
  ShipshapeMinimapButton:Click("RightButton")
  ok(opened == nil and printed():find("fight", 1, true), printed())
  peace()
  ok(opened == 77, "when it ends")
''',
"the minimap button can be hidden and brought back": r'''
  priest()
  panel():Show()
  ok(panel().minimap.checked == true, "the box starts ticked")
  ShipshapeMinimapButton:Click()
  local o = cmd("minimap")
  ok(o:find("hidden", 1, true) and o:find("/shipshape minimap", 1, true), o)
  ok(not ShipshapeMinimapButton:IsShown() and ShipshapeDB.minimap.hide == true, "hidden and saved")
  ok(quick() == "", "its list goes with it")
  ok(panel().minimap.checked == false, "the box follows the command")
  priest(ShipshapeDB)
  ok(not ShipshapeMinimapButton:IsShown(), "still hidden after a reload")
  panel().minimap:Click()
  ok(ShipshapeMinimapButton:IsShown() and ShipshapeDB.minimap.hide == false, "the box brings it back")
  ok(cmd("minimap"):find("hidden", 1, true) and not ShipshapeMinimapButton:IsShown(), "off")
  ok(cmd("minimap"):find("showing", 1, true) and ShipshapeMinimapButton:IsShown(), "and on")
''',
"the minimap button is dragged around the edge, and stays there": r'''
  priest()
  local b = ShipshapeMinimapButton
  b:Click()
  b.scripts.OnDragStart(b)
  ok(quick() == "", "dragging closes the list")
  cursorX, cursorY = 100, 300   -- straight above the minimap's centre
  b.scripts.OnUpdate(b)
  b.scripts.OnDragStop(b)
  ok(b.scripts.OnUpdate == nil, "it lets go")
  ok(math.abs(ShipshapeDB.minimap.angle - 90) < 0.01, "saved: " .. tostring(ShipshapeDB.minimap.angle))
  local x, y = b.point[4], b.point[5]
  ok(math.abs(x) < 0.01 and math.abs(y - 75) < 0.01, "at the top: " .. x .. ", " .. y)
  priest(ShipshapeDB)
  x, y = ShipshapeMinimapButton.point[4], ShipshapeMinimapButton.point[5]
  ok(math.abs(x) < 0.01 and math.abs(y - 75) < 0.01, "and there after a reload: " .. x .. ", " .. y)
''',
"a category switched from the minimap in a fight waits for it to end": r'''
  priest({ hideInFight = false })
  rows()
  fight()
  ShipshapeMinimapButton:Click()
  out = {}
  flip("Buffs for yourself")
  ok(printed():find("when the fight ends", 1, true), printed())
  ok(rows():find("Inner Fire", 1, true) and #violations == 0, "untouched in the fight")
  peace()
  ok(not rows():find("Inner Fire", 1, true), rows())
''',
# ---- roles ------------------------------------------------------------------------
"each buff for others has a box for each role": r'''
  priest()
  join("party1", "Bob", "WARRIOR", { role = "TANK" }); join("party2", "Alice", "MAGE", { role = "DAMAGER" }); join("party3", "Hank", "PRIEST", { role = "HEALER" })
  wardless()
  ok(rows() == "Fear Ward 3: Bob, Alice, Hank", "every role to start with: " .. rows())
  page("Buffs for others")
  ok(catalog("Buffs for others"):find("# Priest | [x] Power Word: Fortitude THD | [x] Divine Spirit THD | [x] Shadow Protection THD | [x] Fear Ward THD", 1, true) == 1, catalog("Buffs for others"))
  roleLine("Buffs for others", "Fear Ward", "HEALER")
  ok(rows() == "Fear Ward 2: Bob, Alice", "not for healers: " .. rows())
  roleLine("Buffs for others", "Fear Ward", "DAMAGER")
  ok(rows() == "Fear Ward 1: Bob", "only for tanks: " .. rows())
  ok(ShipshapeCharDB.roles.fear.HEALER == false and ShipshapeCharDB.roles.fear.DAMAGER == false and ShipshapeCharDB.roles.fear.TANK == nil, "saved for this character")
  ok(ShipshapeCharDB.roles.fort == nil, "and only for that buff")
  priest(ShipshapeDB, ShipshapeCharDB)
  join("party1", "Bob", "WARRIOR", { role = "TANK" }); join("party2", "Alice", "MAGE", { role = "DAMAGER" })
  wardless()
  page("Buffs for others")
  ok(catalog("Buffs for others"):find("[x] Fear Ward T-- |", 1, true), "remembered: " .. catalog("Buffs for others"))
  ok(rows() == "Fear Ward 1: Bob", rows())
  roleLine("Buffs for others", "Fear Ward", "DAMAGER"); roleLine("Buffs for others", "Fear Ward", "HEALER")
  ok(rows() == "Fear Ward 2: Bob, Alice" and ShipshapeCharDB.roles.fear == nil, "ticked again: " .. rows())
  roleLine("Buffs for others", "Fear Ward", "TANK")
  ok(rows() == "Fear Ward 1: Alice", "everyone but tanks: " .. rows())
''',
"your own role counts for buffs you give yourself too": r'''
  priest()
  units.player.role = "HEALER"
  join("party1", "Bob", "WARRIOR", { role = "TANK" })
  wardless()
  unbuff("player", "Fear Ward")
  ok(rows() == "Fear Ward 2: you, Bob", rows())
  page("Buffs for others")
  roleLine("Buffs for others", "Fear Ward", "HEALER")
  ok(rows() == "Fear Ward 1: Bob", "you are the healer: " .. rows())
  ok(page("Buffs for yourself").rows[1].roles == nil, "buffs only for yourself have no role boxes")
''',
"someone the game gives no role counts as damage, and a raid's main tank as a tank": r'''
  priest()
  raidUp()
  join("raid2", "Bob", "WARRIOR", { mainTank = true }); join("raid3", "Carl", "WARRIOR"); join("raid4", "Dora", "WARRIOR", { role = "NONE" })
  wardless()
  page("Buffs for others")
  roleLine("Buffs for others", "Fear Ward", "DAMAGER"); roleLine("Buffs for others", "Fear Ward", "HEALER")
  ok(rows() == "Fear Ward 1: Bob", "the main tank: " .. rows())
  roleLine("Buffs for others", "Fear Ward", "DAMAGER"); roleLine("Buffs for others", "Fear Ward", "TANK")
  ok(rows() == "Fear Ward 2: Carl, Dora", "the ones with no role: " .. rows())
  units.raid3.role = "HEALER"
  units.raid3.mainTank = true
  fire("GROUP_ROSTER_UPDATE")
  ok(rows() == "Fear Ward 1: Dora", "a role from the game beats the mark: " .. rows())
  units.raid4.role = "DAMAGER"
  units.raid4.mainTank = true
  fire("GROUP_ROSTER_UPDATE")
  ok(rows() == "Fear Ward 1: Dora", "also for someone the game calls damage: " .. rows())
''',
"a main tank mark only means something in a raid": r'''
  priest()
  join("party1", "Bob", "WARRIOR", { mainTank = true })
  wardless()
  page("Buffs for others")
  roleLine("Buffs for others", "Fear Ward", "DAMAGER"); roleLine("Buffs for others", "Fear Ward", "HEALER")
  ok(rows() == "", "left over from an old raid: " .. rows())
''',
"a role changing is picked up": r'''
  priest()
  join("party1", "Bob", "WARRIOR", { role = "DAMAGER" })
  wardless()
  page("Buffs for others")
  roleLine("Buffs for others", "Fear Ward", "DAMAGER"); roleLine("Buffs for others", "Fear Ward", "HEALER")
  ok(rows() == "", rows())
  units.party1.role = "TANK"
  fire("PLAYER_ROLES_ASSIGNED")
  ok(rows() == "Fear Ward 1: Bob", rows())
''',
"a paladin's blessing unticked for a role leaves that person to the next one": r'''
  me("PALADIN")
  learn(19740, 20217)
  login()
  join("party1", "Bob", "WARRIOR", { role = "TANK" }); join("party2", "Hank", "DRUID", { role = "HEALER" })
  ok(rows() == "Blessing of Might 3: you, Bob, Hank", rows())
  page("Buffs for others")
  roleLine("Buffs for others", "Blessing of Might", "HEALER")
  ok(rows() == "Blessing of Might 2: you, Bob | Blessing of Kings 1: Hank", "Might for everyone but healers, Kings for them: " .. rows())
  roleLine("Buffs for others", "Blessing of Kings", "HEALER")
  ok(rows() == "Blessing of Might 2: you, Bob", "and nothing if no blessing is ticked for healers: " .. rows())
''',
"roles the game hides change nothing": r'''
  priest({ hideInFight = false })
  join("party1", "Bob", "WARRIOR", { role = "TANK" })
  wardless()
  ok(rows() == "Fear Ward 1: Bob", rows())
  secretRoles = true
  buff("party1", "Fear Ward")
  ok(rows() == "Fear Ward 1: Bob", "what it can't read, it doesn't guess: " .. rows())
  ok(printed() == "", "and no errors: " .. printed())
  secretRoles = false
  fire("GROUP_ROSTER_UPDATE")
  ok(rows() == "", rows())
''',
"a game with no roles at all still works": r'''
  UnitGroupRolesAssigned, GetPartyAssignment = nil, nil
  priest()
  join("party1", "Bob", "WARRIOR")
  wardless()
  ok(rows() == "Fear Ward 1: Bob", rows())
  page("Buffs for others")
  roleLine("Buffs for others", "Fear Ward", "DAMAGER")
  ok(rows() == "", "everyone counts as damage: " .. rows())
''',
"saved roles that make no sense are put right": r'''
  priest(nil, { roles = { fear = { TANK = "no", HEALER = false, PET = false }, fort = "tanks", [7] = { TANK = false }, spirit = { TANK = true } } })
  local r = ShipshapeCharDB.roles
  ok(r.fear.HEALER == false and r.fear.TANK == nil and r.fear.PET == nil, "only a real untick is kept")
  ok(r.fort == nil and r[7] == nil and r.spirit == nil, "and the rest is dropped")
  priest({}, { roles = "all" })
  ok(type(ShipshapeCharDB.roles) == "table" and rows() ~= "", "a list that isn't one")
''',
"/shipshape debug says which role each person has": r'''
  priest()
  raidUp()
  join("raid2", "Bob", "WARRIOR", { mainTank = true }); join("raid3", "Hank", "DRUID", { role = "HEALER" })
  local o = cmd("debug")
  ok(o:find("Roles: you Damage (the game says NONE), Bob Tank (the game says NONE, main tank), Hank Healer (the game says HEALER).", 1, true), o)
  cmd("debug")
  page("Buffs for others").on:Click()
  ok(not cmd("debug"):find("Roles:", 1, true), "nothing to say when buffs for others are off")
''',

# ---- the window: a block for each person -------------------------------------------------
"the window has a block for each person, with an icon for everything they miss": r'''
  priest()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "MAGE")
  allBuffed()
  unbuff("player", "Inner Fire"); unbuff("player", "Touch of Weakness")
  unbuff("party1", "Power Word: Fortitude"); unbuff("party2", "Power Word: Fortitude"); unbuff("party2", "Fear Ward")
  ok(blocks() == "you: Inner Fire, Touch of Weakness | Bob: Power Word: Fortitude | Alice: Power Word: Fortitude, Fear Ward", blocks())
  local heads = ShipshapeWindow.heads
  ok(heads[1]:GetText() == "|cffffffffyou|r" and heads[2]:GetText() == "|cffc69b6dBob|r" and heads[3]:GetText() == "|cff3fc7ebAlice|r",
    "names are in their class's colour: " .. heads[1]:GetText() .. heads[2]:GetText() .. heads[3]:GetText())
  ok(not heads[4].shown and not ShipshapeWindow.more.shown, "and nothing else")
  buff("party1", "Power Word: Fortitude")
  ok(blocks() == "you: Inner Fire, Touch of Weakness | Alice: Power Word: Fortitude, Fear Ward", "a block goes when nothing is missing: " .. blocks())
  buff("player", "Inner Fire"); buff("player", "Touch of Weakness"); buff("party2", "Power Word: Fortitude"); buff("party2", "Fear Ward")
  ok(blocks() == "" and not ShipshapeWindow.shown, blocks())
''',
"an icon casts on the person it is under": r'''
  priest()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "MAGE")
  allBuffed()
  unbuff("party1", "Power Word: Fortitude"); unbuff("party2", "Power Word: Fortitude"); unbuff("party2", "Fear Ward")
  ok(blocks() == "Bob: Power Word: Fortitude | Alice: Power Word: Fortitude, Fear Ward", blocks())
  clickIcon("Alice", "Power Word: Fortitude")
  ok(lastCast() == "Power Word: Fortitude on party2", "Alice, though Bob comes first: " .. lastCast())
  ok(blocks() == "Bob: Power Word: Fortitude | Alice: Fear Ward", blocks())
  clickIcon("Alice", "Fear Ward")
  ok(lastCast() == "Fear Ward on party2" and blocks() == "Bob: Power Word: Fortitude", lastCast() .. " / " .. blocks())
  unbuff("party2", "Power Word: Fortitude")
  clickIcon("Bob", "Power Word: Fortitude", "RightButton")
  ok(lastCast() == "Prayer of Fortitude on party1", "a right-click is the group's version: " .. lastCast())
  ok(blocks() == "", "which reaches Alice too: " .. blocks())
''',
"you come first, then the group in its own order": r'''
  priest()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "MAGE")
  allBuffed()
  unbuff("player", "Touch of Weakness"); unbuff("party2", "Power Word: Fortitude"); unbuff("party1", "Fear Ward")
  ok(blocks() == "you: Touch of Weakness | Bob: Fear Ward | Alice: Power Word: Fortitude", "not in the order of the buffs: " .. blocks())
''',
"what you use yourself is in your own block": r'''
  priest()
  join("party1", "Bob", "WARRIOR")
  allBuffed()
  unbuff("player", "Inner Fire"); unbuff("party1", "Power Word: Fortitude")
  have(13452, 2); have(20749, 1)
  enter("party")
  ok(blocks() == "you: Inner Fire; Brilliant Wizard Oil; Elixir of the Mongoose | Bob: Power Word: Fortitude", blocks())
  clickIcon("you", "Elixir of the Mongoose")
  ok(lastCast() == "Elixir of the Mongoose on player" and bag[13452] == 1, lastCast())
  ok(blocks() == "you: Inner Fire; Brilliant Wizard Oil | Bob: Power Word: Fortitude", blocks())
  local tip = hoverIcon("you", "Brilliant Wizard Oil")
  ok(tip == "Brilliant Wizard Oil | your weapon | 1 in your bags | Click: use it on your weapon", tip)
  buff("player", "Inner Fire"); buff("party1", "Power Word: Fortitude")
  ok(blocks() == "you: Brilliant Wizard Oil", blocks())
  ok(ShipshapeWindow.heads[1]:GetText() == "|cffffffffyou|r", "your name is in your class's colour whatever is under it: " .. ShipshapeWindow.heads[1]:GetText())
''',
"more icons than fit side by side go on to a next line": r'''
  priest()
  allBuffed()
  for _, id in ipairs(SCROLLS) do bag[id] = 1 end
  enter("party")
  local want = {}
  for line = 0, 2 do
    local t = {}
    for i = 1, 8 do t[i] = format("Scroll %02d", line * 8 + i) end
    want[#want + 1] = table.concat(t, ", ")
  end
  ok(blocks() == "you: " .. table.concat(want, " / "), blocks())
  ok(ShipshapeWindow.width == 204 and ShipshapeWindow.height == 91, "eight icons wide, a name and three lines high: " .. ShipshapeWindow.width .. " x " .. ShipshapeWindow.height)
''',
"the window is as big as what is in it": r'''
  priest()
  allBuffed()
  unbuff("player", "Inner Fire")
  ok(blocks() == "you: Inner Fire", blocks())
  ok(ShipshapeWindow.width == 70 and ShipshapeWindow.height == 43, "one icon: " .. ShipshapeWindow.width .. " x " .. ShipshapeWindow.height)
  join("party1", "Bob", "MAGE")
  ok(blocks() == "you: Inner Fire | Bob: Power Word: Fortitude, Divine Spirit, Shadow Protection, Fear Ward", blocks())
  ok(ShipshapeWindow.width == 108 and ShipshapeWindow.height == 89, "two blocks, four icons wide: " .. ShipshapeWindow.width .. " x " .. ShipshapeWindow.height)
  local icon = iconFor("Bob", "Divine Spirit")
  ok(icon.width == 22 and icon.height == 22, "an icon's size: " .. icon.width)
  ok(icon.point[4] == 32 and icon.point[5] == -63, "the second icon of the second block: " .. icon.point[4] .. ", " .. icon.point[5])
''',
"more people than the window holds are counted": r'''
  priest()
  ShipshapeDB.trainTip = false  -- the trainer's line has its own scenarios
  allBuffed()
  raidUp()
  for i = 2, 12 do join("raid" .. i, "Member" .. i, "WARRIOR"); buff("raid" .. i, "Shadow Protection"); buff("raid" .. i, "Fear Ward"); buff("raid" .. i, "Divine Spirit") end
  local b = blocks()
  ok(b:find("Member2: Power Word: Fortitude | Member3: Power Word: Fortitude", 1, true) == 1, b)
  ok(b:find("Member11: Power Word: Fortitude | and 1 more person", 1, true) and not b:find("Member12", 1, true), "ten blocks: " .. b)
  ok(#shownIcons() == 10, #shownIcons() .. " icons")
  ok(rows() == "Power Word: Fortitude 11: Member2, Member3, Member4 +8", rows())
  ok(hover(1) == "Power Word: Fortitude | Member2 | 11 people are missing it | Click: cast on Member2 | Right-click: Prayer of Fortitude", hover(1))
  for i = 13, 15 do join("raid" .. i, "Member" .. i, "WARRIOR"); buff("raid" .. i, "Shadow Protection"); buff("raid" .. i, "Fear Ward"); buff("raid" .. i, "Divine Spirit") end
  b = blocks()
  ok(b:find("| and 4 more people", 1, true) and ShipshapeWindow.height == 10 * 46 + 17, b .. " / " .. ShipshapeWindow.height)
  clickIcon("Member2", "Power Word: Fortitude")
  b = blocks()
  ok(b:find("Member3: Power Word: Fortitude", 1, true) == 1 and b:find("Member12: Power Word: Fortitude | and 3 more people", 1, true), "the next one moves up: " .. b)
  for i = 13, 15 do buff("raid" .. i, "Power Word: Fortitude") end
  b = blocks()
  ok(b:find("Member12: Power Word: Fortitude", 1, true) and not b:find("more", 1, true) and ShipshapeWindow.height == 10 * 46 - 3,
    "ten are left, and the last line goes with its backing: " .. b .. " / " .. ShipshapeWindow.height)
  clickIcon("Member3", "Power Word: Fortitude", "RightButton")
  ok(blocks() == "" and not ShipshapeWindow.more.shown, "the group's buff clears them all: " .. blocks())
''',
"the window never asks for more icons than it has": r'''
  me("PRIEST")
  learn(1244, 21562, 14752, 976, 6346, 588, 2652)
  local own = {}
  for i = 1, 8 do own[i] = { id = 9000 + i }; bag[9000 + i] = 1 end
  for _, id in ipairs(SCROLLS) do bag[id] = 1 end
  bag[13452], bag[3825], bag[13454], bag[13457], bag[20749], bag[13928], bag[12218], bag[3829] = 1, 1, 1, 1, 1, 1, 1, 1
  inInstance, instanceType = true, "raid"
  login(nil, { items = own })
  raidUp()
  for i = 2, 10 do join("raid" .. i, "Member" .. i, "MAGE") end
  local b = blocks()
  ok(#shownIcons() == 80 and #ShipshapeWindow.icons == 80, #shownIcons() .. " icons: " .. b)
  ok(printed() == "", "and no errors: " .. printed())
  ok(b:find("Member10: ", 1, true), "the last block has what was left: " .. b)
''',

"nothing in the window is moved unless it has to be": r'''
  priest()
  join("party1", "Bob", "WARRIOR")
  allBuffed()
  unbuff("player", "Inner Fire"); unbuff("party1", "Fear Ward")
  ok(blocks() == "you: Inner Fire | Bob: Fear Ward", blocks())
  local a, b, head = iconFor("you", "Inner Fire"), iconFor("Bob", "Fear Ward"), ShipshapeWindow.heads[2]
  local card = shownCards()[2].back
  local before = a.placed + b.placed + head.placed + card.placed
  advance(30)
  ok(blocks() == "you: Inner Fire | Bob: Fear Ward", blocks())
  local now = a.placed + b.placed + head.placed + card.placed
  ok(now == before, "looked at again ten times, placed again " .. (now - before) .. " times")
  buff("player", "Inner Fire")
  ok(blocks() == "Bob: Fear Ward", "but they do move when a block goes: " .. blocks())
  ok(cards() == "Bob 0-43 0.78 0.61 0.43", cards())
''',

# ---- the window's look: cards, stripes and trimmed icons -----------------------------------
"each person is a card with a stripe in their class's colour": r'''
  priest()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "MAGE")
  allBuffed()
  unbuff("player", "Inner Fire"); unbuff("party1", "Power Word: Fortitude"); unbuff("party2", "Fear Ward")
  ok(blocks() == "you: Inner Fire | Bob: Power Word: Fortitude | Alice: Fear Ward", blocks())
  ok(cards() == "you 0-43 1.00 1.00 1.00 | Bob 46-89 0.78 0.61 0.43 | Alice 92-135 0.25 0.78 0.92", cards())
  ok(ShipshapeWindow.height == 135, "three cards and the gaps between them: " .. ShipshapeWindow.height)
  local c = shownCards()[2]
  local pts = rawget(c.stripe, "points") or {}
  ok(c.stripe.width == 3 and pts.TOPLEFT and pts.TOPLEFT[2] == c.back and pts.TOPLEFT[3] == "TOPLEFT"
    and pts.BOTTOMLEFT and pts.BOTTOMLEFT[2] == c.back and pts.BOTTOMLEFT[3] == "BOTTOMLEFT", "a stripe runs down its card's left edge")
  local dark = rawget(c.back, "colour")
  ok(dark and dark[1] < 0.15 and dark[2] < 0.15 and dark[3] < 0.15 and dark[4] >= 0.7 and dark[4] < 1, "a card is dark and a little see-through")
  ok(rawget(c.stripe, "colour")[4] == 1, "and its stripe isn't")
  local x = ShipshapeWindow.heads[2].point[4]
  ok(x >= 6 and iconFor("Bob", "Power Word: Fortitude").point[4] == x - 1, "the name and the icons start clear of the stripe: " .. x)
  buff("party1", "Power Word: Fortitude")
  ok(cards() == "you 0-43 1.00 1.00 1.00 | Alice 46-89 0.25 0.78 0.92", "a card goes with its person, and the next takes its place and its colour: " .. cards())
  buff("player", "Inner Fire"); buff("party2", "Fear Ward")
  ok(cards() == "" and blocks() == "", cards())
''',
"your own card has your class's colour whatever is on it": r'''
  priest()
  allBuffed()
  have(20749, 1)
  enter("party")
  ok(blocks() == "you: Brilliant Wizard Oil", blocks())
  ok(cards() == "you 0-43 1.00 1.00 1.00", cards())
''',
"a card grows with its lines of icons": r'''
  priest()
  join("party1", "Bob", "WARRIOR")
  allBuffed()
  unbuff("party1", "Fear Ward")
  for _, id in ipairs(SCROLLS) do bag[id] = 1 end
  enter("party")
  ok(cards() == "you 0-91 1.00 1.00 1.00 | Bob 94-137 0.78 0.61 0.43", cards())
''',
"the icons are trimmed and have a black edge": r'''
  priest()
  allBuffed()
  unbuff("player", "Inner Fire")
  ok(blocks() == "you: Inner Fire", blocks())
  local b = iconFor("you", "Inner Fire")
  local edge = rawget(b, "edge")
  local col = edge and rawget(edge, "colour")
  ok(col and col[1] == 0 and col[2] == 0 and col[3] == 0 and col[4] == 1, "a black square behind the picture")
  local pts = rawget(b.icon, "points") or {}
  ok(pts.TOPLEFT and pts.TOPLEFT[4] == 1 and pts.TOPLEFT[5] == -1 and pts.BOTTOMRIGHT and pts.BOTTOMRIGHT[4] == -1 and pts.BOTTOMRIGHT[5] == 1,
    "the picture sits a pixel inside it")
  local t = rawget(b.icon, "coords")
  ok(t and t[1] == t[3] and t[2] == t[4] and t[1] > 0.05 and t[1] < 0.12 and math.abs(t[1] + t[2] - 1) < 0.001, "the picture's own rounded border is cut off")
''',
"without the game's class colours the stripes are grey": r'''
  local game = getmetatable(_G).__index  -- the game's own globals, which the guard holds
  game.RAID_CLASS_COLORS = nil
  priest()
  join("party1", "Bob", "WARRIOR")
  allBuffed()
  unbuff("player", "Inner Fire"); unbuff("party1", "Fear Ward")
  ok(cards() == "you 0-43 0.60 0.60 0.60 | Bob 46-89 0.60 0.60 0.60", cards())
  ok(printed() == "", printed())
''',

# ---- icons in order of what kind of thing they are -----------------------------------------
"on your card the spells come first, yours before the group's, then what is in your bags": r'''
  priest()
  join("party1", "Bob", "WARRIOR")
  allBuffed()
  unbuff("player", "Power Word: Fortitude"); unbuff("player", "Inner Fire"); unbuff("player", "Touch of Weakness")
  unbuff("party1", "Power Word: Fortitude"); unbuff("party1", "Fear Ward")
  have(13452, 1); have(20749, 1)
  enter("party")
  ok(blocks() == "you: Inner Fire, Touch of Weakness; Power Word: Fortitude; Brilliant Wizard Oil; Elixir of the Mongoose | Bob: Power Word: Fortitude, Fear Ward", blocks())
  ok(rows() == "Power Word: Fortitude 2: you, Bob | Fear Ward 1: Bob | Inner Fire: you | Touch of Weakness: you | Brilliant Wizard Oil: your weapon | Elixir of the Mongoose: you",
    "debug still says it buff by buff: " .. rows())
  local x = {}
  for i, title in ipairs({ "Inner Fire", "Touch of Weakness", "Power Word: Fortitude", "Brilliant Wizard Oil", "Elixir of the Mongoose" }) do
    x[i] = iconFor("you", title).point[4]
  end
  ok(list(x) == "8 | 32 | 62 | 92 | 122", "six more between one kind and the next: " .. list(x))
  ok(ShipshapeWindow.width == 150, "and the window is wide enough for them: " .. ShipshapeWindow.width)
  clickIcon("you", "Power Word: Fortitude")
  ok(lastCast() == "Power Word: Fortitude on player", lastCast())
  ok(blocks() == "you: Inner Fire, Touch of Weakness; Brilliant Wizard Oil; Elixir of the Mongoose | Bob: Power Word: Fortitude, Fear Ward", "the gap goes with the kind: " .. blocks())
''',
"a line of icons with gaps in it still ends where eight icons would": r'''
  priest()
  allBuffed()
  unbuff("player", "Inner Fire"); unbuff("player", "Touch of Weakness")
  for _, id in ipairs(SCROLLS) do bag[id] = 1 end
  enter("party")
  local want = { "Inner Fire, Touch of Weakness; Scroll 01, Scroll 02, Scroll 03, Scroll 04, Scroll 05" }
  for line = 0, 2 do
    local t = {}
    for i = 6 + line * 8, math.min(24, 13 + line * 8) do t[#t + 1] = format("Scroll %02d", i) end
    want[#want + 1] = table.concat(t, ", ")
  end
  ok(blocks() == "you: " .. table.concat(want, " / "), blocks())
  ok(ShipshapeWindow.width == 204 and ShipshapeWindow.height == 4 * 24 + 19, ShipshapeWindow.width .. " x " .. ShipshapeWindow.height)
''',
"a new kind that starts a line has no gap before it": r'''
  priest(nil, { items = { { id = 9001 } } })
  allBuffed()
  unbuff("player", "Inner Fire")
  have(20749, 1)
  for i = 1, 7 do bag[SCROLLS[i]] = 1 end
  enter("party")
  ok(blocks() == "you: Inner Fire; Brilliant Wizard Oil; Scroll 01, Scroll 02, Scroll 03, Scroll 04, Scroll 05 / Scroll 06, Scroll 07", "a gap can push a kind's icons on to the next line: " .. blocks())
  buff("player", "Inner Fire")
  have(20749, nil)
  have(9001, 1)
  ok(blocks() == "you: Scroll 01, Scroll 02, Scroll 03, Scroll 04, Scroll 05, Scroll 06, Scroll 07 / Elixir number 1", "an eighth icon would fit, but not with its gap: " .. blocks())
  ok(iconFor("you", "Elixir number 1").point[4] == 8, "and on the new line it has none")
''',

# ---- a search box on every list -----------------------------------------------------------
"a page's search box leaves only the lines with those letters": r'''
  priest()
  local p = page("Elixirs and flasks")
  local box = rawget(p, "search")
  ok(box and box.kind == "EditBox" and box.template == "SearchBoxTemplate", "the game's own search box")
  ok(box.autoFocus == false, "it doesn't take the keyboard by itself")
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose | [x] Greater Arcane Elixir", lines("Elixirs and flasks"))
  search("Elixirs and flasks", "mong")
  ok(lines("Elixirs and flasks") == "[x] Elixir of the Mongoose", lines("Elixirs and flasks"))
  ok(p.range:GetText() == "1 to 1 of 1 found", p.range:GetText())
  ok(box.templateSaw == "mong", "the box's own script still runs: it shows the hint and the clear button")
  search("Elixirs and flasks", "  ELIXIR OF  ")
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose", "capitals and spaces around it don't matter: " .. lines("Elixirs and flasks"))
  ok(p.range:GetText() == "1 to 2 of 2 found", p.range:GetText())
  search("Elixirs and flasks", "")
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose | [x] Greater Arcane Elixir", lines("Elixirs and flasks"))
  ok(p.range:GetText() == "1 to 3 of 3", p.range:GetText())
  search("Elixirs and flasks", "   ")
  ok(p.range:GetText() == "1 to 3 of 3", "only spaces is no search: " .. p.range:GetText())
''',
"a search that finds nothing says so": r'''
  priest()
  local p = page("Elixirs and flasks")
  search("Elixirs and flasks", "Zebra")
  ok(lines("Elixirs and flasks") == "", lines("Elixirs and flasks"))
  ok(p.range:GetText() == 'Nothing found for "Zebra".', p.range:GetText())
  ok(not p.up.enabled and not p.down.enabled, "nowhere to go")
  search("Elixirs and flasks", "e.")
  ok(lines("Elixirs and flasks") == "", "the letters are looked for as they are, not as a pattern: " .. lines("Elixirs and flasks"))
  search("Elixirs and flasks", "%a+")
  ok(lines("Elixirs and flasks") == "" and printed() == "", "and no errors: " .. printed())
''',
"with a search, the two buttons tick only what was found": r'''
  priest()
  local p = page("Elixirs and flasks")
  ok(p.all:GetText() == "Tick all" and p.none:GetText() == "Untick all", p.all:GetText())
  search("Elixirs and flasks", "mong")
  ok(p.all:GetText() == "Tick found" and p.none:GetText() == "Untick found", "the buttons say so: " .. p.all:GetText())
  p.none:Click()
  local picks = ShipshapeCharDB.cats.elixir.picks
  ok(picks[13452] == false and picks[3825] == nil and picks[13454] == nil, "only the Mongoose")
  ok(lines("Elixirs and flasks") == "[ ] Elixir of the Mongoose", "the search stays: " .. lines("Elixirs and flasks"))
  search("Elixirs and flasks", "")
  ok(p.all:GetText() == "Tick all" and p.none:GetText() == "Untick all", p.all:GetText())
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [ ] Elixir of the Mongoose | [x] Greater Arcane Elixir", lines("Elixirs and flasks"))
  search("Elixirs and flasks", "fort")
  tickLine("Elixirs and flasks", "Elixir of Fortitude")
  ok(picks[3825] == false and lines("Elixirs and flasks") == "[ ] Elixir of Fortitude", "a tick on a found line: " .. lines("Elixirs and flasks"))
  search("Elixirs and flasks", "elixir")
  p.all:Click()
  ok(picks[13452] == true and picks[3825] == true and picks[13454] == true, "Tick found")
''',
"a search on a buff page keeps the class's heading": r'''
  priest()
  local p = page("Buffs for others")
  search("Buffs for others", "kings")
  ok(catalog("Buffs for others") == "# Paladin | - Blessing of Kings", catalog("Buffs for others"))
  search("Buffs for others", "ward")
  ok(catalog("Buffs for others") == "# Priest | [x] Fear Ward THD", catalog("Buffs for others"))
  search("Buffs for others", "water")
  ok(catalog("Buffs for others") == "# Shaman | - Water Breathing | - Water Walking", catalog("Buffs for others"))
  search("Buffs for others", "magic")
  ok(catalog("Buffs for others") == "# Mage | - Dampen Magic | - Amplify Magic", catalog("Buffs for others"))
  search("Buffs for others", "th")
  ok(catalog("Buffs for others") == "# Shaman | - Water Breathing | # Warlock | - Unending Breath | # Druid | - Mark of the Wild | - Thorns", "from several classes: " .. catalog("Buffs for others"))
  ok(p.range:GetText() == "1 to 7 of 7 found", "headings are counted as lines, as without a search: " .. p.range:GetText())
  search("Buffs for others", "fear")
  roleLine("Buffs for others", "Fear Ward", "HEALER"); roleLine("Buffs for others", "Fear Ward", "DAMAGER")
  ok(catalog("Buffs for others") == "# Priest | [x] Fear Ward T--", "role boxes work on a found line: " .. catalog("Buffs for others"))
''',
"a class's name finds all its buffs": r'''
  priest()
  page("Buffs for others")
  search("Buffs for others", "Paladin")
  ok(catalog("Buffs for others") == "# Paladin | - Blessing of Might | - Blessing of Wisdom | - Blessing of Kings | - Blessing of Salvation | - Blessing of Sanctuary | - Blessing of Light", catalog("Buffs for others"))
  search("Buffs for others", "ffff")
  ok(catalog("Buffs for others") == "", "the colour of a name isn't part of it: " .. catalog("Buffs for others"))
  page("Buffs for yourself")
  search("Buffs for yourself", "warr")
  ok(catalog("Buffs for yourself") == "# Warrior | - Battle Shout", catalog("Buffs for yourself"))
  search("Buffs for yourself", "learned")
  ok(catalog("Buffs for yourself") == "# Priest | [x] Shadowguard (not learned)", "and what a line says about a buff is: " .. catalog("Buffs for yourself"))
''',
"a search starts at the top of what it found": r'''
  priest()
  local p = page("Buffs for others")
  p.down:Click()
  ok(p.range:GetText() == "11 to 24 of 24", p.range:GetText())
  search("Buffs for others", "bless")
  ok(catalog("Buffs for others"):find("# Paladin | - Blessing of Might", 1, true) == 1, catalog("Buffs for others"))
  ok(p.range:GetText() == "1 to 7 of 7 found", p.range:GetText())
  search("Buffs for others", "")
  ok(p.range:GetText() == "1 to 14 of 24", "and the whole list from the top again: " .. p.range:GetText())
  p.down:Click()
  search("Buffs for others", "a")
  ok(p.range:GetText():find("^1 to 14 of %d+ found$"), "also when what it found is longer than the page: " .. p.range:GetText())
''',
"a search is forgotten when the page closes": r'''
  priest()
  local p = page("Elixirs and flasks")
  search("Elixirs and flasks", "mong")
  page("Scrolls")
  ok(lines("Scrolls"):find("Scroll 01", 1, true) and lines("Scrolls"):find("Scroll 14", 1, true), "another page has its own box: " .. lines("Scrolls"))
  page("Elixirs and flasks")
  ok(rawget(p, "search"):GetText() == "", "the box is empty: " .. rawget(p, "search"):GetText())
  ok(lines("Elixirs and flasks") == "[x] Elixir of Fortitude | [x] Elixir of the Mongoose | [x] Greater Arcane Elixir", lines("Elixirs and flasks"))
  ok(p.all:GetText() == "Tick all", p.all:GetText())
''',
"the food page finds a group by a food's name": r'''
  priest()
  local p = page("Buff food")
  search("Buff food", "squid")
  ok(lines("Buff food") == "[x] Agility (1 food)", lines("Buff food"))
  search("Buff food", "omelet")
  ok(lines("Buff food") == "[x] Stamina and Spirit (53 foods)", lines("Buff food"))
  search("Buff food", "agil")
  ok(lines("Buff food") == "[x] Agility (1 food)", "or by what it gives: " .. lines("Buff food"))
  search("Buff food", "s.uid")
  ok(lines("Buff food") == "", "a food's name is looked for as typed, not as a pattern: " .. lines("Buff food"))
  search("Buff food", "omeletfilet")
  ok(lines("Buff food") == "", "two foods' names don't run together: " .. lines("Buff food"))
  search("Buff food", "food")
  ok(#lines("Buff food") > 60, "and the words on a line still count: " .. lines("Buff food"))
''',
"the search box is on every page with a long list": r'''
  priest()
  for _, title in ipairs({ "Buffs for others", "Buffs for yourself", "Weapon oils and stones", "Elixirs and flasks", "Protection potions", "Scrolls", "Buff food" }) do
    local box = rawget(page(title), "search")
    ok(box and box.maxLetters == 40, title .. " has no search box")
  end
  ok(rawget(page("Other items"), "search") == nil, "your own list is eight items at most: nothing to search")
''',

# ---- gaps a later check found ------------------------------------------------------------
"a category switched off drops its own rows and no others": r'''
  priest()
  allBuffed()
  bag[13452], bag[13457] = 1, 1
  inInstance, instanceType = true, "party"
  fire("ZONE_CHANGED_NEW_AREA")
  local both = rows()
  ok(both:find("Elixir of the Mongoose", 1, true) and both:find("|", 1, true), "an elixir and a protection potion: " .. both)
  page("Elixirs and flasks").on:Click()
  local left = rows()
  ok(left ~= "" and not left:find("|", 1, true) and not left:find("Elixir of the Mongoose", 1, true), "only the potion is left: " .. left)
  page("Elixirs and flasks").on:Click()
  ok(rows() == both, "and back: " .. rows())
''',
"an item you add gets its row at once": r'''
  priest()
  allBuffed()
  inInstance, instanceType = true, "party"
  fire("ZONE_CHANGED_NEW_AREA")
  have(9001, 1)
  ok(rows() == "", rows())
  cmd("add " .. link(9001))
  ok(#shownRows() == 1, "not at the next look, a few seconds on: " .. #shownRows() .. " rows")
''',
"/shipshape debug looks before it says what is shown": r'''
  priest()
  ok(rows():find("Inner Fire", 1, true), rows())
  buff("player", "Inner Fire")  -- the game says so, and Shipshape would look a moment later
  local o = cmd("debug")
  local said = o:match("Now: ([^\n]*)")
  ok(said and not said:find("Inner Fire", 1, true), "Inner Fire went on just now: " .. tostring(said))
  cmd("debug")
''',

# ---- every class's buffs, under headings ----------------------------------------------
"the buff pages list every class's buffs under its name, yours first": r'''
  priest()
  local p = page("Buffs for others")
  ok(p.rows[1].name:GetText() == "|cffffffffPriest|r", "the heading is in the class's colour: " .. p.rows[1].name:GetText())
  ok(catalog("Buffs for others") == "# Priest | [x] Power Word: Fortitude THD | [x] Divine Spirit THD | [x] Shadow Protection THD | [x] Fear Ward THD | "
    .. "# Paladin | - Blessing of Might | - Blessing of Wisdom | - Blessing of Kings | - Blessing of Salvation | - Blessing of Sanctuary | - Blessing of Light | "
    .. "# Shaman | - Water Breathing", catalog("Buffs for others"))
  ok(p.rows[6].name:GetText() == "|cfff48cbaPaladin|r", p.rows[6].name:GetText())
  ok(line("Buffs for others", "Blessing of Might").tick.checked == true and line("Buffs for others", "Water Breathing").tick.checked == false,
    "another class's buffs show how they start out")
  ok(p.range:GetText() == "1 to 14 of 24", p.range:GetText())
  p.down:Click()
  ok(catalog("Buffs for others") == "- Blessing of Sanctuary | - Blessing of Light | # Shaman | - Water Breathing | - Water Walking | "
    .. "# Mage | - Arcane Intellect | - Dampen Magic | - Amplify Magic | # Warlock | - Unending Breath | # Druid | - Mark of the Wild | - Thorns", catalog("Buffs for others"))
  page("Buffs for yourself")
  ok(catalog("Buffs for yourself"):find("# Priest | [x] Inner Fire | [x] Touch of Weakness | [x] Shadowguard (not learned) | # Warrior | - Battle Shout | # Paladin | - Righteous Fury", 1, true) == 1, catalog("Buffs for yourself"))
''',
"another class's buffs can't be ticked, and Tick all leaves them alone": r'''
  priest()
  local p = page("Buffs for others")
  line("Buffs for others", "Blessing of Might").tick:Click()
  line("Buffs for others", "Blessing of Might").roles.TANK:Click()
  line("Buffs for others", "Blessing of Might").extra:Click()
  ok(ShipshapeCharDB.cats.others.picks.might == nil and ShipshapeCharDB.roles.might == nil and ShipshapeCharDB.dungeon.might == nil, "nothing saved for a paladin's buff")
  p.none:Click()
  ok(ShipshapeCharDB.cats.others.picks.fort == false and ShipshapeCharDB.cats.others.picks.might == nil, "Untick all is for your own")
  ok(rows() == "Inner Fire: you | Touch of Weakness: you", rows())
  p.all:Click()
  ok(ShipshapeCharDB.cats.others.picks.fort == true and ShipshapeCharDB.cats.others.picks.might == nil, "and so is Tick all")
''',
"a class's own buffs come first on its pages": r'''
  me("MAGE")
  learn(1459)
  login()
  page("Buffs for others")
  ok(catalog("Buffs for others"):find("# Mage | [x] Arcane Intellect THD | [ ] Dampen Magic (not learned) THD | [ ] Amplify Magic (not learned) THD | # Paladin | - Blessing of Might", 1, true) == 1, catalog("Buffs for others"))
  me("WARRIOR")
  login()
  page("Buffs for yourself")
  ok(catalog("Buffs for yourself"):find("# Warrior | [ ] Battle Shout (not learned) | # Paladin | - Righteous Fury", 1, true) == 1, catalog("Buffs for yourself"))
''',
"a game without class colours or names still lists the classes": r'''
  local game = getmetatable(_G).__index  -- the game's own globals, which the guard holds
  game.RAID_CLASS_COLORS, game.LOCALIZED_CLASS_NAMES_MALE = nil, nil
  priest()
  local p = page("Buffs for others")
  ok(p.rows[1].name:GetText() == "Priest" and p.rows[6].name:GetText() == "Paladin", p.rows[1].name:GetText() .. " / " .. p.rows[6].name:GetText())
''',

# ---- buffs another player cast: grey, and a click casts your own ---------------------------
"a buff another player cast shows grey, and a click casts your own over it": r'''
  priest()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "PRIEST")
  allBuffed()
  ok(blocks() == "" and not ShipshapeWindow.shown, "buffs with no caster the game names: nothing to show: " .. blocks())
  buffBy("party1", "Power Word: Fortitude", "party2")
  ok(blocks() == "Bob: Power Word: Fortitude (theirs)", blocks())
  ok(rows() == "Power Word: Fortitude: from others: Bob", rows())
  clickIcon("Bob", "Power Word: Fortitude")
  ok(lastCast() == "Power Word: Fortitude on party1", lastCast())
  ok(blocks() == "" and not ShipshapeWindow.shown, "it is yours now: " .. blocks())
''',
"on a card what is missing comes before what is someone else's": r'''
  priest()
  join("party1", "Alice", "PRIEST")
  allBuffed()
  buffBy("player", "Power Word: Fortitude", "party1"); buffBy("player", "Divine Spirit", "party1")
  unbuff("player", "Shadow Protection"); unbuff("player", "Touch of Weakness")
  ok(blocks() == "you: Touch of Weakness; Shadow Protection, Power Word: Fortitude (theirs), Divine Spirit (theirs)", blocks())
''',
"someone else's buff that is running out is asked for like a missing one": r'''
  priest()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "PRIEST")
  allBuffed()
  buffBy("party1", "Power Word: Fortitude", "party2", 1)
  ok(blocks() == "Bob: Power Word: Fortitude", blocks())
''',
"the tooltip of a grey icon says whose buff it is": r'''
  priest()
  ShipshapeDB.trainTip = false  -- the trainer's line has its own scenarios
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "PRIEST"); join("party3", "Carl", "ROGUE"); join("party4", "Dana", "MAGE")
  allBuffed()
  buffBy("party1", "Power Word: Fortitude", "party2", 20)
  rows()
  local tip = hoverIcon("Bob", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Bob (from Alice, 20 min left) | Click: cast your own on Bob | Right-click: Prayer of Fortitude", tip)
  unbuff("party3", "Power Word: Fortitude"); unbuff("party4", "Power Word: Fortitude")
  ok(rows() == "Power Word: Fortitude 2: Carl, Dana; from others: Bob", rows())
  tip = hoverIcon("Carl", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Carl | 2 people are missing it | Click: cast on Carl | Right-click: Prayer of Fortitude", "only the missing are counted: " .. tip)
  ok(blocks() == "Bob: Power Word: Fortitude (theirs) | Carl: Power Word: Fortitude | Dana: Power Word: Fortitude", blocks())
  tip = hoverIcon("Bob", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Bob (from Alice, 20 min left) | Click: cast your own on Bob | Right-click: Prayer of Fortitude", "a grey icon doesn't count the missing: " .. tip)
''',
"your own buffs are never grey, whatever the game calls you": r'''
  priest()
  join("party1", "Bob", "WARRIOR")
  raidUp()
  allBuffed()
  buffBy("party1", "Power Word: Fortitude", "raid1")
  buffBy("player", "Inner Fire", "player")
  buffBy("player", "Power Word: Fortitude", "raid1")
  ok(blocks() == "", "raid1 is you: " .. blocks())
''',
"when the game won't say who cast a buff, nothing is grey": r'''
  priest()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "PRIEST")
  allBuffed()
  secretSource = true
  buffBy("party1", "Power Word: Fortitude", "party2")
  ok(blocks() == "", blocks())
''',
"someone else's buff on a person out of reach is faint like any other": r'''
  priest()
  join("party1", "Bob", "WARRIOR", { far = true }); join("party2", "Alice", "PRIEST")
  allBuffed()
  buffBy("party1", "Power Word: Fortitude", "party2")
  ok(blocks() == "Bob: Power Word: Fortitude (far)", blocks())
''',
"a buff that isn't asked for on someone has no grey icon either": r'''
  priest()
  join("party1", "Bob", "WARRIOR", { role = "TANK" }); join("party2", "Alice", "PRIEST", { role = "HEALER" })
  allBuffed()
  page("Buffs for others")
  roleLine("Buffs for others", "Power Word: Fortitude", "TANK")
  buffBy("party1", "Power Word: Fortitude", "party2")
  ok(blocks() == "", "Fortitude was unticked for tanks: " .. blocks())
  roleLine("Buffs for others", "Power Word: Fortitude", "TANK")
  ok(blocks() == "Bob: Power Word: Fortitude (theirs)", "and ticked again it shows: " .. blocks())
''',
"grey icons can be switched off on the settings page": r'''
  priest()
  join("party1", "Bob", "WARRIOR"); join("party2", "Alice", "PRIEST")
  allBuffed()
  buffBy("party1", "Power Word: Fortitude", "party2")
  ok(ShipshapeDB.theirs == true and blocks() == "Bob: Power Word: Fortitude (theirs)", "on to start with: " .. blocks())
  panel().theirs:Click()
  ok(ShipshapeDB.theirs == false and blocks() == "", "off, and saved: " .. blocks())
  panel().theirs:Click()
  ok(ShipshapeDB.theirs == true and panel().theirs:GetChecked() == true and blocks() == "Bob: Power Word: Fortitude (theirs)", blocks())
  login({ theirs = false })
  ok(ShipshapeDB.theirs == false, "kept")
  login({ theirs = "maybe" })
  ok(ShipshapeDB.theirs == true, "nonsense is put right")
''',

# ---- too low level for the buff ---------------------------------------------------------------
"someone too low level for the rank you have gets no icon": r'''
  me("PRIEST"); learn(10938)  -- rank 6, learned at 60: it lands on level 50 and up
  login()
  join("party1", "Bob", "WARRIOR", { level = 49 })
  join("party2", "Alice", "MAGE", { level = 50 })
  ok(blocks() == "you: Power Word: Fortitude | Alice: Power Word: Fortitude", blocks())
  ok(rows() == "Power Word: Fortitude 2: you, Alice", "and he isn't counted: " .. rows())
  ok(hoverIcon("Alice", "Power Word: Fortitude") == "Power Word: Fortitude | Alice | 2 people are missing it | Click: cast on Alice", hoverIcon("Alice", "Power Word: Fortitude"))
  units.party1.level = 50
  advance(4)
  ok(blocks() == "you: Power Word: Fortitude | Bob: Power Word: Fortitude | Alice: Power Word: Fortitude", "he gained a level: " .. blocks())
''',
"a lower rank reaches lower levels": r'''
  priest()  -- rank 2, learned at 12
  allBuffed()
  join("party1", "Bob", "WARRIOR", { level = 1 })
  for _, n in ipairs({ "Shadow Protection", "Fear Ward", "Divine Spirit" }) do buff("party1", n) end
  ok(blocks() == "", "level 1 is too low for rank 2: " .. blocks())
  local o = cmd("debug")
  ok(o:find("Now: nothing is missing; too low level: Bob (level 1) for Power Word: Fortitude (learned at 12).", 1, true), "debug names him, and only for what he lacks: " .. o)
  units.party1.level = 2
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", blocks())
''',
"the highest rank you know is the one that counts": r'''
  me("PRIEST"); learn(1243, 1245, 10938)
  login()
  buff("player", "Power Word: Fortitude")
  join("party1", "Bob", "WARRIOR", { level = 49 })
  ok(blocks() == "", blocks())
  forget(10938)
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", "without rank 6 it is rank 3, from level 14: " .. blocks())
''',
"you are never too low for your own buff": r'''
  me("PRIEST"); learn(10938)
  level = 5
  login()
  ok(blocks() == "you: Power Word: Fortitude", blocks())
''',
"someone too low level who has it from another player gets no grey icon": r'''
  me("PRIEST"); learn(10938)
  login()
  buff("player", "Power Word: Fortitude")
  join("party1", "Bob", "WARRIOR", { level = 49 })
  join("party2", "Alice", "PRIEST")
  buffBy("party1", "Power Word: Fortitude", "party2"); buffBy("party2", "Power Word: Fortitude", "party2")
  ok(blocks() == "Alice: Power Word: Fortitude (theirs)", blocks())
  units.party1.level = 55
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude (theirs) | Alice: Power Word: Fortitude (theirs)", blocks())
''',
"someone too low for the group's version has no right-click": r'''
  me("PRIEST"); learn(10937, 21564)  -- rank 5 lands from level 38, the Prayer's second rank from 50
  login()
  ShipshapeDB.trainTip = false
  buff("player", "Power Word: Fortitude")
  join("party1", "Bob", "WARRIOR", { level = 49 })
  join("party2", "Alice", "MAGE")
  ok(blocks() == "Bob: Power Word: Fortitude | Alice: Power Word: Fortitude", blocks())
  local tip = hoverIcon("Bob", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Bob | 2 people are missing it | Click: cast on Bob", "no right-click line for him: " .. tip)
  clickIcon("Bob", "Power Word: Fortitude", "RightButton")
  ok(lastCast() == "nothing", "and a right-click does nothing: " .. tostring(lastCast()))
  tip = hoverIcon("Alice", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Alice | 2 people are missing it | Click: cast on Alice | Right-click: Prayer of Fortitude", tip)
  clickIcon("Alice", "Power Word: Fortitude", "RightButton")
  ok(lastCast() == "Prayer of Fortitude on party2", lastCast())
  units.party1.level = 50
  unbuff("party1", "Prayer of Fortitude")  -- the mock's Prayer lands on everyone
  ok(blocks() == "Bob: Power Word: Fortitude", blocks())
  tip = hoverIcon("Bob", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Bob | Click: cast on Bob | Right-click: Prayer of Fortitude", "at 50 he has it again: " .. tip)
  clickIcon("Bob", "Power Word: Fortitude", "RightButton")
  ok(lastCast() == "Prayer of Fortitude on party1", lastCast())
''',
"a level the game doesn't tell counts as high enough": r'''
  me("PRIEST"); learn(10938)
  login()
  buff("player", "Power Word: Fortitude")
  join("party1", "Bob", "WARRIOR", { level = 0 })
  ok(blocks() == "Bob: Power Word: Fortitude", "level 0 is the game not knowing: " .. blocks())
  units.party1.level = SECRET
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", "a hidden level: " .. blocks())
  units.party1.level = -1
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", blocks())
  UnitLevel = nil
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", "a game without the question: " .. blocks())
''',
"for a spell the trainer's list doesn't have, the game is asked what level it is learned at": r'''
  SPELLS_SRC = 'ShipshapeSpells = { classic = { PRIEST = "" } }'
  me("PRIEST"); learn(10938)
  login()
  buff("player", "Power Word: Fortitude")
  join("party1", "Bob", "WARRIOR", { level = 49 })
  ok(blocks() == "", "the game says 60: " .. blocks())
  LEARNED_AT[10938] = 0
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", "the game says 0, so nobody is left out: " .. blocks())
  LEARNED_AT[10938] = 60
  secretLevels = true
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", "a hidden answer: " .. blocks())
  secretLevels = false
  C_Spell.GetSpellLevelLearned = function() error("no such spell") end
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", "the question fails: " .. blocks())
  C_Spell.GetSpellLevelLearned = nil
  advance(4)
  ok(blocks() == "Bob: Power Word: Fortitude", "a game without the question: " .. blocks())
''',
"the trainer's list is believed before the game's answer": r'''
  me("PRIEST"); learn(1244)  -- rank 2, learned at 12
  LEARNED_AT[1244] = 60
  login()
  buff("player", "Power Word: Fortitude")
  join("party1", "Bob", "WARRIOR", { level = 10 })
  ok(blocks() == "Bob: Power Word: Fortitude", blocks())
''',
"a blessing too high for someone leaves them the next one": r'''
  SPELLS_SRC = 'ShipshapeSpells = { classic = { PALADIN = "19740:1:40:10;19742:1:14:10" } }'
  me("PALADIN")
  learn(19740, 19742)
  login()
  join("party1", "Bob", "PALADIN", { level = 29 }); join("party2", "Alice", "PALADIN", { level = 30 })
  ok(rows() == "Blessing of Might 2: you, Alice | Blessing of Wisdom 1: Bob", rows())
  units.party1.level = 3
  advance(4)
  ok(rows() == "Blessing of Might 2: you, Alice", "too low for either: " .. rows())
''',
"on Forever a low level is left out the same way": r'''
  forever(); me("PRIEST"); learn(10938)
  login()
  buff("player", "Power Word: Fortitude")
  join("party1", "Bob", "WARRIOR", { level = 49 })
  ok(blocks() == "", blocks())
''',
"debug says who is too low level, and for what": r'''
  me("PRIEST"); learn(10937, 21564)
  login()
  buff("player", "Power Word: Fortitude")
  join("party1", "Bob", "WARRIOR", { level = 20 })
  join("party2", "Alice", "MAGE", { level = 45 })
  local o = cmd("debug")
  ok(o:find("Now: Power Word: Fortitude 1: Alice; too low level: Bob (level 20) for Power Word: Fortitude (learned at 48); Alice (level 45) for Prayer of Fortitude (learned at 60).", 1, true), o)
  units.party1.level, units.party2.level = 60, 60
  out = {}
  advance(4)
  ok(printed() == "Shipshape: Power Word: Fortitude 2: Bob, Alice", "said again when it changes, without the low levels: " .. printed())
''',

# ---- out of range: the button is switched off -------------------------------------------------
"an icon for someone out of range can't be clicked until they come close": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true })
  for _, n in ipairs({ "Shadow Protection", "Fear Ward", "Divine Spirit" }) do buff("party1", n) end
  ok(blocks() == "Bob: Power Word: Fortitude (far)", blocks())
  ok(iconFor("Bob", "Power Word: Fortitude").enabled == false, "switched off")
  clickIcon("Bob", "Power Word: Fortitude")
  ok(lastCast() == "nothing: the button is switched off", tostring(lastCast()))
  clickIcon("Bob", "Power Word: Fortitude", "RightButton")
  ok(lastCast() == "nothing: the button is switched off", "the group version neither: " .. tostring(lastCast()))
  units.party1.far = false
  advance(4)
  ok(iconFor("Bob", "Power Word: Fortitude").enabled == true, "he came close: on again")
  clickIcon("Bob", "Power Word: Fortitude")
  ok(lastCast() == "Power Word: Fortitude on party1", lastCast())
''',
"a button that was off is on again when it is used for someone else": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true })
  for _, n in ipairs({ "Shadow Protection", "Fear Ward", "Divine Spirit" }) do buff("party1", n) end
  ok(blocks() == "Bob: Power Word: Fortitude (far)" and ShipshapeIcon1.enabled == false, "Bob's, off")
  leave("party1")
  unbuff("player", "Fear Ward")
  ok(blocks() == "you: Fear Ward", blocks())
  ok(ShipshapeIcon1.enabled == true, "the same button, now yours")
  clickIcon("you", "Fear Ward")
  ok(lastCast() == "Fear Ward on player", lastCast())
''',
"the tooltip of a switched-off icon says to come closer": r'''
  priest()
  ShipshapeDB.trainTip = false  -- the trainer's line has its own scenarios
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true })
  for _, n in ipairs({ "Shadow Protection", "Fear Ward", "Divine Spirit" }) do buff("party1", n) end
  ok(blocks() == "Bob: Power Word: Fortitude (far)", blocks())
  local tip = hoverIcon("Bob", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Bob (out of range) | Come closer to cast it", "a switched-off button still shows its tooltip: " .. tip)
  units.party1.far = false
  advance(4)
  tip = hoverIcon("Bob", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Bob | Click: cast on Bob | Right-click: Prayer of Fortitude", tip)
''',
"as a fight starts every button is switched on, since none can be changed in one": r'''
  priest({ hideInFight = false })
  ShipshapeDB.trainTip = false
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true })
  for _, n in ipairs({ "Shadow Protection", "Fear Ward", "Divine Spirit" }) do buff("party1", n) end
  ok(blocks() == "Bob: Power Word: Fortitude (far)", blocks())
  ok(iconFor("Bob", "Power Word: Fortitude").enabled == false, "off before the fight")
  fight()
  local b = iconFor("Bob", "Power Word: Fortitude")
  ok(b.enabled == true and b.icon.alpha == 0.35, "on for the fight, and still faint")
  local tip = hoverIcon("Bob", "Power Word: Fortitude")
  ok(tip == "Power Word: Fortitude | Bob (out of range) | Click: cast on Bob | Right-click: Prayer of Fortitude", tip)
  units.party1.far = false
  clickIcon("Bob", "Power Word: Fortitude")
  ok(lastCast() == "Power Word: Fortitude on party1", "he came close in the fight and the click lands: " .. lastCast())
  unbuff("party1", "Power Word: Fortitude")
  units.party1.far = true
  peace()
  ok(blocks() == "Bob: Power Word: Fortitude (far)" and iconFor("Bob", "Power Word: Fortitude").enabled == false, "after the fight it is off again: " .. blocks())
''',

# ---- what the trainer sells: spell tooltips and the level-up line ---------------------------
"a spell's tooltip lists every rank: learned, at the trainer now, or still to come": r'''
  me("PRIEST"); level = 30
  learn(1243, 1244)
  login()
  local want = "Power Word: Fortitude | Rank 1 (level 1) - learned | Rank 2 (level 12) - learned | Rank 3 (level 24) - at your trainer now | Rank 4 (level 36) | Rank 5 (level 48) | Rank 6 (level 60)"
  ok(spellTip(1244) == want, spellTip(1244))
  ok(spellTip(1243) == want, "the same on a lower rank's tooltip: " .. spellTip(1243))
  ok(spellTip(10938) == want, "and on a rank you don't have: " .. spellTip(10938))
  ok(rankLine(1244, 1) == "Rank 1 (level 1) - learned [green]", rankLine(1244, 1))
  ok(rankLine(1244, 2) == "Rank 2 (level 12) - learned [green]", rankLine(1244, 2))
  ok(rankLine(1244, 3) == "Rank 3 (level 24) - at your trainer now [gold]", rankLine(1244, 3))
  ok(rankLine(1244, 4) == "Rank 4 (level 36) [grey]", rankLine(1244, 4))
  ok(rankLine(1244, 6) == "Rank 6 (level 60) [grey]", rankLine(1244, 6))
''',
"a rank you are too low for has its level and nothing more": r'''
  me("PRIEST"); level = 18
  learn(139, 6074)
  login()
  ok(rankCount(6074) == 10, "Renew has ten ranks: " .. rankCount(6074))
  ok(rankLine(6074, 2) == "Rank 2 (level 14) - learned [green]", rankLine(6074, 2))
  ok(rankLine(6074, 3) == "Rank 3 (level 20) [grey]", rankLine(6074, 3))
  ok(rankLine(6074, 4) == "Rank 4 (level 26) [grey]", rankLine(6074, 4))
  ok(tipColour() == "grey", "the last line: " .. tipColour())
''',
"when you are high enough the next rank says the trainer has it now, one rank at a time": r'''
  me("PRIEST"); level = 20
  learn(139, 6074)
  login()
  ok(rankLine(6074, 3) == "Rank 3 (level 20) - at your trainer now [gold]", rankLine(6074, 3))
  level = 31
  ok(rankLine(6074, 3) == "Rank 3 (level 20) - at your trainer now [gold]", rankLine(6074, 3))
  ok(rankLine(6074, 4) == "Rank 4 (level 26) [grey]", "one rank at a time: " .. rankLine(6074, 4))
  learn(6075)
  ok(rankLine(6074, 3) == "Rank 3 (level 20) - learned [green]", rankLine(6074, 3))
  ok(rankLine(6074, 4) == "Rank 4 (level 26) - at your trainer now [gold]", rankLine(6074, 4))
  level = 25
  ok(rankLine(6074, 4) == "Rank 4 (level 26) [grey]", "a level short: " .. rankLine(6074, 4))
  level = 26
  ok(rankLine(6074, 4) == "Rank 4 (level 26) - at your trainer now [gold]", "the level itself: " .. rankLine(6074, 4))
''',
"a rank that only drops as a book says it is not from a trainer": r'''
  me("PRIEST"); level = 60
  learn(139, 6074, 6075, 6076, 6077, 6078, 10927, 10928, 10929)
  login()
  ok(rankLine(10929, 9) == "Rank 9 (level 56) - learned [green]", rankLine(10929, 9))
  ok(rankLine(10929, 10) == "Rank 10 (level 60) - not from a trainer [grey]", rankLine(10929, 10))
  learn(25315)
  ok(rankLine(25315, 10) == "Rank 10 (level 60) - learned [green]", "once you have it, it is learned like the rest: " .. rankLine(25315, 10))
  learn(1243, 1244, 1245, 2791, 10937, 10938)
  ok(spellTip(10938) == "Power Word: Fortitude | Rank 1 (level 1) - learned | Rank 2 (level 12) - learned | Rank 3 (level 24) - learned | Rank 4 (level 36) - learned | Rank 5 (level 48) - learned | Rank 6 (level 60) - learned", spellTip(10938))
''',
"a later rank counts for the ones before it": r'''
  -- The game doesn't always list a lower rank as known once you have a higher one.
  me("PRIEST"); level = 26
  learn(6075)
  login()
  ok(rankLine(6075, 1) == "Rank 1 (level 8) - learned [green]", rankLine(6075, 1))
  ok(rankLine(6075, 2) == "Rank 2 (level 14) - learned [green]", rankLine(6075, 2))
  ok(rankLine(6075, 3) == "Rank 3 (level 20) - learned [green]", rankLine(6075, 3))
  ok(rankLine(6075, 4) == "Rank 4 (level 26) - at your trainer now [gold]", rankLine(6075, 4))
  forget(6075); learn(25315)
  ok(rankLine(25315, 4) == "Rank 4 (level 26) - learned [green]", "the book rank is above them all: " .. rankLine(25315, 4))
  ok(rankLine(25315, 9) == "Rank 9 (level 56) - learned [green]", rankLine(25315, 9))
''',
"a spell you haven't learned lists its ranks too": r'''
  me("PRIEST"); level = 10
  login()
  ok(spellTip(976) == "Shadow Protection | Rank 1 (level 30) | Rank 2 (level 42) | Rank 3 (level 56)", spellTip(976))
  ok(rankLine(1243, 1) == "Rank 1 (level 1) - at your trainer now [gold]", rankLine(1243, 1))
  ok(rankLine(1243, 2) == "Rank 2 (level 12) [grey]", rankLine(1243, 2))
''',
"a spell's lines come under a blank line and Shipshape's name, and a spell with nothing to say gets neither": r'''
  me("PRIEST"); level = 30
  learn(1243, 1244)
  login()
  local function gold() local c = tipHeaderColour; return c and c[1] == 1 and c[2] == 0.82 and c[3] == 0 end
  ok(rankCount(1244) == 6 and tipHeader == "Shipshape" and gold(), "over the ranks, in gold: " .. spellTip(1244))
  ok(rankLine(1244, 3) == "Rank 3 (level 24) - at your trainer now [gold]", "the ranks keep their colours: " .. rankLine(1244, 3))
  ok(macroCount(1244) == 6 and tipHeader == "Shipshape" and gold(), "a macro that shows the spell too: " .. macroTip(1244))
  ok(spellTip(1706) == "Levitate | Learn at level 34" and tipHeader == "Shipshape" and gold(), "over a spell's one line: " .. spellTip(1706))
  learn(1706)
  ok(spellTip(1706) == "Levitate" and tipHeader == nil and #GameTooltip.lines == 1, "nothing at all once there is nothing to buy")
  ok(spellTip(99999) == "spell 99999" and tipHeader == nil, "nor for a spell that isn't your trainer's: " .. spellTip(99999))
  ShipshapeDB.trainTip = false
  ok(spellTip(1244) == "Power Word: Fortitude" and tipHeader == nil and #GameTooltip.lines == 1, "nor with the list switched off")
  ShipshapeDB.trainTip = true
  GameTooltip.AddDoubleLine = nil
  ok(rankCount(1244) == 6 and tipHeader == "Shipshape", "a tooltip that can't write at both sides has the name too")
''',
"a spell without ranks keeps its one line": r'''
  me("PRIEST"); level = 10
  login()
  ok(spellTip(1706) == "Levitate | Learn at level 34" and tipColour() == "grey", spellTip(1706) .. " " .. tipColour())
  level = 34
  ok(spellTip(1706) == "Levitate | At your trainer now" and tipColour() == "gold", spellTip(1706) .. " " .. tipColour())
  learn(1706)
  ok(spellTip(1706) == "Levitate", "nothing once you have it: " .. spellTip(1706))
''',
"a talent's first rank is not from a trainer, and its later ranks wait for it": r'''
  me("PRIEST"); level = 40
  login()
  ok(spellTip(17311) == "Mind Flay | Rank 1 - not from a trainer | Rank 2 (level 28) | Rank 3 (level 36) | Rank 4 (level 44) | Rank 5 (level 52) | Rank 6 (level 60)", spellTip(17311))
  ok(rankLine(17311, 1) == "Rank 1 - not from a trainer [grey]", "no level is known for it, so none is written: " .. rankLine(17311, 1))
  ok(rankLine(17311, 2) == "Rank 2 (level 28) [grey]", "no talent, nothing to buy: " .. rankLine(17311, 2))
  ok(rankLine(14818, 1) == "Rank 1 - not from a trainer [grey]" and rankLine(14752, 2) == "Rank 2 (level 40) [grey]", "on Classic Era Divine Spirit is one: " .. rankLine(14818, 1))
  learn(15407, 14752)
  ok(rankLine(15407, 1) == "Rank 1 - learned [green]", rankLine(15407, 1))
  ok(rankLine(15407, 2) == "Rank 2 (level 28) - at your trainer now [gold]", rankLine(15407, 2))
  ok(rankLine(15407, 3) == "Rank 3 (level 36) [grey]", rankLine(15407, 3))
  ok(rankLine(14752, 2) == "Rank 2 (level 40) - at your trainer now [gold]", rankLine(14752, 2))
''',
"a rank no trainer sells in the middle holds back the ones after it": r'''
  SPELLS_SRC = 'ShipshapeSpells = { classic = { PRIEST = "1243:1:1:10,1244:2:12:,1245:3:24:5000" } }'
  me("PRIEST"); level = 60
  learn(1243)
  login()
  ok(spellTip(1243) == "Power Word: Fortitude | Rank 1 (level 1) - learned | Rank 2 (level 12) - not from a trainer | Rank 3 (level 24)", spellTip(1243))
  learn(1244)
  ok(spellTip(1243) == "Power Word: Fortitude | Rank 1 (level 1) - learned | Rank 2 (level 12) - learned | Rank 3 (level 24) - at your trainer now", spellTip(1243))
''',
"a spell with one rank is listed like the others": r'''
  SPELLS_SRC = 'ShipshapeSpells = { classic = { PRIEST = "1243:1:1:10" } }'
  me("PRIEST"); level = 5
  login()
  cmd("debug")
  out = {}
  ok(spellTip(1243) == "Power Word: Fortitude | Rank 1 (level 1) - at your trainer now", spellTip(1243))
  ok(printed() == "Shipshape: spell 1243: 1 rank listed, Rank 1 at your trainer now", printed())
  learn(1243)
  ok(spellTip(1243) == "Power Word: Fortitude | Rank 1 (level 1) - learned", spellTip(1243))
''',
"a mage's water: the last ranks are books": r'''
  me("MAGE"); level = 60
  for _, id in ipairs({ 5504, 5505, 5506, 6127, 10138 }) do known[id] = true end  -- not the mock's spells, so not through learn()
  login()
  ok(rankCount(5504) == 8, "eight ranks: " .. rankCount(5504))
  ok(rankLine(5504, 5) == "Rank 5 (level 40) - learned [green]", rankLine(5504, 5))
  ok(rankLine(5504, 6) == "Rank 6 (level 50) - at your trainer now [gold]", rankLine(5504, 6))
  ok(rankLine(5504, 7) == "Rank 7 (level 60) - not from a trainer [grey]", rankLine(5504, 7))
  ok(rankLine(5504, 8) == "Rank 8 (level 60) - not from a trainer [grey]", rankLine(5504, 8))
''',
"spells of other classes and spells no trainer sells get no lines": r'''
  me("PRIEST"); level = 10
  login()
  ok(spellTip(1459) == "Arcane Intellect", "a mage's: " .. spellTip(1459))
  ok(spellTip(21562) == "Prayer of Fortitude", "a book: " .. spellTip(21562))
  ok(spellTip(433) == "Food", spellTip(433))
  me("MAGE"); learn(1459)
  login()
  ok(spellTip(1459) == "Arcane Intellect | Rank 1 (level 1) - learned | Rank 2 (level 14) | Rank 3 (level 28) | Rank 4 (level 42) | Rank 5 (level 56)", "for a mage it is the trainer's: " .. spellTip(1459))
  ok(spellTip(139) == "Renew", "and a priest's is not: " .. spellTip(139))
''',
"on Forever the list is Forever's own": r'''
  forever(); me("PRIEST"); level = 20
  login()
  ok(spellTip(14752) == "Divine Spirit | Rank 1 (level 30) | Rank 2 (level 40) | Rank 3 (level 50) | Rank 4 (level 60)", "sold there, a talent on Classic Era: " .. spellTip(14752))
  ok(spellTip(6346) == "Fear Ward | At your trainer now", spellTip(6346))
''',
"a rank with more than one number is learned by any of them, and no price is written": r'''
  forever(); me("ROGUE"); level = 60
  login()
  ok(spellTip(1241582) == "spell 1241582 | Rank 1 (level 40) - not from a trainer | Rank 2 (level 50) | Rank 3 (level 60)", "Mutilate's first rank isn't the trainer's: " .. spellTip(1241582))
  known[399961] = true  -- not one of the mock's spells, so not through learn()
  ok(spellTip(1241582) == "spell 1241582 | Rank 1 (level 40) - learned | Rank 2 (level 50) - at your trainer now | Rank 3 (level 60)", "either number of the first rank will do: " .. spellTip(1241582))
  ok(rankCount(399956) == 3 and rankLine(399956, 2) == "Rank 2 (level 50) - at your trainer now [gold]", "and each number's tooltip has the list: " .. spellTip(399956))
  SPELLS_SRC = 'ShipshapeSpells = { classic = { PRIEST = "1243:1:1:0,1244:2:12:10000" } }'
  tocVersion = 11509
  me("PRIEST"); level = 12
  login()
  ok(spellTip(1243) == "Power Word: Fortitude | Rank 1 (level 1) - at your trainer now | Rank 2 (level 12)", "one that costs nothing is still the trainer's: " .. spellTip(1243))
  learn(1243)
  ok(spellTip(1243) == "Power Word: Fortitude | Rank 1 (level 1) - learned | Rank 2 (level 12) - at your trainer now", "and a dear one reads the same: " .. spellTip(1243))
''',
"a tooltip that can't write at both sides gets each rank on one line": r'''
  GameTooltip.AddDoubleLine = nil
  me("PRIEST"); level = 30
  learn(1243, 1244)
  login()
  ok(spellTip(1244) == "Power Word: Fortitude | Rank 1 (level 1): learned | Rank 2 (level 12): learned | Rank 3 (level 24): at your trainer now | Rank 4 (level 36) | Rank 5 (level 48) | Rank 6 (level 60)", spellTip(1244))
  ok(rankLine(1244, 1) == "Rank 1 (level 1): learned [green]" and rankLine(1244, 3) == "Rank 3 (level 24): at your trainer now [gold]", rankLine(1244, 3))
''',
"the new tooltip call is used when the game has it, and only that": r'''
  me("PRIEST"); level = 18; learn(139, 6074)
  login()
  ok(#tipCalls[Enum.TooltipDataType.Spell] == 1 and tipCalls[Enum.TooltipDataType.Item] == nil, "one call, for spells")
  ok(#tipCalls[Enum.TooltipDataType.Macro] == 1, "and one for macros")
  ok(GameTooltip.hooks.OnTooltipSetSpell == nil, "and no second way")
''',
"a client without the new tooltip calls is hooked the old way": r'''
  TooltipDataProcessor = nil
  me("PRIEST"); level = 20; learn(139, 6074)
  login()
  ok(#(GameTooltip.hooks.OnTooltipSetSpell or {}) == 1, "hooked once")
  ok(rankCount(6074) == 10 and rankLine(6074, 3) == "Rank 3 (level 20) - at your trainer now [gold]", rankLine(6074, 3))
''',
"a spell number the game hides adds nothing and breaks nothing": r'''
  forever(); me("PRIEST"); level = 20
  login()
  local call = tipCalls[Enum.TooltipDataType.Spell][1]
  GameTooltip.lines = { "Something" }
  call(GameTooltip, { id = SECRET })
  call(GameTooltip, nil)
  call(GameTooltip, {})
  call(GameTooltip, { id = "139" })
  ok(#GameTooltip.lines == 1, list(GameTooltip.lines))
  local shut = { IsForbidden = function() return true end, AddLine = function() error("touched a tooltip addons may not touch") end,
                 AddDoubleLine = function() error("touched a tooltip addons may not touch") end }
  call(shut, { id = 1243 })
  call(nil, { id = 1243 })
''',
"a macro that shows a spell lists its ranks too": r'''
  me("PRIEST"); level = 20; learn(139, 6074)
  login()
  local spell = spellTip(6074)
  ok(macroTip(6074) == spell, "the macro: " .. macroTip(6074) .. " / the spell: " .. spell)
  ok(macroCount(6074) == 10, "every rank: " .. macroTip(6074))
  ok(macroLine(6074, 1) == "Rank 1 (level 8) - learned [green]", macroLine(6074, 1))
  ok(macroLine(6074, 3) == "Rank 3 (level 20) - at your trainer now [gold]", macroLine(6074, 3))
  ok(macroTip(1706) == "Levitate | Learn at level 34", "a spell without ranks keeps its one line: " .. macroTip(1706))
  ok(macroTip(1459) == "Arcane Intellect", "another class's spell: " .. macroTip(1459))
  panel().trainTip:Click()
  ok(macroTip(6074) == "Renew", "and nothing with the box unticked: " .. macroTip(6074))
''',
"a macro that shows an item, or nothing a spell can be read from, gets no ranks": r'''
  me("PRIEST"); level = 20; learn(139, 6074)
  login()
  local kinds = Enum.TooltipDataType
  ok(macroTip(6074, kinds.Item) == "Renew", "an item with a spell's number: " .. macroTip(6074, kinds.Item))
  local call = tipCalls[kinds.Macro][1]
  local odd = {
    { type = kinds.Macro },
    { type = kinds.Macro, lines = {} },
    { type = kinds.Macro, lines = "Renew" },
    { type = kinds.Macro, lines = 7 },
    { type = kinds.Macro, lines = { "Renew" } },
    { type = kinds.Macro, lines = { 7 } },
    { type = kinds.Macro, lines = { { leftText = "Renew" } } },
    { type = kinds.Macro, lines = { { tooltipType = kinds.Spell } } },
    { type = kinds.Macro, lines = { { tooltipType = kinds.Spell, tooltipID = "6074" } } },
    { type = kinds.Macro, lines = { { tooltipID = 6074 } } },
    { type = kinds.Macro, lines = { { tooltipType = SECRET, tooltipID = 6074 } } },
    { type = kinds.Macro, lines = { { tooltipType = kinds.Spell, tooltipID = SECRET } } },
    { type = kinds.Macro, lines = { SECRET } },
    { type = kinds.Macro, lines = SECRET },
    { type = kinds.Macro, lines = { { leftText = "Something" }, { tooltipType = kinds.Spell, tooltipID = 6074 } } },
  }
  for i, data in ipairs(odd) do
    ok(macroTip(6074, nil, data) == "Renew", "odd shape " .. i .. ": " .. list(GameTooltip.lines))
  end
  GameTooltip.lines = { "Something" }
  call(GameTooltip, nil)
  call(GameTooltip, "a macro")
  call(GameTooltip, SECRET)
  ok(#GameTooltip.lines == 1, list(GameTooltip.lines))
  local good = { type = kinds.Macro, lines = { { tooltipType = kinds.Spell, tooltipID = 6074 } } }
  local shut = { IsForbidden = function() return true end, AddLine = function() error("touched a tooltip addons may not touch") end,
                 AddDoubleLine = function() error("touched a tooltip addons may not touch") end }
  call(shut, good)
  call(nil, good)
''',
"a client without the new tooltip calls lists a macro's ranks by its old hook": r'''
  TooltipDataProcessor = nil
  me("PRIEST"); level = 20; learn(139, 6074)
  login()
  ok(macroCount(6074) == 10 and macroLine(6074, 3) == "Rank 3 (level 20) - at your trainer now [gold]", macroTip(6074))
  ok(macroCount(6074, Enum.TooltipDataType.Item) == 0, "not for an item: " .. macroTip(6074, Enum.TooltipDataType.Item))
  local text = cmd("debug")
  ok(text:find("Spell tooltips: hooked. Macro tooltips: the same hook.", 1, true), text)
''',
"a game with no kind of tooltip for macros still lists a spell's ranks": r'''
  Enum.TooltipDataType.Macro = nil
  local add, asked = TooltipDataProcessor.AddTooltipPostCall, 0
  TooltipDataProcessor.AddTooltipPostCall = function(kind, fn)
    asked = asked + 1
    must(kind ~= nil, "asked the game for a kind of tooltip it doesn't have")
    add(kind, fn)
  end
  me("PRIEST"); level = 20; learn(139, 6074)
  login()
  ok(asked == 1, "asked for spells only: " .. asked)
  ok(rankCount(6074) == 10, spellTip(6074))
  ok(macroTip(6074) == "Renew", macroTip(6074))
  local text = cmd("debug")
  ok(text:find("Spell tooltips: hooked. Macro tooltips: this game gave no way to add to them.", 1, true), text)
''',
"a game that refuses the call for macros still lists a spell's ranks": r'''
  local add = TooltipDataProcessor.AddTooltipPostCall
  TooltipDataProcessor.AddTooltipPostCall = function(kind, fn)
    if kind == Enum.TooltipDataType.Macro then error("no such kind of tooltip") end
    add(kind, fn)
  end
  me("PRIEST"); level = 20; learn(139, 6074)
  login()
  ok(rankCount(6074) == 10, spellTip(6074))
  ok(GameTooltip.hooks.OnTooltipSetSpell == nil, "and the old hook isn't added beside the new one")
  local text = cmd("debug")
  ok(text:find("Spell tooltips: hooked. Macro tooltips: this game gave no way to add to them.", 1, true), text)
''',
"a game that gives no way to add to tooltips says so for both": r'''
  TooltipDataProcessor = nil
  function GameTooltip:HookScript() error("no such script") end
  me("PRIEST"); level = 20; learn(139, 6074)
  login()
  ok(spellTip(6074) == "Renew" and macroTip(6074) == "Renew", spellTip(6074))
  local text = cmd("debug")
  ok(text:find("Spell tooltips: this game gave no way to add to them. Macro tooltips: this game gave no way to add to them.", 1, true), text)
''',
"debug says what a macro's tooltip held, once": r'''
  me("PRIEST"); level = 18; learn(139, 6074)
  login()
  local kinds = Enum.TooltipDataType
  macroTip(6074, kinds.Item)
  cmd("debug")
  out = {}
  macroTip(6074, kinds.Item)
  ok(printed() == "Shipshape: a macro's tooltip shows no spell (kind 0, number 6074)", "what was shown with debug off isn't remembered: " .. printed())
  out = {}
  macroTip(6074, nil, { type = kinds.Macro, lines = { { tooltipType = kinds.Spell, tooltipID = "6074" } } })
  ok(printed() == "Shipshape: a macro's tooltip shows no spell (kind 1, number 6074)", "a number written as a text: " .. printed())
  out = {}
  macroTip(6074, nil, { type = kinds.Macro, lines = { { tooltipType = kinds.Spell } } })
  ok(printed() == "Shipshape: a macro's tooltip shows no spell (kind 1, number none)", printed())
  out = {}
  macroTip(6074); macroTip(6074)
  ok(printed() == "Shipshape: spell 6074 in a macro: 10 ranks listed, Rank 3 at level 20", printed())
  out = {}
  spellTip(6074)
  ok(printed() == "Shipshape: spell 6074: 10 ranks listed, Rank 3 at level 20", "the spell by itself is said apart: " .. printed())
  out = {}
  macroTip(6074, kinds.Item); macroTip(6074, kinds.Item)
  ok(printed() == "Shipshape: a macro's tooltip shows no spell (kind 0, number 6074)", printed())
  out = {}
  macroTip(6074, nil, { type = kinds.Macro, lines = {} })
  ok(printed() == "Shipshape: a macro's tooltip shows no spell (kind none, number none)", printed())
  out = {}
  macroTip(6074, nil, { type = kinds.Macro, lines = { { tooltipType = SECRET, tooltipID = SECRET } } })
  ok(printed() == "Shipshape: a macro's tooltip shows no spell (kind hidden, number hidden)", printed())
  out = {}
  macroTip(6074, nil, { type = kinds.Macro, lines = { { tooltipType = kinds.Spell, tooltipID = SECRET } } })
  ok(printed() == "Shipshape: a macro's tooltip shows no spell (kind 1, number hidden)", printed())
  out = {}
  macroTip(1459)
  ok(printed() == "Shipshape: spell 1459 in a macro: not on your trainer's list", printed())
  cmd("debug")
  out = {}
  macroTip(6074); macroTip(6074, kinds.Item)
  ok(printed() == "", "nothing with debug off: " .. printed())
''',
"at a level-up one line says what the trainer has now": r'''
  me("PRIEST"); level = 11
  learn(1243, 17, 594, 586, 139, 8092, 2006, 2053, 591)
  login()
  out = {}
  levelUp(12)
  ok(printed() == "Shipshape: at level 12 your trainer has Inner Fire (Rank 1), Power Word: Fortitude (Rank 2) and Power Word: Shield (Rank 2).", printed())
''',
"the level-up line counts what you left unbought before": r'''
  me("PRIEST"); level = 11
  learn(1243, 17, 594, 8092, 2006, 2053, 591)  -- no Fade and no Renew, both sold from level 8
  login()
  out = {}
  levelUp(12)
  ok(printed() == "Shipshape: at level 12 your trainer has Inner Fire (Rank 1), Power Word: Fortitude (Rank 2) and Power Word: Shield (Rank 2). 2 more from earlier levels.", printed())
''',
"a level with nothing new at the trainer says nothing": r'''
  me("PRIEST"); level = 12
  learn(1243, 17, 594, 8092, 2006, 2053, 591)
  login()
  out = {}
  levelUp(13)
  ok(printed() == "", "nothing is sold from level 13: " .. printed())
''',
"one new spell is named alone, two with and": r'''
  me("PRIEST"); level = 5
  learn(1243, 589, 2052)
  login()
  out = {}
  levelUp(6)
  ok(printed() == "Shipshape: at level 6 your trainer has Power Word: Shield (Rank 1).", "Smite's second rank waits for the first: " .. printed())
  me("PRIEST"); level = 5
  learn(1243, 589, 2052, 585)
  login()
  out = {}
  levelUp(6)
  ok(printed() == "Shipshape: at level 6 your trainer has Power Word: Shield (Rank 1) and Smite (Rank 2).", printed())
''',
"a spell this game has no name for is left out of the line": r'''
  me("PRIEST"); level = 11
  learn(1243, 17, 594, 586, 139, 8092, 2006, 2053, 591)
  login()
  SPELLS[588] = nil
  out = {}
  levelUp(12)
  ok(printed() == "Shipshape: at level 12 your trainer has Power Word: Fortitude (Rank 2) and Power Word: Shield (Rank 2).", printed())
''',
"the tooltip knows your new level before the game's own number moves": r'''
  me("PRIEST"); level = 19; learn(139, 6074)
  login()
  ok(rankLine(6074, 3) == "Rank 3 (level 20) [grey]", rankLine(6074, 3))
  fire("PLAYER_LEVEL_UP", 20)  -- UnitLevel still says 19
  ok(rankLine(6074, 3) == "Rank 3 (level 20) - at your trainer now [gold]", rankLine(6074, 3))
''',
"the tooltip's ranks and the level-up line each have a box on the settings page": r'''
  me("PRIEST"); level = 11; learn(1243, 17)
  login()
  panel():Show()
  ok(ShipshapeDB.trainTip == true and ShipshapeDB.trainSay == true, "both on to start with")
  ok(panel().trainTip:GetChecked() == true and panel().trainSay:GetChecked() == true, "and ticked")
  panel().trainTip:Click()
  ok(ShipshapeDB.trainTip == false and spellTip(1243) == "Power Word: Fortitude", "no ranks: " .. spellTip(1243))
  ok(spellTip(1706) == "Levitate", "and no line on a spell without ranks: " .. spellTip(1706))
  out = {}
  levelUp(12)
  ok(printed():find("your trainer has", 1, true), "the level-up line has its own box: " .. printed())
  panel().trainSay:Click()
  out = {}
  levelUp(12)  -- the same level again would say the same again
  ok(ShipshapeDB.trainSay == false and printed() == "", printed())
  panel().trainTip:Click()
  ok(ShipshapeDB.trainTip == true and rankCount(1243) == 6, "the ranks are back: " .. spellTip(1243))
  ok(rankLine(1243, 2) == "Rank 2 (level 12) - at your trainer now [gold]", rankLine(1243, 2))
  ok(spellTip(1706) == "Levitate | Learn at level 34", spellTip(1706))
  login({ trainTip = false, trainSay = false })
  panel():Show()
  ok(ShipshapeDB.trainTip == false and ShipshapeDB.trainSay == false, "kept")
  ok(panel().trainTip:GetChecked() == false and panel().trainSay:GetChecked() == false, "and the boxes show it")
  login({ trainTip = "no", trainSay = 0 })
  ok(ShipshapeDB.trainTip == true and ShipshapeDB.trainSay == true, "nonsense is put right")
''',
"Shipshape's own icons keep to one line: the next rank": r'''
  me("PRIEST"); level = 24; learn(1244)
  login()
  join("party1", "Bob", "WARRIOR")
  ok(rows() == "Power Word: Fortitude 2: you, Bob", rows())
  ok(hover(1):find(" | Rank 3 at your trainer now", 1, true), hover(1))
  ok(not hover(1):find("Rank 1", 1, true) and not hover(1):find("learned", 1, true), "no list of ranks there: " .. hover(1))
  level = 23
  ok(hover(1):find(" | Rank 3 at level 24", 1, true), hover(1))
  panel().trainTip:Click()
  ok(not hover(1):find("Rank 3", 1, true), "and not with the box unticked: " .. hover(1))
''',
"a spell's tooltip says what your talents change, above its ranks": r'''
  me("PRIEST"); level = 60
  SPELLS[139] = { name = "Renew" }
  learn(139)
  talent(406, 14908, "Improved Renew", 3, 3)
  talent(341, 14520, "Mental Agility", 4, 5)
  talent(404, 14898, "Spiritual Healing", 0, 5)
  login()
  local t = spellTip(139)
  ok(t:find("^Renew | Improved Renew %(3/3%) %- %+15%% healing | Mental Agility %(4/5%) %- %-8%% cost | Rank 1 %(level 8%) %- learned | Rank 2 "), t)
  ok(not t:find("Spiritual Healing", 1, true), "a talent without a point says nothing: " .. t)
  ok(tipHeader == "Shipshape" and colourOf(tipHeaderColour) == "gold", "one heading over both")
  ok(rankLine(139, 1) == "Improved Renew (3/3) - +15% healing [grey/green]", rankLine(139, 1))
  ok(GameTooltip.colours[2][1] == 1, "the talent's name is white")
  -- Every rank of the spell has the lines.
  SPELLS[6075] = { name = "Renew" }
  ok(spellTip(6075):find("Improved Renew (3/3) - +15% healing", 1, true), spellTip(6075))
''',
"nothing is added to a spell no talent of yours changes": r'''
  me("PRIEST"); level = 60
  SPELLS[139], SPELLS[2006] = { name = "Renew" }, { name = "Resurrection" }
  talent(406, 14908, "Improved Renew", 0, 3)
  talent(481, 15273, "Improved Mind Blast", 5, 5)
  login({ trainTip = false })
  ok(spellTip(139) == "Renew" and tipHeader == nil, "no point in the talent: " .. spellTip(139))
  ok(spellTip(2006) == "Resurrection" and tipHeader == nil, spellTip(2006))
  points(406, 1)
  fire("CHARACTER_POINTS_CHANGED", -1)
  ok(spellTip(139) == "Renew | Improved Renew (1/3) - +5% healing" and tipHeader == "Shipshape", spellTip(139))
''',
"a talent that changes two things has a line for each, under its name once": r'''
  TALENTS_SRC = 'ShipshapeTalents = { classic = { PRIEST = "139/6074,17#9:14908|healing~+5%/+10%~1|cost~-2%/-4%~1,2|range~+3 yd/+6 yd~2" } }'
  me("PRIEST")
  SPELLS[139], SPELLS[17] = { name = "Renew" }, { name = "Power Word: Shield" }
  talent(9, 14908, "Improved Renew", 2, 2)
  login({ trainTip = false })
  ok(spellTip(139) == "Renew | Improved Renew (2/2) - +10% healing |   - -4% cost", spellTip(139))
  ok(spellTip(17) == "Power Word: Shield | Improved Renew (2/2) - -4% cost |   - +6 yd range", spellTip(17))
''',
"your talents are asked for once, and again when they change": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(406, 14908, "Improved Renew", 1, 3)
  login({ trainTip = false })
  ok(talentAsks == 0, "not asked before a tooltip needs them")
  spellTip(139); spellTip(139); spellTip(139)
  ok(talentAsks == 1, "asked " .. talentAsks .. " times for three tooltips")
  points(406, 2)
  ok(spellTip(139):find("(1/3)", 1, true), "what the game hasn't said yet isn't known")
  for i, e in ipairs({ "CHARACTER_POINTS_CHANGED", "PLAYER_TALENT_UPDATE", "ACTIVE_TALENT_GROUP_CHANGED", "TRAIT_CONFIG_UPDATED" }) do
    fire(e)
    spellTip(139)
    ok(talentAsks == 1 + i, e .. " didn't make it ask again")
  end
  ok(spellTip(139):find("(2/3) - +10% healing", 1, true), spellTip(139))
  -- And in case the game never says: what it knows goes stale after a while.
  points(406, 3)
  advance(31)
  ok(spellTip(139):find("(3/3) - +15% healing", 1, true), spellTip(139))
''',
"before the game has your talents, it is asked again": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  login({ trainTip = false })
  ok(spellTip(139) == "Renew", spellTip(139))
  talent(406, 14908, "Improved Renew", 3, 3)
  ok(spellTip(139) == "Renew | Improved Renew (3/3) - +15% healing", "the talents came later: " .. spellTip(139))
''',
"a talent the game numbers differently is found by its name": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(0, 14908, "Improved Renew", 2, 3)
  login({ trainTip = false })
  ok(spellTip(139) == "Renew | Improved Renew (2/3) - +10% healing", spellTip(139))
''',
"a rank the game hides is no rank": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(406, 14908, "Improved Renew", 2, 3)
  secretRanks = true
  login({ trainTip = false })
  ok(spellTip(139) == "Renew", spellTip(139))
  forever()
  login({ trainTip = false })
  ok(spellTip(139) == "Renew", "Forever: " .. spellTip(139))
''',
"a macro that shows a spell has the talent lines too": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(406, 14908, "Improved Renew", 3, 3)
  login({ trainTip = false })
  ok(macroTip(139) == "Renew | Improved Renew (3/3) - +15% healing", macroTip(139))
''',
"Forever: talents are read from the tree of traits": r'''
  forever(); me("PRIEST"); level = 60
  SPELLS[139], SPELLS[17] = { name = "Renew" }, { name = "Power Word: Shield" }
  talent(14908, 14908, "Improved Renew", 2, 3)
  talent(14520, 14520, "Mental Agility", 3, 3)
  talent(402000, 402000, "Soul Warding", 1, 1)
  talent(15273, 15273, "Improved Mind Blast", 0, 5)
  login({ trainTip = false })
  ok(spellTip(139) == "Renew | Improved Renew (2/3) - +10% healing over time | Mental Agility (3/3) - -10% cost", spellTip(139))
  ok(spellTip(17) == "Power Word: Shield | Mental Agility (3/3) - -10% cost | Soul Warding (1/1) - -4s cooldown |   - -15% cost", spellTip(17))
  ok(talentAsks == 1, "asked " .. talentAsks .. " times")
  points(14908, 3)
  fire("TRAIT_CONFIG_UPDATED", 77)
  ok(spellTip(139):find("Improved Renew (3/3) - +15% healing over time", 1, true), spellTip(139))
''',
"Forever: a spell whose healing a hidden spell does has the talent's line": r'''
  -- Prayer of Mending is cast as 401859 and heals through 401863, the spell
  -- Twin Disciplines is tied to. A priest saw no Twin Disciplines on it (0.12.0).
  forever(); me("PRIEST")
  SPELLS[401859], SPELLS[402174] = { name = "Prayer of Mending" }, { name = "Penance" }
  talent(1225132, 1225132, "Twin Disciplines", 5, 5)
  talent(14520, 14520, "Mental Agility", 3, 3)
  login({ trainTip = false })
  ok(spellTip(401859) == "Prayer of Mending | Mental Agility (3/3) - -10% cost | Twin Disciplines (5/5) - +5% healing", spellTip(401859))
  ok(spellTip(402174) == "Penance | Twin Disciplines (5/5) - +5% damage |   - +5% healing", spellTip(402174))
''',
"Forever: without the calls for traits nothing is added and nothing breaks": r'''
  forever(); me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(14908, 14908, "Improved Renew", 2, 3)
  C_Traits.GetNodeInfo = function() error("no such node") end
  login({ trainTip = false })
  ok(spellTip(139) == "Renew", spellTip(139))
  C_Traits = nil
  login({ trainTip = false })
  ok(spellTip(139) == "Renew", spellTip(139))
  for k in pairs(C_SpecializationInfo) do C_SpecializationInfo[k] = nil end
  login({ trainTip = false })
  ok(spellTip(139) == "Renew", spellTip(139))
''',
"a talent's tooltip lists the spells it changes": r'''
  me("PRIEST")
  SPELLS[139], SPELLS[14914], SPELLS[585], SPELLS[15237], SPELLS[596] = { name = "Renew" }, { name = "Holy Fire" }, { name = "Smite" }, { name = "Holy Nova" }, { name = "Prayer of Healing" }
  talent(406, 14908, "Improved Renew", 2, 3)
  talent(1635, 27789, "Holy Reach", 1, 2)
  login()
  ok(talentTip(406) == "Improved Renew | Rank 2/3 | What the talent does. | Renew - +10% healing", talentTip(406))
  ok(tipHeader == "Shipshape", "under Shipshape's name")
  ok(tipColours[4] == "grey/green" and tipRaw[4][1] == 1, "the spell in white, the change in green: " .. tipColours[4])
  ok(GameTooltip.shown, "and the tooltip is drawn again, to fit the new lines")
  ok(talentTip(1635) == "Holy Reach | Rank 1/2 | What the talent does. | Holy Fire - +10% range | Smite - +10% range | Holy Nova - +10% radius | Prayer of Healing - +10% radius", talentTip(1635))
''',
"a talent without a point shows its first rank, in grey": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(406, 14908, "Improved Renew", 0, 3)
  login()
  ok(talentTip(406) == "Improved Renew | Rank 0/3 | What the talent does. | With one point: | Renew - +5% healing", talentTip(406))
  ok(tipColours[4] == "grey" and tipColours[5] == "grey", tipColours[4] .. ", " .. tipColours[5])
  ok(tipRaw[5][1] == 0.6 and tipRaw[5].right[1] == 0.6, "grey at both sides")
''',
"a talent that changes many spells lists five and counts the rest": r'''
  me("PRIEST")
  for _, id in ipairs({ 552, 528, 2944, 527, 14752, 2651, 586, 6346, 13896, 9035, 15237, 588, 453, 10060, 17, 27683, 27681, 8122, 139, 976, 589, 15473, 18137, 15487, 2652, 15286 }) do
    SPELLS[id] = { name = "Spell " .. id }
  end
  talent(341, 14520, "Mental Agility", 5, 5)
  login()
  ok(talentTip(341) == "Mental Agility | Rank 5/5 | What the talent does. | Spell 552 - -10% cost | Spell 528 - -10% cost | Spell 2944 - -10% cost | Spell 527 - -10% cost | Spell 14752 - -10% cost | and 24 more", talentTip(341))
  ok(tipColours[9] == "grey", tipColours[9])
''',
"six spells are listed whole": r'''
  TALENTS_SRC = 'ShipshapeTalents = { classic = { PRIEST = "1,2,3,4,5,6,7#9:14908|cost~-2%~1,2,3,4,5,6;8:14520|cost~-2%~1,2,3,4,5,6,7" } }'
  me("PRIEST")
  for id = 1, 7 do SPELLS[id] = { name = "Spell " .. id } end
  talent(9, 14908, "Six", 1, 1)
  talent(8, 14520, "Seven", 1, 1)
  login()
  ok(talentTip(9) == "Six | Rank 1/1 | What the talent does. | Spell 1 - -2% cost | Spell 2 - -2% cost | Spell 3 - -2% cost | Spell 4 - -2% cost | Spell 5 - -2% cost | Spell 6 - -2% cost", talentTip(9))
  ok(talentTip(8):find("Spell 5 %- %-2%% cost | and 2 more$"), talentTip(8))
''',
"a talent Shipshape has nothing on gets nothing": r'''
  me("PRIEST")
  talent(99001, 14892, "Inspiration", 3, 3)
  talent(406, 14908, "Improved Renew", 3, 3)
  login()
  ok(talentTip(99001) == "Inspiration | Rank 3/3 | What the talent does." and tipHeader == nil, talentTip(99001))
  -- Someone else's talents, in the inspect window: their points aren't yours.
  ok(talentTip(406, true) == "Improved Renew | Rank 3/3 | What the talent does." and tipHeader == nil, talentTip(406, true))
''',
"a spell the game doesn't know is left off a talent's list": r'''
  me("PRIEST")
  SPELLS[14914], SPELLS[596] = { name = "Holy Fire" }, { name = "Prayer of Healing" }
  SPELLS[585], SPELLS[591], SPELLS[598] = nil, nil, nil
  talent(1635, 27789, "Holy Reach", 2, 2)
  login()
  local t = talentTip(1635)
  ok(t:find("Holy Fire - +20% range", 1, true) and t:find("Prayer of Healing - +20% radius", 1, true), t)
  ok(not t:find("Smite", 1, true), t)
''',
"if the game fills a talent's tooltip as a spell too, Shipshape's name is there once": r'''
  -- Mind Flay is a talent and a spell with ranks: its first rank is the talent's.
  TALENTS_SRC = 'ShipshapeTalents = { classic = { PRIEST = "15407/17311,17#501:15407|range~+3 yd~2;9:14908|cost~-5%~1" } }'
  me("PRIEST"); level = 60
  SPELLS[17] = { name = "Power Word: Shield" }
  talent(501, 15407, "Mind Flay", 1, 1)
  talent(9, 14908, "Cheaper", 1, 1)
  learn(15407)
  talentSpellCalls = true
  login()
  local t = talentTip(501)
  ok(tipHeader == "Shipshape", "a heading")
  local names = 0
  for _, l in ipairs(GameTooltip.lines) do if plain(l) == "Shipshape" then names = names + 1 end end
  ok(names == 0, "and only the one: " .. t)
  ok(t:find("Cheaper (1/1) - -5% cost | Rank 1 - learned", 1, true), "the spell's lines: " .. t)
  ok(t:find(" | Power Word: Shield %- %+3 yd range$"), "then the talent's: " .. t)
  -- The next tooltip starts afresh.
  ok(spellTip(15407):find("^Mind Flay | Cheaper %(1/1%) %- %-5%% cost | Rank 1") and tipHeader == "Shipshape", spellTip(15407))
''',
"Forever: a talent's tooltip lists the spells it changes": r'''
  forever(); me("PRIEST")
  SPELLS[139], SPELLS[17] = { name = "Renew" }, { name = "Power Word: Shield" }
  talent(14908, 14908, "Improved Renew", 2, 3)
  talent(402000, 402000, "Soul Warding", 0, 1)
  talent(1311034, 1311034, "Iron Creed", 1, 3)
  login()
  ok(talentTip(14908) == "Improved Renew | Rank 2/3 | What the talent does. | Renew - +10% healing over time", talentTip(14908))
  ok(tipHeader == "Shipshape" and GameTooltip.shown, "under Shipshape's name, and drawn again")
  -- A rank you have picked and not yet learned is the one its window shows.
  ok(talentTip(14908, nil, 3):find("Renew - +15% healing over time", 1, true), talentTip(14908, nil, 3))
  ok(talentTip(402000) == "Soul Warding | Rank 0/1 | What the talent does. | With one point: | Power Word: Shield - -4s cooldown | Power Word: Shield - -15% cost", talentTip(402000))
  ok(talentTip(1311034) == "Iron Creed | Rank 1/3 | What the talent does." and tipHeader == nil, "another class's talent: " .. talentTip(1311034))
''',
"the box in the settings switches the talent lines off": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(406, 14908, "Improved Renew", 3, 3)
  login({ trainTip = false })
  ok(ShipshapeDB.talentTip == true and panel().talentTip:GetChecked() == true, "on to start with, and ticked")
  ok(spellTip(139) == "Renew | Improved Renew (3/3) - +15% healing", spellTip(139))
  panel().talentTip:Click()
  ok(ShipshapeDB.talentTip == false, "saved")
  ok(spellTip(139) == "Renew" and tipHeader == nil, spellTip(139))
  ok(talentTip(406) == "Improved Renew | Rank 3/3 | What the talent does." and tipHeader == nil, talentTip(406))
  ok(talentAsks == 1, "and the game isn't asked for nothing")
  login({ talentTip = false, trainTip = false })
  ok(ShipshapeDB.talentTip == false and panel().talentTip:GetChecked() == false, "kept, and the box shows it")
  login({ talentTip = "no" })
  ok(ShipshapeDB.talentTip == true, "nonsense is put right")
''',
"debug says what it knows of your talents": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(406, 14908, "Improved Renew", 3, 3)
  talent(99001, 14892, "Inspiration", 3, 3)
  talent(404, 14898, "Spiritual Healing", 0, 5)
  login({ trainTip = false })
  local o = cmd("debug")
  ok(o:find("Talents: %d+ in the list for your class %(Classic Era%); the game shows 3 of yours, 2 with points, 1 of those in the list. Talent tooltips: hooked."), o)
  out = {}
  spellTip(139)
  ok(printed() == "Shipshape: spell 139: 1 talent line, the list of ranks is switched off", printed())
  out = {}
  talentTip(406)
  ok(printed() == "Shipshape: talent 406 (Improved Renew), 3 points: 1 line", printed())
  out = {}
  talentTip(99001)
  ok(printed() == "Shipshape: talent 99001 (Inspiration), 3 points: not in the list", printed())
  out = {}
  talentTip(99001)
  ok(printed() == "", "said once: " .. printed())
''',
"Forever: debug says where the talents came from": r'''
  forever(); me("PRIEST")
  talent(14908, 14908, "Improved Renew", 2, 3)
  login({ trainTip = false })
  local o = cmd("debug")
  ok(o:find("Talents: %d+ in the list for your class %(Forever%); the game shows 1 of yours, 1 with points, 1 of those in the list. Talent tooltips: hooked."), o)
  C_Traits = nil
  login({ trainTip = false })
  o = cmd("debug")
  ok(o:find("the game shows 0 of yours", 1, true) and o:find("this game has no calls for traits", 1, true), o)
''',
"a list of talents the addon can't read is no list": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(406, 14908, "Improved Renew", 3, 3)
  for _, bad in ipairs({ 'ShipshapeTalents = nil', 'ShipshapeTalents = "x"', 'ShipshapeTalents = { classic = 7 }',
                         'ShipshapeTalents = { classic = { PRIEST = 42 } }', 'ShipshapeTalents = { classic = { PRIEST = "no hash" } }',
                         'ShipshapeTalents = { classic = { PRIEST = "139#x;;406:14908;406:14908|healing~~1|~+5%~1|healing~+5%~9|a~b" } }',
                         'ShipshapeTalents = { classic = { MAGE = "139#406:14908|healing~+5%/+10%/+15%~1" } }' }) do
    TALENTS_SRC = bad
    login({ trainTip = false })
    ok(spellTip(139) == "Renew", bad .. ": " .. spellTip(139))
    ok(talentTip(406) == "Improved Renew | Rank 3/3 | What the talent does.", bad .. ": " .. talentTip(406))
    ok(cmd("debug"):find("Talents: 0 in the list", 1, true), bad)
  end
''',
"a game without talent tooltips to add to still has the spell lines": r'''
  me("PRIEST")
  SPELLS[139] = { name = "Renew" }
  talent(406, 14908, "Improved Renew", 3, 3)
  rawSetTalent, hooksecurefunc, EventRegistry.RegisterCallback = nil, nil, nil
  login({ trainTip = false })
  ok(spellTip(139) == "Renew | Improved Renew (3/3) - +15% healing", spellTip(139))
  ok(cmd("debug"):find("Talent tooltips: this game gave no way to add to them.", 1, true), "debug says so")
''',
"without the list of trainer spells nothing is added and nothing breaks": r'''
  SPELLS_SRC = nil
  me("PRIEST"); level = 11; learn(1243)
  login()
  ok(ShipshapeSpells == nil, "no list")
  ok(spellTip(1243) == "Power Word: Fortitude", spellTip(1243))
  out = {}
  levelUp(12)
  ok(printed() == "", printed())
  for _, bad in ipairs({ 'ShipshapeSpells = "x"', 'ShipshapeSpells = { classic = 7 }', 'ShipshapeSpells = { classic = { PRIEST = 42 } }',
                         'ShipshapeSpells = { classic = { PRIEST = "1243:2:12,x;;:::" } }' }) do
    SPELLS_SRC = bad
    me("PRIEST"); level = 11; learn(1243)
    login()
    ok(spellTip(1243) == "Power Word: Fortitude", bad .. " -> " .. spellTip(1243))
    out = {}
    levelUp(12)
    ok(printed() == "", bad .. " -> " .. printed())
  end
''',
"debug says what it found for a spell, once": r'''
  me("PRIEST"); level = 18; learn(139, 6074)
  login()
  local text = cmd("debug")
  ok(text:find("Trainer's list: %d+ spells for your class %(Classic Era%). Spell tooltips: hooked. Macro tooltips: hooked."), text)
  out = {}
  spellTip(6074); spellTip(6074)
  ok(printed() == "Shipshape: spell 6074: 10 ranks listed, Rank 3 at level 20", printed())
  out = {}
  spellTip(1459)
  ok(printed() == "Shipshape: spell 1459: not on your trainer's list", printed())
  out = {}
  spellTip(6074)
  ok(printed() == "Shipshape: spell 6074: 10 ranks listed, Rank 3 at level 20", "again after another spell: " .. printed())
  learn(6075, 6076, 6077, 6078, 10927, 10928, 10929)
  out = {}
  spellTip(10929)
  ok(printed() == "Shipshape: spell 10929: 10 ranks listed, nothing more to buy", printed())
  out = {}
  spellTip(1706)
  ok(printed() == "Shipshape: spell 1706: Learn at level 34", "a spell without ranks: " .. printed())
  learn(1706)
  out = {}
  spellTip(139); spellTip(1706)
  ok(printed() == "Shipshape: spell 139: 10 ranks listed, nothing more to buy\nShipshape: spell 1706: nothing more to buy", printed())
  panel().trainTip:Click()
  out = {}
  spellTip(139)
  ok(printed() == "Shipshape: spell 139: the list of ranks is switched off", printed())
''',
}

failed = 0
for name, body in SCENARIOS.items():
    L = lua51.LuaRuntime()
    L.globals().ADDON_SRC = ADDON
    L.globals().SPELLS_SRC = SPELLS_LUA
    L.globals().TALENTS_SRC = TALENTS_LUA
    L.globals().REAL_BUFFS_SRC = BUFFS_LUA
    try:
        L.execute(MOCK)
        L.execute(GUARD)
        L.execute(body)
        L.execute('assert(#violations == 0, "the addon did something the game punishes: " .. table.concat(violations, "; "))')
        print("PASS", name)
    except Exception as e:
        failed += 1
        print("FAIL", name, "->", str(e).splitlines()[0])
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / "tools"))
import shipshape_spells
if shipshape_spells.lua(shipshape_spells.load()) == SPELLS_LUA:
    print("PASS ShipshapeSpells.lua is what the tool makes of data/shipshape_spells.json")
else:
    failed += 1
    print("FAIL ShipshapeSpells.lua is what the tool makes of data/shipshape_spells.json -> run tools/shipshape_spells.py")
import shipshape_talents
if shipshape_talents.lua(shipshape_talents.load()) == TALENTS_LUA:
    print("PASS ShipshapeTalents.lua is what the tool makes of data/shipshape_talents.json")
else:
    failed += 1
    print("FAIL ShipshapeTalents.lua is what the tool makes of data/shipshape_talents.json -> run tools/shipshape_talents.py")
print("failed:", failed)
sys.exit(1 if failed else 0)

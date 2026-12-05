"""Mock-game tests for Shipshape. Usage: python run_tests.py <path to Shipshape.lua>"""
import pathlib
import sys
from lupa import lua51

ADDON = open(sys.argv[1], encoding="utf-8").read()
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
spell("Arcane Intellect", 1800, { 1459 })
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
  IsSpellInRange = function(name, unit)
    rangeChecks = rangeChecks + 1
    local u = units[unit]
    if not u or not knownByName(name) then return nil end
    return not u.far
  end,
}
rangeChecks = 0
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
function InCombatLockdown() return fighting end

-- Buffs. auraReads counts how often the addon asks.
auraReads, secretAuras = 0, false
C_UnitAuras = {
  GetAuraDataByIndex = function(unit, i, filter)
    assert(filter == "HELPFUL", "asked for auras that aren't buffs: " .. tostring(filter))
    auraReads = auraReads + 1
    local u = units[unit]
    local a = u and u.auras[i]
    if not a then return nil end
    if secretAuras then return { name = SECRET, spellId = SECRET, duration = SECRET, expirationTime = SECRET } end
    return { name = a.name, spellId = a.id, duration = a.dur, expirationTime = a.ends }
  end,
}
-- A unit gets a buff; left is the minutes it has left (its full time if not given).
function buff(unit, name, left)
  local s = assert(byName(name), "no spell called " .. name)
  local u = assert(units[unit], "nobody is " .. unit)
  for i = #u.auras, 1, -1 do if u.auras[i].name == name then table.remove(u.auras, i) end end
  table.insert(u.auras, { name = name, dur = s.dur, ends = now + (left and left * 60 or s.dur) })
  fire("UNIT_AURA", unit)
end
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
for i = 1, 9 do ITEMS[9000 + i] = { name = "Elixir number " .. i, spell = 17538, sub = 2 } end
bag, unloaded = {}, {}
function link(id) return "|cffffffff|Hitem:" .. id .. "::::::::60:::::|h[" .. ITEMS[id].name .. "]|h|r" end
function have(id, n) bag[id] = n; fire("BAG_UPDATE_DELAYED") end
-- The game hears about an item it didn't have the details of.
function arrive(id) unloaded[id] = nil; fire("GET_ITEM_INFO_RECEIVED", id, true) end
local function itemID(x) return type(x) == "number" and x or tonumber(tostring(x):match("item:(%d+)")) end
C_Item = {
  GetItemCount = function(x) return bag[itemID(x)] or 0 end,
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
  function w:GetScript(s) return self.scripts[s] end
  function w:RegisterEvent(e) events[e] = self end
  function w:SetText(t) self.text = t == nil and "" or tostring(t) end
  function w:GetText() return self.text end
  function w:SetTexture(t) self.texture = t end
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:Show() guard(self, "Show"); self.shown = true; if self.scripts.OnShow then self.scripts.OnShow(self) end end
  function w:Hide() guard(self, "Hide"); self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end
  function w:SetShown(v) if v then self:Show() else self:Hide() end end
  function w:IsShown() return self.shown end
  function w:SetAlpha(a) self.alpha = a end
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
  function w:SetEnabled(v) self.enabled = not not v end
  function w:IsEnabled() return self.enabled end
  function w:SetPoint(point, a, b, c, d)
    guard(self, "SetPoint")
    if type(a) == "table" then
      table.insert(a.dependents, self)
      self.point = { point, a, b, c, d }
    elseif type(a) == "number" then
      self.point = { point, nil, point, a, b }
    else
      self.point = { point, a, b, c, d }
    end
  end
  function w:SetAllPoints(a) guard(self, "SetAllPoints"); if type(a) == "table" then table.insert(a.dependents, self) end end
  function w:ClearAllPoints() guard(self, "ClearAllPoints"); self.point = nil end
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
  if name then _G[name] = w end
  return w
end
UIParent = widget("Frame", "UIParent")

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
GameTooltip = { lines = {}, shown = false }
function GameTooltip:SetOwner(owner, anchor) self.owner, self.lines = owner, {} end
function GameTooltip:ClearLines() self.lines = {} end
function GameTooltip:SetText(t) self.lines = { t } end
function GameTooltip:AddLine(t) table.insert(self.lines, t) end
function GameTooltip:Show() self.shown = true end
function GameTooltip:Hide() self.shown = false; self.owner = nil end
function GameTooltip:IsOwned(f) return self.owner == f end

-- The game's settings window.
categories, opened = {}, nil
Settings = {
  RegisterCanvasLayoutCategory = function(frame, name)
    local c = { frame = frame, name = name, id = 77 }
    function c:GetID() return self.id end
    table.insert(categories, c)
    return c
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
function shownRows()
  local t = {}
  if not visible() then return t end
  for _, r in ipairs(ShipshapeWindow.rows) do if r.shown then t[#t + 1] = r end end
  return t
end
-- As words: "Power Word: Fortitude 2: Bob, Alice". Half a second passes first.
function rows()
  advance(0.5)
  local t = {}
  for _, r in ipairs(shownRows()) do
    local count = r.count:GetText()
    t[#t + 1] = r.icon.texture:gsub("^icon:", "") .. (count ~= "" and (" " .. count) or "") .. ": " .. plain(r.names:GetText())
  end
  return list(t)
end
-- The player clicks a row: the game casts what the button is set to, on who
-- it is set to, and the buff lands if they are in range.
casts = {}
function click(i, button)
  local r = shownRows()[i]
  ok(r, "no row " .. i .. " to click")
  local down, up = false, false
  for _, c in ipairs(r.clicks or {}) do if c == "AnyDown" then down = true elseif c == "AnyUp" then up = true end end
  ok(down and up, "the row must take the press and the release: which one casts is the player's setting")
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
      buff("player", SPELLS[ITEMS[id].spell].name)
    end
    fire("BAG_UPDATE_DELAYED")
    return
  end
  ok(r.attrs["target-slot"] == nil, "a spell row still aims at a weapon slot")
  if kind ~= "spell" or not name then table.insert(casts, "nothing"); return end
  table.insert(casts, name .. " on " .. tostring(unit))
  local s, u = byName(name), units[unit]
  if s and u and knownByName(name) and not u.far then
    if s.group then
      local done = {}
      for token, x in pairs(units) do if not done[x] and not x.far then done[x] = true; buff(token, name) end end
    else
      buff(unit, name)
    end
  end
end
function lastCast() return casts[#casts] end
-- The mouse goes over a row: the tooltip's lines.
function hover(i)
  local r = shownRows()[i]
  ok(r, "no row " .. i .. " to hover")
  if r.scripts.OnEnter then r.scripts.OnEnter(r) end
  if not GameTooltip.shown then return "" end
  local t = {}
  for _, l in ipairs(GameTooltip.lines) do t[#t + 1] = plain(l) end
  return list(t)
end
function unhover(i) local r = shownRows()[i]; if r.scripts.OnLeave then r.scripts.OnLeave(r) end end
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
-- The items on the settings page, top to bottom: "Name [weapon] [dungeon]".
function itemList()
  local t = {}
  for _, row in ipairs(panel().items) do
    if row.frame:IsShown() then
      t[#t + 1] = plain(row.name:GetText()) .. (row.weapon.checked and " [weapon]" or "") .. (row.dungeon.checked and " [dungeon]" or "")
    end
  end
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
  buff("party1", "Shadow Protection"); buff("party1", "Fear Ward")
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
"Divine Spirit isn't asked for on warriors and rogues": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR"); join("party2", "Rita", "ROGUE"); join("party3", "Alice", "MAGE")
  for _, u in ipairs({ "party1", "party2", "party3" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Power Word: Fortitude") end
  ok(rows() == "Divine Spirit 1: Alice", rows())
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
  ok(lastCast() == "Power Word: Fortitude on party1", "only Bob is left, so the game says he's too far: " .. lastCast())
''',
"someone walking into range is picked up without any event": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true })
  join("party2", "Alice", "MAGE", { far = true })
  for _, u in ipairs({ "party1", "party2" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Divine Spirit") end
  rows()
  ok(shownRows()[1].attrs.unit == "party1", "nobody in reach: the first")
  units.party2.far = false
  advance(4)
  ok(shownRows()[1].attrs.unit == "party2", "Alice came close: " .. tostring(shownRows()[1].attrs.unit))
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
  buff("partypet1", "Shadow Protection"); buff("partypet1", "Fear Ward")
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
"a class without buffs yet has no window and no errors": r'''
  me("WARRIOR")
  login()
  ok(rows() == "", rows())
  join("party1", "Bob", "MAGE")
  ok(rows() == "" and printed() == "", "quiet: " .. printed())
  panel():Show()
  ok(panel().none:IsShown() and panel().none:GetText():find("Warrior", 1, true), "the page says why: " .. panel().none:GetText())
  priest()
  panel():Show()
  ok(not panel().none:IsShown(), "a priest doesn't see that")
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
"shown only in a group, if you say so": r'''
  priest({ where = "group" })
  ok(rows() == "", "alone: " .. rows())
  join("party1", "Bob", "MAGE")
  ok(rows() ~= "", "in a group")
  leave("party1"); grouped = false; fire("GROUP_ROSTER_UPDATE")
  ok(rows() == "", "alone again: " .. rows())
''',
"shown only in a dungeon or raid, if you say so": r'''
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
''',

# ---- only in a dungeon ----------------------------------------------------
"a buff can be kept for dungeons and raids": r'''
  priest()
  allBuffed()
  unbuff("player", "Fear Ward"); unbuff("player", "Inner Fire")
  panel():Show()
  ok(panel().dungeon.fear.checked == false, "not to start with")
  panel().dungeon.fear:Click()
  ok(ShipshapeCharDB.dungeon.fear == true, "saved")
  ok(rows() == "Inner Fire: you", "Fear Ward waits for a dungeon: " .. rows())
  enter("party")
  ok(rows() == "Fear Ward: you | Inner Fire: you", rows())
  enter("none")
  ok(rows() == "Inner Fire: you", rows())
  priest(ShipshapeDB, ShipshapeCharDB)
  panel():Show()
  ok(panel().dungeon.fear.checked == true and panel().dungeon.fort.checked == false, "remembered")
''',

# ---- items ----------------------------------------------------------------
"an item you add is asked for in a dungeon, and a click uses it": r'''
  priest()
  allBuffed()
  have(13452, 2)
  local o = cmd("add " .. link(13452))
  ok(o:find("[Elixir of the Mongoose]", 1, true) and o:find("dungeon", 1, true), o)
  ok(rows() == "", "not outside a dungeon: " .. rows())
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
  cmd("add " .. link(3825))
  enter("party")
  ok(rows() == "Elixir of Fortitude: you", rows())
  buff("player", "Health II")
  ok(rows() == "", "Health II is the elixir's buff: " .. rows())
''',
"an item's buff about to run out is asked for again": r'''
  priest()
  allBuffed()
  have(13452, 2)
  cmd("add " .. link(13452))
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
  cmd("add " .. link(13452))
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
  cmd("add " .. link(13452))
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
  local o = cmd("add " .. link(20749))
  ok(o:find("weapon", 1, true), "it guessed this goes on a weapon: " .. o)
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
  cmd("add " .. link(20749))
  enter("party")
  enchant = now + 180
  ok(rows() == "", rows())
  advance(90)
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
''',
"an item can be asked for everywhere, and told it goes on a weapon": r'''
  priest()
  allBuffed()
  have(18262, 2)
  cmd("add " .. link(18262))
  panel():Show()
  ok(itemList() == "Elemental Sharpening Stone [dungeon]", "it didn't know this one is for a weapon: " .. itemList())
  panel().items[1].dungeon:Click()
  ok(rows() == "Elemental Sharpening Stone: you", "everywhere now: " .. rows())
  click(1)
  ok(rows() == "Elemental Sharpening Stone: you", "used like a potion it does nothing: " .. rows())
  panel().items[1].weapon:Click()
  ok(itemList() == "Elemental Sharpening Stone [weapon]", itemList())
  ok(rows() == "Elemental Sharpening Stone: your weapon", rows())
  click(1)
  ok(lastCast() == "Elemental Sharpening Stone on slot 16" and rows() == "", lastCast() .. " / " .. rows())
  priest(ShipshapeDB, ShipshapeCharDB)
  panel():Show()
  ok(itemList() == "Elemental Sharpening Stone [weapon]", "kept for this character: " .. itemList())
''',
"an item is added by dropping it on the settings page": r'''
  priest()
  panel():Show()
  ok(itemList() == "", itemList())
  carry(13452)
  panel().drop:Click()
  ok(itemList() == "Elixir of the Mongoose [dungeon]", itemList())
  ok(cursor == nil, "the item is put back")
  out = {}
  panel().drop:Click()
  ok(printed():find("pick up an item", 1, true), "nothing on the mouse: " .. printed())
  cursor = { "spell", 5 }
  out = {}
  panel().drop:Click()
  ok(printed():find("pick up an item", 1, true) and itemList() == "Elixir of the Mongoose [dungeon]", printed())
''',
"an item is removed from the page or by command": r'''
  priest()
  cmd("add " .. link(13452)); cmd("add " .. link(20749))
  panel():Show()
  ok(itemList() == "Elixir of the Mongoose [dungeon] | Brilliant Wizard Oil [weapon] [dungeon]", itemList())
  panel().items[1].remove:Click()
  ok(itemList() == "Brilliant Wizard Oil [weapon] [dungeon]", itemList())
  local o = cmd("remove " .. link(20749))
  ok(o:find("[Brilliant Wizard Oil]", 1, true) and itemList() == "", o .. " / " .. itemList())
  o = cmd("remove " .. link(20749))
  ok(o:find("isn't on your list", 1, true), o)
''',
"what can't be added says why": r'''
  priest()
  local o = cmd("add")
  ok(o:find("shift-click", 1, true), "no item given: " .. o)
  o = cmd("add " .. link(2589))
  ok(o:find("can't be used", 1, true) and #ShipshapeCharDB.items == 0, o)
  cmd("add " .. link(13452))
  o = cmd("add " .. link(13452))
  ok(o:find("already", 1, true) and #ShipshapeCharDB.items == 1, o)
  for i = 1, 7 do cmd("add " .. link(9000 + i)) end
  ok(#ShipshapeCharDB.items == 8, "eight fit: " .. #ShipshapeCharDB.items)
  o = cmd("add " .. link(9008))
  ok(o:find("8 items", 1, true) and #ShipshapeCharDB.items == 8, o)
''',
"/shipshape add with no item lists yours": r'''
  priest()
  cmd("add " .. link(13452)); cmd("add " .. link(20749))
  local o = cmd("add")
  ok(o:find("[Elixir of the Mongoose]", 1, true) and o:find("[Brilliant Wizard Oil]", 1, true), o)
''',
"an item the game hasn't loaded yet gets its row once it has": r'''
  me("PRIEST")
  learn(1244)
  unloaded[13452] = true
  bag[13452] = 1
  inInstance, instanceType = true, "party"
  login(nil, { items = { { id = 13452, dungeon = true } } })
  buff("player", "Power Word: Fortitude")
  ok(rows() == "", "nothing known about it yet: " .. rows())
  ok(asked[1] == 13452, "the game is asked for it")
  arrive(13452)
  ok(rows() == "Elixir of the Mongoose: you", rows())
''',
"the tooltip for an item says how many are left": r'''
  priest()
  allBuffed()
  have(20749, 3); have(13452, 1)
  cmd("add " .. link(20749)); cmd("add " .. link(13452))
  enter("party")
  oil(1)
  ok(rows() == "Brilliant Wizard Oil: your weapon | Elixir of the Mongoose: you", rows())
  ok(hover(1) == "Brilliant Wizard Oil | your weapon (1 min left) | 3 in your bags | Click: use it on your weapon", hover(1))
  ok(hover(2) == "Elixir of the Mongoose | you | 1 in your bags | Click: use it", hover(2))
''',
"a row turned from an item into a spell forgets the item": r'''
  priest()
  allBuffed()
  have(20749, 3)
  cmd("add " .. link(20749))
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
  have(13452, 1)
  enter("party")
  fight()
  local o = cmd("add " .. link(13452))
  ok(o:find("when the fight ends", 1, true), o)
  ok(rows() == "" and #violations == 0, rows() .. table.concat(violations, "; "))
  peace()
  ok(rows() == "Elixir of the Mongoose: you", rows())
''',
"a saved item list that makes no sense is tidied": r'''
  priest(nil, { items = { "oil", { id = "x" }, { id = 13452, weapon = "yes", dungeon = 0 }, { id = 13452 }, { id = 20749, weapon = true, dungeon = false } } })
  panel():Show()
  ok(itemList() == "Elixir of the Mongoose [dungeon] | Brilliant Wizard Oil [weapon]", itemList())
''',
"Forever: a weapon's enchant is read the new way": r'''
  forever()
  priest()
  allBuffed()
  have(20749, 2)
  cmd("add " .. link(20749))
  enter("party")
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
  click(1)
  ok(rows() == "", "oiled: " .. rows())
  oil(1)
  ok(rows() == "Brilliant Wizard Oil: your weapon", rows())
''',
"a class without buffs yet can still use items": r'''
  me("WARRIOR")
  login()
  have(18262, 1)
  cmd("add " .. link(18262))
  panel():Show()
  panel().items[1].weapon:Click()
  enter("party")
  ok(rows() == "Elemental Sharpening Stone: your weapon", rows())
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
  fight()
  panel().buffs.inner:Click()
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
"hovering a row says what it is, who is missing it, and what a click does": r'''
  priest()
  allBuffed()
  join("party1", "Bob", "WARRIOR", { far = true }); join("party2", "Alice", "MAGE")
  for _, u in ipairs({ "party1", "party2" }) do buff(u, "Shadow Protection"); buff(u, "Fear Ward"); buff(u, "Divine Spirit") end
  buff("party2", "Power Word: Fortitude", 1)
  rows()
  ok(hover(1) == "Power Word: Fortitude | Bob (out of range) | Alice (1 min left) | Click: cast on Alice | Right-click: Prayer of Fortitude", hover(1))
  unhover(1)
  ok(not GameTooltip.shown, "gone when the mouse leaves")
''',
"the tooltip for your own buff": r'''
  priest()
  allBuffed()
  unbuff("player", "Inner Fire")
  rows()
  ok(hover(1) == "Inner Fire | you | Click: cast on you", hover(1))
''',
"a long list in the tooltip is cut short": r'''
  priest()
  allBuffed()
  raidUp()
  for i = 2, 15 do join("raid" .. i, "Member" .. i, "WARRIOR"); buff("raid" .. i, "Shadow Protection"); buff("raid" .. i, "Fear Ward") end
  ok(rows() == "Power Word: Fortitude 14: Member2, Member3, Member4 +11", rows())
  local tip = hover(1)
  ok(tip:find("Member11", 1, true) and not tip:find("Member12", 1, true) and tip:find("and 4 more", 1, true), tip)
''',

# ---- settings -------------------------------------------------------------
"each buff has a tick box, kept for this character": r'''
  priest()
  panel():Show()
  for _, key in ipairs({ "fort", "spirit", "shadow", "fear", "inner", "touch" }) do
    ok(panel().buffs[key].checked == true, key .. " starts ticked")
  end
  panel().buffs.shadow:Click()
  panel().buffs.touch:Click()
  ok(rows() == "Power Word: Fortitude: you | Divine Spirit: you | Fear Ward: you | Inner Fire: you", rows())
  ok(ShipshapeCharDB.off.shadow == true and ShipshapeCharDB.off.touch == true, "saved")
  priest(ShipshapeDB, ShipshapeCharDB)
  panel():Show()
  ok(panel().buffs.shadow.checked == false and panel().buffs.fort.checked == true, "remembered")
  ok(rows() == "Power Word: Fortitude: you | Divine Spirit: you | Fear Ward: you | Inner Fire: you", rows())
  panel().buffs.shadow:Click()
  ok(rows():find("Shadow Protection", 1, true) and ShipshapeCharDB.off.shadow == nil, "ticked again")
''',
"a buff you haven't learned says so on the page": r'''
  me("PRIEST")
  learn(1243)
  login()
  panel():Show()
  ok(plain(panel().buffs.fort.label:GetText()) == "Power Word: Fortitude", panel().buffs.fort.label:GetText())
  ok(plain(panel().buffs.fear.label:GetText()) == "Fear Ward (not learned)", panel().buffs.fear.label:GetText())
''',
"where it shows is a choice on the page": r'''
  priest()
  panel():Show()
  ok(panel().where:GetText() == "Always", panel().where:GetText())
  panel().where:Click()
  ok(list(menu()) == "Always | In a group | In a dungeon or raid", list(menu()))
  choose("In a dungeon or raid")
  ok(ShipshapeDB.where == "instance" and panel().where:GetText() == "In a dungeon or raid", "saved and shown")
  ok(rows() == "", "not in a dungeon: " .. rows())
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
  for _, c in ipairs({ "/shipshape  ", "/shipshape add", "/shipshape remove", "/shipshape move", "/shipshape debug" }) do ok(h:find(c, 1, true), "help lacks " .. c .. ": " .. h) end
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
  local o = cmd("debug")
  ok(o:find("debug on", 1, true), o)
  ok(o:find("Power Word: Fortitude", 1, true) and o:find("Prayer of Fortitude", 1, true), "the buffs it knows: " .. o)
  ok(o:find("Fear Ward: not learned", 1, true), "and those it doesn't: " .. o)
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
  priest({ where = "moon", minutes = "lots", scale = 40, at = "there", hideInFight = "maybe", pets = 3 }, { off = "all" })
  ok(ShipshapeDB.where == "always" and ShipshapeDB.minutes == 2 and ShipshapeDB.scale == 1, "defaults")
  ok(ShipshapeDB.hideInFight == true and ShipshapeDB.pets == false, "boxes")
  ok(type(ShipshapeDB.at) == "table" and type(ShipshapeCharDB.off) == "table", "tables")
  ok(rows() ~= "", "and it works")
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
  login()
  bag[13452] = 1
  cmd("add " .. link(13452))
  inInstance, instanceType = true, "party"
  fire("ZONE_CHANGED_NEW_AREA")
  ok(rows() == "Power Word: Fortitude: you | Inner Fire: you | Elixir of the Mongoose: you", rows())
  inInstance, instanceType = false, "none"
  fire("ZONE_CHANGED_NEW_AREA")
  ok(rows() == "Power Word: Fortitude: you | Inner Fire: you", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on player", lastCast())
''',
"Forever: buffs are found by name when their numbers differ": r'''
  tocVersion = 16001
  SPELLS = { [900001] = { name = "Power Word: Fortitude", dur = 3600 }, [900002] = { name = "Inner Fire", dur = 1800 },
             [900003] = { name = "Fear Ward", dur = 180 } }
  me("PRIEST")
  learn(900001, 900002, 900003)
  login()
  ok(rows() == "Power Word: Fortitude: you | Fear Ward: you | Inner Fire: you", rows())
  click(1)
  ok(lastCast() == "Power Word: Fortitude on player", lastCast())
  ok(rows() == "Fear Ward: you | Inner Fire: you", rows())
''',
}

failed = 0
for name, body in SCENARIOS.items():
    L = lua51.LuaRuntime()
    L.globals().ADDON_SRC = ADDON
    try:
        L.execute(MOCK)
        L.execute(GUARD)
        L.execute(body)
        L.execute('assert(#violations == 0, "the addon did something the game punishes: " .. table.concat(violations, "; "))')
        print("PASS", name)
    except Exception as e:
        failed += 1
        print("FAIL", name, "->", str(e).splitlines()[0])
print("failed:", failed)
sys.exit(1 if failed else 0)

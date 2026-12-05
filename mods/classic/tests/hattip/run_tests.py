"""Runs Hattip.lua against a small fake WoW API. Usage: python run_tests.py path/to/Hattip.lua"""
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
GameTooltip = {}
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

ME, ANN, BOB, CID = "Player-1-00000001", "Player-1-00000002", "Player-1-00000003", "Player-1-00000004"

-- Units the game can name. Each: name, second (the realm on Classic Era when
-- it isn't yours, the surname on Forever), and flags.
units = { player = { name = "Zaphiruz", isPlayer = true, guid = ME } }
function UnitGUID(u) local x = units[u]; if x then return x.guid end end
function UnitName(u) local x = units[u]; if x then return x.name, x.second end end
function UnitExists(u) return units[u] ~= nil end
function UnitIsPlayer(u) local x = units[u]; return x ~= nil and x.isPlayer == true end
function UnitIsUnit(a, b) return units[a] ~= nil and units[b] ~= nil and units[a].guid == units[b].guid end
raid = false
function IsInGroup() return units.party1 ~= nil or units.raid1 ~= nil end
function IsInRaid() return raid end
-- A player the game knows under `unit` (party1, target, nameplate3, NPC, ...).
function see(unit, p) units[unit] = { name = p.name, second = p.second, isPlayer = p.isPlayer ~= false, guid = p.guid } end

-- Chat and emotes.
said, emotes, emoteLines = {}, {}, {}  -- whispers, real emotes ("TOKEN" or "TOKEN who"), written emote lines
lockdown = false
-- Which game: 11509 is Classic Era, 16001 is Forever.
tocVersion = 11509
function GetBuildInfo() return "1.15.9", "60000", "Nov 1 2026", tocVersion end
-- Forever blocks emote lines sent without a key press: the call does nothing
-- and raises no error.
blocked = {}
C_ChatInfo = {
  SendChatMessage = function(msg, chatType, lang, target)
    assert(#msg <= 255, "message too long")
    if lockdown then table.insert(blocked, msg); return end
    if chatType == "EMOTE" then
      if tocVersion >= 16000 then table.insert(blocked, msg); return end
      table.insert(emoteLines, msg)
      return
    end
    table.insert(said, chatType .. (target and (":" .. target) or "") .. ": " .. msg)
  end,
  -- The second value is who it's aimed at, as typed after the emote: a name
  -- or a unit. The game then shows your own emote in chat (echo = false holds
  -- that back).
  PerformEmote = function(token, target)
    table.insert(emotes, token .. (target and (" " .. target) or ""))
    if echo == false then return false end
    fire("CHAT_MSG_TEXT_EMOTE", "You " .. token:lower() .. " " .. (shown or target or "everyone") .. ".", "Zaphiruz", "", "", "", "", 0, 0, "", 0, 1, ME)
    return false
  end,
  InChatMessagingLockdown = function() return lockdown end,
}

-- Forever hides some values from addons ("secret values").
SECRET = setmetatable({}, { __index = function() error("read a secret value") end })
function issecretvalue(v) return rawequal(v, SECRET) end

-- Your buffs, as the game lists them, and the combat log (Classic Era only).
buffs = {}
C_UnitAuras = {
  GetAuraDataByIndex = function(unit, i, filter)
    assert(unit == "player" and filter == "HELPFUL", "asked for something other than your buffs")
    return buffs[i]
  end,
}
logged = {}
function CombatLogGetCurrentEventInfo() return unpack(logged, 1, 15) end
-- A spell lands on you: it joins your buffs and the combat log says who cast it.
-- by is { name, guid }; o can give id, duration, kind ("DEBUFF"), sub, on.
function land(by, spell, o)
  o = o or {}
  local id = o.id or 1243
  if (o.on or ME) == ME and o.kind ~= "DEBUFF" then
    for i = #buffs, 1, -1 do if buffs[i].spellId == id then table.remove(buffs, i) end end
    table.insert(buffs, { name = spell, spellId = id, duration = o.duration or 1800, isHelpful = true })
  end
  logged = { 1, o.sub or "SPELL_AURA_APPLIED", false, by.guid, by.name, 0x514, 0, o.on or ME, "Zaphiruz", 0x511, 0,
             id, spell, 2, o.kind or "BUFF" }
  fire("COMBAT_LOG_EVENT_UNFILTERED")
end
Bob, Ann = { name = "Bob", guid = BOB }, { name = "Ann", guid = ANN }

-- World of Warcraft: Forever. No combat log; the second value of UnitName is
-- the surname. A new buff comes with UNIT_AURA, and says who cast it only as
-- a unit (nameplate3, target, ...), when the game has one for them.
function forever()
  tocVersion = 16001
  CombatLogGetCurrentEventInfo = nil
  units.player = { name = "Brann", second = "Quickfoot", isPlayer = true, guid = ME }
  C_UnitAuras.GetAuraCasterGUID = function(unit, instance)
    assert(unit == "player", "asked who cast a buff on someone else")
    return casters[instance]
  end
end
-- The buff also knows the character ID of whoever cast it (casters), and the
-- game can name a character from their ID once it has met them (known).
casters, known = {}, {}
function GetPlayerInfoByGUID(guid)
  local k = known[guid]
  if k then return "Mage", "MAGE", "Human", "Human", 2, k.name, k.second or "" end
end
-- left is how many seconds of the buff remain (all of it, for a buff cast
-- just now); ends is when it runs out, on the game's clock.
function gain(spell, o)
  o = o or {}
  local instance = o.instance or 7
  casters[instance] = o.caster
  local duration = o.duration or 1800
  local ends = o.ends
  if ends == nil and duration ~= SECRET then ends = now + (o.left or duration) end
  fire("UNIT_AURA", "player", { addedAuras = { {
    name = o.name or spell, spellId = o.id or 1243, duration = duration, expirationTime = ends, auraInstanceID = instance,
    isHelpful = o.helpful == nil and true or o.helpful, sourceUnit = o.by } } })
end

-- Resurrections and summons.
function hooksecurefunc(a, b, c)
  local t, name, fn = _G, a, b
  if type(a) == "table" then t, name, fn = a, b, c end
  local original = t[name]
  assert(type(original) == "function", "hooked something that isn't a function: " .. tostring(name))
  t[name] = function(...) original(...) fn(...) end
end
function AcceptResurrect() end
summoner = nil
C_SummonInfo = { GetSummonConfirmSummoner = function() return summoner end, ConfirmSummon = function() end }
function resurrectedBy(name) fire("RESURRECT_REQUEST", name); AcceptResurrect() end
function summonedBy(name) summoner = name; fire("CONFIRM_SUMMON", 0, false); C_SummonInfo.ConfirmSummon() end

-- Trades. theirs / mine are the item names in each side's seven slots; the
-- seventh is "will not be traded" (an enchant or a picked lock).
ERR_TRADE_COMPLETE = "Trade complete."
theirs, mine, theirMoney = {}, {}, 0
function GetTradeTargetItemInfo(i) if theirs[i] then return theirs[i], 134400, 1, 1, true, nil end end
function GetTradePlayerItemInfo(i) if mine[i] then return mine[i], 134400, 1, 1, nil end end
function GetTargetTradeMoney() return theirMoney end
function openTrade(p)
  see("NPC", p)
  theirs, mine, theirMoney = {}, {}, 0
  fire("TRADE_SHOW")
end
function theyAdd(slot, item) theirs[slot] = item; fire("TRADE_TARGET_ITEM_CHANGED", slot) end
function iAdd(slot, item) mine[slot] = item; fire("TRADE_PLAYER_ITEM_CHANGED", slot) end
function theyAddMoney(copper) theirMoney = copper; fire("TRADE_MONEY_CHANGED") end
-- Both accept: the slots empty as the items change hands, the window closes,
-- then the game says the trade is complete.
function completeTrade()
  fire("TRADE_ACCEPT_UPDATE", 1, 1)
  theirs, mine, theirMoney = {}, {}, 0
  fire("TRADE_TARGET_ITEM_CHANGED", 1)
  fire("TRADE_PLAYER_ITEM_CHANGED", 1)
  units.NPC = nil
  fire("TRADE_CLOSED")
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
end
function cancelTrade() units.NPC = nil; fire("TRADE_CLOSED") end

-- Frames: what the settings panel uses.
local noop = function() end
local widgetMT = { __index = function() return noop end }
function widget(kind, name, parent, template)
  local w = setmetatable({ kind = kind, name = name, parent = parent, template = template, scripts = {},
                           shown = true, text = "", checked = false, enabled = true }, widgetMT)
  function w:SetScript(s, fn) self.scripts[s] = fn end
  function w:GetScript(s) return self.scripts[s] end
  function w:RegisterEvent(e) events[e] = self end
  function w:SetText(t) self.text = t == nil and "" or tostring(t) end
  function w:GetText() return self.text end
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:Show() self.shown = true; if self.scripts.OnShow then self.scripts.OnShow(self) end end
  function w:Hide() self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end
  function w:IsShown() return self.shown end
  function w:CreateFontString(n) return widget("FontString", n, self) end
  function w:CreateTexture(n) return widget("Texture", n, self) end
  function w:SetMaxLetters(n) self.maxLetters = n end
  function w:SetEnabled(v) self.enabled = not not v end
  function w:IsEnabled() return self.enabled end
  function w:Click(button)
    if not self.enabled then return end
    if self.kind == "CheckButton" then self.checked = not self.checked end
    if self.scripts.OnClick then self.scripts.OnClick(self, button or "LeftButton") end
  end
  -- The player types into an edit box.
  function w:Type(t)
    if self.maxLetters and #t > self.maxLetters then t = t:sub(1, self.maxLetters) end
    self.text = t
    if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self, true) end
  end
  -- The player clicks somewhere else, or presses Enter.
  function w:Leave() if self.scripts.OnEditFocusLost then self.scripts.OnEditFocusLost(self) end end
  return w
end
function CreateFrame(kind, name, parent, template)
  local w = widget(kind, name, parent, template)
  if name then _G[name] = w end
  return w
end
UIParent = widget("Frame", "UIParent")

-- The game's settings window.
categories, opened = {}, nil
fighting = false
function InCombatLockdown() return fighting end
Settings = {
  RegisterCanvasLayoutCategory = function(frame, name)
    local c = { frame = frame, name = name, id = 77 }
    function c:GetID() return self.id end
    return c
  end,
  RegisterAddOnCategory = function(c) table.insert(categories, c) end,
  OpenToCategory = function(id)
    assert(not fighting, "opened the settings in combat: the game blocks that and blames the addon")
    opened = id
  end,
}

function fire(e, ...) local f = events[e]; if f then f.scripts.OnEvent(f, e, ...) end end
-- Signing in (or /reload): the addon loads behind the loading screen, which
-- then comes down, and a moment later the world has settled. how = "loading"
-- stops while the loading screen is still up; "early" brings it down before
-- PLAYER_LOGIN.
function login(saved, how)
  HattipDB = saved
  events, timers, categories = {}, {}, {}
  assert(loadstring(ADDON_SRC, "Hattip.lua"))("Hattip")
  fire("ADDON_LOADED", "Hattip")
  if how == "early" then fire("LOADING_SCREEN_DISABLED") end
  fire("PLAYER_LOGIN")
  if how == "loading" then return end
  if how ~= "early" then fire("LOADING_SCREEN_DISABLED") end
  advance(3)
end
function cmd(s) out = {}; SlashCmdList.HATTIP(s); return table.concat(out, "\n") end
function printed() return table.concat(out, "\n") end
function ok(c, m) if not c then error("FAIL: " .. tostring(m), 2) end end
function list(t) return table.concat(t, " | ") end
function panel() return categories[1].frame end
function row(kind) return panel().rows[kind] end
-- Text without its colour codes.
function plain(s) return (s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")) end
-- What the open menu offers, top to bottom.
function menu()
  local t = {}
  if not panel().menu:IsShown() then return t end
  for _, item in ipairs(panel().menu.items) do
    if item:IsShown() then t[#t + 1] = plain(item:GetText()) end
  end
  return t
end
-- Click a line of the open menu, by its words.
function choose(label)
  for _, item in ipairs(panel().menu.items) do
    if item:IsShown() and plain(item:GetText()) == label then item:Click() return item end
  end
  error("no '" .. label .. "' in the menu: " .. list(menu()), 2)
end
-- Nothing was sent: no whisper, no emote, no emote line.
function quiet() return #said == 0 and #emotes == 0 and #emoteLines == 0 end
function sent() return "said: " .. list(said) .. " / emotes: " .. list(emotes) .. " / lines: " .. list(emoteLines) end
'''

SCENARIOS = {
# ---- settings ----
"first login sets up the defaults": r'''
  login(nil)
  for _, kind in ipairs({ "buff", "res", "summon", "trade" }) do
    ok(HattipDB[kind].on == true and HattipDB[kind].emote == "THANK", kind .. " on, with /thank")
  end
  ok(HattipDB.buff.whisper == false and HattipDB.trade.whisper == false, "no whisper for buffs and trades")
  ok(HattipDB.res.whisper == true and HattipDB.summon.whisper == true, "a whisper for resurrections and summons")
  ok(HattipDB.buff.message == "Thanks for {buff}, {name}!", HattipDB.buff.message)
  ok(HattipDB.every == 5, "once every five minutes")
''',
"saved settings are kept and missing ones filled in": r'''
  login({ buff = { on = false, emote = "", message = "ty" }, every = 0 })
  ok(HattipDB.buff.on == false and HattipDB.buff.emote == "" and HattipDB.buff.message == "ty", "kept")
  ok(HattipDB.buff.whisper == false and HattipDB.res.emote == "THANK", "filled in")
  ok(HattipDB.every == 0, "zero minutes is kept")
''',
"a saved number of minutes that makes no sense goes back to five": r'''
  login({ every = "soon" })
  ok(HattipDB.every == 5, tostring(HattipDB.every))
  login({ every = -3 })
  ok(HattipDB.every == 5, tostring(HattipDB.every))
''',

# ---- taking over from Storied ----
"the first load takes Storied's thank-you messages and its switch": r'''
  StoriedDB = { thanks = true, thanksRes = "ty for the rez {name}", thanksSummon = "cheers {name}" }
  login(nil)
  ok(HattipDB.res.whisper == true and HattipDB.summon.whisper == true, "whispers on, as in Storied")
  ok(HattipDB.res.message == "ty for the rez {name}" and HattipDB.summon.message == "cheers {name}", "messages")
  ok(StoriedDB.thanksRes == "ty for the rez {name}", "Storied's own data is left alone")
''',
"Storied's thanks switched off means no whispers for resurrections and summons": r'''
  StoriedDB = { thanks = false, thanksRes = "Thanks for the res, {name}!", thanksSummon = "Thanks for the summon, {name}!" }
  login(nil)
  ok(HattipDB.res.whisper == false and HattipDB.summon.whisper == false, "whispers off")
  ok(HattipDB.res.on == true and HattipDB.res.emote == "THANK", "the emote stays")
''',
"Storied is only looked at on the very first load": r'''
  StoriedDB = { thanks = false, thanksRes = "from storied", thanksSummon = "from storied" }
  login({ res = { message = "mine" } })
  ok(HattipDB.res.message == "mine" and HattipDB.res.whisper == true, "kept its own")
  ok(HattipDB.summon.message == "Thanks for the summon, {name}!", HattipDB.summon.message)
''',
"a Storied without thank-you settings changes nothing": r'''
  StoriedDB = { enchants = true }
  login(nil)
  ok(HattipDB.res.whisper == true and HattipDB.res.message == "Thanks for the res, {name}!", "defaults")
''',

# ---- buffs, Classic Era ----
"a stranger's buff: the real emote, aimed by their name, after a short wait": r'''
  login(nil)
  land(Bob, "Power Word: Fortitude")
  ok(quiet(), "waits first")
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
  ok(#emoteLines == 0 and #said == 0, "they would read their own name instead of 'you': " .. sent())
''',
"if the buffer is your target they get the real emote": r'''
  login(nil)
  see("target", Bob)
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(emotes) == "THANK" and #emoteLines == 0, sent())
''',
"another target is never thanked by mistake": r'''
  login(nil)
  see("target", { name = "Defias Pillager", guid = "Creature-0-1-2-3-589-0000000001", isPlayer = false })
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(emotes) == "THANK Bob" and #emoteLines == 0, sent())
''',
"with the whisper ticked they get the message too": r'''
  login(nil)
  HattipDB.buff.whisper = true
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(said) == "WHISPER:Bob: Thanks for Power Word: Fortitude, Bob!", sent())
  ok(list(emotes) == "THANK Bob", sent())
''',
"a buffer from another realm: the first name in the message and after the emote, the full name for the whisper": r'''
  login(nil)
  HattipDB.buff.whisper = true
  land({ name = "Bob-Stonespine", guid = BOB }, "Mark of the Wild")
  advance(5)
  ok(list(said) == "WHISPER:Bob-Stonespine: Thanks for Mark of the Wild, Bob!", sent())
  ok(list(emotes) == "THANK Bob", sent())
''',
"buffs from your own group aren't thanked": r'''
  login(nil)
  see("party2", Bob)
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(quiet(), sent())
  raid = true
  units.party2 = nil
  see("raid17", Ann)
  land(Ann, "Arcane Intellect")
  advance(5)
  ok(quiet(), sent())
''',
"your own buffs, pets and creatures aren't thanked": r'''
  login(nil)
  land({ name = "Zaphiruz", guid = ME }, "Power Word: Fortitude")
  land({ name = "Jhuudom", guid = "Pet-0-1-2-3-417-0000000001" }, "Blood Pact", { id = 6307 })
  land({ name = "Nefarian", guid = "Creature-0-1-2-3-11583-0000000001" }, "Rallying Cry", { id = 22888, duration = 7200 })
  advance(5)
  ok(quiet(), sent())
''',
"totem buffs aren't thanked, however long the game says they last": r'''
  login(nil)
  cmd("debug")
  out = {}
  local totem = { name = "Strength of Earth Totem IV", guid = "Creature-0-1-2-3-5874-0000000001" }
  land(totem, "Strength of Earth", { id = 10441, duration = 0 })
  land(totem, "Strength of Earth", { id = 10441, duration = 1800 })
  -- A game that names the shaman as the caster: a totem's buff has no length of its own.
  land(Bob, "Mana Spring", { id = 10494, duration = 0 })
  advance(5)
  ok(quiet(), sent())
  ok(printed():find("Strength of Earth") and printed():find("isn't a player"), printed())
  ok(printed():find("Mana Spring") and printed():find("doesn't run out"), printed())
''',
"Forever: buffs you already had when you signed in aren't thanked for": r'''
  forever()
  login({ debug = true }, "loading")
  known[ANN] = { name = "Ann", second = "Brightwood" }
  out = {}
  gain("Arcane Intellect", { caster = ANN })                   -- listed behind the loading screen
  ok(printed():find("Arcane Intellect") and printed():find("loading"), "debug says why: " .. printed())
  fire("LOADING_SCREEN_DISABLED")
  gain("Dampen Magic", { caster = ANN, id = 604, instance = 8 })   -- and just after it came down
  advance(60)
  ok(quiet(), "thanked for a buff that was already there: " .. sent())
  -- a buff cast on you later is still thanked for
  gain("Mark of the Wild", { caster = ANN, id = 1126, instance = 9 })
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood", sent())
''',
"Forever: buffs listed again after a loading screen aren't thanked for": r'''
  forever()
  login(nil)
  known[ANN] = { name = "Ann", second = "Brightwood" }
  fire("LOADING_SCREEN_ENABLED")
  gain("Arcane Intellect", { caster = ANN })
  fire("LOADING_SCREEN_DISABLED")
  advance(60)
  ok(quiet(), sent())
''',
"Forever: a buff that has been running for a while isn't new, and isn't thanked for": r'''
  forever()
  login({ debug = true })
  known[ANN] = { name = "Ann", second = "Brightwood" }
  out = {}
  gain("Arcane Intellect", { caster = ANN, left = 1500 })
  advance(60)
  ok(quiet(), "thanked for a buff five minutes old: " .. sent())
  ok(printed():find("Arcane Intellect") and printed():find("already"), "debug says why: " .. printed())
  -- a second or two gone is the game being slow to say so
  gain("Dampen Magic", { caster = ANN, id = 604, instance = 8, duration = 600, left = 598 })
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood", sent())
''',
"Forever: a buff that hides when it ends, or doesn't say, is taken as new": r'''
  forever()
  login(nil)
  known[ANN] = { name = "Ann", second = "Brightwood" }
  gain("Arcane Intellect", { caster = ANN, ends = SECRET })
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood", sent())
  known[BOB] = { name = "Bob", second = "Stone" }
  gain("Dampen Magic", { caster = BOB, id = 604, instance = 8, ends = false })
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood | THANK Bob Stone", sent())
''',
"a loading screen that came down before login is still noticed": r'''
  forever()
  login(nil, "early")
  known[ANN] = { name = "Ann", second = "Brightwood" }
  gain("Arcane Intellect", { caster = ANN })
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood", "still waiting for a loading screen that is gone: " .. sent())
''',
"Forever: totem buffs aren't thanked": r'''
  forever()
  login(nil)
  cmd("debug")
  out = {}
  see("nameplate7", { name = "Mana Spring Totem", guid = "Creature-0-1-2-3-3573-0000000001", isPlayer = false })
  gain("Mana Spring", { by = "nameplate7", id = 10494, duration = 600 })
  see("nameplate5", { name = "Cid", second = "Marsh", guid = CID })
  gain("Strength of Earth", { by = "nameplate5", id = 10441, duration = 0 })
  advance(5)
  ok(quiet(), sent())
  ok(printed():find("Mana Spring") and printed():find("isn't a player"), printed())
  ok(printed():find("Strength of Earth") and printed():find("doesn't run out"), printed())
''',
"Forever: a paladin's aura isn't thanked": r'''
  forever()
  login(nil)
  cmd("debug")
  out = {}
  see("nameplate5", { name = "Cid", second = "Marsh", guid = CID })
  gain("Devotion Aura", { by = "nameplate5", id = 465, duration = 0 })
  see("target", { name = "Cid", second = "Marsh", guid = CID })
  gain("Retribution Aura", { by = "target", id = 7294, duration = 0 })
  advance(5)
  ok(quiet(), sent())
  ok(printed():find("Devotion Aura") and printed():find("doesn't run out"), printed())
''',
"a short buff isn't thanked, and doesn't use up the next thanks": r'''
  login(nil)
  land(Bob, "Renew", { id = 139, duration = 15 })
  land(Bob, "Power Word: Shield", { id = 17, duration = 30 })
  advance(5)
  ok(quiet(), sent())
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
''',
"a five minute blessing is long enough": r'''
  login(nil)
  land(Bob, "Blessing of Might", { id = 19740, duration = 300 })
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
''',
"an aura that never runs out isn't thanked": r'''
  login(nil)
  land(Bob, "Devotion Aura", { id = 465, duration = 0 })
  advance(5)
  ok(quiet(), sent())
''',
"debuffs, and buffs on other people, are nothing to do with you": r'''
  login(nil)
  land(Bob, "Curse of Agony", { id = 980, kind = "DEBUFF" })
  land(Bob, "Power Word: Fortitude", { on = ANN })
  advance(5)
  ok(quiet(), sent())
''',
"a buff that is gone again before the thanks isn't thanked": r'''
  login(nil)
  land(Bob, "Power Word: Fortitude")
  buffs = {}
  advance(5)
  ok(quiet(), sent())
''',
"several buffs from one player get one thanks, for the first": r'''
  login(nil)
  HattipDB.buff.whisper = true
  land(Bob, "Power Word: Fortitude")
  land(Bob, "Divine Spirit", { id = 14752 })
  advance(60)
  land(Bob, "Shadow Protection", { id = 976, duration = 600 })
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
  ok(list(said) == "WHISPER:Bob: Thanks for Power Word: Fortitude, Bob!", sent())
''',
"the same player is thanked again once the minutes are up": r'''
  login(nil)
  land(Bob, "Power Word: Fortitude")
  advance(200)
  land(Bob, "Power Word: Fortitude", { sub = "SPELL_AURA_REFRESH" })
  advance(5)
  ok(#emotes == 1, "too soon: " .. sent())
  advance(120)
  land(Bob, "Power Word: Fortitude", { sub = "SPELL_AURA_REFRESH" })
  advance(5)
  ok(list(emotes) == "THANK Bob | THANK Bob", sent())
''',
"two different players are each thanked": r'''
  login(nil)
  land(Bob, "Power Word: Fortitude")
  land(Ann, "Arcane Intellect", { id = 1459 })
  advance(5)
  ok(#emotes == 2, sent())
''',
"zero minutes thanks every time": r'''
  login({ every = 0 })
  land(Bob, "Power Word: Fortitude")
  advance(5)
  land(Bob, "Divine Spirit", { id = 14752 })
  advance(5)
  ok(#emotes == 2, sent())
''',
"buffs switched off: nothing": r'''
  login(nil)
  HattipDB.buff.on = false
  HattipDB.buff.whisper = true
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(quiet(), sent())
''',
"no emote picked: only the whisper; neither: nothing": r'''
  login(nil)
  HattipDB.buff.emote = ""
  HattipDB.buff.whisper = true
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(#emoteLines == 0 and #emotes == 0 and #said == 1, sent())
  HattipDB.buff.whisper = false
  land(Ann, "Arcane Intellect", { id = 1459 })
  advance(5)
  ok(#said == 1 and #emotes == 0 and #emoteLines == 0, sent())
''',
"a different emote is the one performed": r'''
  login(nil)
  HattipDB.buff.emote = "BOW"
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(emotes) == "BOW Bob" and #emoteLines == 0, sent())
''',
"an empty or too long whisper isn't sent": r'''
  login(nil)
  HattipDB.buff.whisper = true
  HattipDB.buff.message = "   "
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(#said == 0, sent())
  HattipDB.buff.message = string.rep("x", 240) .. " {buff} {name}"
  land(Ann, "Arcane Intellect", { id = 1459 })
  advance(5)
  ok(#said == 0, sent())
''',
"a whisper waits while chat is locked, then goes": r'''
  login(nil)
  HattipDB.buff.whisper = true
  HattipDB.buff.emote = ""
  lockdown = true
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(#said == 0 and #blocked == 0, "tried while locked: " .. list(blocked))
  lockdown = false
  advance(10)
  ok(list(said) == "WHISPER:Bob: Thanks for Power Word: Fortitude, Bob!", sent())
''',
"a whisper gives up if chat stays locked": r'''
  login(nil)
  HattipDB.buff.whisper = true
  lockdown = true
  land(Bob, "Power Word: Fortitude")
  advance(120)
  lockdown = false
  advance(120)
  ok(#said == 0 and #blocked == 0, sent() .. " / " .. list(blocked))
''',

# ---- buffs, Forever ----
"Forever: the combat log isn't asked for": r'''
  forever()
  login(nil)
  ok(events.COMBAT_LOG_EVENT_UNFILTERED == nil, "registered for the combat log")
  ok(events.UNIT_AURA ~= nil, "watches your buffs instead")
''',
"Classic Era: buffs come from the combat log, not from the buff list": r'''
  login(nil)
  ok(events.COMBAT_LOG_EVENT_UNFILTERED ~= nil, "combat log")
  see("nameplate3", Ann)
  gain("Arcane Intellect", { by = "nameplate3" })
  advance(5)
  ok(quiet(), "thanked twice over: " .. sent())
''',
"Forever: a buffer you have targeted gets the real emote and the whisper": r'''
  forever()
  login(nil)
  HattipDB.buff.whisper = true
  see("target", { name = "Ann", second = "Brightwood", guid = ANN })
  gain("Arcane Intellect", { by = "target" })
  ok(quiet(), "waits first")
  advance(5)
  ok(list(emotes) == "THANK", sent())
  ok(list(said) == "WHISPER:Ann-Brightwood: Thanks for Arcane Intellect, Ann!", sent())
''',
"Forever: a buffer who isn't your target gets the emote by name": r'''
  forever()
  login(nil)
  see("nameplate3", { name = "Ann", second = "Brightwood", guid = ANN })
  gain("Arcane Intellect", { by = "nameplate3" })
  advance(5)
  -- "/thank Ann Brightwood", as typed in chat: first name, a space, the surname.
  ok(list(emotes) == "THANK Ann Brightwood" and #blocked == 0, sent() .. " / blocked: " .. list(blocked))
''',
"Forever: with something else targeted the emote still goes to the buffer, by name": r'''
  forever()
  login(nil)
  HattipDB.buff.whisper = true
  see("target", { name = "Defias Pillager", guid = "Creature-0-1-2-3-589-0000000001", isPlayer = false })
  see("nameplate3", { name = "Ann", second = "Brightwood", guid = ANN })
  gain("Arcane Intellect", { by = "nameplate3" })
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood" and #blocked == 0, sent() .. " / blocked: " .. list(blocked))
  ok(list(said) == "WHISPER:Ann-Brightwood: Thanks for Arcane Intellect, Ann!", sent())
''',
"Forever: a buffer with no surname gets the emote by their one name": r'''
  forever()
  login(nil)
  see("nameplate3", { name = "Ann", guid = ANN })
  gain("Arcane Intellect", { by = "nameplate3" })
  advance(5)
  ok(list(emotes) == "THANK Ann", sent())
''',
"Classic Era: a buffer the game has by nameplate gets the emote aimed through it": r'''
  login(nil)
  see("nameplate3", Bob)
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(emotes) == "THANK nameplate3" and #emoteLines == 0, sent())
''',
"Classic Era: a buffer under your mouse gets the emote aimed through it": r'''
  login(nil)
  see("mouseover", Bob)
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(emotes) == "THANK mouseover", sent())
''',
"Classic Era: a nameplate that is somebody else's is never used": r'''
  login(nil)
  see("nameplate3", Ann)
  see("mouseover", { name = "Bob", guid = CID })
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
''',
"Classic Era: a resurrector in your group gets the emote aimed through the group": r'''
  login(nil)
  see("party2", Bob)
  resurrectedBy("Bob")
  advance(5)
  ok(list(emotes) == "THANK party2" and #emoteLines == 0, sent())
''',
"Classic Era: a unit the game stops having before the thanks isn't used": r'''
  login(nil)
  see("nameplate3", Bob)
  land(Bob, "Power Word: Fortitude")
  units.nameplate3 = nil
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
''',
"with debug on, the line the game showed for the emote is printed": r'''
  login(nil)
  cmd("debug")
  out = {}
  shown = "everyone"   -- the game didn't find Bob
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(printed():find("/thank Bob", 1, true) and printed():find("You thank everyone.", 1, true), printed())
  -- Other people's emotes, and yours at other times, aren't printed.
  echo = false
  land(Ann, "Arcane Intellect", { id = 1459 })
  advance(5)
  out = {}
  fire("CHAT_MSG_TEXT_EMOTE", "Cid waves at you.", "Cid", "", "", "", "", 0, 0, "", 0, 2, CID)
  ok(printed() == "", "someone else's emote: " .. printed())
  advance(60)
  fire("CHAT_MSG_TEXT_EMOTE", "You dance.", "Zaphiruz", "", "", "", "", 0, 0, "", 0, 3, ME)
  ok(printed() == "", "your own emote a minute later: " .. printed())
''',
"with debug off the emote the game showed isn't printed": r'''
  login(nil)
  out = {}
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(printed() == "" and #emotes == 1, printed())
''',
"Forever: a buff the game won't name the caster of isn't thanked": r'''
  forever()
  login(nil)
  cmd("debug")
  out = {}
  gain("Arcane Intellect", { by = nil })
  advance(5)
  ok(quiet(), sent())
  ok(printed():find("Arcane Intellect") and printed():find("didn't say who"), printed())
''',
"Forever: a buffer with no nameplate is found through the buff itself": r'''
  forever()
  login(nil)
  HattipDB.buff.whisper = true
  known[ANN] = { name = "Ann", second = "Brightwood" }
  gain("Arcane Intellect", { caster = ANN })
  ok(quiet(), "waits first")
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood", sent())
  ok(list(said) == "WHISPER:Ann-Brightwood: Thanks for Arcane Intellect, Ann!", sent())
''',
"Forever: a name the game gives in one piece is read the same way": r'''
  forever()
  login(nil)
  HattipDB.buff.whisper = true
  known[ANN] = { name = "Ann Brightwood" }
  gain("Arcane Intellect", { caster = ANN })
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood", sent())
  ok(list(said) == "WHISPER:Ann-Brightwood: Thanks for Arcane Intellect, Ann!", sent())
''',
"Forever: a buffer found through the buff is thanked once, with or without a nameplate": r'''
  forever()
  login(nil)
  known[ANN] = { name = "Ann", second = "Brightwood" }
  gain("Arcane Intellect", { caster = ANN })
  see("nameplate3", { name = "Ann", second = "Brightwood", guid = ANN })
  gain("Dampen Magic", { by = "nameplate3", id = 604, duration = 600, instance = 8 })
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood", sent())
''',
"Forever: a caster found through the buff who isn't a player, is you, or is in your group isn't thanked": r'''
  forever()
  login(nil)
  cmd("debug")
  out = {}
  known[ANN] = { name = "Ann", second = "Brightwood" }
  known[ME] = { name = "Brann", second = "Quickfoot" }
  gain("Mana Spring", { caster = "Creature-0-1-2-3-3573-0000000001", id = 10494, duration = 600 })
  gain("Inner Fire", { caster = ME })
  see("party1", { name = "Ann", second = "Brightwood", guid = ANN })
  gain("Arcane Intellect", { caster = ANN })
  advance(5)
  ok(quiet(), sent())
  ok(printed():find("Mana Spring") and printed():find("isn't a player"), printed())
  ok(printed():find("your group"), printed())
''',
"Forever: a caster the game can't name yet isn't thanked": r'''
  forever()
  login(nil)
  cmd("debug")
  out = {}
  gain("Arcane Intellect", { caster = ANN })
  advance(5)
  ok(quiet(), sent())
  ok(printed():find("Arcane Intellect") and printed():find("name"), printed())
''',
"Forever: a hidden caster, or a game that won't say, is skipped without an error": r'''
  forever()
  login(nil)
  known[ANN] = { name = "Ann", second = "Brightwood" }
  gain("Arcane Intellect", { caster = SECRET })
  C_UnitAuras.GetAuraCasterGUID = function() error("not allowed right now") end
  gain("Arcane Intellect", { caster = ANN })
  GetPlayerInfoByGUID = function() return SECRET, SECRET, SECRET, SECRET, SECRET, SECRET, SECRET end
  C_UnitAuras.GetAuraCasterGUID = function() return ANN end
  gain("Arcane Intellect", { caster = ANN })
  C_UnitAuras.GetAuraCasterGUID = nil
  gain("Arcane Intellect", { caster = ANN })
  advance(5)
  ok(quiet(), sent())
''',
"Forever: hidden buff details are skipped without an error": r'''
  forever()
  login(nil)
  see("nameplate3", { name = "Ann", second = "Brightwood", guid = ANN })
  gain("Arcane Intellect", { by = SECRET })
  gain(SECRET, { by = "nameplate3" })
  gain("Arcane Intellect", { by = "nameplate3", duration = SECRET })
  gain("Arcane Intellect", { by = "nameplate3", helpful = SECRET })
  fire("UNIT_AURA", "player", SECRET)
  fire("UNIT_AURA", "player", { addedAuras = SECRET })
  fire("UNIT_AURA", "player", { isFullUpdate = true })
  fire("UNIT_AURA", "player", nil)
  advance(5)
  ok(quiet(), sent())
''',
"Forever: group buffs, your own, short ones and other units' are skipped": r'''
  forever()
  login(nil)
  see("party1", { name = "Ann", second = "Brightwood", guid = ANN })
  gain("Arcane Intellect", { by = "party1" })
  gain("Inner Fire", { by = "player" })
  see("nameplate5", { name = "Cid", second = "Marsh", guid = CID })
  gain("Renew", { by = "nameplate5", duration = 15 })
  gain("Curse of Agony", { by = "nameplate5", helpful = false })
  fire("UNIT_AURA", "target", { addedAuras = { { name = "Thorns", spellId = 467, duration = 600, isHelpful = true, sourceUnit = "nameplate5" } } })
  advance(5)
  ok(quiet(), sent())
''',
"Forever: several buffs from one player get one thanks": r'''
  forever()
  login(nil)
  see("nameplate3", { name = "Ann", second = "Brightwood", guid = ANN })
  gain("Arcane Intellect", { by = "nameplate3" })
  gain("Dampen Magic", { by = "nameplate3", id = 604, duration = 600 })
  advance(5)
  ok(#emotes == 1, sent())
''',

# ---- resurrections ----
"an accepted resurrection: the emote and the whisper": r'''
  login(nil)
  resurrectedBy("Bob")
  ok(quiet(), "waits first")
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
  ok(list(said) == "WHISPER:Bob: Thanks for the res, Bob!", sent())
''',
"a resurrector in your group who is your target gets the real emote": r'''
  login(nil)
  see("party1", Bob)
  see("target", Bob)
  resurrectedBy("Bob")
  advance(5)
  ok(list(emotes) == "THANK" and #emoteLines == 0, sent())
''',
"an offer you never accept isn't thanked": r'''
  login(nil)
  fire("RESURRECT_REQUEST", "Bob")
  advance(30)
  ok(quiet(), sent())
''',
"accepting without an offer, or long after one, thanks nobody": r'''
  login(nil)
  AcceptResurrect()
  advance(5)
  ok(quiet(), sent())
  fire("RESURRECT_REQUEST", "Bob")
  advance(200)
  AcceptResurrect()
  advance(5)
  ok(quiet(), sent())
''',
"each resurrection is thanked, however soon after the last": r'''
  login(nil)
  resurrectedBy("Bob")
  advance(30)
  resurrectedBy("Bob")
  advance(5)
  ok(#emotes == 2 and #said == 2, sent())
''',
"resurrections switched off: nothing": r'''
  login(nil)
  HattipDB.res.on = false
  resurrectedBy("Bob")
  advance(5)
  ok(quiet(), sent())
''',
"a hidden resurrector's name is skipped without an error": r'''
  login(nil)
  resurrectedBy(SECRET)
  advance(5)
  ok(quiet(), sent())
''',
"Forever: a resurrector written with a surname is found in the group": r'''
  forever()
  login(nil)
  see("party1", { name = "Ann", second = "Brightwood", guid = ANN })
  see("target", { name = "Ann", second = "Brightwood", guid = ANN })
  resurrectedBy("Ann Brightwood")
  advance(5)
  ok(list(emotes) == "THANK", sent())
  ok(list(said) == "WHISPER:Ann-Brightwood: Thanks for the res, Ann!", sent())
''',
"Forever: a resurrector written by first name alone gets the whisper name from their unit": r'''
  forever()
  login(nil)
  see("party1", { name = "Ann", second = "Brightwood", guid = ANN })
  resurrectedBy("Ann")
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood", sent())
  ok(list(said) == "WHISPER:Ann-Brightwood: Thanks for the res, Ann!", sent())
''',
"Forever: a resurrector the game has no unit for gets the emote by the name on the offer": r'''
  forever()
  login(nil)
  see("target", { name = "Defias Pillager", guid = "Creature-0-1-2-3-589-0000000001", isPlayer = false })
  resurrectedBy("Ann Brightwood")
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood" and #blocked == 0, sent())
  ok(list(said) == "WHISPER:Ann-Brightwood: Thanks for the res, Ann!", sent())
''',
"Forever: a trade partner gets the emote by name": r'''
  forever()
  login(nil)
  openTrade({ name = "Ann", second = "Brightwood", guid = ANN })
  theyAdd(1, "Conjured Sparkling Water")
  completeTrade()
  advance(5)
  ok(list(emotes) == "THANK Ann Brightwood" and #said == 0, sent())
''',

# ---- summons ----
"an accepted summon is thanked": r'''
  login(nil)
  summonedBy("Bob")
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
  ok(list(said) == "WHISPER:Bob: Thanks for the summon, Bob!", sent())
''',
"a summon you don't accept, or one with no summoner, isn't thanked": r'''
  login(nil)
  summoner = "Bob"
  fire("CONFIRM_SUMMON", 0, false)
  advance(200)
  ok(quiet(), sent())
  summonedBy(nil)
  advance(5)
  ok(quiet(), sent())
''',
"a summon's thanks wait for the loading screen to finish": r'''
  login(nil)
  summonedBy("Bob")
  fire("LOADING_SCREEN_ENABLED")
  advance(20)
  ok(quiet(), "thanked into the loading screen: " .. sent())
  fire("LOADING_SCREEN_DISABLED")
  ok(quiet(), "waits a moment after it")
  advance(5)
  ok(list(emotes) == "THANK Bob" and #said == 1, sent())
''',
"right after a loading screen the thanks still wait a moment": r'''
  login(nil)
  fire("LOADING_SCREEN_ENABLED")
  summonedBy("Bob")
  fire("LOADING_SCREEN_DISABLED")
  advance(1)
  ok(quiet(), sent())
  advance(5)
  ok(#emotes == 1 and #said == 1, sent())
''',

# ---- trades ----
"given an item for nothing: thanks": r'''
  login(nil)
  openTrade(Bob)
  theyAdd(1, "Conjured Sparkling Water")
  completeTrade()
  ok(quiet(), "waits first")
  advance(5)
  ok(list(emotes) == "THANK Bob" and #said == 0, sent())
''',
"with the trade whisper ticked they get the message": r'''
  login(nil)
  HattipDB.trade.whisper = true
  openTrade({ name = "Bob", second = "Stonespine", guid = BOB })
  theyAdd(1, "Conjured Sparkling Water")
  completeTrade()
  advance(5)
  ok(list(said) == "WHISPER:Bob-Stonespine: Thanks, Bob!", sent())
''',
"given gold: thanks": r'''
  login(nil)
  openTrade(Bob)
  theyAddMoney(5000)
  completeTrade()
  advance(5)
  ok(#emotes == 1, sent())
''',
"an enchant or a picked lock on your item: thanks": r'''
  login(nil)
  openTrade(Bob)
  iAdd(7, "Heavy Bronze Lockbox")
  completeTrade()
  advance(5)
  ok(#emotes == 1, sent())
''',
"a swap is thanked too": r'''
  login(nil)
  openTrade(Bob)
  iAdd(1, "Linen Cloth")
  theyAdd(1, "Minor Healing Potion")
  completeTrade()
  advance(5)
  ok(#emotes == 1, sent())
''',
"when only you gave something there's nothing to thank for": r'''
  login(nil)
  openTrade(Bob)
  iAdd(1, "Conjured Sparkling Water")
  completeTrade()
  advance(5)
  ok(quiet(), sent())
''',
"a cancelled trade isn't thanked": r'''
  login(nil)
  openTrade(Bob)
  theyAdd(1, "Conjured Sparkling Water")
  cancelTrade()
  advance(5)
  ok(quiet(), sent())
  -- A trade completing later with someone else doesn't thank for this one.
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  advance(5)
  ok(quiet(), sent())
''',
"an item they took back out isn't thanked": r'''
  login(nil)
  openTrade(Bob)
  theyAdd(1, "Conjured Sparkling Water")
  theyAdd(1, nil)
  iAdd(1, "Linen Cloth")
  completeTrade()
  advance(5)
  ok(quiet(), sent())
''',
"other messages from the game don't count as a finished trade": r'''
  login(nil)
  openTrade(Bob)
  theyAdd(1, "Conjured Sparkling Water")
  fire("UI_INFO_MESSAGE", 1, "Quest accepted")
  fire("UI_INFO_MESSAGE", 1, SECRET)
  advance(5)
  ok(quiet(), sent())
''',
"several trades with one player in a few minutes get one thanks": r'''
  login(nil)
  for i = 1, 3 do
    openTrade(Bob)
    theyAdd(1, "Conjured Sparkling Water")
    completeTrade()
    advance(20)
  end
  ok(#emotes == 1, sent())
''',
"a buff and a trade from the same player are thanked separately": r'''
  login(nil)
  land(Bob, "Arcane Intellect", { id = 1459 })
  advance(5)
  openTrade(Bob)
  theyAdd(1, "Conjured Sparkling Water")
  completeTrade()
  advance(5)
  ok(#emotes == 2, sent())
''',
"trades switched off: nothing": r'''
  login(nil)
  HattipDB.trade.on = false
  openTrade(Bob)
  theyAdd(1, "Conjured Sparkling Water")
  completeTrade()
  advance(5)
  ok(quiet(), sent())
''',
"a trade partner the game won't name is skipped without an error": r'''
  login(nil)
  openTrade({ name = SECRET, guid = SECRET })
  theyAdd(1, "Conjured Sparkling Water")
  completeTrade()
  advance(5)
  ok(quiet(), sent())
''',

# ---- settings page ----
"the settings page shows what is saved": r'''
  login({ buff = { on = false, emote = "BOW", whisper = true, message = "ty {name}" }, every = 12 })
  panel():Show()
  ok(row("buff").check.checked == false and row("res").check.checked == true, "tick boxes")
  ok(row("buff").emote:GetText() == "Bow" and row("res").emote:GetText() == "Thank", row("buff").emote:GetText())
  ok(row("buff").whisper.checked == true and row("trade").whisper.checked == false, "whisper boxes")
  ok(row("buff").message:GetText() == "ty {name}", row("buff").message:GetText())
  ok(panel().every:GetText() == "12", panel().every:GetText())
''',
"ticking and typing on the settings page changes the settings": r'''
  login(nil)
  panel():Show()
  row("trade").check:Click()
  row("buff").whisper:Click()
  row("buff").message:Type("cheers {name}")
  ok(HattipDB.trade.on == false and HattipDB.buff.whisper == true, "tick boxes")
  ok(HattipDB.buff.message == "cheers {name}", HattipDB.buff.message)
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(said) == "WHISPER:Bob: cheers Bob", sent())
''',
"the emote dropdown lists the emotes and None": r'''
  login(nil)
  panel():Show()
  ok(panel().menu:IsShown() == false, "closed to start with")
  row("summon").emote:Click()
  local m = menu()
  ok(m[1] == "None" and list(m):find("Thank") and list(m):find("Bow") and list(m):find("Salute"), list(m))
  choose("Salute")
  ok(HattipDB.summon.emote == "SALUTE" and row("summon").emote:GetText() == "Salute", HattipDB.summon.emote)
  ok(panel().menu:IsShown() == false, "closes after a pick")
  ok(HattipDB.buff.emote == "THANK", "the other rows are untouched")
  row("summon").emote:Click()
  choose("None")
  ok(HattipDB.summon.emote == "" and row("summon").emote:GetText() == "None", HattipDB.summon.emote)
''',
"a click outside the dropdown, or on it again, closes it": r'''
  login(nil)
  panel():Show()
  row("buff").emote:Click()
  ok(panel().menu:IsShown() and panel().catcher:IsShown(), "open")
  panel().catcher:Click()
  ok(not panel().menu:IsShown() and not panel().catcher:IsShown(), "closed by a click elsewhere")
  row("buff").emote:Click()
  row("buff").emote:Click()
  ok(not panel().menu:IsShown(), "closed by a second click")
  row("buff").emote:Click()
  panel():Hide()
  ok(not panel().menu:IsShown(), "closed with the page")
''',
"every emote in the list is one the game knows, and is aimed at the player": r'''
  login(nil)
  panel():Show()
  row("buff").emote:Click()
  local labels = menu()
  ok(#labels >= 10, "a decent choice: " .. list(labels))
  for i = 2, #labels do
    row("buff").emote:Click()
    if not panel().menu:IsShown() then row("buff").emote:Click() end
    choose(labels[i])
    emotes = {}
    HattipDB.every = 0
    land(Bob, "Power Word: Fortitude")
    advance(5)
    ok(#emotes == 1 and emotes[1]:find("^%u+ Bob$") and #emoteLines == 0, labels[i] .. ": " .. sent())
    ok(emotes[1] == labels[i]:upper() .. " Bob", labels[i] .. ": " .. emotes[1])
  end
''',
"the minutes box takes a number from 0 to 60": r'''
  login(nil)
  panel():Show()
  panel().every:Type("10")
  ok(HattipDB.every == 10, tostring(HattipDB.every))
  panel().every:Type("0")
  ok(HattipDB.every == 0, tostring(HattipDB.every))
  panel().every:Type("abc")
  ok(HattipDB.every == 0, "letters change nothing: " .. tostring(HattipDB.every))
  panel().every:Type("500")
  ok(HattipDB.every == 60, "capped: " .. tostring(HattipDB.every))
  panel().every:Type("")
  panel().every:Leave()
  ok(panel().every:GetText() == "60", "an emptied box shows the setting again: " .. panel().every:GetText())
''',

# ---- commands ----
"/hattip opens the settings": r'''
  login(nil)
  cmd("")
  ok(opened == 77, "opened")
''',
"/hattip in a fight waits and opens the settings afterwards": r'''
  login(nil)
  fighting = true
  local o = cmd("")
  ok(opened == nil and o:find("fight"), o)
  fighting = false
  fire("PLAYER_REGEN_ENABLED")
  ok(opened == 77, "opened after the fight")
''',
"/hattip test says what each kind of thanks would do, and sends nothing": r'''
  login(nil)
  HattipDB.trade.on = false
  HattipDB.summon.emote = ""
  local o = cmd("test")
  ok(o:find("Buffs: /thank Bob", 1, true) and not o:find("thanks Bob.", 1, true), o)
  ok(o:find("Resurrections: ") and o:find("Thanks for the res, Bob!", 1, true), o)
  ok(o:find("Summons: whisper", 1, true), o)
  ok(o:find("Trades: off", 1, true), o)
  advance(10)
  ok(quiet(), sent())
''',
"Forever: /hattip test says the emote is aimed by name": r'''
  forever()
  login(nil)
  local o = cmd("test")
  ok(not o:find("thanks Bob.", 1, true) and o:find("Buffs: /thank Bob", 1, true), o)
''',
"/hattip help lists the commands": r'''
  login(nil)
  local o = cmd("help")
  ok(o:find("/hattip test", 1, true) and o:find("/hattip debug", 1, true), o)
''',
"an unknown command says so": r'''
  login(nil)
  local o = cmd("dance")
  ok(o:find("no command called dance") and o:find("/hattip help", 1, true), o)
''',

# ---- debug ----
"/hattip debug prints what it sees, and why it does nothing": r'''
  login(nil)
  local o = cmd("debug")
  ok(o:find("debug on") and o:find("combat log") and o:find("by name"), o)
  see("party1", Ann)
  out = {}
  land(Bob, "Power Word: Fortitude")
  land(Ann, "Arcane Intellect", { id = 1459 })
  land(Bob, "Renew", { id = 139, duration = 15 })
  advance(5)
  local p = printed()
  ok(p:find("Bob") and p:find("Power Word: Fortitude"), p)
  ok(p:find("Ann") and p:find("your group"), p)
  ok(p:find("Renew") and p:find("too short"), p)
''',
"Forever: /hattip debug says how buffs are seen there": r'''
  forever()
  login(nil)
  local o = cmd("debug")
  ok(o:find("nameplate") and o:find("by name"), o)
''',
"debug is saved, shown on the settings page, and says so at login": r'''
  login(nil)
  ok(HattipDB.debug == false, "off to start with")
  panel():Show()
  ok(panel().debug.checked == false, "the box is unticked")
  panel().debug:Click()
  ok(HattipDB.debug == true and printed():find("debug on"), printed())
  local saved = HattipDB
  out = {}
  login(saved)
  local o = printed()
  ok(o:find("debug is on", 1, true) and o:find("/hattip debug", 1, true), o)
  ok(select(2, o:gsub("\n", "\n")) == 0, "one line at login: " .. o)
  panel():Show()
  ok(panel().debug.checked == true, "the box is ticked")
  ok(cmd("debug"):find("debug off"), "off")
  ok(panel().debug.checked == false, "the box follows the command")
  saved = HattipDB
  out = {}
  login(saved)
  ok(not printed():find("debug") and HattipDB.debug == false, "and it stays off")
''',
"a saved debug value that isn't on or off counts as off": r'''
  out = {}
  login({ debug = "yes" })
  ok(HattipDB.debug == false and not printed():find("debug"), "off")
  panel():Show()
  ok(panel().debug.checked == false, "unticked")
''',
"/hattip says so if loading failed": r'''
  login(nil)
  events = {}
  assert(loadstring(ADDON_SRC, "Hattip.lua"))("Hattip")
  ok(cmd("test"):find("didn't finish loading"), cmd("test"))
''',
"a game without the resurrect or summon functions still loads": r'''
  AcceptResurrect = nil
  C_SummonInfo = nil
  login(nil)
  land(Bob, "Power Word: Fortitude")
  advance(5)
  ok(list(emotes) == "THANK Bob", sent())
  ok(cmd("help"):find("/hattip test", 1, true), "commands work")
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
        print("PASS", name)
    except Exception as e:
        failed += 1
        print("FAIL", name, "->", str(e).splitlines()[0])
print("failed:", failed)
sys.exit(1 if failed else 0)

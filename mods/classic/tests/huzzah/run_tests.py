"""Runs Huzzah.lua against a small fake WoW API. Usage: python run_tests.py path/to/Huzzah.lua"""
import pathlib
import sys
from lupa import lua51

ADDON = open(sys.argv[1], encoding="utf-8").read()
# Hawker, the addon Huzzah can take lines from: one scenario runs the real one.
HAWKER = (pathlib.Path(sys.argv[1]).resolve().parent.parent / "Hawker" / "Hawker.lua").read_text(encoding="utf-8")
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
math.random = function(a, b) if a then return b or a end return 0.5 end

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

-- Units the game can name. Each: name, realm (nil = ours), level, and flags.
units = { player = { name = "Zaphiruz", level = 19, isPlayer = true, guid = "Player-1-00000001" } }
function UnitGUID(u) local x = units[u]; if x then return x.guid end end
-- The group changed a while ago: the quiet moment after someone joins is over.
function joined() fire("GROUP_ROSTER_UPDATE"); advance(10) end
function GetRealmName() return "Whitemane" end
function GetNormalizedRealmName() return "Whitemane" end
function UnitName(u) local x = units[u]; if x then return x.name, x.realm end end
function UnitLevel(u) local x = units[u]; return x and x.level or 0 end
function UnitExists(u) return units[u] ~= nil end
function UnitIsPlayer(u) local x = units[u]; return x ~= nil and x.isPlayer == true end
function UnitIsUnit(a, b) return units[a] ~= nil and units[a] == units[b] end
function UnitInParty(u) local x = units[u]; return x ~= nil and x.group == true and not raid end
function UnitInRaid(u) local x = units[u]; if x and x.group and raid then return 1 end end
function UnitIsInMyGuild(u) local x = units[u]; return x ~= nil and x.guild == true end
raid = false
function IsInGroup() for u, x in pairs(units) do if x.group then return true end end return false end
function IsInRaid() return raid and IsInGroup() end
function Ambiguate(name, how)
  if how == "short" then return (name:gsub("%-.*$", "")) end
  return (name:gsub("%-Whitemane$", ""))
end
-- A player the game knows under `unit` (party1, target, nameplate3, ...).
function see(unit, p) units[unit] = { name = p.name, realm = p.realm, level = p.level, isPlayer = true,
                                      group = p.group, guild = p.guild, guid = p.guid } end
-- World of Warcraft: Forever. The second value of UnitName is the surname
-- there, not a realm (see() keeps it in `realm`), the realm name is blank,
-- and the guild list writes a member "First Surname".
function forever()
  tocVersion = 16001
  function GetRealmName() return "" end
  function GetNormalizedRealmName() return "" end
  units.player = { name = "Brann", realm = "Quickfoot", level = 19, isPlayer = true, guid = ME }
end
-- That unit's player levels up.
function ding(unit, level) units[unit].level = level; fire("UNIT_LEVEL", unit) end

-- Guild roster.
guild = true
roster = {}
rosterRequests = 0
function IsInGuild() return guild end
function GetNumGuildMembers() return #roster, #roster end
function GetGuildRosterInfo(i)
  local m = roster[i]
  if m then return m.name, "Member", 2, m.level, "Mage", "Elwynn Forest", "", "", m.online,
                   0, "MAGE", 0, 0, false, false, 4, m.guid end
end
C_GuildInfo = { GuildRoster = function() rosterRequests = rosterRequests + 1 end }

-- Chat and emotes.
said, emotes, emoteLines = {}, {}, {}  -- messages, real emotes, custom emote lines
lockdown = false
emoteBlocked = false
-- Which game: 11509 is Classic Era, 16001 is Forever.
tocVersion = 11509
function GetBuildInfo() return "1.15.9", "60000", "Nov 1 2026", tocVersion end
-- Forever blocks emote lines sent without a key press: the call does nothing
-- and raises no error (BugSack shows ADDON_ACTION_BLOCKED).
blocked = {}
C_ChatInfo = {
  SendChatMessage = function(msg, chatType, lang, target)
    assert(#msg <= 255, "message too long")
    if lockdown then table.insert(blocked, msg); return end
    if chatType == "EMOTE" then
      if tocVersion >= 16000 then table.insert(blocked, msg); return end
      if emoteBlocked then error("blocked") end
      table.insert(emoteLines, msg)
      return
    end
    table.insert(said, chatType .. (target and (":" .. target) or "") .. ": " .. msg)
  end,
  PerformEmote = function(token, target) table.insert(emotes, token .. (target and (" " .. target) or "")); return false end,
  InChatMessagingLockdown = function() return lockdown end,
  -- Hidden addon messages. The result is one of Enum.SendAddonMessageResult:
  -- 0 sent, 3 throttled, 11 chat is locked.
  RegisterAddonMessagePrefix = function(prefix) prefixes[prefix] = true; return 0 end,
  SendAddonMessage = function(prefix, msg, chatType, target)
    assert(prefixes[prefix], "sent a hidden message without registering its prefix")
    assert(#msg <= 255, "hidden message too long")
    hiddenTries = hiddenTries + 1
    if lockdown then return 11 end
    if addonResult ~= 0 then return addonResult end
    table.insert(hidden, chatType .. ": " .. msg)
    return 0
  end,
}
hidden, prefixes, hiddenTries, addonResult = {}, {}, 0, 0
-- A hidden Huzzah message arrives.
function hear(channel, sender, text) fire("CHAT_MSG_ADDON", "Huzzah", text, channel, sender, "", 0, 0, "", 0) end
ME, ANN, BOB = "Player-1-00000001", "Player-1-00000002", "Player-1-00000003"

-- Forever hides some values from addons ("secret values").
SECRET = setmetatable({}, { __index = function() error("read a secret value") end })
function issecretvalue(v) return rawequal(v, SECRET) end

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
    if not self.enabled then return end   -- a greyed box takes no typing
    if self.maxLetters and #t > self.maxLetters then t = t:sub(1, self.maxLetters) end
    self.text = t
    if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self, true) end
  end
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
function login(saved)
  HuzzahDB = saved
  events, timers, categories = {}, {}, {}
  assert(loadstring(ADDON_SRC, "Huzzah.lua"))("Huzzah")
  fire("ADDON_LOADED", "Huzzah")
  fire("PLAYER_LOGIN")
end
function cmd(s) out = {}; SlashCmdList.HUZZAH(s); return table.concat(out, "\n") end
function ok(c, m) if not c then error("FAIL: " .. m, 2) end end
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
-- Turn the mouse wheel over the open menu: -1 is down.
function wheel(delta) panel().menu.scripts.OnMouseWheel(panel().menu, delta) end
-- Turn every kind on, so tests about one kind don't depend on the defaults.
function allOn() for _, k in ipairs({ "group", "guild", "stranger", "self" }) do HuzzahDB[k].on = true end end

-- A stand-in for Hawker, the addon that keeps lists of lines:
-- hawker({ { name = "grats", lines = { ... } }, ... }). Lines come in order.
picks = 0
function hawker(lists)
  function HawkerPresets() local t = {} for i, l in ipairs(lists) do t[i] = l.name end return t end
  function HawkerPick(name)
    picks = picks + 1
    for _, l in ipairs(lists) do
      if l.name:lower() == tostring(name):lower() then
        if #l.lines == 0 then return nil, "no lines in " .. l.name end
        l.at = (l.at or 0) % #l.lines + 1
        return l.lines[l.at]
      end
    end
    return nil, "no preset called " .. tostring(name)
  end
end
-- The real Hawker, loaded before Huzzah as the game does (it is an optional dependency).
random = function(n) return 1 end
function GetChannelName() return 0 end
function loadHawker(saved)
  HawkerDB, HawkerCharDB = saved, nil
  events = {}
  assert(loadstring(HAWKER_SRC, "Hawker.lua"))("Hawker")
  fire("ADDON_LOADED", "Hawker")
  fire("PLAYER_LOGIN")
end
'''

SCENARIOS = {
# ---- settings ----
"first login sets up the defaults": r'''
  login(nil)
  ok(HuzzahDB.group.on and HuzzahDB.guild.on, "group and guild on")
  ok(not HuzzahDB.stranger.on and not HuzzahDB.self.on, "strangers and own off")
  ok(HuzzahDB.group.emote == "CHEER" and HuzzahDB.group.message == "Gz {name}, {level}!", "group defaults")
  ok(HuzzahDB.self.emote == "FLEX" and HuzzahDB.self.message == "Ding {level}!", "own defaults")
''',
"saved settings are kept and missing ones filled in": r'''
  login({ group = { on = false, emote = "", message = "yay" } })
  ok(HuzzahDB.group.on == false and HuzzahDB.group.emote == "" and HuzzahDB.group.message == "yay", "kept")
  ok(HuzzahDB.guild.on == true and HuzzahDB.guild.emote == "CONGRATULATE", "filled in")
''',

# ---- group ----
"a group member's ding: emote at them and a party message, after a short wait": r'''
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20)
  ok(#said == 0 and #emotes == 0, "waits first")
  advance(3)
  ok(list(emoteLines) == "cheers for Bob!" and #emotes == 0, list(emoteLines) .. " / " .. list(emotes))
  ok(list(said) == "PARTY: Gz Bob, 20!", list(said))
''',
"in a raid the message goes to raid chat": r'''
  login(nil)
  raid = true
  see("raid4", { name = "Bob", level = 19, group = true })
  joined()
  ding("raid4", 20)
  advance(3)
  ok(list(said) == "RAID: Gz Bob, 20!", list(said))
''',
"a level seen for the first time isn't a ding": r'''
  login(nil)
  see("party1", { name = "Bob", level = 25, group = true })
  fire("UNIT_LEVEL", "party1")
  advance(5)
  ok(#said == 0 and #emotes == 0, "reacted to a level it never saw change")
''',
"one ding seen through several units gets one reaction": r'''
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true })
  see("target", { name = "Bob", level = 19, group = true })
  joined(); fire("PLAYER_TARGET_CHANGED")
  ding("party1", 20); ding("target", 20)
  advance(3)
  ok(#said == 1 and #emotes == 1, list(said))
''',
"each new level is congratulated": r'''
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  ding("party1", 21); advance(3)
  ok(list(said) == "PARTY: Gz Bob, 20! | PARTY: Gz Bob, 21!", list(said))
''',

# ---- guild ----
"your own name on the guild list isn't cheered as a guildmate": r'''
  login(nil)
  HuzzahDB.self.on = true
  roster = { { name = "Zaphiruz-Whitemane", level = 19, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  -- The guild list can show the new level before or after PLAYER_LEVEL_UP.
  roster[1].level = 20
  fire("GUILD_ROSTER_UPDATE")
  fire("PLAYER_LEVEL_UP", 20)
  units.player.level = 21
  fire("PLAYER_LEVEL_UP", 21)
  roster[1].level = 21
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Ding 20! | GUILD: Ding 21!", list(said))
  ok(#emoteLines == 0, "cheered yourself: " .. list(emoteLines))
''',
"your own name on the guild list isn't cheered while the game hides your name": r'''
  login(nil)
  -- Forever can hide UnitName("player") at restricted moments.
  units.player.name = SECRET
  roster = { { name = "Zaphiruz-Whitemane", level = 19, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  roster[1].level = 20
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(#said == 0 and #emoteLines == 0, "cheered yourself: " .. list(said) .. " / " .. list(emoteLines))
''',
"your own name on the guild list isn't cheered when its realm is written differently": r'''
  login(nil)
  roster = { { name = "Zaphiruz-White Mane", level = 19, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  roster[1].level = 20
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(#said == 0 and #emoteLines == 0, "cheered yourself: " .. list(said) .. " / " .. list(emoteLines))
''',
"your guild list entry is found by its character ID, however its name is written": r'''
  login(nil)
  HuzzahDB.self.on = true
  roster = { { name = "Ann-Whitemane", level = 10, online = true, guid = "Player-1-00000002" },
             { name = "ZAPHIRUZ", level = 19, online = true, guid = "Player-1-00000001" } }
  fire("GUILD_ROSTER_UPDATE")
  roster[2].level = 20
  fire("GUILD_ROSTER_UPDATE")
  advance(60)
  ok(#said == 0 and #emoteLines == 0, "cheered yourself: " .. list(said) .. " / " .. list(emoteLines))
  local o = cmd("debug")
  ok(o:find("the guild list has you as ZAPHIRUZ"), o)
''',
"no guild cheer for the level you just reached, whoever the guild list says it is": r'''
  login(nil)
  HuzzahDB.self.on = true
  cmd("debug")
  -- An entry Huzzah can't tell is you: a different name, no character ID.
  roster = { { name = "Unrecognised-Whitemane", level = 19, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  out = {}
  -- The guild list can change just before PLAYER_LEVEL_UP, or just after.
  roster[1].level = 20
  fire("GUILD_ROSTER_UPDATE")
  units.player.level = 20
  fire("PLAYER_LEVEL_UP", 20)
  advance(3)
  ok(list(said) == "GUILD: Ding 20!", "cheered your own level: " .. list(said))
  ok(table.concat(out, "\n"):find("you just reached level 20"), "debug says why: " .. table.concat(out, "\n"))
  advance(60)
  units.player.level = 21
  fire("PLAYER_LEVEL_UP", 21)
  advance(2)
  roster[1].level = 21
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Ding 20! | GUILD: Ding 21!", "after the roster: " .. list(said))
''',
"a guildmate reaching some other level right after your ding is still cheered": r'''
  login(nil)
  HuzzahDB.self.on = true
  roster = { { name = "Ann-Whitemane", level = 10, online = true, guid = "Player-1-00000002" } }
  fire("GUILD_ROSTER_UPDATE")
  units.player.level = 20
  fire("PLAYER_LEVEL_UP", 20)
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Ding 20! | GUILD: Grats on 11, Ann!", list(said))
''',
"/huzzah debug says how much of the guild list it could read": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true },
             { name = SECRET, level = 19, online = true } }
  local o = cmd("debug")
  ok(o:find("not on the guild list") and o:find("2 members, 1 hidden"), o)
''',
"/huzzah debug shows how the guild list writes your name": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true },
             { name = "Zaphiruz-White Mane", level = 19, online = true } }
  local o = cmd("debug")
  ok(o:find("You are Zaphiruz%-Whitemane; the guild list has you as Zaphiruz%-White Mane"), o)
  roster = {}
  o = cmd("debug"); o = cmd("debug")
  ok(o:find("not on the guild list"), o)
''',
"a unit that is you isn't cheered, even when the game won't say it's you": r'''
  login(nil)
  -- Your own nameplate, where UnitIsUnit(unit, "player") came back false.
  see("nameplate1", { name = "Zaphiruz", level = 19, guild = true })
  fire("NAME_PLATE_UNIT_ADDED", "nameplate1")
  ding("nameplate1", 20)
  advance(3)
  ok(#said == 0 and #emoteLines == 0, "cheered yourself: " .. list(said) .. " / " .. list(emoteLines))
''',
"/huzzah debug says where a ding was seen": r'''
  login(nil)
  cmd("debug")
  roster = { { name = "Ann-Whitemane", level = 10, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  see("target", { name = "Cid", level = 30 })
  fire("PLAYER_TARGET_CHANGED")
  out = {}
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  ding("target", 31)
  local o = table.concat(out, "\n")
  ok(o:find("Ann%-Whitemane reached level 11 %(guild, from the guild list%)"), o)
  ok(o:find("Cid%-Whitemane reached level 31 %(stranger, from target%)"), o)
''',
"a guildmate's ding is found when the guild list refreshes": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  advance(5)
  ok(#said == 0, "the first look is only remembered")
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(emoteLines) == "congratulates Ann!", list(emoteLines))
  ok(list(said) == "GUILD: Grats on 11, Ann!", list(said))
''',
"the guild list is asked for regularly": r'''
  login(nil)
  local before = rosterRequests
  advance(120)
  ok(rosterRequests >= before + 3, "asked " .. (rosterRequests - before) .. " times")
''',
"offline guildmates and other realms are handled": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = false },
             { name = "Cid-Mograine", level = 30, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  roster[1].level = 11
  roster[2].level = 31
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Grats on 31, Cid!", list(said))
  ok(list(emoteLines) == "congratulates Cid!", list(emoteLines))
''',
"a guildmate in your group gets only the group reaction": r'''
  login(nil)
  roster = { { name = "Bob-Whitemane", level = 19, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  see("party1", { name = "Bob", level = 19, group = true, guild = true })
  joined()
  ding("party1", 20)
  roster[1].level = 20
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "PARTY: Gz Bob, 20!", list(said))
''',
"a guildmate you're looking at is congratulated right away, once": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  see("target", { name = "Ann", level = 10, guild = true })
  fire("PLAYER_TARGET_CHANGED")
  ding("target", 11)
  advance(3)
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Ann!", list(said))
''',

# ---- Forever: one player, written two ways ----
"Forever: a guild mate in your group who dings gets one reaction": r'''
  forever(); login(nil); allOn()
  roster = { { name = "Tobbin Greywhistle", level = 19, online = true, guid = ANN },
             { name = "Brann Quickfoot", level = 19, online = true, guid = ME } }
  fire("GUILD_ROSTER_UPDATE")
  see("party1", { name = "Tobbin", realm = "Greywhistle", level = 19, group = true, guild = true, guid = ANN })
  joined()
  ding("party1", 20)
  roster[1].level = 20
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "PARTY: Gz Tobbin, 20!", list(said))
''',
"Forever: a guild mate you're looking at is congratulated once": r'''
  forever(); login(nil); allOn()
  roster = { { name = "Tobbin Greywhistle", level = 10, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  see("target", { name = "Tobbin", realm = "Greywhistle", level = 10, guild = true, guid = ANN })
  fire("PLAYER_TARGET_CHANGED")
  ding("target", 11)
  advance(3)
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Tobbin!", list(said))
''',
"Forever: the guild list's ding is seen first, the unit's second: still once": r'''
  forever(); login(nil); allOn()
  roster = { { name = "Tobbin Greywhistle", level = 10, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  see("target", { name = "Tobbin", realm = "Greywhistle", level = 10, guild = true, guid = ANN })
  fire("PLAYER_TARGET_CHANGED")
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  ding("target", 11)
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Tobbin!", list(said))
  ok(list(emotes) == "CONGRATULATE", "they're your target, so the real emote plays: " .. list(emotes))
''',
"Forever: a guild mate seen only on the guild list is named by first name": r'''
  forever(); login(nil); allOn()
  roster = { { name = "Tobbin Greywhistle", level = 10, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Tobbin!", list(said))
''',
"Forever: a group member who shares your first name is still cheered": r'''
  forever(); login(nil); allOn()
  see("party1", { name = "Brann", realm = "Oakfist", level = 19, group = true, guid = BOB })
  joined()
  ding("party1", 20)
  advance(3)
  ok(list(said) == "PARTY: Gz Brann, 20!", list(said))
''',
"Forever: your own nameplate isn't cheered, whatever the game says it is": r'''
  forever(); login(nil); allOn()
  -- UnitIsUnit(unit, "player") came back false, but the character ID is yours.
  see("nameplate1", { name = "Brann", realm = "Quickfoot", level = 19, guild = true, guid = ME })
  fire("NAME_PLATE_UNIT_ADDED", "nameplate1")
  ding("nameplate1", 20)
  advance(3)
  ok(#said == 0 and #emotes == 0, "cheered yourself: " .. list(said) .. " / " .. list(emotes))
''',
"Forever: a stranger is whispered with their surname, and named by first name": r'''
  forever(); login(nil); allOn()
  see("target", { name = "Mirelle", realm = "Ashdown", level = 10, guid = BOB })
  fire("PLAYER_TARGET_CHANGED")
  ding("target", 11)
  advance(3)
  ok(list(said) == "WHISPER:Mirelle-Ashdown: Gz on 11!", list(said))
''',
"two players with one name on different realms are each cheered": r'''
  login(nil); allOn()
  see("target", { name = "Eve", realm = "Mograine", level = 40, guid = ANN })
  fire("PLAYER_TARGET_CHANGED")
  see("mouseover", { name = "Eve", level = 40, guid = BOB })
  fire("UPDATE_MOUSEOVER_UNIT")
  ding("target", 41); ding("mouseover", 41)
  advance(3)
  ok(#said == 2, list(said))
''',

# ---- strangers ----
"strangers are off until switched on": r'''
  login(nil)
  see("nameplate3", { name = "Dee", level = 30 })
  fire("NAME_PLATE_UNIT_ADDED", "nameplate3")
  ding("nameplate3", 31)
  advance(3)
  ok(#said == 0 and #emotes == 0 and #emoteLines == 0, "reacted while off")
''',
"a stranger nearby gets an emote and a whisper": r'''
  login(nil); allOn()
  see("nameplate3", { name = "Dee", level = 30 })
  fire("NAME_PLATE_UNIT_ADDED", "nameplate3")
  ding("nameplate3", 31)
  advance(3)
  ok(list(emoteLines) == "applauds Dee.", list(emoteLines))
  ok(list(said) == "WHISPER:Dee: Gz on 31!", list(said))
''',
"a stranger from another realm is whispered by full name": r'''
  login(nil); allOn()
  see("mouseover", { name = "Eve", realm = "Mograine", level = 40 })
  fire("UPDATE_MOUSEOVER_UNIT")
  ding("mouseover", 41)
  advance(3)
  ok(list(said) == "WHISPER:Eve-Mograine: Gz on 41!", list(said))
''',
"monsters levelling don't count": r'''
  login(nil); allOn()
  units.target = { name = "Hogger", level = 11, isPlayer = false }
  fire("PLAYER_TARGET_CHANGED")
  units.target.level = 12; fire("UNIT_LEVEL", "target")
  advance(3)
  ok(#said == 0 and #emotes == 0, "reacted to a monster")
''',

# ---- your own ----
"your own ding: an emote and a guild message, when switched on": r'''
  login(nil)
  fire("PLAYER_LEVEL_UP", 20)
  advance(3)
  ok(#said == 0, "off by default")
  HuzzahDB.self.on = true
  fire("PLAYER_LEVEL_UP", 21)
  advance(3)
  ok(list(emotes) == "FLEX", list(emotes))
  ok(list(said) == "GUILD: Ding 21!", list(said))
''',
"your own ding outside a guild skips the message": r'''
  guild = false
  login(nil); allOn()
  fire("PLAYER_LEVEL_UP", 20)
  advance(3)
  ok(#said == 0 and list(emotes) == "FLEX", list(said) .. " / " .. list(emotes))
''',
"your own UNIT_LEVEL isn't counted twice": r'''
  login(nil); allOn()
  units.player.level = 20
  fire("UNIT_LEVEL", "player")
  fire("PLAYER_LEVEL_UP", 20)
  advance(3)
  ok(#said == 1, list(said))
''',

"the person you're targeting gets the real emote, aimed at them": r'''
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true })
  units.target = units.party1
  joined()
  ding("party1", 20); advance(3)
  ok(list(emotes) == "CHEER", "a plain emote aims at the target: " .. list(emotes))
  ok(#emoteLines == 0, list(emoteLines))
''',
"someone else targeted: the custom line still names the one who dinged": r'''
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true })
  see("target", { name = "Ann", level = 40 })
  joined()
  ding("party1", 20); advance(3)
  ok(#emotes == 0 and list(emoteLines) == "cheers for Bob!", list(emotes) .. " / " .. list(emoteLines))
''',
"if a custom line can't be sent, no plain emote at someone else": r'''
  login(nil)
  emoteBlocked = true
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  units.target = { name = "Hogger", level = 11, isPlayer = false }
  ding("party1", 20); advance(3)
  ok(#emotes == 0 and #emoteLines == 0, "cheered at Hogger: " .. list(emotes))
  units.target = nil
  emoteBlocked, lockdown = false, true
  ding("party1", 21); advance(3)
  ok(#emotes == 0 and #emoteLines == 0, "locked chat, emoted anyway: " .. list(emotes))
''',
"every emote has its own wording": r'''
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  for i, e in ipairs({ "APPLAUD", "BOW", "CLAP", "DANCE", "FLEX", "GRIN", "HUG", "ROAR", "SALUTE", "WAVE", "LAUGH" }) do
    HuzzahDB.group.emote = e
    ding("party1", 20 + i); advance(3)
  end
  ok(#emoteLines == 11, "got " .. #emoteLines)
  for _, l in ipairs(emoteLines) do ok(l:find("Bob"), l) end
  ok(emoteLines[2] == "bows to Bob." and emoteLines[10] == "waves at Bob.", list(emoteLines))
  ok(emoteLines[11] == "laughs at Bob.", "an emote without its own wording: " .. emoteLines[11])
''',

# ---- what gets sent ----
"an empty emote or message is skipped": r'''
  login(nil)
  HuzzahDB.group.emote = ""
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  ok(#emotes == 0 and #emoteLines == 0 and #said == 1, "no emote")
  HuzzahDB.group.emote, HuzzahDB.group.message = "CHEER", "  "
  ding("party1", 21); advance(3)
  ok(#emoteLines == 1 and #said == 1, "no message")
''',
"switched off: nothing at all": r'''
  login(nil)
  HuzzahDB.group.on = false
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  ok(#said == 0 and #emotes == 0 and #emoteLines == 0, "reacted while off")
''',
"names with odd characters are put in safely": r'''
  login(nil)
  HuzzahDB.group.message = "{name}%1 hit {level}! {name}"
  see("party1", { name = "B%ob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  ok(list(said) == "PARTY: B%ob%1 hit 20! B%ob", list(said))
''',
"a message too long for chat isn't sent": r'''
  login(nil)
  HuzzahDB.group.message = string.rep("{name}", 60)
  see("party1", { name = "Bobbington", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  ok(#said == 0, "sent a long message")
  ok(#emoteLines == 1, "the emote still happens")
''',
"while chat is locked the message waits, and goes out when the lock lifts": r'''
  login(nil)
  cmd("debug")
  lockdown = true
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  out = {}
  ding("party1", 20); advance(3)
  ok(#said == 0 and #blocked == 0, "sent during lockdown")
  ok(table.concat(out, "\n"):find("try 1 of 3 in 5s"), "debug says it waits: " .. table.concat(out, "\n"))
  advance(5)
  ok(#said == 0 and #blocked == 0, "sent during lockdown, on the second try")
  lockdown = false
  advance(5)
  ok(list(said) == "PARTY: Gz Bob, 20!", "not sent after the lock lifted: " .. list(said))
  advance(60)
  ok(#said == 1, "sent again: " .. list(said))
''',
"a message that keeps failing is tried three more times, then dropped": r'''
  login(nil)
  cmd("debug")
  lockdown = true
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  out = {}
  ding("party1", 20)
  advance(3 + 15)
  ok(table.concat(out, "\n"):find("gave up"), "debug says it gave up: " .. table.concat(out, "\n"))
  lockdown = false
  advance(60)
  ok(#said == 0, "sent after giving up: " .. list(said))
''',
"a waiting message is dropped if the group is gone by the next try": r'''
  login(nil)
  lockdown = true
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  units.party1 = nil
  lockdown = false
  advance(20)
  ok(#said == 0, list(said))
''',

# ---- joining and rejoining ----
"someone who rejoins your group at a higher level isn't cheered for the levels in between": r'''
  login(nil)
  cmd("debug")
  see("party1", { name = "Bob", level = 20, group = true })
  joined()
  units.party1 = nil
  fire("GROUP_ROSTER_UPDATE")
  advance(600)
  -- Back at 22. The game reports the level before the group change.
  out = {}
  see("party1", { name = "Bob", level = 22, group = true })
  fire("UNIT_LEVEL", "party1")
  fire("GROUP_ROSTER_UPDATE")
  advance(10)
  ok(#said == 0 and #emoteLines == 0, "cheered a level gained outside the group: " .. list(said))
  ok(table.concat(out, "\n"):find("Bob%-Whitemane joined your group at level 22"), table.concat(out, "\n"))
  -- A level gained in the group is still cheered.
  ding("party1", 23); advance(3)
  ok(list(said) == "PARTY: Gz Bob, 23!", list(said))
''',
"a rejoining member whose level the game shows late isn't cheered": r'''
  login(nil)
  see("party1", { name = "Bob", level = 20, group = true })
  joined()
  units.party1 = nil
  fire("GROUP_ROSTER_UPDATE")
  advance(600)
  -- Far away: no level yet when the group changes, then it arrives.
  see("party1", { name = "Bob", level = 0, group = true })
  fire("GROUP_ROSTER_UPDATE")
  advance(1)
  ding("party1", 22)
  advance(10)
  ok(#said == 0 and #emoteLines == 0, "cheered a level gained outside the group: " .. list(said))
  ding("party1", 23); advance(3)
  ok(list(said) == "PARTY: Gz Bob, 23!", list(said))
''',
"an older level shown for a moment after joining isn't a ding": r'''
  login(nil)
  cmd("debug")
  see("party1", { name = "Bob", level = 20, group = true })
  joined()
  units.party1 = nil
  fire("GROUP_ROSTER_UPDATE")
  advance(600)
  see("party1", { name = "Bob", level = 21, group = true })
  fire("GROUP_ROSTER_UPDATE")
  advance(2)
  out = {}
  ding("party1", 22)
  advance(10)
  ok(#said == 0 and #emoteLines == 0, "cheered 21 then 22 on joining: " .. list(said))
  ok(table.concat(out, "\n"):find("just after joining"), "debug says why: " .. table.concat(out, "\n"))
''',
"joining a raid with someone you saw earlier: their level is only noted": r'''
  login(nil); allOn()
  see("target", { name = "Bob", level = 18 })
  fire("PLAYER_TARGET_CHANGED")
  units.target = nil
  advance(600)
  raid = true
  see("raid2", { name = "Bob", level = 20, group = true })
  fire("UNIT_LEVEL", "raid2")
  fire("GROUP_ROSTER_UPDATE")
  advance(10)
  ok(#said == 0 and #emoteLines == 0, list(said))
  ding("raid2", 21); advance(3)
  ok(list(said) == "RAID: Gz Bob, 21!", list(said))
''',
"someone who rejoins the guild at a higher level isn't cheered": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true }, { name = "Cid-Whitemane", level = 30, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  roster = { { name = "Cid-Whitemane", level = 30, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  roster = { { name = "Ann-Whitemane", level = 12, online = true }, { name = "Cid-Whitemane", level = 30, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(#said == 0, "cheered levels gained outside the guild: " .. list(said))
  roster[1].level = 13
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Grats on 13, Ann!", list(said))
''',
"a guild list the game hid for a moment doesn't forget who was on it": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true }, { name = "Cid-Whitemane", level = 30, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  local full = roster
  roster = {}
  fire("GUILD_ROSTER_UPDATE")
  roster = { { name = SECRET, level = 10, online = true }, { name = "Cid-Whitemane", level = 30, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  roster = full
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Ann!", list(said))
''',

# ---- the hidden message ----
"your level-up is told to guild and group by hidden message, even with the You line off": r'''
  login(nil)
  cmd("debug")
  ok(HuzzahDB.self.on == false, "the You line is off by default")
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  out = {}
  units.player.level = 20
  fire("PLAYER_LEVEL_UP", 20)
  ok(list(hidden) == "GUILD: 1;ding;" .. ME .. ";20 | PARTY: 1;ding;" .. ME .. ";20", list(hidden))
  ok(table.concat(out, "\n"):find("told the guild you reached level 20"), table.concat(out, "\n"))
  advance(3)
  ok(#said == 0 and #emotes == 0, "the visible line stays off: " .. list(said))
''',
"the hidden message goes to raid chat in a raid, and nowhere when alone and guildless": r'''
  login(nil)
  raid = true
  see("raid2", { name = "Bob", level = 19, group = true })
  joined()
  fire("PLAYER_LEVEL_UP", 20)
  ok(list(hidden) == "GUILD: 1;ding;" .. ME .. ";20 | RAID: 1;ding;" .. ME .. ";20", list(hidden))
  hidden, hiddenTries = {}, 0
  units.raid2, guild = nil, false
  fire("PLAYER_LEVEL_UP", 21)
  advance(60)
  ok(#hidden == 0 and hiddenTries == 0, list(hidden))
''',
"on Forever the hidden message is sent the same way, alongside the You line": r'''
  tocVersion = 16001
  login(nil)
  HuzzahDB.self.on = true
  fire("PLAYER_LEVEL_UP", 20)
  ok(list(hidden) == "GUILD: 1;ding;" .. ME .. ";20", list(hidden))
  advance(3)
  ok(list(said) == "GUILD: Ding 20!", list(said))
''',
"the old send functions are used when C_ChatInfo lacks the hidden message ones": r'''
  C_ChatInfo.RegisterAddonMessagePrefix, C_ChatInfo.SendAddonMessage = nil, nil
  function RegisterAddonMessagePrefix(prefix) prefixes[prefix] = true end
  function SendAddonMessage(prefix, msg, chatType)
    assert(prefixes[prefix], "prefix not registered")
    table.insert(hidden, chatType .. ": " .. msg)
  end
  login(nil)
  fire("PLAYER_LEVEL_UP", 20)
  ok(list(hidden) == "GUILD: 1;ding;" .. ME .. ";20", list(hidden))
  advance(60)
  ok(#hidden == 1, "sent again though it went: " .. list(hidden))
''',
"a hidden message that fails is tried again every 5 seconds": r'''
  login(nil)
  addonResult = 3  -- throttled
  fire("PLAYER_LEVEL_UP", 20)
  ok(#hidden == 0 and hiddenTries == 1, "tries: " .. hiddenTries)
  advance(5)
  ok(#hidden == 0 and hiddenTries == 2, "tries: " .. hiddenTries)
  addonResult = 0
  advance(5)
  ok(list(hidden) == "GUILD: 1;ding;" .. ME .. ";20", list(hidden))
  advance(60)
  ok(hiddenTries == 3, "kept sending: " .. hiddenTries)
''',
"a hidden message that keeps failing is dropped after three more tries": r'''
  login(nil)
  lockdown = true
  fire("PLAYER_LEVEL_UP", 20)
  advance(60)
  lockdown = false
  advance(60)
  ok(#hidden == 0 and hiddenTries == 0, "sent after giving up, or while chat was locked: " .. list(hidden))
  addonResult = 9  -- the game's "general error"
  fire("PLAYER_LEVEL_UP", 21)
  advance(60)
  ok(hiddenTries == 4, "one try and three more, got " .. hiddenTries)
  addonResult = 0
  advance(60)
  ok(#hidden == 0, "sent after giving up: " .. list(hidden))
''',
"an error while sending the hidden message doesn't stop your own You line": r'''
  login(nil)
  HuzzahDB.self.on = true
  C_ChatInfo.SendAddonMessage = function() error("blocked") end
  fire("PLAYER_LEVEL_UP", 20)
  advance(3)
  ok(list(said) == "GUILD: Ding 20!", list(said))
''',
"a guildmate's hidden message is cheered at once, and not again when the guild list catches up": r'''
  login(nil)
  cmd("debug")
  roster = { { name = "Ann-Whitemane", level = 10, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  out = {}
  hear("GUILD", "Ann-Whitemane", "1;ding;" .. ANN .. ";11")
  ok(table.concat(out, "\n"):find("Ann%-Whitemane reached level 11 %(guild, from their Huzzah on GUILD%)"), table.concat(out, "\n"))
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Ann!", list(said))
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(#said == 1 and #emoteLines == 1, "cheered twice: " .. list(said))
''',
"a level-up seen first and then heard by hidden message is cheered once": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  hear("GUILD", "Ann-Whitemane", "1;ding;" .. ANN .. ";11")
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Ann!", list(said))
''',
"a group member's hidden message, heard on party and guild and then seen, is one group cheer": r'''
  login(nil)
  roster = { { name = "Bob-Whitemane", level = 19, online = true, guid = BOB } }
  fire("GUILD_ROSTER_UPDATE")
  see("party1", { name = "Bob", level = 19, group = true, guild = true, guid = BOB })
  joined()
  hear("GUILD", "Bob-Whitemane", "1;ding;" .. BOB .. ";20")
  hear("PARTY", "Bob-Whitemane", "1;ding;" .. BOB .. ";20")
  ding("party1", 20)
  roster[1].level = 20
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  ok(list(said) == "PARTY: Gz Bob, 20!", list(said))
''',
"a hidden message from someone who just joined the group is still cheered": r'''
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true, guid = BOB })
  fire("GROUP_ROSTER_UPDATE")
  advance(1)
  hear("PARTY", "Bob-Whitemane", "1;ding;" .. BOB .. ";20")
  ding("party1", 20)
  advance(3)
  ok(list(said) == "PARTY: Gz Bob, 20!", list(said))
''',
"your own hidden message coming back isn't acted on": r'''
  login(nil); allOn()
  roster = { { name = "Zaphiruz-Whitemane", level = 19, online = true, guid = ME } }
  fire("GUILD_ROSTER_UPDATE")
  fire("PLAYER_LEVEL_UP", 20)
  -- Guild and group messages come back to their sender. On Forever the
  -- sender's name can be written with a surname.
  hear("GUILD", "Zaphiruz-Whitemane", hidden[1]:gsub("^GUILD: ", ""))
  hear("GUILD", "Zaphiruz Antikleia", "1;ding;" .. ME .. ";20")
  advance(3)
  ok(list(said) == "GUILD: Ding 20!", "cheered yourself: " .. list(said))
  ok(#emoteLines == 0, list(emoteLines))
''',
"a hidden message from someone not in your group or on the guild list is ignored": r'''
  login(nil); allOn()
  cmd("debug")
  roster = { { name = "Ann-Whitemane", level = 10, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  out = {}
  hear("GUILD", "Mallory-Whitemane", "1;ding;Player-1-0000BEEF;60")
  -- Only guild, party and raid are listened to.
  hear("WHISPER", "Ann-Whitemane", "1;ding;" .. ANN .. ";11")
  advance(3)
  ok(#said == 0 and #emoteLines == 0, list(said))
  ok(table.concat(out, "\n"):find("isn't in your group or on the guild list"), table.concat(out, "\n"))
''',
"hidden messages that make no sense are ignored without errors": r'''
  login(nil); allOn()
  roster = { { name = "Ann-Whitemane", level = 10, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  for _, text in ipairs({ "", "hello", "2;ding;" .. ANN .. ";11", "1;dong;" .. ANN .. ";11", "1;ding;" .. ANN,
                          "1;ding;" .. ANN .. ";eleven", "1;ding;" .. ANN .. ";0", "1;ding;" .. ANN .. ";99999",
                          "1;ding;Ann;11", "1;ding;" .. ANN .. ";11;extra" }) do
    hear("GUILD", "Ann-Whitemane", text)
  end
  fire("CHAT_MSG_ADDON", "Huzzah", SECRET, "GUILD", "Ann-Whitemane")
  fire("CHAT_MSG_ADDON", "Huzzah", "1;ding;" .. ANN .. ";11", SECRET, SECRET)
  fire("CHAT_MSG_ADDON", SECRET, "1;ding;" .. ANN .. ";11", "GUILD", "Ann-Whitemane")
  fire("CHAT_MSG_ADDON", "Other", "1;ding;" .. ANN .. ";11", "GUILD", "Ann-Whitemane")
  advance(3)
  ok(#said == 0 and #emoteLines == 0, list(said))
''',
"a guild list without character IDs: the sender is found by name": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  hear("GUILD", "Ann-Whitemane", "1;ding;" .. ANN .. ";11")
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Ann!", list(said))
''',
"on Forever the sender is found by character ID, however their name is written": r'''
  tocVersion = 16001
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 10, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  hear("GUILD", "Ann Antikleia", "1;ding;" .. ANN .. ";11")
  advance(3)
  ok(list(said) == "GUILD: Grats on 11, Ann!", list(said))
''',
"a guildmate's hidden message for the level you just reached is still cheered": r'''
  login(nil)
  roster = { { name = "Ann-Whitemane", level = 19, online = true, guid = ANN } }
  fire("GUILD_ROSTER_UPDATE")
  units.player.level = 20
  fire("PLAYER_LEVEL_UP", 20)
  hear("GUILD", "Ann-Whitemane", "1;ding;" .. ANN .. ";20")
  advance(3)
  ok(list(said) == "GUILD: Grats on 20, Ann!", list(said))
''',
"/huzzah debug says whether hidden messages are set up": r'''
  login(nil)
  ok(prefixes.Huzzah, "prefix not registered")
  local o = cmd("debug")
  ok(o:find("Hidden level%-up messages: ready"), o)
''',
"if the group is gone by then, no party message": r'''
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20)
  units.party1 = nil
  advance(3)
  ok(#said == 0, list(said))
''',

# ---- Forever ----
"Classic chat functions are used when C_ChatInfo lacks them": r'''
  C_ChatInfo = { InChatMessagingLockdown = function() return false end }
  function SendChatMessage(msg, chatType) table.insert(said, chatType .. ": " .. msg) end
  function DoEmote(token, target) table.insert(emotes, token .. (target and (" " .. target) or "")) end
  login(nil)
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  ok(list(said) == "EMOTE: cheers for Bob! | PARTY: Gz Bob, 20!", list(said))
''',
"on Forever, a plain emote instead of the emote line, which the game blocks": r'''
  tocVersion = 16001
  login(nil)
  cmd("debug")
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  units.target = units.party1
  out = {}
  ding("party1", 20); advance(3)
  ok(#blocked == 0, "tried a blocked emote line: " .. list(blocked))
  ok(list(emotes) == "CHEER" and #emoteLines == 0, list(emotes))
  ok(list(said) == "PARTY: Gz Bob, 20!", "the message still names them: " .. list(said))
  ok(table.concat(out, "\n"):find("plain emote"), "debug says which emote: " .. table.concat(out, "\n"))
  local o = cmd("test")
  ok(o:find("/cheer") and not o:find("cheers for"), o)
''',
"on Forever, no emote unless the one who dinged is your target": r'''
  tocVersion = 16001
  login(nil)
  cmd("debug")
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  units.target = { name = "Innkeeper Farley", level = 30, isPlayer = false }
  out = {}
  ding("party1", 20); advance(3)
  ok(#emotes == 0, "cheered at the innkeeper: " .. list(emotes))
  ok(list(said) == "PARTY: Gz Bob, 20!", "the message still goes: " .. list(said))
  ok(table.concat(out, "\n"):find("not your target"), "debug says why: " .. table.concat(out, "\n"))
  see("target", { name = "Ann", level = 40 })
  ding("party1", 21); advance(3)
  ok(#emotes == 0, "cheered at Ann: " .. list(emotes))
  units.target = nil
  ding("party1", 22); advance(3)
  ok(#emotes == 0, "emoted with no target: " .. list(emotes))
  ok(#blocked == 0, list(blocked))
''',
"hidden (secret) names and levels are skipped without errors": r'''
  login(nil); allOn()
  see("nameplate1", { name = "Dee", level = 30 })
  fire("NAME_PLATE_UNIT_ADDED", "nameplate1")
  units.nameplate1.level = SECRET
  fire("UNIT_LEVEL", "nameplate1")
  units.nameplate1.level, units.nameplate1.name = 31, SECRET
  fire("UNIT_LEVEL", "nameplate1")
  advance(3)
  ok(#said == 0 and #emotes == 0 and #emoteLines == 0, "reacted to a hidden ding")
''',

# ---- lines from a Hawker list ----
"with a Hawker list picked, a random line from it is sent with the name and level filled in": r'''
  hawker({ { name = "grats", lines = { "Woo {name}, {level}!", "Big {level}, {name}" } } })
  login(nil)
  cmd("debug")
  HuzzahDB.group.list = "grats"
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  out = {}
  ding("party1", 20); advance(3)
  ding("party1", 21); advance(3)
  ok(list(said) == "PARTY: Woo Bob, 20! | PARTY: Big 21, Bob", list(said))
  ok(list(emoteLines) == "cheers for Bob! | cheers for Bob!", "the emote is as before: " .. list(emoteLines))
  ok(table.concat(out, "\n"):find("line from Hawker's grats list"), table.concat(out, "\n"))
''',
"with no list picked the typed message is sent and Hawker isn't asked": r'''
  hawker({ { name = "grats", lines = { "Woo {name}!" } } })
  login(nil)
  ok(HuzzahDB.group.list == "" and HuzzahDB.self.list == "", "no list to start with")
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  ok(list(said) == "PARTY: Gz Bob, 20!", list(said))
  ok(picks == 0, "asked Hawker " .. picks .. " times")
''',
"settings saved before lists existed get no list": r'''
  login({ group = { on = true, emote = "", message = "yay" }, guild = { list = 7 } })
  ok(HuzzahDB.group.list == "" and HuzzahDB.group.message == "yay", tostring(HuzzahDB.group.list))
  ok(HuzzahDB.guild.list == "", "a list that isn't a name is dropped: " .. tostring(HuzzahDB.guild.list))
''',
"without Hawker a picked list falls back to the typed message": r'''
  login(nil)
  cmd("debug")
  HuzzahDB.group.list = "grats"
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  out = {}
  ding("party1", 20); advance(3)
  ok(list(said) == "PARTY: Gz Bob, 20!", list(said))
  local o = table.concat(out, "\n")
  ok(o:find("Hawker's grats list not used %(Hawker isn't loaded%)"), o)
''',
"a list that is gone, empty or broken falls back to the typed message": r'''
  hawker({ { name = "empty", lines = {} }, { name = "blank", lines = { "   " } } })
  login(nil)
  cmd("debug")
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  out = {}
  for i, name in ipairs({ "renamed", "empty", "blank" }) do
    HuzzahDB.group.list = name
    ding("party1", 19 + i); advance(3)
  end
  HawkerPick = function() error("broken") end
  ding("party1", 23); advance(3)
  ok(list(said) == "PARTY: Gz Bob, 20! | PARTY: Gz Bob, 21! | PARTY: Gz Bob, 22! | PARTY: Gz Bob, 23!", list(said))
  local o = table.concat(out, "\n")
  ok(o:find("no preset called renamed") and o:find("no lines in empty") and o:find("Hawker gave an error"), o)
''',
"a Hawker line too long for chat once the name is in falls back to the typed message": r'''
  hawker({ { name = "long", lines = { string.rep("x", 250) .. " {name}" } } })
  login(nil)
  cmd("debug")
  HuzzahDB.group.list = "long"
  see("party1", { name = "Bobbington", level = 19, group = true })
  joined()
  out = {}
  ding("party1", 20); advance(3)
  ok(list(said) == "PARTY: Gz Bobbington, 20!", list(said))
  ok(table.concat(out, "\n"):find("too long for chat"), table.concat(out, "\n"))
''',
"each kind of level-up can have its own list": r'''
  hawker({ { name = "mine", lines = { "Level {level}, at last" } }, { name = "theirs", lines = { "Nice, {name}" } } })
  login(nil); allOn()
  HuzzahDB.self.list, HuzzahDB.stranger.list = "mine", "theirs"
  fire("PLAYER_LEVEL_UP", 20)
  see("nameplate3", { name = "Dee", level = 30 })
  fire("NAME_PLATE_UNIT_ADDED", "nameplate3")
  ding("nameplate3", 31)
  roster = { { name = "Ann-Whitemane", level = 10, online = true } }
  fire("GUILD_ROSTER_UPDATE")
  roster[1].level = 11
  fire("GUILD_ROSTER_UPDATE")
  advance(3)
  table.sort(said)
  ok(list(said) == "GUILD: Grats on 11, Ann! | GUILD: Level 20, at last | WHISPER:Dee: Nice, Dee", list(said))
''',
"a line that waits for the chat lock is the same line when it goes out": r'''
  hawker({ { name = "grats", lines = { "one {name}", "two {name}" } } })
  login(nil)
  HuzzahDB.group.list = "grats"
  lockdown = true
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3 + 5)
  lockdown = false
  advance(5)
  ok(list(said) == "PARTY: one Bob" and picks == 1, list(said) .. " after " .. picks .. " picks")
''',
"the Say menu offers your own message and Hawker's lists": r"""
  hawker({ { name = "grats", lines = { "a" } }, { name = "Portals", lines = { "b" } } })
  login(nil)
  panel():Show()
  local b = row("group").list
  ok(b:GetText() == "My own message" and b:IsEnabled(), b:GetText())
  ok(#menu() == 0, "the menu is open before a click: " .. list(menu()))
  b:Click()
  ok(list(menu()) == "My own message | Hawker lists | grats | Portals", list(menu()))
  -- The grey heading can't be picked.
  choose("Hawker lists")
  ok(HuzzahDB.group.list == "" and #menu() == 4, "the heading was taken as a choice")
  choose("grats")
  ok(HuzzahDB.group.list == "grats" and b:GetText() == "grats", b:GetText())
  ok(#menu() == 0, "the menu stays open after a pick")
  ok(HuzzahDB.guild.list == "" and row("guild").list:GetText() == "My own message", "other rows keep their own")
  -- The list in use is marked in the menu.
  b:Click()
  ok(choose("grats"):GetText():find("|cffffd100", 1, true), "the list in use isn't marked")
  b:Click(); choose("Portals")
  ok(HuzzahDB.group.list == "Portals" and b:GetText() == "Portals", b:GetText())
  b:Click(); choose("My own message")
  ok(HuzzahDB.group.list == "" and b:GetText() == "My own message", b:GetText())
  -- Hawker's name for the list is shown, however it was saved.
  HuzzahDB.guild.list = "PORTALS"
  panel():Show()
  ok(row("guild").list:GetText() == "Portals", row("guild").list:GetText())
""",
"the message box is greyed out while a Hawker list is picked": r"""
  hawker({ { name = "grats", lines = { "a" } } })
  login(nil)
  panel():Show()
  local box = row("group").message
  ok(box:IsEnabled() == true, "greyed out with no list picked")
  row("group").list:Click(); choose("grats")
  ok(box:IsEnabled() == false, "the box can still be typed in")
  ok(box:GetText() == "Gz {name}, {level}!", "the typed message is the backup, and stays on show: " .. box:GetText())
  box:Type("changed")
  ok(HuzzahDB.group.message == "Gz {name}, {level}!", HuzzahDB.group.message)
  ok(row("guild").message:IsEnabled() == true, "another row's box went grey too")
  -- Still grey when the settings are opened again.
  panel():Show()
  ok(box:IsEnabled() == false, "typed in again after reopening")
  row("group").list:Click(); choose("My own message")
  ok(box:IsEnabled() == true, "still greyed out")
  box:Type("Nice one {name}!")
  ok(HuzzahDB.group.message == "Nice one {name}!" and HuzzahDB.group.list == "", HuzzahDB.group.message)
""",
"without Hawker the Say menu says so and keeps what was picked": r"""
  login({ group = { list = "grats" } })
  panel():Show()
  local b = row("group").list
  ok(plain(b:GetText()) == "grats (missing)", b:GetText())
  ok(row("group").message:IsEnabled() == true, "the typed message is what goes out, so its box is live")
  ok(row("guild").list:GetText() == "My own message", row("guild").list:GetText())
  b:Click()
  ok(list(menu()) == "My own message | Hawker isn't installed", list(menu()))
  choose("Hawker isn't installed")
  b:Click()
  ok(#menu() == 0 and HuzzahDB.group.list == "grats", "the pick was lost: " .. HuzzahDB.group.list)
  b:Click(); choose("My own message")
  ok(HuzzahDB.group.list == "" and b:GetText() == "My own message", b:GetText())
""",
"a picked list that Hawker no longer has is shown as missing": r"""
  hawker({ { name = "grats", lines = { "a" } } })
  login({ group = { list = "old" } })
  panel():Show()
  local b = row("group").list
  ok(plain(b:GetText()) == "old (missing)" and b:GetText() ~= plain(b:GetText()), b:GetText())
  ok(row("group").message:IsEnabled() == true, "the typed message is what goes out, so its box is live")
  b:Click()
  ok(list(menu()) == "My own message | Hawker lists | grats", list(menu()))
  choose("grats")
  ok(HuzzahDB.group.list == "grats" and b:GetText() == "grats", b:GetText())
  ok(row("group").message:IsEnabled() == false, "the box is live with a list picked")
""",
"lists made in Hawker later show up in the menu": r"""
  local lists = { { name = "grats", lines = { "a" } } }
  hawker(lists)
  login(nil)
  panel():Show()
  row("group").list:Click(); row("group").list:Click()
  table.insert(lists, { name = "more", lines = { "b" } })
  row("group").list:Click(); choose("more")
  ok(HuzzahDB.group.list == "more", HuzzahDB.group.list)
""",
"more Hawker lists than fit are reached with the mouse wheel": r"""
  local lists = {}
  for i = 1, 40 do lists[i] = { name = "list" .. i, lines = { "a" } } end
  hawker(lists)
  login(nil)
  panel():Show()
  row("group").list:Click()
  local first = menu()
  ok(#first < 42 and first[1] == "My own message", #first .. " lines: " .. list(first))
  for i = 1, 60 do wheel(-1) end
  local last = menu()
  ok(#last == #first and last[#last] == "list40", list(last))
  choose("list40")
  ok(HuzzahDB.group.list == "list40", HuzzahDB.group.list)
  -- Opened again it starts at the top, and the wheel stops there.
  row("group").list:Click()
  wheel(1)
  ok(menu()[1] == "My own message", list(menu()))
""",
"/huzzah test shows the Hawker list and a line from it": r'''
  hawker({ { name = "grats", lines = { "Woo {name}, {level}!" } } })
  login(nil)
  HuzzahDB.group.list, HuzzahDB.guild.list = "grats", "gone"
  local o = cmd("test")
  ok(o:find("Woo Bob, 20! %(a line from Hawker's grats list%)"), o)
  ok(o:find("Grats on 20, Bob! %(Hawker's gone list can't be used: no preset called gone%)"), o)
  ok(#said == 0, "test sent something")
''',
"/huzzah debug says whether Hawker is there": r'''
  login(nil)
  local o = cmd("debug")
  ok(o:find("Hawker: not loaded"), o)
  hawker({ { name = "grats", lines = { "a" } }, { name = "b", lines = {} } })
  cmd("debug"); o = cmd("debug")
  ok(o:find("Hawker: loaded, 2 lists"), o)
''',
"the real Hawker's lists work with Huzzah": r'''
  loadHawker({ presets = { { id = 1, name = "default", lines = {} },
                           { id = 2, name = "grats", lines = { "Woo {name}, {level}!" } } }, nextId = 3 })
  login(nil)
  panel():Show()
  local b = row("group").list
  b:Click()
  ok(list(menu()) == "My own message | Hawker lists | default | grats", list(menu()))
  choose("grats")
  ok(HuzzahDB.group.list == "grats" and b:GetText() == "grats", HuzzahDB.group.list)
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20); advance(3)
  ok(list(said) == "PARTY: Woo Bob, 20!", "Hawker's line, sent once, by Huzzah: " .. list(said))
  -- An empty list of the real Hawker: the typed message.
  HuzzahDB.group.list = "default"
  ding("party1", 21); advance(3)
  ok(said[2] == "PARTY: Gz Bob, 21!", tostring(said[2]))
''',

# ---- settings panel ----
"the panel is in Options under AddOns, and /huzzah opens it": r'''
  login(nil)
  ok(#categories == 1 and categories[1].name == "Huzzah", "registered")
  cmd("")
  ok(opened == 77, "opened to Huzzah")
''',
"the panel changes the settings": r'''
  login(nil)
  panel():Show()
  ok(row("group").check:GetChecked() == true and row("stranger").check:GetChecked() == false, "checks match")
  ok(row("group").message:GetText() == "Gz {name}, {level}!", row("group").message:GetText())
  row("stranger").check:Click()
  ok(HuzzahDB.stranger.on == true, "turned on")
  row("group").message:Type("Nice one {name}!")
  ok(HuzzahDB.group.message == "Nice one {name}!", HuzzahDB.group.message)
  ok(row("group").message.maxLetters and row("group").message.maxLetters <= 200, "length capped")
''',
"the emote menu lists every emote, and none": r"""
  login(nil)
  panel():Show()
  local b = row("group").emote
  ok(b:GetText() == "Cheer", b:GetText())
  b:Click()
  local m = menu()
  ok(#m == 13 and m[1] == "None" and m[2] == "Applaud" and m[13] == "Wave", list(m))
  ok(choose("Cheer"):GetText():find("|cffffd100", 1, true), "the emote in use isn't marked")
  b:Click(); choose("Flex")
  ok(HuzzahDB.group.emote == "FLEX" and b:GetText() == "Flex", b:GetText())
  ok(#menu() == 0, "the menu stays open after a pick")
  ok(HuzzahDB.guild.emote == "CONGRATULATE" and row("guild").emote:GetText() == "Congratulate", "other rows keep their own")
  b:Click(); choose("None")
  ok(HuzzahDB.group.emote == "" and b:GetText() == "None", b:GetText())
  HuzzahDB.group.emote = "WAVE"
  panel():Show()
  ok(b:GetText() == "Wave", b:GetText())
""",
"a menu closes on a second click, a click elsewhere, and with the settings": r"""
  login(nil)
  panel():Show()
  local b = row("group").emote
  ok(panel().menu:IsShown() == false and panel().catcher:IsShown() == false, "open to start with")
  b:Click()
  ok(panel().menu:IsShown() == true and panel().catcher:IsShown() == true, "didn't open")
  b:Click()
  ok(panel().menu:IsShown() == false and panel().catcher:IsShown() == false, "a second click left it open")
  b:Click(); panel().catcher:Click()
  ok(panel().menu:IsShown() == false and panel().catcher:IsShown() == false, "a click elsewhere left it open")
  b:Click(); panel():Hide()
  ok(panel().menu:IsShown() == false and panel().catcher:IsShown() == false, "closing the settings left it open")
  ok(HuzzahDB.group.emote == "CHEER", "something was picked: " .. HuzzahDB.group.emote)
  -- One menu for every dropdown: another one's click shows that one's choices.
  panel():Show()
  b:Click(); row("guild").list:Click()
  ok(list(menu()) == "My own message | Hawker isn't installed", list(menu()))
  choose("My own message")
  ok(HuzzahDB.group.emote == "CHEER" and HuzzahDB.guild.emote == "CONGRATULATE", "a pick went to the wrong dropdown")
""",

# ---- the settings and combat ----
"asked for in a fight, the settings open when it ends": r'''
  login(nil)
  fighting = true
  local o = cmd("")
  ok(opened == nil, "opened in combat")
  ok(o:find("fight") and o:find("when it ends"), "doesn't say it's waiting: " .. o)
  fighting = false
  fire("PLAYER_REGEN_ENABLED")
  ok(opened == 77, "didn't open after the fight: " .. tostring(opened))
  opened = nil
  fire("PLAYER_REGEN_ENABLED")
  ok(opened == nil, "opened again after the next fight")
''',
"with no fight on, the settings don't wait": r'''
  login(nil)
  cmd("")
  ok(opened == 77, "opened " .. tostring(opened))
  opened = nil
  fire("PLAYER_REGEN_ENABLED")
  ok(opened == nil, "opened again when a later fight ended")
''',
# ---- commands ----
"/huzzah test previews every reaction without sending": r'''
  login(nil)
  local o = cmd("test")
  ok(o:find("Group") and o:find("/cheer") and o:find("Gz Bob, 20!"), o)
  ok(o:find("Strangers: off"), o)
  ok(#said == 0 and #emotes == 0, "test sent something")
''',
"/huzzah help, debug and unknown words": r'''
  login(nil)
  local o = cmd("help")
  ok(o:find("/huzzah test") and o:find("/huzzah debug"), o)
  o = cmd("banana")
  ok(o:find("banana") and o:find("/huzzah help"), o)
  cmd("debug")
  out = {}
  see("party1", { name = "Bob", level = 19, group = true })
  joined()
  ding("party1", 20)
  ok(table.concat(out, "\n"):find("Bob"), "debug prints dings: " .. table.concat(out, "\n"))
''',
"the settings page has a Debug messages switch that does what /huzzah debug does": r'''
  login(nil)
  local level = 30
  local function dinged()
    see("target", { name = "Cid", level = level })
    fire("PLAYER_TARGET_CHANGED")
    out = {}
    level = level + 1
    ding("target", level)
    return table.concat(out, "\n")
  end
  panel():Show()
  ok(panel().debug.checked == false and HuzzahDB.debug == false, "off to start")
  ok(not dinged():find("Cid"), "nothing is printed with debug off")
  out = {}
  panel().debug:Click()
  local o = table.concat(out, "\n")
  ok(o:find("debug on") and o:find("You are") and o:find("Hidden level%-up messages"), o)
  ok(HuzzahDB.debug == true, "saved")
  ok(dinged():find("Cid"), "debug lines are printed")
  ok(cmd("debug"):find("debug off"), "the command switches it off")
  ok(panel().debug.checked == false and HuzzahDB.debug == false, "and unticks the box")
  ok(cmd("debug"):find("debug on") and panel().debug.checked == true, "and ticks it again")
  out = {}
  panel().debug:Click()
  ok(table.concat(out, "\n"):find("debug off") and HuzzahDB.debug == false, "the box switches it off")
  ok(not dinged():find("Cid"), "nothing more is printed")
''',
"debug stays on after a reload, and login says so in one line": r'''
  out = {}
  login(nil)
  ok(not table.concat(out, "\n"):find("debug"), "nothing about debug at login when it's off")
  cmd("debug")
  local saved = HuzzahDB
  out = {}
  login(saved)
  local o = table.concat(out, "\n")
  ok(o:find("debug is on", 1, true) and o:find("/huzzah debug", 1, true), o)
  ok(not o:find("You are"), "no report at login: " .. o)
  panel():Show()
  ok(panel().debug.checked == true, "the box is ticked")
  see("target", { name = "Cid", level = 30 })
  fire("PLAYER_TARGET_CHANGED")
  out = {}
  ding("target", 31)
  ok(table.concat(out, "\n"):find("Cid"), "debug lines are printed")
  ok(cmd("debug"):find("debug off"), "off")
  saved = HuzzahDB
  out = {}
  login(saved)
  ok(not table.concat(out, "\n"):find("debug") and HuzzahDB.debug == false, "and it stays off")
''',
"a saved debug value that isn't on or off counts as off": r'''
  out = {}
  login({ debug = "yes" })
  ok(HuzzahDB.debug == false and not table.concat(out, "\n"):find("debug"), "off")
  panel():Show()
  ok(panel().debug.checked == false, "unticked")
''',
"/huzzah says so if loading failed": r'''
  login(nil)
  events = {}
  assert(loadstring(ADDON_SRC, "Huzzah.lua"))("Huzzah")
  ok(cmd("test"):find("didn't finish loading"), cmd("test"))
''',
}

failed = 0
for name, body in SCENARIOS.items():
    L = lua51.LuaRuntime()
    L.globals().ADDON_SRC = ADDON
    L.globals().HAWKER_SRC = HAWKER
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

"""Runs Hopscotch.lua against a small fake WoW API. Usage: python run_tests.py path/to/Hopscotch.lua"""
import pathlib
import sys
from lupa import lua51

ADDON = open(sys.argv[1], encoding="utf-8").read()
GUARD = (pathlib.Path(__file__).parent.parent / "guard_globals.lua").read_text(encoding="utf-8")

MOCK = r'''
out, events = {}, {}
function print(...) local t = {} for i = 1, select("#", ...) do t[#t+1] = tostring(select(i, ...)) end out[#out+1] = table.concat(t, " ") end
format, tinsert, tremove, wipe = string.format, table.insert, table.remove, function(t) for k in pairs(t) do t[k] = nil end return t end
function strtrim(s) return (s:gsub("^%s+", ""):gsub("%s+$", "")) end
SlashCmdList = {}
UISpecialFrames = {}
StaticPopupDialogs = {}
RAID_CLASS_COLORS = { PRIEST = { r = 1, g = 1, b = 1 }, MAGE = { r = 0.4, g = 0.8, b = 0.9 } }

-- The player, as the movement code sees them.
player = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", guid = "Player-1-000000A1",
           surname = nil, noid = false,
           falling = false, swimming = false, dead = false, taxi = false,
           zone = "Elwynn Forest", instance = "none" }
-- World of Warcraft: Forever. A character has a first name and a surname, the
-- realm name is blank, and some values can be secret.
SECRET = {}
function forever(first, surname, class, guid)
  player.name, player.surname, player.realm = first, surname, ""
  player.class, player.guid = class or player.class, guid or player.guid
  issecretvalue = function(v) return rawequal(v, SECRET) end
end
function GetRealZoneText() return player.zone end
function IsInInstance() return player.instance ~= "none", player.instance end
-- Walk (or port) into another zone.
function goTo(zone, instance)
  player.zone, player.instance = zone, instance or "none"
  fire("ZONE_CHANGED_NEW_AREA")
end
-- On Classic Era the second value is the realm, nil for yourself. On Forever
-- it's the surname (Blizzard's Camelot NameUtil reads it that way).
function UnitName(u) if u == "player" then return player.name, player.surname end end
function GetRealmName() return player.realm end
function UnitClass(u) if u == "player" then return player.class:sub(1, 1) .. player.class:sub(2):lower(), player.class end end
function IsFalling() return player.falling end
function IsSwimming() return player.swimming end
function UnitIsDeadOrGhost(u) return player.dead end
function UnitOnTaxi(u) return player.taxi end
now = 100
function GetTime() return now end
function time() return 1700000000 + math.floor(now) end

-- Timers run when the test moves the clock on with advance().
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

-- Guild, group and addon messages.
guild = true
group = {}          -- names of other group members
raid = false
sent = {}           -- addon messages this client sent
prefixes = {}
C_ChatInfo = {
  RegisterAddonMessagePrefix = function(p) prefixes[p] = true; return true end,
  SendAddonMessage = function(prefix, text, channel, target)
    assert(prefixes[prefix], "prefix not registered: " .. tostring(prefix))
    assert(#text <= 255, "message too long")
    table.insert(sent, { prefix = prefix, text = text, channel = channel, target = target })
  end,
}
function IsInGuild() return guild end
function IsInGroup() return #group > 0 end
function IsInRaid() return raid and #group > 0 end
function GetNumGroupMembers() return #group > 0 and #group + 1 or 0 end
-- A member is a name, or { name = , guid = } for one whose character ID matters.
local function inGroup(name)
  for _, n in ipairs(group) do
    if (type(n) == "table" and n.name or n) == name then return true end
  end
  return false
end
function UnitGUID(u)
  if u == "player" then
    if player.noid then return SECRET end
    return player.guid
  end
  local kind, i = u:match("^(%a+)(%d+)$")
  if not kind or (kind == "raid") ~= (raid and true or false) then return nil end
  local member = group[tonumber(i)]
  if type(member) == "table" then return member.guid end
end
function UnitInParty(name) return not raid and inGroup(name) end
function UnitInRaid(name) if raid and inGroup(name) then return 1 end end
function Ambiguate(name, how) return (name:gsub("%-.*$", "")) end
-- Another player's Hopscotch sends us a message.
function hear(sender, text, channel)
  fire("CHAT_MSG_ADDON", "Hopscotch", text, channel, sender, sender)
end
function sentTo(channel, target)
  local t = {}
  for _, m in ipairs(sent) do
    if m.channel == channel and (target == nil or m.target == target) then t[#t+1] = m.text end
  end
  return t
end

-- The jump key binding calls these two.
function JumpOrAscendStart() end
function AscendStop() end
function hooksecurefunc(name, fn)
  local orig = _G[name]
  if type(orig) ~= "function" then error("hooksecurefunc(): " .. tostring(name) .. " is not a function") end
  _G[name] = function(...) orig(...) fn(...) end
end

-- UI widgets: the methods tests look at are real, anything else is a no-op.
local noop = function() end
local widgetMT = { __index = function() return noop end }
function widget(kind, name, parent)
  local w = setmetatable({ kind = kind, name = name, parent = parent, scripts = {}, hooks = {}, shown = true,
                           enabled = true, text = "", points = {}, moving = false, checked = false,
                           value = 0, low = 0, high = 0 }, widgetMT)
  function w:HookScript(s, fn) self.hooks[s] = self.hooks[s] or {}; table.insert(self.hooks[s], fn) end
  -- The player types into an edit box.
  function w:Type(t)
    self.text = t
    if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self, true) end
    for _, fn in ipairs(self.hooks.OnTextChanged or {}) do fn(self, true) end
  end
  -- A slider: setting a new value tells its script, as the game does.
  function w:SetMinMaxValues(low, high) self.low, self.high = low, high end
  function w:GetValue() return self.value end
  function w:SetValue(v)
    v = math.max(self.low, math.min(self.high, v))
    if v == self.value then return end
    self.value = v
    if self.scripts.OnValueChanged then self.scripts.OnValueChanged(self, v) end
  end
  -- Turn the mouse wheel over a frame: 1 is up, -1 is down.
  function w:Wheel(delta) self.scripts.OnMouseWheel(self, delta) end
  function w:SetScript(s, fn) self.scripts[s] = fn end
  function w:GetScript(s) return self.scripts[s] end
  function w:SetText(t) self.text = t == nil and "" or tostring(t) end
  function w:GetText() return self.text end
  function w:GetStringWidth() return #self.text * 6 end
  function w:Show() self.shown = true; if self.scripts.OnShow then self.scripts.OnShow(self) end end
  function w:Hide() self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end
  function w:SetShown(v) if v then self:Show() else self:Hide() end end
  function w:IsShown() return self.shown end
  function w:SetEnabled(v) self.enabled = not not v end
  function w:IsEnabled() return self.enabled end
  function w:GetParent() return self.parent end
  function w:CreateFontString(n) return widget("FontString", n, self) end
  function w:CreateTexture(n) return widget("Texture", n, self) end
  function w:SetTextColor(r, g, b) self.color = { r, g, b } end
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:RegisterEvent(e) events[e] = self end
  function w:ClearAllPoints() self.points = {} end
  function w:SetPoint(p, rel, rp, x, y) table.insert(self.points, { p, rel, rp, x, y }) end
  function w:GetPoint(i) local p = self.points[i or 1]; if p then return p[1], p[2], p[3], p[4], p[5] end end
  function w:StartMoving() self.moving = true end
  function w:StopMovingOrSizing() self.moving = false end
  function w:Click()
    if not self.enabled then return end
    if self.kind == "CheckButton" then self.checked = not self.checked end
    if self.scripts.OnClick then self.scripts.OnClick(self, "LeftButton") end
  end
  -- Drag with the mouse to a new spot, as the player would.
  function w:Drag(point, x, y)
    if self.scripts.OnDragStart then self.scripts.OnDragStart(self, "LeftButton") end
    if self.moving then self:ClearAllPoints(); self:SetPoint(point, UIParent, point, x, y) end
    if self.scripts.OnDragStop then self.scripts.OnDragStop(self) end
  end
  return w
end
UIParent = widget("Frame", "UIParent")
GameTooltip = widget("GameTooltip", "GameTooltip")
GameTooltip.lines = {}
function GameTooltip:SetText(t) self.lines = { t } end
function GameTooltip:AddLine(t) table.insert(self.lines, t) end
function tooltip() return table.concat(GameTooltip.lines, "\n") end
sounds = {}
SOUNDKIT = { IG_QUEST_LIST_COMPLETE = 878 }
function PlaySound(id) table.insert(sounds, id) end

-- Hop chains at frame level. Each starts in the air with the jump key up.
-- First hop from standing, ending in the air with the key released.
function takeOff(frame)
  frame = frame or 0.016
  JumpOrAscendStart(); tick(frame)
  player.falling = true; tick(frame)
  AscendStop(); tick(0.3)
end
-- Land, stay on the ground for `gap` seconds, then press jump fresh and take off.
function chainHop(gap, frame)
  frame = frame or 0.016
  player.falling = false; tick(frame)          -- the landing frame
  -- take-off is seen (k + 1) frames after landing, so wait k frames on the ground
  for i = 1, math.max(0, math.floor(gap / frame + 0.5) - 1) do tick(frame) end
  JumpOrAscendStart(); player.falling = true; tick(frame)
  AscendStop(); tick(0.3)
end
function perfect(n, frame) for i = 1, n do chainHop(frame or 0.016, frame) end end
-- Jump held down from the air through landing: the game re-jumps by itself.
function heldHop()
  JumpOrAscendStart(); tick(0.016)
  player.falling = false; tick(0.016)
  player.falling = true; tick(0.016)
  AscendStop(); tick(0.3)
end
-- Flat-ground jumps at 144 FPS that last AIR seconds, as timed in game.
FRAME, AIR = 1 / 144, 0.826
function frames(n) for i = 1, n do tick(FRAME) end end
function tickUntil(t) while now < t - FRAME / 2 do tick(FRAME) end end
-- Leave the ground with a fresh press; returns the take-off time.
function flatTakeOff()
  JumpOrAscendStart(); tick(FRAME)
  player.falling = true; tick(FRAME)
  AscendStop()
  return now
end
-- Keep falling, then land on the frame at `at`.
function landAt(at) tickUntil(at - FRAME); player.falling = false; tick(FRAME) end
-- A whole flat hop from the ground, then a moment standing.
function flatHop() local t = flatTakeOff(); landAt(t + AIR); frames(30) end
-- Tap jump on the frame the player lands at `at`: the game lands and jumps
-- again inside that frame, so IsFalling() never reads false. Returns the press time.
function rejumpAt(at) tickUntil(at); JumpOrAscendStart(); local p = now; tick(FRAME); AscendStop(); return p end
function popupText() return HopscotchPopup and HopscotchPopup:IsShown() and HopscotchPopup.text:GetText() or nil end
function CreateFrame(kind, name, parent, template)
  local w = widget(kind, name, parent)
  if template and template:find("BasicFrameTemplate") then
    w.TitleText = widget("FontString", nil, w)
    w.CloseButton = widget("Button", nil, w)
  end
  -- The game's search box has its own script for typing: it hides the grey
  -- hint and shows the clear button. An addon must hook it, not replace it.
  if template == "SearchBoxTemplate" then
    w.Instructions = widget("FontString", nil, w)
    w.scripts.OnTextChanged = function(self) self.templateSaw = self.text end
  end
  if name then _G[name] = w end
  return w
end
function StaticPopup_Show(which, a1, a2, data)
  local info = StaticPopupDialogs[which]
  assert(info, "no popup " .. which)
  popup = { which = which, data = data, text = format(info.text, a1 or "", a2 or "") }
  return popup
end
-- Press a popup button: 1 = accept, 2 = cancel.
function press(d, index)
  local info = StaticPopupDialogs[d.which]
  if index == 1 and info.OnAccept then info.OnAccept(d, d.data, d.data2) end
  popup = nil
end

-- Game loop helpers.
function tick(dt)
  dt = dt or 0.05
  now = now + dt
  local f = events.PLAYER_LOGIN
  if f and f.scripts.OnUpdate then f.scripts.OnUpdate(f, dt) end
end
-- A normal hop: press jump, leave the ground, land, let go.
function hop()
  JumpOrAscendStart(); tick()
  player.falling = true; tick(); tick()
  player.falling = false; tick()
  AscendStop(); tick()
end

function fire(e, ...) local f = events[e]; if f then f.scripts.OnEvent(f, e, ...) end end
function login(saved)
  HopscotchDB = saved
  events = {}
  timers = {}  -- a reload stops the old session's timers
  assert(loadstring(ADDON_SRC, "Hopscotch.lua"))("Hopscotch")
  fire("ADDON_LOADED", "Hopscotch")
  fire("PLAYER_LOGIN")
end
function cmd(s) out = {}; SlashCmdList.HOPSCOTCH(s); return table.concat(out, "\n") end
function ok(c, m) if not c then error("FAIL: " .. m, 2) end end
function mine() return HopscotchDB.chars[player.guid] end
-- The numbers message this character sends: kind is S or SQ.
function numbers(kind, char, total, best)
  return format("1:%s:%d:%d:%d:%s:%s", kind, char, total, best or 0, player.guid, player.class)
end
function count(t) local n = 0 for _ in pairs(t) do n = n + 1 end return n end
function win() return HopscotchWindow end
-- Open the window if need be and go to a tab: chars, players, places, runs or options.
function tab(name) if not (win() and win():IsShown()) then cmd("") end; win().tabs[name]:Click() end
-- The rows a table is showing: chars, players, places or runs.
function rowsOf(name)
  local t = {}
  for _, r in ipairs(win().tables[name].rows) do if r:IsShown() then t[#t+1] = r end end
  return t
end
function shownRows() return rowsOf("chars") end
function playerRows() return rowsOf("players") end
function placeRows() return rowsOf("places") end
function runRows() return rowsOf("runs") end
-- The names a table shows, top to bottom, without colour codes or "(you)".
function namesOf(name)
  local t = {}
  for _, r in ipairs(rowsOf(name)) do
    t[#t+1] = (r.name:GetText():gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub(" %(you%)", ""))
  end
  return table.concat(t, ", ")
end
function heading(name, key) return win().tables[name].headers[key] end
function placesTab() tab("places") end
function where() return HopscotchCounter.where:IsShown() and HopscotchCounter.where:GetText() or nil end
function hops(n) for i = 1, n do hop() end end
function playersTab() tab("players") end
'''

SCENARIOS = {
# ---- counting ----
"first login starts this character at zero": r'''
  login(nil)
  ok(mine() and mine().jumps == 0, "entry made")
  ok(mine().name == "Zaphiruz" and mine().realm == "Whitemane" and mine().class == "PRIEST", "who")
  ok(HopscotchCounter:IsShown(), "counter shown")
  ok(HopscotchCounter.text:GetText():find("0$"), HopscotchCounter.text:GetText())
''',
"a hop off the ground counts once": r'''
  login(nil)
  hop()
  ok(mine().jumps == 1, "got " .. mine().jumps)
  ok(HopscotchCounter.text:GetText():find("1$"), "counter updates: " .. HopscotchCounter.text:GetText())
  hop(); hop()
  ok(mine().jumps == 3, "got " .. mine().jumps)
''',
"debug shows time in the air for landings and presses": r'''
  login(nil)
  cmd("debug")
  out = {}
  takeOff()                                    -- in the air, 300 ms after take-off
  JumpOrAscendStart(); tick(0.5); AscendStop() -- a press in the air, 300 ms in
  player.falling = false; tick(0.016)          -- lands 816 ms after take-off
  local log = table.concat(out, "\n")
  ok(log:find("jump pressed %(in the air, 300 ms after take%-off%)"), log)
  ok(log:find("landed after 816 ms in the air"), log)
  out = {}
  JumpOrAscendStart(); tick(0.016)
  ok(table.concat(out, "\n"):find("jump pressed %(on the ground%)"), table.concat(out, "\n"))
  cmd("debug")
  out = {}
  player.falling = true; tick(0.016); player.falling = false; tick(0.016)
  ok(#out == 0, "quiet with debug off: " .. table.concat(out, "\n"))
''',
"a jump pressed on the landing frame still counts, as a perfect hop": r'''
  login(nil)
  flatHop(); flatHop(); flatHop()   -- learns how long a jump lasts
  ok(mine().jumps == 3, "got " .. mine().jumps)
  local t = flatTakeOff()
  local p = rejumpAt(t + AIR)
  ok(mine().jumps == 4, "counted when the hidden landing is confirmed, not before")
  landAt(p + AIR)
  ok(mine().jumps == 5, "got " .. mine().jumps)
  ok(mine().perfectHops == 1, "perfect: " .. tostring(mine().perfectHops))
''',
"several landing-frame re-jumps in a row all count and make a streak": r'''
  login(nil)
  flatHop(); flatHop(); flatHop()
  local at = flatTakeOff() + AIR
  for i = 1, 3 do at = rejumpAt(at) + AIR end
  landAt(at)
  ok(mine().jumps == 7, "got " .. mine().jumps)
  ok(mine().perfectHops == 3, "perfect: " .. tostring(mine().perfectHops))
  ok(popupText() == "Perfect x3!", tostring(popupText()))
  ok(mine().bestStreak == 3, "best " .. tostring(mine().bestStreak))
''',
"holding jump through a hidden landing counts, without changing the streak": r'''
  login(nil)
  flatHop(); flatHop(); flatHop()
  JumpOrAscendStart(); tick(FRAME)
  player.falling = true; tick(FRAME)
  local t = now
  landAt(t + 2 * AIR)               -- key held the whole time
  AscendStop(); tick(FRAME)
  ok(mine().jumps == 5, "got " .. mine().jumps)
  ok((mine().perfectHops or 0) == 0, "held hops aren't perfect")
''',
"a long fall is not mistaken for a hidden hop": r'''
  login(nil)
  flatHop(); flatHop(); flatHop()
  -- pressed where a flat jump would land, but the ground dropped away
  local t = flatTakeOff()
  rejumpAt(t + AIR)
  landAt(t + AIR + 0.4)
  ok(mine().jumps == 4, "downhill: got " .. mine().jumps)
  frames(30)
  -- a tap early in the air, then a fall exactly two jumps long
  t = flatTakeOff()
  rejumpAt(t + 0.3)
  landAt(t + 2 * AIR)
  ok(mine().jumps == 5, "early tap: got " .. mine().jumps)
  ok((mine().perfectHops or 0) == 0, "no perfect hops")
''',
"nothing is guessed before it knows how long a jump lasts": r'''
  login(nil)
  local t = flatTakeOff()
  local p = rejumpAt(t + AIR)
  landAt(p + AIR)
  ok(mine().jumps == 1, "got " .. mine().jumps)
''',
"at a low frame rate, one frame on the ground is still perfect": r'''
  login(nil)
  local f = 1 / 30
  takeOff(f)
  perfect(3, f)
  ok(mine().perfectHops == 3, "perfect: " .. tostring(mine().perfectHops))
  chainHop(2 * f, f)                -- two frames on the ground is a miss
  ok(mine().perfectHops == 3, "two frames: " .. tostring(mine().perfectHops))
''',
"pressing again in the air does not count": r'''
  login(nil)
  JumpOrAscendStart(); tick(); player.falling = true; tick()
  AscendStop(); tick()
  JumpOrAscendStart(); tick(); AscendStop(); tick()
  JumpOrAscendStart(); tick(); AscendStop(); tick()
  player.falling = false; tick(); tick(); tick(); tick(); tick(); tick(); tick(); tick()
  ok(mine().jumps == 1, "only the first: got " .. mine().jumps)
''',
"holding jump to bunny-hop counts every landing and jump": r'''
  login(nil)
  JumpOrAscendStart(); tick()
  for i = 1, 4 do
    player.falling = true; tick(); tick(); tick()
    player.falling = false; tick()
  end
  AscendStop(); tick()
  ok(mine().jumps == 4, "got " .. mine().jumps)
''',
"walking off a ledge is not a jump": r'''
  login(nil)
  hop()
  for i = 1, 40 do tick() end
  player.falling = true; tick(); tick(); player.falling = false; tick()
  ok(mine().jumps == 1, "got " .. mine().jumps)
''',
"a press that never leaves the ground does not count": r'''
  login(nil)
  JumpOrAscendStart(); for i = 1, 10 do tick() end
  AscendStop(); tick()
  for i = 1, 20 do tick() end
  player.falling = true; tick(); player.falling = false; tick()
  ok(mine().jumps == 0, "rooted press then a fall: got " .. mine().jumps)
''',
"a lost key release can't make ledges count": r'''
  login(nil)
  JumpOrAscendStart(); tick(); player.falling = true; tick(); player.falling = false; tick()
  -- no AscendStop: the release went somewhere else
  for i = 1, 30 do tick() end
  player.falling = true; tick(); player.falling = false; tick()
  ok(mine().jumps == 1, "got " .. mine().jumps)
''',
"swimming up does not count": r'''
  login(nil)
  player.swimming = true
  JumpOrAscendStart(); tick(); player.falling = true; tick(); player.falling = false; AscendStop(); tick()
  ok(mine().jumps == 0, "got " .. mine().jumps)
''',
"dead, ghost and flight paths do not count": r'''
  login(nil)
  player.dead = true; hop(); player.dead = false
  player.taxi = true; hop(); player.taxi = false
  ok(mine().jumps == 0, "got " .. mine().jumps)
  hop(); ok(mine().jumps == 1, "alive again counts")
''',
"jumps carry over between sessions": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 41 } } })
  hop()
  ok(mine().jumps == 42, "got " .. mine().jumps)
''',
"big numbers get commas": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 1234566 } } })
  hop()
  ok(HopscotchCounter.text:GetText():find("1,234,567$"), HopscotchCounter.text:GetText())
''',
"no jump hook in this game version: loads, says so, counts nothing": r'''
  JumpOrAscendStart = nil
  login(nil)
  ok(table.concat(out, "\n"):find("can't see jumps"), table.concat(out, "\n"))
  ok(mine().jumps == 0, "nothing counted")
''',

# ---- counter ----
"counter can be dragged and remembers where": r'''
  login(nil)
  HopscotchCounter:Drag("TOPLEFT", 120, -300)
  local c = HopscotchDB.counter
  ok(c.point == "TOPLEFT" and c.x == 120 and c.y == -300, "saved")
  login(HopscotchDB)
  local p, _, rp, x, y = HopscotchCounter:GetPoint(1)
  ok(p == "TOPLEFT" and rp == "TOPLEFT" and x == 120 and y == -300, "restored")
''',
"locked counter can't be dragged": r'''
  login(nil)
  local p0, _, _, x0, y0 = HopscotchCounter:GetPoint(1)
  cmd("lock")
  HopscotchCounter:Drag("TOPLEFT", 5, -5)
  local p, _, _, x, y = HopscotchCounter:GetPoint(1)
  ok(p == p0 and x == x0 and y == y0, "didn't move")
  cmd("unlock")
  HopscotchCounter:Drag("TOPLEFT", 5, -5)
  ok(HopscotchDB.counter.x == 5, "moves once unlocked")
''',
"clicking the counter opens and closes the window": r'''
  login(nil)
  ok(not (win() and win():IsShown()), "starts closed")
  HopscotchCounter:Click()
  ok(win():IsShown(), "opened")
  HopscotchCounter:Click()
  ok(not win():IsShown(), "closed")
''',
"hide and show the counter, remembered": r'''
  login(nil)
  cmd("hide")
  ok(not HopscotchCounter:IsShown(), "hidden")
  login(HopscotchDB)
  ok(not HopscotchCounter:IsShown(), "still hidden after reload")
  cmd("")
  ok(win():IsShown(), "/hop still opens the window")
  cmd("show")
  ok(HopscotchCounter:IsShown(), "shown")
''',

# ---- window ----
"window lists every character, most jumps first, with the total": r'''
  login({ chars = {
    ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 1904 },
    ["Lowbie-Doomhowl"] = { name = "Lowbie", realm = "Doomhowl", class = "MAGE", jumps = 377 },
    ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 4217 },
  } })
  hop()
  cmd("")
  local rows = shownRows()
  ok(#rows == 3, "3 rows, got " .. #rows)
  ok(rows[1].name:GetText():find("Zaphiruz") and rows[1].name:GetText():find("you"), "me first and marked: " .. rows[1].name:GetText())
  ok(rows[1].jumps:GetText() == "4,218", rows[1].jumps:GetText())
  ok(rows[2].name:GetText():find("Bankalt") and rows[2].name:GetText():find("Whitemane"), rows[2].name:GetText())
  ok(rows[3].name:GetText():find("Lowbie") and rows[3].jumps:GetText() == "377", "lowbie last")
  ok(rows[2].name.color[1] == 0.4, "class colour")
  ok(win().total:GetText() == "6,499", "total " .. win().total:GetText())
''',
"window follows new jumps while open": r'''
  login(nil); cmd("")
  hop(); hop()
  ok(shownRows()[1].jumps:GetText() == "2", "row")
  ok(win().total:GetText() == "2", "total")
''',
"remove another character after confirming": r'''
  login({ chars = {
    ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 10 },
    ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 5 },
  } })
  cmd("")
  local rows = shownRows()
  ok(not rows[2].remove:IsShown(), "can't remove yourself")
  ok(rows[1].remove:IsShown(), "can remove others")
  rows[1].remove:Click()
  ok(popup and popup.text:find("Bankalt") and popup.text:find("10"), "asks: " .. (popup and popup.text or "none"))
  press(popup, 2)
  ok(HopscotchDB.chars["Bankalt-Whitemane"], "cancel keeps")
  shownRows()[1].remove:Click(); press(popup, 1)
  ok(not HopscotchDB.chars["Bankalt-Whitemane"], "removed")
  ok(#shownRows() == 1 and win().total:GetText() == "5", "list and total update")
''',
"window checkboxes lock and hide the counter": r'''
  login(nil); tab("options")
  ok(not win().lockBox:GetChecked() and win().showBox:GetChecked(), "start state")
  win().lockBox:Click()
  ok(HopscotchDB.counter.locked, "locked")
  win().showBox:Click()
  ok(not HopscotchCounter:IsShown() and HopscotchDB.counter.hidden, "hidden")
  cmd("show")
  ok(win().showBox:GetChecked(), "checkbox follows the command")
''',
"window closes with escape": r'''
  login(nil); cmd("")
  local found
  for _, n in ipairs(UISpecialFrames) do if n == "HopscotchWindow" then found = true end end
  ok(found, "in UISpecialFrames")
''',

"Forever: the window shows full names, so same-name characters can be told apart": r'''
  forever("Brann", "Oakfist", "HUNTER", "Player-7-00000B01")
  login(nil); hops(3)
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(HopscotchDB); hop()
  cmd("")
  ok(namesOf("chars") == "Brann Oakfist, Brann Quickfoot", namesOf("chars"))
  ok(shownRows()[2].name:GetText():find("%(you%)") and shownRows()[2].you:IsShown(), "you are marked")
  ok(not shownRows()[1].you:IsShown(), "the other isn't")
  ok(shownRows()[1].class:GetText() == "Hunter", shownRows()[1].class:GetText())
  ok(win().summary.char.label:GetText() == "Brann Quickfoot", win().summary.char.label:GetText())
  playersTab()
  ok(namesOf("players") == "Brann Quickfoot", "you, in full, on the players tab: " .. namesOf("players"))
''',
"the summary strip shows this character, the session, perfect hops and the account": r'''
  login({ chars = { ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 1000 },
                    ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 4000 } } })
  hops(10); advance(30 * 60); cmd("")
  local s = win().summary
  ok(s.char.label:GetText() == "Zaphiruz" and s.char.value:GetText() == "4,010", s.char.value:GetText())
  ok(s.session.label:GetText() == "This session" and s.session.value:GetText() == "10" and s.session.note:GetText() == "20/h", s.session.note:GetText())
  ok(s.account.label:GetText() == "Account, 2 characters" and s.account.value:GetText() == "5,010", s.account.label:GetText())
  tab("places")
  hop()
  ok(s.char.value:GetText() == "4,011" and s.account.value:GetText() == "5,011", "it follows jumps on every tab")
''',
"the tabs show one view at a time, and the window opens on the tab used last": r'''
  login(nil); cmd("")
  ok(win().tab == "chars" and win().tabs.chars.selected and not win().tabs.runs.selected, "opens on Characters")
  for _, name in ipairs({ "players", "places", "runs", "options", "chars" }) do
    tab(name)
    for key, view in pairs(win().views) do
      ok(view:IsShown() == (key == name), name .. " picked: " .. key .. " is " .. tostring(view:IsShown()))
    end
    ok(win().tabs[name].selected, name .. " is marked")
  end
  tab("runs")
  login(HopscotchDB); cmd("")
  ok(win().tab == "runs" and win().views.runs:IsShown(), "remembered: " .. tostring(win().tab))
''',
"clicking a heading sorts by it, a second click turns it round, and it's remembered": r'''
  login({ chars = {
    ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 1904, bestStreak = 2 },
    ["Lowbie-Doomhowl"] = { name = "Lowbie", realm = "Doomhowl", class = "MAGE", jumps = 377, bestStreak = 9 },
    ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 4217 } } })
  cmd("")
  ok(namesOf("chars") == "Zaphiruz - Whitemane, Bankalt - Whitemane, Lowbie - Doomhowl", "most jumps first: " .. namesOf("chars"))
  ok(heading("chars", "jumps").arrow:IsShown() and not heading("chars", "name").arrow:IsShown(), "the arrow is on Jumps")
  heading("chars", "name"):Click()
  ok(namesOf("chars") == "Bankalt - Whitemane, Lowbie - Doomhowl, Zaphiruz - Whitemane", "by name: " .. namesOf("chars"))
  ok(heading("chars", "name").arrow:IsShown() and not heading("chars", "jumps").arrow:IsShown(), "the arrow moved")
  heading("chars", "name"):Click()
  ok(namesOf("chars") == "Zaphiruz - Whitemane, Lowbie - Doomhowl, Bankalt - Whitemane", "turned round: " .. namesOf("chars"))
  heading("chars", "best"):Click()
  ok(namesOf("chars") == "Lowbie - Doomhowl, Bankalt - Whitemane, Zaphiruz - Whitemane", "numbers start largest first: " .. namesOf("chars"))
  login(HopscotchDB); cmd("")
  ok(namesOf("chars") == "Lowbie - Doomhowl, Bankalt - Whitemane, Zaphiruz - Whitemane", "remembered: " .. namesOf("chars"))
''',
"a value that isn't known sorts last, whichever way round": r'''
  login({ chars = {
    ["Aa-Whitemane"] = { name = "Aa", realm = "Whitemane", class = "MAGE", jumps = 5, timedJumps = 600, seconds = 3600 },
    ["Bb-Whitemane"] = { name = "Bb", realm = "Whitemane", class = "MAGE", jumps = 6, timedJumps = 100, seconds = 3600 },
    ["Cc-Whitemane"] = { name = "Cc", realm = "Whitemane", class = "MAGE", jumps = 7 } } })
  cmd("")
  heading("chars", "rate"):Click()
  local r = shownRows()
  ok(r[1].rate:GetText() == "600/h" and r[2].rate:GetText() == "100/h" and r[#r].rate:GetText() == "", "fastest first")
  heading("chars", "rate"):Click()
  r = shownRows()
  ok(r[1].rate:GetText() == "100/h" and r[2].rate:GetText() == "600/h" and r[#r].rate:GetText() == "", "slowest first, unknown still last")
''',
"a long list scrolls with the mouse wheel and the bar": r'''
  login(nil)
  for i = 1, 40 do hear(format("Player%02d-Whitemane", i), format("1:S:%d:%d", 100 - i, 100 - i), "GUILD") end
  playersTab()
  local t = win().tables.players
  ok(#playerRows() == 15 and t.bar:IsShown(), "15 rows and a bar: " .. #playerRows())
  ok(playerRows()[1].name:GetText() == "Player01" and playerRows()[1].rank:GetText() == "1", playerRows()[1].name:GetText())
  t.frame:Wheel(-1)
  ok(playerRows()[1].name:GetText() == "Player04" and t.bar:GetValue() == 3, "the wheel moves three rows: " .. playerRows()[1].name:GetText())
  t.bar:SetValue(26)
  ok(playerRows()[1].name:GetText() == "Player27" and playerRows()[15].name:GetText():find("Zaphiruz"), "the bar goes to the end")
  for i = 1, 5 do t.frame:Wheel(-1) end
  ok(playerRows()[15].name:GetText():find("Zaphiruz") and #playerRows() == 15, "it stops at the end")
  for i = 1, 20 do t.frame:Wheel(1) end
  ok(playerRows()[1].name:GetText() == "Player01", "and at the top")
  win().filters.group:Click()
  ok(#playerRows() == 1 and not t.bar:IsShown(), "a short list has no bar")
''',
"search narrows the players and the places": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 30,
                    zones = { ["Elwynn Forest"] = 10, ["Stormwind City"] = 20 } } } })
  hear("Grimbolt-Whitemane", "1:S:10:50", "GUILD")
  hear("Mirelle-Whitemane", "1:S:20:40", "GUILD")
  playersTab()
  win().playerSearch:Type("  MIR ")
  ok(namesOf("players") == "Mirelle", namesOf("players"))
  ok(playerRows()[1].rank:GetText() == "2", "the rank is still theirs among everyone")
  ok(win().playerSearch.templateSaw == "  MIR ", "the search box's own script still runs")
  ok(win().footLeft:GetText() == "1 of 3 players", win().footLeft:GetText())
  win().playerSearch:Type("zzz")
  ok(#playerRows() == 0 and win().tables.players.empty:IsShown(), "nobody matches")
  win().playerSearch:Type("")
  ok(#playerRows() == 3 and not win().tables.players.empty:IsShown() and win().footLeft:GetText() == "3 players", "cleared")
  placesTab()
  win().placeSearch:Type("storm")
  ok(namesOf("places") == "Stormwind City", namesOf("places"))
''',
"players show in their class colour once their Hopscotch sends it": r'''
  login(nil)
  hear("Grimbolt-Whitemane", "1:S:10:50:2:Player-1-0000AA01:MAGE", "GUILD")
  hear("Oldie-Whitemane", "1:S:5:5", "GUILD")
  playersTab()
  local rows = playerRows()
  ok(rows[1].name:GetText() == "Grimbolt" and rows[1].name.color[1] == 0.4, "mage blue")
  ok(rows[2].name:GetText() == "Oldie" and rows[2].name.color[1] == 1 and rows[2].name.color[3] == 1, "white when not known")
''',
"Forever: the group filter finds players by character ID": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(nil)
  hear("Tobbin Greywhistle", "1:S:10:50:2:Player-7-0000AA01:PALADIN", "GUILD")
  hear("Tobbin Marrowick", "1:S:20:60:3:Player-7-0000AA02:HUNTER", "GUILD")
  -- the game names the group member by first name only
  group = { { name = "Tobbin", guid = "Player-7-0000AA01" } }
  playersTab()
  win().filters.group:Click()
  ok(namesOf("players") == "Tobbin Greywhistle, Brann Quickfoot", namesOf("players"))
''',
"clicking a player asks them for fresh numbers": r'''
  login(nil)
  hear("Grimbolt-Whitemane", "1:S:10:50", "GUILD")
  playersTab(); sent = {}; out = {}
  playerRows()[1]:Click()
  local w = sentTo("WHISPER", "Grimbolt")
  ok(#w == 1 and w[1] == "1:Q", "asked: " .. #w)
  ok(table.concat(out, "\n"):find("Grimbolt"), "says it asked")
  out = {}
  hear("Grimbolt-Whitemane", "1:S:11:51", "WHISPER")
  ok(table.concat(out, "\n"):find("11") and playerRows()[1].charJumps:GetText() == "11", "the answer is printed and listed")
  sent = {}
  playerRows()[2]:Click()
  ok(#sent == 0, "clicking yourself asks nobody")
''',
"the rank is by account total, whatever the list is sorted by": r'''
  login(nil)
  hear("Grimbolt-Whitemane", "1:S:10:50", "GUILD")
  hear("Mirelle-Whitemane", "1:S:20:40", "GUILD")
  playersTab()
  heading("players", "name"):Click()
  ok(namesOf("players") == "Grimbolt, Mirelle, Zaphiruz", namesOf("players"))
  local rows = playerRows()
  ok(rows[1].rank:GetText() == "1" and rows[2].rank:GetText() == "2" and rows[3].rank:GetText() == "3", "ranks")
  heading("players", "charJumps"):Click()
  ok(namesOf("players") == "Mirelle, Grimbolt, Zaphiruz" and playerRows()[1].rank:GetText() == "2", namesOf("players"))
''',
"a blank realm isn't shown, and removing an old character names it": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login({ chars = { ["Ilsa-"] = { name = "Ilsa", realm = "", class = "ROGUE", jumps = 60 } } })
  cmd("")
  ok(namesOf("chars") == "Ilsa, Brann Quickfoot", namesOf("chars"))
  shownRows()[1].remove:Click()
  ok(popup and popup.text:find("Remove Ilsa from Hopscotch") and popup.data == "Ilsa-", popup and popup.text or "no popup")
  press(popup, 1)
  ok(namesOf("chars") == "Brann Quickfoot" and win().footLeft:GetText() == "1 character", namesOf("chars"))
''',

# ---- sharing with other players ----
"login tells the guild and asks for theirs, after a short wait": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 40 },
                    ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 2 } } })
  ok(prefixes.Hopscotch, "prefix registered")
  ok(#sent == 0, "nothing straight away")
  advance(15)
  local g = sentTo("GUILD")
  ok(#g == 1 and g[1] == numbers("SQ", 40, 42), "guild got " .. table.concat(g, ","))
''',
"not in a guild or group: sends nothing": r'''
  guild = false
  login(nil); advance(15)
  ok(#sent == 0, "sent " .. #sent)
''',
"login while grouped tells the group too": r'''
  group = { "Mirelle" }
  login(nil); advance(15)
  ok(#sentTo("PARTY") == 1 and sentTo("PARTY")[1] == numbers("SQ", 0, 0), "party")
''',
"joining a group or raid tells it, once": r'''
  login(nil); advance(15); sent = {}
  group = { "Mirelle" }; fire("GROUP_ROSTER_UPDATE")
  ok(#sentTo("PARTY") == 1, "party told")
  fire("GROUP_ROSTER_UPDATE")
  ok(#sentTo("PARTY") == 1, "no repeat for a roster refresh")
  advance(20); raid = true; group = { "Mirelle", "Tobbin" }; fire("GROUP_ROSTER_UPDATE")
  ok(#sentTo("RAID") == 1 and sentTo("RAID")[1]:find("^1:SQ:"), "raid told")
''',
"a request gets an answer by whisper": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 7 } } })
  advance(15); sent = {}
  hear("Grimbolt-Whitemane", "1:SQ:9102:21540", "GUILD")
  local w = sentTo("WHISPER", "Grimbolt-Whitemane")
  ok(#w == 1 and w[1] == numbers("S", 7, 7), "whispered back: " .. table.concat(w, ","))
  ok(#sentTo("GUILD") == 0, "guild not flooded")
  hear("Grimbolt-Whitemane", "1:Q", "WHISPER")
  ok(#sentTo("WHISPER") == 1, "no second answer straight away")
''',
"numbers we hear are remembered and listed": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 4218 },
                    ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 2281 } } })
  hear("Grimbolt-Whitemane", "1:S:9102:21540", "GUILD")
  hear("Mirelle-Whitemane", "1:S:2977:3310", "PARTY")
  local p = HopscotchDB.players["Grimbolt-Whitemane"]
  ok(p and p.name == "Grimbolt" and p.charJumps == 9102 and p.total == 21540, "stored")
  playersTab()
  local rows = playerRows()
  ok(#rows == 3, "3 rows with you, got " .. #rows)
  ok(rows[1].name:GetText():find("Grimbolt") and rows[1].heard:GetText():find("guild"), rows[1].heard:GetText())
  ok(rows[1].charJumps:GetText() == "9,102" and rows[1].total:GetText() == "21,540", "numbers")
  ok(rows[2].name:GetText():find("Zaphiruz") and rows[2].name:GetText():find("you"), "you second: " .. rows[2].name:GetText())
  ok(rows[2].total:GetText() == "6,499", "your total " .. rows[2].total:GetText())
  ok(rows[3].name:GetText():find("Mirelle") and rows[3].heard:GetText():find("group"), "group third")
  ok(rows[1].rank:GetText() == "1" and rows[3].rank:GetText() == "3", "ranked")
  ok(win().views.players:IsShown() and not win().views.chars:IsShown(), "only the players view is shown")
''',
"list shows how long ago we heard": r'''
  login(nil)
  hear("Tobbin-Whitemane", "1:S:1045:1045", "GUILD")
  advance(3 * 86400)
  playersTab()
  ok(playerRows()[1].heard:GetText() == "guild, 3 days ago", playerRows()[1].heard:GetText())
  hear("Tobbin-Whitemane", "1:S:1046:1046", "GUILD")
  ok(playerRows()[1].heard:GetText() == "guild, just now", "refreshes: " .. playerRows()[1].heard:GetText())
''',
"guild and group filters": r'''
  login(nil)
  hear("Grimbolt-Whitemane", "1:S:10:10", "GUILD")
  hear("Mirelle-Whitemane", "1:S:20:20", "PARTY")
  hear("Stranger-Whitemane", "1:S:30:30", "WHISPER")
  group = { "Mirelle" }
  playersTab()
  ok(#playerRows() == 4, "all: " .. #playerRows())
  win().filters.guild:Click()
  local rows = playerRows()
  ok(#rows == 2 and rows[1].name:GetText():find("Grimbolt"), "guild + you")
  win().filters.group:Click()
  rows = playerRows()
  ok(#rows == 2 and rows[1].name:GetText():find("Mirelle"), "group + you")
  group = {}; fire("GROUP_ROSTER_UPDATE")
  ok(#playerRows() == 1, "left the group")
''',
"bad or foreign messages are ignored": r'''
  login(nil)
  hear("A-Whitemane", "1:S:abc:5", "GUILD")
  hear("B-Whitemane", "1:S:10:5", "GUILD")          -- character can't beat the account
  hear("C-Whitemane", "1:S:-1:5", "GUILD")
  hear("D-Whitemane", "2:S:1:1", "GUILD")           -- a future version
  hear("E-Whitemane", "1:S:1:99999999999", "GUILD")
  fire("CHAT_MSG_ADDON", "OtherAddon", "1:S:1:1", "GUILD", "F-Whitemane")
  local n = 0 for _ in pairs(HopscotchDB.players) do n = n + 1 end
  ok(n == 0, "stored " .. n)
''',
"extra fields from newer versions are ignored, not rejected": r'''
  login(nil)
  hear("Newer-Whitemane", "1:S:5:10:99:something", "GUILD")
  local p = HopscotchDB.players["Newer-Whitemane"]
  ok(p and p.charJumps == 5 and p.total == 10, "stored")
''',
"our own messages are ignored": r'''
  login(nil); advance(15); sent = {}
  hear("Zaphiruz-Whitemane", "1:SQ:0:0", "GUILD")
  ok(next(HopscotchDB.players) == nil and #sent == 0, "ignored")
''',
"changed numbers are sent every minute, unchanged ones aren't": r'''
  login(nil); advance(15); sent = {}
  advance(61)
  ok(#sent == 0, "nothing new to send")
  hop(); hop()
  advance(61)
  local g = sentTo("GUILD")
  ok(#g == 1 and g[1] == numbers("S", 2, 2), "update: " .. table.concat(g, ","))
''',
"sharing off: send nothing, answer nothing, still listen": r'''
  login(nil); tab("options")
  ok(win().shareBox:GetChecked(), "on by default")
  win().shareBox:Click()
  ok(HopscotchDB.share == false, "saved")
  advance(15); hop(); advance(61)
  hear("Grimbolt-Whitemane", "1:SQ:9:9", "GUILD")
  ok(#sent == 0, "sent " .. #sent)
  ok(HopscotchDB.players["Grimbolt-Whitemane"], "still listened")
''',
"players not heard from in 30 days are forgotten": r'''
  local old = time() - 31 * 86400
  login({ players = { ["Gone-Whitemane"] = { name = "Gone", charJumps = 1, total = 1, seen = old, guild = old },
                      ["Here-Whitemane"] = { name = "Here", charJumps = 1, total = 1, seen = time(), guild = time() } } })
  ok(not HopscotchDB.players["Gone-Whitemane"] and HopscotchDB.players["Here-Whitemane"], "pruned")
''',
"/hop compare asks one player and prints the answer": r'''
  login(nil)
  cmd("compare Grimbolt")
  local w = sentTo("WHISPER", "Grimbolt")
  ok(#w == 1 and w[1] == "1:Q", "asked")
  out = {}
  hear("Grimbolt-Whitemane", "1:S:9102:21540", "WHISPER")
  local o = table.concat(out, "\n")
  ok(o:find("Grimbolt") and o:find("9,102") and o:find("21,540"), o)
  ok(HopscotchDB.players["Grimbolt-Whitemane"].whisper, "listed as whisper")
  out = {}; advance(10)
  ok(#out == 0, "no timeout message after an answer")
''',
"/hop compare with no answer says so": r'''
  login(nil)
  cmd("compare nobody")
  out = {}; advance(6)
  ok(table.concat(out, "\n"):find("no answer from nobody"), table.concat(out, "\n"))
  local o = cmd("compare")
  ok(o:find("/hop compare <name>"), o)
''',

# ---- who is who: character IDs, surnames, old saved data ----
"Forever: two characters with the same first name are counted apart": r'''
  forever("Brann", "Oakfist", "HUNTER", "Player-7-00000B01")
  login(nil); hops(3)
  local saved = HopscotchDB
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(saved); hop()
  local a, b = saved.chars["Player-7-00000B01"], saved.chars["Player-7-00000B02"]
  ok(a and a.jumps == 3, "the hunter keeps 3: " .. tostring(a and a.jumps))
  ok(b and b.jumps == 1, "the priest has 1: " .. tostring(b and b.jumps))
  ok(a.name == "Brann Oakfist" and b.name == "Brann Quickfoot", "full names: " .. tostring(a.name) .. ", " .. tostring(b.name))
  ok(count(saved.chars) == 2, "two entries, got " .. count(saved.chars))
''',
"Classic Era: the name is as before, and old saved data moves to the character's ID": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 41,
                                               zones = { ["Elwynn Forest"] = 41 }, bestStreak = 4 } } })
  hop()
  ok(mine() and mine().jumps == 42 and mine().zones["Elwynn Forest"] == 42, "jumps and zones carried over")
  ok(mine().name == "Zaphiruz" and mine().realm == "Whitemane" and mine().bestStreak == 4, "who: " .. tostring(mine().name))
  ok(not HopscotchDB.chars["Zaphiruz-Whitemane"] and count(HopscotchDB.chars) == 1, "the old entry is gone")
''',
"another character's old entry is left alone until they log in": r'''
  login({ chars = { ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 10 },
                    ["Zaphiruz-Doomhowl"] = { name = "Zaphiruz", realm = "Doomhowl", class = "PRIEST", jumps = 7 } } })
  ok(HopscotchDB.chars["Bankalt-Whitemane"].jumps == 10, "the alt is kept")
  ok(HopscotchDB.chars["Zaphiruz-Doomhowl"].jumps == 7 and mine().jumps == 0, "same name on another realm isn't me")
''',
"Forever: a character saved twice when the realm name went blank is put back together": r'''
  forever("Brann", "Oakfist", "HUNTER", "Player-7-00000B01")
  login({ chars = {
    ["Brann-"] = { name = "Brann", realm = "", class = "HUNTER", jumps = 60, timedJumps = 60, seconds = 2000,
                   perfectHops = 1, bestStreak = 1, zones = { Mulgore = 60 }, zoneSeconds = { Mulgore = 2000 },
                   zoneBest = { Mulgore = 1 } },
    ["Brann-Realm One"] = { name = "Brann", realm = "Realm One", class = "HUNTER", jumps = 40, timedJumps = 30,
                            seconds = 1000, perfectHops = 5, bestStreak = 4, zones = { Mulgore = 10, Durotar = 30 },
                            zoneSeconds = { Durotar = 1000 }, zoneBest = { Mulgore = 4 } } } })
  local m = mine()
  ok(count(HopscotchDB.chars) == 1, "one entry, got " .. count(HopscotchDB.chars))
  ok(m.jumps == 100 and m.timedJumps == 90 and m.seconds == 3000 and m.perfectHops == 6, "sums: " .. m.jumps)
  ok(m.bestStreak == 4 and m.zoneBest.Mulgore == 4, "the best of the two")
  ok(m.zones.Mulgore == 70 and m.zones.Durotar == 30 and m.zoneSeconds.Mulgore == 2000 and m.zoneSeconds.Durotar == 1000, "zones")
  ok(m.name == "Brann Oakfist", "named in full: " .. m.name)
''',
"an old entry shared by same-name characters goes to the one of its class": r'''
  local saved = { chars = { ["Brann-"] = { name = "Brann", realm = "", class = "HUNTER", jumps = 100 } } }
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(saved)
  ok(mine().jumps == 0 and saved.chars["Brann-"].jumps == 100, "the priest starts at 0 and the old entry stays")
  forever("Brann", "Oakfist", "HUNTER", "Player-7-00000B01")
  login(saved)
  ok(mine().jumps == 100 and not saved.chars["Brann-"], "the hunter takes it")
  ok(count(saved.chars) == 2, "two characters, got " .. count(saved.chars))
''',
"no character ID from the game: counted by name as before": r'''
  player.guid = nil
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 5 } } })
  hop()
  ok(HopscotchDB.chars["Zaphiruz-Whitemane"].jumps == 6, "old key still used")
  advance(15)
  ok(sentTo("GUILD")[1] == "1:SQ:6:6:0", "sent without an ID: " .. tostring(sentTo("GUILD")[1]))
''',
"Forever: my own message coming back with my surname isn't another player": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(nil); advance(15)
  local mineText = sentTo("GUILD")[1]
  ok(mineText == numbers("SQ", 0, 0, 0), "sent " .. tostring(mineText))
  sent = {}
  hear("Brann Quickfoot", mineText, "GUILD")
  ok(next(HopscotchDB.players) == nil, "not listed")
  ok(#sent == 0, "and no answer to myself")
''',
"saved entries for myself are taken off the players list": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login({ players = {
    ["Brann Quickfoot-"] = { name = "Brann Quickfoot", charJumps = 5, total = 9, seen = time(), guild = time() },
    ["Brann Quickfoot-Realm One"] = { name = "Brann Quickfoot", charJumps = 2, total = 4, seen = time() - 86400, guild = time() },
    ["Mirelle Ashdown-"] = { name = "Mirelle Ashdown", charJumps = 1, total = 1, seen = time(), guild = time() } } })
  ok(count(HopscotchDB.players) == 1 and HopscotchDB.players["Mirelle Ashdown-"], "only the other player is left")
''',
"a player saved twice when the realm name went blank is listed once": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  local t = time()
  login({ players = {
    ["Tobbin Greywhistle-Realm One"] = { name = "Tobbin Greywhistle", charJumps = 50, total = 100, seen = t - 5 * 86400,
                                         guild = t - 5 * 86400, source = "guild" },
    ["Tobbin Greywhistle-"] = { name = "Tobbin Greywhistle", charJumps = 90, total = 200, seen = t - 3600,
                                group = t - 3600, source = "group" } } })
  ok(count(HopscotchDB.players) == 1, "one entry, got " .. count(HopscotchDB.players))
  local _, p = next(HopscotchDB.players)
  ok(p.total == 200 and p.source == "group", "the newer numbers are kept")
  ok(p.guild == t - 5 * 86400 and p.group == t - 3600, "and where they were heard")
''',
"players are told apart by character ID, not by name": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(nil)
  hear("Tobbin Greywhistle", "1:S:10:50:2:Player-7-0000AA01:PALADIN", "GUILD")
  hear("Tobbin Marrowick", "1:S:20:50:3:Player-7-0000AA02:HUNTER", "GUILD")
  local a, b = HopscotchDB.players["Player-7-0000AA01"], HopscotchDB.players["Player-7-0000AA02"]
  ok(a and a.name == "Tobbin Greywhistle" and a.charJumps == 10 and a.class == "PALADIN", "first")
  ok(b and b.name == "Tobbin Marrowick" and b.charJumps == 20 and b.class == "HUNTER", "second")
  -- the same character, written with a realm this time
  hear("Tobbin Greywhistle-Realm One", "1:S:11:51:2:Player-7-0000AA01:PALADIN", "PARTY")
  ok(count(HopscotchDB.players) == 2 and a.charJumps == 11 and a.guild and a.group, "still two players")
''',
"an older Hopscotch sends no ID: listed by name, and taken over when it updates": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(nil)
  hear("Mirelle Ashdown", "1:S:5:5:1", "GUILD")
  ok(count(HopscotchDB.players) == 1 and HopscotchDB.players["Mirelle Ashdown-"], "listed by name")
  hear("Mirelle Ashdown", "1:S:6:6:1:Player-7-0000AA03:ROGUE", "PARTY")
  local p = HopscotchDB.players["Player-7-0000AA03"]
  ok(count(HopscotchDB.players) == 1 and p and p.charJumps == 6, "one entry, by ID")
  ok(p.guild and p.group, "where they were heard is kept")
  -- and an old copy on their other computer doesn't split them again
  hear("Mirelle Ashdown", "1:S:7:7:1", "GUILD")
  ok(count(HopscotchDB.players) == 1 and p.charJumps == 7 and p.class == "ROGUE", "still one entry")
''',
"a bad ID or class in a message is left out, the numbers still count": r'''
  login(nil)
  hear("Sly-Whitemane", "1:S:5:5:1:not an id:<b>", "GUILD")
  local p = HopscotchDB.players["Sly-Whitemane"]
  ok(p and p.charJumps == 5 and p.class == nil, "kept by name, no class")
  hear("Sly-Whitemane", "1:S:6:6:1:Player-1-0000BEEF:priest", "GUILD")
  p = HopscotchDB.players["Player-1-0000BEEF"]
  ok(p and p.charJumps == 6 and p.class == nil, "class must be the game's word for it")
''',
"a secret name or ID doesn't break loading": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  player.noid = true
  login(nil); hop()
  ok(HopscotchDB.chars["Brann Quickfoot-"] and HopscotchDB.chars["Brann Quickfoot-"].jumps == 1, "counted by name")
  fire("CHAT_MSG_ADDON", "Hopscotch", SECRET, "GUILD", SECRET)
  fire("CHAT_MSG_ADDON", "Hopscotch", "1:S:1:1", "GUILD", SECRET)
  ok(next(HopscotchDB.players) == nil, "secret messages ignored")
  -- once the game gives the ID, what was counted by name moves to it
  player.noid = false
  login(HopscotchDB)
  ok(mine() and mine().jumps == 1 and count(HopscotchDB.chars) == 1, "moved to the ID")
''',
"dungeon runs are saved under the full name": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(nil)
  goTo("The Deadmines", "party"); hops(2)
  goTo("Westfall"); advance(16 * 60)
  ok(HopscotchDB.runs[1] and HopscotchDB.runs[1].char == "Brann Quickfoot", tostring(HopscotchDB.runs[1] and HopscotchDB.runs[1].char))
''',
"/hop debug says who the game says you are": r'''
  forever("Brann", "Quickfoot", "PRIEST", "Player-7-00000B02")
  login(nil)
  local o = cmd("debug")
  ok(o:find("Brann") and o:find("Quickfoot") and o:find("Player%-7%-00000B02"), o)
  ok(o:find("realm %(blank%)"), o)
''',

# ---- zones and dungeon runs ----
"jumps are counted per zone for each character": r'''
  login(nil)
  hops(3); goTo("Stormwind City"); hops(2)
  ok(mine().zones["Elwynn Forest"] == 3 and mine().zones["Stormwind City"] == 2, "zones")
  ok(mine().jumps == 5, "total still counts")
''',
"counter's second line: this zone since login": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 50,
                                               zones = { ["Elwynn Forest"] = 50 } } } })
  ok(where() == "Elwynn Forest  0", "starts at 0 this session: " .. tostring(where()))
  hops(2)
  ok(where() == "Elwynn Forest  2", tostring(where()))
  goTo("Stormwind City"); hop()
  ok(where() == "Stormwind City  1", tostring(where()))
  goTo("Elwynn Forest"); hop()
  ok(where() == "Elwynn Forest  3", "coming back keeps adding: " .. tostring(where()))
  login(HopscotchDB)
  ok(where() == "Elwynn Forest  0", "new session starts again: " .. tostring(where()))
''',
"location line setting: this visit, and off": r'''
  login(nil); tab("options")
  local b = win().locationButtons
  ok(not b.login:IsEnabled() and b.visit:IsEnabled() and b.off:IsEnabled(), "since login is picked to start with")
  b.visit:Click()
  ok(HopscotchDB.counter.location == "visit" and not b.visit:IsEnabled() and b.login:IsEnabled(), "visit")
  hops(2); goTo("Stormwind City"); goTo("Elwynn Forest"); hop()
  ok(where() == "Elwynn Forest  1", "resets per visit: " .. tostring(where()))
  b.off:Click()
  ok(HopscotchDB.counter.location == "off" and where() == nil, "off hides the line")
  b.login:Click()
  ok(HopscotchDB.counter.location == nil and where() == "Elwynn Forest  3", "back to since login: " .. tostring(where()))
''',
"a dungeon run counts from entering to leaving": r'''
  login(nil); hops(5)
  goTo("The Deadmines", "party")
  ok(where() == "The Deadmines run  0", tostring(where()))
  hops(4)
  ok(where() == "The Deadmines run  4", tostring(where()))
  advance(30 * 60)
  goTo("Westfall"); out = {}
  advance(16 * 60)
  local o = table.concat(out, "\n")
  ok(o:find("The Deadmines run: 4 jumps in 30 min"), o)
  local r = HopscotchDB.runs[1]
  ok(r and r.dungeon == "The Deadmines" and r.jumps == 4 and r.char == "Zaphiruz", "run saved")
  local d = HopscotchDB.dungeons["The Deadmines"]
  ok(d.fewest == 4 and d.most == 4 and d.runs == 1, "record")
''',
"coming back within 15 minutes continues the run": r'''
  login(nil)
  goTo("The Deadmines", "party"); hops(3)
  goTo("Westfall"); advance(10 * 60); hop()
  goTo("The Deadmines", "party"); hops(2)
  ok(where() == "The Deadmines run  5", tostring(where()))
  ok(#HopscotchDB.runs == 0, "not finished")
''',
"entering another dungeon finishes the last run": r'''
  login(nil)
  goTo("The Deadmines", "party"); hops(3)
  goTo("Westfall"); out = {}
  goTo("Wailing Caverns", "party")
  ok(table.concat(out, "\n"):find("The Deadmines run: 3 jumps"), table.concat(out, "\n"))
  ok(where() == "Wailing Caverns run  0", tostring(where()))
''',
"a reload inside a dungeon keeps the run": r'''
  login(nil)
  goTo("The Deadmines", "party"); hops(3)
  advance(60)
  login(HopscotchDB); fire("ZONE_CHANGED_NEW_AREA")
  hop()
  ok(where() == "The Deadmines run  4", tostring(where()))
''',
"a run left long ago is finished at the next login": r'''
  login(nil)
  goTo("The Deadmines", "party"); hops(2)
  goTo("Westfall")
  local saved = HopscotchDB
  now = now + 3600
  out = {}
  login(saved)
  ok(table.concat(out, "\n"):find("The Deadmines run: 2 jumps"), table.concat(out, "\n"))
  ok(#HopscotchDB.runs == 1, "saved")
''',
"battlegrounds are not runs": r'''
  login(nil)
  goTo("Warsong Gulch", "pvp"); hops(2)
  ok(where() == "Warsong Gulch  2", tostring(where()))
  goTo("Ashenvale"); advance(20 * 60)
  ok(not HopscotchDB.runs[1], "no run")
''',
"fewest and most per dungeon, last 20 runs kept": r'''
  login(nil)
  for i = 1, 22 do
    goTo("The Deadmines", "party"); hops(i % 5 + 1)
    goTo("Westfall"); advance(16 * 60)
  end
  ok(#HopscotchDB.runs == 20, "kept " .. #HopscotchDB.runs)
  local d = HopscotchDB.dungeons["The Deadmines"]
  ok(d.fewest == 1 and d.most == 5 and d.runs == 22, "fewest " .. d.fewest .. " most " .. d.most .. " runs " .. d.runs)
''',
"Places tab: zones for this character or the account": r'''
  login({ chars = {
    ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 30,
                               zones = { ["Elwynn Forest"] = 10, ["Stormwind City"] = 20, ["The Deadmines"] = 5 } },
    ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 50,
                              zones = { ["Elwynn Forest"] = 50 } } },
    dungeons = { ["The Deadmines"] = { fewest = 120, most = 300, runs = 3 } } })
  placesTab()
  local z = placeRows()
  ok(#z == 3 and z[1].name:GetText() == "Stormwind City" and z[1].jumps:GetText() == "20", "this character")
  ok(z[3].name:GetText() == "The Deadmines" and z[3].kind:GetText() == "Dungeon" and z[1].kind:GetText() == "", "dungeons are marked")
  ok(win().footLeft:GetText() == "3 places", win().footLeft:GetText())
  win().scopeButtons.account:Click()
  z = placeRows()
  ok(z[1].name:GetText() == "Elwynn Forest" and z[1].jumps:GetText() == "60", "account sums: " .. z[1].jumps:GetText())
''',
"Runs tab: each run, with the dungeon's fewest and most": r'''
  login({ dungeons = { ["The Deadmines"] = { fewest = 120, most = 300, runs = 3 } },
    runs = { { dungeon = "The Deadmines", char = "Zaphiruz", ended = time() - 2 * 86400, jumps = 214, seconds = 38 * 60 },
             { dungeon = "Wailing Caverns", char = "Bankalt", ended = time() - 5 * 86400, jumps = 90, seconds = 50 * 60 } } })
  tab("runs")
  local r = runRows()
  ok(#r == 2 and r[1].name:GetText() == "The Deadmines" and r[1].char:GetText() == "Zaphiruz", "newest first: " .. namesOf("runs"))
  ok(r[1].when:GetText() == "2 days ago" and r[1].jumps:GetText() == "214" and r[1].time:GetText() == "38 min", "when, jumps and time")
  ok(r[1].rate:GetText() == "338/h", "rate " .. r[1].rate:GetText())
  ok(r[1].record:GetText() == "120 - 300" and r[2].record:GetText() == "", "record: " .. r[1].record:GetText())
  ok(win().footLeft:GetText() == "2 runs", win().footLeft:GetText())
  ok(not win().tables.runs.empty:IsShown(), "no empty message")
''',
"Runs tab says so when there are no runs yet": r'''
  login(nil); tab("runs")
  ok(#runRows() == 0 and win().tables.runs.empty:IsShown(), "empty")
  ok(win().tables.runs.empty:GetText():find("No dungeon runs yet"), win().tables.runs.empty:GetText())
''',

# ---- jumps per hour ----
"time online is tracked per character and per zone": r'''
  login(nil)
  advance(20 * 60)
  goTo("Stormwind City")
  advance(10 * 60)
  fire("PLAYER_LOGOUT")
  ok(math.abs(mine().seconds - 1800) <= 1, "character " .. tostring(mine().seconds))
  ok(math.abs(mine().zoneSeconds["Elwynn Forest"] - 1200) <= 1, "elwynn " .. tostring(mine().zoneSeconds["Elwynn Forest"]))
  ok(math.abs(mine().zoneSeconds["Stormwind City"] - 600) <= 1, "stormwind")
''',
"session rate on the counter tooltip": r'''
  login(nil)
  hops(10); advance(30 * 60)
  HopscotchCounter.scripts.OnEnter(HopscotchCounter)
  ok(tooltip():find("This session: 10 jumps, 20 per hour"), tooltip())
''',
"rates hide until there's enough time to mean something": r'''
  login(nil)
  hops(10); advance(60)
  HopscotchCounter.scripts.OnEnter(HopscotchCounter)
  ok(tooltip():find("This session: 10 jumps") and not tooltip():find("per hour"), tooltip())
''',
"my characters tab shows each character's rate and the account's": r'''
  login({ chars = {
    -- 1,000 jumps from before time was tracked, then 600 in the hour since
    ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 1600,
                               timedJumps = 600, seconds = 3600 },
    ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 100,
                              timedJumps = 100, seconds = 100 },
    ["Old-Whitemane"] = { name = "Old", realm = "Whitemane", class = "MAGE", jumps = 50 } } })
  cmd("")
  local rows = shownRows()
  ok(rows[1].jumps:GetText() == "1,600" and rows[1].rate:GetText() == "600/h", "rate " .. rows[1].rate:GetText())
  ok(rows[2].rate:GetText() == "", "too little time: '" .. rows[2].rate:GetText() .. "'")
  ok(rows[3].rate:GetText() == "", "no time yet")
  ok(win().totalRate:GetText() == "681/h", "account " .. win().totalRate:GetText())
  ok(win().summary.session.value:GetText() == "0", win().summary.session.value:GetText())
''',
"jumps from before time was tracked don't inflate the rate": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 5000 } } })
  hops(10); advance(30 * 60)
  cmd("")
  ok(shownRows()[1].rate:GetText() == "20/h", "rate " .. shownRows()[1].rate:GetText())
''',
"places tab shows each zone's rate": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 60,
                    zones = { ["Elwynn Forest"] = 60 }, zoneSeconds = { ["Elwynn Forest"] = 1800 } } } })
  placesTab()
  local z = placeRows()[1]
  ok(z.jumps:GetText() == "60" and z.rate:GetText() == "120/h", "zone rate " .. z.rate:GetText())
''',
"each run shows its rate": r'''
  login(nil)
  goTo("The Deadmines", "party"); hops(50); advance(30 * 60)
  goTo("Westfall"); advance(16 * 60)
  tab("runs")
  local r = runRows()[1]
  local rate = tonumber(r.rate:GetText():match("^(%d+)/h$"))
  ok(r.jumps:GetText() == "50" and r.time:GetText() == "30 min" and rate and rate >= 98 and rate <= 100, r.rate:GetText())
''',

# ---- perfect hops and streaks ----
"a hop on the first frame after landing is perfect": r'''
  login(nil)
  takeOff()
  ok(mine().perfectHops == nil or mine().perfectHops == 0, "the first hop from standing isn't perfect")
  perfect(2)
  ok(mine().perfectHops == 2 and mine().bestStreak == 2, "perfect " .. tostring(mine().perfectHops))
  ok(popupText() == nil, "no pop-up below 3")
''',
"a streak of 3 or more pops up and grows": r'''
  login(nil); takeOff()
  perfect(3)
  ok(popupText() == "Perfect x3!", tostring(popupText()))
  perfect(1)
  ok(popupText() == "Perfect x4!", tostring(popupText()))
''',
"a slow or close hop ends the streak and the pop-up fades": r'''
  login(nil); takeOff()
  perfect(4)
  chainHop(0.03)                       -- close, not perfect
  ok(mine().perfectHops == 4, "close isn't perfect")
  advance(2)
  ok(popupText() == nil, "faded")
  perfect(2)
  chainHop(0.4)
  perfect(1)
  ok(mine().bestStreak == 4, "best kept: " .. mine().bestStreak)
''',
"held-key hops neither count nor break a streak": r'''
  login(nil); takeOff()
  perfect(2)
  heldHop(); heldHop()
  ok(mine().perfectHops == 2, "held hops aren't perfect")
  -- the held hop left us in the air with the key up; carry on
  perfect(2)
  ok(popupText() == "Perfect x4!", "streak carried through: " .. tostring(popupText()))
''',
"perfect is measured in time, so high frame rates aren't punished": r'''
  login(nil); takeOff(0.007)
  chainHop(0.014, 0.007)               -- two frames at 144 FPS, still within one 60 FPS frame
  ok(mine().perfectHops == 1, "144 fps two frames")
  chainHop(0.035, 0.007)
  ok(mine().perfectHops == 1, "35 ms isn't perfect")
''',
"a new best is announced once per streak, with a sound": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST",
                                               jumps = 0, bestStreak = 3 } } })
  takeOff(); perfect(3)
  ok(not HopscotchPopup.sub:IsShown() and #sounds == 0, "matching the best isn't new")
  perfect(1)
  ok(HopscotchPopup.sub:IsShown() and HopscotchPopup.sub:GetText() == "New best!", "new best shown")
  ok(#sounds == 1 and sounds[1] == 878, "one sound")
  perfect(2)
  ok(#sounds == 1 and mine().bestStreak == 6, "no repeat sound, best follows")
''',
"best streak per zone": r'''
  login(nil); takeOff(); perfect(3); chainHop(0.5)
  goTo("Stormwind City"); perfect(5); chainHop(0.5)
  ok(mine().zoneBest["Elwynn Forest"] == 3 and mine().zoneBest["Stormwind City"] == 5, "zone bests")
  placesTab()
  local found
  for _, r in ipairs(placeRows()) do if r.name:GetText() == "Stormwind City" and r.best:GetText() == "5" then found = true end end
  ok(found, "places shows the zone's best streak")
''',
"my characters tab shows best streaks and perfect hops": r'''
  login({ chars = { ["Bankalt-Whitemane"] = { name = "Bankalt", realm = "Whitemane", class = "MAGE", jumps = 9, bestStreak = 12 } } })
  takeOff(); perfect(3); chainHop(0.5)
  cmd("")
  local rows = shownRows()
  local byName = {}
  for _, r in ipairs(rows) do byName[r.name:GetText():match("^(%a+)")] = r end
  ok(byName.Bankalt.best:GetText() == "12", "alt best " .. byName.Bankalt.best:GetText())
  ok(byName.Zaphiruz.best:GetText() == "3" and byName.Zaphiruz.perfect:GetText() == "3", "my best and perfect hops")
  ok(byName.Bankalt.perfect:GetText() == "", "no perfect hops shows nothing")
  local box = win().summary.perfect
  ok(box.value:GetText() == "3" and box.note:GetText() == "best streak 3", box.value:GetText() .. " " .. box.note:GetText())
''',
"best streak is shared and shown for other players": r'''
  login({ chars = { ["Zaphiruz-Whitemane"] = { name = "Zaphiruz", realm = "Whitemane", class = "PRIEST", jumps = 7, bestStreak = 4 } } })
  advance(15)
  ok(sentTo("GUILD")[1] == numbers("SQ", 7, 7, 4), "sent " .. tostring(sentTo("GUILD")[1]))
  hear("Grimbolt-Whitemane", "1:S:10:20:9", "GUILD")
  hear("Oldie-Whitemane", "1:S:5:5", "GUILD")
  ok(HopscotchDB.players["Grimbolt-Whitemane"].best == 9 and not HopscotchDB.players["Oldie-Whitemane"].best, "stored")
  playersTab()
  ok(playerRows()[1].best:GetText() == "9" and playerRows()[3].best:GetText() == "", playerRows()[1].best:GetText())
''',

# ---- the saved debug switch ----
"the Options tab has a Debug messages box that does what /hop debug does": r"""
  login(nil); tab("options")
  ok(win().debugBox:GetChecked() == false and HopscotchDB.debug == false, "off to start")
  out = {}
  win().debugBox:Click()
  local o = table.concat(out, "\n")
  ok(o:find("debug on") and o:find("the game says you are Zaphiruz"), o)
  ok(HopscotchDB.debug == true, "saved")
  out = {}; hop()
  ok(table.concat(out, "\n"):find("hop 1"), "debug lines are printed")
  ok(cmd("debug"):find("debug off"), "the command switches it off")
  ok(win().debugBox:GetChecked() == false and HopscotchDB.debug == false, "and unticks the box")
  ok(cmd("debug"):find("debug on") and win().debugBox:GetChecked() == true, "and ticks it again")
  out = {}
  win().debugBox:Click()
  ok(table.concat(out, "\n"):find("debug off") and HopscotchDB.debug == false, "the box switches it off")
  out = {}; hop()
  ok(#out == 0, "nothing more is printed: " .. table.concat(out, "\n"))
""",
"debug stays on after a reload, and login says so in one line": r"""
  login(nil)
  ok(#out == 0, "nothing is said at login with debug off")
  cmd("debug")
  out = {}
  login(HopscotchDB)
  local o = table.concat(out, "\n")
  ok(#out == 1 and o:find("debug is on", 1, true) and o:find("/hop debug", 1, true), o)
  ok(not o:find("the game says"), "no report at login: " .. o)
  tab("options")
  ok(win().debugBox:GetChecked() == true, "the box is ticked")
  out = {}; hop()
  ok(table.concat(out, "\n"):find("hop 1"), "debug lines are printed")
  ok(cmd("debug"):find("debug off"), "off")
  out = {}
  login(HopscotchDB)
  ok(#out == 0 and HopscotchDB.debug == false, "and it stays off")
""",
"a saved debug value that isn't on or off counts as off": r"""
  login({ debug = "yes" })
  ok(HopscotchDB.debug == false and #out == 0, "off")
  tab("options")
  ok(win().debugBox:GetChecked() == false, "unticked")
  out = {}; hop()
  ok(#out == 0, "and nothing is printed")
""",

# ---- commands ----
"/hop help and unknown words": r'''
  login(nil)
  local o = cmd("help")
  ok(o:find("/hop lock") and o:find("/hop hide") and o:find("/hop compare") and o:find("/hop debug"), o)
  o = cmd("banana")
  ok(o:find("banana") and o:find("/hop help"), o)
''',
"/hopscotch works too": r'''
  login(nil)
  ok(SLASH_HOPSCOTCH1 == "/hop" and SLASH_HOPSCOTCH2 == "/hopscotch", "slash names")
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

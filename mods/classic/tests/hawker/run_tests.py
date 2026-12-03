"""Runs Hawker.lua against a small fake WoW API. Usage: python run_tests.py path/to/Hawker.lua"""
import sys
from lupa import lua51

ADDON = open(sys.argv[1], encoding="utf-8").read()
import pathlib
GUARD = (pathlib.Path(__file__).parent.parent / "guard_globals.lua").read_text(encoding="utf-8")

MOCK = r'''
out, said, events = {}, {}, {}
function print(...) local t = {} for i = 1, select("#", ...) do t[#t+1] = tostring(select(i, ...)) end out[#out+1] = table.concat(t, " ") end
format, tinsert, tremove, wipe = string.format, table.insert, table.remove, function(t) for k in pairs(t) do t[k] = nil end return t end
function strtrim(s) return (s:gsub("^%s+", ""):gsub("%s+$", "")) end
SlashCmdList = {}
UISpecialFrames = {}
StaticPopupDialogs = {}
rolls = {}
function random(n) local r = table.remove(rolls, 1) or 1; assert(r >= 1 and r <= n, "roll out of range"); return r end
function SendChatMessage(msg, chan, lang, target)
  said[#said+1] = chan .. (target and ("(" .. target .. ")") or "") .. ": " .. msg
end
joined = { [1] = "General - Elwynn Forest", [2] = "Trade - City" }
function GetChannelName(id) if joined[id] then return id, joined[id] end return 0, nil end

-- UI widgets: the methods tests look at are real, anything else is a no-op.
local noop = function() end
local widgetMT = { __index = function() return noop end }
function widget(kind, name, parent)
  local w = setmetatable({ kind = kind, name = name, parent = parent, scripts = {}, shown = true,
                           enabled = true, text = "", checked = false }, widgetMT)
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:SetScript(s, fn) self.scripts[s] = fn end
  function w:GetScript(s) return self.scripts[s] end
  function w:SetText(t) self.text = t == nil and "" or tostring(t) end
  function w:GetText() return self.text end
  function w:Show() self.shown = true; if self.scripts.OnShow then self.scripts.OnShow(self) end end
  function w:Hide() self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end
  function w:SetShown(v) if v then self:Show() else self:Hide() end end
  function w:IsShown() return self.shown end
  function w:SetEnabled(v) self.enabled = not not v end
  function w:Enable() self.enabled = true end
  function w:Disable() self.enabled = false end
  function w:IsEnabled() return self.enabled end
  function w:GetParent() return self.parent end
  function w:CreateFontString(n) return widget("FontString", n, self) end
  function w:CreateTexture(n) return widget("Texture", n, self) end
  function w:SetTextColor(r, g, b) self.color = { r, g, b } end
  function w:Click()
    if not self.enabled then return end
    if self.kind == "CheckButton" then self.checked = not self.checked end
    if self.scripts.OnClick then self.scripts.OnClick(self, "LeftButton") end
  end
  -- Type into an edit box as the player would.
  function w:Type(t) self.text = t; if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self, true) end end
  return w
end
function CreateFrame(kind, name, parent, template)
  if kind == "Frame" and not parent and not template and not name then
    local f = { scripts = {} }
    function f:RegisterEvent(e)
      if e ~= "ADDON_LOADED" and e ~= "PLAYER_LOGIN" then error('Attempt to register unknown event "' .. e .. '"') end
      events[e] = self
    end
    function f:SetScript(s, fn) self.scripts[s] = fn end
    return f
  end
  local w = widget(kind, name, parent)
  if template and template:find("BasicFrameTemplate") then
    w.TitleText = widget("FontString", nil, w)
    w.CloseButton = widget("Button", nil, w)
  end
  if name then _G[name] = w end
  return w
end
-- The game's settings window: addons add a page to it.
categories = {}
Settings = {
  RegisterCanvasLayoutCategory = function(frame, name) return { frame = frame, name = name } end,
  RegisterAddOnCategory = function(c) table.insert(categories, c) end,
}
function panel() return categories[1].frame end

function StaticPopup_Show(which, a1, a2, data)
  local d = widget("Frame", "StaticPopup1", nil)
  d.which, d.data, d.arg1 = which, data, a1
  d.editBox = widget("EditBox", nil, d)
  function d:GetEditBox() return self.editBox end
  local info = StaticPopupDialogs[which]
  assert(info, "no popup " .. which)
  if info.OnShow then info.OnShow(d, data) end
  popup = d
  return d
end
-- Press a popup button: 1 = accept, 2 = cancel.
function press(d, index)
  local info = StaticPopupDialogs[d.which]
  if index == 1 and info.OnAccept then
    if not info.OnAccept(d, d.data, d.data2) then d:Hide() end
  elseif index == 2 then
    if info.OnCancel then info.OnCancel(d, d.data) end
    d:Hide()
  end
  popup = nil
end
StaticPopup_OnClick = press

function load(saved, charSaved)
  HawkerDB, HawkerCharDB = saved, charSaved
  events, categories = {}, {}
  assert(loadstring(ADDON_SRC, "Hawker.lua"))("Hawker")
  local f = events.ADDON_LOADED
  f.scripts.OnEvent(f, "ADDON_LOADED", "SomeOtherAddon")
  f.scripts.OnEvent(f, "ADDON_LOADED", "Hawker")
  f = events.PLAYER_LOGIN
  if f then f.scripts.OnEvent(f, "PLAYER_LOGIN") end
end
function printed() local s = table.concat(out, "\n"); out = {}; return s end
function cmd(s) out = {}; SlashCmdList.HAWKER(s); return table.concat(out, "\n") end
function ok(c, m) if not c then error("FAIL: " .. m, 2) end end
function ed() return HawkerEditor end
-- Make a preset through the window, as the player would.
function makePreset(name, text)
  if not (ed() and ed():IsShown()) then cmd("edit") end
  ed().newButton:Click()
  popup.editBox:SetText(name)
  press(popup, 1)
  if text then ed().box:Type(text); ed().saveButton:Click() end
end
function pickPreset(name)
  ed().presetButton:Click()
  for _, item in ipairs(ed().menu.items) do
    if item:IsShown() and item.presetName == name then item:Click() return end
  end
  error("no preset " .. name .. " in the dropdown")
end
'''

SCENARIOS = {
# ---- lines and channels (from before presets) ----
"add, list, and say a random line": r'''
  load(nil)
  local o = cmd("add free bracer enchants to make your water taste better")
  ok(o:find("added line 1"), o)
  cmd("add struggling to kill your foes? free bracer enchants to help you out")
  cmd("add   a free buff with every free enchant  ")
  o = cmd("list")
  ok(o:find("1%. free bracer enchants to make your water taste better"), o)
  ok(o:find("3%. a free buff with every free enchant\n?") and not o:find("enchant  "), "trimmed: " .. o)
  rolls = {2}
  cmd("")
  ok(said[1] == "SAY: struggling to kill your foes? free bracer enchants to help you out", tostring(said[1]))
''',
"on Forever, chat goes through C_ChatInfo.SendChatMessage": r'''
  local classic = SendChatMessage
  SendChatMessage = nil   -- Forever has no global SendChatMessage
  C_ChatInfo = { SendChatMessage = function(msg, chan, lang, target) classic(msg, chan, lang, target) end }
  load(nil); cmd("add hello forever")
  cmd("guild")
  ok(said[1] == "GUILD: hello forever", tostring(said[1]))
''',
"Hawk() works from /run": r'''
  load(nil); cmd("add hello there")
  Hawk()
  ok(said[1] == "SAY: hello there", tostring(said[1]))
''',
"never repeats the same line twice in a row": r'''
  load(nil); cmd("add one"); cmd("add two"); cmd("add three")
  rolls = {1, 1, 2}
  Hawk(); Hawk()
  ok(said[1] == "SAY: one" and said[2] ~= "SAY: one", table.concat(said, " | "))
''',
"one line can repeat": r'''
  load(nil); cmd("add only")
  Hawk(); Hawk()
  ok(said[1] == "SAY: only" and said[2] == "SAY: only", table.concat(said, " | "))
''',
"clear removes everything": r'''
  load(nil); cmd("add one"); cmd("add two")
  local o = cmd("clear"); ok(o:find("cleared 2 lines"), o)
  o = cmd("list"); ok(o:find("no lines yet"), o)
  o = cmd(""); ok(o:find("no lines yet") and #said == 0, o)
''',
"remove one line": r'''
  load(nil); cmd("add one"); cmd("add two"); cmd("add three")
  local o = cmd("remove 2"); ok(o:find('removed line 2: two'), o)
  o = cmd("list"); ok(o:find("1%. one") and o:find("2%. three") and not o:find("two"), o)
  o = cmd("remove 9"); ok(o:find("no line 9"), o)
''',
"lines survive a reload": r'''
  load(nil); cmd("add keep me")
  load(HawkerDB, HawkerCharDB)
  local o = cmd("list"); ok(o:find("1%. keep me"), o)
''',
"rejects empty and too-long lines": r'''
  load(nil)
  local o = cmd("add"); ok(o:find("usage"), o)
  o = cmd("add " .. string.rep("x", 256)); ok(o:find("too long"), o)
  o = cmd("list"); ok(o:find("no lines yet"), o)
''',
# ---- the settings page and debug ----
"there is a settings page with a Debug messages switch that does what /hawk debug does": r'''
  load(nil, nil)
  cmd("add WTS portals"); cmd("add WTS water")
  ok(#categories == 1 and categories[1].name == "Hawker", "one settings page")
  panel():Show()
  ok(panel().debug.checked == false and HawkerDB.debug == false, "off to start")
  ok(cmd("") == "" and #said == 1, "nothing is printed with debug off")
  out = {}
  panel().debug:Click()
  local o = printed()
  ok(o:find("debug on") and o:find("default") and o:find("2 lines") and o:find("1 preset"), o)
  ok(HawkerDB.debug == true, "saved")
  rolls = { 2 }
  o = cmd("2")
  ok(o:find("line 2 of 2") and o:find("default") and o:find("CHANNEL 2") and o:find("SendChatMessage"), o)
  ok(said[2] == "CHANNEL(2): WTS water", tostring(said[2]))
  ok(cmd("debug"):find("debug off"), "the command switches it off")
  ok(panel().debug.checked == false and HawkerDB.debug == false, "and unticks the box")
  ok(cmd("debug"):find("debug on") and panel().debug.checked == true, "and ticks it again")
  out = {}
  panel().debug:Click()
  ok(printed():find("debug off") and HawkerDB.debug == false, "the box switches it off")
  ok(cmd("") == "", "nothing more is printed")
''',
"debug says which of the game's chat functions is used": r'''
  load(nil, nil)
  cmd("add WTS portals"); cmd("debug")
  ok(cmd(""):find("with SendChatMessage", 1, true), "Classic Era")
  local modern = {}
  C_ChatInfo = { SendChatMessage = function(msg, chan) modern[#modern + 1] = chan .. ": " .. msg end }
  ok(cmd(""):find("with C_ChatInfo.SendChatMessage", 1, true), "Forever")
  ok(modern[1] == "SAY: WTS portals", tostring(modern[1]))
  C_ChatInfo = nil
''',
"debug stays on after a reload, and login says so in one line": r'''
  out = {}
  load(nil, nil)
  ok(#out == 0, "nothing is said at login with debug off")
  cmd("add WTS portals"); cmd("debug")
  local saved, char = HawkerDB, HawkerCharDB
  out = {}
  load(saved, char)
  ok(#out == 1 and out[1]:find("debug is on", 1, true) and out[1]:find("/hawk debug", 1, true), table.concat(out, "\n"))
  panel():Show()
  ok(panel().debug.checked == true, "the box is ticked")
  ok(cmd(""):find("line 1 of 1"), "debug lines are printed")
  ok(cmd("debug"):find("debug off"), "off")
  saved, char = HawkerDB, HawkerCharDB
  out = {}
  load(saved, char)
  ok(#out == 0 and HawkerDB.debug == false, "and it stays off")
''',
"a saved debug value that isn't on or off counts as off": r'''
  out = {}
  load({ debug = "yes" }, nil)
  ok(HawkerDB.debug == false and #out == 0, "off")
  panel():Show()
  ok(panel().debug.checked == false, "unticked")
''',
"debug is a command word: it can't name a new preset, and an old preset of that name is still reachable": r'''
  load(nil, nil)
  cmd("edit")
  ed().newButton:Click()
  popup.editBox:SetText("debug")
  out = {}
  press(popup, 1)
  ok(printed():find("channel or command word"), "refused as a new name")
  load({ presets = { { id = 1, name = "debug", lines = { "old line" } } }, nextId = 2 }, nil)
  local o = cmd("debug")
  ok(o:find("debug on") and o:find("/hawk use debug", 1, true), "says how to reach the old preset: " .. o)
  cmd("use debug"); cmd("")
  ok(said[#said] == "SAY: old line", tostring(said[#said]))
''',
"a game that refuses the settings page still gets the addon": r'''
  local real = Settings
  Settings = { RegisterCanvasLayoutCategory = function() error("no pages today") end }
  load(nil, nil)
  cmd("add WTS portals"); cmd("")
  ok(said[1] == "SAY: WTS portals", "saying a line works when the page is refused")
  local o = cmd("debug")
  ok(o:find("debug on") and o:find("settings page") and o:find("no pages today"), "debug says why there is no page: " .. o)
  Settings = real
''',
"help lists debug and says where the settings are": r'''
  load(nil, nil)
  local o = cmd("help")
  ok(o:find("/hawk debug", 1, true) and o:find("Options > AddOns > Hawker", 1, true), o)
''',
"help lists commands": r'''
  load(nil)
  local o = cmd("help")
  ok(o:find("/hawk add") and o:find("/hawk yell") and o:find("/hawk edit") and o:find("/hawk use"), o)
''',
"unknown word says so": r'''
  load(nil); cmd("add hi")
  local o = cmd("frobnicate")
  ok(o:find("no channel or preset called frobnicate") and o:find("/hawk help") and #said == 0, o)
''',
"channel words and short forms": r'''
  load(nil); cmd("add hi")
  cmd("yell"); cmd("GUILD"); cmd("g"); cmd("p"); cmd("raid"); cmd("e"); cmd("o"); cmd("s")
  local want = { "YELL: hi", "GUILD: hi", "GUILD: hi", "PARTY: hi", "RAID: hi", "EMOTE: hi", "OFFICER: hi", "SAY: hi" }
  for i, w in ipairs(want) do ok(said[i] == w, i .. ": " .. tostring(said[i])) end
''',
"numbered channel": r'''
  load(nil); cmd("add wts enchants")
  cmd("2")
  ok(said[1] == "CHANNEL(2): wts enchants", tostring(said[1]))
  local o = cmd("5")
  ok(#said == 1 and o:find("not in channel 5"), o)
''',
"Hawk() takes a channel too": r'''
  load(nil); cmd("add hi")
  Hawk("guild"); Hawk(2); Hawk()
  ok(said[1] == "GUILD: hi" and said[2] == "CHANNEL(2): hi" and said[3] == "SAY: hi", table.concat(said, " | "))
''',
"bad channel from /run says so": r'''
  load(nil); cmd("add hi")
  out = {}; Hawk("whisper")
  ok(#said == 0 and table.concat(out):find("unknown channel"), table.concat(out))
''',

# ---- presets ----
"old saved lines become the default preset": r'''
  load({ lines = { "one", "two" } })
  ok(HawkerDB.lines == nil, "old list moved")
  local o = cmd("presets")
  ok(o:find("default") and o:find("2 lines") and o:find("active"), o)
  Hawk()
  ok(said[1] == "SAY: one", tostring(said[1]))
''',
"fresh install has an empty default preset": r'''
  load(nil)
  local o = cmd("presets"); ok(o:find("default") and o:find("0 lines"), o)
''',
"say from a named preset without switching": r'''
  load(nil); cmd("add enchant line")
  makePreset("portals", "port to Darnassus\nport to Ironforge")
  cmd("portals")
  ok(said[1] == "SAY: port to Darnassus", tostring(said[1]))
  cmd("")
  ok(said[2] == "SAY: enchant line", "active preset unchanged: " .. tostring(said[2]))
  cmd("2 portals"); cmd("PORTALS yell")
  ok(said[3] == "CHANNEL(2): port to Ironforge", tostring(said[3]))
  ok(said[4] == "YELL: port to Darnassus", tostring(said[4]))
  Hawk("guild", "portals")
  ok(said[5] == "GUILD: port to Ironforge", tostring(said[5]))
''',
"two channels or two presets is an error": r'''
  load(nil); cmd("add hi"); makePreset("lfg", "lf healer")
  local o = cmd("yell guild"); ok(#said == 0 and o:find("one channel"), o)
  o = cmd("lfg default"); ok(#said == 0 and o:find("one preset"), o)
''',
"use switches the active preset": r'''
  load(nil); cmd("add enchant line"); makePreset("portals", "port to Darnassus")
  local o = cmd("use Portals"); ok(o:find("portals is now active"), o)
  cmd(""); ok(said[1] == "SAY: port to Darnassus", tostring(said[1]))
  cmd("add port to Exodar?")
  o = cmd("list"); ok(o:find("2%. port to Exodar%?"), "add goes to the active preset: " .. o)
  o = cmd("use nope"); ok(o:find("no preset called nope"), o)
''',
"active preset is per character": r'''
  load(nil); cmd("add enchant line"); makePreset("portals", "port"); cmd("use portals")
  local account = HawkerDB
  load(account, nil)   -- a different character, same account
  cmd(""); ok(said[1] == "SAY: enchant line", "new character starts on the first preset: " .. tostring(said[1]))
''',
"no-repeat is tracked per preset": r'''
  load(nil); cmd("add a1"); cmd("add a2")
  makePreset("b", "b1\nb2")
  rolls = {1, 1, 1}
  Hawk(); Hawk(nil, "b"); Hawk()
  ok(said[1] == "SAY: a1" and said[2] == "SAY: b1" and said[3] == "SAY: a2", table.concat(said, " | "))
''',
# ---- for other addons ----
"HawkerPick hands another addon a random line and says nothing": r'''
  load(nil); cmd("add one"); cmd("add two")
  makePreset("grats", "Gz {name}!\nWelcome to {level}, {name}")
  out = {}
  rolls = {1, 1, 2}
  local a, b = HawkerPick("grats"), HawkerPick("GRATS")
  ok(a == "Gz {name}!", "the line as it was typed: " .. tostring(a))
  ok(b == "Welcome to {level}, {name}", "never the same line twice in a row: " .. tostring(b))
  ok(HawkerPick() == "two" and HawkerPick("") == "one", "no name means the active preset")
  ok(#said == 0 and #out == 0, "said or printed something: " .. table.concat(said, " | ") .. table.concat(out, " | "))
''',
"HawkerPick and /hawk share the line said last": r'''
  load(nil); cmd("add one"); cmd("add two")
  rolls = {1, 1}
  local a = HawkerPick()
  Hawk()
  ok(a == "one" and said[1] == "SAY: two", tostring(a) .. " | " .. tostring(said[1]))
''',
"HawkerPick says why there is no line": r'''
  load(nil); makePreset("empty")
  out = {}
  local line, why = HawkerPick("nope")
  ok(line == nil and why == "no preset called nope", tostring(line) .. " / " .. tostring(why))
  line, why = HawkerPick("empty")
  ok(line == nil and why == "no lines in empty", tostring(line) .. " / " .. tostring(why))
  ok(#out == 0, "printed: " .. table.concat(out, " | "))
''',
"HawkerPresets lists the preset names in order": r'''
  load(nil); makePreset("grats", "gz"); makePreset("portals", "port")
  ok(table.concat(HawkerPresets(), ",") == "default,grats,portals", table.concat(HawkerPresets(), ","))
''',
"before Hawker has loaded, other addons get no line and no presets": r'''
  HawkerDB, HawkerCharDB = nil, nil
  events = {}
  assert(loadstring(ADDON_SRC, "Hawker.lua"))("Hawker")
  local line, why = HawkerPick("grats")
  ok(line == nil and why == "Hawker didn't finish loading", tostring(why))
  ok(#HawkerPresets() == 0, "presets before loading")
''',
"preset name rules": r'''
  load(nil); cmd("edit")
  for _, bad in ipairs({ "guild", "2", "add", "two words", "Default", "yell", "edit", "" }) do
    ed().newButton:Click(); popup.editBox:SetText(bad)
    out = {}; local d = popup; press(d, 1)
    ok(#HawkerDB.presets == 1 and table.concat(out) ~= "", "refused with a message: " .. bad)
  end
  makePreset("lfg-2")
  ok(cmd("presets"):find("lfg%-2"), "dashes and digits allowed")
''',

# ---- window ----
"edit window shows the active preset": r'''
  load({ lines = { "one", "two" } })
  cmd("edit")
  ok(ed():IsShown() and ed().box:GetText() == "one\ntwo", "box: " .. ed().box:GetText())
  ok(ed().presetButton:GetText():find("default"), ed().presetButton:GetText())
  ok(ed().activeLabel:IsShown() and not ed().activeButton:IsShown(), "shows it's active")
  local found = false
  for _, n in ipairs(UISpecialFrames) do if n == "HawkerEditor" then found = true end end
  ok(found, "Escape closes it")
  cmd("edit"); ok(not ed():IsShown(), "toggles closed")
''',
"save replaces the lines": r'''
  load(nil); cmd("edit")
  ed().box:Type("  first  \r\n\r\nsecond\n\n third\n")
  ed().saveButton:Click()
  local o = cmd("list")
  ok(o:find("1%. first") and o:find("2%. second") and o:find("3%. third") and not o:find("4%."), o)
  ok(ed().status:GetText():find("Saved 3 lines"), ed().status:GetText())
''',
"too-long line blocks save": r'''
  load(nil); cmd("add keep"); cmd("edit")
  ed().box:Type("ok line\n" .. string.rep("x", 300))
  ed().saveButton:Click()
  ok(ed().status:GetText():find("Line 2") and ed().status:GetText():find("300"), ed().status:GetText())
  ok(cmd("list"):find("1%. keep"), "lines unchanged")
''',
"revert restores": r'''
  load(nil); cmd("add keep"); cmd("edit")
  ed().box:Type("changed")
  ed().revertButton:Click()
  ok(ed().box:GetText() == "keep", ed().box:GetText())
''',
"switching with unsaved edits asks first": r'''
  load(nil); cmd("add a"); makePreset("b", "bee")
  pickPreset("default")
  ok(ed().box:GetText() == "a", "editing default: " .. ed().box:GetText())
  ed().box:Type("a changed")
  pickPreset("b")
  ok(popup and popup.which == "HAWKER_DISCARD", "asks")
  press(popup, 2)
  ok(ed().box:GetText() == "a changed", "cancel keeps the edits")
  pickPreset("b")
  press(popup, 1)
  ok(ed().box:GetText() == "bee", "accept switches: " .. ed().box:GetText())
  ok(cmd("list"):find("1%. a\n?") , "discarded edit was not saved")
''',
"set active from the window": r'''
  load(nil); cmd("add a"); makePreset("b", "bee")
  ok(ed().activeButton:IsShown() and not ed().activeLabel:IsShown(), "b is not active yet")
  ed().activeButton:Click()
  ok(ed().activeLabel:IsShown(), "now active")
  cmd(""); ok(said[1] == "SAY: bee", tostring(said[1]))
''',
"rename a preset": r'''
  load(nil); cmd("add a")
  cmd("edit")
  ed().renameButton:Click()
  ok(popup.editBox:GetText() == "default", "starts with old name")
  popup.editBox:SetText("enchants"); press(popup, 1)
  ok(ed().presetButton:GetText():find("enchants"), ed().presetButton:GetText())
  cmd("enchants"); ok(said[1] == "SAY: a", "new name works")
  cmd(""); ok(said[2] == "SAY: a", "still active")
  local o = cmd("default"); ok(o:find("no channel or preset called default"), o)
''',
"delete a preset": r'''
  load(nil); cmd("add a"); makePreset("b", "bee")
  ed().activeButton:Click()          -- b active
  ed().deleteButton:Click()
  ok(popup and popup.which == "HAWKER_DELETE", "asks to confirm")
  press(popup, 1)
  local o = cmd("presets")
  ok(not o:find("\n  b ") and o:find("default"), o)
  cmd(""); ok(said[1] == "SAY: a", "another preset became active")
  ok(ed().box:GetText() == "a", "window moved to a remaining preset")
  ok(not ed().deleteButton:IsEnabled(), "can't delete the last preset")
''',
"closing keeps unsaved edits": r'''
  load(nil); cmd("add a"); cmd("edit")
  ed().box:Type("half written")
  cmd("edit"); cmd("edit")
  ok(ed().box:GetText() == "half written", ed().box:GetText())
''',
"window follows /hawk add": r'''
  load(nil); cmd("add a"); cmd("edit")
  cmd("add b")
  ok(ed().box:GetText() == "a\nb", ed().box:GetText())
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

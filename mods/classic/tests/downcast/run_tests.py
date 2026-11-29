import sys, pathlib
from lupa import lua51

HERE = pathlib.Path(__file__).parent
MOCK = (HERE / "wowmock.lua").read_text(encoding="utf-8")
GUARD = (HERE.parent / "guard_globals.lua").read_text(encoding="utf-8")
ADDON = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")

PRELUDE = r'''
function ok(cond, msg) if not cond then error("FAIL: " .. msg, 2) end end
function entry(key) for _, e in ipairs(DowncastCharDB.spells) do if e.key == key then return e end end end
function login(db, account)
  DowncastCharDB, DowncastDB = db, account
  M.categories = {}
  local chunk = assert(loadstring(ADDON_SRC, "Downcast.lua"))
  chunk("Downcast")
  M.fire("ADDON_LOADED", "Downcast")
  M.fire("PLAYER_ENTERING_WORLD")
  M.fire("SPELLS_CHANGED")
  M.runTimers()
end
function cmd(s) M.out = {}; SlashCmdList.DOWNCAST(s); M.runTimers(); return table.concat(M.out, "\n") end
function panel() return M.categories[1].frame end
function said() local s = table.concat(M.out, "\n"); M.out = {}; return s end
function priestBook()
  for r = 1, 5 do M.learn("Renew", r, 100 + r) end
  for r = 1, 3 do M.learn("Power Word: Fortitude", r, 200 + r) end
  for r = 1, 4 do M.learn("Power Word: Shield", r, 300 + r) end
  M.learn("Inner Fire", 1, 400)
  M.learn("Abolish Disease", nil, 500)
  M.learn("Flash Heal", 1, 600)
  -- user's own bars: slots 1-12 plus a leftover in 120
  for s = 1, 12 do M.actions[s] = { kind = "spell", id = 601 } end
  M.spellNames[601] = "Flash Heal"
  M.actions[120] = { kind = "spell", id = 105 }  -- old test addon's Renew
end
'''

SCENARIOS = {
"priest login seeds defaults and places top ranks": r'''
  priestBook(); login(nil)
  ok(#DowncastCharDB.spells == 5, "5 defaults")
  local r = entry("Renew"); ok(r.slot == 119, "Renew in 119, got " .. tostring(r.slot))
  ok(M.actions[119].id == 105, "Renew top rank")
  ok(M.actions[120].id == 105 and M.actions[1].id == 601, "user slots untouched")
  ok(DowncastRenew.attrs.type == "action" and DowncastRenew.attrs.action == 119, "Renew button ready")
  ok(entry("Fort").slot == 118 and M.actions[118].id == 203, "Fort rank 3 in 118")
  ok(entry("Shield").slot == 117 and M.actions[117].id == 304, "Shield rank 4")
  ok(DowncastSpirit.attrs.type == nil and DowncastSpirit.attrs.action == nil, "Spirit disabled")
  ok(DowncastShadowProt.attrs.type == nil, "ShadowProt disabled")
  ok(M.cursor == nil, "cursor clean")
  local out = cmd("")
  ok(out:find("/click DowncastRenew  %-  Renew %(ready, top rank 5%)"), "list Renew: " .. out)
  ok(out:find("DowncastSpirit  %-  Divine Spirit %(not in your spellbook%)"), "list Spirit")
''',
"learning a rank updates the slot, nothing else": r'''
  priestBook(); login(nil)
  local before = M.placeCount
  M.learn("Renew", 6, 106); M.fire("SPELLS_CHANGED"); M.runTimers()
  ok(entry("Renew").slot == 119 and M.actions[119].id == 106, "rank 6 placed in same slot")
  ok(M.placeCount == before + 1, "exactly one placement, got " .. (M.placeCount - before))
  ok(M.cursor == nil, "old rank not left on cursor")
''',
"learning in combat waits until combat ends": r'''
  priestBook(); login(nil)
  M.inCombat = true
  M.learn("Renew", 6, 106); M.fire("SPELLS_CHANGED"); M.runTimers()
  ok(M.actions[119].id == 105, "unchanged in combat")
  local out = cmd(""); ok(out:find("changes will apply when combat ends"), "list mentions pending")
  M.inCombat = false; M.fire("PLAYER_REGEN_ENABLED"); M.runTimers()
  ok(M.actions[119].id == 106, "updated after combat")
''',
"spell learned while out of combat but no event in combat is harmless": r'''
  priestBook(); login(nil)
  M.inCombat = true
  M.fire("PLAYER_REGEN_ENABLED") -- spurious
  M.runTimers()
  M.inCombat = false
''',
"player drops something into our slot: we move, never overwrite": r'''
  priestBook(); login(nil)
  M.actions[119] = { kind = "item", id = 9 }
  M.fire("ACTIONBAR_SLOT_CHANGED", 119); M.runTimers()
  ok(M.actions[119].kind == "item", "player's item kept")
  local r = entry("Renew"); ok(r.slot == 116, "moved to 116, got " .. tostring(r.slot))
  ok(DowncastRenew.attrs.action == 116, "button follows")
''',
"busy cursor delays the update": r'''
  priestBook(); login(nil)
  M.cursor = { kind = "item", id = 77 }
  M.learn("Renew", 6, 106); M.fire("SPELLS_CHANGED")
  local t = M.timers; M.timers = {}; for _, f in ipairs(t) do f() end
  ok(M.cursor and M.cursor.id == 77, "player's cursor kept")
  ok(M.actions[119].id == 105, "not updated yet")
  M.cursor = nil; M.runTimers()
  ok(M.actions[119].id == 106, "updated once cursor free")
''',
"add and remove": r'''
  priestBook(); login(nil)
  local out = cmd("add Abolish Disease")
  ok(out:find("/click DowncastAbolishDisease"), out)
  ok(entry("AbolishDisease").slot == 116 and M.actions[116].id == 500, "abolish placed")
  out = cmd("add Inner Fire as IF"); ok(entry("IF") and M.actions[entry("IF").slot].id == 400, "IF " .. out)
  out = cmd("add power word: shield as PWS"); ok(out:find("already covered by DowncastShield"), out)
  out = cmd("add Renew as Shield"); ok(out:find("already have a button called DowncastShield"), out)
  out = cmd("add Holy Nova as 9x"); ok(out:find("must start with a letter"), out)
  out = cmd("add Holy Nova"); ok(out:find("isn't in your spellbook"), out)
  ok(DowncastHolyNova.attrs.type == nil, "unknown spell button disabled")
  M.inCombat = true; out = cmd("add Flash Heal"); ok(out:find("can't add spells in combat"), out); M.inCombat = false
  local ifSlot = entry("IF").slot
  out = cmd("remove downcastif"); ok(out:find("removed DowncastIF"), out)
  ok(entry("IF") == nil and M.actions[ifSlot] == nil and DowncastIF.attrs.type == nil, "IF gone")
  out = cmd("remove Nope"); ok(out:find("no button called Nope"), out)
  ok(M.cursor == nil, "cursor clean")
  out = cmd("frobnicate"); ok(out:find("commands:"), "help")
''',
"removing a default stays removed after reload": r'''
  priestBook(); login(nil)
  cmd("remove Fort")
  local saved = DowncastCharDB
  M.events = {}; M.timers = {}
  login(saved)
  ok(entry("Fort") == nil and #DowncastCharDB.spells == 4, "Fort not re-added")
  ok(entry("Renew").slot == 119, "Renew keeps its slot")
''',
"spells lists helpful multi-rank spells and marks added ones": r'''
  priestBook()
  for r = 1, 3 do M.learn("Smite", r, 700 + r) end
  for r = 1, 2 do M.learn("Spiritual Guidance", r, 800 + r) end
  login(nil)
  local out = cmd("spells")
  ok(out:find("Renew %(rank 5%), added as DowncastRenew"), "Renew marked: " .. out)
  ok(out:find("Power Word: Shield %(rank 4%), added as DowncastShield"), "Shield marked")
  ok(out:find("\n  Flash Heal %(rank 1%)") == nil, "single-rank Flash Heal left out")
  ok(not out:find("Smite"), "harmful left out")
  ok(not out:find("Spiritual Guidance"), "passive left out")
  ok(not out:find("Inner Fire"), "single rank left out")
  M.learn("Flash Heal", 2, 602)
  out = cmd("spells")
  ok(out:find("\n  Flash Heal %(rank 2%)\n") or out:find("\n  Flash Heal %(rank 2%)$"), "Flash Heal now listed, not added: " .. out)
  local p1 = out:find("Flash Heal"); local p2 = out:find("Power Word: Fortitude"); local p3 = out:find("Renew")
  ok(p1 < p2 and p2 < p3, "sorted")
''',
"debug switch logs each click": r'''
  priestBook(); login(nil)
  M.out = {}
  M.click(DowncastRenew, false, true)
  ok(#M.out == 0, "silent by default")
  local out = cmd("debug"); ok(out:find("debug on"), out)
  M.out = {}; M.optionResult = "mouseover"
  M.click(DowncastRenew, false, true)
  local line = table.concat(M.out, "\n")
  ok(line:find("DowncastRenew click: down=false unit=mouseover type=action slot=119 holds Renew %(Rank 5%)"), line)
  M.out = {}; M.click(DowncastSpirit, false, true)
  line = table.concat(M.out, "\n")
  ok(line:find("DowncastSpirit click: down=false unit=mouseover type=nil slot=nil"), line)
  out = cmd("debug"); ok(out:find("debug off"), out)
''',
"there is a settings page with a Debug messages switch that does what /downcast debug does": r'''
  priestBook(); login(nil)
  local function clicked()
    M.out = {}
    M.click(DowncastRenew, false, true)
    return said()
  end
  ok(#M.categories == 1 and M.categories[1].name == "Downcast", "one settings page")
  panel():Show()
  ok(panel().debug.checked == false and DowncastDB.debug == false, "off to start")
  ok(clicked() == "", "nothing is printed with debug off")
  M.out = {}
  panel().debug:Click()
  local o = said()
  ok(o:find("debug on") and o:find("Cast%-on%-key%-press"), o)
  ok(DowncastDB.debug == true, "saved for the account")
  ok(clicked():find("DowncastRenew click"), "debug lines are printed")
  ok(cmd("debug"):find("debug off"), "the command switches it off")
  ok(panel().debug.checked == false and DowncastDB.debug == false, "and unticks the box")
  ok(cmd("debug"):find("debug on") and panel().debug.checked == true, "and ticks it again")
  M.out = {}
  panel().debug:Click()
  ok(said():find("debug off") and DowncastDB.debug == false, "the box switches it off")
  ok(clicked() == "", "nothing more is printed")
''',
"debug stays on after a reload, and login says so in one line": r'''
  priestBook()
  M.out = {}
  login(nil)
  ok(not said():find("debug"), "nothing about debug at login when it's off")
  cmd("debug")
  local char, account = DowncastCharDB, DowncastDB
  M.out = {}
  login(char, account)
  local o = said()
  ok(o:find("debug is on", 1, true) and o:find("/downcast debug", 1, true), o)
  local _, lines = o:gsub("debug is on", "")
  ok(lines == 1, "said once: " .. o)
  panel():Show()
  ok(panel().debug.checked == true, "the box is ticked")
  M.click(DowncastRenew, false, true)
  ok(said():find("DowncastRenew click"), "debug lines are printed")
  M.fire("PLAYER_ENTERING_WORLD")
  ok(not said():find("debug is on"), "a loading screen doesn't say it again")
  ok(cmd("debug"):find("debug off"), "off")
  char, account = DowncastCharDB, DowncastDB
  M.out = {}
  login(char, account)
  ok(not said():find("debug") and DowncastDB.debug == false, "and it stays off")
''',
"a saved debug value that isn't on or off counts as off, and so does saved data that isn't a table": r'''
  priestBook()
  M.out = {}
  login(nil, { debug = "yes" })
  ok(DowncastDB.debug == false and not said():find("debug"), "off")
  panel():Show()
  ok(panel().debug.checked == false, "unticked")
  login(nil, "nonsense")
  ok(type(DowncastDB) == "table" and DowncastDB.debug == false, "a fresh table")
''',
"a game that refuses the settings page still gets the buttons": r'''
  local real = Settings
  Settings = { RegisterCanvasLayoutCategory = function() error("no pages today") end }
  priestBook(); login(nil)
  ok(DowncastRenew ~= nil and cmd(""):find("DowncastRenew"), "the buttons are made")
  local o = cmd("debug")
  ok(o:find("debug on") and o:find("settings page") and o:find("no pages today"), "debug says why there is no page: " .. o)
  Settings = real
''',
"/downcast help says where the settings are": r'''
  priestBook(); login(nil)
  ok(cmd("help"):find("Options > AddOns > Downcast", 1, true), cmd("help"))
''',
"slash command speaks up if setup never happened": r'''
  local chunk = assert(loadstring(ADDON_SRC, "Downcast.lua"))
  chunk("Downcast")
  local out = cmd("")
  ok(out:find("didn't finish loading"), "says it failed: " .. out)
''',
"edit window lists spells and toggles": r'''
  priestBook(); login(nil)
  cmd("edit")
  local e = DowncastEditor
  ok(e and e:IsShown(), "window shown")
  local found = false
  for _, n in ipairs(UISpecialFrames) do if n == "DowncastEditor" then found = true end end
  ok(found, "Escape closes it")
  local r1 = e.rows[1]
  ok(r1:IsShown() and r1.name:GetText() == "Renew", "row 1 name: " .. tostring(r1.name:GetText()))
  ok(r1.copy:GetText() == "/click DowncastRenew", "copy line: " .. r1.copy:GetText())
  ok(r1.rank:GetText() == "Rank 5", "rank: " .. r1.rank:GetText())
  ok(r1.icon.tex == "icon-105", "icon: " .. tostring(r1.icon.tex))
  local r4 = e.rows[4]
  ok(r4.name:GetText() == "Divine Spirit" and r4.rank:GetText() == "not learned", "spirit row: " .. r4.rank:GetText())
  ok(r4.icon.tex == "Interface\\Icons\\INV_Misc_QuestionMark", "unknown icon")
  ok(e.rows[6] == nil or not e.rows[6]:IsShown(), "only 5 rows")
  cmd("edit")
  ok(not e:IsShown(), "second /downcast edit closes it")
''',
"copy box can't be edited": r'''
  priestBook(); login(nil); cmd("edit")
  local copy = DowncastEditor.rows[1].copy
  copy:Type("/click something else")
  ok(copy:GetText() == "/click DowncastRenew", copy:GetText())
''',
"remove from the window": r'''
  priestBook(); login(nil); cmd("edit")
  local e = DowncastEditor
  local slot = entry("Fort").slot
  e.rows[2].remove:Click()
  ok(entry("Fort") == nil and M.actions[slot] == nil, "Fort removed and slot cleared")
  ok(e.rows[2].name:GetText() == "Power Word: Shield", "rows refreshed: " .. e.rows[2].name:GetText())
  ok(not e.rows[5]:IsShown(), "one fewer row")
''',
"add from the spellbook menu": r'''
  priestBook()
  M.learn("Heal", 1, 801); M.learn("Heal", 2, 802)
  login(nil); cmd("edit")
  local e = DowncastEditor
  e.addButton:Click()
  ok(e.menu:IsShown(), "menu open")
  local names = {}
  for _, item in ipairs(e.menu.items) do if item:IsShown() then names[#names+1] = item:GetText() end end
  ok(#names == 1 and names[1] == "Heal (rank 2)", "only spells not yet added: " .. table.concat(names, ", "))
  e.menu.items[1]:Click()
  ok(entry("Heal") and M.actions[entry("Heal").slot].id == 802, "Heal added at top rank")
  ok(not e.menu:IsShown(), "menu closes")
  ok(e.rows[6]:IsShown() and e.rows[6].copy:GetText() == "/click DowncastHeal", "new row")
''',
"menu says when there's nothing to add": r'''
  priestBook(); login(nil); cmd("edit")
  local e = DowncastEditor
  e.addButton:Click()
  ok(e.menu.empty:IsShown(), "empty note shown")
  for _, item in ipairs(e.menu.items) do ok(not item:IsShown(), "no items") end
''',
"drag a spell into the window": r'''
  priestBook(); login(nil); cmd("edit")
  local e = DowncastEditor
  local index; for i, s in ipairs(M.book) do if s.name == "Inner Fire" then index = i end end
  M.cursor = { kind = "spell", index = index, book = "spell", id = 400 }
  e.scripts.OnReceiveDrag(e)
  ok(entry("InnerFire") ~= nil, "Inner Fire added")
  ok(M.cursor == nil, "cursor cleared")
  M.cursor = { kind = "item", id = 77 }
  e.scripts.OnReceiveDrag(e)
  ok(M.cursor and M.cursor.id == 77, "items are ignored and left on the cursor")
  M.cursor = { kind = "spell", index = 1, book = "spell", id = 801 }
  M.learn("Heal", 1, 801)
  DowncastEditorScroll.scripts.OnReceiveDrag(DowncastEditorScroll)
  ok(entry("Heal") ~= nil, "dropping on the list area works too")
''',
"rename from the window": r'''
  priestBook(); login(nil); cmd("edit")
  local e = DowncastEditor
  e.rows[1].rename:Click()
  local popup = M.popup
  ok(popup and popup.which == "DOWNCAST_RENAME", "popup shown")
  ok(popup.editBox:GetText() == "Renew", "popup starts with current name")
  popup.editBox:SetText("R")
  StaticPopup_OnClick(popup, 1)
  ok(entry("R") and entry("Renew") == nil, "renamed")
  ok(DowncastR.attrs.type == "action" and DowncastR.attrs.action == 119, "new button ready on the same slot")
  ok(DowncastRenew.attrs.type == nil, "old button switched off")
  ok(e.rows[1].copy:GetText() == "/click DowncastR", "row updated")
  e.rows[2].rename:Click()
  M.popup.editBox:SetText("R")
  M.out = {}; StaticPopup_OnClick(M.popup, 1)
  ok(entry("Fort") and table.concat(M.out):find("already have a button called DowncastR"), "duplicate refused")
  e.rows[2].rename:Click()
  M.popup.editBox:SetText("9x")
  M.out = {}; StaticPopup_OnClick(M.popup, 1)
  ok(entry("Fort") and table.concat(M.out):find("must start with a letter"), "bad name refused")
''',
"rename by command": r'''
  priestBook(); login(nil)
  local out = cmd("rename Fort F")
  ok(entry("F") and out:find("/click DowncastF"), out)
  out = cmd("rename Nope X"); ok(out:find("no button called Nope"), out)
  out = cmd("rename F"); ok(out:find("usage"), out)
''',
"combat locks the window": r'''
  priestBook(); login(nil); cmd("edit")
  local e = DowncastEditor
  M.inCombat = true; M.fire("PLAYER_REGEN_DISABLED")
  ok(not e.addButton:IsEnabled() and not e.rows[1].remove:IsEnabled() and not e.rows[1].rename:IsEnabled(), "controls disabled")
  ok(e.note:GetText():find("combat"), "note: " .. e.note:GetText())
  M.cursor = { kind = "spell", index = 1, book = "spell", id = 101 }
  e.scripts.OnReceiveDrag(e)
  ok(M.cursor ~= nil and #DowncastCharDB.spells == 5, "drag ignored in combat")
  M.cursor = nil
  M.inCombat = false; M.fire("PLAYER_REGEN_ENABLED"); M.runTimers()
  ok(e.addButton:IsEnabled() and e.rows[1].remove:IsEnabled(), "controls back")
''',
"window can open during combat": r'''
  priestBook(); login(nil)
  M.inCombat = true; M.fire("PLAYER_REGEN_DISABLED")
  cmd("edit")
  ok(DowncastEditor:IsShown() and not DowncastEditor.addButton:IsEnabled(), "open but locked")
''',
"window follows a newly learned rank": r'''
  priestBook(); login(nil); cmd("edit")
  M.learn("Renew", 6, 106); M.fire("SPELLS_CHANGED"); M.runTimers()
  local r1 = DowncastEditor.rows[1]
  ok(r1.rank:GetText() == "Rank 6" and r1.icon.tex == "icon-106", r1.rank:GetText())
''',
"non-priest gets no defaults": r'''
  M.class = "MAGE"; login(nil)
  ok(#DowncastCharDB.spells == 0, "empty")
  local out = cmd(""); ok(out:find("no spells yet"), out)
''',
"click picks unit and casts once per /click style": r'''
  priestBook(); login(nil)
  M.optionResult = "mouseover"
  local slot, unit = M.click(DowncastRenew, false, true)  -- plain /click, key-down setting on
  ok(slot == 119 and unit == "mouseover", "plain /click casts at mouseover")
  ok(M.lastRule == "[@mouseover,help,nodead] mouseover; [help,nodead] target; player", "rule")
  M.optionResult = "target"
  slot, unit = M.click(DowncastRenew, true, true)          -- /click X LeftButton 1
  ok(slot == 119 and unit == "target", "press click casts at target")
  M.optionResult = nil
  slot, unit = M.click(DowncastRenew, false, false)
  ok(slot == 119 and unit == "player", "falls back to player")
  M.inCombat = true
  slot = M.click(DowncastRenew, false, true)
  ok(slot == 119, "works in combat")
  M.inCombat = false
  ok(M.click(DowncastSpirit, false, true) == nil, "unlearned spell does nothing")
''',
}

failed = 0
for name, body in SCENARIOS.items():
    L = lua51.LuaRuntime(unpack_returned_tuples=True)
    L.execute(MOCK)
    L.execute(GUARD)
    L.globals().ADDON_SRC = ADDON
    L.execute(PRELUDE)
    # The secure snippet runs SetAttribute in combat legitimately (restricted env).
    try:
        L.execute(
            "local orig = M.click; M.click = function(b, d, c) local ic = M.inCombat; M.inCombat = false; "
            "local r1, r2 = orig(b, d, c); M.inCombat = ic; return r1, r2 end")
        L.execute(body)
        print("PASS", name)
    except Exception as e:
        failed += 1
        print("FAIL", name, "->", str(e).splitlines()[0])
print("failed:", failed)
sys.exit(1 if failed else 0)

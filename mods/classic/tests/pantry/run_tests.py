"""Mock-game tests for Pantry. Usage: python run_tests.py <path to Pantry.lua>"""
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

-- When the addon does something the game punishes or refuses, that is
-- remembered and the scenario fails at its end, even if the addon caught
-- the error.
violations = {}
function must(cond, msg) if not cond then table.insert(violations, msg); error(msg, 2) end end

-- Which game: 11509 is Classic Era, 16001 is Forever.
tocVersion = 11509
function GetBuildInfo() return "1.15.9", "60000", "Nov 1 2026", tocVersion end

-- Items the game has. stack is how many fit in one bag slot.
ITEMS = {
  [17029] = { name = "Sacred Candle", stack = 20 },
  [17032] = { name = "Rune of Portals", stack = 20 },
  [17031] = { name = "Rune of Teleportation", stack = 20 },
  [17026] = { name = "Wild Thornroot", stack = 20 },
  [1179] = { name = "Ice Cold Milk", stack = 20 },
  [2515] = { name = "Sharp Arrow", stack = 200 },
  [5565] = { name = "Infernal Stone", stack = 5 },
  [4500] = { name = "Traveler's Backpack", stack = 1 },
}
for i = 1, 60 do ITEMS[9000 + i] = { name = format("Thing %02d", i), stack = 20 } end
bag, unloaded, asked = {}, {}, {}
free = 16        -- empty slots in your ordinary bags
quiver = 0       -- empty slots in a bag that only holds one kind of thing
money = 100000   -- in copper: ten gold
function link(id) return "|cffffffff|Hitem:" .. id .. "::::::::60:::::|h[" .. ITEMS[id].name .. "]|h|r" end
local function itemID(x) return type(x) == "number" and x or tonumber(tostring(x):match("item:(%d+)")) end
local function info(x)
  local id = itemID(x)
  local it = ITEMS[id]
  if not it or unloaded[id] then return nil end
  return it.name, link(id), 1, 1, 1, "Reagent", "Reagent", it.stack, "", "icon:" .. it.name
end
local function count(x, bank) must(not bank, "counted what is in the bank"); return bag[itemID(x)] or 0 end
local function instant(x) local id = itemID(x); local it = ITEMS[id]; if it then return id, "Reagent", "Reagent", "", "icon:" .. it.name, 5, 0 end end
GetItemInfo, GetItemCount, GetItemInfoInstant = info, count, instant
C_Item = {
  DoesItemExistByID = function(x) return ITEMS[itemID(x)] ~= nil end,
  GetItemNameByID = function(x) return (info(x)) end,
  GetItemIconByID = function(x) local it = ITEMS[itemID(x)]; return it and ("icon:" .. it.name) end,
  RequestLoadItemDataByID = function(x) table.insert(asked, itemID(x)) end,
}
C_Container = {
  GetContainerNumFreeSlots = function(b)
    if b == 0 then return free, 0 end
    if b == 1 then return quiver, 1 end
    return 0, 0
  end,
}
function GetMoney() return money end
function have(id, n) bag[id] = n; fire("BAG_UPDATE_DELAYED") end
function arrive(id) unloaded[id] = nil; fire("GET_ITEM_INFO_RECEIVED", id, true) end
shift, fighting, resting = false, false, false
function IsShiftKeyDown() return shift end
function InCombatLockdown() return fighting end
function IsResting() return resting end
cursor = nil
function GetCursorInfo() if cursor then return cursor[1], cursor[2], cursor[3] end end
function ClearCursor() cursor = nil end
function carry(id) cursor = { "item", id, link(id) } end

-- A merchant. Each thing sold is { id, price (copper, for one go), bundle
-- (how many one go gives), max (how many can be asked for at once),
-- available (-1: no end to them), extended (costs something other than
-- money), purchasable }.
shop, shopOpen = {}, false
buys, lag, incoming = {}, false, {}
function GetMerchantNumItems() return shopOpen and #shop or 0 end
function GetMerchantItemID(i) return shop[i] and shop[i].id end
function GetMerchantItemLink(i) return shop[i] and link(shop[i].id) end
function GetMerchantItemMaxStack(i) local s = shop[i]; return (s.bundle or 1) > 1 and 1 or (s.max or 20) end
local function sold(i)
  local s = shop[i]
  if not s then return nil end
  return ITEMS[s.id].name, "icon:" .. ITEMS[s.id].name, s.price, s.bundle or 1, s.available or -1, s.purchasable ~= false, true, s.extended or false
end
GetMerchantItemInfo = sold
local function refuse(why) table.insert(violations, "the game refused a purchase: " .. why) end
function BuyMerchantItem(i, q)
  must(shopOpen, "bought something with no merchant open")
  local s = shop[i]
  must(s, "bought something the merchant doesn't sell")
  local bundle = s.bundle or 1
  if q == nil then
    q = 1
  else
    must(bundle == 1, "gave a number for something sold in bundles: nobody has seen what that does")
  end
  must(type(q) == "number" and q >= 1 and q == math.floor(q), "asked for a strange number: " .. tostring(q))
  must(q <= GetMerchantItemMaxStack(i), "asked for more than the merchant sells at once")
  if s.extended then return refuse("it isn't sold for money") end
  if s.purchasable == false then return refuse("it can't be bought") end
  local n, cost = q * bundle, s.price * q
  if money < cost then return refuse("not enough money") end
  if s.available and s.available >= 0 then
    if s.available < q then return refuse("the merchant has run out") end
    s.available = s.available - q
  end
  local slots = math.ceil(n / ITEMS[s.id].stack)
  if slots > free then return refuse("no room in the bags") end
  free, money = free - slots, money - cost
  if lag then incoming[s.id] = (incoming[s.id] or 0) + n else bag[s.id] = (bag[s.id] or 0) + n end
  table.insert(buys, n .. " " .. ITEMS[s.id].name)
end
function visit(list, held)
  shop, shopOpen, shift = list, true, held or false
  fire("MERCHANT_SHOW")
end
function leave() shopOpen = false; fire("MERCHANT_CLOSED") end
-- What was bought lands in the bags a moment later.
function settle()
  for id, n in pairs(incoming) do bag[id] = (bag[id] or 0) + n end
  incoming = {}
  fire("BAG_UPDATE_DELAYED")
end
CANDLE = { id = 17029, price = 150 }
PORTAL = { id = 17032, price = 60 }
function wares(...) local t = {} for _, s in ipairs({ ... }) do local c = {} for k, v in pairs(s) do c[k] = v end t[#t + 1] = c end return t end
-- World of Warcraft: Forever: a merchant's wares and item details come from tables.
function forever()
  tocVersion = 16001
  GetMerchantItemInfo, GetItemInfo, GetItemCount, GetItemInfoInstant = nil, nil, nil, nil
  C_MerchantFrame = { GetItemInfo = function(i)
    local name, texture, price, stackCount, numAvailable, isPurchasable, isUsable, hasExtendedCost = sold(i)
    if not name then return nil end
    return { name = name, texture = texture, price = price, stackCount = stackCount, numAvailable = numAvailable,
             isPurchasable = isPurchasable, isUsable = isUsable, hasExtendedCost = hasExtendedCost }
  end }
  C_Item.GetItemInfo, C_Item.GetItemCount, C_Item.GetItemInfoInstant = info, count, instant
end

-- Frames. A missing field answers with a function that does nothing.
local noop = function() end
local widgetMT = { __index = function() return noop end }
function widget(kind, name, parent, template)
  local w = setmetatable({ kind = kind, name = name, parent = parent, template = template, scripts = {}, shown = true, text = "",
                           checked = false, enabled = true, alpha = 1, moving = false, mouse = false, texture = "", focus = false }, widgetMT)
  function w:SetScript(s, fn) self.scripts[s] = fn end
  function w:GetScript(s) return self.scripts[s] end
  function w:Fire(s, ...) if self.scripts[s] then self.scripts[s](self, ...) end end
  function w:RegisterEvent(e) events[e] = self end
  function w:SetText(t) self.text = t == nil and "" or tostring(t) end
  function w:GetText() return self.text end
  function w:SetTexture(t) self.texture = t end
  function w:SetColorTexture(r, g, b, a) self.colour = { r, g, b, a } end
  function w:SetTexCoord(...) self.coords = { ... } end
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:Show() self.shown = true; if self.scripts.OnShow then self.scripts.OnShow(self) end end
  function w:Hide() local was = self.shown; self.shown = false; if was and self.scripts.OnHide then self.scripts.OnHide(self) end end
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
  function w:SetSize(x, y) self.width, self.height = x, y end
  function w:SetWidth(x) self.width = x end
  function w:SetHeight(y) self.height = y end
  function w:EnableMouse(v) self.mouse = not not v end
  function w:SetMovable(v) self.movable = not not v end
  function w:CreateFontString(n) return widget("FontString", n, self) end
  function w:CreateTexture(n) return widget("Texture", n, self) end
  function w:SetEnabled(v) self.enabled = not not v end
  function w:IsEnabled() return self.enabled end
  function w:SetPoint(point, a, b, c, d)
    if type(a) == "number" then self.point = { point, nil, point, a, b } else self.point = { point, a, b, c, d } end
    local all = rawget(self, "points") or {}
    all[point] = self.point
    self.points = all
  end
  function w:ClearAllPoints() self.point = nil; self.points = nil end
  function w:GetPoint() local p = self.point or { "CENTER", nil, "CENTER", 0, 0 }; return p[1], p[2], p[3], p[4], p[5] end
  function w:StartMoving() must(rawget(self, "movable") == true, "moved a frame that wasn't made movable"); self.moving = true end
  function w:StopMovingOrSizing() self.moving = false end
  function w:Click(button)
    if not self.enabled or not self:IsVisible() then return end
    if self.kind == "CheckButton" then self.checked = not self.checked end
    if self.scripts.OnClick then self.scripts.OnClick(self, button or "LeftButton") end
  end
  -- The player presses and lets go of a mouse button over a frame.
  function w:Mouse(button)
    if not (self.mouse and self:IsVisible()) then return end
    if self.scripts.OnMouseUp then self.scripts.OnMouseUp(self, button or "LeftButton") end
  end
  -- The player drags the frame somewhere and lets go.
  function w:Drag(point, x, y)
    if not (self.mouse and self:IsVisible()) then return end
    if self.scripts.OnDragStart then self.scripts.OnDragStart(self) end
    if self.moving then self.point = { point, nil, point, x, y } end
    if self.scripts.OnDragStop then self.scripts.OnDragStop(self) end
  end
  -- A text box: the player types, then presses Enter or clicks away.
  function w:SetFocus() self.focus = true end
  function w:HasFocus() return self.focus end
  function w:ClearFocus() local was = self.focus; self.focus = false; if was and self.scripts.OnEditFocusLost then self.scripts.OnEditFocusLost(self) end end
  function w:Type(t)
    assert(self.kind == "EditBox", "typing into something that isn't a text box")
    self.focus, self.text = true, t
  end
  function w:Enter() if self.scripts.OnEnterPressed then self.scripts.OnEnterPressed(self) end end
  function w:Away() self:ClearFocus() end
  function w:Wheel(d) if self.scripts.OnMouseWheel then self.scripts.OnMouseWheel(self, d) end end
  return w
end
function CreateFrame(kind, name, parent, template)
  local w = widget(kind, name, parent, template)
  if name then _G[name] = w end
  return w
end
UIParent = widget("Frame", "UIParent")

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
-- Load the addon's file, as the game does before anything else.
function loadFile(saved, char)
  PantryDB, PantryCharDB = saved, char
  events, timers, categories, opened = {}, {}, {}, nil
  assert(loadstring(ADDON_SRC, "Pantry.lua"))("Pantry")
end
function login(saved, char)
  loadFile(saved, char)
  fire("ADDON_LOADED", "Pantry")
  fire("PLAYER_LOGIN")
  fire("PLAYER_ENTERING_WORLD", true, false)
  out = {}
end
-- /reload: the saved settings come back, and the world is entered again.
function reload()
  local saved, char = PantryDB, PantryCharDB
  PantryNotice = nil
  loadFile(saved, char)
  fire("ADDON_LOADED", "Pantry")
  fire("PLAYER_LOGIN")
  fire("PLAYER_ENTERING_WORLD", false, true)
end
-- Log in with a list: keeping(17029, 20, 17032, 5).
function keeping(...)
  local items, a = {}, { ... }
  for i = 1, #a, 2 do items[#items + 1] = { id = a[i], keep = a[i + 1] } end
  login(nil, { items = items })
end
function plain(s) return (s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|H.-|h", ""):gsub("|h", "")) end
function cmd(s) out = {}; SlashCmdList.PANTRY(s); return printed() end
-- What was said since the last look, which is then forgotten.
function printed() local s = plain(table.concat(out, "\n")); out = {}; return s end
function ok(c, m) if not c then error("FAIL: " .. tostring(m), 2) end end
function list(t) return table.concat(t, " | ") end
function bought() local s = list(buys); buys = {}; return s end
-- You walk into an inn or a city, or out of one.
function rest(v) resting = v; fire("PLAYER_UPDATE_RESTING") end
-- The notice on screen, in words: "Running low | Sacred Candle 3 of 20", or "" when it isn't there.
function card()
  local c = PantryNotice
  if not (c and c.shown) then return "" end
  local t = { plain(c.title:GetText()) }
  for _, r in ipairs(c.rows) do
    if r.text.shown then
      ok(r.icon.shown and r.edge.shown, "a line on the notice without its picture")
      t[#t + 1] = plain(r.text:GetText())
    else
      ok(not r.icon.shown and not r.edge.shown, "a picture on the notice without its line")
    end
  end
  if c.more.shown then t[#t + 1] = plain(c.more:GetText()) end
  return list(t)
end
-- The settings page, opened.
function page()
  local p = categories[1].frame
  p:Hide()
  p:Show()
  return p
end
-- Its list, in words: "Sacred Candle have 3 keep 20".
function rows()
  local p, t = categories[1].frame, {}
  for _, r in ipairs(p.rows) do
    if r.frame.shown then t[#t + 1] = plain(r.name:GetText()) .. " " .. r.have:GetText() .. " keep " .. r.keep:GetText() end
  end
  return list(t)
end
'''

SCENARIOS = {
# ---- loading and commands ----------------------------------------------------------------
"a fresh start has its settings and an empty list": r'''
  login()
  ok(PantryDB.debug == false and PantryDB.buy == true and PantryDB.tell == true and PantryDB.pct == 100, "the switches")
  ok(PantryDB.limit == 0 and PantryDB.floor == 0, "no spending guards to start with")
  ok(type(PantryDB.at) == "table" and #PantryDB.at == 3, "where the notice goes")
  ok(type(PantryCharDB.items) == "table" and #PantryCharDB.items == 0, "an empty list")
  ok(printed() == "", "nothing said at login: " .. printed())
''',
"saved settings that make no sense are put right, and good ones kept": r'''
  login({ debug = "yes", buy = 0, tell = false, pct = 250, limit = -3, floor = "lots", at = { "TOP" } },
        { items = { { id = 17029, keep = 20 }, { id = "x", keep = 5 }, { id = 17032 }, { id = 17029, keep = 99 }, 7, { id = 17031, keep = 99999 }, { id = 17026, keep = 2.5 } } })
  ok(PantryDB.debug == false and PantryDB.buy == true and PantryDB.tell == false, "switches")
  ok(PantryDB.pct == 100 and PantryDB.limit == 0 and PantryDB.floor == 0 and #PantryDB.at == 3, PantryDB.pct .. " " .. PantryDB.limit)
  local t = {}
  for _, it in ipairs(PantryCharDB.items) do t[#t + 1] = it.id .. "=" .. it.keep end
  ok(list(t) == "17029=20 | 17031=9999 | 17026=2", list(t))
  login({ debug = true, buy = false, tell = true, pct = 40, limit = 3, floor = 12, at = { "LEFT", 30, -20 } })
  ok(PantryDB.debug == true and PantryDB.buy == false and PantryDB.pct == 40 and PantryDB.limit == 3 and PantryDB.floor == 12, "kept")
  ok(PantryDB.at[1] == "LEFT" and PantryDB.at[2] == 30 and PantryDB.at[3] == -20, "kept")
''',
"/pantry help lists every command, and an unknown word says so": r'''
  login()
  local help = cmd("help")
  for _, word in ipairs({ "/pantry:", "add", "remove", "list", "check", "move", "debug", "help" }) do
    ok(help:find(word, 1, true), "help doesn't mention " .. word .. ": " .. help)
  end
  ok(cmd("frobnicate") == "Pantry: no command called frobnicate. Type /pantry help for commands.", cmd("frobnicate"))
  ok(cmd("HELP") == help, "capitals don't matter")
''',
"if loading didn't finish the command says so": r'''
  loadFile()
  ok(cmd("") == "Pantry: didn't finish loading. Try /reload, and check for errors.", cmd(""))
  ok(cmd("list") == "Pantry: didn't finish loading. Try /reload, and check for errors.", cmd("list"))
''',
"debug is one saved switch, said once at login": r'''
  login()
  ok(cmd("debug") == "Pantry: debug is on." and PantryDB.debug == true, "switched on and saved")
  ok(page().debug:GetChecked() == true, "the box on the settings page agrees")
  cmd("debug")
  ok(categories[1].frame.debug:GetChecked() == false, "also while the page is open")
  cmd("debug")
  reload()
  ok(printed() == "Pantry: debug is on. /pantry debug or the settings page switches it off.", printed())
  page().debug:Click()
  ok(PantryDB.debug == false and printed() == "Pantry: debug is off.", "the box switches it off")
  ok(cmd("debug") == "Pantry: debug is on." and page().debug:GetChecked() == true, "and the command switches the box")
''',
"/pantry opens the settings, but not in a fight": r'''
  login()
  ok(cmd("") == "" and opened == 77, "opened: " .. tostring(opened))
  opened, fighting = nil, true
  ok(cmd("") == "Pantry: the settings can't be opened in a fight. Try again after it.", cmd(""))
  ok(opened == nil, "left alone")
''',
"an item is added with a number, changed, listed and removed": r'''
  login()
  ok(cmd("add " .. link(17029) .. " 40") == "Pantry: keeping 40 Sacred Candle.", cmd("list"))
  have(17029, 3)
  ok(cmd("add 17032 5") == "Pantry: keeping 5 Rune of Portals.", "a bare item number works too")
  ok(cmd("list") == "Pantry: Sacred Candle: 3 of 40\nPantry: Rune of Portals: 0 of 5", cmd("list"))
  ok(cmd("add " .. link(17029) .. " 20") == "Pantry: keeping 20 Sacred Candle.", "again changes the number")
  ok(#PantryCharDB.items == 2 and PantryCharDB.items[1].id == 17029 and PantryCharDB.items[1].keep == 20, "and it keeps its place")
  ok(cmd("remove " .. link(17029)) == "Pantry: Sacred Candle is off the list.", cmd("list"))
  ok(cmd("remove " .. link(17029)) == "Pantry: Sacred Candle isn't on the list.", "twice")
  ok(cmd("list") == "Pantry: Rune of Portals: 0 of 5", cmd("list"))
  cmd("remove 17032")
  ok(cmd("list") == "Pantry: nothing on the list. /pantry add or the settings page puts an item on it.", cmd("list"))
''',
"an item added without a number is kept by the stack": r'''
  login()
  ok(cmd("add " .. link(2515)) == "Pantry: keeping 200 Sharp Arrow.", "a stack of arrows")
  ok(cmd("add " .. link(4500)) == "Pantry: keeping 1 Traveler's Backpack.", "one of what doesn't stack")
  unloaded[17026] = true
  ok(cmd("add 17026") == "Pantry: keeping 20 item 17026.", "twenty when the game doesn't know the item yet")
''',
"what isn't an item or a sensible number is refused": r'''
  login()
  ok(cmd("add") == "Pantry: type /pantry add, shift-click an item into the chat line, then how many to keep.", cmd("add"))
  ok(cmd("add candles 20") == "Pantry: type /pantry add, shift-click an item into the chat line, then how many to keep.", cmd("add candles 20"))
  ok(cmd("add " .. link(17029) .. " 10000") == "Pantry: the number to keep goes from 0 to 9999.", "too many")
  ok(cmd("add " .. link(17029) .. " -4") == "Pantry: the number to keep goes from 0 to 9999.", "below nothing")
  ok(cmd("add " .. link(17029) .. " lots") == "Pantry: the number to keep goes from 0 to 9999.", "not a number")
  ok(cmd("remove") == "Pantry: type /pantry remove and shift-click the item into the chat line.", cmd("remove"))
  ok(#PantryCharDB.items == 0, "nothing was added")
''',
"the list holds fifty items": r'''
  login()
  for i = 1, 50 do cmd("add " .. (9000 + i) .. " 5") end
  ok(#PantryCharDB.items == 50, #PantryCharDB.items)
  ok(cmd("add 9051 5") == "Pantry: the list is full (50 items). Take one off first.", cmd("add 9051 5"))
  ok(cmd("add 9050 9") == "Pantry: keeping 9 Thing 50.", "one that is on it can still be changed")
''',
"an item the game hasn't loaded gets its name when it arrives": r'''
  unloaded[17029] = true
  keeping(17029, 20)
  ok(asked[1] == 17029, "the game is asked for it at login")
  ok(cmd("list") == "Pantry: item 17029: 0 of 20", cmd("list"))
  arrive(17029)
  ok(cmd("list") == "Pantry: Sacred Candle: 0 of 20", cmd("list"))
''',

# ---- buying ----------------------------------------------------------------------------
"what is short is bought when a merchant opens": r'''
  keeping(17029, 20, 17032, 5, 17026, 10)
  have(17029, 3)
  visit(wares({ id = 4500, price = 25000 }, CANDLE, { id = 17031, price = 50 }, PORTAL))
  ok(bought() == "17 Sacred Candle | 5 Rune of Portals", bought())
  ok(printed() == "Pantry: bought 17 Sacred Candle and 5 Rune of Portals for 28s 50c.", printed())
  ok(money == 100000 - 2850 and bag[17029] == 20 and bag[17032] == 5, "paid: " .. money)
  leave()
  visit(wares(CANDLE, PORTAL))
  ok(bought() == "" and printed() == "", "nothing short the next time, so nothing bought or said")
''',
"one thing bought, and three": r'''
  keeping(17029, 20, 17032, 5, 17031, 2)
  visit(wares(CANDLE))
  ok(printed() == "Pantry: bought 20 Sacred Candle for 30s.", printed())
  leave()
  have(17029, 19)
  visit(wares(CANDLE, PORTAL, { id = 17031, price = 12345 }))
  ok(printed() == "Pantry: bought 1 Sacred Candle, 5 Rune of Portals and 2 Rune of Teleportation for 2g 51s 40c.", printed())
''',
"more than the merchant sells at once is bought in several goes": r'''
  keeping(17029, 90)
  visit(wares(CANDLE))
  ok(bought() == "20 Sacred Candle | 20 Sacred Candle | 20 Sacred Candle | 20 Sacred Candle | 10 Sacred Candle", bought())
  ok(printed() == "Pantry: bought 90 Sacred Candle for 1g 35s.", printed())
''',
"what is sold in bundles is bought a bundle at a time, enough to reach the number": r'''
  keeping(1179, 20, 2515, 1000)
  have(1179, 3); have(2515, 1000)
  visit(wares({ id = 1179, price = 125, bundle = 5 }, { id = 2515, price = 50, bundle = 200 }))
  ok(bought() == "5 Ice Cold Milk | 5 Ice Cold Milk | 5 Ice Cold Milk | 5 Ice Cold Milk", "17 short, in fives: " .. bought())
  ok(printed() == "Pantry: bought 20 Ice Cold Milk for 5s.", printed())
  leave()
  have(2515, 999)
  visit(wares({ id = 2515, price = 50, bundle = 200 }))
  ok(bought() == "200 Sharp Arrow" and bag[2515] == 1199, "one short buys one bundle: " .. bought())
''',
"holding Shift while the merchant opens buys nothing": r'''
  keeping(17029, 20)
  visit(wares(CANDLE), true)
  ok(bought() == "" and printed() == "", bought() .. printed())
  leave()
  visit(wares(CANDLE))
  ok(bought() == "20 Sacred Candle", "and without Shift it does: " .. bought())
''',
"buying can be switched off": r'''
  keeping(17029, 20)
  page().buy:Click()
  ok(PantryDB.buy == false, "saved")
  visit(wares(CANDLE))
  ok(bought() == "" and printed() == "", bought() .. printed())
  leave()
  page().buy:Click()
  visit(wares(CANDLE))
  ok(bought() == "20 Sacred Candle", bought())
''',
"an item kept at none is never bought": r'''
  keeping(17029, 0)
  visit(wares(CANDLE))
  ok(bought() == "" and printed() == "", bought() .. printed())
''',
"a spending limit stops the buying, and what was left out is said": r'''
  login({ limit = 1 }, { items = { { id = 17029, keep = 40 }, { id = 17032, keep = 100 }, { id = 17031, keep = 1 } } })
  visit(wares(CANDLE, PORTAL, { id = 17031, price = 100 }))
  ok(bought() == "20 Sacred Candle | 20 Sacred Candle | 20 Rune of Portals | 20 Rune of Portals | 20 Rune of Portals | 6 Rune of Portals", bought())
  ok(printed() == "Pantry: bought 40 Sacred Candle and 66 Rune of Portals for 99s 60c.\nPantry: left out 34 Rune of Portals and 1 Rune of Teleportation (over your spending limit of 1g).", printed())
  ok(money == 100000 - 9960, money)
''',
"gold you want to keep isn't spent": r'''
  login({ floor = 9 }, { items = { { id = 17029, keep = 100 } } })
  money = 95000
  visit(wares(CANDLE))
  ok(bought() == "20 Sacred Candle | 13 Sacred Candle" and money == 95000 - 33 * 150, bought())
  ok(printed() == "Pantry: bought 33 Sacred Candle for 49s 50c.\nPantry: left out 67 Sacred Candle (you keep 9g).", printed())
  leave()
  money = 80000
  visit(wares(CANDLE))
  ok(bought() == "" and printed() == "Pantry: left out 67 Sacred Candle (you keep 9g).", "below what you keep nothing is bought: " .. printed())
''',
"with too little money it buys what it can": r'''
  keeping(17029, 20, 17032, 5)
  money = 1000
  visit(wares(CANDLE, PORTAL))
  ok(bought() == "6 Sacred Candle | 1 Rune of Portals" and money == 40, bought())
  ok(printed() == "Pantry: bought 6 Sacred Candle and 1 Rune of Portals for 9s 60c.\nPantry: left out 14 Sacred Candle and 4 Rune of Portals (not enough money).", printed())
''',
"a bundle is never half bought": r'''
  keeping(1179, 20)
  money = 300
  visit(wares({ id = 1179, price = 125, bundle = 5 }))
  ok(bought() == "5 Ice Cold Milk | 5 Ice Cold Milk" and money == 50, bought())
  ok(printed() == "Pantry: bought 10 Ice Cold Milk for 2s 50c.\nPantry: left out 10 Ice Cold Milk (not enough money).", printed())
''',
"it buys no more than the bags have room for": r'''
  keeping(17029, 100, 5565, 10)
  free, quiver = 2, 10
  visit(wares(CANDLE, { id = 5565, price = 10 }))
  ok(bought() == "20 Sacred Candle | 20 Sacred Candle", "two empty slots, and the quiver doesn't count: " .. bought())
  ok(printed() == "Pantry: bought 40 Sacred Candle for 60s.\nPantry: left out 60 Sacred Candle and 10 Infernal Stone (your bags are full).", printed())
''',
"room is counted by how many of an item fit in a slot": r'''
  keeping(5565, 12, 17029, 20)
  free = 3
  visit(wares({ id = 5565, price = 10 }, CANDLE))
  ok(bought() == "12 Infernal Stone", "twelve stones in fives fill three slots: " .. bought())
  ok(printed() == "Pantry: bought 12 Infernal Stone for 1s 20c.\nPantry: left out 20 Sacred Candle (your bags are full).", printed())
''',
"a merchant with only a few left sells what they have": r'''
  keeping(17029, 20)
  visit(wares({ id = 17029, price = 150, available = 3 }))
  ok(bought() == "3 Sacred Candle", bought())
  ok(printed() == "Pantry: bought 3 Sacred Candle for 4s 50c.\nPantry: left out 17 Sacred Candle (the merchant has no more).", printed())
  leave()
  visit(wares({ id = 17029, price = 150, available = 0 }))
  ok(bought() == "" and printed() == "Pantry: left out 17 Sacred Candle (the merchant has no more).", printed())
''',
"what isn't sold for money, or can't be bought, is left alone": r'''
  keeping(17029, 20, 17032, 5, 17031, 5)
  visit(wares({ id = 17029, price = 150, extended = true }, { id = 17032, price = 60, purchasable = false }, { id = 17031, price = 0 }))
  ok(bought() == "" and printed() == "", bought() .. printed())
''',
"a merchant window that opens twice doesn't buy twice": r'''
  keeping(17029, 20)
  lag = true
  visit(wares(CANDLE))
  fire("MERCHANT_SHOW")
  ok(bought() == "20 Sacred Candle", "what was bought hasn't reached the bags yet: " .. bought())
  settle()
  leave()
  advance(5)
  have(17029, 15)
  visit(wares(CANDLE))
  ok(bought() == "5 Sacred Candle", "a later visit buys again: " .. bought())
''',
"on Forever a merchant's wares are read the new way": r'''
  forever()
  keeping(17029, 20, 1179, 10)
  have(17029, 3)
  visit(wares(CANDLE, { id = 1179, price = 125, bundle = 5 }))
  ok(bought() == "17 Sacred Candle | 5 Ice Cold Milk | 5 Ice Cold Milk", bought())
  ok(printed() == "Pantry: bought 17 Sacred Candle and 10 Ice Cold Milk for 28s.", printed())
''',
"money is said in gold, silver and copper, leaving out what is nought": r'''
  keeping(17029, 1)
  money = 10000000
  for price, words in pairs({ [10203] = "1g 2s 3c", [20000] = "2g", [500] = "5s", [7] = "7c", [10007] = "1g 7c", [123456] = "12g 34s 56c" }) do
    bag[17029] = 0
    visit(wares({ id = 17029, price = price }))
    ok(printed() == "Pantry: bought 1 Sacred Candle for " .. words .. ".", printed())
    leave()
    advance(5)
  end
''',
"debug says what it sees at a merchant": r'''
  login({ debug = true }, { items = { { id = 17029, keep = 20 }, { id = 17032, keep = 5 } } })
  printed()
  have(17029, 3)
  visit(wares(CANDLE, { id = 1179, price = 125, bundle = 5 }))
  local said = printed()
  ok(said:find("Sacred Candle: place 1, 1s 50c for 1, up to 20 at once, no end to them; you have 3 of 20, buying 17", 1, true), said)
  ok(said:find("Rune of Portals: not sold here", 1, true), said)
  leave()
  visit(wares(CANDLE), true)
  ok(printed():find("Shift is held: not buying", 1, true), "and why it didn't buy")
''',

# ---- the notice in town ------------------------------------------------------------------
"walking into town with something low shows the notice and says it in chat": r'''
  keeping(17029, 20, 17032, 5, 17026, 10)
  have(17029, 3); have(17026, 10)
  ok(card() == "", "nothing to start with")
  rest(true)
  ok(card() == "Running low | Sacred Candle 3 of 20 | Rune of Portals 0 of 5", card())
  ok(printed() == "Pantry: running low: Sacred Candle 3 of 20, Rune of Portals 0 of 5.", printed())
''',
"nothing low, nothing said": r'''
  keeping(17029, 20)
  have(17029, 20)
  rest(true)
  ok(card() == "" and printed() == "", card() .. printed())
  login()
  rest(true)
  ok(card() == "" and printed() == "", "an empty list: " .. card() .. printed())
''',
"it tells once each time you come into town": r'''
  keeping(17029, 20)
  rest(true)
  ok(printed() == "Pantry: running low: Sacred Candle 0 of 20.", "the first time")
  fire("PLAYER_UPDATE_RESTING")
  ok(printed() == "", "still in town: not again")
  rest(false)
  ok(printed() == "", "nothing on leaving")
  rest(true)
  ok(printed() == "Pantry: running low: Sacred Candle 0 of 20.", "and again on coming back")
''',
"low is a share of what you keep, set once for every item": r'''
  login({ pct = 50 }, { items = { { id = 17029, keep = 20 }, { id = 17032, keep = 5 } } })
  have(17029, 10); have(17032, 3)
  rest(true)
  ok(card() == "" and printed() == "", "half or more isn't low: " .. card())
  rest(false)
  have(17029, 9); have(17032, 2)
  rest(true)
  ok(card() == "Running low | Sacred Candle 9 of 20 | Rune of Portals 2 of 5", card())
  PantryDB.pct = 0
  rest(false); printed()
  have(17029, 0)
  rest(true)
  ok(printed() == "", "at nought it never tells")
''',
"an item kept at none is never low": r'''
  keeping(17029, 0)
  rest(true)
  ok(card() == "" and printed() == "", card())
''',
"telling can be switched off": r'''
  keeping(17029, 20)
  page().tell:Click()
  ok(PantryDB.tell == false, "saved")
  rest(true)
  ok(card() == "" and printed() == "", card() .. printed())
''',
"logging in at an inn tells after a moment, and a reload doesn't": r'''
  resting = true
  keeping(17029, 20)
  ok(card() == "" and printed() == "", "not at once: the bags may not be read yet")
  advance(6)
  ok(card() == "Running low | Sacred Candle 0 of 20", card())
  printed()
  PantryNotice:Hide()
  reload()
  advance(10)
  ok(card() == "" and printed() == "", "a reload isn't an arrival: " .. printed())
  rest(false); rest(true)
  ok(printed() == "Pantry: running low: Sacred Candle 0 of 20.", "but walking out and in is")
''',
"arriving in town through a loading screen tells too": r'''
  keeping(17029, 20)
  resting = true
  fire("PLAYER_ENTERING_WORLD", false, false)
  ok(printed() == "Pantry: running low: Sacred Candle 0 of 20.", "hearthed to an inn")
  fire("PLAYER_UPDATE_RESTING")
  ok(printed() == "", "and the game saying so afterwards doesn't tell twice")
  fire("PLAYER_ENTERING_WORLD", false, false)
  ok(printed() == "", "a loading screen inside town doesn't either")
''',
"the notice goes by itself, or with a click": r'''
  keeping(17029, 20)
  rest(true)
  advance(9)
  ok(card() ~= "", "still there after nine seconds")
  advance(2)
  ok(card() == "", "gone after ten")
  rest(false); rest(true)
  PantryNotice:Mouse("LeftButton")
  ok(card() == "", "a click sends it away")
  rest(false); rest(true)
  advance(6)
  rest(false); rest(true)
  advance(6)
  ok(card() ~= "", "shown again, it gets its full time")
  advance(5)
  ok(card() == "", card())
''',
"the notice holds six items and counts the rest": r'''
  local a = {}
  for i = 1, 8 do a[#a + 1] = 9000 + i; a[#a + 1] = 5 end
  keeping(unpack(a))
  rest(true)
  ok(card() == "Running low | Thing 01 0 of 5 | Thing 02 0 of 5 | Thing 03 0 of 5 | Thing 04 0 of 5 | Thing 05 0 of 5 | Thing 06 0 of 5 | and 2 more", card())
  local said = printed()
  ok(said:find("Thing 08 0 of 5.", 1, true), "chat names them all: " .. said)
  have(9001, 5); have(9002, 5); have(9003, 5)
  rest(false); rest(true)
  ok(card() == "Running low | Thing 04 0 of 5 | Thing 05 0 of 5 | Thing 06 0 of 5 | Thing 07 0 of 5 | Thing 08 0 of 5", "and the spare lines go: " .. card())
''',
"/pantry check shows the notice now": r'''
  keeping(17029, 20)
  ok(cmd("check") == "Pantry: running low: Sacred Candle 0 of 20." and card() == "Running low | Sacred Candle 0 of 20", card())
  PantryDB.tell = false
  PantryNotice:Hide()
  ok(cmd("check") == "Pantry: running low: Sacred Candle 0 of 20." and card() ~= "", "asked for, it shows even with telling off")
  have(17029, 20)
  ok(cmd("check") == "Pantry: nothing is running low." and card() == "", "nothing low takes it away: " .. card())
''',
"the notice is a dark card with a gold stripe, where it was left": r'''
  login({ at = { "TOPLEFT", 40, -90 } }, { items = { { id = 17029, keep = 20 }, { id = 17032, keep = 5 } } })
  rest(true)
  local c = PantryNotice
  ok(c.point[1] == "TOPLEFT" and c.point[2] == UIParent and c.point[4] == 40 and c.point[5] == -90, "where it was saved")
  local back, stripe = rawget(c.back, "colour"), rawget(c.stripe, "colour")
  ok(back and back[1] < 0.15 and back[4] >= 0.7 and back[4] < 1, "dark and a little see-through")
  ok(stripe and stripe[1] > 0.8 and stripe[2] > 0.6 and stripe[3] < 0.3 and stripe[4] == 1 and c.stripe.width == 3, "a gold stripe")
  ok(c.height == 6 + 14 + 2 * 18, "a title and two lines high: " .. tostring(c.height))
  ok(c.rows[1].icon.texture == "icon:Sacred Candle" and c.rows[2].icon.texture == "icon:Rune of Portals", "each line has its picture")
  local t = rawget(c.rows[1].icon, "coords")
  ok(t and t[1] > 0.05 and t[1] < 0.12, "trimmed like Shipshape's icons")
''',
"the notice is moved with /pantry move, and stays put": r'''
  keeping(17029, 20)
  rest(true); printed()
  local c = PantryNotice
  c:Drag("CENTER", 5, 5)
  ok(c.moving == false and c.point[1] ~= "CENTER" and PantryDB.at[1] ~= "CENTER", "it can't be dragged unless you asked to move it")
  ok(cmd("move") == "Pantry: drag the notice where you want it, then right-click it or type /pantry move again.", "what moving says")
  ok(card() == "Drag me, then right-click | Sacred Candle 0 of 20", card())
  advance(30)
  ok(card() ~= "", "it stays while it is being moved")
  c:Mouse("LeftButton")
  ok(card() ~= "", "and a left click doesn't send it away")
  c:Drag("CENTER", 120, -40)
  ok(PantryDB.at[1] == "CENTER" and PantryDB.at[2] == 120 and PantryDB.at[3] == -40, "the new place is saved")
  c:Mouse("RightButton")
  ok(card() == "" and printed() == "Pantry: the notice stays there.", "a right-click ends it: " .. card())
  cmd("move")
  ok(cmd("move") == "Pantry: the notice stays there." and card() == "", "and so does the command")
  reload()
  rest(false); rest(true)
  ok(PantryNotice.point[1] == "CENTER" and PantryNotice.point[4] == 120, "after a reload it comes up there")
''',
"moving the notice with nothing low shows a line to drag": r'''
  login()
  cmd("move")
  ok(card() == "Drag me, then right-click | Nothing is low right now", card())
''',
"moving from the settings page ends when the page closes": r'''
  keeping(17029, 20)
  local p = page()
  p.move:Click()
  ok(card() == "Drag me, then right-click | Sacred Candle 0 of 20", card())
  p:Hide()
  ok(card() == "", "closing the settings ends the move: " .. card())
  PantryNotice:Drag("CENTER", 1, 1)
  ok(PantryDB.at[1] ~= "CENTER", "and it can't be dragged any more")
''',
"debug says what the game reports about resting": r'''
  login({ debug = true }, { items = { { id = 17029, keep = 20 } } })
  printed()
  rest(true)
  ok(printed():find("resting: true (was false)", 1, true), "on arriving")
''',

# ---- the settings page -------------------------------------------------------------------
"the settings page shows the switches and numbers, and changes them": r'''
  login({ buy = false, pct = 40, limit = 3, floor = 12 })
  ok(categories[1].name == "Pantry" and categories[1].registered, "under Options > AddOns")
  local p = page()
  ok(p.buy:GetChecked() == false and p.tell:GetChecked() == true and p.debug:GetChecked() == false, "the boxes")
  ok(p.pct:GetText() == "40" and p.limit:GetText() == "3" and p.floor:GetText() == "12", "the numbers")
  p.pct:Type("75"); p.pct:Enter()
  p.limit:Type("10"); p.limit:Enter()
  p.floor:Type("2"); p.floor:Away()
  ok(PantryDB.pct == 75 and PantryDB.limit == 10 and PantryDB.floor == 2, "saved on Enter or on clicking away")
  p.pct:Type("150"); p.pct:Enter()
  ok(PantryDB.pct == 100 and p.pct:GetText() == "100", "no more than a hundred percent: " .. p.pct:GetText())
  p.pct:Type("soon"); p.pct:Enter()
  ok(PantryDB.pct == 100 and p.pct:GetText() == "100", "nonsense puts the number back")
  p.limit:Type("-5"); p.limit:Enter()
  ok(PantryDB.limit == 0 and p.limit:GetText() == "0", "not below nought")
  p.floor:Type("2.7"); p.floor:Enter()
  ok(PantryDB.floor == 2 and p.floor:GetText() == "2", "whole gold only")
  p.limit:Type("7")
  have(17029, 1)
  ok(p.limit:GetText() == "7" and p.pct:GetText() == "100", "a box being typed in is left alone when the bags change")
  p.limit:Enter()
  ok(PantryDB.limit == 7, "and what was typed still counts")
''',
"the list on the settings page shows what you keep and have": r'''
  login()
  local p = page()
  ok(rows() == "" and p.empty.shown, "empty to start with, and it says so")
  cmd("add 17029 20"); cmd("add 17032 5")
  ok(rows() == "Sacred Candle have 0 keep 20 | Rune of Portals have 0 keep 5", "the page keeps up with the command: " .. rows())
  ok(not p.empty.shown and p.rows[1].icon.texture == "icon:Sacred Candle", "with pictures")
  have(17029, 7)
  ok(rows() == "Sacred Candle have 7 keep 20 | Rune of Portals have 0 keep 5", "and with the bags: " .. rows())
  p.rows[1].keep:Type("40"); p.rows[1].keep:Enter()
  ok(PantryCharDB.items[1].keep == 40 and rows():find("Sacred Candle have 7 keep 40", 1, true), rows())
  p.rows[2].keep:Type("many"); p.rows[2].keep:Away()
  ok(PantryCharDB.items[2].keep == 5 and p.rows[2].keep:GetText() == "5", "nonsense puts the number back")
  p.rows[2].keep:Type("123456"); p.rows[2].keep:Enter()
  ok(PantryCharDB.items[2].keep == 9999, "no more than 9999")
  p.rows[1].remove:Click()
  ok(rows() == "Rune of Portals have 0 keep 9999" and #PantryCharDB.items == 1, rows())
  printed()
''',
"an item is dropped on the settings page to add it": r'''
  login()
  local p = page()
  carry(2515)
  p.drop:Fire("OnReceiveDrag")
  ok(cursor == nil and rows() == "Sharp Arrow have 0 keep 200", rows())
  ok(printed() == "Pantry: keeping 200 Sharp Arrow.", printed())
  carry(17029)
  p.drop:Click()
  ok(rows() == "Sharp Arrow have 0 keep 200 | Sacred Candle have 0 keep 20", "a click with the item works too: " .. rows())
  printed()
  p.drop:Click()
  ok(printed() == "Pantry: pick up an item from your bags first, then click here with it.", printed())
  cursor = { "spell", 5 }
  p.drop:Click()
  ok(cursor ~= nil and #PantryCharDB.items == 2, "a spell on the mouse is left alone")
''',
"a long list is scrolled with the mouse wheel": r'''
  local a = {}
  for i = 1, 11 do a[#a + 1] = 9000 + i; a[#a + 1] = i end
  keeping(unpack(a))
  local p = page()
  ok(rows():find("^Thing 01 have 0 keep 1 | ") and rows():find("Thing 08 have 0 keep 8$") and p.range:GetText() == "1 to 8 of 11", rows() .. " / " .. p.range:GetText())
  p:Wheel(-1)
  ok(rows():find("^Thing 02 ") and p.range:GetText() == "2 to 9 of 11", p.range:GetText())
  for _ = 1, 9 do p:Wheel(-1) end
  ok(rows():find("^Thing 04 ") and rows():find("Thing 11 have 0 keep 11$") and p.range:GetText() == "4 to 11 of 11", "it stops at the end: " .. p.range:GetText())
  p.rows[8].keep:Type("50"); p.rows[8].keep:Enter()
  ok(PantryCharDB.items[11].keep == 50, "a row changes the item it shows")
  p.rows[8].remove:Click(); p.rows[8].remove:Click(); p.rows[8].remove:Click()
  ok(rows():find("^Thing 01 ") and p.range:GetText() == "1 to 8 of 8", "and the list moves up when it gets shorter: " .. p.range:GetText())
  ok(rows():find("Thing 08 have 0 keep 8$"), "the three that went were the last three: " .. rows())
  for _ = 1, 20 do p:Wheel(1) end
  ok(rows():find("^Thing 01 "), "and stops at the start")
''',
"a name that arrives while the page is open is filled in": r'''
  unloaded[17029] = true
  keeping(17029, 20)
  page()
  ok(rows() == "item 17029 have 0 keep 20", rows())
  arrive(17029)
  ok(rows() == "Sacred Candle have 0 keep 20", rows())
''',
"the page is only filled while it is open": r'''
  keeping(17029, 20)
  local p = page()
  p:Hide()
  have(17029, 9)
  ok(p.rows[1].have:GetText() == "have 0", "closed, it isn't touched: " .. p.rows[1].have:GetText())
  p:Show()
  ok(rows() == "Sacred Candle have 9 keep 20", "and opening it brings it up to date: " .. rows())
''',
"without the game's settings window everything else still works": r'''
  Settings = nil
  PantryDB, PantryCharDB = { debug = true }, { items = { { id = 17029, keep = 20 } } }
  reload()
  ok(printed():find("no settings page", 1, true), "debug says why")
  visit(wares(CANDLE))
  ok(bought() == "20 Sacred Candle", bought())
  ok(cmd(""):find("no settings page here", 1, true), cmd(""))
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
        L.execute('assert(#violations == 0, "the addon did something the game punishes or refuses: " .. table.concat(violations, "; "))')
        print("PASS", name)
    except Exception as e:
        failed += 1
        print("FAIL", name, "->", str(e).splitlines()[0])
print("failed:", failed)
sys.exit(1 if failed else 0)

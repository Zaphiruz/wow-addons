"""Mock-game tests for Pantry. Usage: python run_tests.py <path to Pantry.lua>"""
import pathlib
import sys
from lupa import lua51

ADDON = open(sys.argv[1], encoding="utf-8").read()
ITEMS_LUA = (pathlib.Path(sys.argv[1]).parent / "PantryItems.lua").read_text(encoding="utf-8")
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
  [159] = { name = "Refreshing Spring Water", stack = 20 },
  [1179] = { name = "Ice Cold Milk", stack = 20, level = 5 },
  [1205] = { name = "Melon Juice", stack = 20, level = 15 },
  [1708] = { name = "Sweet Nectar", stack = 20, level = 25 },
  [1645] = { name = "Moonberry Juice", stack = 20, level = 35 },
  [8766] = { name = "Morning Glory Dew", stack = 20, level = 45 },
  [4540] = { name = "Tough Hunk of Bread", stack = 20 },
  [4541] = { name = "Freshly Baked Bread", stack = 20, level = 5 },
  [117] = { name = "Tough Jerky", stack = 20 },
  [2287] = { name = "Haunch of Meat", stack = 20, level = 5 },
  [2512] = { name = "Rough Arrow", stack = 200, family = 1 },
  [2515] = { name = "Sharp Arrow", stack = 200, level = 10, family = 1 },
  [3030] = { name = "Razor Arrow", stack = 200, level = 25, family = 1 },
  [11285] = { name = "Jagged Arrow", stack = 200, level = 40, family = 1 },
  [5565] = { name = "Infernal Stone", stack = 5 },
  [4500] = { name = "Traveler's Backpack", stack = 1 },
  [5349] = { name = "Conjured Muffin", stack = 20 },
  [1113] = { name = "Conjured Bread", stack = 20, level = 5 },
  [3770] = { name = "Mutton Chop", stack = 20, level = 15 },
  [2680] = { name = "Spiced Wolf Meat", stack = 20 },
  [724] = { name = "Goretusk Liver Pie", stack = 20, level = 5 },
  [1082] = { name = "Redridge Goulash", stack = 20, level = 10 },
  [6316] = { name = "Loch Frenzy Delight", stack = 20, level = 5 },
  [2136] = { name = "Conjured Purified Water", stack = 20, level = 15 },
  [2288] = { name = "Conjured Fresh Water", stack = 20, level = 5 },
  [249866] = { name = "Royal Tea", stack = 20, level = 5 },
  [5350] = { name = "Conjured Water", stack = 20 },
  [252031] = { name = "Crisp Spring Water", stack = 20 },
  [118] = { name = "Minor Healing Potion", stack = 5 },
  [858] = { name = "Lesser Healing Potion", stack = 5, level = 3 },
  [929] = { name = "Healing Potion", stack = 5, level = 12 },
  [2455] = { name = "Minor Mana Potion", stack = 5, level = 5 },
  [3385] = { name = "Lesser Mana Potion", stack = 5, level = 14 },
  [5512] = { name = "Minor Healthstone", stack = 1 },
  [19004] = { name = "Minor Healthstone", stack = 1 },
  [5511] = { name = "Lesser Healthstone", stack = 1, level = 12 },
  [1251] = { name = "Linen Bandage", stack = 20 },
  [2581] = { name = "Heavy Linen Bandage", stack = 20 },
  [3530] = { name = "Wool Bandage", stack = 20 },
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
  return it.name, link(id), 1, 1, it.level or 0, "Reagent", "Reagent", it.stack, "", "icon:" .. it.name
end
-- How many of an item you have. With `bank` the bank's are counted too,
-- open or not; the other three are things Pantry has no business counting.
-- vault is what is in the bank while a scenario hasn't packed any bags.
vault = {}
bankAnswer = nil  -- "none": this game gives no number when asked about the bank
local function count(x, bank, uses, reagents, account)
  must(bank == nil or type(bank) == "boolean", "GetItemCount: the bank is asked for with true or false")
  must(not uses and not reagents and not account, "counted charges, the reagent bank or the account's bank")
  local id = itemID(x)
  if bank and bankAnswer == "none" then return nil end
  if not slotsOf then return (bag[id] or 0) + (bank and (vault[id] or 0) or 0) end
  local n = 0
  for b, slots in pairs(slotsOf) do
    if bank or (b >= 0 and b <= 4) then
      for _, it in pairs(slots) do if it.id == id then n = n + it.n end end
    end
  end
  return n
end
-- Something goes into the bank, or out of it (with the bags unpacked).
function stash(id, n) vault[id] = n; fire("BAG_UPDATE_DELAYED") end
local function instant(x) local id = itemID(x); local it = ITEMS[id]; if it then return id, "Reagent", "Reagent", "", "icon:" .. it.name, 5, 0 end end
GetItemInfo, GetItemCount, GetItemInfoInstant = info, count, instant
-- Whether the game lets you use an item: a bandage asks for First Aid.
unusable, usableAsked = {}, {}
C_Item = {
  IsUsableItem = function(x)
    local id = itemID(x)
    table.insert(usableAsked, id)
    return not unusable[id], false
  end,
  DoesItemExistByID = function(x) return ITEMS[itemID(x)] ~= nil end,
  GetItemNameByID = function(x) return (info(x)) end,
  GetItemIconByID = function(x) local it = ITEMS[itemID(x)]; return it and ("icon:" .. it.name) end,
  RequestLoadItemDataByID = function(x) table.insert(asked, itemID(x)) end,
}
C_Container = {
  GetContainerNumFreeSlots = function(b)
    if slotsOf then
      local n = 0
      for s = 1, sizeOf[b] or 0 do if not slotsOf[b][s] then n = n + 1 end end
      return n, familyOf[b] or 0
    end
    if b == 0 then return free, 0 end
    if b == 1 then return quiver, 1 end
    return 0, 0
  end,
}
function GetMoney() return money end
level = 1        -- your character's level
function UnitLevel(unit) must(unit == "player", "asked for the level of " .. tostring(unit)); return level end
-- You gain a level. The game says the new one before UnitLevel knows it.
function levelUp(n) fire("PLAYER_LEVEL_UP", n); level = n end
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
  C_Item.GetItemFamily, GetItemFamily = GetItemFamily, nil
  -- The bank is tabs there, each a bag of its own, and there is an account bank beside the character's.
  local game = getmetatable(_G) and getmetatable(_G).__index
  for _, k in ipairs({ "BANK_CONTAINER", "NUM_BANKBAGSLOTS", "MAX_ACCOUNT_MACROS" }) do
    if game then game[k] = nil end
    rawset(_G, k, nil)
  end
  Constants = { MacroConsts = { MAX_ACCOUNT_MACROS = 120, MAX_CHARACTER_MACROS = 30 } }
  Enum = { BankType = { Character = 0, Account = 2 } }
  C_Bank = { FetchPurchasedBankTabIDs = function(kind)
    must(kind == Enum.BankType.Character, "looked in a bank that isn't this character's")
    return { 6, 7 }
  end }
end

-- Bag slots, for the bank. Until a scenario packs some, bags are only counts.
-- Bags 0 to 4 are carried. Classic Era's bank is container -1 (24 slots) and
-- the bags in its six bag slots, 5 to 10; Forever's is its bank tabs.
BANK_CONTAINER, NUM_BAG_SLOTS, NUM_BANKBAGSLOTS, NUM_BANKGENERIC_SLOTS = -1, 4, 6, 24
slotsOf, sizeOf, familyOf = nil, {}, {}
bankOpen = false
refuseMoves = false   -- the game takes the item off the mouse and moves nothing
slowGame = false      -- the game never lets go of the slots after a move: true, or "from" or "to" for one of them
lateBags = false      -- the game lets go of the slots before the stacks have changed
deadMouse = false     -- the game doesn't pick the item up, once
stickyMouse = false   -- the game doesn't put the item down: it stays on the mouse
moved = {}            -- every move the game made, in words
bit = { band = function(a, b)
  local r, p = 0, 1
  while a > 0 and b > 0 do
    if a % 2 == 1 and b % 2 == 1 then r = r + p end
    a, b, p = math.floor(a / 2), math.floor(b / 2), p * 2
  end
  return r
end }
function GetItemFamily(x) local it = ITEMS[itemID(x)]; return it and (it.family or 0) end
local function isBank(b) return b == -1 or b >= 5 end
-- pack({ [0] = 16, [-1] = 24 }): which bags there are and how many slots each
-- has; families says which only take one kind of thing ({ [1] = 1 }: a quiver).
function pack(layout, families)
  slotsOf, sizeOf, familyOf = {}, {}, families or {}
  for b, size in pairs(layout) do sizeOf[b], slotsOf[b] = size, {} end
end
function put(b, s, id, n) slotsOf[b][s] = { id = id, n = n } end
-- What is in a slot: "20 Sacred Candle", or "" when it is empty.
function at(b, s) local it = slotsOf[b][s]; return it and (it.n .. " " .. ITEMS[it.id].name) or "" end
local function total(id, bank)
  local n = 0
  for b, slots in pairs(slotsOf) do
    if isBank(b) == bank then
      for _, it in pairs(slots) do if it.id == id then n = n + it.n end end
    end
  end
  return n
end
function carried(id) return total(id, false) end
function banked(id) return total(id, true) end
local function slot(b, s)
  must(slotsOf, "used a bag slot before the scenario packed any")
  must(sizeOf[b] and type(s) == "number" and s >= 1 and s <= sizeOf[b], "no such slot: bag " .. tostring(b) .. " slot " .. tostring(s))
  must(bankOpen or not isBank(b), "reached into the bank with it closed")
  return slotsOf[b][s]
end
function C_Container.GetContainerNumSlots(b) return slotsOf and sizeOf[b] or 0 end
function C_Container.GetContainerItemInfo(b, s)
  must(not slotsOf or bankOpen or not isBank(b), "looked in the bank with it closed")
  local it = slotsOf and slotsOf[b] and slotsOf[b][s]
  if not it then return nil end
  return { itemID = it.id, stackCount = it.n, isLocked = it.locked == true, hyperlink = link(it.id), iconFileID = 1 }
end
local function lift(b, s, n)
  local here = slot(b, s)
  must(cursor == nil, "picked something up with the mouse already holding something")
  if not here then return end
  if deadMouse then deadMouse = false; return end
  must(not here.locked, "picked up from a slot the game still has locked")
  here.locked = true
  cursor = { "item", here.id, link(here.id), from = { b, s }, n = n or here.n }
end
function C_Container.SplitContainerItem(b, s, n)
  local here = slot(b, s)
  must(here and type(n) == "number" and n >= 1 and n < here.n and n == math.floor(n), "split off " .. tostring(n) .. " of a stack of " .. tostring(here and here.n))
  lift(b, s, n)
end
function C_Container.PickupContainerItem(b, s)
  if cursor == nil then return lift(b, s) end
  must(cursor.from, "used the mouse while the player was holding something")
  local here, c = slot(b, s), cursor
  if here then
    must(here.id == c[2], "put a stack down on a different item: they would swap places")
    must(not here.locked, "put down on a slot the game still has locked")
    must(here.n + c.n <= ITEMS[here.id].stack, "put down more than the stack has room for: nobody has seen what that does")
  else
    local family = familyOf[b] or 0
    must(family == 0 or bit.band(family, ITEMS[c[2]].family or 0) ~= 0, "put an item in a bag that doesn't take it")
  end
  if stickyMouse then return end
  cursor = nil
  local from = slotsOf[c.from[1]][c.from[2]]
  local refused, slow, late = refuseMoves, slowGame, lateBags
  if not refused then
    if here then here.locked = true end
    table.insert(moved, c.n .. " " .. ITEMS[c[2]].name .. (isBank(b) and " in" or " out"))
  end
  -- The game answers a moment later: the locks go, the stacks change and the bags are told.
  local keepFrom, keepTo = slow == true or slow == "from", slow == true or slow == "to"
  local function unlock()
    if not keepFrom then from.locked = nil end
    if here and not keepTo then here.locked = nil end
    if not keepFrom then fire("ITEM_LOCK_CHANGED", c.from[1], c.from[2]) end
    if not keepTo then fire("ITEM_LOCK_CHANGED", b, s) end
  end
  local function change()
    if not refused then
      from.n = from.n - c.n
      if here then here.n = here.n + c.n else here = { id = c[2], n = c.n, locked = keepTo or nil }; slotsOf[b][s] = here end
      if from.n == 0 and not keepFrom then slotsOf[c.from[1]][c.from[2]] = nil end
    end
    fire("BAG_UPDATE_DELAYED")
  end
  if late then
    table.insert(timers, { at = now + 0.1, fn = unlock })
    table.insert(timers, { at = now + 0.3, fn = change })
  else
    table.insert(timers, { at = now + 0.1, fn = function() change(); unlock() end })
  end
end
function ClearCursor()
  if cursor and cursor.from then slotsOf[cursor.from[1]][cursor.from[2]].locked = nil end
  cursor = nil
end
-- A character at the bank: one bag of 16 slots, the bank's own 24 slots and a bank bag of 12.
function atBank() pack({ [0] = 16, [-1] = 24, [5] = 12 }) end
-- The bank window opens, and the game is given time to do what was asked of it.
function openBank(held)
  shift, bankOpen = held or false, true
  fire("BANKFRAME_OPENED")
  advance(30)
end
function closeBank() bankOpen = false; fire("BANKFRAME_CLOSED") end
function moves() local s = list(moved); moved = {}; return s end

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
  function w:CreateFontString(n)
    local s = widget("FontString", n, self)
    local all = rawget(self, "strings") or {}
    all[#all + 1] = s
    self.strings = all
    return s
  end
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
Minimap = widget("Frame", "Minimap")
function Minimap:GetCenter() return 100, 100 end
function Minimap:GetWidth() return 140 end
function Minimap:GetEffectiveScale() return 1 end
cursorX, cursorY = 0, 0
function GetCursorPosition() return cursorX, cursorY end
GameTooltip = { lines = {}, shown = false }
function GameTooltip:SetOwner(owner, anchor) self.owner, self.lines = owner, {} end
function GameTooltip:SetText(t) self.lines = { t } end
function GameTooltip:AddLine(t) table.insert(self.lines, t) end
function GameTooltip:Show() self.shown = true end
function GameTooltip:Hide() self.shown = false; self.owner = nil end

-- The macro window's General tab: { name, icon, body } each. The game tells
-- of a change a moment later. loaded = false is the game before it has the
-- macros: it says there are none.
MAX_ACCOUNT_MACROS = 120
macros, macrosLoaded, macroCalls = {}, true, 0
local function changed()
  macroCalls = macroCalls + 1
  table.insert(timers, { at = now, fn = function() fire("UPDATE_MACROS") end })
end
function GetNumMacros() return macrosLoaded and #macros or 0, 0 end
function GetMacroInfo(i)
  local m = macrosLoaded and macros[i]
  if m then return m.name, m.icon, m.body end
end
function CreateMacro(name, icon, body, perCharacter)
  must(not fighting, "made a macro in a fight")
  must(macrosLoaded, "made a macro before the game had loaded them: it could be there twice")
  must(type(name) == "string" and #name >= 1 and #name <= 16, "a macro's name is 1 to 16 letters: " .. tostring(name))
  must(icon == "INV_MISC_QUESTIONMARK", "a macro whose picture doesn't follow what it uses: " .. tostring(icon))
  must(type(body) == "string" and #body <= 255, "a macro's text is at most 255 letters")
  must(not perCharacter, "made a macro for one character only")
  must(#macros < 120, "made a macro with no room for one")
  table.insert(macros, { name = name, icon = icon, body = body })
  changed()
  return #macros
end
function EditMacro(i, name, icon, body)
  must(not fighting, "changed a macro in a fight")
  must(macros[i], "changed a macro that isn't there")
  must(name == nil and icon == nil, "changed a macro's name or picture")
  must(type(body) == "string" and #body <= 255, "a macro's text is at most 255 letters")
  macros[i].body = body
  changed()
  return i
end
function DeleteMacro(i)
  must(not fighting, "removed a macro in a fight")
  must(macros[i], "removed a macro that isn't there")
  table.remove(macros, i)
  changed()
end
function PickupMacro(i)
  must(not fighting, "picked a macro up in a fight")
  must(macros[i], "picked up a macro that isn't there")
  cursor = { "macro", i }
end
-- The macro of that name: what it says, or nil when there is none.
function macro(name)
  for _, m in ipairs(macros) do if m.name == name then return m.body end end
end
function macroNames() local t = {} for _, m in ipairs(macros) do t[#t + 1] = m.name end return list(t) end
USE = "#showtooltip" .. string.char(10) .. "/use item:"

-- What the macros choose from. Scenarios use this short list unless they set another.
ITEMS_SRC = [[PantryItems = {
  classic = {
    food = "117:1:61;4540:1:61;5349:1:61:c;2287:5:244;1113:5:244:c;3770:15:552;2680:1:61:b;724:5:244:b;1082:10:552:b;6316:5:900:f",
    water = "159:1:151;5350:1:151:c;1179:5:437;2288:5:437:c;1205:15:835;249866:5:900:b",
    potion = "118:1:80;858:3:160;929:12:320",
    mana = "2455:5:160;3385:14:320",
    stone = "5512:1:100;19004:1:110;5511:12:250",
    bandage = "1251:1:66;2581:1:114;3530:1:161",
  },
  forever = {
    food = "117:1:73;2287:5:295",
    water = "159:1:191;252031:1:192",
    potion = "118:1:101",
    mana = "2455:5:160",
    stone = "5512:1:120",
    bandage = "1251:1:84",
  },
}]]

-- The buffs on you, and what the game answers about them. On Forever the
-- answer can be a value addons may not look at.
buffs, SECRET = {}, {}
hidden = false
issecretvalue = function(v) return v == SECRET end
spellNames = { [19705] = "Well Fed" }
C_Spell = { GetSpellName = function(id) return spellNames[id] end }
C_UnitAuras = { GetAuraDataByIndex = function(unit, i, filter)
  must(unit == "player" and filter == "HELPFUL", "looked at somebody else's buffs")
  local b = buffs[i]
  if not b then return nil end
  if hidden then return { name = SECRET, spellId = SECRET } end
  return { name = b[1], spellId = b[2] }
end }
-- Buffs come and go: buffed("Well Fed", 19705), or buffed() for none.
function buffed(name, id)
  buffs = { { "Mark of the Wild", 1126 } }
  if name then buffs[2] = { name, id or 19705 } end
  fire("UNIT_AURA", "player", {})
end

categories, opened = {}, nil
subpages = {}   -- the pages under Pantry's: title -> frame
Settings = {
  RegisterCanvasLayoutSubcategory = function(parent, frame, name)
    must(parent == categories[1], "a page under a category that isn't Pantry's")
    must(not parent.registered, "a page added after its category was handed to the game")
    must(not frame.shown, "a page is shown by the settings window, not before")
    subpages[name] = frame
    return { frame = frame, name = name }
  end,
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
  events, timers, categories, opened, subpages = {}, {}, {}, nil, {}
  PantryItems = nil
  if ITEMS_SRC then assert(loadstring(ITEMS_SRC, "PantryItems.lua"))() end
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
-- The settings page, opened. texts is every line of words on it.
function page()
  local p = categories[1].frame
  p:Hide()
  p:Show()
  p.texts = {}
  for _, s in ipairs(rawget(p, "strings") or {}) do p.texts[#p.texts + 1] = s:GetText() end
  return p
end
-- The Macros page, opened.
function macroPage()
  local p = subpages.Macros
  ok(p, "there is no Macros page")
  p:Hide()
  p:Show()
  return p
end
-- Tick or untick a macro's box on it.
function tick(key) macroPage().rows[key].tick:Click(); advance(0) end
-- The page in words: "Food [x] now: Tough Jerky, 5 | Water [ ]", with
-- "(icon)" where the macro's picture is there to drag.
function macroRows()
  local p, t = macroPage(), {}
  for _, key in ipairs({ "food", "water", "potion", "mana", "stone", "bandage" }) do
    local r = p.rows[key]
    local now = plain(r.now:GetText())
    t[#t + 1] = r.tick.label:GetText() .. (r.tick:GetChecked() == true and " [x]" or " [ ]") .. (r.icon.shown and " (icon)" or "")
      .. (now ~= "" and (" " .. now) or "")
  end
  return list(t)
end
-- Pantry's own window, opened.
function win()
  ok(PantryWindow, "there is no window")
  if not PantryWindow.shown then SlashCmdList.PANTRY("") end
  ok(PantryWindow.shown, "/pantry didn't open the window")
  return PantryWindow
end
-- Its list, in words: "Sacred Candle have 3 keep 20", with "[When low]",
-- "[Stock up]" or "[Never]" after an item that isn't always bought, "(not
-- moving up)" for one whose Move up box is there and unticked, and "from
-- bank" and "to bank" for the boxes that are ticked.
function rows()
  local w, t = PantryWindow, {}
  for _, r in ipairs(w.rows) do
    if r.frame.shown then
      local buy = r.buy:GetText()
      t[#t + 1] = plain(r.name:GetText()) .. " have " .. r.have:GetText() .. " keep " .. r.keep:GetText() .. (buy == "Always" and "" or " [" .. buy .. "]")
        .. ((r.up.shown and r.up:GetChecked() ~= true) and " (not moving up)" or "")
        .. (r.pull:GetChecked() == true and " from bank" or "") .. (r.push:GetChecked() == true and " to bank" or "")
    end
  end
  return list(t)
end
-- What the tooltip says with the mouse over a frame.
function tip(frame)
  frame.scripts.OnEnter(frame)
  ok(GameTooltip.shown, "no tooltip")
  local t = {}
  for _, l in ipairs(GameTooltip.lines) do t[#t + 1] = plain(l) end
  frame.scripts.OnLeave(frame)
  ok(not GameTooltip.shown, "the tooltip stays when the mouse leaves")
  return list(t)
end
'''

SCENARIOS = {
# ---- loading and commands ----------------------------------------------------------------
"a fresh start has its settings and an empty list": r'''
  login()
  ok(PantryDB.debug == false and PantryDB.tell == true and PantryDB.pct == 100, "the switches")
  ok(PantryDB.buy == nil and PantryDB.up == nil, "the two switches for the whole list aren't made any more")
  ok(PantryDB.limit == 0 and PantryDB.floor == 0, "no spending guards to start with")
  ok(type(PantryDB.at) == "table" and #PantryDB.at == 3, "where the notice goes")
  ok(type(PantryCharDB.items) == "table" and #PantryCharDB.items == 0, "an empty list")
  ok(printed() == "", "nothing said at login: " .. printed())
''',
"saved settings that make no sense are put right, and good ones kept": r'''
  login({ debug = "yes", buy = 0, tell = false, pct = 250, limit = -3, floor = "lots", at = { "TOP" } },
        { items = { { id = 17029, keep = 20 }, { id = "x", keep = 5 }, { id = 17032 }, { id = 17029, keep = 99 }, 7, { id = 17031, keep = 99999 }, { id = 17026, keep = 2.5 } } })
  ok(PantryDB.debug == false and PantryDB.tell == false, "switches")
  ok(PantryDB.pct == 100 and PantryDB.limit == 0 and PantryDB.floor == 0 and #PantryDB.at == 3, PantryDB.pct .. " " .. PantryDB.limit)
  local t = {}
  for _, it in ipairs(PantryCharDB.items) do t[#t + 1] = it.id .. "=" .. it.keep end
  ok(list(t) == "17029=20 | 17031=9999 | 17026=2", list(t))
  login({ debug = true, buy = false, tell = true, pct = 40, limit = 3, floor = 12, at = { "LEFT", 30, -20 } })
  ok(PantryDB.debug == true and PantryDB.pct == 40 and PantryDB.limit == 3 and PantryDB.floor == 12, "kept")
  ok(PantryDB.at[1] == "LEFT" and PantryDB.at[2] == 30 and PantryDB.at[3] == -20, "kept")
''',
"/pantry help lists every command, and an unknown word says so": r'''
  login()
  local help = cmd("help")
  for _, word in ipairs({ "/pantry:", "settings", "add", "remove", "list", "check", "bank", "move", "minimap", "debug", "help" }) do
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
"/pantry settings opens the settings, but not in a fight": r'''
  login()
  ok(cmd("settings") == "" and opened == 77, "opened: " .. tostring(opened))
  opened = nil
  win().settings:Click()
  ok(opened == 77, "the window's Settings button does the same")
  opened, fighting = nil, true
  ok(cmd("settings") == "Pantry: the settings can't be opened in a fight. Try again after it.", cmd("settings"))
  PantryWindow.settings:Click()
  ok(opened == nil and printed() == "Pantry: the settings can't be opened in a fight. Try again after it.", "left alone")
''',
"/pantry opens Pantry's window, and again closes it": r'''
  login()
  ok(PantryWindow and not PantryWindow.shown, "closed to start with")
  ok(cmd("") == "" and PantryWindow.shown and opened == nil, "opened, and the settings left alone")
  ok(cmd("") == "" and not PantryWindow.shown, "and closed")
  fighting = true
  cmd("")
  ok(PantryWindow.shown, "it opens in a fight too: it is Pantry's own")
  PantryWindow.close:Click()
  ok(not PantryWindow.shown, "its own button closes it")
  local escape = false
  for _, name in ipairs(UISpecialFrames) do escape = escape or name == "PantryWindow" end
  ok(escape, "Escape closes it")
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
  ok(cmd("list") == "Pantry: nothing on the list. Type /pantry and drop an item on the window, or use /pantry add.", cmd("list"))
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
"buying switched off before 0.4.0 becomes Never on each item": r'''
  login({ buy = false }, { items = { { id = 17029, keep = 20 }, { id = 17032, keep = 5, buy = "low" } } })
  ok(PantryCharDB.items[1].buy == "never" and PantryCharDB.items[2].buy == "never", "so nothing starts buying by surprise")
  visit(wares(CANDLE))
  ok(bought() == "" and printed() == "", bought() .. printed())
  leave()
  win().rows[1].buy:Click()
  ok(PantryCharDB.items[1].buy == "always", "one click and that item is bought again")
  visit(wares(CANDLE))
  ok(bought() == "20 Sacred Candle", bought())
  leave()
  reload()
  ok(PantryCharDB.items[1].buy == "always" and PantryCharDB.items[2].buy == "never", "the old switch is only taken over once")
  login(PantryDB, { items = { { id = 17031, keep = 5 } } })
  ok(PantryCharDB.items[1].buy == "never", "another character's list takes it over when that character comes in")
  login(nil, { items = { { id = 17031, keep = 5 }, { id = 17032, keep = 5, buy = "low" } } })
  ok(PantryCharDB.items[1].buy == "always" and PantryCharDB.items[2].buy == "low", "and with buying on, every item keeps its own setting")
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
  ok(card() == "Running low | Sacred Candle 0 of 20" and printed() == "", "a reload isn't an arrival: the notice is up, and nothing is said: " .. card() .. printed())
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
  login({ stay = false }, { items = { { id = 17029, keep = 20 } } })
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
  ok(card() == "Running low | Sacred Candle 0 of 20" and printed() == "Pantry: the notice stays there.", "a right-click ends it, and in town the notice is back as it was: " .. card())
  cmd("move")
  ok(cmd("move") == "Pantry: the notice stays there." and card() == "Running low | Sacred Candle 0 of 20", "and so does the command")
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

# ---- the notice stays up in a city or an inn ---------------------------------------------
"in a city or an inn the notice stays up, and it leaves when you do": r'''
  keeping(17029, 20)
  advance(6)  -- past the moment after logging in
  rest(true)
  ok(printed() == "Pantry: running low: Sacred Candle 0 of 20.", "one line on walking in")
  advance(600)
  ok(card() == "Running low | Sacred Candle 0 of 20", "still there ten minutes on: " .. card())
  ok(printed() == "", "and nothing more in chat")
  rest(false)
  ok(card() == "" and printed() == "", "gone when you walk out: " .. card())
  rest(true)
  ok(card() == "Running low | Sacred Candle 0 of 20", "and back when you come in again")
''',
"in town the notice keeps up with your bags, without a word in chat": r'''
  keeping(17029, 20, 17032, 5)
  advance(6)
  rest(true); printed()
  ok(card() == "Running low | Sacred Candle 0 of 20 | Rune of Portals 0 of 5", card())
  have(17029, 12)
  ok(card() == "Running low | Sacred Candle 12 of 20 | Rune of Portals 0 of 5", "the number moves: " .. card())
  have(17029, 20)
  ok(card() == "Running low | Rune of Portals 0 of 5", "a line goes once you have enough: " .. card())
  have(17032, 5)
  ok(card() == "", "and the notice goes when nothing is low: " .. card())
  have(17029, 3)
  ok(card() == "Running low | Sacred Candle 3 of 20", "it comes back when something runs low again: " .. card())
  ok(printed() == "", "none of that said anything: " .. printed())
  advance(60)
  ok(card() ~= "", "and it stays")
''',
"something that runs low while you are in town brings the notice up": r'''
  keeping(17029, 20)
  have(17029, 20)
  advance(6)
  rest(true)
  ok(card() == "" and printed() == "", "nothing low on walking in")
  have(17029, 4)
  ok(card() == "Running low | Sacred Candle 4 of 20" and printed() == "", card() .. printed())
  cmd("remove 17029")
  ok(card() == "", "taken off the list, it is gone from the notice: " .. card())
''',
"a click sends the notice away until you next come into town": r'''
  keeping(17029, 20)
  advance(6)
  rest(true); printed()
  PantryNotice:Mouse("LeftButton")
  ok(card() == "", "gone")
  have(17029, 5)
  advance(60)
  ok(card() == "", "and it stays away while you are here: " .. card())
  fire("PLAYER_ENTERING_WORLD", false, false)  -- a loading screen inside town
  ok(card() == "" and printed() == "", "also through a loading screen")
  rest(false); rest(true)
  ok(card() == "Running low | Sacred Candle 5 of 20", "walking in again brings it back: " .. card())
  have(17029, 7)
  ok(card() == "Running low | Sacred Candle 7 of 20", "and it follows your bags again: " .. card())
  PantryNotice:Mouse("LeftButton")
  ok(cmd("check") == "Pantry: running low: Sacred Candle 7 of 20." and card() ~= "", "and so does /pantry check")
  advance(60)
  ok(card() ~= "", "which stays too, in town")
''',
"outside town the notice still goes after ten seconds": r'''
  keeping(17029, 20)
  advance(6)
  cmd("check")
  ok(card() ~= "", "up")
  have(17029, 2)
  ok(card() == "Running low | Sacred Candle 0 of 20", "and it isn't kept up to date out here: " .. card())
  advance(11)
  ok(card() == "", "gone: " .. card())
  cmd("check")
  advance(3)
  rest(true)
  advance(30)
  ok(card() == "Running low | Sacred Candle 2 of 20", "walking into town while it is up keeps it up: " .. card())
''',
"the box on the settings page switches staying up off and on": r'''
  keeping(17029, 20)
  advance(6)
  local p = page()
  ok(PantryDB.stay == true and p.stay:GetChecked() == true, "on to start with")
  ok(p.stay.label:GetText() == "Keep the notice up while I'm in a city or an inn", p.stay.label:GetText())
  rest(true); printed()
  p.stay:Click()
  ok(PantryDB.stay == false and card() == "", "unticked in town, the notice goes: " .. card())
  rest(false); rest(true)
  advance(9)
  ok(card() ~= "", "it comes up on walking in")
  advance(2)
  ok(card() == "", "and goes after ten seconds, as it always did: " .. card())
  have(17029, 5)
  ok(card() == "", "bags don't bring it back")
  p.stay:Click()
  ok(PantryDB.stay == true and card() == "Running low | Sacred Candle 5 of 20", "ticked again in town, it is up: " .. card())
  reload()
  ok(PantryDB.stay == true, "kept")
  login({ stay = false })
  ok(PantryDB.stay == false and page().stay:GetChecked() == false, "off is kept, and the box shows it")
  login({ stay = "yes" })
  ok(PantryDB.stay == true, "nonsense is put right")
''',
"with telling off nothing stays up either": r'''
  login({ tell = false }, { items = { { id = 17029, keep = 20 } } })
  advance(6)
  rest(true)
  have(17029, 3)
  ok(card() == "" and printed() == "", card() .. printed())
  cmd("check")
  advance(11)
  ok(card() == "", "asked for, it goes after ten seconds: " .. card())
  PantryDB.tell = true
  rest(false); rest(true); printed()
  page().tell:Click()
  ok(card() == "", "unticking telling takes a notice that was staying away: " .. card())
''',
"after a reload in town the notice is up again, without a line in chat": r'''
  keeping(17029, 20)
  advance(6)
  rest(true); printed()
  reload()
  ok(card() == "Running low | Sacred Candle 0 of 20" and printed() == "", card() .. printed())
  advance(60)
  ok(card() ~= "", "and it stays")
''',
"logging in at an inn: the notice waits a moment for the bags, then stays": r'''
  resting = true
  keeping(17029, 20)
  have(17029, 2)
  ok(card() == "" and printed() == "", "nothing in the first moments, whatever the bags say: " .. card())
  advance(6)
  ok(card() == "Running low | Sacred Candle 2 of 20", card())
  ok(printed() == "Pantry: running low: Sacred Candle 2 of 20.", "said once")
  advance(60)
  ok(card() ~= "" and printed() == "", "and it stays")
''',
"logging in at an inn and walking straight out tells nothing": r'''
  resting = true
  keeping(17029, 20)
  rest(false)
  advance(6)
  ok(card() == "" and printed() == "", card() .. printed())
''',
"walking into town in the first moments after logging in tells once, and the notice stays": r'''
  keeping(17029, 20)
  rest(true)
  ok(printed() == "Pantry: running low: Sacred Candle 0 of 20." and card() ~= "", "told on walking in")
  advance(6)
  ok(printed() == "", "not told again when the moment is over: " .. printed())
  advance(60)
  ok(card() == "Running low | Sacred Candle 0 of 20", "and it stays: " .. card())
''',
"after moving the notice in town it is back as it was": r'''
  keeping(17029, 20)
  advance(6)
  rest(true); printed()
  cmd("move")
  have(17029, 4)
  ok(card() == "Drag me, then right-click | Sacred Candle 0 of 20", "left alone while it is being moved: " .. card())
  rest(false)
  ok(card() ~= "", "walking out doesn't take it while it is being moved")
  rest(true); printed()
  ok(card():find("^Drag me"), "and walking in doesn't end the move: " .. card())
  cmd("move")
  ok(card() == "Running low | Sacred Candle 4 of 20", card())
  advance(60)
  ok(card() ~= "", "and it stays")
  rest(false)
  cmd("move"); cmd("move")
  ok(card() == "", "outside town it is gone once it is placed: " .. card())
''',
"debug says when the notice stays and when it goes": r'''
  login({ debug = true }, { items = { { id = 17029, keep = 20 } } })
  advance(6)
  printed()
  rest(true)
  ok(printed():find("the notice stays up while you are here", 1, true), "on walking in")
  have(17029, 5)
  ok(not printed():find("stays up", 1, true), "said once, not at every change in your bags")
  rest(false)
  ok(printed():find("you left: the notice goes", 1, true), "on walking out")
  rest(true); printed()
  PantryNotice:Mouse("LeftButton")
  rest(false)
  ok(not printed():find("the notice goes", 1, true), "clicked away, there is nothing to go on walking out")
  rest(true); printed()
  PantryNotice:Mouse("LeftButton")
  local said = cmd("move")
  ok(said:find("drag the notice", 1, true) and not said:find("stays up", 1, true), "being moved isn't staying up: " .. said)
''',

# ---- the notice says what is in the bank ----------------------------------------------------
"the notice says how many of a low item are in your bank": r'''
  keeping(17029, 20, 17032, 5)
  vault[17029] = 40
  have(17029, 3)
  rest(true)
  local said = printed()
  ok(said == "Pantry: running low: Sacred Candle 3 of 20 (40 in bank), Rune of Portals 0 of 5.", said)
  ok(card() == "Running low | Sacred Candle 3 of 20  40 in bank | Rune of Portals 0 of 5", card())
  local raw = PantryNotice.rows[1].text:GetText()
  ok(raw:find("|cffff60503|r of 20  |cff99999940 in bank|r", 1, true), "red for what you have, grey for the bank: " .. raw:gsub("|", "!"))
  ok(cmd("check") == "Pantry: running low: Sacred Candle 3 of 20 (40 in bank), Rune of Portals 0 of 5.", "/pantry check says it too")
''',
"what is in the bank doesn't stop an item being low, and isn't what you have": r'''
  keeping(17029, 20)
  vault[17029] = 200
  rest(true)
  ok(card() == "Running low | Sacred Candle 0 of 20  200 in bank", card())
  printed()
  have(17029, 20)
  rest(false); rest(true)
  ok(card() == "" and printed() == "", "enough in your bags: nothing, whatever the bank holds")
''',
"in town the bank's number follows what you put in and take out": r'''
  keeping(17029, 20)
  advance(6)
  rest(true); printed()
  ok(card() == "Running low | Sacred Candle 0 of 20", "nothing in the bank: " .. card())
  stash(17029, 12)
  ok(card() == "Running low | Sacred Candle 0 of 20  12 in bank", card())
  vault[17029] = 7
  have(17029, 5)
  ok(card() == "Running low | Sacred Candle 5 of 20  7 in bank", card())
  stash(17029, 0)
  ok(card() == "Running low | Sacred Candle 5 of 20", "and the words go with the last one: " .. card())
  ok(printed() == "", printed())
''',
"the bank is its own slots and every bank bag": r'''
  keeping(17029, 20)
  atBank()
  put(0, 1, 17029, 3)
  put(-1, 4, 17029, 20)
  put(5, 2, 17029, 7)
  put(-1, 5, 17032, 9)
  rest(true)
  ok(card() == "Running low | Sacred Candle 3 of 20  27 in bank", card())
''',
"for a thing that moves up it is the bank's count of the version for your level": r'''
  login(nil, { items = { { id = 159, keep = 20 } } })
  level = 5
  fire("PLAYER_LEVEL_UP", 5); printed()
  vault[159], vault[1179] = 60, 8
  rest(true)
  ok(card() == "Running low | Ice Cold Milk 0 of 20  8 in bank", card())
''',
"on Forever the bank is counted the same way, and the account's bank is left out": r'''
  forever()
  keeping(17029, 20)
  vault[17029] = 40
  rest(true)
  ok(card() == "Running low | Sacred Candle 0 of 20  40 in bank", card())
''',
"a game that gives no number for the bank shows the notice as it was": r'''
  bankAnswer = "none"
  keeping(17029, 20)
  vault[17029] = 40
  have(17029, 3)
  rest(true)
  local said = printed()
  ok(said == "Pantry: running low: Sacred Candle 3 of 20." and card() == "Running low | Sacred Candle 3 of 20", said .. " / " .. card())
''',
"debug says what the game answered for the bags and the bank": r'''
  login({ debug = true }, { items = { { id = 17029, keep = 20 }, { id = 17032, keep = 5 } } })
  vault[17029] = 40
  have(17029, 3)
  printed()
  rest(true)
  local said = printed()
  ok(said:find("Sacred Candle: 3 in your bags, 40 in your bank", 1, true), said)
  ok(said:find("Rune of Portals: 0 in your bags, 0 in your bank", 1, true), said)
  have(17029, 4)
  ok(not printed():find("in your bank", 1, true), "said on walking in, not at every change in your bags")
''',

# ---- the settings page -------------------------------------------------------------------
"the settings page shows the switches and numbers, and changes them": r'''
  login({ pct = 40, limit = 3, floor = 12 })
  ok(categories[1].name == "Pantry" and categories[1].registered, "under Options > AddOns")
  local p = page()
  ok(p.tell:GetChecked() == true and p.debug:GetChecked() == false, "the boxes")
  ok(rawget(p, "buy") == nil and rawget(p, "up") == nil, "buying and moving up are set on each item now, not here")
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
"the window's list shows what you keep and have": r'''
  login()
  local p = win()
  ok(rows() == "" and p.empty.shown, "empty to start with, and it says so")
  cmd("add 17029 20"); cmd("add 17032 5")
  ok(rows() == "Sacred Candle have 0 keep 20 | Rune of Portals have 0 keep 5", "the window keeps up with the command: " .. rows())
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
"an item is dropped on the window to add it": r'''
  login()
  local p = win()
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
  printed()
  carry(17032)
  p:Fire("OnReceiveDrag")
  ok(cursor == nil and #PantryCharDB.items == 3 and printed() == "Pantry: keeping 20 Rune of Portals.", "anywhere on the window takes an item")
  carry(17031)
  p:Mouse("LeftButton")
  ok(cursor == nil and #PantryCharDB.items == 4, "and so does a click on it with one")
  printed()
  p:Mouse("LeftButton")
  ok(printed() == "" and #PantryCharDB.items == 4, "a click on the window with nothing in hand says nothing")
''',
"a long list is scrolled with the mouse wheel": r'''
  local a = {}
  for i = 1, 11 do a[#a + 1] = 9000 + i; a[#a + 1] = i end
  keeping(unpack(a))
  local p = win()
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
"a name that arrives while the window is open is filled in": r'''
  unloaded[17029] = true
  keeping(17029, 20)
  win()
  ok(rows() == "item 17029 have 0 keep 20", rows())
  arrive(17029)
  ok(rows() == "Sacred Candle have 0 keep 20", rows())
''',
"the window and the page are only filled while they are open": r'''
  login({ limit = 3 }, { items = { { id = 17029, keep = 20 } } })
  local w = win()
  w:Hide()
  have(17029, 9)
  ok(w.rows[1].have:GetText() == "0", "closed, it isn't touched: " .. w.rows[1].have:GetText())
  w:Show()
  ok(rows() == "Sacred Candle have 9 keep 20", "and opening it brings it up to date: " .. rows())
  local p = page()
  p:Hide()
  PantryDB.limit = 8
  have(17029, 10)
  ok(p.limit:GetText() == "3", "the same for the settings page: " .. p.limit:GetText())
  p:Show()
  ok(p.limit:GetText() == "8", p.limit:GetText())
''',
"without the game's settings window everything else still works": r'''
  Settings = nil
  PantryDB, PantryCharDB = { debug = true }, { items = { { id = 17029, keep = 20 } } }
  reload()
  ok(printed():find("no settings page", 1, true), "debug says why")
  visit(wares(CANDLE))
  ok(bought() == "20 Sacred Candle", bought())
  ok(cmd("settings"):find("no settings page here", 1, true), cmd("settings"))
  ok(cmd("") == "" and PantryWindow.shown, "and the window opens all the same")
''',

# ---- the window ------------------------------------------------------------------------
"the window's switch and the settings page's are the same switch": r'''
  login()
  local w, p = win(), page()
  ok(w.tell:GetChecked() and p.tell:GetChecked(), "on to start with")
  w.tell:Click()
  ok(PantryDB.tell == false and p.tell:GetChecked() == false, "the page follows the window")
  p.tell:Click()
  ok(PantryDB.tell == true and w.tell:GetChecked() == true, "and the window follows the page")
  w.tell:Click()
  reload()
  ok(win().tell:GetChecked() == false, "kept over a reload")
  ok(rawget(win(), "buy") == nil and rawget(win(), "up") == nil, "buying and moving up are on each row now")
''',
"the window is dragged and stays where it was left": r'''
  login()
  local w = win()
  ok(w.point[1] == "CENTER" and w.point[2] == UIParent, "in the middle to start with")
  w:Drag("TOPLEFT", 300, -200)
  ok(w.moving == false and PantryDB.win[1] == "TOPLEFT" and PantryDB.win[2] == 300 and PantryDB.win[3] == -200, "saved")
  ok(PantryDB.win[4] == "TOPLEFT", "with the corner of the screen it hangs from")
  reload()
  local at = PantryWindow.point
  ok(at[1] == "TOPLEFT" and at[2] == UIParent and at[4] == 300 and at[5] == -200, "and it comes back there")
''',
"the newer settings start sensibly, and nonsense is put right": r'''
  login()
  ok(PantryDB.minimap.hide == false and type(PantryDB.minimap.angle) == "number", "fresh")
  ok(type(PantryDB.win) == "table" and PantryDB.win[1] == "CENTER", "the window starts in the middle")
  login({ minimap = 5, win = { 1, 2 } })
  ok(PantryDB.minimap.hide == false and PantryDB.win[1] == "CENTER", "put right")
  login({ minimap = { hide = true, angle = 10 }, win = { "LEFT", 5, 6 } })
  ok(PantryDB.minimap.hide == true and PantryDB.minimap.angle == 10 and PantryDB.win[2] == 5, "kept")
''',

"a frame left hanging from another corner of the screen comes back there": r'''
  login({ win = { "TOPLEFT", 10, -10, "BOTTOMRIGHT" }, at = { "LEFT", 4, 5, "TOP" } }, { items = { { id = 17029, keep = 20 } } })
  local at = PantryWindow.point
  ok(at[1] == "TOPLEFT" and at[3] == "BOTTOMRIGHT" and at[4] == 10, "the window: " .. tostring(at[3]))
  rest(true)
  at = PantryNotice.point
  ok(at[1] == "LEFT" and at[3] == "TOP" and at[4] == 4, "the notice: " .. tostring(at[3]))
''',
"the window shows the version for your level, its picture and how many of it you have": r'''
  level = 15
  keeping(1179, 20)
  have(1179, 12); have(1205, 3)
  local w = win()
  ok(rows() == "Melon Juice (moved up) have 3 keep 20", rows())
  ok(w.rows[1].icon.texture == "icon:Melon Juice", "its picture: " .. tostring(w.rows[1].icon.texture))
''',

# ---- each item's Buy setting -------------------------------------------------------------
"the Buy button steps through always, when low, stock up and never": r'''
  keeping(17029, 20, 17032, 5)
  local w = win()
  ok(PantryCharDB.items[1].buy == "always" and w.rows[1].buy:GetText() == "Always", "always to start with")
  w.rows[1].buy:Click()
  ok(PantryCharDB.items[1].buy == "low" and rows() == "Sacred Candle have 0 keep 20 [When low] | Rune of Portals have 0 keep 5", rows())
  w.rows[1].buy:Click()
  ok(PantryCharDB.items[1].buy == "stock" and rows():find("Sacred Candle have 0 keep 20 [Stock up]", 1, true), rows())
  w.rows[1].buy:Click()
  ok(PantryCharDB.items[1].buy == "never" and rows():find("Sacred Candle have 0 keep 20 [Never]", 1, true), rows())
  w.rows[1].buy:Click()
  ok(PantryCharDB.items[1].buy == "always" and PantryCharDB.items[2].buy == "always", "and round again")
  local words = tip(w.rows[1].buy)
  ok(words:find("Always", 1, true) and words:find("When low", 1, true) and words:find("Stock up", 1, true) and words:find("Never", 1, true), "the tooltip explains the four: " .. words)
  w.rows[2].buy:Click(); w.rows[2].buy:Click()
  reload()
  win()
  ok(rows() == "Sacred Candle have 0 keep 20 | Rune of Portals have 0 keep 5 [Stock up]", "kept over a reload: " .. rows())
''',
"Stock up buys all a merchant has of a thing in short supply, past your number": r'''
  login(nil, { v = 2, items = { { id = 17029, keep = 5, buy = "stock" }, { id = 17032, keep = 5 } } })
  have(17029, 8); have(17032, 5)
  visit(wares({ id = 17029, price = 150, available = 3 }, { id = 17032, price = 60, available = 3 }))
  ok(bought() == "3 Sacred Candle", "the candles though you have your number, and not the runes, which are on Always: " .. bought())
  ok(printed() == "Pantry: bought 3 Sacred Candle for 4s 50c.", printed())
  leave()
  visit(wares({ id = 17029, price = 150, available = 0 }))
  ok(bought() == "" and printed() == "", "none left, nothing bought or said: " .. printed())
  leave()
  visit(wares(CANDLE))
  ok(bought() == "" and printed() == "", "with no end to them it only tops up, and you have your number")
  leave()
  have(17029, 2)
  visit(wares(CANDLE))
  ok(bought() == "3 Sacred Candle", "and tops up as Always does: " .. bought())
  leave(); printed()
  have(17029, 1)
  visit(wares({ id = 17029, price = 150, available = 2 }))
  ok(bought() == "2 Sacred Candle" and printed() == "Pantry: bought 2 Sacred Candle for 3s.", "short of your number it takes what there is, and doesn't say the merchant has no more: " .. printed())
''',
"Stock up buys bundles too, and minds your gold and your bags": r'''
  login({ limit = 1, pct = 10 }, { v = 2, items = { { id = 17029, keep = 5, buy = "stock" } } })
  have(17029, 5)
  visit(wares({ id = 17029, price = 100, bundle = 5, available = 2 }))
  ok(bought() == "5 Sacred Candle | 5 Sacred Candle", "every bundle there is: " .. bought())
  ok(printed() == "Pantry: bought 10 Sacred Candle for 2s.", printed())
  leave()
  visit(wares({ id = 17029, price = 3000, available = 10 }))
  ok(bought() == "3 Sacred Candle", bought())
  ok(printed() == "Pantry: bought 3 Sacred Candle for 90s.\nPantry: left out 7 Sacred Candle (over your spending limit of 1g).", printed())
  leave()
  visit(wares({ id = 17029, price = 3000, bundle = 5, available = 4 }))
  ok(printed() == "Pantry: bought 15 Sacred Candle for 90s.\nPantry: left out 5 Sacred Candle (over your spending limit of 1g).", "what is left out is counted in candles, not bundles: " .. printed())
  bought()
  leave()
  free = 0
  visit(wares({ id = 17029, price = 10, available = 10 }))
  ok(bought() == "" and printed() == "Pantry: left out 10 Sacred Candle (your bags are full).", printed())
  leave()
  free = 16
  visit(wares({ id = 17029, price = 10, available = 4 }), true)
  ok(bought() == "" and printed() == "", "Shift still skips it")
''',
"debug says when it is stocking up": r'''
  login({ debug = true }, { v = 2, items = { { id = 17029, keep = 5, buy = "stock" } } })
  have(17029, 8); printed()
  visit(wares({ id = 17029, price = 150, available = 3 }))
  local said = printed()
  ok(said:find("Sacred Candle: place 1, 1s 50c for 1, up to 20 at once, 3 left; you have 8 of 5, stocking up, buying 3", 1, true), said)
''',
"the Buy button changes the item its row shows": r'''
  local a = {}
  for i = 1, 11 do a[#a + 1] = 9000 + i; a[#a + 1] = i end
  keeping(unpack(a))
  local w = win()
  for _ = 1, 3 do w:Wheel(-1) end
  w.rows[8].buy:Click()
  ok(PantryCharDB.items[11].buy == "low" and PantryCharDB.items[8].buy == "always", "the last one, not the eighth")
''',
"an item set to when low is bought only once it is low, then filled": r'''
  login({ pct = 50 }, { items = { { id = 17029, keep = 20, buy = "low" }, { id = 17032, keep = 20, buy = "always" } } })
  have(17029, 10); have(17032, 10)
  visit(wares(CANDLE, PORTAL))
  ok(bought() == "10 Rune of Portals", "half isn't low: " .. bought())
  leave(); printed()
  have(17029, 9)
  visit(wares(CANDLE, PORTAL))
  ok(bought() == "11 Sacred Candle", "below half it is filled to the number: " .. bought())
''',
"an item set to never is not bought, but still named when low": r'''
  login(nil, { items = { { id = 17029, keep = 20, buy = "never" }, { id = 17032, keep = 5 } } })
  visit(wares(CANDLE, PORTAL))
  ok(bought() == "5 Rune of Portals", bought())
  leave(); printed()
  rest(true)
  ok(printed() == "Pantry: running low: Sacred Candle 0 of 20.", printed())
''',
"a list saved before the Buy setting buys as it always did": r'''
  login(nil, { items = { { id = 17029, keep = 20 }, { id = 17032, keep = 5, buy = "sometimes" }, { id = 17031, keep = 5, buy = "never" }, { id = 17026, keep = 5, buy = "stock" } } })
  local t = {}
  for _, it in ipairs(PantryCharDB.items) do t[#t + 1] = it.buy end
  ok(list(t) == "always | always | never | stock", list(t))
''',
"debug says why an item wasn't bought": r'''
  login({ debug = true, pct = 50 }, { items = { { id = 17029, keep = 20, buy = "low" }, { id = 17032, keep = 5, buy = "never" } } })
  have(17029, 15); printed()
  visit(wares(CANDLE, PORTAL))
  local said = printed()
  ok(said:find("Sacred Candle: you have 15 of 20, not low enough to buy", 1, true), said)
  ok(said:find("Rune of Portals: set never to buy", 1, true), said)
''',

# ---- moving up with your level -----------------------------------------------------------
"at the level for it the better water is bought, a full stock of it": r'''
  level = 15
  keeping(1179, 20)
  have(1179, 12)
  visit(wares({ id = 1179, price = 25 }, { id = 1205, price = 100 }, { id = 1708, price = 200 }))
  ok(bought() == "20 Melon Juice", "the milk in the bags doesn't count: " .. bought())
  ok(printed() == "Pantry: bought 20 Melon Juice for 20s.", printed())
  leave()
  visit(wares({ id = 1179, price = 25 }, { id = 1205, price = 100 }))
  ok(bought() == "", "and the next time there is nothing short")
''',
"below the level it stays with the one you listed": r'''
  level = 14
  keeping(1179, 20)
  have(1179, 12)
  visit(wares({ id = 1179, price = 25 }, { id = 1205, price = 100 }))
  ok(bought() == "8 Ice Cold Milk", bought())
''',
"an item you listed above your own level is still bought": r'''
  level = 3
  keeping(1179, 20)
  visit(wares({ id = 159, price = 5 }, { id = 1179, price = 25 }))
  ok(bought() == "20 Ice Cold Milk", "never one below the one you listed: " .. bought())
''',
"a merchant without the one for your level sells you nothing in its place": r'''
  -- A player at 45 carried 30 of 40 Morning Glory Dew, and a merchant whose
  -- water stopped at Moonberry Juice sold them 10 of that (0.7.0, on Forever).
  forever()
  level = 45
  keeping(1645, 40)
  have(8766, 30)
  visit(wares({ id = 1179, price = 25, bundle = 5 }, { id = 1205, price = 450, bundle = 5 }, { id = 1645, price = 1800, bundle = 5 }))
  ok(bought() == "" and printed() == "", "the older water isn't what you are short of: " .. bought())
  leave()
  visit(wares({ id = 1645, price = 1800, bundle = 5 }, { id = 8766, price = 3600, bundle = 5 }))
  ok(bought() == "5 Morning Glory Dew | 5 Morning Glory Dew", "where it is sold you get the rest of it: " .. bought())
  leave(); printed()
  have(8766, 0)
  visit(wares({ id = 1645, price = 1800, bundle = 5 }))
  ok(bought() == "" and printed() == "", "not with none left either: " .. bought())
  -- Arrows go the same way.
  login(nil, { items = { { id = 2512, keep = 400 } } })
  visit(wares({ id = 2512, price = 10, bundle = 200 }, { id = 3030, price = 300, bundle = 200 }))
  ok(bought() == "", bought())
''',
"nothing below the one you listed, and nothing above your level": r'''
  level = 20
  keeping(1205, 20)
  visit(wares({ id = 1179, price = 25 }))
  ok(bought() == "", "milk isn't melon juice: " .. bought())
  leave()
  have(1708, 20)
  visit(wares({ id = 1205, price = 100 }, { id = 1708, price = 200 }))
  ok(bought() == "20 Melon Juice", "Sweet Nectar needs level 25: it isn't bought, and what you carry of it doesn't count: " .. bought())
''',
"moving up is set on each item": r'''
  level = 60
  login(nil, { v = 2, items = { { id = 1179, keep = 20, up = false }, { id = 2512, keep = 200, up = true }, { id = 17029, keep = 5 } } })
  visit(wares({ id = 1179, price = 25 }, { id = 8766, price = 800 }, { id = 2512, price = 10, bundle = 200 }, { id = 11285, price = 100, bundle = 200 }))
  ok(bought() == "20 Ice Cold Milk | 200 Jagged Arrow", "the milk stays milk, the arrows move up: " .. bought())
  leave(); printed()
  have(1179, 0); have(11285, 0)
  local w = win()
  ok(rows() == "Ice Cold Milk have 0 keep 20 (not moving up) | Jagged Arrow (moved up) have 0 keep 200 | Sacred Candle have 0 keep 5", rows())
  ok(w.rows[1].up.shown and w.rows[2].up.shown and not w.rows[3].up.shown, "the box is only on things that come in better versions")
  ok(tip(w.rows[1].up):find("better versions", 1, true), "and says what it does")
  w.rows[1].up:Click()
  ok(PantryCharDB.items[1].up == true and PantryCharDB.items[2].up == true, "saved for that item")
  ok(rows():find("Morning Glory Dew (moved up) have 0 keep 20 | ", 1, true) == 1, "which shows it at once: " .. rows())
  visit(wares({ id = 1179, price = 25 }, { id = 8766, price = 800 }))
  ok(bought() == "20 Morning Glory Dew", bought())
  leave(); printed()
  w.rows[2].up:Click()
  ok(PantryCharDB.items[2].up == false and PantryCharDB.items[1].up == true, "and off for another")
  reload()
  win()
  ok(rows():find(" | Rough Arrow have 0 keep 200 (not moving up) | Sacred Candle have 0 keep 5", 1, true), "kept over a reload: " .. rows())
''',
"the Move up box changes the item its row shows": r'''
  local a = {}
  for i = 1, 10 do a[#a + 1] = 9000 + i; a[#a + 1] = i end
  a[#a + 1] = 1179; a[#a + 1] = 20
  keeping(unpack(a))
  local w = win()
  for _ = 1, 3 do w:Wheel(-1) end
  w.rows[8].up:Click()
  ok(PantryCharDB.items[11].up == false and PantryCharDB.items[8].up == true, "the last one, not the eighth")
''',
"a list from before 0.4.0 takes over the old switch for moving up": r'''
  level = 15
  login({ up = false }, { items = { { id = 1179, keep = 20 }, { id = 2512, keep = 200, up = true } } })
  ok(PantryCharDB.items[1].up == false and PantryCharDB.items[2].up == false and PantryCharDB.v == 2, "off for every item when it was off for the list")
  PantryCharDB.items[2].up = true
  reload()
  ok(PantryCharDB.items[1].up == false and PantryCharDB.items[2].up == true, "and after that each item's own box is what counts")
  login(nil, { items = { { id = 1179, keep = 20 } } })
  ok(PantryCharDB.items[1].up == true, "on when it was on, as it was to start with")
  login(nil, { v = 2, items = { { id = 1179, keep = 20, up = false }, { id = 2512, keep = 200, up = "x" }, { id = 17029, keep = 5 } } })
  ok(PantryCharDB.items[1].up == false and PantryCharDB.items[2].up == true and PantryCharDB.items[3].up == true, "nonsense is put right")
  cmd("add 1205 20")
  ok(#PantryCharDB.items == 4 and PantryCharDB.items[4].up == true, "a new item moves up to start with")
''',
"gaining a level says what Pantry buys now": r'''
  level = 14
  keeping(1179, 20, 17029, 5, 2512, 200)
  win()
  ok(rows():find("Ice Cold Milk have 0 keep 20 | ", 1, true) == 1, rows())
  levelUp(15)
  ok(printed() == "Pantry: you can use Melon Juice now. Pantry buys it instead of Ice Cold Milk.", printed())
  ok(rows():find("Melon Juice (moved up) have 0 keep 20 | Sacred Candle", 1, true) == 1, "the window shows the one it buys now: " .. rows())
  ok(PantryCharDB.items[1].id == 1179, "the list itself still holds the one you put on it")
  levelUp(16)
  ok(printed() == "", "a level that changes nothing says nothing")
  PantryCharDB.items[1].up = false
  levelUp(25)
  ok(printed() == "Pantry: you can use Razor Arrow now. Pantry buys it instead of Sharp Arrow.", "nothing for the milk, whose box is unticked: " .. printed())
''',
"the notice and /pantry list go by the one for your level": r'''
  level = 15
  keeping(1179, 20)
  have(1179, 12)
  ok(cmd("list") == "Pantry: Melon Juice (up from Ice Cold Milk): 0 of 20", cmd("list"))
  rest(true)
  ok(printed() == "Pantry: running low: Melon Juice 0 of 20.", printed())
  ok(card() == "Running low | Melon Juice 0 of 20", card())
  have(1205, 20)
  ok(cmd("check") == "Pantry: nothing is running low.", "with the better one in the bags nothing is low")
''',
"a second item of the same kind changes the one on the list": r'''
  level = 15
  login()
  ok(cmd("add 1179 20") == "Pantry: keeping 20 Ice Cold Milk. At your level Pantry buys Melon Juice instead.", cmd("list"))
  ok(cmd("add 1205 40") == "Pantry: keeping 40 Ice Cold Milk, which is on the list already and is the same kind of thing as Melon Juice. At your level Pantry buys Melon Juice instead.", cmd("list"))
  ok(#PantryCharDB.items == 1 and PantryCharDB.items[1].id == 1179 and PantryCharDB.items[1].keep == 40, "one line on the list")
  ok(cmd("add 4541 20"):find("Pantry: keeping 20 Freshly Baked Bread.", 1, true) == 1, "bread is its own kind")
  ok(cmd("add 2287 20"):find("Pantry: keeping 20 Haunch of Meat.", 1, true) == 1, "and so is meat")
  ok(#PantryCharDB.items == 3, #PantryCharDB.items)
  ok(cmd("remove 1205") == "Pantry: Ice Cold Milk is off the list.", "the one for your level takes its line off")
  ok(#PantryCharDB.items == 2 and PantryCharDB.items[1].id == 4541, #PantryCharDB.items)
''',
"with Move up unticked two of a kind are two items, and ticked they are bought once": r'''
  level = 15
  login()
  cmd("add 1179 20")
  PantryCharDB.items[1].up = false
  cmd("add 1205 20")
  ok(#PantryCharDB.items == 2, "milk that stays milk doesn't stand for melon juice: both are on the list")
  ok(cmd("remove 1205") == "Pantry: Melon Juice is off the list." and PantryCharDB.items[1].id == 1179, "and each comes off by itself")
  cmd("add 1205 20")
  PantryCharDB.items[1].up = true
  lag = true
  visit(wares({ id = 1179, price = 25 }, { id = 1205, price = 100 }))
  ok(bought() == "20 Melon Juice", "not twice: " .. bought())
  settle(); leave(); printed()
  have(1205, 3)
  rest(true)
  ok(printed() == "Pantry: running low: Melon Juice 3 of 20.", "and named once: " .. printed())
''',
"the game's own level for an item wins over Pantry's": r'''
  level = 15
  ITEMS[1205].level = 20
  keeping(1179, 20)
  visit(wares({ id = 1179, price = 25 }, { id = 1205, price = 100 }))
  ok(bought() == "20 Ice Cold Milk", "this game wants level 20 for Melon Juice: " .. bought())
''',
"an item the game hasn't loaded goes by Pantry's own levels": r'''
  level = 15
  free = 40
  unloaded[1205] = true
  keeping(1179, 20)
  local asks = false
  for _, id in ipairs(asked) do asks = asks or id == 1205 end
  ok(asks, "the game is asked for the rest of the line at login")
  visit(wares({ id = 1179, price = 25 }, { id = 1205, price = 100 }))
  ok(bought() == "20 Melon Juice", bought())
''',
"arrows move up as well, a bundle at a time": r'''
  level = 25
  keeping(2512, 400)
  have(2515, 200)
  visit(wares({ id = 2512, price = 10, bundle = 200 }, { id = 2515, price = 50, bundle = 200 }, { id = 3030, price = 300, bundle = 200 }, { id = 11285, price = 1000, bundle = 200 }))
  ok(bought() == "200 Razor Arrow | 200 Razor Arrow", bought())
''',
"on Forever items move up the same way": r'''
  forever()
  level = 45
  keeping(1179, 20)
  visit(wares({ id = 1179, price = 25 }, { id = 8766, price = 800 }))
  ok(bought() == "20 Morning Glory Dew", bought())
''',
"debug says which version it buys at a merchant": r'''
  level = 35
  login({ debug = true }, { items = { { id = 1179, keep = 20 } } })
  printed()
  visit(wares({ id = 1179, price = 25 }, { id = 1205, price = 100 }))
  local said = printed()
  ok(said:find("Ice Cold Milk: at level 35 it is Moonberry Juice", 1, true), said)
  ok(said:find("Moonberry Juice: not sold here", 1, true), said)
''',

# ---- macros ------------------------------------------------------------------------------
"no macro is made until its box is ticked": r'''
  bag[117] = 5
  login()
  advance(10)
  have(4540, 3)
  ok(macroNames() == "", "made unasked: " .. macroNames())
  for _, key in ipairs({ "food", "water", "potion", "mana", "stone", "bandage" }) do
    ok(PantryDB.macros[key] == false, key .. " starts off")
  end
  ok(macroRows() == "Food [ ] | Water [ ] | Health potion [ ] | Mana potion [ ] | Healthstone [ ] | Bandage [ ]", macroRows())
  ok(printed() == "", printed())
''',
"ticking Food makes the macro, pointed at the best food you carry": r'''
  bag[117] = 5
  login()
  tick("food")
  ok(macroNames() == "Food (Pantry)", macroNames())
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
  ok(printed() == 'Pantry: made the macro "Food (Pantry)" in the General tab of the macro window. Drag its picture from this page to an action bar.', printed())
  ok(PantryDB.macros.food == true and PantryDB.macros.water == false, "saved for the account")
  ok(macroRows() == "Food [x] (icon) now: Tough Jerky, 5 | Water [ ] | Health potion [ ] | Mana potion [ ] | Healthstone [ ] | Bandage [ ]", macroRows())
  ok(macroPage().rows.food.icon.art.texture == "icon:Tough Jerky", "the picture is the food's")
''',
"a macro made with nothing to use waits for something": r'''
  login()
  tick("food")
  ok(macro("Food (Pantry)") == "#showtooltip", macro("Food (Pantry)"))
  ok(macroRows():find("Food [x] (icon) nothing in your bags for it", 1, true), macroRows())
  ok(macroPage().rows.food.icon.art.texture == "Interface\\Icons\\INV_Misc_QuestionMark", "a question mark until then")
  have(4540, 2)
  ok(macro("Food (Pantry)") == USE .. "4540", macro("Food (Pantry)"))
  ok(macroRows():find("Food [x] (icon) now: Tough Hunk of Bread, 2", 1, true), macroRows())
''',
"the macro follows your bags and your level": r'''
  bag[117] = 5
  login()
  tick("food")
  have(2287, 4)
  ok(macro("Food (Pantry)") == USE .. "117", "Haunch of Meat asks for level 5: " .. macro("Food (Pantry)"))
  levelUp(5)
  ok(macro("Food (Pantry)") == USE .. "2287", "at level 5: " .. macro("Food (Pantry)"))
  have(3770, 1)
  ok(macro("Food (Pantry)") == USE .. "2287", macro("Food (Pantry)"))
  have(2287, 0)
  ok(macro("Food (Pantry)") == USE .. "117", "back to the jerky: " .. macro("Food (Pantry)"))
  printed()
  ok(macroCalls == 3, "the macro is only written when it changes: " .. macroCalls)
  have(17029, 3)
  advance(1)
  ok(macroCalls == 3, "and not for other things in the bags: " .. macroCalls)
''',
"conjured food and water go first, even when what you bought is stronger": r'''
  level = 20
  bag[2287], bag[3770], bag[1113], bag[5349] = 5, 5, 2, 3
  bag[1205], bag[1179], bag[5350], bag[2288] = 5, 5, 4, 2
  login()
  tick("food"); tick("water")
  ok(macro("Food (Pantry)") == USE .. "1113", "the stronger of the two conjured: " .. macro("Food (Pantry)"))
  ok(macro("Water (Pantry)") == USE .. "2288", "the stronger of the two conjured: " .. macro("Water (Pantry)"))
  have(1113, 0); have(2288, 0)
  ok(macro("Food (Pantry)") == USE .. "5349" and macro("Water (Pantry)") == USE .. "5350", "then the weaker one")
  have(5349, 0); have(5350, 0)
  ok(macro("Food (Pantry)") == USE .. "3770" and macro("Water (Pantry)") == USE .. "1205", "then the best of what you bought")
''',
"conjured water above your level waits for it": r'''
  level = 5
  bag[1179], bag[5350] = 5, 5
  ITEMS_SRC = ITEMS_SRC:gsub("2288:5:437:c", "2288:15:437:c")
  bag[2288] = 5
  login()
  tick("water")
  ok(macro("Water (Pantry)") == USE .. "5350", macro("Water (Pantry)"))
  levelUp(15)
  ok(macro("Water (Pantry)") == USE .. "2288", macro("Water (Pantry)"))
''',
"food with a buff is used until you are Well Fed, and ordinary food while you are": r'''
  level = 20
  bag[724], bag[3770], bag[5349] = 2, 5, 3
  login()
  tick("food")
  ok(macro("Food (Pantry)") == USE .. "724", "not Well Fed: " .. macro("Food (Pantry)"))
  buffed("Well Fed")
  ok(macro("Food (Pantry)") == USE .. "5349", "Well Fed, the conjured one: " .. macro("Food (Pantry)"))
  have(5349, 0)
  ok(macro("Food (Pantry)") == USE .. "3770", "Well Fed: " .. macro("Food (Pantry)"))
  buffed()
  ok(macro("Food (Pantry)") == USE .. "724", "it ran out: " .. macro("Food (Pantry)"))
  have(724, 0)
  ok(macro("Food (Pantry)") == USE .. "3770", "no food with a buff left: " .. macro("Food (Pantry)"))
  have(724, 1); buffed("Well Fed"); have(3770, 0)
  ok(macro("Food (Pantry)") == USE .. "724", "Well Fed with nothing else to eat: " .. macro("Food (Pantry)"))
''',
"the food with a buff that restores the most, and fishing food last": r'''
  level = 5
  bag[2680], bag[724], bag[1082], bag[6316], bag[2287] = 5, 5, 5, 5, 5
  login()
  tick("food")
  ok(macro("Food (Pantry)") == USE .. "724", "at level 5: " .. macro("Food (Pantry)"))
  levelUp(10)
  ok(macro("Food (Pantry)") == USE .. "1082", "at level 10: " .. macro("Food (Pantry)"))
  have(1082, 0); have(724, 0); have(2680, 0)
  ok(macro("Food (Pantry)") == USE .. "6316", "only fishing food has a buff: " .. macro("Food (Pantry)"))
  buffed("Well Fed")
  ok(macro("Food (Pantry)") == USE .. "2287", macro("Food (Pantry)"))
''',
"buffs from food that aren't called Well Fed count, and others of that name don't": r'''
  bag[2680], bag[117] = 5, 5
  login()
  tick("food")
  buffed("Increased Stamina", 18191)
  ok(macro("Food (Pantry)") == USE .. "117", "Mightfish Steak's: " .. macro("Food (Pantry)"))
  buffed("Increased Stamina", 99999)
  ok(macro("Food (Pantry)") == USE .. "2680", "not from food: " .. macro("Food (Pantry)"))
''',
"Well Fed is looked for by the game's own word for it": r'''
  spellNames[19705] = "Satt"
  bag[2680], bag[117] = 5, 5
  login()
  tick("food")
  buffed("Satt", 1248406)
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
  spellNames[19705] = nil
  reload()
  buffed("Well Fed", 1248406)
  ok(macro("Food (Pantry)") == USE .. "117", "English while the game gives no name: " .. macro("Food (Pantry)"))
''',
"Well Fed at login is seen without waiting for a buff to change": r'''
  macros = { { name = "Food (Pantry)", icon = 1, body = "#showtooltip" } }
  buffs = { { "Well Fed", 19705 } }
  bag[2680], bag[117] = 5, 5
  login({ macros = { food = true } })
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
''',
"Well Fed running out in a fight waits for its end": r'''
  bag[2680], bag[117] = 5, 5
  login()
  tick("food")
  buffed("Well Fed")
  fighting = true
  buffed()
  ok(macro("Food (Pantry)") == USE .. "117", "changed in a fight")
  fighting = false
  fire("PLAYER_REGEN_ENABLED")
  ok(macro("Food (Pantry)") == USE .. "2680", macro("Food (Pantry)"))
''',
"while the game hides your buffs, what was last seen counts, and ordinary food before that": r'''
  forever()
  bag[117], bag[2680] = 5, 5
  ITEMS_SRC = ITEMS_SRC:gsub("117:1:73;", "117:1:73;2680:1:73:b;")
  buffs, hidden = { { "Mark of the Wild", 1126 } }, true
  login()
  tick("food")
  ok(macro("Food (Pantry)") == USE .. "117", "never seen: " .. macro("Food (Pantry)"))
  hidden = false
  buffed()
  ok(macro("Food (Pantry)") == USE .. "2680", "seen: " .. macro("Food (Pantry)"))
  hidden = true
  buffed("Well Fed")
  have(117, 4)
  ok(macro("Food (Pantry)") == USE .. "2680", "as last seen: " .. macro("Food (Pantry)"))
  local said = cmd("debug")
  ok(said:find("Pantry: food buff on you: the game hides your buffs", 1, true), said)
''',
"a game that can't be asked about buffs uses ordinary food": r'''
  C_UnitAuras.GetAuraDataByIndex = nil
  bag[117], bag[2680] = 5, 5
  login()
  tick("food")
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
''',
"other buffs, and other people's, change nothing": r'''
  bag[117], bag[2680] = 5, 5
  login({ debug = true })
  tick("food")
  printed()
  local before = macroCalls
  buffed(); buffed("Arcane Intellect", 1459)
  fire("UNIT_AURA", "party1", {})
  ok(macroCalls == before and printed() == "", "written again: " .. printed())
  buffed("Well Fed")
  ok(printed() == 'Pantry (debug): food buff on you: Well Fed\nPantry (debug): macro "Food (Pantry)": now Tough Jerky (item 117)', "debug says so")
''',
"the Macros page follows Well Fed while it is open": r'''
  bag[117], bag[2680] = 5, 4
  login()
  tick("food")
  local row = macroPage().rows.food
  ok(row.now:GetText() == "now: Spiced Wolf Meat, 4", row.now:GetText())
  buffed("Well Fed")
  ok(row.now:GetText() == "now: Tough Jerky, 5", row.now:GetText())
''',
"a drink with a buff is only used when it is all you have": r'''
  level = 20
  bag[249866], bag[159] = 5, 5
  login()
  tick("water")
  ok(macro("Water (Pantry)") == USE .. "159", "weaker, but ordinary: " .. macro("Water (Pantry)"))
  have(159, 0)
  ok(macro("Water (Pantry)") == USE .. "249866", macro("Water (Pantry)"))
  buffed("Well Fed")
  ok(macro("Water (Pantry)") == USE .. "249866", "Well Fed or not: " .. macro("Water (Pantry)"))
''',
"of two as good, the one with the lower number, whatever the order of the list": r'''
  ITEMS_SRC = 'PantryItems = { classic = { food = "4540:1:61;117:1:61;3770:15:552;2287:5:244" } }'
  level = 20
  bag[4540], bag[117] = 5, 5
  login()
  tick("food")
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
  have(2287, 1); have(3770, 1)
  ok(macro("Food (Pantry)") == USE .. "3770", "the most health first: " .. macro("Food (Pantry)"))
''',
"food that isn't on the list is never used": r'''
  bag[17029] = 10
  login()
  tick("food")
  ok(macro("Food (Pantry)") == "#showtooltip", macro("Food (Pantry)"))
''',
"with none left the macro keeps pointing at the last one": r'''
  bag[117] = 1
  login()
  tick("food")
  have(117, 0)
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
  ok(macroRows():find("Food [x] (icon) nothing in your bags for it", 1, true), macroRows())
''',
"in a fight no macro is changed, and it catches up when the fight ends": r'''
  bag[117] = 5
  login({ debug = true })
  tick("food")
  levelUp(5)
  printed()
  fighting = true
  have(2287, 4)
  have(2287, 5)
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
  ok(printed() == "Pantry (debug): in a fight: the macros wait for it to end", "said once: " .. printed())
  fighting = false
  fire("PLAYER_REGEN_ENABLED")
  ok(macro("Food (Pantry)") == USE .. "2287", macro("Food (Pantry)"))
  ok(printed() == 'Pantry (debug): macro "Food (Pantry)": now Haunch of Meat (item 2287)', printed())
  fighting = true
  have(2287, 0)
  ok(printed() == "Pantry (debug): in a fight: the macros wait for it to end", "and once in the next fight: " .. printed())
''',
"a box can't be ticked or unticked in a fight": r'''
  bag[117] = 5
  login()
  fighting = true
  local box = macroPage().rows.food.tick
  box:Click()
  ok(printed() == "Pantry: macros can't be made in a fight. Try again after it.", printed())
  ok(macroNames() == "" and PantryDB.macros.food == false, "nothing made")
  ok(box:GetChecked() == false, "the box is as it was, at once")
  fighting = false
  tick("food")
  printed()
  fighting = true
  tick("food")
  ok(printed() == "Pantry: macros can't be removed in a fight. Try again after it.", printed())
  ok(macroNames() == "Food (Pantry)" and PantryDB.macros.food == true, "still there")
  ok(macroPage().rows.food.tick:GetChecked() == true, "the box is as it was")
''',
"unticking removes the macro, and only Pantry's": r'''
  macros = { { name = "Mine", icon = 1, body = "/dance" } }
  bag[117] = 5
  login()
  tick("food"); tick("water")
  ok(macroNames() == "Mine | Food (Pantry) | Water (Pantry)", macroNames())
  printed()
  tick("food")
  ok(macroNames() == "Mine | Water (Pantry)", macroNames())
  ok(printed() == 'Pantry: removed the macro "Food (Pantry)".', printed())
  ok(PantryDB.macros.food == false and PantryDB.macros.water == true, "saved")
  ok(macroRows():find("Food [ ] | Water [x] (icon)", 1, true), macroRows())
  ok(macros[1].body == "/dance", "yours is as it was")
''',
"a macro of that name already there is taken over, not made twice": r'''
  macros = { { name = "Food (Pantry)", icon = "INV_MISC_QUESTIONMARK", body = "#showtooltip" } }
  bag[117] = 5
  login()
  tick("food")
  ok(macroNames() == "Food (Pantry)", macroNames())
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
  ok(printed() == 'Pantry: the macro "Food (Pantry)" was already there. Pantry keeps it up to date from now on.', printed())
''',
"with the General tab full no macro is made": r'''
  for i = 1, 120 do macros[i] = { name = "M" .. i, icon = 1, body = "" } end
  bag[117] = 5
  login()
  tick("food")
  ok(#macros == 120 and not macro("Food (Pantry)"), "nothing made")
  ok(printed() == "Pantry: there is no room for another macro: the General tab holds 120. Delete one there and tick the box again.", printed())
  ok(PantryDB.macros.food == false and macroPage().rows.food.tick:GetChecked() == false, "the box is unticked again")
''',
"when the game refuses to make the macro, Pantry says so": r'''
  bag[117] = 5
  login()
  CreateMacro = function() error("no") end
  tick("food")
  ok(printed() == "Pantry: the game didn't make the macro.", printed())
  ok(PantryDB.macros.food == false and macroPage().rows.food.tick:GetChecked() == false, "the box is unticked again")
  CreateMacro = function() return nil end
  tick("food")
  ok(printed() == "Pantry: the game didn't make the macro.", printed())
  ok(PantryDB.macros.food == false, "still off")
''',
"a macro deleted by hand isn't made again, and the page says so": r'''
  bag[117] = 5
  login()
  tick("food")
  printed()
  table.remove(macros, 1)
  have(4540, 5)
  advance(1)
  ok(macroNames() == "", "made again: " .. macroNames())
  ok(macroRows():find("Food [x] its macro is gone: untick the box and tick it again", 1, true), macroRows())
  tick("food")
  ok(macroNames() == "" and PantryDB.macros.food == false, "unticking with no macro only unticks")
  ok(printed() == "", printed())
  tick("food")
  ok(macro("Food (Pantry)") == USE .. "117", "and ticking makes it again")
''',
"at login nothing is made, and a macro is brought up to date once the game has it": r'''
  macros = { { name = "Food (Pantry)", icon = "INV_MISC_QUESTIONMARK", body = USE .. "117" } }
  macrosLoaded = false
  bag[4540] = 5
  login({ macros = { food = true, water = true } })
  ok(#macros == 1 and macros[1].body == USE .. "117", "untouched while the game hasn't loaded the macros")
  macrosLoaded = true
  fire("UPDATE_MACROS")
  ok(macros[1].body == USE .. "4540", "then pointed at what you carry: " .. macros[1].body)
  ok(macroNames() == "Food (Pantry)", "and the water macro that isn't there isn't made: " .. macroNames())
  advance(5)
  ok(macroCalls == 1, "its own change doesn't set it off again: " .. macroCalls)
  reload()
  advance(5)
  ok(macroCalls == 1 and PantryDB.macros.food == true, "a reload changes nothing")
''',
"a macro is brought up to date when you log in": r'''
  macros = { { name = "Food (Pantry)", icon = "INV_MISC_QUESTIONMARK", body = USE .. "117" } }
  bag[4540] = 5
  login({ macros = { food = true } })
  ok(macros[1].body == USE .. "4540", macros[1].body)
''',
"a macro with Pantry's name is left alone while its box is unticked": r'''
  macros = { { name = "Water (Pantry)", icon = 1, body = "/dance" } }
  bag[117], bag[159] = 5, 5
  login({ debug = true })
  printed()
  have(4540, 5)
  fire("UPDATE_MACROS")
  ok(macros[1].body == "/dance" and macroCalls == 0, "changed: " .. macros[1].body)
  fighting = true
  have(4540, 6)
  ok(printed() == "", "and a fight holds nothing back, so nothing is said: " .. printed())
  fighting = false
  tick("food")
  have(159, 4)
  ok(macros[1].body == "/dance", "also with another macro switched on: " .. macros[1].body)
''',
"the Macros page keeps up while it is open, and is left alone while it is closed": r'''
  bag[117] = 5
  login()
  tick("food")
  local p = macroPage()
  local row = p.rows.food
  have(117, 4)
  ok(row.now:GetText() == "now: Tough Jerky, 4", "the bags changed: " .. row.now:GetText())
  table.remove(macros, 1)
  fire("UPDATE_MACROS")
  ok(row.now:GetText() == "its macro is gone: untick the box and tick it again" and not row.icon.shown, "the macro went: " .. row.now:GetText())
  p:Hide()
  row.now:SetText("as it was")
  have(117, 3)
  fire("UPDATE_MACROS")
  ok(row.now:GetText() == "as it was", "written while closed: " .. row.now:GetText())
''',
"each kind has its macro": r'''
  level = 20
  bag[2287], bag[1205], bag[929], bag[3385], bag[5511], bag[2581] = 1, 2, 3, 4, 1, 6
  login()
  for _, key in ipairs({ "food", "water", "potion", "mana", "stone", "bandage" }) do tick(key) end
  ok(macroNames() == "Food (Pantry) | Water (Pantry) | Potion (Pantry) | Mana (Pantry) | Stone (Pantry) | Bandage (Pantry)", macroNames())
  ok(macro("Food (Pantry)") == USE .. "2287" and macro("Water (Pantry)") == USE .. "1205", "food and water")
  ok(macro("Potion (Pantry)") == USE .. "929" and macro("Mana (Pantry)") == USE .. "3385", "potions")
  ok(macro("Stone (Pantry)") == USE .. "5511" and macro("Bandage (Pantry)") == USE .. "2581", "stone and bandage")
  ok(macroRows() == "Food [x] (icon) now: Haunch of Meat, 1 | Water [x] (icon) now: Melon Juice, 2 | Health potion [x] (icon) now: Healing Potion, 3"
     .. " | Mana potion [x] (icon) now: Lesser Mana Potion, 4 | Healthstone [x] (icon) now: Lesser Healthstone, 1 | Bandage [x] (icon) now: Heavy Linen Bandage, 6", macroRows())
''',
"water, potions and stones: the strongest your level can use": r'''
  level = 5
  bag[159], bag[1179], bag[1205] = 5, 5, 5
  bag[118], bag[858], bag[929] = 1, 1, 1
  bag[2455], bag[3385] = 2, 2
  bag[5512], bag[19004], bag[5511] = 1, 1, 1
  login()
  for _, key in ipairs({ "water", "potion", "mana", "stone" }) do tick(key) end
  ok(macro("Water (Pantry)") == USE .. "1179", macro("Water (Pantry)"))
  ok(macro("Potion (Pantry)") == USE .. "858", macro("Potion (Pantry)"))
  ok(macro("Mana (Pantry)") == USE .. "2455", macro("Mana (Pantry)"))
  ok(macro("Stone (Pantry)") == USE .. "19004", "the stone from a warlock with the talent: " .. macro("Stone (Pantry)"))
  levelUp(15)
  ok(macro("Water (Pantry)") == USE .. "1205" and macro("Potion (Pantry)") == USE .. "929", "at 15")
  ok(macro("Mana (Pantry)") == USE .. "3385" and macro("Stone (Pantry)") == USE .. "5511", "at 15")
''',
"a bandage the game says you can't use is passed over": r'''
  bag[1251], bag[2581], bag[3530] = 5, 5, 5
  unusable[3530] = true
  login()
  tick("bandage")
  ok(macro("Bandage (Pantry)") == USE .. "2581", macro("Bandage (Pantry)"))
  local real = C_Item.IsUsableItem
  C_Item.IsUsableItem = function() error("no") end
  have(3530, 4)
  ok(macro("Bandage (Pantry)") == USE .. "3530", "a question that fails counts as yes: " .. macro("Bandage (Pantry)"))
  C_Item.IsUsableItem = real
  have(3530, 3)
  ok(macro("Bandage (Pantry)") == USE .. "2581", "asked again: " .. macro("Bandage (Pantry)"))
  C_Item.IsUsableItem = nil
  have(3530, 2)
  ok(macro("Bandage (Pantry)") == USE .. "3530", "a game without the question counts as yes: " .. macro("Bandage (Pantry)"))
  IsUsableItem = function(id) return not unusable[id] end
  have(3530, 1)
  ok(macro("Bandage (Pantry)") == USE .. "2581", "the old name of the question is used too: " .. macro("Bandage (Pantry)"))
  unusable[3530] = nil
  have(3530, 5)
  ok(macro("Bandage (Pantry)") == USE .. "3530", "after First Aid went up: " .. macro("Bandage (Pantry)"))
''',
"only bandages are asked about": r'''
  bag[117], bag[159], bag[118], bag[5512] = 5, 5, 5, 1
  unusable[117], unusable[159], unusable[118], unusable[5512] = true, true, true, true
  login()
  for _, key in ipairs({ "food", "water", "potion", "stone" }) do tick(key) end
  ok(macro("Food (Pantry)") == USE .. "117" and macro("Stone (Pantry)") == USE .. "5512", "used all the same")
  ok(#usableAsked == 0, "asked about " .. list(usableAsked))
''',
"the picture on the page picks the macro up, but not in a fight": r'''
  macros = { { name = "Mine", icon = 1, body = "/dance" } }
  bag[117] = 5
  login()
  tick("food")
  printed()
  local icon = macroPage().rows.food.icon
  ok(tip(icon) == "Food | Drag this to an action bar.", tip(icon))
  icon:Drag("CENTER", 0, 0)
  ok(cursor and cursor[1] == "macro" and cursor[2] == 2, "picked up macro " .. tostring(cursor and cursor[2]))
  cursor = nil
  fighting = true
  icon:Drag("CENTER", 0, 0)
  ok(cursor == nil and printed() == "Pantry: a macro can't be picked up in a fight.", printed())
  fighting = false
  ok(not macroPage().rows.water.icon.shown, "no picture for a macro that isn't made")
''',
"on Forever the list is Forever's, and so is where the game says how many macros fit": r'''
  forever()
  bag[117], bag[252031], bag[159] = 5, 5, 5
  login()
  tick("food"); tick("water")
  ok(macro("Food (Pantry)") == USE .. "117", macro("Food (Pantry)"))
  ok(macro("Water (Pantry)") == USE .. "252031", "Forever's own water: " .. macro("Water (Pantry)"))
  Constants.MacroConsts.MAX_ACCOUNT_MACROS = 2
  printed()
  tick("potion")
  ok(printed() == "Pantry: there is no room for another macro: the General tab holds 2. Delete one there and tick the box again.", printed())
''',
"a game that doesn't say how many macros fit is taken to hold 120": r'''
  forever()
  Constants = nil
  for i = 1, 119 do macros[i] = { name = "M" .. i, icon = 1, body = "" } end
  bag[117] = 5
  login()
  tick("food")
  ok(#macros == 120, "the 120th is made")
  printed()
  tick("water")
  ok(printed() == "Pantry: there is no room for another macro: the General tab holds 120. Delete one there and tick the box again.", printed())
''',
"with no list for a kind its macro isn't made": r'''
  ITEMS_SRC = 'PantryItems = { classic = { food = "117:1:61" } }'
  bag[117], bag[159] = 5, 5
  login()
  tick("water")
  ok(printed() == "Pantry: there is no list of drinks for this game, so there is nothing to point a macro at.", printed())
  ok(macroNames() == "" and PantryDB.macros.water == false, "nothing made")
  tick("food")
  ok(macro("Food (Pantry)") == USE .. "117", "the kind with a list works")
''',
"a missing or broken list breaks nothing": r'''
  for _, src in ipairs({ false, 'PantryItems = "x"', 'PantryItems = { classic = 7 }', 'PantryItems = { classic = { food = 42 } }',
                         'PantryItems = { classic = { food = "x;;:::" } }', 'PantryItems = { forever = { food = "117:1:61" } }',
                         'PantryItems = { classic = { food = "117:1:61:x;117:1:61:cc;117:1;117:1:61:" } }' }) do
    ITEMS_SRC = src or nil
    macros = {}
    bag[117] = 5
    login()
    tick("food")
    ok(printed() == "Pantry: there is no list of food for this game, so there is nothing to point a macro at.", tostring(src) .. ": " .. printed())
    ok(macroNames() == "", "nothing made")
    ok(cmd("list") == "Pantry: nothing on the list. Type /pantry and drop an item on the window, or use /pantry add.", "the rest still works")
  end
''',
"saved macro switches that make no sense are put right": r'''
  login({ macros = "yes" })
  ok(type(PantryDB.macros) == "table" and PantryDB.macros.food == false, "a table of switches")
  login({ macros = { food = "on", water = true, cheese = true } })
  ok(PantryDB.macros.food == false and PantryDB.macros.water == true, "only true counts")
  ok(PantryDB.macros.cheese == nil, "and only the six kinds are kept")
''',
"debug says what each macro that is switched on points at": r'''
  macros = { { name = "Mine", icon = 1, body = "/dance" } }
  bag[117], bag[1251], bag[2581] = 5, 5, 5
  unusable[2581] = true
  login()
  ok(cmd("debug") == "Pantry: debug is on.", "nothing about macros with none switched on")
  cmd("debug")
  tick("food"); tick("bandage"); tick("water"); tick("potion")
  table.remove(macros, 5)
  local said = cmd("debug")
  local nl = string.char(10)
  ok(said == "Pantry: debug is on." .. nl
    .. 'Pantry: food buff on you: none' .. nl
    .. 'Pantry: macro "Food (Pantry)" (number 2): Tough Jerky (item 117), 5 in your bags' .. nl
    .. 'Pantry: macro "Water (Pantry)" (number 4): nothing in your bags for it' .. nl
    .. 'Pantry: macro "Potion (Pantry)": there is no macro of that name in the General tab' .. nl
    .. 'Pantry: macro "Bandage (Pantry)" (number 3): Linen Bandage (item 1251), 5 in your bags; passed over, the game says you can\'t use it: Heavy Linen Bandage', said)
''',
"the settings page says where the macros are, and the Macros page is under it": r'''
  login()
  ok(subpages.Macros and not subpages.Macros.shown, "a page called Macros, hidden until it is picked")
  ok(categories[1].registered, "Pantry's own page is still handed to the game")
  local found
  for _, t in ipairs(page().texts or {}) do if t:find("Macros page", 1, true) then found = t end end
  ok(found, "the settings page doesn't say where the macros are")
''',
"without pages under a settings page there is no Macros page, and debug says why": r'''
  Settings.RegisterCanvasLayoutSubcategory = nil
  login()
  ok(categories[1] and categories[1].registered, "Pantry's own page is there all the same")
  local said = cmd("debug")
  ok(said == "Pantry: debug is on." .. string.char(10) .. "Pantry: no Macros page: this game has no pages under a settings page", said)
  out = {}
  reload()
  ok(printed() == "Pantry: debug is on. /pantry debug or the settings page switches it off." .. string.char(10)
     .. "Pantry: no Macros page: this game has no pages under a settings page", "and at login: " .. printed())
''',
"the real list: buff food and conjured water at level 45, in both games": r'''
  ITEMS_SRC = REAL_ITEMS_SRC
  level = 45
  for _, id in ipairs({ 4457, 8077, 13935 }) do ITEMS[id] = ITEMS[id] or { name = "Item " .. id, stack = 20 } end
  bag[4457], bag[3770], bag[8766], bag[8077] = 5, 5, 30, 10
  for _, game in ipairs({ 11509, 16001 }) do
    tocVersion, macros = game, {}
    buffs = {}
    login()
    tick("food"); tick("water")
    ok(macro("Food (Pantry)") == USE .. "4457", game .. " Barbecued Buzzard Wing: " .. macro("Food (Pantry)"))
    ok(macro("Water (Pantry)") == USE .. "8077", game .. " Conjured Mineral Water: " .. macro("Water (Pantry)"))
    buffed("Well Fed")
    ok(macro("Food (Pantry)") == USE .. "3770", game .. " Mutton Chop: " .. macro("Food (Pantry)"))
  end
''',
"macro names fit the game's 16 letters, and the real list has every kind for both games": r'''
  ITEMS_SRC = REAL_ITEMS_SRC
  level = 60
  bag[8952], bag[8766], bag[13446], bag[13444], bag[9421], bag[14530] = 1, 1, 1, 1, 1, 1
  login()
  for _, key in ipairs({ "food", "water", "potion", "mana", "stone", "bandage" }) do tick(key) end
  ok(printed():find("no list", 1, true) == nil, printed())
  ok(macro("Potion (Pantry)") == USE .. "13446" and macro("Mana (Pantry)") == USE .. "13444", "major potions")
  ok(macro("Stone (Pantry)") == USE .. "9421" and macro("Bandage (Pantry)") == USE .. "14530", "stone and bandage")
  ok(macro("Water (Pantry)") == USE .. "8766", macro("Water (Pantry)"))
  ok(macro("Food (Pantry)") ~= "#showtooltip", "some food")
  for _, game in ipairs({ "classic", "forever" }) do
    for _, key in ipairs({ "food", "water", "potion", "mana", "stone", "bandage" }) do
      local text = PantryItems[game][key]
      ok(type(text) == "string" and text:find("^%d+:%d+:%d+"), game .. " " .. key)
      for entry in text:gmatch("[^;]+") do
        ok(entry:match("^%d+:%d+:%d+$") or entry:match("^%d+:%d+:%d+:c$")
           or ((key == "food" or key == "water") and entry:match("^%d+:%d+:%d+:[bf]$")), game .. " " .. key .. ": " .. entry)
      end
    end
  end
''',

# ---- the minimap button ------------------------------------------------------------------
"the minimap button opens and closes the window, and a right-click opens the settings": r'''
  login()
  local b = PantryMinimapButton
  ok(b and b:IsShown() and b.parent == Minimap, "no button on the minimap")
  local x, y = b.point[4], b.point[5]
  ok(b.point[2] == Minimap and math.abs(math.sqrt(x * x + y * y) - 75) < 1, "on the edge: " .. tostring(x) .. ", " .. tostring(y))
  b:Click()
  ok(PantryWindow.shown, "a left-click opens the window")
  b:Click()
  ok(not PantryWindow.shown, "and another closes it")
  b:Click("RightButton")
  ok(opened == 77 and not PantryWindow.shown, "a right-click opens the settings")
''',
"the minimap button's tooltip says how the list stands": r'''
  login({ tell = false }, { items = { { id = 17029, keep = 20 }, { id = 17032, keep = 5 }, { id = 17031, keep = 5 } } })
  have(17032, 5)
  local words = tip(PantryMinimapButton)
  ok(words:find("Pantry | 3 on your list, 2 running low | Telling in town: off | Left-click", 1, true) == 1, words)
  ok(words:find("Left-click", 1, true) and words:find("Right-click", 1, true) and words:find("Drag", 1, true), words)
  PantryDB.tell = true
  ok(tip(PantryMinimapButton):find(" | Telling in town: on | ", 1, true), "and with telling on")
''',
"the minimap button can be hidden": r'''
  login()
  local p = page()
  ok(p.minimap:GetChecked() == true, "the box on the settings page")
  p.minimap:Click()
  ok(not PantryMinimapButton:IsShown() and PantryDB.minimap.hide == true, "hidden and saved")
  reload()
  ok(not PantryMinimapButton:IsShown(), "still hidden after a reload")
  page().minimap:Click()
  ok(PantryMinimapButton:IsShown() and PantryDB.minimap.hide == false, "the box brings it back")
  ok(cmd("minimap") == "Pantry: the minimap button is hidden. /pantry minimap brings it back." and not PantryMinimapButton:IsShown(), "off")
  ok(categories[1].frame.minimap:GetChecked() == false, "and the box follows the command")
  ok(cmd("minimap") == "Pantry: the minimap button is showing." and PantryMinimapButton:IsShown(), "and on")
''',
"the minimap button is dragged round the minimap and stays there": r'''
  login()
  local b = PantryMinimapButton
  b.scripts.OnDragStart(b)
  cursorX, cursorY = 100, 300       -- straight above the minimap's middle
  b.scripts.OnUpdate(b)
  b.scripts.OnDragStop(b)
  ok(math.abs(b.point[4]) < 1 and math.abs(b.point[5] - 75) < 1, "at the top: " .. b.point[4] .. ", " .. b.point[5])
  ok(b.scripts.OnUpdate == nil, "it stops following the mouse")
  ok(math.abs(PantryDB.minimap.angle - 90) < 1, "saved: " .. PantryDB.minimap.angle)
  reload()
  ok(math.abs(PantryMinimapButton.point[5] - 75) < 1, "and it comes back there")
''',
"without a minimap everything else still works": r'''
  getmetatable(_G).__index.Minimap = nil   -- the game's own global: taken away behind the guard
  keeping(17029, 20)
  ok(PantryMinimapButton == nil, "no button")
  ok(cmd("minimap") == "Pantry: there is no minimap here to put a button on.", "what the command says")
  visit(wares(CANDLE))
  ok(bought() == "20 Sacred Candle", bought())
''',

# ---- the bank ----------------------------------------------------------------------------
"what is short comes out of the bank when it opens": r'''
  atBank()
  put(0, 1, 17029, 3); put(-1, 4, 17029, 20); put(5, 2, 17029, 20); put(-1, 5, 17032, 20)
  login(nil, { items = { { id = 17029, keep = 30, pull = true }, { id = 17032, keep = 5 } } })
  openBank()
  ok(moves() == "17 Sacred Candle out | 3 Sacred Candle out | 7 Sacred Candle out", moves())
  ok(carried(17029) == 30 and banked(17029) == 13, carried(17029) .. " carried, " .. banked(17029) .. " in the bank")
  ok(at(0, 1) == "20 Sacred Candle" and at(0, 2) == "10 Sacred Candle" and at(5, 2) == "13 Sacred Candle" and at(-1, 4) == "", "stacks are topped up before an empty slot is used")
  ok(printed() == "Pantry: took 27 Sacred Candle out of the bank.", printed())
  ok(carried(17032) == 0, "an item without the box is left where it is")
  closeBank()
  openBank()
  ok(moves() == "" and printed() == "", "nothing short the next time, so nothing moved or said")
''',
"what you carry over your number goes into the bank": r'''
  atBank()
  put(0, 1, 17029, 20); put(0, 2, 17029, 15); put(-1, 1, 17029, 18); put(0, 3, 17032, 9)
  login(nil, { items = { { id = 17029, keep = 20, push = true }, { id = 17032, keep = 5 } } })
  openBank()
  ok(moves() == "2 Sacred Candle in | 13 Sacred Candle in", moves())
  ok(carried(17029) == 20 and banked(17029) == 33 and carried(17032) == 9, carried(17029) .. " carried")
  ok(printed() == "Pantry: put 15 Sacred Candle in the bank.", printed())
  ok(cmd("bank") == "Pantry: nothing to move: what you carry matches your list.", "carrying just your number is no reason to put any away")
  fighting = true
  ok(cmd("bank") == "Pantry: nothing to move: what you carry matches your list.", "and with nothing to move, a fight isn't worth a word")
''',
"putting away comes first, and each box does only its own thing": r'''
  atBank()
  put(0, 1, 17029, 5); put(0, 2, 17032, 12); put(0, 3, 17031, 30); put(0, 4, 17026, 2)
  put(-1, 1, 17029, 20); put(-1, 2, 17031, 20); put(-1, 3, 17026, 20)
  login(nil, { items = { { id = 17029, keep = 15, pull = true }, { id = 17032, keep = 5, push = true },
                         { id = 17031, keep = 10, pull = true }, { id = 17026, keep = 10, push = true } } })
  openBank()
  ok(moves() == "7 Rune of Portals in | 10 Sacred Candle out", moves())
  ok(printed() == "Pantry: put 7 Rune of Portals in the bank.\nPantry: took 10 Sacred Candle out of the bank.", printed())
  ok(carried(17031) == 30 and carried(17026) == 2, "too many isn't put away without To bank, and too few isn't fetched without From bank")
''',
"an item with both boxes is kept at its number either way": r'''
  atBank()
  put(0, 1, 17029, 26); put(-1, 1, 17032, 20)
  login(nil, { items = { { id = 17029, keep = 20, pull = true, push = true }, { id = 17032, keep = 8, pull = true, push = true },
                         { id = 17031, keep = 0, push = true } } })
  put(0, 2, 17031, 4)
  openBank()
  ok(carried(17029) == 20 and carried(17032) == 8 and carried(17031) == 0, moves())
  ok(printed() == "Pantry: put 6 Sacred Candle and 4 Rune of Teleportation in the bank.\nPantry: took 8 Rune of Portals out of the bank.", printed())
''',
"the bank with less than you are short of gives what it has, and says no more": r'''
  atBank()
  put(-1, 1, 17029, 4)
  login(nil, { items = { { id = 17029, keep = 20, pull = true }, { id = 17032, keep = 5, pull = true } } })
  openBank()
  ok(carried(17029) == 4 and printed() == "Pantry: took 4 Sacred Candle out of the bank.", printed())
''',
"with full bags it takes out what fits and says what it couldn't": r'''
  pack({ [0] = 2, [-1] = 24 })
  put(0, 1, 17029, 3); put(0, 2, 9001, 20); put(-1, 1, 17029, 20); put(-1, 2, 17029, 20); put(-1, 3, 17032, 20)
  login(nil, { items = { { id = 17029, keep = 30, pull = true }, { id = 17032, keep = 5, pull = true } } })
  openBank()
  ok(carried(17029) == 20 and carried(17032) == 0, moves())
  ok(printed() == "Pantry: took 17 Sacred Candle out of the bank.\nPantry: couldn't take out 10 Sacred Candle and 5 Rune of Portals (your bags are full).", printed())
''',
"with a full bank it puts away what fits and says what it couldn't": r'''
  pack({ [0] = 16, [-1] = 2 })
  put(0, 1, 17029, 20); put(0, 2, 17029, 20); put(-1, 1, 17029, 15); put(-1, 2, 9001, 20)
  login(nil, { items = { { id = 17029, keep = 10, push = true } } })
  openBank()
  ok(carried(17029) == 35 and banked(17029) == 20, moves())
  ok(printed() == "Pantry: put 5 Sacred Candle in the bank.\nPantry: couldn't put away 25 Sacred Candle (the bank is full).", printed())
''',
"a quiver takes arrows and nothing else": r'''
  pack({ [0] = 1, [1] = 4, [-1] = 24 }, { [1] = 1 })
  put(0, 1, 9001, 20); put(-1, 1, 2515, 200); put(-1, 2, 2515, 200); put(-1, 3, 17029, 20)
  login(nil, { items = { { id = 2515, keep = 400, pull = true }, { id = 17029, keep = 20, pull = true } } })
  openBank()
  ok(at(1, 1) == "200 Sharp Arrow" and at(1, 2) == "200 Sharp Arrow", "the arrows went into the quiver: " .. moves())
  ok(printed() == "Pantry: took 400 Sharp Arrow out of the bank.\nPantry: couldn't take out 20 Sacred Candle (your bags are full).", printed())
''',
"one move at a time, each waiting for the game": r'''
  atBank()
  put(0, 1, 17029, 3); put(-1, 4, 17029, 20); put(5, 2, 17029, 20)
  login(nil, { items = { { id = 17029, keep = 30, pull = true } } })
  bankOpen = true
  fire("BANKFRAME_OPENED")
  ok(moves() == "17 Sacred Candle out", "only the first move so far")
  fire("BAG_UPDATE_DELAYED"); fire("ITEM_LOCK_CHANGED", 0, 1)
  ok(moves() == "" and printed() == "", "nothing more while the game still has the slots locked")
  advance(0.15)
  ok(moves() == "3 Sacred Candle out", "the next as soon as the game lets go")
  advance(30)
  ok(carried(17029) == 30 and printed() == "Pantry: took 27 Sacred Candle out of the bank.", printed())
''',
"closing the bank stops the moving": r'''
  atBank()
  put(0, 1, 17029, 3); put(-1, 4, 17029, 20); put(5, 2, 17029, 20)
  login(nil, { items = { { id = 17029, keep = 30, pull = true } } })
  bankOpen = true
  fire("BANKFRAME_OPENED")
  closeBank()
  advance(30)
  ok(moves() == "17 Sacred Candle out", "nothing after the first move: " .. moves())
  ok(printed() == "Pantry: took 17 Sacred Candle out of the bank.\nPantry: the bank closed before everything was moved.", printed())
  openBank()
  ok(carried(17029) == 30 and printed() == "Pantry: took 10 Sacred Candle out of the bank.", "the next visit does the rest: " .. printed())
''',
"holding Shift while the bank opens moves nothing": r'''
  atBank()
  put(-1, 1, 17029, 20)
  login(nil, { items = { { id = 17029, keep = 20, pull = true } } })
  openBank(true)
  ok(moves() == "" and printed() == "", moves() .. printed())
  shift = false
  ok(cmd("bank") == "" and moves() == "20 Sacred Candle out", "/pantry bank does it while the bank is open")
  advance(30)
  ok(printed() == "Pantry: took 20 Sacred Candle out of the bank.", printed())
  ok(cmd("bank") == "Pantry: nothing to move: what you carry matches your list.", "and says so when there is nothing to do")
  closeBank()
  ok(cmd("bank") == "Pantry: open your bank first.", "and wants the bank open")
''',
"nothing is moved in a fight, or with something on the mouse": r'''
  atBank()
  put(-1, 1, 17029, 20)
  login(nil, { items = { { id = 17029, keep = 20, pull = true } } })
  fighting = true
  openBank()
  ok(moves() == "" and printed() == "Pantry: nothing is moved in the bank during a fight.", printed())
  closeBank()
  fighting = false
  carry(9001)
  openBank()
  ok(moves() == "" and cursor ~= nil, "the mouse is left alone")
  ok(printed() == "Pantry: you are holding something, so nothing was moved in the bank. /pantry bank tries again.", printed())
  cursor = nil
  cmd("bank"); advance(30)
  ok(carried(17029) == 20, "and then it goes")
''',
"a move the game doesn't make is given up, and said": r'''
  atBank()
  put(-1, 1, 17029, 20); put(-1, 2, 17032, 20)
  login(nil, { items = { { id = 17029, keep = 20, pull = true }, { id = 17032, keep = 5, pull = true } } })
  refuseMoves = true
  openBank()
  ok(carried(17029) == 0 and carried(17032) == 0, "nothing moved")
  ok(printed() == "Pantry: couldn't take out 20 Sacred Candle (the game didn't move it).\nPantry: stopped there. /pantry bank tries again.", printed())
  refuseMoves, slowGame = false, true
  cmd("bank"); advance(30)
  ok(printed() == "Pantry: took 20 Sacred Candle out of the bank.\nPantry: stopped there. /pantry bank tries again.", "it stops too when the game never lets go of the slots: " .. printed())
  ok(moves() == "20 Sacred Candle out", "after the one move: " .. moves())
''',
"a thing that moves up is fetched as the version for your level": r'''
  level = 15
  atBank()
  put(0, 1, 1205, 5); put(0, 2, 1179, 20); put(-1, 1, 1179, 20); put(-1, 2, 1205, 20)
  login(nil, { items = { { id = 1179, keep = 20, pull = true, push = true } } })
  openBank()
  ok(moves() == "15 Melon Juice out", moves())
  ok(carried(1179) == 20, "the weaker one you still carry is left alone")
''',
"two lines for the same thing are moved once": r'''
  level = 15
  atBank()
  put(-1, 1, 1205, 20); put(-1, 2, 1205, 20)
  login(nil, { items = { { id = 1179, keep = 20, pull = true }, { id = 1205, keep = 20, pull = true } } })
  openBank()
  ok(moves() == "20 Melon Juice out", moves())
''',
"on Forever the bank is its tabs, and only this character's": r'''
  forever()
  pack({ [0] = 16, [6] = 98, [7] = 98 })
  put(0, 1, 17029, 20); put(0, 2, 17029, 10); put(7, 50, 17032, 20); put(6, 1, 9001, 20)
  login(nil, { items = { { id = 17029, keep = 20, push = true }, { id = 17032, keep = 5, pull = true } } })
  openBank()
  ok(moves() == "10 Sacred Candle in | 5 Rune of Portals out", moves())
  ok(at(6, 2) == "10 Sacred Candle" and at(7, 50) == "15 Rune of Portals", "in the first tab with room")
''',
"an item the game hasn't loaded is moved a whole stack at a time into empty slots": r'''
  atBank()
  put(0, 1, 17029, 3); put(-1, 1, 17029, 20); put(-1, 2, 17029, 20)
  unloaded[17029] = true
  login(nil, { items = { { id = 17029, keep = 30, pull = true } } })
  openBank()
  ok(moves() == "20 Sacred Candle out | 7 Sacred Candle out", "no topping up of a stack whose size isn't known: " .. moves())
  ok(at(0, 2) == "20 Sacred Candle" and at(0, 3) == "7 Sacred Candle", at(0, 2) .. ", " .. at(0, 3))
''',
"the smallest stack is taken from, so whole stacks stay whole": r'''
  atBank()
  put(0, 1, 17029, 20); put(0, 2, 17029, 6); put(-1, 3, 17032, 20); put(5, 1, 17032, 4)
  login(nil, { items = { { id = 17029, keep = 20, push = true }, { id = 17032, keep = 4, pull = true } } })
  openBank()
  ok(moves() == "6 Sacred Candle in | 4 Rune of Portals out", moves())
  ok(at(0, 1) == "20 Sacred Candle" and at(0, 2) == "4 Rune of Portals" and at(-1, 3) == "20 Rune of Portals", at(0, 1) .. ", " .. at(0, 2))
''',
"a move isn't done until the stacks have changed": r'''
  atBank()
  put(0, 1, 17029, 3); put(-1, 4, 17029, 20); put(5, 2, 17029, 20); put(0, 5, 17032, 9)
  login(nil, { items = { { id = 17029, keep = 30, pull = true }, { id = 17032, keep = 5, push = true } } })
  lateBags = true
  openBank()
  ok(moves() == "4 Rune of Portals in | 17 Sacred Candle out | 3 Sacred Candle out | 7 Sacred Candle out", moves())
  ok(carried(17029) == 30 and carried(17032) == 5 and banked(17032) == 4, carried(17029) .. " and " .. carried(17032) .. " carried")
  ok(printed() == "Pantry: put 4 Rune of Portals in the bank.\nPantry: took 27 Sacred Candle out of the bank.", printed())
''',
"an item the game won't pick up or put down is left where it was": r'''
  atBank()
  put(0, 1, 17029, 3); put(-1, 1, 17029, 20); put(-1, 2, 17032, 20)
  login(nil, { items = { { id = 17029, keep = 20, pull = true }, { id = 17032, keep = 5, pull = true } } })
  deadMouse = true
  bankOpen = true
  fire("BANKFRAME_OPENED")
  ok(printed() == "Pantry: couldn't take out 17 Sacred Candle (the game didn't move it).\nPantry: stopped there. /pantry bank tries again.", "said at once: " .. printed())
  ok(moves() == "" and cursor == nil, "nothing was asked of the game after that")
  stickyMouse = true
  ok(cmd("bank") == "Pantry: couldn't take out 17 Sacred Candle (the game didn't move it).\nPantry: stopped there. /pantry bank tries again.", "the same when it stays on the mouse")
  ok(cursor == nil and slotsOf[-1][1].locked == nil and banked(17029) == 20, "and it is put back")
  advance(30)
  ok(printed() == "" and moves() == "", "nothing more comes of it")
''',
"a stack the game has locked is left alone": r'''
  atBank()
  put(0, 1, 17029, 3); put(0, 2, 17029, 4); put(-1, 1, 17029, 6); put(-1, 2, 17029, 20)
  slotsOf[0][1].locked = true; slotsOf[-1][1].locked = true
  login(nil, { items = { { id = 17029, keep = 17, pull = true } } })
  openBank()
  ok(moves() == "10 Sacred Candle out", moves())
  ok(at(0, 2) == "14 Sacred Candle" and at(-1, 2) == "10 Sacred Candle", at(0, 2) .. ", " .. at(-1, 2))
''',
"a line without a box doesn't stand in the way of one with": r'''
  level = 15
  atBank()
  put(-1, 1, 1205, 20)
  login(nil, { items = { { id = 1179, keep = 20 }, { id = 1205, keep = 10, pull = true } } })
  openBank()
  ok(moves() == "10 Melon Juice out", moves())
''',
"it waits for each of the two slots": r'''
  atBank()
  put(0, 1, 17029, 5); put(-1, 1, 17029, 20); put(-1, 2, 17032, 20)
  login(nil, { items = { { id = 17029, keep = 25, pull = true }, { id = 17032, keep = 5, pull = true } } })
  slowGame = "to"
  openBank()
  ok(moves() == "15 Sacred Candle out", "the slot it went to stays locked: " .. moves())
  ok(printed() == "Pantry: took 15 Sacred Candle out of the bank.\nPantry: stopped there. /pantry bank tries again.", printed())
  closeBank()
  slotsOf[0][1].locked = nil
  slowGame = "from"
  openBank()
  ok(moves() == "5 Sacred Candle out", "the slot it came from stays locked: " .. moves())
  ok(printed() == "Pantry: took 5 Sacred Candle out of the bank.\nPantry: stopped there. /pantry bank tries again.", printed())
''',
"the bags changing is looked at straight away": r'''
  atBank()
  put(0, 1, 17029, 3); put(-1, 4, 17029, 20); put(5, 2, 17029, 20)
  login(nil, { items = { { id = 17029, keep = 30, pull = true } } })
  lateBags = true
  bankOpen = true
  fire("BANKFRAME_OPENED")
  advance(0.25)
  ok(moves() == "17 Sacred Candle out", "the slots are free but the stacks haven't changed: " .. moves())
  advance(0.1)
  ok(moves() == "3 Sacred Candle out", "the next move the moment they have: " .. moves())
  advance(30)
  printed()
''',
"what couldn't be moved anyway isn't blamed on the bank closing": r'''
  pack({ [0] = 2, [-1] = 24 })
  put(0, 1, 9001, 20); put(0, 2, 17032, 3); put(-1, 1, 17029, 20); put(-1, 2, 17032, 20)
  login(nil, { items = { { id = 17029, keep = 20, pull = true }, { id = 17032, keep = 10, pull = true } } })
  bankOpen = true
  fire("BANKFRAME_OPENED")
  closeBank()
  advance(30)
  ok(printed() == "Pantry: took 7 Rune of Portals out of the bank.\nPantry: couldn't take out 20 Sacred Candle (your bags are full).", printed())
''',
"/pantry bank says when it is already moving, and when the bank has nothing for you": r'''
  atBank()
  put(-1, 1, 17029, 20); put(-1, 2, 17029, 20)
  login(nil, { items = { { id = 17029, keep = 40, pull = true }, { id = 17032, keep = 5, pull = true } } })
  bankOpen = true
  fire("BANKFRAME_OPENED")
  ok(cmd("bank") == "Pantry: already moving things in the bank.", "while it is at it")
  fire("BANKFRAME_OPENED")
  advance(30)
  ok(moves() == "20 Sacred Candle out | 20 Sacred Candle out", "a second opening changes nothing: " .. moves())
  ok(printed() == "Pantry: took 40 Sacred Candle out of the bank.", printed())
  ok(cmd("bank") == "Pantry: nothing to move: the bank has none of what you are short of.", "short of runes, and the bank has none")
''',
"the bank closing as the last thing moves is not worth a word": r'''
  atBank()
  put(-1, 1, 17029, 20); put(0, 1, 17032, 9)
  login(nil, { items = { { id = 17029, keep = 20, pull = true } } })
  bankOpen = true
  fire("BANKFRAME_OPENED")
  closeBank()
  ok(printed() == "", "it waits for the move it had asked for")
  advance(30)
  ok(printed() == "Pantry: took 20 Sacred Candle out of the bank.", printed())
  PantryCharDB.items[1] = { id = 17032, keep = 5, buy = "always", pull = false, push = true }
  refuseMoves = true
  bankOpen = true
  fire("BANKFRAME_OPENED")
  closeBank()
  advance(30)
  ok(printed() == "Pantry: the bank closed before everything was moved.", "a move that never came isn't blamed on the game once the bank is shut: " .. printed())
  ok(cmd("bank") == "Pantry: open your bank first.", "and nothing is left running")
''',
"/pantry bank with no box ticked says so": r'''
  atBank()
  put(-1, 1, 17029, 20)
  keeping(17029, 20)
  openBank()
  ok(moves() == "" and printed() == "", "nothing by itself")
  ok(cmd("bank") == "Pantry: nothing on your list has From bank or To bank ticked. Type /pantry for the list.", "what the command says")
''',
"each item has a From bank and a To bank box": r'''
  keeping(17029, 20, 17032, 5)
  local w = win()
  ok(PantryCharDB.items[1].pull == false and PantryCharDB.items[1].push == false, "both off to start with")
  w.rows[1].pull:Click()
  w.rows[2].push:Click()
  ok(PantryCharDB.items[1].pull == true and PantryCharDB.items[1].push == false and PantryCharDB.items[2].push == true, "saved")
  ok(rows() == "Sacred Candle have 0 keep 20 from bank | Rune of Portals have 0 keep 5 to bank", rows())
  ok(tip(w.rows[1].pull):find("take out", 1, true) and tip(w.rows[1].push):find("put away", 1, true), "each says what it does")
  reload()
  win()
  ok(rows() == "Sacred Candle have 0 keep 20 from bank | Rune of Portals have 0 keep 5 to bank", "kept over a reload: " .. rows())
  PantryWindow.rows[1].pull:Click()
  ok(PantryCharDB.items[1].pull == false and rows():find("Sacred Candle have 0 keep 20 | ", 1, true) == 1, "and off again")
''',
"the bank boxes change the item their row shows": r'''
  local a = {}
  for i = 1, 11 do a[#a + 1] = 9000 + i; a[#a + 1] = i end
  keeping(unpack(a))
  local w = win()
  for _ = 1, 3 do w:Wheel(-1) end
  w.rows[8].pull:Click(); w.rows[7].push:Click()
  ok(PantryCharDB.items[11].pull == true and PantryCharDB.items[10].push == true, "the last two")
  ok(PantryCharDB.items[8].pull == false and PantryCharDB.items[7].push == false, "not the ones those rows showed first")
''',
"a list saved before the bank boxes leaves the bank alone": r'''
  login(nil, { items = { { id = 17029, keep = 20 }, { id = 17032, keep = 5, pull = "yes", push = 1 }, { id = 17031, keep = 5, pull = true, push = true } } })
  local t = {}
  for _, it in ipairs(PantryCharDB.items) do t[#t + 1] = tostring(it.pull) .. "/" .. tostring(it.push) end
  ok(list(t) == "false/false | false/false | true/true", list(t))
  cmd("add 17026 5")
  ok(PantryCharDB.items[4].pull == false and PantryCharDB.items[4].push == false, "a new item starts with both off")
''',
"debug says what it finds in the bank and what it moves": r'''
  atBank()
  put(0, 1, 17029, 3); put(-1, 4, 17029, 20)
  login({ debug = true }, { items = { { id = 17029, keep = 10, pull = true } } })
  printed()
  openBank()
  local said = printed()
  ok(said:find("bank: bags -1 (24 slots), 5 (12 slots)" .. string.char(10), 1, true), said)
  ok(said:find("bank: Sacred Candle: you carry 3 of 10, taking out 7", 1, true), said)
  ok(said:find("bank: 7 Sacred Candle from bag -1 slot 4 to bag 0 slot 1", 1, true), said)
''',
}

failed = 0
for name, body in SCENARIOS.items():
    L = lua51.LuaRuntime()
    L.globals().ADDON_SRC = ADDON
    L.globals().REAL_ITEMS_SRC = ITEMS_LUA
    try:
        L.execute(MOCK)
        L.execute(GUARD)
        L.execute(body)
        L.execute('assert(#violations == 0, "the addon did something the game punishes or refuses: " .. table.concat(violations, "; "))')
        L.execute('assert(not (cursor and cursor.from), "the addon left an item on the mouse")')
        print("PASS", name)
    except Exception as e:
        failed += 1
        print("FAIL", name, "->", str(e).splitlines()[0])

# ---- the tool that makes PantryItems.lua -------------------------------------------------
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / "tools"))
import json
import pantry_items


def tool(name, check):
    global failed
    try:
        check()
        print("PASS", name)
    except Exception as e:
        failed += 1
        print("FAIL", name, "->", (str(e) or type(e).__name__).splitlines()[0])


def row(item, page, *lines):
    return "%d\t%s\t%s" % (item, page, " | ".join(lines) + " |")


EAT = "Use: Restores 61.2 health over 18 sec. Must remain seated while eating."
FULL = "\n".join([
    row(117, "food-and-drinks", "Tough Jerky", "Item Level 5", EAT, "Max Stack: 20"),
    row(159, "food-and-drinks", "Refreshing Spring Water", "Use: Restores 151.2 mana over 18 sec. Must remain seated while drinking."),
    row(118, "potions", "Minor Healing Potion", "Use: Restores 70 to 90 health. (2 Min Cooldown)"),
    row(2455, "potions", "Minor Mana Potion", "Requires Level 5", "Use: Restores 140 to 180 mana. (2 Min Cooldown)"),
    row(5512, "name:Healthstone", "Minor Healthstone", "Conjured Item", "Use: Instantly restores 100 life. (2 Min Cooldown)"),
    row(1251, "bandages", "Linen Bandage", "Requires First Aid (1)", "Use: Heals 66 damage over 6 sec."),
])


def kept(extra, kind):
    return [(i["id"], i["level"], i["amount"], i["conjured"]) for i in pantry_items.parse(FULL + "\n" + extra)[kind]]


def check_file():
    data = json.loads(pantry_items.DATA.read_text(encoding="utf-8"))
    assert pantry_items.lua(data) == ITEMS_LUA, "run tools/pantry_items.py"
    for game in pantry_items.GAMES:
        for kind in pantry_items.KINDS:
            assert data[game][kind], "%s has no %s" % (game, kind)


def check_plain():
    got = pantry_items.parse(FULL)
    assert [(i["id"], i["level"], i["amount"], i["conjured"]) for i in got["food"]] == [(117, 1, 61, False)], got["food"]
    assert got["food"][0]["name"] == "Tough Jerky"
    assert [(i["id"], i["amount"]) for i in got["water"]] == [(159, 151)], got["water"]
    assert [(i["id"], i["amount"]) for i in got["potion"]] == [(118, 80)], "the middle of the range: %r" % got["potion"]
    assert [(i["id"], i["level"], i["amount"]) for i in got["mana"]] == [(2455, 5, 160)], got["mana"]
    assert [(i["id"], i["amount"], i["conjured"]) for i in got["stone"]] == [(5512, 100, True)], got["stone"]
    assert [(i["id"], i["amount"]) for i in got["bandage"]] == [(1251, 66)], got["bandage"]


def check_left_out():
    fed = " If you spend at least 10 seconds eating you will become well fed and gain 2 Stamina and Spirit for 15 min."
    for extra, kind in [
        (row(17198, "food-and-drinks", "Egg Nog", EAT + fed + " Also packs quite a kick."), "food"),
        (row(13810, "food-and-drinks", "Blessed Sunfruit", "Requires Level 45", "Requires Argent Dawn - Revered", EAT + " Also increases your Strength by 10 for 10 min."), "food"),
        (row(903, "food-and-drinks", "Odd Pie", EAT + " Also turns you into a frog for 10 min."), "food"),
        (row(19994, "food-and-drinks", "Harvest Fruit", "Use: Restores 2% of your health per second for 25 sec. Must remain seated while eating."), "food"),
        (row(11951, "food-and-drinks", "Whipper Root Tuber", "Use: Restores 700 to 900 health. (2 Min Cooldown)"), "potion"),
        (row(17348, "potions", "Major Healing Draught", "Use: Restores 980 to 1260 health. This item may only be used in PvP Battlegrounds. (2 Min Cooldown)"), "potion"),
        (row(18253, "potions", "Major Rejuvenation Potion", "Use: Restores 1440 to 1760 mana and health. (2 Min Cooldown)"), "potion"),
        (row(18253, "potions", "Major Rejuvenation Potion", "Use: Restores 1440 to 1760 mana and health. (2 Min Cooldown)"), "mana"),
        (row(4596, "potions", "Discolored Healing Potion", "Use: Restores 140 to 180 health instantly; however you also suffer 25% of that amount over time."), "potion"),
        (row(20066, "bandages", "Arathi Basin Runecloth Bandage", "Use: Heals 1360 damage over 8 sec. Usable only inside Arathi Basin."), "bandage"),
        (row(900, "food-and-drinks", "[PH] Test Bread", EAT), "food"),
        (row(901, "food-and-drinks", "Two Uses", EAT, "Use: Restores 151.2 mana over 18 sec. Must remain seated while drinking."), "food"),
        (row(902, "potions", "Jerky Potion", EAT), "food"),
    ]:
        assert len(kept(extra, kind)) == 1, "kept as %s: %s" % (kind, extra)


def check_both():
    extra = row(13724, "food-and-drinks", "Enriched Manna Biscuit", "Requires Level 45",
                "Use: Restores 2,148 health and 4,410 mana over 30 sec. Must remain seated while eating.")
    assert (13724, 45, 2148, False) in kept(extra, "food"), kept(extra, "food")
    assert (13724, 45, 4410, False) in kept(extra, "water"), kept(extra, "water")
    extra = row(5349, "food-and-drinks", "Conjured Muffin", "Conjured Item", EAT)
    assert (5349, 1, 61, True) in kept(extra, "food"), kept(extra, "food")


def check_buffs():
    def got(extra, kind):
        return [(i["id"], i["level"], i["amount"], i.get("buff")) for i in pantry_items.parse(FULL + "\n" + extra)[kind]][1:]

    eat = "Use: Restores 665 health over 24 sec. Must remain seated while eating."
    drink = "Use: Restores 1,679.4 mana over 27 sec. Must remain seated while drinking."
    xp = " for 15 min. Additionally, experience gained from kills is increased by 5%."
    for extra, kind, want in [
        (row(1017, "food-and-drinks", "Seasoned Wolf Kabob", "Requires Level 15", eat + " If you spend at least 10 seconds eating you will become well fed and gain 6 Stamina and Spirit for 15 min."), "food", (1017, 15, 665, "fed")),
        (row(1017, "food-and-drinks", "Seasoned Wolf Kabob", "Requires Level 15", eat + " If you spend at least 10 sec eating, you will become well fed and gain 5 Agility" + xp), "food", (1017, 15, 665, "fed")),
        (row(13928, "food-and-drinks", "Grilled Squid", "Requires Level 35", eat + " If you spend at least 10 sec eating, you will become well fed and gain 1% Critical Strike chance" + xp), "food", (13928, 35, 665, "fed")),
        (row(4593, "food-and-drinks", "Bristle Whisker Catfish", "Requires Level 15", eat + " If you spend at least 10 sec eating, you will become well fed and gain 8 Fishing Skill" + xp), "food", (4593, 15, 665, "skill")),
        (row(13934, "food-and-drinks", "Mightfish Steak", "Requires Level 45", eat + " Also increases your Stamina by 10 for 10 min."), "food", (13934, 45, 665, "fed")),
        (row(13928, "food-and-drinks", "Grilled Squid", "Requires Level 35", eat + " If you eat for 10 seconds will also increase your Agility by 10 for 10 min."), "food", (13928, 35, 665, "fed")),
        (row(13931, "food-and-drinks", "Nightfin Soup", "Requires Level 35", eat + " Also restores 8 Mana every 5 seconds for 10 min."), "food", (13931, 35, 665, "fed")),
        (row(249868, "food-and-drinks", "Triage Tea", "Requires Level 25", drink + " If you spend at least 10 sec eating, you will become well fed and gain 22 Healing Power" + xp), "water", (249868, 25, 1679, "fed")),
        (row(10841, "food-and-drinks", "Goldthorn Tea", "Requires Level 25", drink + " If you spend at least 10 sec drinking, you will become well fed and gain 15 Herbalism skill" + xp), "water", (10841, 25, 1679, "skill")),
    ]:
        assert got(extra, kind) == [want], "%s: %r" % (kind, got(extra, kind))
    both = row(21072, "food-and-drinks", "Smoked Sagefish", "Requires Level 10", "Use: Restores 378.0 health and 567 mana over 21 sec. Must remain seated while eating. If you spend at least 10 seconds eating you will become well fed and gain 3 Mana every 5 seconds for 15 min.")
    assert got(both, "food") == [(21072, 10, 378, "fed")] and got(both, "water") == [(21072, 10, 567, "fed")], got(both, "food")
    expiring = row(268912, "food-and-drinks", "Expiring Crab Cake", "Conjured Item", eat + " If you spend at least 10 sec eating, you will become well fed and gain 3 Stamina" + xp)
    assert pantry_items.packed(pantry_items.parse(FULL + "\n" + expiring)["food"]) == "117:1:61;268912:1:665:b", "conjured, and the buff counts"
    everything = pantry_items.parse(FULL + "\n" + both + "\n" + row(4593, "food-and-drinks", "Catfish", eat + " If you spend at least 10 sec eating, you will become well fed and gain 8 Fishing Skill" + xp))
    assert pantry_items.packed(everything["food"]) == "117:1:61;4593:1:665:f;21072:10:378:b", pantry_items.packed(everything["food"])


def check_packed():
    got = pantry_items.parse(FULL + "\n" + row(5349, "food-and-drinks", "Conjured Muffin", "Conjured Item", EAT))
    assert pantry_items.packed(got["food"]) == "117:1:61;5349:1:61:c", pantry_items.packed(got["food"])
    text = pantry_items.lua({"classic": got, "forever": got})
    assert text.startswith("-- ") and "PantryItems = {" in text and '    food = "117:1:61;5349:1:61:c",' in text, text
    assert text.count("  classic = {") == 1 and text.count("  forever = {") == 1, text


def check_refuses():
    for bad in ["", "117\tfood-and-drinks", "x\tfood-and-drinks\tTough Jerky | " + EAT, "117\tshoes\tTough Jerky | " + EAT,
                FULL.split("\n")[0]]:
        try:
            pantry_items.parse(bad)
        except pantry_items.ItemsError:
            continue
        raise AssertionError("took %r" % bad[:40])


tool("PantryItems.lua is what the tool makes of data/pantry_items.json", check_file)
tool("the tool keeps plain food, water, potions, stones and bandages", check_plain)
tool("the tool leaves out anything with a catch", check_left_out)
tool("the tool marks food and drink with a buff, and apart from it what only helps a skill", check_buffs)
tool("the tool puts what restores both in both lists, and marks conjured items", check_both)
tool("the tool writes each item as id:level:amount", check_packed)
tool("the tool refuses text that isn't a list of items, or that lacks a kind", check_refuses)
print("failed:", failed)
sys.exit(1 if failed else 0)

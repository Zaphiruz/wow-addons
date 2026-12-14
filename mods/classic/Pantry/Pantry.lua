-- Pantry: keeps you stocked. You list the things you want in your bags and
-- how many of each; when a merchant window opens Pantry buys what is short,
-- and when you walk into town it tells you what is running low. At the bank
-- it fetches what is short and puts away what is over, for the things you
-- tick. The list is in Pantry's own window, which the minimap button and
-- /pantry open. It also keeps a macro each for your best food, water,
-- potions, healthstone and bandage, for the ones you tick on its Macros page.
local ADDON = ...

local MAX_ITEMS = 50        -- things the list holds
local MAX_KEEP = 9999       -- the most of one thing you can ask to keep
local CARD_ROWS = 6         -- things the notice names before "and N more"
local SHOWN = 10            -- seconds the notice stays on screen
local LOGIN_WAIT = 5        -- seconds after logging in before looking at the bags
local DEFAULT_AT = { "TOP", 0, -180 }    -- where the notice starts
local DEFAULT_WIN = { "CENTER", 0, 0 }   -- where the window starts
local MACRO_KEYS = { "food", "water", "potion", "mana", "stone", "bandage" }

local db, cdb               -- PantryDB (the account's), PantryCharDB (this character's)
local debugging = false
local ready = false         -- set once logging in has gone through
local level = 1             -- your character's level
local panel, panelCategory, panelError
local macrosError           -- why there is no Macros page, when there isn't
local windowError
local W = {}                -- what one part of the file needs from a later one

-- On Forever the game can answer with a "secret" value that addons may show
-- but not look at: comparing one is an error. So everything that can be one
-- is checked first. Classic Era has no issecretvalue.
local function isSecret(v) return issecretvalue ~= nil and issecretvalue(v) end

local function say(fmt, ...) print("|cffe6c15aPantry|r: " .. format(fmt, ...)) end
local function dbg(fmt, ...)
  if debugging then print("|cffe6c15aPantry|r |cff999999(debug)|r: " .. format(fmt, ...)) end
end

---------------------------------------------------------------------------
-- Items, bags and money
---------------------------------------------------------------------------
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
-- How many are in your bags. The bank isn't counted.
local function itemCount(id)
  local get = (C_Item and C_Item.GetItemCount) or GetItemCount
  local n = get and get(id)
  return type(n) == "number" and n or 0
end
-- How many are in your bank, open or not: the game counts bags and bank
-- together when asked to. On Forever that is your character's own bank, not
-- the account's. None when the game gives no number for it.
local function bankCount(id)
  local get = (C_Item and C_Item.GetItemCount) or GetItemCount
  local n = get and get(id, true)
  if type(n) ~= "number" then return 0 end
  return math.max(0, n - itemCount(id))
end
-- How many fit in one bag slot, or nil while the game doesn't know the item.
local function itemStack(id)
  local get = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if not get then return nil end
  local _, _, _, _, _, _, _, stack = get(id)
  if type(stack) == "number" and stack >= 1 then return stack end
end
-- Ask the game to load an item's details, once.
local requested = {}
local function requestItem(id)
  if requested[id] then return end
  requested[id] = true
  if not (C_Item and C_Item.RequestLoadItemDataByID) then return end
  if C_Item.DoesItemExistByID and not C_Item.DoesItemExistByID(id) then return end
  pcall(C_Item.RequestLoadItemDataByID, id)
end
-- An item's name for a message: its number until the game has the name.
local function nameOf(id)
  local name = itemName(id)
  if type(name) == "string" and name ~= "" then return name end
  requestItem(id)
  return "item " .. id
end
-- The level an item asks for: the game's own answer, or ours until the game
-- has loaded the item.
local function needLevel(id, ours)
  local get = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if get then
    local _, _, _, _, need = get(id)
    if type(need) == "number" then return need end
  end
  requestItem(id)
  return ours
end

-- Empty slots in your ordinary bags. A quiver, a soul bag or a herb bag
-- only takes its own kind of thing, so those aren't counted.
local function freeSlots()
  local get = (C_Container and C_Container.GetContainerNumFreeSlots) or GetContainerNumFreeSlots
  if not get then return math.huge end  -- no way to look: the game itself refuses what doesn't fit
  local n = 0
  for bag = 0, 4 do
    local ok, free, family = pcall(get, bag)
    if ok and type(free) == "number" and (family == nil or family == 0) then n = n + free end
  end
  return n
end

-- Copper as "1g 20s 50c", leaving out what is nought.
local function coins(copper)
  copper = math.max(0, math.floor(copper))
  local t = {}
  local g, s, c = math.floor(copper / 10000), math.floor(copper % 10000 / 100), copper % 100
  if g > 0 then t[#t + 1] = g .. "g" end
  if s > 0 then t[#t + 1] = s .. "s" end
  if c > 0 or #t == 0 then t[#t + 1] = c .. "c" end
  return table.concat(t, " ")
end

-- "a", "a and b", "a, b and c".
local function listed(t)
  if #t <= 1 then return t[1] or "" end
  return table.concat(t, ", ", 1, #t - 1) .. " and " .. t[#t]
end

---------------------------------------------------------------------------
-- Lines: things that come in better versions as you level
---------------------------------------------------------------------------
-- Each line is one kind of thing from its weakest version to its best, with
-- the level each asks for (the game's own answer is used when it has one).
-- Item numbers and levels are from Wowhead, the same in Classic Era and
-- Forever. The last two lines are Forever's own, made by cooking.
local FOOD = { 1, 5, 15, 25, 35, 45 }
local AMMO = { 1, 10, 25, 40 }
local LINES = {
  { levels = FOOD, 159, 1179, 1205, 1708, 1645, 8766 },               -- water
  { levels = FOOD, 4540, 4541, 4542, 4544, 4601, 8950 },              -- bread
  { levels = FOOD, 117, 2287, 3770, 3771, 4599, 8952 },               -- meat
  { levels = FOOD, 2070, 414, 422, 1707, 3927, 8932 },                -- cheese
  { levels = FOOD, 787, 4592, 4593, 4594, 21552, 8957 },              -- fish
  { levels = FOOD, 4536, 4537, 4538, 4539, 4602, 8953 },              -- fruit
  { levels = FOOD, 4604, 4605, 4606, 4607, 4608, 8948 },              -- mushrooms
  { levels = AMMO, 2512, 2515, 3030, 11285 },                         -- arrows
  { levels = AMMO, 2516, 2519, 3033, 11284 },                         -- bullets
  { levels = FOOD, 249865, 249866, 249867, 249868, 249869, 249870 },  -- tea
  { levels = FOOD, 249871, 249872, 249873, 249874, 249875, 249876 },  -- smoothies
}
local lineOf = {}  -- item number -> { line, place in it }
for _, line in ipairs(LINES) do
  for i, id in ipairs(line) do lineOf[id] = { line = line, index = i } end
end

-- The version of a thing on the list that Pantry keeps you in now: the best
-- one your level allows, and never one below the one you listed. It is the
-- listed one itself for a thing with no line, or with its Move up box
-- unticked. This is the only version that is bought: a merchant without it
-- sells you nothing in its place.
local function current(it)
  local at = it.up and lineOf[it.id]
  if not at then return it.id end
  local line = at.line
  for j = #line, at.index + 1, -1 do
    if needLevel(line[j], line.levels[j]) <= level then return line[j] end
  end
  return it.id
end

---------------------------------------------------------------------------
-- Settings and the list
---------------------------------------------------------------------------
local function bool(v, default)
  if type(v) == "boolean" then return v end
  return default
end
local function whole(v, lo, hi, default)
  if type(v) ~= "number" or v ~= v then return default end
  v = math.floor(v)
  if v < lo or v > hi then return default end
  return v
end
local function clampKeep(v) return math.max(0, math.min(MAX_KEEP, math.floor(v))) end
-- Where a frame sits: { point, x, y, the screen's point it hangs from }.
local function place(v, default)
  if type(v) == "table" and type(v[1]) == "string" and type(v[2]) == "number" and type(v[3]) == "number"
     and (v[4] == nil or type(v[4]) == "string") then
    return v
  end
  return { default[1], default[2], default[3] }
end

local function loadSettings()
  if type(PantryDB) ~= "table" then PantryDB = {} end
  if type(PantryCharDB) ~= "table" then PantryCharDB = {} end
  db, cdb = PantryDB, PantryCharDB
  db.debug = db.debug == true
  db.tell = bool(db.tell, true)
  db.stay = bool(db.stay, true)                -- the notice stays up while you are in a city or an inn
  db.pct = whole(db.pct, 0, 100, 100)          -- an item is low below this share of what you keep
  db.limit = whole(db.limit, 0, 999999, 0)     -- gold spent at one merchant at most; 0: no limit
  db.floor = whole(db.floor, 0, 999999, 0)     -- gold never spent
  db.at = place(db.at, DEFAULT_AT)
  db.win = place(db.win, DEFAULT_WIN)
  if type(db.minimap) ~= "table" then db.minimap = {} end
  if type(db.minimap.hide) ~= "boolean" then db.minimap.hide = false end
  if type(db.minimap.angle) ~= "number" then db.minimap.angle = 200 end  -- left, a little below the middle
  -- Which macros Pantry keeps. They are in the macro window's General tab,
  -- which every character shares, so the switches are the account's too.
  local macros = type(db.macros) == "table" and db.macros or {}
  db.macros = {}
  for _, key in ipairs(MACRO_KEYS) do db.macros[key] = macros[key] == true end
  -- The list: { id, keep, buy, up, pull, push } for each thing, in the
  -- order they were added. buy is "always", "low" (only once it is low),
  -- "stock" (all a merchant has of a thing in short supply) or "never"; up
  -- buys the better version when your level allows; pull fetches it from
  -- the bank, push puts what is over away.
  -- Before 0.4.0 buying and moving up were switches for the whole list,
  -- saved for the account (db.buy, db.up). A character's list takes them
  -- over the first time it loads; the old values stay where they are for
  -- the characters still to come.
  local old = cdb.v ~= 2
  local wasBuy, wasUp = db.buy ~= false, db.up ~= false
  local items, seen = {}, {}
  for _, it in ipairs(type(cdb.items) == "table" and cdb.items or {}) do
    if type(it) == "table" and type(it.id) == "number" and it.id > 0 and it.id == math.floor(it.id)
       and type(it.keep) == "number" and it.keep == it.keep and not seen[it.id] and #items < MAX_ITEMS then
      seen[it.id] = true
      local buy = (it.buy == "low" or it.buy == "stock" or it.buy == "never") and it.buy or "always"
      local up = bool(it.up, true)
      if old then
        up = wasUp
        if not wasBuy then buy = "never" end
      end
      items[#items + 1] = { id = it.id, keep = clampKeep(it.keep), buy = buy, up = up,
                            pull = it.pull == true, push = it.push == true }
    end
  end
  cdb.items = items
  cdb.v = 2
  debugging = db.debug
end

-- Bring the settings page and the window up to date.
local function refresh()
  W.refreshPage()
  W.refreshMacros()
  W.refreshWindow()
  W.townLook()
end

-- A switch the window and the settings page share.
local function setSwitch(key, on)
  db[key] = on and true or false
  refresh()
end

-- Where an item is on the list. A thing on the list that moves up stands
-- for every version of its kind: the third answer says it was that.
local function find(id)
  for i, it in ipairs(cdb.items) do
    if it.id == id then return i, it end
  end
  local at = lineOf[id]
  if not at then return nil end
  for i, it in ipairs(cdb.items) do
    local other = it.up and lineOf[it.id]
    if other and other.line == at.line then return i, it, true end
  end
end

-- Put an item on the list, or change how many of it to keep. With no
-- number a new item is kept by the stack. Returns what to say.
local function addItem(id, keep)
  local _, it, kin = find(id)
  if it then
    if keep then it.keep = keep end
  else
    if #cdb.items >= MAX_ITEMS then return format("the list is full (%d items). Take one off first.", MAX_ITEMS) end
    it = { id = id, keep = keep or itemStack(id) or 20, buy = "always", up = true, pull = false, push = false }
    tinsert(cdb.items, it)
  end
  refresh()
  local msg
  if kin then
    msg = format("keeping %d %s, which is on the list already and is the same kind of thing as %s.", it.keep, nameOf(it.id), nameOf(id))
  else
    msg = format("keeping %d %s.", it.keep, nameOf(it.id))
  end
  local now = current(it)
  if now ~= it.id then msg = msg .. format(" At your level Pantry buys %s instead.", nameOf(now)) end
  return msg
end

local function removeItem(id)
  local i, it = find(id)
  if not i then return format("%s isn't on the list.", nameOf(id)) end
  tremove(cdb.items, i)
  refresh()
  return format("%s is off the list.", nameOf(it.id))
end

-- What is running low: { id, have, keep, bank } for each thing you have
-- less of than the share of what you keep that the settings ask for (none
-- at 0%). A thing that moves up is counted as the version for your level.
-- have is what you carry; bank is what your bank holds besides, which
-- doesn't make a thing less low.
local function lowItems()
  local low, seen = {}, {}
  for _, it in ipairs(cdb.items) do
    local id = current(it)
    local have = itemCount(id)
    if not seen[id] and it.keep > 0 and have * 100 < it.keep * db.pct then
      low[#low + 1] = { id = id, have = have, keep = it.keep, bank = bankCount(id) }
    end
    seen[id] = true
  end
  return low
end

---------------------------------------------------------------------------
-- Buying at a merchant
---------------------------------------------------------------------------
-- What the merchant asks for the thing in a place on their list: the price
-- of one go, how many one go gives, how many are left (-1: no end to them),
-- whether it can be bought, and whether it costs something other than money.
local function merchantItem(i)
  if C_MerchantFrame and C_MerchantFrame.GetItemInfo then
    local info = C_MerchantFrame.GetItemInfo(i)
    if type(info) ~= "table" then return nil end
    return info.price, info.stackCount, info.numAvailable, info.isPurchasable, info.hasExtendedCost
  elseif GetMerchantItemInfo then
    local _, _, price, bundle, available, purchasable, _, extended = GetMerchantItemInfo(i)
    return price, bundle, available, purchasable, extended
  end
end

-- Buy what is short of everything on the list that this merchant sells,
-- in the list's order, as far as the money, the settings and the bags allow.
local function shop()
  local count = GetMerchantNumItems and GetMerchantNumItems() or 0
  local sells = {}
  for i = 1, count do
    local id = GetMerchantItemID and GetMerchantItemID(i)
    if type(id) == "number" and not sells[id] then sells[id] = i end
  end
  local budget = db.limit > 0 and db.limit * 10000 or math.huge
  local spare = (GetMoney and GetMoney() or 0) - db.floor * 10000
  local free = freeSlots()
  local spent = 0
  local got, left, reasons, done = {}, {}, {}, {}
  for _, it in ipairs(cdb.items) do
    local id = current(it)
    local i, have = sells[id], itemCount(id)
    local name = nameOf(id)
    local short = it.keep - have
    if id ~= it.id then dbg("%s: at level %d it is %s", nameOf(it.id), level, name) end
    if not i then
      dbg("%s: not sold here", name)
    elseif done[id] then
      dbg("%s: bought for another line of the list already", name)
    elseif it.buy == "never" then
      dbg("%s: set never to buy", name)
    else
      local price, bundle, available, purchasable, extended = merchantItem(i)
      local limited = type(available) == "number" and available >= 0
      -- Stock up: all the merchant has of a thing in short supply, whatever
      -- you carry. With no end to them it tops up as Always does.
      local all = it.buy == "stock" and limited
      if short <= 0 and not all then
        dbg("%s: you have %d of %d", name, have, it.keep)
      elseif it.buy == "low" and have * 100 >= it.keep * db.pct then
        dbg("%s: you have %d of %d, not low enough to buy", name, have, it.keep)
      elseif type(price) ~= "number" or price <= 0 or purchasable == false or extended then
        dbg("%s: place %d, not sold for money or not for you", name, i)
      else
        done[id] = true
        bundle = (type(bundle) == "number" and bundle >= 1) and bundle or 1
        -- Something sold one at a time can be asked for by the number, up
        -- to what the merchant gives at once. A bundle is bought the way a
        -- right-click buys it: one bundle each time.
        local atOnce = 1
        if bundle == 1 then
          local most = GetMerchantItemMaxStack and GetMerchantItemMaxStack(i)
          atOnce = (type(most) == "number" and most >= 1) and most or 1
        end
        local goes, asked, why
        if all then
          goes, asked = available, available * bundle
        else
          goes, asked = math.ceil(short / bundle), short  -- enough bundles to reach the number
          if limited and goes > available then goes, why = available, "the merchant has no more" end
        end
        local stack = itemStack(id) or 1
        local room = math.floor(free * stack / bundle)
        if goes > room then goes, why = room, "your bags are full" end
        local can = math.floor((math.min(budget, spare) - spent) / price)
        if can < goes then
          goes = math.max(0, can)
          if budget <= spare then
            why = "over your spending limit of " .. coins(db.limit * 10000)
          elseif db.floor > 0 then
            why = "you keep " .. coins(db.floor * 10000)
          else
            why = "not enough money"
          end
        end
        dbg("%s: place %d, %s for %d, up to %d at once, %s; you have %d of %d, %sbuying %d", name, i, coins(price), bundle, atOnce,
            limited and (available .. " left") or "no end to them", have, it.keep, all and "stocking up, " or "", goes * bundle)
        if goes > 0 then
          if bundle > 1 then
            for _ = 1, goes do BuyMerchantItem(i) end
          else
            local n = goes
            while n > 0 do
              local q = math.min(n, atOnce)
              BuyMerchantItem(i, q)
              n = n - q
            end
          end
          spent = spent + goes * price
          free = free - math.ceil(goes * bundle / stack)
          got[#got + 1] = goes * bundle .. " " .. name
        end
        if why then
          if not left[why] then
            left[why] = {}
            reasons[#reasons + 1] = why
          end
          tinsert(left[why], asked - goes * bundle .. " " .. name)
        end
      end
    end
  end
  if #got > 0 then say("bought %s for %s.", listed(got), coins(spent)) end
  for _, why in ipairs(reasons) do say("left out %s (%s).", listed(left[why]), why) end
end

---------------------------------------------------------------------------
-- The notice: a small card on screen that names what is running low
--
-- Walking into a city or an inn brings it up, with one line in chat. While
-- you are there it stays, kept up to date with your bags, and it goes when
-- you leave or when nothing is low any more. A click sends it away until
-- you next walk in. Anywhere else (/pantry check), and with the "keep it
-- up" box unticked, it goes by itself after a while.
---------------------------------------------------------------------------
do
  local WIDTH, LINE, HEAD = 190, 18, 14
  local card
  local moving = false      -- being moved: it stays, and a drag takes it along
  local token = 0           -- counts each showing, so an old timer hides nothing
  local pinned = false      -- up for as long as you are in town: no timer takes it
  local away = false        -- clicked away: it stays away until you next walk in

  -- Whether the notice is to stay up where you are now.
  local function staying() return db.tell and db.stay and W.inTown() end

  local function build()
    card = CreateFrame("Frame", "PantryNotice", UIParent)
    card:SetSize(WIDTH, 6 + HEAD)
    card:SetPoint(db.at[1], UIParent, db.at[4] or db.at[1], db.at[2], db.at[3])
    card:SetFrameStrata("HIGH")
    card:SetClampedToScreen(true)
    card:SetMovable(true)
    card:EnableMouse(true)
    card:RegisterForDrag("LeftButton")
    card.back = card:CreateTexture(nil, "BACKGROUND")
    card.back:SetAllPoints()
    card.back:SetColorTexture(0.04, 0.04, 0.05, 0.8)
    card.stripe = card:CreateTexture(nil, "BORDER")
    card.stripe:SetPoint("TOPLEFT", card, "TOPLEFT", 0, 0)
    card.stripe:SetPoint("BOTTOMLEFT", card, "BOTTOMLEFT", 0, 0)
    card.stripe:SetWidth(3)
    card.stripe:SetColorTexture(1, 0.82, 0, 1)
    card.title = card:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
    card.title:SetPoint("TOPLEFT", card, "TOPLEFT", 9, -4)
    card.rows = {}
    for i = 1, CARD_ROWS do
      local y = -(3 + HEAD + (i - 1) * LINE + 1)
      local row = {}
      -- A black square with the picture a pixel inside it, its rounded border cut off.
      row.edge = card:CreateTexture(nil, "ARTWORK")
      row.edge:SetSize(16, 16)
      row.edge:SetPoint("TOPLEFT", card, "TOPLEFT", 8, y)
      row.edge:SetColorTexture(0, 0, 0, 1)
      row.icon = card:CreateTexture(nil, "OVERLAY")
      row.icon:SetPoint("TOPLEFT", row.edge, "TOPLEFT", 1, -1)
      row.icon:SetPoint("BOTTOMRIGHT", row.edge, "BOTTOMRIGHT", -1, 1)
      row.icon:SetTexCoord(0.08, 0.92, 0.08, 0.92)
      row.text = card:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
      row.text:SetPoint("LEFT", row.edge, "RIGHT", 5, 0)
      row.text:SetJustifyH("LEFT")
      card.rows[i] = row
    end
    card.more = card:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    card:SetScript("OnMouseUp", function(self, button)
      if not moving then
        self:Hide()
        pinned, away = false, true
      elseif button == "RightButton" then
        W.endMove()
      end
    end)
    card:SetScript("OnDragStart", function(self)
      if moving then self:StartMoving() end
    end)
    card:SetScript("OnDragStop", function(self)
      self:StopMovingOrSizing()
      if not moving then return end
      local point, _, onScreen, x, y = self:GetPoint()
      if type(point) == "string" and type(x) == "number" and type(y) == "number" then
        db.at = { point, x, y, type(onScreen) == "string" and onScreen or nil }
      end
    end)
    card:Hide()
  end

  -- Fill the card with what is low and put it on screen.
  local function show(low)
    if not card then build() end
    card.title:SetText(moving and "Drag me, then right-click" or "Running low")
    local width, lines = WIDTH, 0
    for i, row in ipairs(card.rows) do
      local it = low[i]
      if it then
        lines = i
        row.icon:SetTexture(itemIcon(it.id))
        row.text:SetText(format("%s |cffff6050%d|r of %d%s", nameOf(it.id), it.have, it.keep,
          it.bank > 0 and format("  |cff999999%d in bank|r", it.bank) or ""))
        local wide = row.text:GetStringWidth()
        if type(wide) == "number" then width = math.max(width, 8 + 16 + 5 + wide + 8) end
      end
      row.edge:SetShown(it ~= nil)
      row.icon:SetShown(it ~= nil)
      row.text:SetShown(it ~= nil)
    end
    local y = 3 + HEAD + lines * LINE
    local extra
    if #low > CARD_ROWS then
      extra = format("and %d more", #low - CARD_ROWS)
    elseif #low == 0 then
      extra = "Nothing is low right now"
    end
    if extra then
      card.more:SetText(extra)
      card.more:ClearAllPoints()
      card.more:SetPoint("TOPLEFT", card, "TOPLEFT", 9, -(y + 1))
      card.more:Show()
      y = y + HEAD
    else
      card.more:Hide()
    end
    card:SetSize(width, y + 3)
    card:Show()
    token = token + 1
    local was = pinned
    pinned = not moving and staying()
    if pinned then
      if not was then dbg("the notice stays up while you are here") end
      return
    end
    -- It goes by itself after a while, unless it was shown again since.
    local mine = token
    C_Timer.After(SHOWN, function()
      if mine == token and not moving and card:IsShown() then card:Hide() end
    end)
  end

  -- Say what is running low, in chat and on the card. Returns false when
  -- nothing is.
  function W.notice()
    away = false
    local low = lowItems()
    if #low == 0 then
      if card and not moving then
        card:Hide()
        pinned = false
      end
      return false
    end
    local t = {}
    for i, it in ipairs(low) do
      t[i] = format("%s %d of %d%s", nameOf(it.id), it.have, it.keep, it.bank > 0 and format(" (%d in bank)", it.bank) or "")
    end
    say("running low: %s.", table.concat(t, ", "))
    for _, it in ipairs(low) do dbg("%s: %d in your bags, %d in your bank", nameOf(it.id), it.have, it.bank) end
    show(low)
    return true
  end

  -- Keeps the notice right while you are in town, without a word in chat:
  -- up when something is low, gone when nothing is, and gone when you have
  -- left. Called whenever your bags, your list or where you are changes.
  function W.townLook()
    if moving then return end
    if not staying() then
      if pinned then
        pinned = false
        card:Hide()
        dbg("you left: the notice goes")
      end
      return
    end
    if away then return end
    local low = lowItems()
    if #low > 0 then
      show(low)
    elseif pinned then
      pinned = false
      card:Hide()
    end
  end

  -- Moving the notice: it comes up and stays until you are done.
  function W.move()
    if moving then
      W.endMove()
      return
    end
    moving = true
    show(lowItems())
    say("drag the notice where you want it, then right-click it or type /pantry move again.")
  end
  function W.endMove()
    if not moving then return end
    moving = false
    token = token + 1
    card:StopMovingOrSizing()
    card:Hide()
    pinned = false
    say("the notice stays there.")
    W.townLook()
  end
end

---------------------------------------------------------------------------
-- Debug
---------------------------------------------------------------------------
local function switchDebug(on)
  db.debug = on and true or false
  debugging = db.debug
  say("debug is %s.", debugging and "on" or "off")
  if debugging and panelError then say("no settings page: %s", panelError) end
  if debugging and windowError then say("no window: %s", windowError) end
  if debugging and macrosError then say("no Macros page: %s", macrosError) end
  if debugging then W.macrosSay() end
  if panel then panel.debug:SetChecked(debugging) end
end

---------------------------------------------------------------------------
-- Pieces the window and the settings page are both made of
---------------------------------------------------------------------------
local function words(parent, text, x, y, font)
  local s = parent:CreateFontString(nil, "ARTWORK", font or "GameFontHighlight")
  s:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
  s:SetJustifyH("LEFT")
  s:SetText(text)
  return s
end

local function check(parent, text, x, y, fn, font)
  local box = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
  box:SetSize(24, 24)
  box:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
  box.label = parent:CreateFontString(nil, "ARTWORK", font or "GameFontHighlight")
  box.label:SetPoint("LEFT", box, "RIGHT", 2, 0)
  box.label:SetText(text)
  box:SetScript("OnClick", function(self) fn(self:GetChecked() and true or false) end)
  return box
end

-- A box for a whole number. What is typed counts on Enter or on clicking
-- away; anything that isn't a number puts the old one back.
local function number(parent, width, letters, get, set)
  local box = CreateFrame("EditBox", nil, parent, "InputBoxTemplate")
  box:SetSize(width, 20)
  box:SetAutoFocus(false)
  box:SetMaxLetters(letters)
  local function apply(self)
    local v = tonumber(self:GetText())
    if v and v == v then set(math.floor(v)) end
    local now = get()
    self:SetText(now and tostring(now) or "")
  end
  box:SetScript("OnEnterPressed", function(self)
    apply(self)
    self:ClearFocus()
  end)
  box:SetScript("OnEditFocusLost", apply)
  box:SetScript("OnEscapePressed", function(self)
    local now = get()
    self:SetText(now and tostring(now) or "")
    self:ClearFocus()
  end)
  return box
end

local function setText(box, text)
  if box:HasFocus() == true then return end  -- being typed in: left alone
  box:SetText(text)
end

-- A few words that come up while the mouse is over a frame.
local function hint(frame, title, ...)
  local lines = { ... }
  frame:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText(title)
    for _, line in ipairs(lines) do GameTooltip:AddLine(line, 1, 1, 1, true) end
    GameTooltip:Show()
  end)
  frame:SetScript("OnLeave", function() GameTooltip:Hide() end)
end

---------------------------------------------------------------------------
-- The window: the list and each item's own settings, with your bags still open
---------------------------------------------------------------------------
do
  local ROWS, ROW_H, WIDTH = 8, 24, 600
  local TOP = 74            -- from the window's top edge down to the first row
  local BUY = { always = "Always", low = "When low", stock = "Stock up", never = "Never" }
  local NEXT = { always = "low", low = "stock", stock = "never", never = "always" }
  local window
  local offset = 0          -- how far down the list the window is scrolled

  -- The item on the mouse goes on the list. Returns whether there was one.
  local function takeCursor()
    local kind, id = GetCursorInfo()
    if kind ~= "item" or type(id) ~= "number" then return false end
    ClearCursor()
    say("%s", addItem(id))
    return true
  end

  -- Bring the window up to date. Only while it is open.
  function W.refreshWindow()
    local w = window
    if not (w and w:IsVisible()) then return end
    w.tell:SetChecked(db.tell)
    local n = #cdb.items
    offset = math.max(0, math.min(offset, n - ROWS))
    for i, r in ipairs(w.rows) do
      local it = cdb.items[offset + i]
      if it then
        local id = current(it)
        r.icon:SetTexture(itemIcon(id))
        r.name:SetText(nameOf(id) .. (id ~= it.id and " |cff808080(moved up)|r" or ""))
        r.have:SetText(tostring(itemCount(id)))
        setText(r.keep, tostring(it.keep))
        r.buy:SetText(BUY[it.buy])
        r.up:SetChecked(it.up)
        r.up:SetShown(lineOf[it.id] ~= nil)  -- only things that come in better versions
        r.pull:SetChecked(it.pull)
        r.push:SetChecked(it.push)
        r.frame:Show()
      else
        r.frame:Hide()
      end
    end
    w.empty:SetShown(n == 0)
    w.range:SetText(n > 0 and format("%d to %d of %d", offset + 1, math.min(n, offset + ROWS), n) or "")
  end

  function W.buildWindow()
    local w = CreateFrame("Frame", "PantryWindow", UIParent)
    w:SetSize(WIDTH, TOP + ROWS * ROW_H + 38)
    w:SetPoint(db.win[1], UIParent, db.win[4] or db.win[1], db.win[2], db.win[3])
    w:SetFrameStrata("MEDIUM")
    w:SetToplevel(true)
    w:SetClampedToScreen(true)
    w:SetMovable(true)
    w:EnableMouse(true)
    w:RegisterForDrag("LeftButton")
    w:Hide()
    tinsert(UISpecialFrames, "PantryWindow")  -- Escape closes it

    local edge = w:CreateTexture(nil, "BACKGROUND")
    edge:SetAllPoints()
    edge:SetColorTexture(0.6, 0.5, 0.2, 1)
    local back = w:CreateTexture(nil, "BORDER")
    back:SetPoint("TOPLEFT", 1, -1)
    back:SetPoint("BOTTOMRIGHT", -1, 1)
    back:SetColorTexture(0.05, 0.05, 0.06, 0.95)
    local title = w:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    title:SetPoint("TOPLEFT", w, "TOPLEFT", 10, -8)
    title:SetText("Pantry")

    w.close = CreateFrame("Button", nil, w, "UIPanelButtonTemplate")
    w.close:SetSize(22, 20)
    w.close:SetPoint("TOPRIGHT", w, "TOPRIGHT", -6, -5)
    w.close:SetText("x")
    w.close:SetScript("OnClick", function() w:Hide() end)
    w.settings = CreateFrame("Button", nil, w, "UIPanelButtonTemplate")
    w.settings:SetSize(70, 20)
    w.settings:SetPoint("RIGHT", w.close, "LEFT", -4, 0)
    w.settings:SetText("Settings")
    w.settings:SetScript("OnClick", function() W.openSettings() end)

    w.tell = check(w, "Tell me in town when something is running low", 8, -28, function(v) setSwitch("tell", v) end, "GameFontHighlightSmall")

    words(w, "Item", 36, -58, "GameFontDisableSmall")
    words(w, "Have", 222, -58, "GameFontDisableSmall")
    words(w, "Keep", 268, -58, "GameFontDisableSmall")
    words(w, "Buy", 346, -58, "GameFontDisableSmall")
    words(w, "Move up", 396, -58, "GameFontDisableSmall")
    words(w, "From bank", 448, -58, "GameFontDisableSmall")
    words(w, "To bank", 512, -58, "GameFontDisableSmall")
    w.empty = words(w, "Nothing yet. Pick up an item from your bags and drop it on this window.", 14, -(TOP + 6), "GameFontDisable")

    w.rows = {}
    for i = 1, ROWS do
      local r = {}
      local function shown() return cdb.items[offset + i] end
      r.frame = CreateFrame("Frame", nil, w)
      r.frame:SetSize(WIDTH - 16, ROW_H)
      r.frame:SetPoint("TOPLEFT", w, "TOPLEFT", 8, -TOP - (i - 1) * ROW_H)
      r.icon = r.frame:CreateTexture(nil, "ARTWORK")
      r.icon:SetSize(18, 18)
      r.icon:SetPoint("LEFT", r.frame, "LEFT", 2, 0)
      r.icon:SetTexCoord(0.08, 0.92, 0.08, 0.92)
      r.name = r.frame:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      r.name:SetPoint("LEFT", r.icon, "RIGHT", 6, 0)
      r.name:SetWidth(180)
      r.name:SetJustifyH("LEFT")
      r.name:SetWordWrap(false)
      r.have = r.frame:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      r.have:SetPoint("LEFT", r.frame, "LEFT", 208, 0)
      r.have:SetWidth(40)
      r.have:SetJustifyH("CENTER")
      r.keep = number(r.frame, 40, 4,
        function()
          local it = shown()
          return it and it.keep
        end,
        function(v)
          local it = shown()
          if it then it.keep = clampKeep(v) end
        end)
      r.keep:SetPoint("LEFT", r.frame, "LEFT", 262, 0)
      r.buy = CreateFrame("Button", nil, r.frame, "UIPanelButtonTemplate")
      r.buy:SetSize(76, 20)
      r.buy:SetPoint("LEFT", r.frame, "LEFT", 312, 0)
      r.buy:SetScript("OnClick", function()
        local it = shown()
        if not it then return end
        it.buy = NEXT[it.buy]
        refresh()
      end)
      hint(r.buy, "Buy",
        "Always: top up to your number at any merchant who sells it.",
        "When low: only once it is low enough for the notice, then fill up to your number.",
        "Stock up: when a merchant has only a few to sell, buy all of them, even over your number. Otherwise as Always.",
        "Never: not bought. Pantry still tells you when it is low.",
        "Click to change.")
      -- A tick box for one of the item's own switches.
      local function box(key, x, title, ...)
        local b = CreateFrame("CheckButton", nil, r.frame, "UICheckButtonTemplate")
        b:SetSize(22, 22)
        b:SetPoint("LEFT", r.frame, "LEFT", x, 0)
        b:SetScript("OnClick", function(self)
          local it = shown()
          if it then it[key] = self:GetChecked() == true end
          refresh()
        end)
        hint(b, title, ...)
        return b
      end
      local skip = "Hold Shift while you open the bank to skip it that once."
      r.up = box("up", 404, "Move up",
        "Water, food, arrows and bullets come in better versions as you level. Ticked, Pantry buys, counts and fetches the best one your level allows in place of this one.")
      r.pull = box("pull", 456, "From bank", "When you open your bank, take out what you are short of.", skip)
      r.push = box("push", 514, "To bank", "When you open your bank, put away what you carry over your number.", skip)
      r.remove = CreateFrame("Button", nil, r.frame, "UIPanelButtonTemplate")
      r.remove:SetSize(22, 20)
      r.remove:SetPoint("LEFT", r.frame, "LEFT", 560, 0)
      r.remove:SetText("x")
      r.remove:SetScript("OnClick", function()
        local it = shown()
        if it then say("%s", removeItem(it.id)) end
      end)
      hint(r.remove, "Take it off the list")
      r.frame:Hide()
      w.rows[i] = r
    end

    w.drop = CreateFrame("Button", nil, w, "UIPanelButtonTemplate")
    w.drop:SetSize(220, 22)
    w.drop:SetPoint("BOTTOMLEFT", w, "BOTTOMLEFT", 8, 8)
    w.drop:SetText("Drop an item here to add it")
    local function dropped()
      if not takeCursor() then say("pick up an item from your bags first, then click here with it.") end
    end
    w.drop:SetScript("OnClick", dropped)
    w.drop:SetScript("OnReceiveDrag", dropped)
    w.range = w:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    w.range:SetPoint("BOTTOMRIGHT", w, "BOTTOMRIGHT", -10, 13)

    -- An item let go anywhere on the window goes on the list.
    w:SetScript("OnReceiveDrag", takeCursor)
    w:SetScript("OnMouseUp", takeCursor)
    w:SetScript("OnDragStart", function(self) self:StartMoving() end)
    w:SetScript("OnDragStop", function(self)
      self:StopMovingOrSizing()
      local point, _, onScreen, x, y = self:GetPoint()
      if type(point) == "string" and type(x) == "number" and type(y) == "number" then
        db.win = { point, x, y, type(onScreen) == "string" and onScreen or nil }
      end
    end)
    w:EnableMouseWheel(true)
    w:SetScript("OnMouseWheel", function(_, delta)
      offset = offset - (delta > 0 and 1 or -1)
      W.refreshWindow()
    end)
    w:SetScript("OnShow", function() W.refreshWindow() end)
    window = w
  end

  -- Open the window, or close it when it is open.
  function W.toggleWindow()
    if not window then
      say("the window couldn't be made: %s", windowError or "no reason given")
    else
      window:SetShown(not window:IsShown())
    end
  end
end

---------------------------------------------------------------------------
-- The settings page, in Options > AddOns
---------------------------------------------------------------------------
do
  -- A line of words with a number box in it: "Spend at most [ ] gold".
  local function setting(parent, y, before, after, lo, hi, key)
    local lead = words(parent, before, 20, y)
    local box = number(parent, 50, 6, function() return db[key] end,
      function(v) db[key] = math.max(lo, math.min(hi, v)) end)
    box:SetPoint("LEFT", lead, "RIGHT", 10, 0)
    local tail = parent:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    tail:SetPoint("LEFT", box, "RIGHT", 6, 0)
    tail:SetText(after)
    return box
  end

  -- Bring the page up to date. Only while it is open.
  function W.refreshPage()
    local p = panel
    if not (p and p:IsVisible()) then return end
    p.tell:SetChecked(db.tell)
    p.stay:SetChecked(db.stay)
    p.debug:SetChecked(debugging)
    p.minimap:SetChecked(not db.minimap.hide)
    setText(p.pct, tostring(db.pct))
    setText(p.limit, tostring(db.limit))
    setText(p.floor, tostring(db.floor))
  end

  function W.buildPanel()
    if not (Settings and Settings.RegisterCanvasLayoutCategory and Settings.RegisterAddOnCategory) then
      error("this game has no Settings window", 0)
    end
    local p = CreateFrame("Frame")
    p.name = "Pantry"
    p:Hide()  -- the settings window shows it when it is picked
    local title = p:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOPLEFT", p, "TOPLEFT", 16, -16)
    title:SetText("Pantry")
    words(p, "Keeps you stocked: buys what is short at a merchant, and tells you in town what is running low.", 16, -42)

    p.tell = check(p, "Tell me when I come into town and something is running low", 16, -66, function(v) setSwitch("tell", v) end)
    p.stay = check(p, "Keep the notice up while I'm in a city or an inn", 36, -90, function(v) setSwitch("stay", v) end)
    p.pct = setting(p, -124, "An item is low below", "% of what I keep (100: anything short)", 0, 100, "pct")
    p.limit = setting(p, -150, "Spend at most", "gold at one merchant (0: no limit)", 0, 999999, "limit")
    p.floor = setting(p, -176, "Never go below", "gold", 0, 999999, "floor")

    p.move = CreateFrame("Button", nil, p, "UIPanelButtonTemplate")
    p.move:SetSize(140, 22)
    p.move:SetPoint("TOPLEFT", p, "TOPLEFT", 18, -204)
    p.move:SetText("Move the notice")
    p.move:SetScript("OnClick", function() W.move() end)
    p.debug = check(p, "Debug messages", 180, -203, function(v) switchDebug(v) end)
    p.minimap = check(p, "Show the minimap button", 16, -234, function(v) W.showMinimap(v) end)

    words(p, "Your list is in Pantry's own window, so your bags can stay open while you fill it. What is bought,", 20, -272)
    words(p, "what moves up with your level and what goes to the bank is set there, item by item.", 20, -290)
    words(p, "Left-click the minimap button or type /pantry to open it.", 20, -308)
    words(p, "Buttons for your best food, water, potions, healthstone and bandage are on the Macros page,", 20, -340)
    words(p, "under Pantry in the list on the left.", 20, -358)

    p:SetScript("OnShow", function() W.refreshPage() end)
    -- Closing the settings ends a move that was started from them.
    p:SetScript("OnHide", function() W.endMove() end)

    local category = Settings.RegisterCanvasLayoutCategory(p, "Pantry")
    -- The Macros page goes under it before the game is given the category.
    local made, err = pcall(W.buildMacrosPage, category)
    if not made then macrosError = tostring(err) end
    Settings.RegisterAddOnCategory(category)
    panel, panelCategory = p, category
  end
end

function W.openSettings()
  if not panel then
    say("there is no settings page here. /pantry help lists what you can type.")
  elseif InCombatLockdown() then
    -- Opening the settings is protected: in a fight the game blocks it and blames the addon.
    say("the settings can't be opened in a fight. Try again after it.")
  else
    pcall(Settings.OpenToCategory, panelCategory:GetID())
  end
end

---------------------------------------------------------------------------
-- Macros: a button each for your best food, water, potions, healthstone
-- and bandage
---------------------------------------------------------------------------
-- Each is an ordinary macro in the General tab of the macro window, made
-- when its box on the Macros page is ticked and removed when it is
-- unticked. You drag it to an action bar once; Pantry rewrites what it uses
-- when your bags or your level change, so the button shows that item's
-- picture and how many you have. The game refuses changes to macros in a
-- fight, so those wait for it to end.
--
-- What each chooses from is PantryItems.lua, made by tools/pantry_items.py:
-- food and drink, potions that only heal or only restore mana, healthstones
-- and bandages. The best is what restores the most among what you carry and
-- your level can use. Conjured food and water go before what you bought,
-- even when they are weaker: they cost nothing and are gone after you log out.
--
-- Food with a buff is used while you aren't Well Fed, and ordinary food once
-- you are, or when there is none with a buff; with nothing but buff food in
-- the bags it is eaten either way. A drink with a buff would put out the
-- food's, so it is only used when there is no other.
--
-- A macro is only ever made by ticking its box. While the game is still
-- loading the macros it says there are none, and one made then would be
-- there twice.
do
  local KINDS = {
    { key = "food", macro = "Food (Pantry)", title = "Food", what = "food", free = true },
    { key = "water", macro = "Water (Pantry)", title = "Water", what = "drinks", free = true },
    { key = "potion", macro = "Potion (Pantry)", title = "Health potion", what = "healing potions" },
    { key = "mana", macro = "Mana (Pantry)", title = "Mana potion", what = "mana potions" },
    { key = "stone", macro = "Stone (Pantry)", title = "Healthstone", what = "healthstones" },
    -- A bandage asks for First Aid, which the list doesn't have: the game is asked.
    { key = "bandage", macro = "Bandage (Pantry)", title = "Bandage", what = "bandages", ask = true },
  }
  local ICON = "INV_MISC_QUESTIONMARK"  -- the picture that follows what the macro uses
  local QUESTION = "Interface\\Icons\\INV_Misc_QuestionMark"
  local lists            -- kind -> { { id, level, amount, conjured, buff }, ... }, the best first
  local waiting = false  -- a fight is holding a change back
  local page

  -- Whether you are Well Fed. Nearly every food's buff has that name, in both
  -- games; these, on Classic Era, have names that other buffs have too.
  local WELL_FED = 19705
  local FOOD_BUFFS = {
    [18125] = true,  -- Blessed Sunfruit
    [18191] = true,  -- Increased Stamina (Mightfish Steak)
    [18192] = true,  -- Increased Agility (Grilled Squid)
    [18193] = true,  -- Increased Spirit (Hot Smoked Bass)
    [18194] = true,  -- Mana Regeneration (Nightfin Soup)
    [18222] = true,  -- Health Regeneration (Poached Sunscale Salmon)
    [22730] = true,  -- Increased Intellect (Runn Tum Tuber Surprise)
    [25661] = true,  -- Increased Stamina (Dirge's Kickin' Chimaerok Chops)
  }
  -- The buff's name as last seen, false for none, nil while it was never seen.
  local fed

  -- The same from the game now, with nil when it won't say (Forever can hide
  -- buffs from addons).
  local function readFed()
    local get = C_UnitAuras and C_UnitAuras.GetAuraDataByIndex
    if not get then return nil end
    local called = C_Spell and C_Spell.GetSpellName and C_Spell.GetSpellName(WELL_FED)
      or (GetSpellInfo and GetSpellInfo(WELL_FED)) or "Well Fed"
    for i = 1, 40 do
      local ok, a = pcall(get, "player", i, "HELPFUL")
      if not ok or isSecret(a) then return nil end
      if a == nil then break end
      if isSecret(a.name) or isSecret(a.spellId) then return nil end
      if a.name == called or FOOD_BUFFS[a.spellId] then return a.name end
    end
    return false
  end
  local function lookFed()
    local now = readFed()
    if now == nil or now == fed then return end
    if fed ~= nil then dbg("food buff on you: %s", now or "none") end
    fed = now
  end

  local function readLists()
    lists = {}
    local toc = GetBuildInfo and select(4, GetBuildInfo())
    local game = (type(toc) == "number" and toc >= 16000) and "forever" or "classic"
    local all = type(PantryItems) == "table" and PantryItems[game]
    for _, k in ipairs(KINDS) do
      local t = {}
      local text = type(all) == "table" and all[k.key]
      if type(text) == "string" then
        for entry in text:gmatch("[^;]+") do
          local id, lvl, amount, c = entry:match("^(%d+):(%d+):(%d+)(.*)$")
          if id and (c == "" or c == ":c" or c == ":b" or c == ":f") then
            t[#t + 1] = { id = tonumber(id), level = tonumber(lvl), amount = tonumber(amount), conjured = c == ":c",
                          buff = c == ":b" and "fed" or c == ":f" and "skill" or "" }
          end
        end
      end
      table.sort(t, function(a, b)
        if k.free and a.conjured ~= b.conjured then return a.conjured end
        if a.amount ~= b.amount then return a.amount > b.amount end
        if a.conjured ~= b.conjured then return a.conjured end
        return a.id < b.id
      end)
      lists[k.key] = t
    end
  end

  -- Whether the game lets you use an item. No answer counts as yes.
  local function canUse(id)
    local ask = (C_Item and C_Item.IsUsableItem) or IsUsableItem
    if not ask then return true end
    local ok, yes = pcall(ask, id)
    return not (ok and yes == false)
  end

  -- Which go first: those without a buff, those with one, or those whose
  -- buff only helps a skill such as Fishing.
  local PLAIN_FIRST = { "", "fed", "skill" }
  local BUFF_FIRST = { "fed", "skill", "" }

  -- The best of a kind that you carry and can use: its number and how many
  -- you have, and after them the ones passed over because the game says you
  -- can't use them.
  local function best(k)
    local passed
    for _, buff in ipairs((k.key == "food" and fed == false) and BUFF_FIRST or PLAIN_FIRST) do
      for _, it in ipairs(lists[k.key]) do
        if it.buff == buff and it.level <= level then
          local n = itemCount(it.id)
          if n > 0 then
            if not k.ask or canUse(it.id) then return it.id, n, passed end
            passed = passed or {}
            passed[#passed + 1] = it.id
          end
        end
      end
    end
    return nil, nil, passed
  end

  -- How many macros the General tab holds.
  local function most()
    local n = Constants and Constants.MacroConsts and Constants.MacroConsts.MAX_ACCOUNT_MACROS
    if type(n) ~= "number" then n = MAX_ACCOUNT_MACROS end
    return type(n) == "number" and n or 120
  end
  local function count()
    local n = GetNumMacros and GetNumMacros()
    return type(n) == "number" and n or 0
  end
  -- Where a macro is in the General tab, or nil when it isn't there.
  local function indexOf(name)
    if not GetMacroInfo then return nil end
    for i = 1, count() do
      if GetMacroInfo(i) == name then return i end
    end
  end
  local function text(id) return id and ("#showtooltip\n/use item:" .. id) or "#showtooltip" end

  -- Point one macro at the best you carry. With none it is left as it is,
  -- so the button keeps the last one's picture.
  local function point(k)
    local at = indexOf(k.macro)
    if not at then return end
    local id = best(k)
    if not id then return end
    local want = text(id)
    local _, _, was = GetMacroInfo(at)
    if was == want then return end
    local ok, err = pcall(EditMacro, at, nil, nil, want)
    if ok then
      dbg('macro "%s": now %s (item %d)', k.macro, nameOf(id), id)
    else
      dbg('macro "%s": the game refused the change: %s', k.macro, tostring(err))
    end
  end

  -- Bring every macro that is switched on up to date, or wait for the fight to end.
  function W.macrosLook()
    local any = false
    for _, k in ipairs(KINDS) do any = any or db.macros[k.key] end
    if not any then return end
    if not lists then readLists() end
    if InCombatLockdown() then
      if not waiting then dbg("in a fight: the macros wait for it to end") end
      waiting = true
      return
    end
    waiting = false
    lookFed()
    for _, k in ipairs(KINDS) do
      if db.macros[k.key] then point(k) end
    end
  end

  -- Your buffs changed: the food to use is another once you are Well Fed, and
  -- again when that runs out. In a fight it waits with the rest.
  function W.fedLook()
    if not db.macros.food or InCombatLockdown() then return end
    local was = fed
    lookFed()
    if fed == was then return end
    W.macrosLook()
    W.refreshMacros()
  end

  -- A box on the Macros page was ticked or unticked.
  local function setMacro(k, on)
    if not lists then readLists() end
    if InCombatLockdown() then
      say("macros can't be %s in a fight. Try again after it.", on and "made" or "removed")
    elseif not on then
      local at = indexOf(k.macro)
      if at and pcall(DeleteMacro, at) then say('removed the macro "%s".', k.macro) end
      db.macros[k.key] = false
    elseif #lists[k.key] == 0 then
      say("there is no list of %s for this game, so there is nothing to point a macro at.", k.what)
    else
      lookFed()
      local there = indexOf(k.macro) ~= nil
      if there then
        say('the macro "%s" was already there. Pantry keeps it up to date from now on.', k.macro)
      elseif count() >= most() then
        say("there is no room for another macro: the General tab holds %d. Delete one there and tick the box again.", most())
      else
        local ok, made = pcall(CreateMacro, k.macro, ICON, text((best(k))), nil)
        if ok and made then
          there = true
          say('made the macro "%s" in the General tab of the macro window. Drag its picture from this page to an action bar.', k.macro)
        else
          say("the game didn't make the macro.")
          dbg("CreateMacro: %s", tostring(made))
        end
      end
      if there then
        db.macros[k.key] = true
        point(k)
      end
    end
    refresh()
  end

  -- Put a macro on the mouse, to be dropped on an action bar.
  local function pick(k)
    if InCombatLockdown() then
      say("a macro can't be picked up in a fight.")
      return
    end
    local at = indexOf(k.macro)
    if at and PickupMacro then pcall(PickupMacro, at) end
  end

  -- For debug: what each macro that is switched on points at.
  function W.macrosSay()
    if not lists then readLists() end
    if db.macros.food then
      local now = readFed()
      say("food buff on you: %s", now == nil and "the game hides your buffs" or now or "none")
    end
    for _, k in ipairs(KINDS) do
      if db.macros[k.key] then
        local at = indexOf(k.macro)
        if not at then
          say('macro "%s": there is no macro of that name in the General tab', k.macro)
        else
          local id, n, passed = best(k)
          local now = id and format("%s (item %d), %d in your bags", nameOf(id), id, n) or "nothing in your bags for it"
          if passed then
            local names = {}
            for i, item in ipairs(passed) do names[i] = nameOf(item) end
            now = now .. "; passed over, the game says you can't use it: " .. listed(names)
          end
          say('macro "%s" (number %d): %s', k.macro, at, now)
        end
      end
    end
  end

  -- Bring the Macros page up to date. Only while it is open.
  function W.refreshMacros()
    local p = page
    if not (p and p:IsVisible()) then return end
    if not lists then readLists() end
    for _, k in ipairs(KINDS) do
      local r = p.rows[k.key]
      local on = db.macros[k.key]
      local there = on and indexOf(k.macro) ~= nil
      local id, n
      if on then id, n = best(k) end
      r.tick:SetChecked(on)
      r.icon:SetShown(there)
      r.icon.art:SetTexture((id and itemIcon(id)) or QUESTION)
      if not on then
        r.now:SetText("")
      elseif not there then
        r.now:SetText("its macro is gone: untick the box and tick it again")
      elseif id then
        r.now:SetText(format("now: %s, %d", nameOf(id), n))
      else
        r.now:SetText("nothing in your bags for it")
      end
    end
  end

  -- The page under Pantry's in Options > AddOns. The settings window shows
  -- it when it is picked.
  function W.buildMacrosPage(category)
    if not Settings.RegisterCanvasLayoutSubcategory then
      error("this game has no pages under a settings page", 0)
    end
    local p = CreateFrame("Frame")
    p.name = "Macros"
    p:Hide()
    local title = p:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOPLEFT", p, "TOPLEFT", 16, -16)
    title:SetText("Pantry macros")
    words(p, "A button each for the best you carry. Tick one and Pantry makes a macro in the General tab of the macro", 16, -42)
    words(p, "window. Drag its picture from here to an action bar: the button then uses the best food, drink, potion,", 16, -60)
    words(p, "healthstone or bandage in your bags that your level allows, and shows how many you have.", 16, -78)

    p.rows = {}
    for i, k in ipairs(KINDS) do
      local y = -72 - i * 40
      local r = {}
      r.tick = check(p, k.title, 16, y - 4, function(v) setMacro(k, v) end)
      r.icon = CreateFrame("Button", nil, p)
      r.icon:SetSize(32, 32)
      r.icon:SetPoint("TOPLEFT", p, "TOPLEFT", 170, y)
      r.icon.art = r.icon:CreateTexture(nil, "ARTWORK")
      r.icon.art:SetAllPoints(r.icon)
      r.icon:EnableMouse(true)
      r.icon:RegisterForDrag("LeftButton")
      r.icon:SetScript("OnDragStart", function() pick(k) end)
      hint(r.icon, k.title, "Drag this to an action bar.")
      r.now = words(p, "", 214, y - 10)
      p.rows[k.key] = r
    end

    words(p, "The game lets no macro change in a fight: the button catches up when the fight ends.", 20, -370)
    words(p, "Food with a buff is used while you aren't Well Fed, and ordinary food once you are.", 20, -388)
    words(p, "Conjured food and water go before what you bought, even when weaker. A drink with a buff goes last.", 20, -406)
    words(p, "Potions that restore both health and mana are never used.", 20, -424)
    words(p, "The General tab is shared by all your characters: each one's buttons use what that character carries.", 20, -442)
    words(p, "Unticking a box removes its macro. Pantry leaves every other macro alone.", 20, -460)

    p:SetScript("OnShow", function() W.refreshMacros() end)
    Settings.RegisterCanvasLayoutSubcategory(category, p, "Macros")
    page = p
  end
end

---------------------------------------------------------------------------
-- The minimap button
---------------------------------------------------------------------------
-- Left-click opens Pantry's window, or closes it. Right-click opens the
-- settings. The button sits on the minimap's edge at PantryDB.minimap.angle
-- (degrees, 0 = right, 90 = top) and can be dragged around it.
do
  local SPARE_ICON = "Interface\\Icons\\INV_Misc_Bag_08"
  local button

  local function put()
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
    put()
  end

  local function showTip(self)
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:SetText("Pantry")
    GameTooltip:AddLine(format("%d on your list, %d running low", #cdb.items, #lowItems()), 1, 1, 1)
    if db.tell then
      GameTooltip:AddLine("Telling in town: on", 1, 1, 1)
    else
      GameTooltip:AddLine("Telling in town: off", 0.6, 0.6, 0.6)
    end
    GameTooltip:AddLine("Left-click: your list", 0.5, 0.8, 1)
    GameTooltip:AddLine("Right-click: settings", 0.5, 0.8, 1)
    GameTooltip:AddLine("Drag: move around the minimap", 0.5, 0.8, 1)
    GameTooltip:Show()
  end

  function W.buildMinimap()
    if type(Minimap) ~= "table" then return end
    local b = CreateFrame("Button", "PantryMinimapButton", Minimap)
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
    icon:SetTexture(itemIcon(4540) or SPARE_ICON)  -- a hunk of bread
    icon:SetTexCoord(0.05, 0.95, 0.05, 0.95)
    icon:SetSize(17, 17)
    icon:SetPoint("TOPLEFT", 7, -6)
    local border = b:CreateTexture(nil, "OVERLAY")
    border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
    border:SetSize(53, 53)
    border:SetPoint("TOPLEFT")

    b:SetScript("OnClick", function(_, which)
      if which == "RightButton" then
        W.openSettings()
      else
        W.toggleWindow()
      end
    end)
    b:SetScript("OnDragStart", function(self) self:SetScript("OnUpdate", followCursor) end)
    b:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
    b:SetScript("OnEnter", showTip)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)

    button = b
    put()
    W.showMinimap()
  end

  -- Show or hide the button: on, off, or as saved when nothing is said.
  -- Returns whether there is a button at all.
  function W.showMinimap(show)
    if show ~= nil then db.minimap.hide = not show end
    if button then button:SetShown(not db.minimap.hide) end
    W.refreshPage()
    return button ~= nil
  end
end

---------------------------------------------------------------------------
-- The bank
---------------------------------------------------------------------------
-- When the bank opens, things with "To bank" ticked that you carry over
-- their number are put away, then things with "From bank" ticked that you
-- are short of are taken out. One stack moves at a time: the game locks both
-- slots until its server has answered, and Pantry waits for that before the
-- next one.
do
  local MOVE_WAIT = 5   -- seconds the game gets to make one move
  local POLL = 0.2      -- seconds between looks at a move it hasn't made yet
  local STOPPED = "stopped there. /pantry bank tries again."
  local CLOSED = "the bank closed before everything was moved."
  local NOT_MOVED = "the game didn't move it"
  local WHYS = { "the bank is full", "your bags are full", NOT_MOVED }

  local open = false    -- the bank window is open
  local run             -- the moving going on now: { jobs, at, move, closed }

  local function slotsIn(bag)
    local n = C_Container.GetContainerNumSlots(bag)
    return type(n) == "number" and n or 0
  end
  -- The bags of a side that have slots. "carry" is your backpack and bags.
  -- "bank" is, on Classic Era, the bank's own slots and the bags in its bag
  -- slots; on Forever, this character's bank tabs.
  local function bags(side)
    local all, t = {}, {}
    if side == "carry" then
      for bag = 0, NUM_BAG_SLOTS or 4 do all[#all + 1] = bag end
    elseif C_Bank and C_Bank.FetchPurchasedBankTabIDs and Enum and Enum.BankType then
      local ok, tabs = pcall(C_Bank.FetchPurchasedBankTabIDs, Enum.BankType.Character)
      if ok and type(tabs) == "table" then all = tabs end
    elseif BANK_CONTAINER then
      all[1] = BANK_CONTAINER
      local first = (NUM_BAG_SLOTS or 4) + 1
      for bag = first, first + (NUM_BANKBAGSLOTS or 6) - 1 do all[#all + 1] = bag end
    end
    for _, bag in ipairs(all) do
      if slotsIn(bag) > 0 then t[#t + 1] = bag end
    end
    return t
  end
  local function slotInfo(bag, slot)
    local info = C_Container.GetContainerItemInfo(bag, slot)
    if type(info) == "table" then return info end
  end
  local function locked(bag, slot)
    local info = slotInfo(bag, slot)
    return info ~= nil and info.isLocked == true
  end
  -- How many of an item a side holds.
  local function count(side, id)
    local n = 0
    for _, bag in ipairs(bags(side)) do
      for slot = 1, slotsIn(bag) do
        local info = slotInfo(bag, slot)
        if info and info.itemID == id then n = n + (info.stackCount or 0) end
      end
    end
    return n
  end
  -- A quiver, a soul bag or a herb bag only takes its own kind of thing.
  local function fits(bag, id)
    local _, family = C_Container.GetContainerNumFreeSlots(bag)
    if type(family) ~= "number" or family == 0 then return true end
    local get = (C_Item and C_Item.GetItemFamily) or GetItemFamily
    local kind = get and get(id)
    return type(kind) == "number" and bit.band(family, kind) ~= 0
  end
  -- The stack to take from: the smallest one, so whole stacks stay whole.
  local function source(side, id)
    local fromBag, fromSlot, least
    for _, bag in ipairs(bags(side)) do
      for slot = 1, slotsIn(bag) do
        local info = slotInfo(bag, slot)
        local n = info and info.itemID == id and not info.isLocked and info.stackCount or 0
        if n > 0 and (not least or n < least) then fromBag, fromSlot, least = bag, slot, n end
      end
    end
    return fromBag, fromSlot, least
  end
  -- Where it can go, and how many fit there: a stack of the same thing with
  -- room, or else the first empty slot in a bag that takes it. A stack is
  -- only added to when the game says how many it holds.
  local function target(side, id)
    local stack = itemStack(id)
    local toBag, toSlot
    for _, bag in ipairs(bags(side)) do
      local takes = fits(bag, id)
      for slot = 1, slotsIn(bag) do
        local info = slotInfo(bag, slot)
        if not info then
          if takes and not toBag then toBag, toSlot = bag, slot end
        elseif stack and info.itemID == id and not info.isLocked and (info.stackCount or stack) < stack then
          return bag, slot, stack - info.stackCount
        end
      end
    end
    if toBag then return toBag, toSlot, stack or math.huge end
  end

  -- What there is to do: the putting away first, so the taking out has room.
  -- Also returns whether any box is ticked at all, and whether you are short
  -- of something the bank has none of.
  local function plan()
    local puts, takes, seen = {}, {}, {}
    local ticked, short = false, false
    for _, it in ipairs(cdb.items) do
      local id = current(it)
      if it.pull or it.push then ticked = true end
      if (it.pull or it.push) and not seen[id] then
        seen[id] = true
        local have = count("carry", id)
        if it.push and have > it.keep then
          dbg("bank: %s: you carry %d of %d, putting away %d", nameOf(id), have, it.keep, have - it.keep)
          puts[#puts + 1] = { id = id, to = "bank", left = have - it.keep, done = 0 }
        elseif it.pull and have < it.keep then
          if count("bank", id) > 0 then
            dbg("bank: %s: you carry %d of %d, taking out %d", nameOf(id), have, it.keep, it.keep - have)
            takes[#takes + 1] = { id = id, to = "carry", left = it.keep - have, done = 0 }
          else
            short = true
            dbg("bank: %s: you carry %d of %d, and the bank has none", nameOf(id), have, it.keep)
          end
        end
      end
    end
    for _, job in ipairs(takes) do puts[#puts + 1] = job end
    return puts, ticked, short
  end

  -- "6 Sacred Candle" for each job that went a way: what it moved, or with
  -- a reason, what that reason left behind.
  local function told(jobs, to, why)
    local t = {}
    for _, job in ipairs(jobs) do
      local n = 0
      if job.to ~= to then n = 0
      elseif why == nil then n = job.done
      elseif job.why == why then n = job.left end
      if n > 0 then t[#t + 1] = n .. " " .. nameOf(job.id) end
    end
    return t
  end
  -- The moving is over: say what was done and what wasn't.
  local function finish(ending)
    local jobs = run.jobs
    run = nil
    local t = told(jobs, "bank")
    if #t > 0 then say("put %s in the bank.", listed(t)) end
    t = told(jobs, "carry")
    if #t > 0 then say("took %s out of the bank.", listed(t)) end
    for _, to in ipairs({ "bank", "carry" }) do
      for _, why in ipairs(WHYS) do
        t = told(jobs, to, why)
        if #t > 0 then
          say(to == "bank" and "couldn't put away %s (%s)." or "couldn't take out %s (%s).", listed(t), why)
        end
      end
    end
    if ending then say("%s", ending) end
  end

  -- Makes the next move, or finishes when there is none.
  local function step()
    while true do
      local job = run.jobs[run.at]
      if not job then return finish() end
      local from = job.to == "bank" and "carry" or "bank"
      local fromBag, fromSlot, has, toBag, toSlot, room
      if job.left > 0 then
        fromBag, fromSlot, has = source(from, job.id)
        if fromBag then
          toBag, toSlot, room = target(job.to, job.id)
          if not toBag then job.why = job.to == "bank" and "the bank is full" or "your bags are full" end
        end
      end
      if toBag then
        local n = math.min(job.left, has, room)
        local had = count("carry", job.id)
        dbg("bank: %d %s from bag %d slot %d to bag %d slot %d", n, nameOf(job.id), fromBag, fromSlot, toBag, toSlot)
        if n < has then
          C_Container.SplitContainerItem(fromBag, fromSlot, n)
        else
          C_Container.PickupContainerItem(fromBag, fromSlot)
        end
        -- The mouse holds it now, and putting it down empties the mouse. If
        -- the game did neither, stop rather than guess.
        local held = GetCursorInfo() == "item"
        if held then C_Container.PickupContainerItem(toBag, toSlot) end
        if not held or GetCursorInfo() then
          if held then ClearCursor() end
          job.why = NOT_MOVED
          return finish(STOPPED)
        end
        run.move = { job = job, n = n, had = had, at = GetTime(),
                     fromBag = fromBag, fromSlot = fromSlot, toBag = toBag, toSlot = toSlot }
        return
      end
      -- Nothing more for this one: done, no room, or none left to take from.
      run.at = run.at + 1
    end
  end

  -- Is anything still waiting to be moved?
  local function more()
    for _, job in ipairs(run.jobs) do
      if job.left > 0 and not job.why then return true end
    end
    return false
  end

  -- Looks whether the game has made the move being waited for, and goes on
  -- from there. What you carry is counted, which can be read with the bank
  -- closed too.
  local function look()
    local m = run and run.move
    if not m then return end
    local have = count("carry", m.job.id)
    local landed
    if m.job.to == "carry" then landed = have >= m.had + m.n else landed = have <= m.had - m.n end
    local free = run.closed or not (locked(m.fromBag, m.fromSlot) or locked(m.toBag, m.toSlot))
    local late = GetTime() - m.at >= MOVE_WAIT
    if not (landed and free) and not late then return end
    run.move = nil
    if landed then
      m.job.done, m.job.left = m.job.done + m.n, m.job.left - m.n
    elseif not run.closed then
      m.job.why = NOT_MOVED
    end
    if run.closed then
      finish(more() and CLOSED or nil)
    elseif landed and free then
      step()
    else
      finish(STOPPED)
    end
  end
  W.bankLook = look

  -- Starts the moving. byHand: /pantry bank asked, so say why nothing happens.
  local function start(byHand)
    if run then
      if byHand then say("already moving things in the bank.") end
      return
    end
    if debugging then
      local t = {}
      for _, bag in ipairs(bags("bank")) do t[#t + 1] = format("%d (%d slots)", bag, slotsIn(bag)) end
      dbg("bank: bags %s", table.concat(t, ", "))
    end
    local jobs, ticked, short = plan()
    if #jobs == 0 then
      if not byHand then return end
      if not ticked then
        say("nothing on your list has From bank or To bank ticked. Type /pantry for the list.")
      elseif short then
        say("nothing to move: the bank has none of what you are short of.")
      else
        say("nothing to move: what you carry matches your list.")
      end
      return
    end
    if InCombatLockdown() then
      say("nothing is moved in the bank during a fight.")
      return
    end
    if GetCursorInfo() then
      say("you are holding something, so nothing was moved in the bank. /pantry bank tries again.")
      return
    end
    local mine = { jobs = jobs, at = 1 }
    run = mine
    -- The game's events say when a move is done; this looks as well, and
    -- is what gives up on a move the game never makes.
    local function tick()
      look()
      if run == mine then C_Timer.After(POLL, tick) end
    end
    C_Timer.After(POLL, tick)
    step()
  end

  function W.bankOpened()
    open = true
    if IsShiftKeyDown() then
      dbg("bank: Shift is held, so nothing is moved")
      return
    end
    start(false)
  end
  function W.bankClosed()
    open = false
    if run then run.closed = true end
  end
  function W.bankNow()
    if not open then
      say("open your bank first.")
      return
    end
    start(true)
  end
end

---------------------------------------------------------------------------
-- The slash command
---------------------------------------------------------------------------
local HELP = {
  "/pantry: open Pantry's window, where your list is; again closes it",
  "/pantry settings: open the settings",
  "/pantry add <item> <number>: keep that many of an item in your bags (shift-click the item into the chat line)",
  "/pantry remove <item>: take an item off the list",
  "/pantry list: what you keep, and how many you have",
  "/pantry check: show what is running low now",
  "/pantry bank: with your bank open, fetch and put away now what your list asks for",
  "/pantry move: move the notice; again when you are done",
  "/pantry minimap: hide the minimap button, or show it again",
  "/pantry debug: switch debug messages on or off",
  "/pantry help: this list",
}

-- The item typed after a command, as a shift-clicked link or a bare item
-- number, and whatever was typed after it.
local function typedItem(rest)
  local id = rest:match("|Hitem:(%d+)")
  if id then
    local tail = rest:match("^.*|h(.*)$") or ""
    return tonumber(id), strtrim((tail:gsub("^|r", "")))
  end
  local bare, tail = rest:match("^(%d+)%s*(.-)$")
  if bare then return tonumber(bare), tail end
end

SLASH_PANTRY1 = "/pantry"
SlashCmdList.PANTRY = function(msg)
  if not (db and ready) then
    say("didn't finish loading. Try /reload, and check for errors.")
    return
  end
  msg = strtrim(msg or "")
  local word, rest = msg:match("^(%S*)%s*(.-)$")
  word = word:lower()
  if word == "" then
    W.toggleWindow()
  elseif word == "settings" then
    W.openSettings()
  elseif word == "add" then
    local id, tail = typedItem(rest)
    if not id then
      say("type /pantry add, shift-click an item into the chat line, then how many to keep.")
    elseif C_Item and C_Item.DoesItemExistByID and not C_Item.DoesItemExistByID(id) then
      say("the game has no item numbered %d.", id)
    elseif tail ~= "" and not (tail:match("^%d+$") and tonumber(tail) <= MAX_KEEP) then
      say("the number to keep goes from 0 to %d.", MAX_KEEP)
    else
      say("%s", addItem(id, tail ~= "" and tonumber(tail) or nil))
    end
  elseif word == "remove" then
    local id = typedItem(rest)
    if not id then
      say("type /pantry remove and shift-click the item into the chat line.")
    else
      say("%s", removeItem(id))
    end
  elseif word == "list" then
    if #cdb.items == 0 then say("nothing on the list. Type /pantry and drop an item on the window, or use /pantry add.") end
    for _, it in ipairs(cdb.items) do
      local id = current(it)
      local name = nameOf(id)
      if id ~= it.id then name = format("%s (up from %s)", name, nameOf(it.id)) end
      say("%s: %d of %d", name, itemCount(id), it.keep)
    end
  elseif word == "check" then
    if not W.notice() then say("nothing is running low.") end
  elseif word == "bank" then
    W.bankNow()
  elseif word == "move" then
    W.move()
  elseif word == "minimap" then
    local show = db.minimap.hide
    if not W.showMinimap(show) then
      say("there is no minimap here to put a button on.")
    elseif show then
      say("the minimap button is showing.")
    else
      say("the minimap button is hidden. /pantry minimap brings it back.")
    end
  elseif word == "debug" then
    switchDebug(not debugging)
  elseif word == "help" then
    for _, line in ipairs(HELP) do say("%s", line) end
  else
    say("no command called %s. Type /pantry help for commands.", word)
  end
end

---------------------------------------------------------------------------
-- Events
---------------------------------------------------------------------------
local resting      -- whether you are rested (in an inn or a city); nil until the game has said
local looked = false -- the bags can be believed: not yet for a moment after logging in

-- In a city or an inn, where the notice stays up.
function W.inTown() return resting == true and looked end
local shopped      -- this merchant visit has been dealt with

local function readLevel()
  local n = UnitLevel and UnitLevel("player")
  if type(n) == "number" and n >= 1 then level = n end
end

local HANDLERS = {
  -- The game sends this once the window is up. Some merchants send it twice.
  MERCHANT_SHOW = function()
    if shopped then return end
    shopped = true
    if IsShiftKeyDown and IsShiftKeyDown() then
      dbg("Shift is held: not buying")
    else
      shop()
    end
  end,
  MERCHANT_CLOSED = function() shopped = false end,
  -- Walking into an inn or a city, or out of one.
  PLAYER_UPDATE_RESTING = function()
    local was = resting
    resting = IsResting and IsResting() and true or false
    if was ~= nil and was ~= resting then dbg("resting: %s (was %s)", tostring(resting), tostring(was)) end
    if resting and was == false and db.tell then W.notice() else W.townLook() end
  end,
  -- Logging in, a /reload, or a loading screen (a hearthstone, a boat).
  PLAYER_ENTERING_WORLD = function(login, reload)
    readLevel()
    W.macrosLook()
    local was = resting
    resting = IsResting and IsResting() and true or false
    looked = not login
    if login then
      -- The bags aren't always read yet: look a moment later. Logged in at
      -- an inn, that is when it tells; walked into one since, it has told.
      local here = resting
      C_Timer.After(LOGIN_WAIT, function()
        looked = true
        if here and resting and db.tell then W.notice() else W.townLook() end
      end)
    elseif not reload and resting and was == false and db.tell then
      W.notice()
    else
      W.townLook()  -- a reload in town: up again, and nothing said
    end
  end,
  -- A new level, which the game names here before UnitLevel knows it. Say
  -- which things on the list have a better version now.
  PLAYER_LEVEL_UP = function(new)
    local before = {}
    for i, it in ipairs(cdb.items) do before[i] = current(it) end
    if type(new) == "number" and new >= 1 then level = new else readLevel() end
    dbg("level %d", level)
    W.macrosLook()
    for i, it in ipairs(cdb.items) do
      local now = current(it)
      if now ~= before[i] then say("you can use %s now. Pantry buys it instead of %s.", nameOf(now), nameOf(before[i])) end
    end
    refresh()
  end,
  BANKFRAME_OPENED = function() W.bankOpened() end,
  BANKFRAME_CLOSED = function() W.bankClosed() end,
  -- The game has let go of a slot, or the bags have changed: a move may be done.
  ITEM_LOCK_CHANGED = function() W.bankLook() end,
  BAG_UPDATE_DELAYED = function()
    W.bankLook()
    W.macrosLook()
    refresh()
  end,
  -- A buff on you came, went or changed.
  UNIT_AURA = function(unit) if not isSecret(unit) and unit == "player" then W.fedLook() end end,
  -- A fight ended: the macros that had to wait are brought up to date.
  PLAYER_REGEN_ENABLED = function() W.macrosLook() end,
  -- The macros changed, or the game has now loaded them.
  UPDATE_MACROS = function()
    W.macrosLook()
    W.refreshMacros()
  end,
  GET_ITEM_INFO_RECEIVED = function() refresh() end,
}

local events = CreateFrame("Frame")
pcall(events.RegisterEvent, events, "ADDON_LOADED")
pcall(events.RegisterEvent, events, "PLAYER_LOGIN")
for e in pairs(HANDLERS) do pcall(events.RegisterEvent, events, e) end

events:SetScript("OnEvent", function(_, event, ...)
  if event == "ADDON_LOADED" then
    if ... == ADDON then loadSettings() end
  elseif event == "PLAYER_LOGIN" then
    if not db then return end
    readLevel()
    local built, err = pcall(W.buildWindow)
    if not built then windowError = tostring(err) end
    -- The page and the minimap button are extras: everything else works without them.
    built, err = pcall(W.buildPanel)
    if not built then panelError = tostring(err) end
    built, err = pcall(W.buildMinimap)
    if not built then dbg("no minimap button: %s", tostring(err)) end
    -- Asks the game for the names and levels it doesn't have yet.
    for _, it in ipairs(cdb.items) do
      nameOf(it.id)
      nameOf(current(it))
    end
    ready = true
    if debugging then
      say("debug is on. /pantry debug or the settings page switches it off.")
      if panelError then say("no settings page: %s", panelError) end
      if windowError then say("no window: %s", windowError) end
      if macrosError then say("no Macros page: %s", macrosError) end
    end
  elseif db and ready then
    local ok, err = pcall(HANDLERS[event], ...)
    if not ok then dbg("%s: %s", event, tostring(err)) end
  end
end)

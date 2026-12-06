-- Pantry: keeps you stocked. You list the things you want in your bags and
-- how many of each; when a merchant window opens Pantry buys what is short,
-- and when you walk into town it tells you what is running low.
local ADDON = ...

local MAX_ITEMS = 50        -- things the list holds
local MAX_KEEP = 9999       -- the most of one thing you can ask to keep
local CARD_ROWS = 6         -- things the notice names before "and N more"
local SHOWN = 10            -- seconds the notice stays on screen
local LOGIN_WAIT = 5        -- seconds after logging in before looking at the bags
local DEFAULT_AT = { "TOP", 0, -180 }

local db, cdb               -- PantryDB (the account's), PantryCharDB (this character's)
local debugging = false
local ready = false         -- set once logging in has gone through
local panel, panelCategory, panelError
local W = {}                -- what one part of the file needs from a later one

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

local function loadSettings()
  if type(PantryDB) ~= "table" then PantryDB = {} end
  if type(PantryCharDB) ~= "table" then PantryCharDB = {} end
  db, cdb = PantryDB, PantryCharDB
  db.debug = db.debug == true
  db.buy = bool(db.buy, true)
  db.tell = bool(db.tell, true)
  db.pct = whole(db.pct, 0, 100, 100)          -- an item is low below this share of what you keep
  db.limit = whole(db.limit, 0, 999999, 0)     -- gold spent at one merchant at most; 0: no limit
  db.floor = whole(db.floor, 0, 999999, 0)     -- gold never spent
  local at = db.at
  if not (type(at) == "table" and type(at[1]) == "string" and type(at[2]) == "number" and type(at[3]) == "number") then
    db.at = { DEFAULT_AT[1], DEFAULT_AT[2], DEFAULT_AT[3] }
  end
  -- The list: { id, keep } for each thing, in the order they were added.
  local items, seen = {}, {}
  for _, it in ipairs(type(cdb.items) == "table" and cdb.items or {}) do
    if type(it) == "table" and type(it.id) == "number" and it.id > 0 and it.id == math.floor(it.id)
       and type(it.keep) == "number" and it.keep == it.keep and not seen[it.id] and #items < MAX_ITEMS then
      seen[it.id] = true
      items[#items + 1] = { id = it.id, keep = clampKeep(it.keep) }
    end
  end
  cdb.items = items
  debugging = db.debug
end

local function find(id)
  for i, it in ipairs(cdb.items) do
    if it.id == id then return i, it end
  end
end

-- Put an item on the list, or change how many of it to keep. With no
-- number a new item is kept by the stack. Returns what to say.
local function addItem(id, keep)
  local _, it = find(id)
  if it then
    if keep then it.keep = keep end
  else
    if #cdb.items >= MAX_ITEMS then return format("the list is full (%d items). Take one off first.", MAX_ITEMS) end
    it = { id = id, keep = keep or itemStack(id) or 20 }
    tinsert(cdb.items, it)
  end
  W.refreshPage()
  return format("keeping %d %s.", it.keep, nameOf(id))
end

local function removeItem(id)
  local i = find(id)
  if not i then return format("%s isn't on the list.", nameOf(id)) end
  tremove(cdb.items, i)
  W.refreshPage()
  return format("%s is off the list.", nameOf(id))
end

-- What is running low: { id, have, keep } for each thing you have less of
-- than the share of what you keep that the settings ask for (none at 0%).
local function lowItems()
  local low = {}
  for _, it in ipairs(cdb.items) do
    local have = itemCount(it.id)
    if it.keep > 0 and have * 100 < it.keep * db.pct then
      low[#low + 1] = { id = it.id, have = have, keep = it.keep }
    end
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
  local place = {}
  for i = 1, count do
    local id = GetMerchantItemID and GetMerchantItemID(i)
    if type(id) == "number" and not place[id] then place[id] = i end
  end
  local budget = db.limit > 0 and db.limit * 10000 or math.huge
  local spare = (GetMoney and GetMoney() or 0) - db.floor * 10000
  local free = freeSlots()
  local spent = 0
  local got, left, reasons = {}, {}, {}
  for _, it in ipairs(cdb.items) do
    local i, name, have = place[it.id], nameOf(it.id), itemCount(it.id)
    local short = it.keep - have
    if not i then
      dbg("%s: not sold here", name)
    elseif short <= 0 then
      dbg("%s: you have %d of %d", name, have, it.keep)
    else
      local price, bundle, available, purchasable, extended = merchantItem(i)
      if type(price) ~= "number" or price <= 0 or purchasable == false or extended then
        dbg("%s: place %d, not sold for money or not for you", name, i)
      else
        bundle = (type(bundle) == "number" and bundle >= 1) and bundle or 1
        -- Something sold one at a time can be asked for by the number, up
        -- to what the merchant gives at once. A bundle is bought the way a
        -- right-click buys it: one bundle each time.
        local atOnce = 1
        if bundle == 1 then
          local most = GetMerchantItemMaxStack and GetMerchantItemMaxStack(i)
          atOnce = (type(most) == "number" and most >= 1) and most or 1
        end
        local goes = math.ceil(short / bundle)  -- enough bundles to reach the number
        local why
        if type(available) == "number" and available >= 0 and goes > available then
          goes, why = available, "the merchant has no more"
        end
        local stack = itemStack(it.id) or 1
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
        dbg("%s: place %d, %s for %d, up to %d at once, %s; you have %d of %d, buying %d", name, i, coins(price), bundle, atOnce,
            (type(available) == "number" and available >= 0) and (available .. " left") or "no end to them", have, it.keep, goes * bundle)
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
          tinsert(left[why], short - goes * bundle .. " " .. name)
        end
      end
    end
  end
  if #got > 0 then say("bought %s for %s.", listed(got), coins(spent)) end
  for _, why in ipairs(reasons) do say("left out %s (%s).", listed(left[why]), why) end
end

---------------------------------------------------------------------------
-- The notice: a small card on screen that names what is running low
---------------------------------------------------------------------------
do
  local WIDTH, LINE, HEAD = 190, 18, 14
  local card
  local moving = false      -- being moved: it stays, and a drag takes it along
  local token = 0           -- counts each showing, so an old timer hides nothing

  local function build()
    card = CreateFrame("Frame", "PantryNotice", UIParent)
    card:SetSize(WIDTH, 6 + HEAD)
    card:SetPoint(db.at[1], UIParent, db.at[1], db.at[2], db.at[3])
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
      local point, _, _, x, y = self:GetPoint()
      if type(point) == "string" and type(x) == "number" and type(y) == "number" then db.at = { point, x, y } end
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
        row.text:SetText(format("%s |cffff6050%d|r of %d", nameOf(it.id), it.have, it.keep))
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
    -- It goes by itself after a while, unless it was shown again since.
    token = token + 1
    local mine = token
    C_Timer.After(SHOWN, function()
      if mine == token and not moving and card:IsShown() then card:Hide() end
    end)
  end

  -- Say what is running low, in chat and on the card. Returns false when
  -- nothing is.
  function W.notice()
    local low = lowItems()
    if #low == 0 then
      if card and not moving then card:Hide() end
      return false
    end
    local t = {}
    for i, it in ipairs(low) do t[i] = format("%s %d of %d", nameOf(it.id), it.have, it.keep) end
    say("running low: %s.", table.concat(t, ", "))
    show(low)
    return true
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
    say("the notice stays there.")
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
  if panel then panel.debug:SetChecked(debugging) end
end

---------------------------------------------------------------------------
-- The settings page, in Options > AddOns
---------------------------------------------------------------------------
do
  local ROWS, ROW_H = 8, 26
  local offset = 0  -- how far down the list the page is scrolled

  -- The item on the mouse goes on the list.
  local function takeCursor()
    local kind, id = GetCursorInfo()
    if kind ~= "item" or type(id) ~= "number" then
      say("pick up an item from your bags first, then click here with it.")
      return
    end
    ClearCursor()
    say("%s", addItem(id))
  end

  local function words(parent, text, x, y, font)
    local s = parent:CreateFontString(nil, "ARTWORK", font or "GameFontHighlight")
    s:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
    s:SetJustifyH("LEFT")
    s:SetText(text)
    return s
  end

  local function check(parent, text, x, y, fn)
    local box = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
    box:SetSize(24, 24)
    box:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
    box.label = parent:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    box.label:SetPoint("LEFT", box, "RIGHT", 4, 0)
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

  local function setText(box, text)
    if box:HasFocus() == true then return end  -- being typed in: left alone
    box:SetText(text)
  end

  -- Bring the page up to date. Only while it is open.
  function W.refreshPage()
    local p = panel
    if not (p and p:IsVisible()) then return end
    p.buy:SetChecked(db.buy)
    p.tell:SetChecked(db.tell)
    p.debug:SetChecked(debugging)
    setText(p.pct, tostring(db.pct))
    setText(p.limit, tostring(db.limit))
    setText(p.floor, tostring(db.floor))
    local n = #cdb.items
    offset = math.max(0, math.min(offset, n - ROWS))
    for i, r in ipairs(p.rows) do
      local it = cdb.items[offset + i]
      if it then
        r.icon:SetTexture(itemIcon(it.id))
        r.name:SetText(nameOf(it.id))
        r.have:SetText("have " .. itemCount(it.id))
        setText(r.keep, tostring(it.keep))
        r.frame:Show()
      else
        r.frame:Hide()
      end
    end
    p.empty:SetShown(n == 0)
    p.range:SetText(n > 0 and format("%d to %d of %d", offset + 1, math.min(n, offset + ROWS), n) or "")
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

    p.buy = check(p, "Buy what is short when a merchant opens (hold Shift to skip)", 16, -66, function(v) db.buy = v end)
    p.tell = check(p, "Tell me when I come into town and something is running low", 16, -92, function(v) db.tell = v end)
    p.pct = setting(p, -126, "An item is low below", "% of what I keep (100: anything short)", 0, 100, "pct")
    p.limit = setting(p, -152, "Spend at most", "gold at one merchant (0: no limit)", 0, 999999, "limit")
    p.floor = setting(p, -178, "Never go below", "gold", 0, 999999, "floor")

    p.move = CreateFrame("Button", nil, p, "UIPanelButtonTemplate")
    p.move:SetSize(140, 22)
    p.move:SetPoint("TOPLEFT", p, "TOPLEFT", 18, -206)
    p.move:SetText("Move the notice")
    p.move:SetScript("OnClick", function() W.move() end)
    p.debug = check(p, "Debug messages", 180, -205, function(v) switchDebug(v) end)

    local head = p:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    head:SetPoint("TOPLEFT", p, "TOPLEFT", 16, -244)
    head:SetText("What this character keeps")
    p.drop = CreateFrame("Button", nil, p, "UIPanelButtonTemplate")
    p.drop:SetSize(250, 22)
    p.drop:SetPoint("LEFT", head, "RIGHT", 16, 0)
    p.drop:SetText("Drop an item here to add it")
    p.drop:SetScript("OnClick", takeCursor)
    p.drop:SetScript("OnReceiveDrag", takeCursor)
    p.empty = words(p, "Nothing yet. Pick up an item from your bags and drop it on the button above.", 20, -276, "GameFontDisable")

    p.rows = {}
    for i = 1, ROWS do
      local r = {}
      r.frame = CreateFrame("Frame", nil, p)
      r.frame:SetSize(560, ROW_H)
      r.frame:SetPoint("TOPLEFT", p, "TOPLEFT", 16, -270 - (i - 1) * ROW_H)
      r.icon = r.frame:CreateTexture(nil, "ARTWORK")
      r.icon:SetSize(20, 20)
      r.icon:SetPoint("LEFT", r.frame, "LEFT", 4, 0)
      r.icon:SetTexCoord(0.08, 0.92, 0.08, 0.92)
      r.name = r.frame:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
      r.name:SetPoint("LEFT", r.icon, "RIGHT", 8, 0)
      r.name:SetWidth(230)
      r.name:SetJustifyH("LEFT")
      r.name:SetWordWrap(false)
      r.have = r.frame:CreateFontString(nil, "ARTWORK", "GameFontDisable")
      r.have:SetPoint("LEFT", r.frame, "LEFT", 276, 0)
      local label = r.frame:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
      label:SetPoint("LEFT", r.frame, "LEFT", 360, 0)
      label:SetText("keep")
      r.keep = number(r.frame, 46, 4,
        function()
          local it = cdb.items[offset + i]
          return it and it.keep
        end,
        function(v)
          local it = cdb.items[offset + i]
          if it then it.keep = clampKeep(v) end
        end)
      r.keep:SetPoint("LEFT", label, "RIGHT", 10, 0)
      r.remove = CreateFrame("Button", nil, r.frame, "UIPanelButtonTemplate")
      r.remove:SetSize(70, 20)
      r.remove:SetPoint("LEFT", r.keep, "RIGHT", 14, 0)
      r.remove:SetText("Remove")
      r.remove:SetScript("OnClick", function()
        local it = cdb.items[offset + i]
        if it then say("%s", removeItem(it.id)) end
      end)
      r.frame:Hide()
      p.rows[i] = r
    end
    p.range = words(p, "", 20, -274 - ROWS * ROW_H, "GameFontDisableSmall")

    p:EnableMouseWheel(true)
    p:SetScript("OnMouseWheel", function(_, delta)
      offset = offset - (delta > 0 and 1 or -1)
      W.refreshPage()
    end)
    p:SetScript("OnShow", function() W.refreshPage() end)
    -- Closing the settings ends a move that was started from them.
    p:SetScript("OnHide", function() W.endMove() end)

    local category = Settings.RegisterCanvasLayoutCategory(p, "Pantry")
    Settings.RegisterAddOnCategory(category)
    panel, panelCategory = p, category
  end
end

local function openSettings()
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
-- The slash command
---------------------------------------------------------------------------
local HELP = {
  "/pantry: open the settings",
  "/pantry add <item> <number>: keep that many of an item in your bags (shift-click the item into the chat line)",
  "/pantry remove <item>: take an item off the list",
  "/pantry list: what you keep, and how many you have",
  "/pantry check: show what is running low now",
  "/pantry move: move the notice; again when you are done",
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
    openSettings()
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
    if #cdb.items == 0 then say("nothing on the list. /pantry add or the settings page puts an item on it.") end
    for _, it in ipairs(cdb.items) do say("%s: %d of %d", nameOf(it.id), itemCount(it.id), it.keep) end
  elseif word == "check" then
    if not W.notice() then say("nothing is running low.") end
  elseif word == "move" then
    W.move()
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
local shopped      -- this merchant visit has been dealt with

local HANDLERS = {
  -- The game sends this once the window is up. Some merchants send it twice.
  MERCHANT_SHOW = function()
    if shopped then return end
    shopped = true
    if not db.buy then
      dbg("buying is switched off")
    elseif IsShiftKeyDown and IsShiftKeyDown() then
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
    if resting and was == false and db.tell then W.notice() end
  end,
  -- Logging in, a /reload, or a loading screen (a hearthstone, a boat).
  PLAYER_ENTERING_WORLD = function(login, reload)
    local was = resting
    resting = IsResting and IsResting() and true or false
    if login then
      -- The bags aren't always read yet: look a moment later.
      if resting and db.tell then
        C_Timer.After(LOGIN_WAIT, function()
          if resting and db.tell then W.notice() end
        end)
      end
    elseif not reload and resting and was == false and db.tell then
      W.notice()
    end
  end,
  BAG_UPDATE_DELAYED = function() W.refreshPage() end,
  GET_ITEM_INFO_RECEIVED = function() W.refreshPage() end,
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
    -- The page is an extra: everything else works without it.
    local built, err = pcall(W.buildPanel)
    if not built then panelError = tostring(err) end
    for _, it in ipairs(cdb.items) do nameOf(it.id) end  -- asks the game for the names it doesn't have
    ready = true
    if debugging then
      say("debug is on. /pantry debug or the settings page switches it off.")
      if panelError then say("no settings page: %s", panelError) end
    end
  elseif db and ready then
    local ok, err = pcall(HANDLERS[event], ...)
    if not ok then dbg("%s: %s", event, tostring(err)) end
  end
end)

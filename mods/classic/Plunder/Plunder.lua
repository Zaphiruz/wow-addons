-- Plunder: looting without the fuss. Loot goes straight to your bags,
-- clams and crates open by themselves, what you looted shows on screen,
-- group rolls follow your own rules, and a finished trade is summed up.
local ADDON = ...

local db, cdb               -- PlunderDB (the account), PlunderCharDB (this character)
local category, rollsCategory, panel, rollsPanel
local debugging = false
local switchDebug           -- switches debug on or off, from /plunder debug or the settings page

local function say(fmt, ...) print("|cff7fd0ffPlunder|r: " .. format(fmt, ...)) end
local function dbg(fmt, ...) if debugging then say("|cff999999" .. fmt .. "|r", ...) end end

-- Forever hides some values from addons at restricted moments ("secret
-- values"). They can't be compared or used as keys, so anything that might
-- be one is checked first. Classic Era has no issecretvalue.
local function isSecret(v) return issecretvalue ~= nil and issecretvalue(v) end
local function text(v) if not isSecret(v) and type(v) == "string" and v ~= "" then return v end end
local function number(v) if not isSecret(v) and type(v) == "number" then return v end end

-- Several parts of the addon listen to the same event, so each event has a
-- list of handlers. W is what one part offers the others.
local HANDLERS = {}
local function on(event, fn)
  local list = HANDLERS[event]
  if not list then
    list = {}
    HANDLERS[event] = list
  end
  list[#list + 1] = fn
end
local W = {}

local function chatLocked()
  return C_ChatInfo ~= nil and C_ChatInfo.InChatMessagingLockdown ~= nil and C_ChatInfo.InChatMessagingLockdown()
end
local function sendChat(msg, channel, to)
  local send = (C_ChatInfo and C_ChatInfo.SendChatMessage) or SendChatMessage
  return send ~= nil and (pcall(send, msg, channel, nil, to))
end

---------------------------------------------------------------------------
-- Rules for automatic rolls: what they can say
--
-- A rule is { when, value, roll }. when is one of the groups below, value
-- one of that group's values (none for "any"), roll one of ROLLS. Each
-- value has the word shown in the dropdown and a phrase for chat lines.
---------------------------------------------------------------------------
local MAX_RULES = 12
local ROLLS = { "need", "greed", "pass", "de", "ask" }
local ROLL_LABEL = { need = "Need", greed = "Greed", pass = "Pass", de = "Disenchant", ask = "Ask me" }
local ROLL_TYPE = { pass = 0, need = 1, greed = 2, de = 3 }  -- what RollOnLoot takes

local GROUPS = {
  { "quality_max", "Quality up to", {
    { 0, "Grey", "grey" }, { 1, "White", "white or lower" }, { 2, "Green", "green or lower" },
    { 3, "Blue", "blue or lower" }, { 4, "Purple", "purple or lower" } } },
  { "quality_min", "Quality from", {
    { 3, "Blue", "blue or higher" }, { 4, "Purple", "purple or higher" }, { 5, "Legendary", "legendary" } } },
  -- The numbers are the game's armor kinds. A cloak counts as cloth and a
  -- ring as "miscellaneous" there, so those two have values of their own.
  { "armor", "Armor", {
    { 1, "Cloth", "cloth armor" }, { 2, "Leather", "leather armor" }, { 3, "Mail", "mail armor" },
    { 4, "Plate", "plate armor" }, { 6, "Shield", "a shield" }, { "cloak", "Cloak", "a cloak" },
    { "jewelry", "Ring, necklace or trinket", "a ring, necklace or trinket" } } },
  -- The game's weapon kinds; -1 is any of them.
  { "weapon", "Weapon", {
    { -1, "Any weapon", "a weapon" }, { 0, "One-handed axe", "a one-handed axe" }, { 1, "Two-handed axe", "a two-handed axe" },
    { 4, "One-handed mace", "a one-handed mace" }, { 5, "Two-handed mace", "a two-handed mace" },
    { 7, "One-handed sword", "a one-handed sword" }, { 8, "Two-handed sword", "a two-handed sword" },
    { 15, "Dagger", "a dagger" }, { 13, "Fist weapon", "a fist weapon" }, { 6, "Polearm", "a polearm" },
    { 10, "Staff", "a staff" }, { 2, "Bow", "a bow" }, { 18, "Crossbow", "a crossbow" }, { 3, "Gun", "a gun" },
    { 16, "Thrown", "a thrown weapon" }, { 19, "Wand", "a wand" } } },
  { "kind", "Kind", {
    { "recipe", "Recipe", "a recipe" }, { "companion", "Mount or pet", "a mount or pet" },
    { "trade", "Trade goods", "trade goods" }, { "consumable", "Consumable", "a consumable" },
    { "quest", "Quest item", "a quest item" }, { "bag", "Bag", "a bag" } } },
  { "bind", "Binding", { { "pickup", "Bind on pickup", "bind on pickup" }, { "equip", "Bind on equip", "bind on equip" } } },
  { "any", "Anything else", {} },
}
local GROUP = {}
for _, g in ipairs(GROUPS) do GROUP[g[1]] = g end

-- The { value, label, phrase } of a rule's value, or nil if it has none.
local function valueOf(rule)
  local g = GROUP[rule.when]
  if not g then return end
  for _, v in ipairs(g[3]) do
    if v[1] == rule.value then return v end
  end
end

local function validRule(rule)
  if type(rule) ~= "table" or not GROUP[rule.when] or not ROLL_LABEL[rule.roll] then return false end
  if #GROUP[rule.when][3] == 0 then return true end
  return valueOf(rule) ~= nil
end

-- A rule's condition in words: "cloth armor", "green or lower".
function W.phrase(rule)
  local v = valueOf(rule)
  return v and v[3] or "anything else"
end

local function defaultRules()
  return {
    { when = "kind", value = "recipe", roll = "ask" },
    { when = "kind", value = "companion", roll = "ask" },
    { when = "quality_min", value = 5, roll = "ask" },
    { when = "bind", value = "pickup", roll = "ask" },
    { when = "armor", value = 1, roll = "ask" },
    { when = "quality_max", value = 2, roll = "greed" },
    { when = "any", roll = "ask" },
  }
end

---------------------------------------------------------------------------
-- Settings
---------------------------------------------------------------------------
local DEFAULTS = { fast = true, open = true, toasts = true, toastMoney = true, toastGroup = false,
                   toastQuality = 0, toastSize = 100, toastLines = 6, toastBack = 0, trade = "whisper" }
local CHAR_DEFAULTS = { rolls = false, noRaid = true }
local TRADE_MODES = { "off", "me", "whisper", "group" }
local TRADE_LABEL = { off = "Off", me = "Print it for you", whisper = "Whisper the other player", group = "Tell your group" }
local TOAST_QUALITY = { [0] = "Everything", "White and better", "Green and better", "Blue and better", "Purple and better" }
local TOAST_SIZES = { 75, 100, 125, 150, 175, 200 }  -- percent of the usual size
local TOAST_LINES = { 3, 10 }                        -- the fewest and the most toasts on screen at once
local TOAST_BACK = 5                                 -- the strip behind a toast: 0 (none) to 100 percent, in steps of this

local function loadSettings()
  if type(PlunderDB) ~= "table" then PlunderDB = {} end
  if type(PlunderCharDB) ~= "table" then PlunderCharDB = {} end
  db, cdb = PlunderDB, PlunderCharDB
  for k, v in pairs(DEFAULTS) do
    if type(db[k]) ~= type(v) then db[k] = v end
  end
  if not TRADE_LABEL[db.trade] then db.trade = DEFAULTS.trade end
  if not TOAST_QUALITY[db.toastQuality] then db.toastQuality = DEFAULTS.toastQuality end
  local sized = false
  for _, pct in ipairs(TOAST_SIZES) do sized = sized or db.toastSize == pct end
  if not sized then db.toastSize = DEFAULTS.toastSize end
  local lines = db.toastLines
  if lines ~= math.floor(lines) or lines < TOAST_LINES[1] or lines > TOAST_LINES[2] then db.toastLines = DEFAULTS.toastLines end
  local back = db.toastBack
  if back < 0 or back > 100 or back % TOAST_BACK ~= 0 then db.toastBack = DEFAULTS.toastBack end
  -- How trades were summed up before the minimap list switched that off.
  if type(db.tradeWas) ~= "string" or not TRADE_LABEL[db.tradeWas] or db.tradeWas == "off" then db.tradeWas = nil end
  if type(db.minimap) ~= "table" then db.minimap = {} end
  if type(db.minimap.hide) ~= "boolean" then db.minimap.hide = false end
  if type(db.minimap.angle) ~= "number" then db.minimap.angle = 200 end  -- left, a little below the middle
  if type(db.leave) ~= "table" then db.leave = {} end  -- item ID -> name: containers to keep closed
  local at = db.toastAt
  if type(at) ~= "table" or type(at[1]) ~= "string" or type(at[2]) ~= "number" or type(at[3]) ~= "number" then
    db.toastAt = nil
  end
  db.debug = db.debug == true   -- saved, so it is still on after a /reload
  debugging = db.debug

  for k, v in pairs(CHAR_DEFAULTS) do
    if type(cdb[k]) ~= type(v) then cdb[k] = v end
  end
  if type(cdb.rules) ~= "table" then
    cdb.rules = defaultRules()
  else
    local kept = {}
    for _, rule in ipairs(cdb.rules) do
      if validRule(rule) and #kept < MAX_RULES then
        kept[#kept + 1] = { when = rule.when, value = rule.value, roll = rule.roll }
      end
    end
    cdb.rules = kept
  end
  local items = {}
  if type(cdb.items) == "table" then
    for id, roll in pairs(cdb.items) do
      if type(id) == "number" and ROLL_LABEL[roll] then items[id] = roll end
    end
  end
  cdb.items = items  -- item ID -> roll: items with a roll of their own
end

---------------------------------------------------------------------------
-- Items
---------------------------------------------------------------------------
local getInfo = (C_Item and C_Item.GetItemInfo) or GetItemInfo
local getInstant = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant

local function itemID(link)
  if type(link) == "number" then return link end
  return type(link) == "string" and tonumber(link:match("item:(%d+)")) or nil
end

-- What the rules need to know about an item, from its link or ID, or nil
-- when the game hasn't loaded it yet. name, quality and bop can be given
-- when something else already said them.
function W.describe(link, name, quality, bop)
  local id = itemID(link)
  if not (id and getInfo and getInstant) then return end
  local item = { id = id, link = link, name = name, quality = quality, bop = bop }
  local instant = { pcall(getInstant, id) }  -- ok, id, type, subtype, equip slot, icon, class, subclass
  if not instant[1] or not number(instant[7]) then return end
  item.equip, item.class, item.sub = text(instant[5]) or "", instant[7], number(instant[8])
  local info = { pcall(getInfo, link) }      -- ok, name, link, quality, ... , [15] how it binds
  if info[1] then
    item.name = item.name or text(info[2])
    item.quality = item.quality or number(info[4])
    item.bind = number(info[15])
    if item.bop == nil and item.bind then item.bop = item.bind == 1 end
  end
  if not item.quality then return end
  return item
end

---------------------------------------------------------------------------
-- Fast loot
--
-- When the game would auto loot a corpse (its Auto Loot setting, flipped by
-- the Auto Loot key), every slot is taken at once instead of one by one.
-- The loot window is made see-through meanwhile and comes back the moment
-- something is left that needs you: a locked slot, an item for the master
-- looter to hand out, a bind question, full bags.
---------------------------------------------------------------------------
do
  local REVEAL_WAIT, REVEAL_MAX = 0.3, 3  -- seconds until leftovers show, and until the window shows whatever happened
  local LOOTING_MAX = 60                  -- seconds a loot window is believed to stay open
  local OPENED_FOR = 3                    -- seconds a container Plunder opened takes to show its loot
  local SLOT_ITEM = 1
  local hidden, hides = false, 0
  local lootingSince

  function W.looting() return lootingSince ~= nil and GetTime() - lootingSince < LOOTING_MAX end

  function W.autoLootOn()
    if GetCVarBool then return GetCVarBool("autoLootDefault") == true end
    return GetCVar ~= nil and GetCVar("autoLootDefault") == "1"
  end

  -- Would the game auto loot this corpse?
  local function autoLooting()
    local flipped = IsModifiedClick ~= nil and IsModifiedClick("AUTOLOOTTOGGLE")
    return W.autoLootOn() ~= (flipped and true or false)
  end

  function W.lootLeft()
    local n = 0
    for slot = 1, GetNumLootItems() do
      local kind = GetLootSlotType(slot)
      if kind and kind ~= 0 then n = n + 1 end
    end
    return n
  end

  local function reveal()
    if not hidden then return end
    hidden = false
    if LootFrame then LootFrame:SetAlpha(1) end
  end

  local function hide()
    if not LootFrame then return end
    hidden = true
    hides = hides + 1
    local mine = hides
    LootFrame:SetAlpha(0)
    C_Timer.After(REVEAL_WAIT, function()
      if hidden and mine == hides and W.lootLeft() > 0 then
        dbg("something is still in the loot window: showing it")
        reveal()
      end
    end)
    C_Timer.After(REVEAL_MAX, function()
      if hidden and mine == hides then reveal() end
    end)
  end

  -- Under master loot, items at or above the threshold are handed out by
  -- the master looter, not taken.
  local function handedOut(quality)
    if not (IsInGroup and IsInGroup()) then return false end
    local get = C_PartyInfo and C_PartyInfo.GetLootMethod
    local master = Enum and Enum.LootMethod and Enum.LootMethod.Masterlooter
    if not (get and master) or get() ~= master then return false end
    return (number(quality) or 0) >= (GetLootThreshold and number(GetLootThreshold()) or 2)
  end

  local function takeAll()
    local held = 0
    for slot = GetNumLootItems(), 1, -1 do
      local kind = GetLootSlotType(slot)
      if kind and kind ~= 0 then
        local _, name, _, _, quality, locked = GetLootSlotInfo(slot)
        if locked then
          held = held + 1
          dbg("%s is locked (not yours to take): left in the window", text(name) or "a slot")
        elseif kind == SLOT_ITEM and handedOut(quality) then
          held = held + 1
          dbg("%s is for the master looter to hand out: left in the window", text(name) or "an item")
        else
          LootSlot(slot)
        end
      end
    end
    return held
  end

  on("LOOT_READY", function()
    lootingSince = GetTime()
    local opened = W.opened and GetTime() - W.opened < OPENED_FOR
    if not opened then
      if not db.fast then return end
      if not autoLooting() then
        dbg("loot: the game isn't auto looting this one (its Auto Loot setting, or the key is held), so the window is yours")
        return
      end
    end
    hide()
    if takeAll() > 0 then reveal() end
  end)
  on("LOOT_OPENED", function() lootingSince = GetTime() end)
  on("LOOT_CLOSED", function()
    lootingSince, W.opened = nil, nil
    reveal()
  end)
  on("LOOT_BIND_CONFIRM", reveal)
  on("UI_ERROR_MESSAGE", function(_, msg)
    msg = text(msg)
    if hidden and msg and (msg == ERR_INV_FULL or msg == ERR_ITEM_MAX_COUNT) then
      dbg("%s Showing the loot window.", msg)
      reveal()
    end
  end)
end

---------------------------------------------------------------------------
-- Opening containers
--
-- A bag item the game marks as holding loot (a clam, a crate, a lockbox
-- that has been picked) is used, one at a time. Using an item at a vendor
-- sells it, at the bank stores it, at a mailbox attaches it and in a trade
-- offers it, so nothing is opened while one of those is up.
---------------------------------------------------------------------------
do
  local OPEN_WAIT, RETRY_WAIT, POLL = 0.5, 2, 1  -- seconds
  local MAX_TRIES = 2
  local BAGS = 4
  local windows = {}  -- the windows an event said are open, by name
  -- The windows that change what using a bag item does. kinds are the
  -- game's names for being at one (Enum.PlayerInteractionType), frames are
  -- Blizzard's windows for it. A trade is with a player, so the game has no
  -- answer for it: its events and its window are all there is.
  local WINDOWS = {
    { name = "vendor", kinds = { "Merchant" }, frames = { "MerchantFrame" } },
    { name = "bank", kinds = { "Banker", "CharacterBanker", "AccountBanker", "GuildBanker" },
      frames = { "BankFrame", "GuildBankFrame" } },
    { name = "mail", kinds = { "MailInfo" }, frames = { "MailFrame" } },
    { name = "auction", kinds = { "Auctioneer" }, frames = { "AuctionHouseFrame", "AuctionFrame" } },
    { name = "trade", kinds = {}, frames = { "TradeFrame" } },
  }
  local tried = {}    -- "bag:slot:item" -> { n = times it was used, count = its stack then, said }
  local waiting = false
  local scanTip

  -- Is this a lockbox nobody has picked yet? Its tooltip says "Locked".
  local function lockedBox(bag, slot)
    if C_TooltipInfo and C_TooltipInfo.GetBagItem then
      local ok, data = pcall(C_TooltipInfo.GetBagItem, bag, slot)
      if not ok or isSecret(data) or type(data) ~= "table" or type(data.lines) ~= "table" then return true end
      for _, line in ipairs(data.lines) do
        if type(line) == "table" and text(line.leftText) == LOCKED then return true end
      end
      return false
    end
    if not scanTip then scanTip = CreateFrame("GameTooltip", "PlunderScanTip", nil, "GameTooltipTemplate") end
    scanTip:SetOwner(UIParent, "ANCHOR_NONE")
    scanTip:ClearLines()
    scanTip:SetBagItem(bag, slot)
    for i = 1, scanTip:NumLines() or 0 do
      local line = _G["PlunderScanTipTextLeft" .. i]
      if line and line:GetText() == LOCKED then return true end
    end
    return false
  end

  -- A try only counts while the same thing is still in that slot. A
  -- container that opened has left it (or its stack is smaller), and the
  -- next one to land there starts afresh: without this the third clam to
  -- land in one slot was never opened.
  local function forget()
    for key, t in pairs(tried) do
      local bag, slot, id = key:match("^(%d+):(%d+):(%d+)$")
      local info = C_Container.GetContainerItemInfo(tonumber(bag), tonumber(slot))
      local hidden = isSecret(info) or (type(info) == "table" and (isSecret(info.itemID) or isSecret(info.stackCount)))
      if not hidden and not (type(info) == "table" and info.itemID == tonumber(id) and info.stackCount == t.count) then
        tried[key] = nil
      end
    end
  end

  -- The first container to open: bag, slot, its key in tried, its name, its stack.
  local function candidate()
    for bag = 0, BAGS do
      for slot = 1, number(C_Container.GetContainerNumSlots(bag)) or 0 do
        local info = C_Container.GetContainerItemInfo(bag, slot)
        if not isSecret(info) and type(info) == "table" and not isSecret(info.hasLoot) and info.hasLoot == true
           and not info.isLocked then
          local id = number(info.itemID)
          if id and not db.leave[id] then
            local key = bag .. ":" .. slot .. ":" .. id
            local name = text(info.itemName) or text(info.hyperlink) or "a container"
            local t = tried[key]
            if t and t.n >= MAX_TRIES then
              if not t.said then
                t.said = true
                dbg("leaving %s alone: it was used %d times and is still there", name, t.n)
              end
            elseif not lockedBox(bag, slot) then
              return bag, slot, key, name, number(info.stackCount)
            end
          end
        end
      end
    end
  end

  -- Does the game say you are at one of these kinds of window? The second
  -- result is whether it answered at all.
  local function atOne(kinds)
    local ask = C_PlayerInteractionManager and C_PlayerInteractionManager.IsInteractingWithNpcOfType
    local types = Enum and Enum.PlayerInteractionType
    if not ask or type(types) ~= "table" then return false, false end
    local answered = false
    for _, kind in ipairs(kinds) do
      if types[kind] ~= nil then
        local ok, yes = pcall(ask, types[kind])
        if ok and not isSecret(yes) then
          answered = true
          if yes == true then return true, true end
        end
      end
    end
    return false, answered
  end

  local function onScreen(frames)
    for _, name in ipairs(frames) do
      local f = _G[name]
      if type(f) == "table" and f.IsShown and f:IsShown() then return true end
    end
    return false
  end

  -- The window that is in the way, and how Plunder knows. The game is
  -- asked each time: MAIL_SHOW came without a MAIL_CLOSED on Forever (seen
  -- in game), and a window remembered from its event alone then stopped
  -- everything until a /reload. An event is only believed while the game
  -- can't say otherwise.
  function W.windowUp()
    for _, w in ipairs(WINDOWS) do
      local yes, answered = atOne(w.kinds)
      if yes then return w.name, "the game says so" end
      if onScreen(w.frames) then return w.name, "it is on screen" end
      if windows[w.name] then
        if not answered then return w.name, "an event said so" end
        windows[w.name] = nil
        dbg("the %s window was marked open, but the game says it is closed", w.name)
      end
    end
  end

  -- Why nothing can be opened right now, and whether to look again by
  -- itself (true) or wait for the game to say it's over.
  local function blocked()
    if InCombatLockdown() then return "you're in a fight" end
    local window = W.windowUp()
    if window then return "the " .. window .. " window is open" end
    if UnitIsDeadOrGhost("player") then return "you're dead", true end
    if (UnitCastingInfo and UnitCastingInfo("player")) or (UnitChannelInfo and UnitChannelInfo("player"))
       or (CastingInfo and CastingInfo()) or (ChannelInfo and ChannelInfo()) then
      return "you're casting", true
    end
    if W.looting() then return "you're looting", true end
  end

  local function look()
    waiting = false
    if not (db.open and C_Container and C_Container.UseContainerItem) then return end
    local bag, slot, key, name, count = candidate()
    if not bag then return end
    local why, passing = blocked()
    if why then
      dbg("not opening %s yet: %s", name, why)
      if passing then W.lookSoon(POLL) end
      return
    end
    local t = tried[key] or { n = 0 }
    t.n, t.count = t.n + 1, count
    tried[key] = t
    dbg("opening %s", name)
    W.opened = GetTime()
    pcall(C_Container.UseContainerItem, bag, slot)
    W.lookSoon(RETRY_WAIT)
  end

  function W.lookSoon(wait)
    if waiting then return end
    waiting = true
    C_Timer.After(wait or OPEN_WAIT, look)
  end
  function W.lookAgain()
    tried = {}
    W.lookSoon()
  end

  local function window(name, shows, hides)
    on(shows, function() windows[name] = true end)
    on(hides, function()
      windows[name] = nil
      W.lookSoon()
    end)
  end
  window("vendor", "MERCHANT_SHOW", "MERCHANT_CLOSED")
  window("bank", "BANKFRAME_OPENED", "BANKFRAME_CLOSED")
  window("mail", "MAIL_SHOW", "MAIL_CLOSED")
  window("auction", "AUCTION_HOUSE_SHOW", "AUCTION_HOUSE_CLOSED")
  window("trade", "TRADE_SHOW", "TRADE_CLOSED")
  on("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", function() W.lookSoon() end)
  on("BAG_UPDATE_DELAYED", function()
    forget()  -- now, while the slot it left is still empty
    W.lookSoon()
  end)
  on("LOOT_CLOSED", function() W.lookSoon() end)
  on("PLAYER_REGEN_ENABLED", function() W.lookSoon() end)
  on("PLAYER_ENTERING_WORLD", function() W.lookAgain() end)
end

---------------------------------------------------------------------------
-- Toasts
--
-- The chat lines the game writes for loot are read with the game's own
-- wording turned into patterns, so it works in any language the game is in.
---------------------------------------------------------------------------
do
  -- How many show at once (db.toastLines) and how big they are
  -- (db.toastSize, a percentage) are the player's: the frame has a line
  -- for the most there can be, and is scaled as a whole.
  local MOST_LINES, TOAST_TIME = TOAST_LINES[2], 5
  local LINE_HEIGHT, WIDTH = 20, 320
  local COIN = "Interface\\Icons\\INV_Misc_Coin_01"
  local frame
  local active = {}  -- the toasts on screen, oldest first: { text, icon, till }

  -- "%s receives loot: %sx%d." -> "^(.+) receives loot: (.+)x(%d+)%.$"
  local function pattern(fmt)
    if type(fmt) ~= "string" then return end
    fmt = fmt:gsub("[%(%)%.%+%-%*%?%[%]%^%$]", "%%%0")
    fmt = fmt:gsub("%%%d?%$?s", "(.+)"):gsub("%%%d?%$?d", "(%%d+)")
    return "^" .. fmt .. "$"
  end
  local SELF, SELF_MANY = pattern(LOOT_ITEM_SELF), pattern(LOOT_ITEM_SELF_MULTIPLE)
  local OTHER, OTHER_MANY = pattern(LOOT_ITEM), pattern(LOOT_ITEM_MULTIPLE)
  local MONEY, SHARE = pattern(YOU_LOOT_MONEY), pattern(LOOT_MONEY_SPLIT)

  -- The three coins, with the game's own words for an amount of each
  -- ("%d Gold") turned into a pattern that finds the number in a chat line.
  local COINS = {
    { words = GOLD_AMOUNT, icon = "Interface\\MoneyFrame\\UI-GoldIcon" },
    { words = SILVER_AMOUNT, icon = "Interface\\MoneyFrame\\UI-SilverIcon" },
    { words = COPPER_AMOUNT, icon = "Interface\\MoneyFrame\\UI-CopperIcon" },
  }
  for _, coin in ipairs(COINS) do
    local fmt = coin.words
    local from, to
    if type(fmt) == "string" then from, to = fmt:find("%%%d?%$?d") end
    if from then
      local function exact(s) return (s:gsub("%p", "%%%0")) end
      coin.pattern = exact(fmt:sub(1, from - 1)) .. "(%d[%d%.,]*)" .. exact(fmt:sub(to + 1))
    end
  end

  -- One line for an amount of money: each coin's number with its own
  -- picture after it, leaving out the coins there are none of.
  function W.coinLine(gold, silver, copper)
    local parts = {}
    for i, n in ipairs({ gold, silver, copper }) do
      if n > 0 then parts[#parts + 1] = n .. "|T" .. COINS[i].icon .. ":0:0:2:0|t" end
    end
    return table.concat(parts, " ")
  end

  -- The same from the game's words ("3 Silver, 20 Copper"), or nil when
  -- no amount can be read from them.
  local function coinsIn(words)
    local amounts, any = {}, false
    for i, coin in ipairs(COINS) do
      local n = coin.pattern and words:match(coin.pattern)
      n = n and tonumber((n:gsub("%D", ""))) or 0
      amounts[i] = n
      any = any or n > 0
    end
    if any then return W.coinLine(amounts[1], amounts[2], amounts[3]) end
  end

  local function render()
    local first = math.max(1, #active - db.toastLines + 1)
    local dark = db.toastBack / 100  -- how dark the strip behind each toast is, 0 for none
    for i = 1, MOST_LINES do
      local line, toast = frame.lines[i], active[first + i - 1]
      if toast then
        line.label:SetText(toast.text)
        line.icon:SetTexture(toast.icon)
        line.back:SetColorTexture(0, 0, 0, dark)
        line.back:SetShown(dark > 0)
        line:Show()
      else
        line:Hide()
      end
    end
  end

  local function expire()
    local t = GetTime()
    while active[1] and active[1].till <= t do tremove(active, 1) end
    render()
  end

  function W.toast(label, icon)
    if not frame then return end
    active[#active + 1] = { text = label, icon = icon, till = GetTime() + TOAST_TIME }
    while #active > db.toastLines do tremove(active, 1) end
    render()
    C_Timer.After(TOAST_TIME + 0.05, expire)
  end

  on("CHAT_MSG_LOOT", function(msg)
    if not db.toasts then return end
    msg = text(msg)
    if not msg then return end
    local who, link, count
    if SELF_MANY then link, count = msg:match(SELF_MANY) end
    if not link and SELF then link = msg:match(SELF) end
    if not link and db.toastGroup then
      if OTHER_MANY then who, link, count = msg:match(OTHER_MANY) end
      if not link and OTHER then who, link = msg:match(OTHER) end
    end
    if not (link and link:find("|Hitem:")) then return end
    local info = getInfo and { pcall(getInfo, link) } or {}
    local quality = info[1] and number(info[4])
    if quality and quality < db.toastQuality then return end
    local label = link
    if count and (tonumber(count) or 1) > 1 then label = label .. " x" .. count end
    if who then label = label .. "  |cffaaaaaa" .. who .. "|r" end
    W.toast(label, info[1] and info[11] or nil)
  end)

  on("CHAT_MSG_MONEY", function(msg)
    if not (db.toasts and db.toastMoney) then return end
    msg = text(msg)
    if not msg then return end
    local words = (MONEY and msg:match(MONEY)) or (SHARE and msg:match(SHARE)) or msg
    local line = coinsIn(words)
    -- Words that can't be counted show as the game wrote them, beside a coin.
    W.toast(line or words, not line and COIN or nil)
  end)

  -- A scaled frame measures its own place in its own size, so the place
  -- is kept in the screen's measure and divided here: the toasts stay
  -- where they are when their size changes.
  local function place()
    local at, scale = db.toastAt, db.toastSize / 100
    frame:ClearAllPoints()
    if at then
      frame:SetPoint(at[1], UIParent, at[1], at[2] / scale, at[3] / scale)
    else
      frame:SetPoint("CENTER", UIParent, "CENTER", 320 / scale, -80 / scale)
    end
  end

  -- The two toasts /plunder test shows, in place of what is on screen.
  function W.sampleToasts()
    active = {}
    W.toast("|cff1eff00[A sample of loot]|r x2")
    W.toast(W.coinLine(0, 12, 40))
  end

  -- Size the toasts as the settings say; with sample, show two to see it by.
  function W.sizeToasts(sample)
    if not frame then return end
    frame:SetScale(db.toastSize / 100)
    frame:SetSize(WIDTH, db.toastLines * LINE_HEIGHT)
    place()
    if sample then W.sampleToasts() end
  end

  function W.buildToasts()
    frame = CreateFrame("Frame", "PlunderToasts", UIParent)
    frame:SetFrameStrata("MEDIUM")
    frame:SetMovable(true)
    frame:SetClampedToScreen(true)
    frame:EnableMouse(false)
    frame:RegisterForDrag("LeftButton")
    frame:SetScript("OnDragStart", function(self) self:StartMoving() end)
    frame:SetScript("OnDragStop", function(self)
      self:StopMovingOrSizing()
      local point, _, _, x, y = self:GetPoint()
      if type(point) == "string" and type(x) == "number" and type(y) == "number" then
        local scale = db.toastSize / 100
        db.toastAt = { point, x * scale, y * scale }
      end
    end)
    W.sizeToasts()

    -- Shown while the toasts are being moved: a tinted box to drag.
    local handle = CreateFrame("Frame", nil, frame)
    handle:SetAllPoints()
    local tint = handle:CreateTexture(nil, "BACKGROUND")
    tint:SetAllPoints()
    tint:SetColorTexture(0.1, 0.4, 0.6, 0.5)
    local words = handle:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    words:SetPoint("CENTER")
    words:SetText("Plunder toasts: drag me\nRight-click when done")
    handle:Hide()
    handle.words = words
    frame.handle = handle
    -- The frame only catches the mouse while the box shows.
    frame:SetScript("OnMouseUp", function(_, button)
      if button == "RightButton" then W.moveToasts(false) end
    end)

    frame.lines = {}
    for i = 1, MOST_LINES do
      local line = CreateFrame("Frame", nil, frame)
      line:SetSize(WIDTH, LINE_HEIGHT)
      line:SetPoint("TOPLEFT", 0, -(i - 1) * LINE_HEIGHT)
      line.icon = line:CreateTexture(nil, "ARTWORK")
      line.icon:SetSize(LINE_HEIGHT - 4, LINE_HEIGHT - 4)
      line.icon:SetPoint("LEFT", 0, 0)
      line.label = line:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
      line.label:SetPoint("LEFT", line.icon, "RIGHT", 5, 0)
      line.label:SetJustifyH("LEFT")
      -- The strip behind a toast (db.toastBack): from the line's left edge
      -- to a little past its words, and lower than the line so that two
      -- strips don't touch.
      line.back = line:CreateTexture(nil, "BACKGROUND")
      line.back:SetPoint("LEFT", line, "LEFT", -3, 0)
      line.back:SetPoint("RIGHT", line.label, "RIGHT", 6, 0)
      line.back:SetHeight(LINE_HEIGHT - 2)
      line.back:Hide()
      line:Hide()
      frame.lines[i] = line
    end
  end

  -- Show or hide the box the toasts are dragged by: on, off, or the other
  -- way round when nothing is said. Returns whether it shows. It closes
  -- with the settings page, by a right-click on it, or by /plunder move.
  function W.moveToasts(moving)
    if moving == nil then moving = not frame.handle:IsShown() end
    frame.handle:SetShown(moving)
    frame:EnableMouse(moving)
    if panel then panel.move:SetText(moving and "Done moving" or "Move the toasts") end
    return moving
  end
end

---------------------------------------------------------------------------
-- Automatic rolls
--
-- When a roll starts, the item is looked up in your own list, then in the
-- rules from the top. "Ask me" (and anything that doesn't fit a rule)
-- leaves the game's roll window alone.
---------------------------------------------------------------------------
do
  local JEWELRY = { INVTYPE_FINGER = true, INVTYPE_NECK = true, INVTYPE_TRINKET = true }
  local ARMOR, WEAPON = 4, 2
  local KIND = { recipe = 9, trade = 7, consumable = 0, quest = 12, bag = 1 }
  local MISC, PET, MOUNT = 15, 2, 5
  local rolledFor = {}  -- roll ID -> the roll Plunder made, to answer the game's bind question

  local function fits(rule, item)
    local when, value = rule.when, rule.value
    if when == "any" then
      return true
    elseif when == "quality_max" then
      return item.quality <= value
    elseif when == "quality_min" then
      return item.quality >= value
    elseif when == "armor" then
      if item.class ~= ARMOR then return false end
      if value == "cloak" then return item.equip == "INVTYPE_CLOAK" end
      if value == "jewelry" then return JEWELRY[item.equip] == true end
      return item.sub == value and item.equip ~= "INVTYPE_CLOAK"
    elseif when == "weapon" then
      return item.class == WEAPON and (value == -1 or item.sub == value)
    elseif when == "kind" then
      if value == "companion" then return item.class == MISC and (item.sub == PET or item.sub == MOUNT) end
      return item.class == KIND[value]
    elseif when == "bind" then
      if value == "pickup" then return item.bop == true end
      return item.bind == 2
    end
    return false
  end

  -- The roll for an item, and why: "your list" or "rule 6: green or lower".
  function W.decide(item)
    local own = cdb.items[item.id]
    if own then return own, "your list" end
    for i, rule in ipairs(cdb.rules) do
      if fits(rule, item) then return rule.roll, format("rule %d: %s", i, W.phrase(rule)) end
    end
    return "ask", "no rule fits"
  end

  on("START_LOOT_ROLL", function(rollID)
    if not cdb.rolls then return end
    rollID = number(rollID)
    if not rollID then return end
    if cdb.noRaid and IsInRaid() then
      dbg("a roll started: automatic rolls are off in raids")
      return
    end
    local _, name, _, quality, bop, canNeed, canGreed, canDisenchant = GetLootRollItemInfo(rollID)
    name = text(name)
    if not name then return end
    local link = text(GetLootRollItemLink(rollID))
    local item = W.describe(link, name, number(quality), bop == true)
    if not item then
      dbg("%s: the game can't describe it yet, so it's your call", name)
      return
    end
    local roll, why = W.decide(item)
    if roll == "ask" then
      dbg("%s: your call (%s)", link, why)
      return
    end
    local offered = roll == "pass" or (roll == "need" and canNeed == true) or (roll == "greed" and canGreed == true)
      or (roll == "de" and canDisenchant == true)
    if not offered then
      say("%s: %s says %s, but the game doesn't offer that here: your call.", link, why, ROLL_LABEL[roll])
      return
    end
    rolledFor[rollID] = ROLL_TYPE[roll]
    say("%s on %s (%s).", ROLL_LABEL[roll], link, why)
    RollOnLoot(rollID, ROLL_TYPE[roll])
  end)

  -- The game asks before a roll that would bind the item to you. A rule
  -- that rolls on such an item has already said yes.
  local function answer(rollID, rollType)
    rollID = number(rollID)
    if not rollID or rolledFor[rollID] == nil or rolledFor[rollID] ~= number(rollType) then return end
    ConfirmLootRoll(rollID, rollType)
    C_Timer.After(0, function()
      if StaticPopup_Hide then pcall(StaticPopup_Hide, "CONFIRM_LOOT_ROLL", rollID) end
    end)
  end
  on("CONFIRM_LOOT_ROLL", answer)
  on("CONFIRM_DISENCHANT_ROLL", answer)
  on("PLAYER_ENTERING_WORLD", function() rolledFor = {} end)

  -- A line on an item's tooltip, while you're in a group: what the rules
  -- would do with it.
  local function tooltipLine(tip, link)
    if not (cdb and cdb.rolls and IsInGroup()) then return end
    if isSecret(link) then return end
    local item = W.describe(link)
    if not item then return end
    local roll, why = W.decide(item)
    -- A blank line and our name first, so the line stands apart from what
    -- other addons have put above it.
    tip:AddLine(" ")
    tip:AddLine("|cffffd100Plunder|r")
    tip:AddLine(format("|cffffffffWould %s (%s)|r", roll == "ask" and "ask you" or ("roll " .. ROLL_LABEL[roll]), why))
  end

  -- A macro on a bar that shows an item has a tooltip of its own kind, so
  -- the call for items doesn't run for it: what the macro shows is in the
  -- first line of the tooltip's data, as a kind (an item or a spell) and a
  -- number. Returns the item's number, or nil and what was there instead.
  local function macroItem(data)
    local lines = not isSecret(data) and type(data) == "table" and data.lines
    local line = not isSecret(lines) and type(lines) == "table" and lines[1]
    local kind, id
    if not isSecret(line) and type(line) == "table" then kind, id = line.tooltipType, line.tooltipID end
    if not isSecret(kind) and kind == Enum.TooltipDataType.Item and number(id) then return id end
    local function word(v) return isSecret(v) and "hidden" or v == nil and "none" or tostring(v) end
    return nil, format("no item (kind %s, number %s)", word(kind), word(id))
  end

  local lastSaid  -- what debug last said of a macro's tooltip
  local function onMacroTip(tip, data)
    if tip ~= GameTooltip then return end
    local id, other = macroItem(data)
    if debugging then
      local found = id and ("item " .. id) or other
      if found ~= lastSaid then
        lastSaid = found
        dbg("a macro's tooltip shows %s", found)
      end
    end
    if id then pcall(tooltipLine, tip, id) end
  end

  function W.hookTooltip()
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
      pcall(TooltipDataProcessor.AddTooltipPostCall, Enum.TooltipDataType.Item, function(tip, data)
        if tip ~= GameTooltip or isSecret(data) or type(data) ~= "table" then return end
        pcall(tooltipLine, tip, data.hyperlink or data.id)
      end)
      if Enum.TooltipDataType.Macro then
        pcall(TooltipDataProcessor.AddTooltipPostCall, Enum.TooltipDataType.Macro, function(tip, data)
          pcall(onMacroTip, tip, data)
        end)
      end
    elseif GameTooltip and GameTooltip.HookScript then
      pcall(GameTooltip.HookScript, GameTooltip, "OnTooltipSetItem", function(tip)
        local ok, _, link = pcall(tip.GetItem, tip)
        if ok then pcall(tooltipLine, tip, link) end
      end)
    end
  end
end

---------------------------------------------------------------------------
-- Trades
--
-- What each side put in is read each time one of you presses Trade, and
-- the last such reading is what changed hands: after any change in the
-- window both have to press again. When the game says the trade is
-- complete, it is summed up. 0.3.0 waited for the game to say that both had
-- pressed, and on Forever a finished trade was never summed up (seen in
-- game, 7 Dec 2026): so nothing here needs "both pressed" to come, or to
-- come before the slots empty.
---------------------------------------------------------------------------
do
  local ENCHANT_SLOT = TRADE_ENCHANT_SLOT or 7  -- "will not be traded": an enchant or a lock to pick
  local MAX_CHAT = 255
  local RECENT = 5  -- seconds from the window closing to the game saying the trade is complete
  local trade       -- the open trade: { partner, mine, theirs, changed, closed }

  local function coins(copper)
    local parts = {}
    local gold, silver = math.floor(copper / 10000), math.floor(copper % 10000 / 100)
    if gold > 0 then parts[#parts + 1] = gold .. "g" end
    if silver > 0 then parts[#parts + 1] = silver .. "s" end
    if copper % 100 > 0 then parts[#parts + 1] = (copper % 100) .. "c" end
    return table.concat(parts, " ")
  end

  -- What one side put in the six slots that change hands, and its coins.
  local function side(itemInfo, itemLink, money)
    local parts = {}
    for slot = 1, ENCHANT_SLOT - 1 do
      local name, _, count = itemInfo(slot)
      name = text(name)
      if name then
        local link = text(itemLink(slot)) or ("[" .. name .. "]")
        count = number(count) or 1
        parts[#parts + 1] = count > 1 and (link .. " x" .. count) or link
      end
    end
    local copper = number(money()) or 0
    if copper > 0 then parts[#parts + 1] = coins(copper) end
    return parts
  end

  -- What is in the window now: your side, then theirs.
  local function read()
    local mine = side(GetTradePlayerItemInfo, GetTradePlayerItemLink, GetPlayerTradeMoney)
    local theirs = side(GetTradeTargetItemInfo, GetTradeTargetItemLink, GetTargetTradeMoney)
    -- An enchant on the item in the last slot is given by the other side.
    local name, _, _, _, enchant = GetTradePlayerItemInfo(ENCHANT_SLOT)
    if text(name) and text(enchant) then
      theirs[#theirs + 1] = enchant .. " on " .. (text(GetTradePlayerItemLink(ENCHANT_SLOT)) or name)
    end
    local theirName, _, _, _, _, myEnchant = GetTradeTargetItemInfo(ENCHANT_SLOT)
    if text(theirName) and text(myEnchant) then
      mine[#mine + 1] = myEnchant .. " on " .. (text(GetTradeTargetItemLink(ENCHANT_SLOT)) or theirName)
    end
    return mine, theirs
  end

  local function listed(parts) return #parts > 0 and table.concat(parts, ", ") or "nothing" end

  -- The game says who has Trade pressed: 1 for yes, your side first. At a
  -- press the window is read and kept. With neither pressed, something in
  -- the window changed, and the next press starts afresh. A press that
  -- finds the window empty straight after one that found something is the
  -- trade going through, not a new offer, so the earlier reading stays.
  local function pressed(mine, theirs)
    if not trade then return end
    local me, them = number(mine) == 1, number(theirs) == 1
    if not me and not them then
      trade.changed = true
      dbg("trade: nobody has Trade pressed now")
      return
    end
    local giving, getting = read()
    if #giving > 0 or #getting > 0 or trade.changed or not trade.mine then
      trade.mine, trade.theirs, trade.changed = giving, getting, false
    end
    dbg("trade: %s Trade. You give: %s. They give: %s.",
      (me and them and "both of you pressed") or (me and "you pressed") or "they pressed", listed(giving), listed(getting))
  end

  -- prefix and the parts as chat lines of at most MAX_CHAT letters.
  local function lines(prefix, parts)
    local out, line, started = {}, prefix, false
    for _, part in ipairs(parts) do
      local piece = started and (", " .. part) or part
      if started and #line + #piece + 1 > MAX_CHAT then
        out[#out + 1] = line .. ","
        line, piece = "and: ", part
      end
      line, started = line .. piece, true
    end
    out[#out + 1] = line .. "."
    return out
  end

  local function finish()
    local t = trade
    trade = nil
    if not t or db.trade == "off" then return end
    if t.closed and GetTime() - t.closed > RECENT then
      dbg("a trade is complete, but its window closed %d seconds ago: no summary", GetTime() - t.closed)
      return
    end
    if not t.mine then
      dbg("the trade is complete, but the game never said that either of you pressed Trade: no summary")
      return
    end
    if #t.mine == 0 and #t.theirs == 0 then
      dbg("the trade is complete and nothing changed hands: no summary")
      return
    end
    local partner = t.partner
    local mode = db.trade
    local channel = "WHISPER"
    if mode == "group" then
      channel = (IsInRaid() and "RAID") or (IsInGroup() and "PARTY") or nil
      if not channel then mode = "me" end
    end
    if mode == "me" then
      local who = partner and partner.name or "them"
      if #t.mine > 0 then say("You gave %s: %s.", who, table.concat(t.mine, ", ")) end
      if #t.theirs > 0 then say("%s gave you: %s.", partner and partner.name or "They", table.concat(t.theirs, ", ")) end
      return
    end
    if not partner then
      dbg("the game didn't name who you traded with: no summary")
      return
    end
    if chatLocked() then
      dbg("chat is locked right now: no trade summary")
      return
    end
    local mineFirst = mode == "whisper" and "I gave you: " or ("I gave " .. partner.name .. ": ")
    local theirsFirst = mode == "whisper" and "You gave me: " or (partner.name .. " gave me: ")
    local to = mode == "whisper" and partner.to or nil
    local all = {}
    if #t.mine > 0 then
      for _, line in ipairs(lines(mineFirst, t.mine)) do all[#all + 1] = line end
    end
    if #t.theirs > 0 then
      for _, line in ipairs(lines(theirsFirst, t.theirs)) do all[#all + 1] = line end
    end
    for _, line in ipairs(all) do
      if #line <= MAX_CHAT then sendChat(line, channel, to) end
    end
    dbg("trade summary sent: %d line(s) by %s", #all, channel:lower())
  end

  on("TRADE_SHOW", function()
    trade = {}
    local ok, first, second = pcall(UnitName, "NPC")
    first = ok and text(first)
    if first then
      -- The second name is the realm on Classic Era and the surname on Forever;
      -- a whisper takes "First-Second" for both.
      second = text(second)
      trade.partner = { name = first, to = second and (first .. "-" .. second) or first }
    end
  end)
  on("TRADE_ACCEPT_UPDATE", pressed)
  on("TRADE_CLOSED", function()
    if trade and not trade.closed then trade.closed = GetTime() end
  end)
  on("UI_INFO_MESSAGE", function(_, msg)
    if trade and ERR_TRADE_COMPLETE and text(msg) == ERR_TRADE_COMPLETE then finish() end
  end)
end

---------------------------------------------------------------------------
-- Settings pages (Options > AddOns > Plunder, and Automatic rolls under it)
--
-- The dropdowns are Plunder's own: one menu frame, filled for whichever
-- button opened it. Blizzard's dropdown templates differ between the games.
---------------------------------------------------------------------------
local GOLD = "|cffffd100"
local buildPanels, refreshPanel, refreshRolls

do
  local WIDTH = 600
  local MENU_WIDTH, MENU_LINE, MENU_ITEMS = 200, 18, 21  -- the longest list is the toasts' background
  local ROW_HEIGHT = 24
  local ARROW = "Interface\\Buttons\\UI-ScrollBar-ScrollDownButton-Up"
  local menu, catcher

  local function closeMenu()
    if not menu then return end
    menu:Hide()
    catcher:Hide()
    menu.owner = nil
  end

  -- Open the menu under a button, or close it if that button has it open.
  -- choices is a list of { value, label }; pick is called with the value.
  local function openMenu(owner, choices, current, pick)
    if menu:IsShown() and menu.owner == owner then
      closeMenu()
      return
    end
    menu.owner, menu.pick = owner, pick
    for i, item in ipairs(menu.items) do
      local choice = choices[i]
      if choice then
        item.value = choice[1]
        item:SetText(choice[1] == current and (GOLD .. choice[2] .. "|r") or choice[2])
        item:Show()
      else
        item:Hide()
      end
    end
    menu:SetSize(MENU_WIDTH, math.min(#choices, MENU_ITEMS) * MENU_LINE + 8)
    menu:ClearAllPoints()
    menu:SetPoint("TOPLEFT", owner, "BOTTOMLEFT", 0, -2)
    catcher:Show()
    menu:Show()
  end

  local function buildMenu()
    catcher = CreateFrame("Button", nil, UIParent)
    catcher:SetAllPoints(UIParent)
    catcher:SetFrameStrata("FULLSCREEN_DIALOG")
    catcher:SetFrameLevel(100)
    catcher:RegisterForClicks("AnyUp")
    catcher:SetScript("OnClick", closeMenu)
    catcher:Hide()

    menu = CreateFrame("Frame", nil, UIParent)
    menu:SetFrameStrata("FULLSCREEN_DIALOG")
    menu:SetFrameLevel(110)
    menu:SetClampedToScreen(true)
    menu:EnableMouse(true)
    menu:SetSize(MENU_WIDTH, MENU_LINE + 8)
    menu:Hide()
    local edge = menu:CreateTexture(nil, "BACKGROUND")
    edge:SetAllPoints()
    edge:SetColorTexture(0.6, 0.5, 0.2, 1)
    local back = menu:CreateTexture(nil, "BORDER")
    back:SetPoint("TOPLEFT", 1, -1)
    back:SetPoint("BOTTOMRIGHT", -1, 1)
    back:SetColorTexture(0.05, 0.05, 0.05, 1)
    menu.items = {}
    for i = 1, MENU_ITEMS do
      local item = CreateFrame("Button", nil, menu)
      item:SetSize(MENU_WIDTH - 8, MENU_LINE)
      item:SetPoint("TOPLEFT", 4, -4 - (i - 1) * MENU_LINE)
      item:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
      item:SetNormalFontObject("GameFontHighlightSmall")
      item:SetText(" ")
      local label = item:GetFontString()
      if type(label) == "table" then
        label:ClearAllPoints()
        label:SetPoint("LEFT", 6, 0)
        label:SetPoint("RIGHT", -6, 0)
        label:SetJustifyH("LEFT")
      end
      item:SetScript("OnClick", function(self)
        local pick, value = menu.pick, self.value
        closeMenu()
        if pick then pick(value) end
      end)
      item:Hide()
      menu.items[i] = item
    end
  end

  -- A button that looks like a dropdown: its text is the current choice.
  local function dropdown(parent, width)
    local b = CreateFrame("Button", nil, parent)
    b:SetSize(width, 20)
    local edge = b:CreateTexture(nil, "BACKGROUND")
    edge:SetAllPoints()
    edge:SetColorTexture(0.4, 0.4, 0.4, 1)
    local back = b:CreateTexture(nil, "BORDER")
    back:SetPoint("TOPLEFT", 1, -1)
    back:SetPoint("BOTTOMRIGHT", -1, 1)
    back:SetColorTexture(0.08, 0.08, 0.08, 1)
    local arrow = b:CreateTexture(nil, "ARTWORK")
    arrow:SetSize(16, 16)
    arrow:SetPoint("RIGHT", -1, 0)
    arrow:SetTexture(ARROW)
    b:SetNormalFontObject("GameFontHighlightSmall")
    b:SetText(" ")
    local label = b:GetFontString()
    if type(label) == "table" then
      label:ClearAllPoints()
      label:SetPoint("LEFT", 6, 0)
      label:SetPoint("RIGHT", -18, 0)
      label:SetJustifyH("LEFT")
    end
    return b
  end

  local function heading(parent, words, y)
    local h = parent:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    h:SetPoint("TOPLEFT", 16, y)
    h:SetText(words)
    return h
  end

  local function note(parent, words, x, y, width)
    local n = parent:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    n:SetPoint("TOPLEFT", x, y)
    n:SetWidth(width or (WIDTH - x))
    n:SetJustifyH("LEFT")
    n:SetText(words)
    return n
  end

  -- A tick box with its words; click(checked) runs when it is clicked.
  local function tick(parent, words, x, y, click)
    local box = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
    box:SetPoint("TOPLEFT", x, y)
    box:SetScript("OnClick", function(self) click(self:GetChecked() and true or false) end)
    local label = parent:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    label:SetPoint("LEFT", box, "RIGHT", 2, 0)
    label:SetText(words)
    return box
  end

  local function button(parent, words, width, click)
    local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
    b:SetSize(width, 22)
    b:SetText(words)
    b:SetScript("OnClick", click)
    return b
  end

  function refreshPanel()
    if not panel then return end
    panel.fast:SetChecked(db.fast)
    panel.open:SetChecked(db.open)
    panel.toasts:SetChecked(db.toasts)
    panel.toastMoney:SetChecked(db.toastMoney)
    panel.toastGroup:SetChecked(db.toastGroup)
    panel.toastQuality:SetText(TOAST_QUALITY[db.toastQuality])
    panel.toastSize:SetText(db.toastSize .. "%")
    panel.toastLines:SetText(tostring(db.toastLines))
    panel.toastBack:SetText(db.toastBack == 0 and "None" or (db.toastBack .. "%"))
    panel.trade:SetText(TRADE_LABEL[db.trade])
    panel.minimap:SetChecked(not db.minimap.hide)
    panel.debug:SetChecked(debugging)
    local auto = W.autoLootOn()
    panel.autoLoot:SetShown(not auto)
    panel.fastNote:SetText(auto
      and "It follows the game's Auto Loot: hold the Auto Loot key (Shift, unless you changed it) to see the loot window instead."
      or "The game's Auto Loot is off, so fast loot only runs while you hold the Auto Loot key (Shift, unless you changed it).")
  end

  local function buildPanel()
    panel = CreateFrame("Frame")
    panel.name = "Plunder"
    local title = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOPLEFT", 16, -16)
    title:SetText("Plunder")

    heading(panel, "Looting", -48)
    panel.fast = tick(panel, "Fast loot: take everything at once, without the loot window", 14, -64, function(v) db.fast = v end)
    panel.fastNote = note(panel, " ", 44, -92, WIDTH - 60)
    panel.autoLoot = button(panel, "Switch the game's Auto Loot on", 230, function()
      if SetCVar then SetCVar("autoLootDefault", "1") end
      refreshPanel()
    end)
    panel.autoLoot:SetPoint("TOPLEFT", 44, -122)
    panel.open = tick(panel, "Open clams, crates and unlocked lockboxes by themselves", 14, -148, function(v)
      db.open = v
      if v then W.lookAgain() end
    end)
    note(panel, "Never in a fight, or at a vendor, bank, mailbox, auction house or trade. "
      .. "/plunder leave and a shift-clicked item keeps that kind of container closed.", 44, -176, WIDTH - 60)

    heading(panel, "Toasts", -214)
    panel.toasts = tick(panel, "Show what you loot on screen", 14, -230, function(v) db.toasts = v end)
    panel.toastMoney = tick(panel, "Coins too", 44, -256, function(v) db.toastMoney = v end)
    panel.toastGroup = tick(panel, "Your group's loot too, with who got it", 44, -282, function(v) db.toastGroup = v end)
    local show = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    show:SetPoint("TOPLEFT", 50, -318)
    show:SetText("Show")
    panel.toastQuality = dropdown(panel, 150)
    panel.toastQuality:SetPoint("LEFT", show, "RIGHT", 8, 0)
    panel.toastQuality:SetScript("OnClick", function(self)
      local choices = {}
      for q = 0, #TOAST_QUALITY do choices[#choices + 1] = { q, TOAST_QUALITY[q] } end
      openMenu(self, choices, db.toastQuality, function(q)
        db.toastQuality = q
        refreshPanel()
      end)
    end)
    panel.move = button(panel, "Move the toasts", 150, function() W.moveToasts() end)
    panel.move:SetPoint("LEFT", panel.toastQuality, "RIGHT", 16, 0)

    -- Picking any of the three shows two sample toasts, to see the change by.
    local size = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    size:SetPoint("TOPLEFT", 50, -346)
    size:SetText("Size")
    panel.toastSize = dropdown(panel, 150)
    panel.toastSize:SetPoint("LEFT", panel.toastQuality, "LEFT", 0, -28)
    panel.toastSize:SetScript("OnClick", function(self)
      local choices = {}
      for _, pct in ipairs(TOAST_SIZES) do choices[#choices + 1] = { pct, pct .. "%" } end
      openMenu(self, choices, db.toastSize, function(pct)
        db.toastSize = pct
        W.sizeToasts(true)
        refreshPanel()
      end)
    end)
    local lines = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    lines:SetPoint("LEFT", panel.toastSize, "RIGHT", 16, 0)
    lines:SetText("Lines at once")
    panel.toastLines = dropdown(panel, 60)
    panel.toastLines:SetPoint("LEFT", lines, "RIGHT", 8, 0)
    panel.toastLines:SetScript("OnClick", function(self)
      local choices = {}
      for n = TOAST_LINES[1], TOAST_LINES[2] do choices[#choices + 1] = { n, tostring(n) } end
      openMenu(self, choices, db.toastLines, function(n)
        db.toastLines = n
        W.sizeToasts(true)
        refreshPanel()
      end)
    end)
    local back = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    back:SetPoint("LEFT", panel.toastLines, "RIGHT", 16, 0)
    back:SetText("Background")
    panel.toastBack = dropdown(panel, 70)
    panel.toastBack:SetPoint("LEFT", back, "RIGHT", 8, 0)
    panel.toastBack:SetScript("OnClick", function(self)
      local choices = { { 0, "None" } }
      for pct = TOAST_BACK, 100, TOAST_BACK do choices[#choices + 1] = { pct, pct .. "%" } end
      openMenu(self, choices, db.toastBack, function(pct)
        db.toastBack = pct
        W.sizeToasts(true)
        refreshPanel()
      end)
    end)

    heading(panel, "Trades", -384)
    local after = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    after:SetPoint("TOPLEFT", 20, -406)
    after:SetText("After a trade, sum up what changed hands:")
    panel.trade = dropdown(panel, 190)
    panel.trade:SetPoint("LEFT", after, "RIGHT", 8, 0)
    panel.trade:SetScript("OnClick", function(self)
      local choices = {}
      for _, mode in ipairs(TRADE_MODES) do choices[#choices + 1] = { mode, TRADE_LABEL[mode] } end
      openMenu(self, choices, db.trade, function(mode)
        if mode == "off" and db.trade ~= "off" then db.tradeWas = db.trade end
        db.trade = mode
        refreshPanel()
      end)
    end)

    note(panel, "Automatic rolls have their own page: Automatic rolls, under Plunder in the list on the left.", 16, -442)

    panel.minimap = tick(panel, "Show the minimap button", 14, -468, function(v) W.showMinimap(v) end)
    note(panel, "Left-click it for a list that switches Plunder's parts on and off. Same as /plunder minimap.", 44, -496, WIDTH - 60)

    -- Ticking the box does what /plunder debug does.
    panel.debug = tick(panel, "Debug messages", 14, -518, function(v) switchDebug(v) end)
    note(panel, "Print what Plunder sees and why it holds back, in grey, in your chat window. "
      .. "Same as /plunder debug. Stays on until you switch it off.", 44, -546, WIDTH - 60)

    panel:SetScript("OnShow", refreshPanel)
    -- The box the toasts are dragged by goes away with the page.
    panel:SetScript("OnHide", function()
      closeMenu()
      W.moveToasts(false)
    end)
    panel.menu, panel.catcher = menu, catcher
  end

  local function groupChoices()
    local choices = {}
    for _, g in ipairs(GROUPS) do choices[#choices + 1] = { g[1], g[2] } end
    return choices
  end
  local function valueChoices(when)
    local choices = {}
    for _, v in ipairs(GROUP[when][3]) do choices[#choices + 1] = { v[1], v[2] } end
    return choices
  end
  local function rollChoices()
    local choices = {}
    for _, roll in ipairs(ROLLS) do choices[#choices + 1] = { roll, ROLL_LABEL[roll] } end
    return choices
  end

  function refreshRolls()
    if not rollsPanel then return end
    rollsPanel.on:SetChecked(cdb.rolls)
    rollsPanel.noRaid:SetChecked(cdb.noRaid)
    for i, row in ipairs(rollsPanel.rows) do
      local rule = cdb.rules[i]
      if rule then
        local value = valueOf(rule)
        row.when:SetText(GROUP[rule.when][2])
        row.value:SetText(value and value[2] or " ")
        row.value:SetShown(value ~= nil)
        row.roll:SetText(ROLL_LABEL[rule.roll])
        row.frame:Show()
      else
        row.frame:Hide()
      end
    end
    rollsPanel.add:SetEnabled(#cdb.rules < MAX_RULES)
    local own = {}
    for id, roll in pairs(cdb.items) do
      local info = getInfo and { pcall(getInfo, id) } or {}
      own[#own + 1] = format("%s: %s", (info[1] and text(info[3])) or ("item " .. id), ROLL_LABEL[roll])
    end
    table.sort(own)
    rollsPanel.items:SetText((#own > 0 and ("Items with a roll of their own: " .. table.concat(own, ", ") .. ".\n") or "")
      .. "Give an item its own roll with /plunder roll, the item shift-clicked, then need, greed, pass, de, ask or none.")
  end

  local function buildRolls()
    rollsPanel = CreateFrame("Frame")
    rollsPanel.name = "Automatic rolls"
    local title = rollsPanel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOPLEFT", 16, -16)
    title:SetText("Automatic rolls")

    rollsPanel.on = tick(rollsPanel, "Roll for me by these rules (this character)", 14, -44, function(v) cdb.rolls = v end)
    rollsPanel.noRaid = tick(rollsPanel, "Never roll for me in a raid", 14, -70, function(v) cdb.noRaid = v end)
    note(rollsPanel, "Read from the top: the first rule that fits the item decides. Ask me leaves the game's roll window up for you.",
      16, -104)

    rollsPanel.rows = {}
    for i = 1, MAX_RULES do
      local frame = CreateFrame("Frame", nil, rollsPanel)
      frame:SetSize(WIDTH, ROW_HEIGHT)
      frame:SetPoint("TOPLEFT", 16, -130 - (i - 1) * ROW_HEIGHT)
      local row = { frame = frame }
      local n = frame:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      n:SetPoint("LEFT", 0, 0)
      n:SetWidth(18)
      n:SetText(tostring(i))

      row.when = dropdown(frame, 120)
      row.when:SetPoint("LEFT", 22, 0)
      row.when:SetScript("OnClick", function(self)
        local rule = cdb.rules[i]
        openMenu(self, groupChoices(), rule.when, function(when)
          if when ~= rule.when then
            local first = GROUP[when][3][1]
            rule.when, rule.value = when, first and first[1] or nil
          end
          refreshRolls()
        end)
      end)

      row.value = dropdown(frame, 180)
      row.value:SetPoint("LEFT", row.when, "RIGHT", 6, 0)
      row.value:SetScript("OnClick", function(self)
        local rule = cdb.rules[i]
        openMenu(self, valueChoices(rule.when), rule.value, function(value)
          rule.value = value
          refreshRolls()
        end)
      end)

      row.roll = dropdown(frame, 100)
      row.roll:SetPoint("LEFT", row.value, "RIGHT", 6, 0)
      row.roll:SetScript("OnClick", function(self)
        local rule = cdb.rules[i]
        openMenu(self, rollChoices(), rule.roll, function(roll)
          rule.roll = roll
          refreshRolls()
        end)
      end)

      row.up = button(frame, "Up", 40, function()
        closeMenu()
        if i > 1 then cdb.rules[i], cdb.rules[i - 1] = cdb.rules[i - 1], cdb.rules[i] end
        refreshRolls()
      end)
      row.up:SetPoint("LEFT", row.roll, "RIGHT", 8, 0)
      row.down = button(frame, "Down", 50, function()
        closeMenu()
        if i < #cdb.rules then cdb.rules[i], cdb.rules[i + 1] = cdb.rules[i + 1], cdb.rules[i] end
        refreshRolls()
      end)
      row.down:SetPoint("LEFT", row.up, "RIGHT", 2, 0)
      row.remove = button(frame, "X", 24, function()
        closeMenu()
        tremove(cdb.rules, i)
        refreshRolls()
      end)
      row.remove:SetPoint("LEFT", row.down, "RIGHT", 2, 0)
      rollsPanel.rows[i] = row
    end

    rollsPanel.add = button(rollsPanel, "Add a rule", 110, function()
      closeMenu()
      if #cdb.rules < MAX_RULES then cdb.rules[#cdb.rules + 1] = { when = "any", roll = "ask" } end
      refreshRolls()
    end)
    rollsPanel.add:SetPoint("TOPLEFT", 38, -134 - MAX_RULES * ROW_HEIGHT)
    rollsPanel.items = note(rollsPanel, " ", 16, -168 - MAX_RULES * ROW_HEIGHT)

    rollsPanel:SetScript("OnShow", refreshRolls)
    rollsPanel:SetScript("OnHide", closeMenu)
    rollsPanel.menu, rollsPanel.catcher = menu, catcher
  end

  function buildPanels()
    buildMenu()
    buildPanel()
    buildRolls()
    if Settings and Settings.RegisterCanvasLayoutCategory then
      category = Settings.RegisterCanvasLayoutCategory(panel, "Plunder")
      if Settings.RegisterCanvasLayoutSubcategory then
        rollsCategory = Settings.RegisterCanvasLayoutSubcategory(category, rollsPanel, "Automatic rolls")
      end
      Settings.RegisterAddOnCategory(category)
    end
    refreshPanel()
    refreshRolls()
  end
end

---------------------------------------------------------------------------
-- Commands
---------------------------------------------------------------------------
local HELP = {
  "/plunder  -  open the settings",
  "/plunder rolls  -  open the automatic rolls page",
  "/plunder roll [item] need, greed, pass, de, ask or none  -  give an item its own roll; with just the item, say what would be rolled",
  "/plunder leave [item]  -  keep a kind of container closed, or let it open again",
  "/plunder move  -  show the box the toasts are dragged by; right-click it when you're done",
  "/plunder minimap  -  hide the minimap button, or show it again",
  "/plunder test  -  show two sample toasts",
  "/plunder debug  -  print what Plunder sees and why it holds back",
}
local ROLL_WORD = { need = "need", greed = "greed", pass = "pass", de = "de", disenchant = "de", ask = "ask" }

-- Open the settings window at one of our pages. The game blocks addons from
-- opening it during combat (and blames the addon), so in a fight it waits
-- and opens when the fight ends.
local settingsWaiting

local function openSettings(which)
  if not which then
    say("the settings window isn't available here.")
  elseif InCombatLockdown() then
    settingsWaiting = which
    say("the settings can't be opened in a fight. They'll open when it ends.")
  else
    settingsWaiting = nil
    pcall(Settings.OpenToCategory, which:GetID())
  end
end
on("PLAYER_REGEN_ENABLED", function()
  if settingsWaiting then openSettings(settingsWaiting) end
end)

---------------------------------------------------------------------------
-- The minimap button
--
-- Left-click opens one flat list of Plunder's parts, each with a tick: a
-- click on a line switches that part, and the list stays open. Right-click
-- opens the settings. The button sits on the minimap's edge at
-- PlunderDB.minimap.angle (degrees, 0 = right, 90 = top) and can be dragged
-- around it.
---------------------------------------------------------------------------
do
  local ICON = "Interface\\Icons\\INV_Misc_Coin_01"
  local LINE, LIST_WIDTH, TOP = 20, 250, 24
  local button, quickList, catcher

  -- on() says whether the part is switched on, flip() switches it, detail()
  -- is how it is on when there is more than one way.
  local SWITCHES = {
    { name = "Fast loot", on = function() return db.fast end, flip = function() db.fast = not db.fast end },
    { name = "Open clams and crates", on = function() return db.open end, flip = function()
        db.open = not db.open
        if db.open then W.lookAgain() end
      end },
    { name = "Loot toasts on screen", on = function() return db.toasts end, flip = function() db.toasts = not db.toasts end },
    { name = "Automatic rolls", on = function() return cdb.rolls end, flip = function() cdb.rolls = not cdb.rolls end },
    { name = "Trade summary", on = function() return db.trade ~= "off" end,
      detail = function() return TRADE_LABEL[db.trade]:lower() end,
      flip = function()
        if db.trade == "off" then
          db.trade = db.tradeWas or DEFAULTS.trade
        else
          db.tradeWas, db.trade = db.trade, "off"
        end
      end },
  }

  local function refreshList()
    for i, row in ipairs(quickList.rows) do
      local switch = SWITCHES[i]
      local isOn = switch.on() and true or false
      row.check:SetShown(isOn)
      row.label:SetText((isOn and switch.detail) and (switch.name .. ": " .. switch.detail()) or switch.name)
    end
  end

  local function closeList()
    if quickList then quickList:Hide() end
  end

  local function toggleList()
    if quickList:IsShown() then
      closeList()
      return
    end
    refreshList()
    quickList:ClearAllPoints()
    quickList:SetPoint("TOPRIGHT", button, "BOTTOMLEFT", 6, 6)
    catcher:Show()
    quickList:Show()
  end

  local function buildList()
    -- Covers the screen while the list is open, so a click anywhere else closes it.
    catcher = CreateFrame("Button", nil, UIParent)
    catcher:SetAllPoints(UIParent)
    catcher:SetFrameStrata("FULLSCREEN_DIALOG")
    catcher:SetFrameLevel(100)
    catcher:RegisterForClicks("AnyUp")
    catcher:SetScript("OnClick", closeList)
    catcher:Hide()

    quickList = CreateFrame("Frame", "PlunderQuickList", UIParent)
    quickList:SetFrameStrata("FULLSCREEN_DIALOG")
    quickList:SetFrameLevel(110)
    quickList:SetClampedToScreen(true)
    quickList:EnableMouse(true)
    quickList:SetSize(LIST_WIDTH, TOP + #SWITCHES * LINE + 6)
    quickList.catcher = catcher
    quickList:SetScript("OnHide", function() catcher:Hide() end)
    quickList:Hide()
    tinsert(UISpecialFrames, "PlunderQuickList")  -- Escape closes it

    local edge = quickList:CreateTexture(nil, "BACKGROUND")
    edge:SetAllPoints()
    edge:SetColorTexture(0.6, 0.5, 0.2, 1)
    local back = quickList:CreateTexture(nil, "BORDER")
    back:SetPoint("TOPLEFT", 1, -1)
    back:SetPoint("BOTTOMRIGHT", -1, 1)
    back:SetColorTexture(0.05, 0.05, 0.05, 1)
    local title = quickList:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    title:SetPoint("TOPLEFT", 8, -6)
    title:SetText("Plunder")

    quickList.rows = {}
    for i = 1, #SWITCHES do
      local row = CreateFrame("Button", nil, quickList)
      row:SetSize(LIST_WIDTH - 8, LINE)
      row:SetPoint("TOPLEFT", 4, -TOP - (i - 1) * LINE)
      row:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
      local box = row:CreateTexture(nil, "ARTWORK")
      box:SetTexture("Interface\\Buttons\\UI-CheckBox-Up")
      box:SetSize(LINE, LINE)
      box:SetPoint("LEFT", 0, 0)
      row.check = row:CreateTexture(nil, "OVERLAY")
      row.check:SetTexture("Interface\\Buttons\\UI-CheckBox-Check")
      row.check:SetSize(LINE, LINE)
      row.check:SetPoint("LEFT", 0, 0)
      row.label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      row.label:SetPoint("LEFT", box, "RIGHT", 4, 0)
      row.label:SetJustifyH("LEFT")
      row:SetScript("OnClick", function()
        SWITCHES[i].flip()
        refreshList()
        refreshPanel()
        refreshRolls()
      end)
      quickList.rows[i] = row
    end
  end

  local function place()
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
    place()
  end

  local function showTip(self)
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:SetText("Plunder")
    for _, switch in ipairs(SWITCHES) do
      if switch.on() then
        GameTooltip:AddLine(switch.name .. ": " .. (switch.detail and switch.detail() or "on"), 1, 1, 1)
      else
        GameTooltip:AddLine(switch.name .. ": off", 0.6, 0.6, 0.6)
      end
    end
    GameTooltip:AddLine("Left-click: switch these on or off", 0.5, 0.8, 1)
    GameTooltip:AddLine("Right-click: settings", 0.5, 0.8, 1)
    GameTooltip:AddLine("Drag: move around the minimap", 0.5, 0.8, 1)
    GameTooltip:Show()
  end

  function W.buildMinimap()
    if type(Minimap) ~= "table" then return end
    buildList()
    local b = CreateFrame("Button", "PlunderMinimapButton", Minimap)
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
    icon:SetTexture(ICON)
    icon:SetTexCoord(0.05, 0.95, 0.05, 0.95)
    icon:SetSize(17, 17)
    icon:SetPoint("TOPLEFT", 7, -6)
    local border = b:CreateTexture(nil, "OVERLAY")
    border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
    border:SetSize(53, 53)
    border:SetPoint("TOPLEFT")

    b:SetScript("OnClick", function(_, which)
      if which == "RightButton" then
        closeList()
        openSettings(category)
      else
        toggleList()
      end
    end)
    b:SetScript("OnDragStart", function(self)
      closeList()
      self:SetScript("OnUpdate", followCursor)
    end)
    b:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
    b:SetScript("OnEnter", showTip)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)

    button = b
    place()
    W.showMinimap()
  end

  -- Show or hide the button: on, off, or as saved when nothing is said.
  -- Returns whether there is a button at all.
  function W.showMinimap(show)
    if show ~= nil then db.minimap.hide = not show end
    if button then
      button:SetShown(not db.minimap.hide)
      if db.minimap.hide then closeList() end
    end
    refreshPanel()
    return button ~= nil
  end
end

-- The item link in what was typed, its ID, and the words after it.
local function linked(rest)
  local from, to = rest:find("|Hitem:.-|h.-|h")
  if not from then return end
  local link = rest:sub(from, to)
  local colored = rest:match("(|c%x%x%x%x%x%x%x%x" .. link:gsub("%p", "%%%0") .. "|r)")
  local after = rest:sub(to + 1):gsub("^|r", "")
  return colored or link, itemID(link), strtrim(after):lower()
end

local function rollCommand(rest)
  local link, id, word = linked(rest)
  if not id then
    if rest ~= "" then
      say("shift-click an item into the chat box after /plunder roll, then say need, greed, pass, de, ask or none.")
      return
    end
    local own = {}
    for itemId, roll in pairs(cdb.items) do
      local info = getInfo and { pcall(getInfo, itemId) } or {}
      own[#own + 1] = format("%s: %s", (info[1] and text(info[3])) or ("item " .. itemId), ROLL_LABEL[roll])
    end
    table.sort(own)
    if #own == 0 then
      say("no item has a roll of its own. Shift-click one into the chat box after /plunder roll, then say need, greed, pass, de or ask.")
    else
      say("items with a roll of their own: %s.", table.concat(own, ", "))
    end
    return
  end
  if word == "" then
    local item = W.describe(link)
    if not item then
      say("%s: the game hasn't loaded that item yet. Try again in a moment.", link)
      return
    end
    local roll, why = W.decide(item)
    say("%s: Plunder would %s (%s).%s", link, roll == "ask" and "ask you" or ("roll " .. ROLL_LABEL[roll]), why,
      cdb.rolls and "" or " Automatic rolls are switched off.")
  elseif word == "none" or word == "clear" then
    cdb.items[id] = nil
    say("%s is off your list: the rules decide.", link)
  elseif ROLL_WORD[word] then
    cdb.items[id] = ROLL_WORD[word]
    say("%s is on your list: %s.", link, ROLL_LABEL[ROLL_WORD[word]])
  else
    say("say need, greed, pass, de, ask or none after the item.")
  end
  refreshRolls()
end

local function leaveCommand(rest)
  local link, id = linked(rest)
  if not id then
    local kept = {}
    for _, name in pairs(db.leave) do kept[#kept + 1] = tostring(name) end
    table.sort(kept)
    if #kept > 0 then say("kept closed: %s.", table.concat(kept, ", ")) end
    say("Shift-click a container into the chat box after /plunder leave to keep that kind closed, or to let it open again.")
    return
  end
  if db.leave[id] then
    db.leave[id] = nil
    say("%s will be opened again.", link)
    W.lookAgain()
  else
    db.leave[id] = link:match("%[(.-)%]") or ("item " .. id)
    say("%s stays closed from now on.", link)
  end
end

-- Debug is saved for the account: it stays on over a /reload, until it is
-- switched off again.
function switchDebug(on)
  debugging = on and true or false
  db.debug = debugging
  if panel then panel.debug:SetChecked(debugging) end
  say("debug %s.", debugging and "on" or "off")
  if not debugging then return end
  say("The game's Auto Loot is %s. Fast loot %s, opening %s, toasts %s, automatic rolls %s, trade summary: %s.",
    W.autoLootOn() and "on" or "off", db.fast and "on" or "off", db.open and "on" or "off",
    db.toasts and "on" or "off", cdb.rolls and "on" or "off", TRADE_LABEL[db.trade]:lower())
  local window, how = W.windowUp()
  if window then
    say("In the way of opening containers: the %s window (%s).", window, how)
  else
    say("No window that stops containers opening is up.")
  end
end

SLASH_PLUNDER1 = "/plunder"
SlashCmdList.PLUNDER = function(msg)
  if not (db and panel) then
    say("didn't finish loading. Try /reload, and check for errors.")
    return
  end
  msg = strtrim(msg or "")
  local word, rest = msg:match("^(%S*)%s*(.-)$")
  word = word:lower()
  if word == "" then
    openSettings(category)
  elseif word == "rolls" then
    openSettings(rollsCategory or category)
  elseif word == "roll" then
    rollCommand(rest)
  elseif word == "leave" then
    leaveCommand(rest)
  elseif word == "test" then
    W.sampleToasts()
    say("two sample toasts are showing. /plunder move lets you drag them somewhere else.")
  elseif word == "move" then
    if W.moveToasts() then
      say("drag the blue box to where the toasts should be. Right-click it, or type /plunder move again, when you're done.")
    else
      say("the toasts stay where you put them.")
    end
  elseif word == "minimap" then
    local show = db.minimap.hide
    if not W.showMinimap(show) then
      say("there is no minimap here to put a button on.")
    elseif show then
      say("the minimap button is showing.")
    else
      say("the minimap button is hidden. /plunder minimap brings it back.")
    end
  elseif word == "debug" then
    switchDebug(not debugging)
  elseif word == "help" then
    for _, line in ipairs(HELP) do say("%s", line) end
  else
    say("no command called %s. Type /plunder help for commands.", word)
  end
end

---------------------------------------------------------------------------
-- Startup
---------------------------------------------------------------------------
local events = CreateFrame("Frame")
pcall(events.RegisterEvent, events, "ADDON_LOADED")
pcall(events.RegisterEvent, events, "PLAYER_LOGIN")
for e in pairs(HANDLERS) do pcall(events.RegisterEvent, events, e) end

events:SetScript("OnEvent", function(_, event, ...)
  if event == "ADDON_LOADED" then
    if ... == ADDON then loadSettings() end
  elseif event == "PLAYER_LOGIN" then
    if not db then return end
    W.buildToasts()
    buildPanels()
    local built, err = pcall(W.buildMinimap)   -- an extra: Plunder works without it
    if not built then dbg("no minimap button: %s", tostring(err)) end
    W.hookTooltip()
    if debugging then say("debug is on. /plunder debug or the settings page switches it off.") end
  elseif db and panel then
    -- Some values are hidden on Forever and error when tested, so each
    -- handler runs under pcall: a hidden value is skipped.
    for _, fn in ipairs(HANDLERS[event]) do
      local ok, err = pcall(fn, ...)
      if not ok then dbg("%s: %s", event, tostring(err)) end
    end
  end
end)

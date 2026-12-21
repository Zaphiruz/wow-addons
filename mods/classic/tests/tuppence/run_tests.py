"""Runs Tuppence.lua against a small fake WoW API. Usage: python run_tests.py path/to/Tuppence.lua

tools/tuppence_filter_cases.py loads this file for MOCK and GUARD, so the
scenarios run only when it is the program."""
import pathlib
import sys
from lupa import lua51

ADDON = open(sys.argv[1], encoding="utf-8").read() if __name__ == "__main__" else None
GUARD = (pathlib.Path(__file__).parent.parent / "guard_globals.lua").read_text(encoding="utf-8")

MOCK = r'''
out, events = {}, {}
function print(...) local t = {} for i = 1, select("#", ...) do t[#t+1] = tostring(select(i, ...)) end out[#out+1] = table.concat(t, " ") end
format, tinsert, tremove, wipe = string.format, table.insert, table.remove, function(t) for k in pairs(t) do t[k] = nil end return t end
function strtrim(s) return (s:gsub("^%s+", ""):gsub("%s+$", "")) end
function must(c, m) if not c then error("MOCK: " .. m, 2) end end
SlashCmdList = {}
UISpecialFrames = {}
StaticPopupDialogs = {}
ITEM_QUALITY_COLORS = { [0] = { r = 0.62, g = 0.62, b = 0.62 }, [1] = { r = 1, g = 1, b = 1 },
                        [2] = { r = 0.12, g = 1, b = 0 }, [3] = { r = 0, g = 0.44, b = 0.87 } }

player = { name = "Tester", realm = "Whitemane", faction = "Horde" }
function GetRealmName() return player.realm end
now = 100
function GetTime() return now end
function time() return 1700000000 + math.floor(now) end
fighting = false
function InCombatLockdown() return fighting end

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

-- Forever hides some values from addons ("secret values").
SECRET = setmetatable({}, { __index = function() error("read a secret value") end,
                            __lt = function() error("compared a secret value") end,
                            __le = function() error("compared a secret value") end,
                            __add = function() error("did sums with a secret value") end,
                            __div = function() error("did sums with a secret value") end })

-- What the .toc says of an addon, in both games.
TOC_VERSION = "9.8.7"
C_AddOns = { GetAddOnMetadata = function(name, field)
  if name == "Tuppence" and field == "Version" then return TOC_VERSION end
end }

---------------------------------------------------------------------------
-- Items
---------------------------------------------------------------------------
ITEMS = {}
SUFFIX = { [845] = "of the Bear", [589] = "of the Monkey" }
-- The game's own categories: a class and a sub-class for every item.
CLASSES = { [0] = { "Consumable", { [2] = "Elixir" } }, [4] = { "Armor", { [1] = "Cloth", [6] = "Shields" } },
            [7] = { "Trade Goods", { [5] = "Cloth", [7] = "Metal & Stone", [9] = "Herb" } },
            [9] = { "Recipe", { [6] = "Alchemy" } }, [15] = { "Miscellaneous", { [0] = "Junk" } } }
function item(id, name, quality, cached, class, sub)
  ITEMS[id] = { name = name, quality = quality or 1, cached = cached ~= false, class = class or 15, sub = sub or 0,
                commodity = class == 7 }      -- on Forever, trade goods are sold by the piece
end
item(2589, "Linen Cloth", 1, true, 7, 5); item(14047, "Runecloth", 1, true, 7, 5); item(4338, "Mageweave Cloth", 1, true, 7, 5)
item(12359, "Thorium Bar", 1, true, 7, 7); item(12360, "Arcanite Bar", 2, true, 7, 7); item(9778, "Bandit Buckler", 2, true, 4, 6)
item(13463, "Dreamfoil", 1, true, 7, 9); item(13447, "Elixir of the Sages", 1, true, 0, 2)
item(13478, "Recipe: Elixir of the Sages", 2, true, 9, 6); item(10002, "Shadoweave Pants", 2, true, 4, 1)
item(19019, "Thunderfury", 3)
-- Known at once for any item, cached or not.
instantAsks = 0
function GetItemInfoInstant(what)
  instantAsks = instantAsks + 1
  local id = tonumber(what) or tonumber(tostring(what):match("item:(%d+)"))
  local it = ITEMS[id]
  if not it then return nil end
  local c = CLASSES[it.class]
  return id, c[1], c[2][it.sub], "", 134400, it.class, it.sub
end
function itemName(id, suffix)
  local n = ITEMS[id].name
  if suffix and suffix ~= 0 then n = n .. " " .. (SUFFIX[suffix] or "of Something") end
  return n
end
function link(id, suffix)
  return "|cffffffff|Hitem:" .. id .. ":0:0:0:0:0:" .. (suffix or 0) .. ":0:60:0:0:0|h[" ..
         (ITEMS[id] and itemName(id, suffix) or "?") .. "]|h|r"
end
infoAsks = 0
function GetItemInfo(what)
  infoAsks = infoAsks + 1
  local id, suffix = tonumber(what), 0
  if not id then
    id = tonumber(tostring(what):match("item:(%d+)"))
    suffix = tonumber(tostring(what):match("item:%d+:[^:]*:[^:]*:[^:]*:[^:]*:[^:]*:(%-?%d+)")) or 0
  end
  local it = ITEMS[id]
  if not it then return nil end
  if not it.cached then
    if not it.asked then
      it.asked = true
      C_Timer.After(0.5, function() it.cached = true; fire("GET_ITEM_INFO_RECEIVED", id, true) end)
    end
    return nil
  end
  return itemName(id, suffix), link(id, suffix), it.quality
end

---------------------------------------------------------------------------
-- Where the player is, and the auctioneer in front of them
---------------------------------------------------------------------------
PLACES = {
  org = { npc = "Auctioneer Thathung", npcID = 8673, faction = "Horde", map = 1454, zone = "Orgrimmar", sub = "Valley of Strength" },
  sw = { npc = "Auctioneer Jaxon", npcID = 15659, faction = "Alliance", map = 1453, zone = "Stormwind City", sub = "Trade District" },
  bb = { npc = "Auctioneer O'reely", npcID = 9856, faction = nil, map = 1434, zone = "Stranglethorn Vale", sub = "Booty Bay" },
  odd = { npc = "Auctioneer Nobody", npcID = 1, faction = nil, map = 9999, zone = "Somewhere", sub = "" },
}
place = PLACES.org
ahOpen = false
function UnitName(u) if u == "player" then return player.name elseif u == "npc" and ahOpen then return place.npc end end
function UnitExists(u) return u == "player" or (u == "npc" and ahOpen) end
function UnitGUID(u) if u == "npc" and ahOpen then return "Creature-0-1-0-0-" .. place.npcID .. "-0000000001" end end
function UnitFactionGroup(u)
  if u == "player" then return player.faction, player.faction end
  if u == "npc" and ahOpen then return place.faction, place.faction end
end
C_Map = { GetBestMapForUnit = function(u) return place.map end }
function GetRealZoneText() return place.zone end
function GetSubZoneText() return place.sub end
function GetMinimapZoneText() return place.sub ~= "" and place.sub or place.zone end
Enum = { TooltipDataType = { Item = 0, Spell = 1, Unit = 2, Macro = 25 }, PlayerInteractionType = { Auctioneer = 21, MailInfo = 17 } }
C_PlayerInteractionManager = { IsInteractingWithNpcOfType = function(t)
  return (ahOpen and t == 21) or (mailOpen and t == 17) or false
end }

---------------------------------------------------------------------------
-- Mail: the inbox as both games give it. A letter is
--   { sender =, subject =, money =, daysLeft =, canReply =, item = { id =, suffix =, count = },
--     invoice = { type =, item =, bid =, buyout =, deposit =, cut =, count = } }
---------------------------------------------------------------------------
inbox, mailOpen = {}, false
FACTION_HORDE, FACTION_ALLIANCE = "Horde", "Alliance"
AUCTION_SOLD_MAIL_SUBJECT, AUCTION_WON_MAIL_SUBJECT = "Auction successful: %s", "Auction won: %s"
AUCTION_EXPIRED_MAIL_SUBJECT, AUCTION_REMOVED_MAIL_SUBJECT = "Auction expired: %s", "Auction cancelled: %s"
function GetInboxNumItems() return #inbox, #inbox end
function GetInboxHeaderInfo(i)
  local m = inbox[i]
  if not m then return end
  return 133468, nil, m.sender, m.subject, m.money or 0, 0, m.daysLeft or 29.5, m.item and 1 or 0, false, false, false,
         m.canReply or false, false
end
function GetInboxInvoiceInfo(i)
  local v = inbox[i] and inbox[i].invoice
  if not v then return end
  return v.type, v.item, v.player, v.bid, v.buyout, v.deposit or 0, v.cut or 0, 0, 0, 0, v.count
end
function GetInboxItem(i, n)
  local it = inbox[i] and inbox[i].item
  if not it or n ~= 1 then return end
  return itemName(it.id, it.suffix), it.id, 134400, it.count or 1, 1, true
end
function GetInboxItemLink(i, n)
  local it = inbox[i] and inbox[i].item
  if it and n == 1 then return link(it.id, it.suffix) end
end
-- Letters from the auction house.
function soldMail(name, count, bid, deposit, cut, sender)
  return { sender = sender or "Horde Auction House", subject = "Auction successful: " .. name,
           money = bid + (deposit or 0) - (cut or 0),
           invoice = { type = "seller", item = name, player = "Buyer", bid = bid, buyout = bid, deposit = deposit, cut = cut,
                       count = count } }
end
function wonMail(id, count, bid, suffix, sender)
  return { sender = sender or "Horde Auction House", subject = "Auction won: " .. itemName(id, suffix),
           item = { id = id, suffix = suffix, count = count },
           invoice = { type = "buyer", item = itemName(id, suffix), player = "Seller", bid = bid, buyout = bid, count = count } }
end
function backMail(id, count, cancelled, suffix)
  return { sender = "Horde Auction House", item = { id = id, suffix = suffix, count = count },
           subject = (cancelled and "Auction cancelled: " or "Auction expired: ") .. itemName(id, suffix) }
end
-- The mailbox is opened, or its letters change while it is open.
function mail(letters)
  inbox, mailOpen = letters, true
  fire("MAIL_INBOX_UPDATE")
end
function ledger() return realm().ledger or {} end

---------------------------------------------------------------------------
-- The auction house. A lot is { id, count, buyout, suffix }.
---------------------------------------------------------------------------
auctions = {}
function lot(id, count, buyout, suffix) return { id = id, count = count, buyout = buyout, suffix = suffix } end
lag = 0.5            -- seconds the house takes to answer
answering = true
-- Whether a lot answers a search: text is part of its name (or all of it,
-- when exact), and filter is a list of the game's categories, any of which
-- will do: { { classID =, subClassID = }, ... }.
function lotMatches(a, text, exact, filter)
  if text == "" and not filter then return true end
  local it = ITEMS[a.id]
  if not it then return false end
  if text ~= "" then
    local name, wanted = itemName(a.id, a.suffix):lower(), text:lower()
    if exact then
      if name ~= wanted then return false end
    elseif not name:find(wanted, 1, true) then
      return false
    end
  end
  if filter then
    local hit = false
    for _, f in ipairs(filter) do
      must(type(f) == "table" and type(f.classID) == "number", "a category filter needs a class number")
      must(f.subClassID == nil or type(f.subClassID) == "number", "a sub-category is a number")
      if it.class == f.classID and (f.subClassID == nil or it.sub == f.subClassID) then hit = true end
    end
    if not hit then return false end
  end
  return true
end

-- Classic Era: one search at a time, 50 lots to a page, or the whole house
-- in one go once every 15 minutes.
queries, listed, listTotal = {}, {}, 0
busyUntil, allAt = 0, 0
function CanSendAuctionQuery()
  local can = ahOpen and now >= busyUntil
  return can, can and now >= allAt
end
function QueryAuctionItems(text, minLevel, maxLevel, page, usable, rarity, getAll, exact, filter)
  must(type(text) == "string" and #text <= 63, "a search is text of 63 letters at most")
  must(exact == true or exact == false, "exact is true or false")
  must(filter == nil or type(filter) == "table", "a category filter is a list")
  local can, canAll = CanSendAuctionQuery()
  local sent = can and (not getAll or canAll)
  table.insert(queries, { text = text, page = page, getAll = getAll and true or false, rarity = rarity,
                          usable = usable, exact = exact, filter = filter, sent = sent })
  if not sent then return end       -- the game drops a search it isn't ready for
  busyUntil = math.huge
  if getAll then allAt = now + 900 end
  if not answering then return end
  local snapshot = {}
  for _, a in ipairs(auctions) do
    if getAll or lotMatches(a, text, exact, filter) then snapshot[#snapshot + 1] = a end
  end
  C_Timer.After(lag, function()
    if not ahOpen then return end
    listed = {}
    if getAll then
      listed = snapshot
    else
      for i = page * 50 + 1, math.min(#snapshot, page * 50 + 50) do listed[#listed + 1] = snapshot[i] end
    end
    listTotal = #snapshot
    busyUntil = now + 0.3
    fire("AUCTION_ITEM_LIST_UPDATE")
  end)
end
function GetNumAuctionItems(kind) must(kind == "list", "asked for the " .. tostring(kind) .. " list"); return #listed, listTotal end
function GetAuctionItemInfo(kind, i)
  must(kind == "list", "asked for the " .. tostring(kind) .. " list")
  local a = listed[i]
  if not a then return end
  local it = ITEMS[a.id]
  local known = it and it.cached or false
  return known and itemName(a.id, a.suffix) or nil, 134400, a.count or 1, known and it.quality or -1, true, 1, "REQ_LEVEL_ABBR",
         a.bid or 1, 0, a.buyout or 0, 0, nil, nil, a.mine and player.name or "Seller", nil, 0, a.id, known
end
function GetAuctionItemLink(kind, i)
  local a = listed[i]
  if a and ITEMS[a.id] and ITEMS[a.id].cached then return link(a.id, a.suffix) end
end

-- Buying. The game wants a key or a mouse button behind a purchase, so the
-- mock refuses one that doesn't come from a click (clicking is set by Click).
money, bought, clicking = 1000000, {}, false
-- Forever stops counting a click once the button clicked has been switched
-- off or hidden, itself or by a frame it is in: a purchase made after that is
-- blocked (ADDON_ACTION_BLOCKED, "UNKNOWN()"; seen in game, 12 Dec 2026).
clicked = nil
function spendClick(w)
  local at = clicked
  while clicking and at do
    if at == w then clicking = false end
    at = rawget(at, "parent")
  end
end
function GetMoney() return money end
function PlaceAuctionBid(kind, i, amount)
  must(kind == "list", "bid on the " .. tostring(kind) .. " list")
  must(clicking, "bought without a click")
  local a = listed[i]
  must(a, "bid on a lot that isn't in the list the game holds")
  must(amount == a.buyout and amount > 0, "a buyout pays the lot's buyout")
  must(not a.mine, "bid on the player's own auction")
  must(money >= amount, "bid more than the player has")
  money = money - amount
  table.insert(bought, a)
  table.remove(listed, i)
  listTotal = listTotal - 1
  for n, x in ipairs(auctions) do if x == a then table.remove(auctions, n) break end end
  fire("AUCTION_ITEM_LIST_UPDATE")
end

-- Forever: the browse list gives one line per item with its lowest price,
-- a batch at a time, and every message has to wait for the throttle.
browse = { sent = {}, all = nil, given = 0, more = 0, dropped = 0, readyAt = 0, fail = false, batch = 500 }
local function aggregate(q)
  local byKey, list = {}, {}
  for _, a in ipairs(auctions) do
    if (a.buyout or 0) > 0 and lotMatches(a, q.searchString, false, q.itemClassFilters) then
      local k = a.id .. ":" .. (a.suffix or 0) .. ":" .. (a.level or 0)
      local unit = a.secret and SECRET or math.floor(a.buyout / (a.count or 1))
      local r = byKey[k]
      if not r then
        r = { itemKey = { itemID = a.id, itemSuffix = a.suffix or 0, itemLevel = a.level or 0, battlePetSpeciesID = 0 },
              totalQuantity = 0, minPrice = unit, containsOwnerItem = false }
        byKey[k] = r
        list[#list + 1] = r
      end
      r.totalQuantity = r.totalQuantity + (a.count or 1)
      if not a.secret and unit < r.minPrice then r.minPrice = unit end
    end
  end
  return list
end
-- Forever: a search for one item gives its lots. Goods sold by the piece
-- come as a line per price; anything else as a line per auction.
found = nil          -- what the house last answered: { key =, goods =, rows =, given = }
searches, searchBatch, quoteAsks, cancels, placed, quote = {}, 500, 0, 0, {}, nil
refuse, noQuote = false, false
aidSeq = 0
function aidOf(a)
  if not a.aid then aidSeq = aidSeq + 1; a.aid = 1000 + aidSeq end
  return a.aid
end
local function sameItem(a, key)
  return a.id == key.itemID and (a.suffix or 0) == (key.itemSuffix or 0) and (a.level or 0) == (key.itemLevel or 0)
end
local function rowsOf(key)
  local goods = ITEMS[key.itemID] and ITEMS[key.itemID].commodity or false
  local rows = {}
  if goods then
    local byUnit = {}
    for _, a in ipairs(auctions) do
      if sameItem(a, key) and (a.buyout or 0) > 0 then
        local unit = math.floor(a.buyout / (a.count or 1))
        local r = byUnit[unit]
        if not r then
          r = { itemID = a.id, quantity = 0, unitPrice = a.secret and SECRET or unit, auctionID = aidOf(a), numOwnerItems = 0,
                containsOwnerItem = false, unit = unit }
          byUnit[unit] = r
          rows[#rows + 1] = r
        end
        r.quantity = r.quantity + (a.count or 1)
        if a.mine then r.numOwnerItems, r.containsOwnerItem = r.numOwnerItems + (a.count or 1), true end
      end
    end
    table.sort(rows, function(x, y) return x.unit < y.unit end)
  else
    for _, a in ipairs(auctions) do
      if sameItem(a, key) then
        local has = (a.buyout or 0) > 0
        rows[#rows + 1] = { itemKey = key, auctionID = aidOf(a), quantity = a.count or 1, containsOwnerItem = a.mine or false,
                            containsAccountItem = a.account or false,
                            buyoutAmount = has and (a.secret and SECRET or a.buyout) or nil, order = has and a.buyout or math.huge }
      end
    end
    table.sort(rows, function(x, y)
      if x.order ~= y.order then return x.order < y.order end
      return x.auctionID < y.auctionID
    end)
  end
  return goods, rows
end
-- The lots of some goods a purchase would take, cheapest first and never the player's own.
local function cheapest(id)
  local lots = {}
  for _, a in ipairs(auctions) do
    if a.id == id and (a.buyout or 0) > 0 and not a.mine then lots[#lots + 1] = a end
  end
  table.sort(lots, function(x, y) return x.buyout / x.count < y.buyout / y.count end)
  return lots
end

function forever()
  modern = true
  QueryAuctionItems, CanSendAuctionQuery, GetNumAuctionItems, GetAuctionItemInfo, GetAuctionItemLink = nil
  PlaceAuctionBid = nil
  C_Item = { GetItemInfo = GetItemInfo, GetItemInfoInstant = GetItemInfoInstant, GetItemCount = GetItemCount }
  GetItemInfo, GetItemInfoInstant, GetItemCount = nil
  player.realm = ""
  issecretvalue = function(v) return rawequal(v, SECRET) end
  Enum.AuctionHouseSortOrder = { Price = 0, Name = 1, Level = 2, Bid = 3, Buyout = 4, TimeRemaining = 5 }
  Enum.AuctionHouseFilter = { None = 0, UncollectedOnly = 1, UsableOnly = 2, CurrentExpansionOnly = 3, UpgradesOnly = 4,
                              ExactMatch = 5, PoorQuality = 6, CommonQuality = 7, UncommonQuality = 8, RareQuality = 9,
                              EpicQuality = 10, LegendaryQuality = 11, ArtifactQuality = 12, LegendaryCraftedItemOnly = 13 }
  local function ready() return ahOpen and now >= browse.readyAt end
  C_AuctionHouse = {
    IsThrottledMessageSystemReady = function() return ready() end,
    SendBrowseQuery = function(q)
      must(type(q) == "table" and type(q.searchString) == "string" and type(q.sorts) == "table", "a browse query needs a search string and sorts")
      must(q.itemClassFilters == nil or type(q.itemClassFilters) == "table", "a category filter is a list")
      table.insert(browse.sent, q)
      if not ready() then browse.dropped = browse.dropped + 1; return end
      browse.readyAt = now + 1
      if not answering then return end
      local all = aggregate(q)
      C_Timer.After(lag, function()
        if not ahOpen then return end
        if browse.fail then fire("AUCTION_HOUSE_BROWSE_FAILURE"); return end
        browse.all, browse.given = all, math.min(#all, browse.batch)
        fire("AUCTION_HOUSE_BROWSE_RESULTS_UPDATED")
      end)
    end,
    GetBrowseResults = function()
      local t = {}
      for i = 1, browse.given do t[i] = browse.all[i] end
      return t
    end,
    HasFullBrowseResults = function() return browse.all ~= nil and browse.given >= #browse.all end,
    RequestMoreBrowseResults = function()
      browse.more = browse.more + 1
      if not ready() then browse.dropped = browse.dropped + 1; return end
      browse.readyAt = now + 1
      local from = browse.given
      C_Timer.After(lag, function()
        if not ahOpen then return end
        local added = {}
        browse.given = math.min(#browse.all, from + browse.batch)
        for i = from + 1, browse.given do added[#added + 1] = browse.all[i] end
        fire("AUCTION_HOUSE_BROWSE_RESULTS_ADDED", added)
      end)
    end,
    GetItemKeyInfo = function(key)
      local it = ITEMS[key.itemID]
      if it and it.cached then
        return { itemID = key.itemID, itemName = itemName(key.itemID, key.itemSuffix), quality = it.quality,
                 isCommodity = it.commodity }
      end
    end,
    SendSearchQuery = function(key, sorts, separateOwnerItems)
      must(type(key) == "table" and type(key.itemID) == "number", "a search for an item needs its key")
      must(type(sorts) == "table" and type(separateOwnerItems) == "boolean", "a search needs sorts, and true or false")
      table.insert(searches, key)
      if not ready() then browse.dropped = browse.dropped + 1; return end
      browse.readyAt = now + 1
      if not answering then return end
      C_Timer.After(lag, function()
        if not ahOpen then return end
        local goods, rows = rowsOf(key)
        found = { key = key, goods = goods, rows = rows, given = math.min(#rows, searchBatch) }
        if goods then fire("COMMODITY_SEARCH_RESULTS_UPDATED", key.itemID) else fire("ITEM_SEARCH_RESULTS_UPDATED", key) end
      end)
    end,
    GetNumCommoditySearchResults = function(id)
      must(found and found.goods and found.key.itemID == id, "asked for goods the house didn't just list")
      return found.given
    end,
    GetCommoditySearchResultInfo = function(id, i)
      must(found and found.goods and found.key.itemID == id, "asked for goods the house didn't just list")
      if i <= found.given then return found.rows[i] end
    end,
    HasFullCommoditySearchResults = function(id) return found ~= nil and found.given >= #found.rows end,
    RequestMoreCommoditySearchResults = function(id)
      must(ready(), "asked for more before the house was ready")
      browse.readyAt = now + 1
      C_Timer.After(lag, function()
        found.given = math.min(#found.rows, found.given + searchBatch)
        fire("COMMODITY_SEARCH_RESULTS_ADDED", id)
      end)
    end,
    GetNumItemSearchResults = function(key)
      must(found and not found.goods and found.key == key, "asked for an item the house didn't just list")
      return found.given
    end,
    GetItemSearchResultInfo = function(key, i)
      must(found and not found.goods and found.key == key, "asked for an item the house didn't just list")
      if i <= found.given then return found.rows[i] end
    end,
    HasFullItemSearchResults = function(key) return found ~= nil and found.given >= #found.rows end,
    RequestMoreItemSearchResults = function(key)
      must(ready(), "asked for more before the house was ready")
      browse.readyAt = now + 1
      C_Timer.After(lag, function()
        found.given = math.min(#found.rows, found.given + searchBatch)
        fire("ITEM_SEARCH_RESULTS_ADDED", key)
      end)
    end,
    -- One auction, by its number.
    PlaceBid = function(aid, amount)
      must(clicking, "bought without a click")
      must(type(aid) == "number" and type(amount) == "number", "a bid is an auction's number and an amount")
      table.insert(placed, { aid = aid, amount = amount })
      C_Timer.After(lag, function()
        local at, a
        for n, x in ipairs(auctions) do if x.aid == aid then at, a = n, x end end
        if refuse or not a or a.mine or amount ~= a.buyout or money < amount then
          fire("AUCTION_HOUSE_SHOW_ERROR", 3)
          return
        end
        money = money - amount
        table.remove(auctions, at)
        table.insert(bought, a)
        fire("AUCTION_HOUSE_PURCHASE_COMPLETED", aid)
      end)
    end,
    -- Goods: the house quotes a price for so many, then the purchase is confirmed.
    StartCommoditiesPurchase = function(id, qty)
      must(clicking, "bought without a click")
      must(type(id) == "number" and type(qty) == "number" and qty >= 1 and qty == math.floor(qty), "goods are bought by a whole number")
      quoteAsks = quoteAsks + 1
      C_Timer.After(lag, function()
        local total, left = 0, qty
        for _, a in ipairs(cheapest(id)) do
          local take = math.min(left, a.count)
          total, left = total + take * (a.buyout / a.count), left - take
          if left == 0 then break end
        end
        if left > 0 or noQuote then
          quote = nil
          fire("COMMODITY_PRICE_UNAVAILABLE")
          return
        end
        quote = { id = id, qty = qty, total = total }
        fire("COMMODITY_PRICE_UPDATED", math.floor(total / qty), total)
      end)
    end,
    ConfirmCommoditiesPurchase = function(id, qty)
      must(quote and quote.id == id and quote.qty == qty, "confirmed a purchase the house never quoted")
      local q = quote
      quote = nil
      C_Timer.After(lag, function()
        if refuse or money < q.total then fire("COMMODITY_PURCHASE_FAILED") return end
        money = money - q.total
        local left = qty
        for _, a in ipairs(cheapest(id)) do
          local take = math.min(left, a.count)
          a.buyout, a.count, left = a.buyout - take * (a.buyout / a.count), a.count - take, left - take
          if a.count == 0 then
            for n, x in ipairs(auctions) do if x == a then table.remove(auctions, n) break end end
          end
          if left == 0 then break end
        end
        table.insert(bought, { id = id, count = qty, buyout = q.total })
        fire("COMMODITY_PURCHASE_SUCCEEDED")
      end)
    end,
    CancelCommoditiesPurchase = function() cancels = cancels + 1; quote = nil end,
  }
end

---------------------------------------------------------------------------
-- UI widgets: the methods tests look at are real, anything else is a no-op.
---------------------------------------------------------------------------
local noop = function() end
local widgetMT = { __index = function() return noop end }
function widget(kind, name, parent)
  local w = setmetatable({ kind = kind, name = name, parent = parent, scripts = {}, hooks = {}, shown = true,
                           enabled = true, text = "", points = {}, moving = false, checked = false,
                           value = 0, low = 0, high = 0, color = false, focused = false }, widgetMT)
  function w:SetFocus() self.focused = true end
  function w:ClearFocus() self.focused = false end
  function w:HasFocus() return self.focused end
  function w:HighlightText(a, b) self.lit = not (a == 0 and b == 0) end
  function w:HookScript(s, fn) self.hooks[s] = self.hooks[s] or {}; table.insert(self.hooks[s], fn) end
  function w:RunHooks(s, ...) for _, fn in ipairs(self.hooks[s] or {}) do fn(self, ...) end end
  -- The player types into an edit box.
  function w:Type(t)
    self.text = t
    if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self, true) end
    for _, fn in ipairs(self.hooks.OnTextChanged or {}) do fn(self, true) end
  end
  -- Type and press Enter.
  function w:Enter(t)
    self:Type(t)
    if self.scripts.OnEnterPressed then self.scripts.OnEnterPressed(self) end
    for _, fn in ipairs(self.hooks.OnEnterPressed or {}) do fn(self) end
  end
  function w:GetStringWidth() return #plain(self.text) * 6 end
  function w:SetMinMaxValues(low, high) self.low, self.high = low, high end
  function w:GetValue() return self.value end
  function w:SetValue(v)
    v = math.max(self.low, math.min(self.high, v))
    if v == self.value then return end
    self.value = v
    if self.scripts.OnValueChanged then self.scripts.OnValueChanged(self, v) end
  end
  function w:Wheel(delta) self.scripts.OnMouseWheel(self, delta) end
  function w:Hover() if self.scripts.OnEnter then self.scripts.OnEnter(self) end end
  function w:SetScript(s, fn) self.scripts[s] = fn end
  function w:GetScript(s) return self.scripts[s] end
  function w:SetText(t) self.text = t == nil and "" or tostring(t) end
  function w:GetText() return self.text end
  function w:GetNumber() return tonumber(self.text) or 0 end
  function w:Show() self.shown = true; if self.scripts.OnShow then self.scripts.OnShow(self) end end
  function w:Hide() spendClick(self); self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end
  function w:SetShown(v) if v then self:Show() else self:Hide() end end
  function w:IsShown() return self.shown end
  function w:SetEnabled(v) if not v then spendClick(self) end; self.enabled = not not v end
  function w:IsEnabled() return self.enabled end
  function w:GetParent() return self.parent end
  function w:GetName() return self.name end
  function w:CreateFontString(n) return widget("FontString", n, self) end
  function w:CreateTexture(n) return widget("Texture", n, self) end
  function w:SetTextColor(r, g, b) self.color = { r, g, b } end
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:RegisterEvent(e)
    if (modern and (e == "AUCTION_ITEM_LIST_UPDATE" or e == "CRAFT_SHOW"))
       or (not modern and (e:find("^AUCTION_HOUSE_BROWSE") or e:find("^COMMODITY_") or e:find("^ITEM_SEARCH_")
                           or e == "AUCTION_HOUSE_PURCHASE_COMPLETED" or e == "AUCTION_HOUSE_SHOW_ERROR")) then
      error("Attempt to register unknown event \"" .. e .. "\"")
    end
    events[e] = self
  end
  function w:ClearAllPoints() self.points = {} end
  function w:SetPoint(p, rel, rp, x, y) table.insert(self.points, { p, rel, rp, x, y }) end
  function w:StartMoving() self.moving = true end
  function w:StopMovingOrSizing() self.moving = false end
  -- Click("RightButton") is the other button; Click(nil, "shift") holds a key down.
  function w:Click(button, held)
    if not self.enabled then return end
    if self.kind == "CheckButton" then self.checked = not self.checked end
    if held then keys[held] = true end
    clicking, clicked = true, self
    if self.scripts.OnClick then self.scripts.OnClick(self, button or "LeftButton") end
    for _, fn in ipairs(self.hooks.OnClick or {}) do fn(self, button or "LeftButton") end
    clicking = false
    keys = { shift = false, ctrl = false }
  end
  return w
end
keys = { shift = false, ctrl = false }
-- Writing the saved files: the game does it as it reloads. Only a click may ask.
reloads = 0
C_UI = { Reload = function()
  must(clicking, "the UI was reloaded without a click")
  reloads = reloads + 1
end }
-- A shift-clicked item's link goes to ChatFrameUtil.InsertLink in both games.
-- ChatEdit_InsertLink is a second name for it, copied as the game loads, so a
-- hook on that name hears nothing of what the game's own windows do. An addon
-- may hook either (after the fact) but not replace it.
secureHooks = {}
function hooksecurefunc(where, name, fn)
  if type(where) == "table" then
    local old = where[name]
    must(type(old) == "function", "hooked " .. tostring(name) .. ", which the game doesn't have")
    where[name] = function(...)
      local r = old(...)
      fn(...)
      return r
    end
    return
  end
  name, fn = where, name
  must(type(_G[name]) == "function", "hooked " .. tostring(name) .. ", which the game doesn't have")
  secureHooks[name] = secureHooks[name] or {}
  table.insert(secureHooks[name], fn)
end
typing, chatText = false, ""           -- whether a chat box is open, and what is in it
ChatFrameUtil = { GetActiveWindow = function() return typing and {} or nil end }
function ChatFrameUtil.InsertLink(text)
  if typing then chatText = chatText .. text end
  return typing
end
local firstInsert = ChatFrameUtil.InsertLink
function ChatEdit_InsertLink(text)
  local r = firstInsert(text)
  for _, fn in ipairs(secureHooks.ChatEdit_InsertLink or {}) do fn(text) end
  return r
end
function shiftClick(text) return ChatFrameUtil.InsertLink(text) end      -- an item in a bag, say
function IsModifiedClick(what) return what == "CHATLINK" and keys.shift end
function IsShiftKeyDown() return keys.shift end
function IsControlKeyDown() return keys.ctrl end
UIParent = widget("Frame", "UIParent")
Minimap = widget("Frame", "Minimap")
function Minimap:GetCenter() return 100, 100 end
function Minimap:GetWidth() return 140 end
function Minimap:GetEffectiveScale() return 1 end
cursorX, cursorY = 0, 0
function GetCursorPosition() return cursorX, cursorY end
-- The game's tab templates, and the three calls that draw a tab as picked
-- or not. badTemplates names templates this game doesn't have.
TAB_TEMPLATES = { CharacterFrameTabButtonTemplate = true, AuctionTabTemplate = true, PanelTabButtonTemplate = true,
                  AuctionHouseFrameTabTemplate = true }
badTemplates = {}
function PanelTemplates_GetSelectedTab(frame) return frame.selectedTab end
function PanelTemplates_SelectTab(tab) must(tab.isTab == true, "that isn't a tab"); tab.selected, tab.enabled = true, false end
function PanelTemplates_DeselectTab(tab) must(tab.isTab == true, "that isn't a tab"); tab.selected, tab.enabled = false, true end
function PanelTemplates_TabResize(tab) must(tab.isTab == true, "that isn't a tab") end
function CreateFrame(kind, name, parent, template)
  if template and badTemplates[template] then error("Couldn't find inherited node: " .. template) end
  local w = widget(kind, name, parent)
  w.isTab = template ~= nil and TAB_TEMPLATES[template] == true
  -- Forever's tab templates put each new tab into its parent's list of tabs.
  if modern and w.isTab and parent and rawget(parent, "Tabs") then table.insert(rawget(parent, "Tabs"), w) end
  w.selected = false
  if template and template:find("BasicFrameTemplate") then
    w.TitleText = widget("FontString", nil, w)
    w.CloseButton = widget("Button", nil, w)
  end
  -- The game's search box has its own script for typing: it hides the grey
  -- hint and shows the clear button. An addon must hook it, not replace it.
  if template == "SearchBoxTemplate" then
    w.Instructions = widget("FontString", nil, w)
    w.scripts.OnTextChanged = function(self) self.templateSaw = self.text end
    w.scripts.OnEnterPressed = function(self) self.templateEntered = true end
  end
  if name then _G[name] = w end
  return w
end

-- Blizzard's auction window is loaded the first time an auctioneer is
-- spoken to, so it isn't there at login.
function setGlobal(name, v)
  local mt = getmetatable(_G)
  if mt and type(mt.__index) == "table" then mt.__index[name] = v else rawset(_G, name, v) end
end
function auctionWindow() return modern and AuctionHouseFrame or AuctionFrame end
function openAH(where, lots)
  place = PLACES[where] or place
  if lots then auctions = lots end
  local name = modern and "AuctionHouseFrame" or "AuctionFrame"
  if not _G[name] then
    -- The window and its three tabs, the first one picked. How many tabs it
    -- has and which is picked are the game's to write: an addon that writes
    -- them taints the window.
    local f = widget("Frame", name)
    local tabs = {}
    for i = 1, 3 do
      local t = widget("Button", name .. "Tab" .. i, f)
      t.isTab, t.selected, t.enabled = true, i == 1, i ~= 1
      t.scripts.OnClick = function()
        -- Forever's window does nothing when asked for the page it is on.
        if modern and rawget(f, "selectedTab") == i then return end
        rawset(f, "selectedTab", i)
        for n, other in ipairs(tabs) do
          if n == i then PanelTemplates_SelectTab(other) else PanelTemplates_DeselectTab(other) end
        end
      end
      tabs[i] = t
      -- Where the game leaves them. Forever's XML says LEFT to RIGHT, -15, but
      -- PanelTemplates_AnchorTabs moves them as the window loads.
      if i > 1 then t:SetPoint("TOPLEFT", tabs[i - 1], "TOPRIGHT", modern and 3 or -8, 0) end
      if not modern then setGlobal(name .. "Tab" .. i, t) end
    end
    rawset(f, "selectedTab", 1)
    if modern then rawset(f, "Tabs", tabs) else rawset(f, "numTabs", 3) end
    local mt = getmetatable(f)
    setmetatable(f, { __index = mt.__index, __newindex = function(t, k, v)
      must(k ~= "selectedTab" and k ~= "numTabs" and k ~= "Tabs" and k ~= "displayMode", "wrote the auction window's " .. tostring(k))
      rawset(t, k, v)
    end })
    setGlobal(name, f)
  end
  _G[name].shown = true
  ahOpen = true
  fire("AUCTION_HOUSE_SHOW")
end
function closeAH()
  ahOpen = false
  busyUntil = 0      -- a search that was under way is forgotten with the window
  if auctionWindow() then auctionWindow().shown = false end
  fire("AUCTION_HOUSE_CLOSED")
end

-- The game's settings window: addons add a page to it.
categories, opened = {}, nil
Settings = {
  RegisterCanvasLayoutCategory = function(frame, name)
    local c = { frame = frame, name = name, id = 77 }
    function c:GetID() return self.id end
    return c
  end,
  RegisterAddOnCategory = function(c) table.insert(categories, c) end,
  OpenToCategory = function(id)
    must(not fighting, "opened the settings in combat: the game blocks that and blames the addon")
    opened = id
  end,
}
function panel() return categories[1].frame end

-- Tooltips, with the hooks the client offers.
postCalls = {}
TooltipDataProcessor = { AddTooltipPostCall = function(kind, fn)
  if kind == nil then noKind = true end           -- the game would be asked to call for no kind at all
  postCalls[kind] = postCalls[kind] or {}; table.insert(postCalls[kind], fn) end }
local function makeTip(name)
  local t = widget("GameTooltip", name)
  t.lines, t.link, t.shown = {}, nil, false
  function t:AddLine(text) table.insert(self.lines, text) end
  function t:AddDoubleLine(left, right) table.insert(self.lines, left .. "  " .. right) end
  function t:ClearLines() self.lines = {}; self.link = nil; self:RunHooks("OnTooltipCleared") end
  function t:GetItem() if self.link then return (self.lines[1]), self.link end end
  function t:Show() self.shown = true end
  function t:SetOwner() self:ClearLines() end      -- a tooltip handed to a new owner starts empty
  function t:SetHyperlink(l) showItem(self, l) end
  return t
end
GameTooltip = makeTip("GameTooltip")
ItemRefTooltip = makeTip("ItemRefTooltip")
-- The client fills a tooltip with an item, tells the addons, then shows it.
function showItem(tip, l, opts)
  opts = opts or {}
  tip:ClearLines()
  local id = tonumber(l:match("item:(%d+)"))
  local suffix = tonumber(l:match("item:%d+:[^:]*:[^:]*:[^:]*:[^:]*:[^:]*:(%-?%d+)")) or 0
  tip:AddLine(ITEMS[id] and itemName(id, suffix) or "?")
  -- A recipe's tooltip holds the thing it makes as well, and the link it hands
  -- over is that thing's (opts.makes). The number in its data is the recipe's.
  if opts.makes then l = link(opts.makes) end
  tip.link = l
  if TooltipDataProcessor then
    for _, fn in ipairs(postCalls[Enum.TooltipDataType.Item] or {}) do
      fn(tip, { type = Enum.TooltipDataType.Item, id = id, hyperlink = not opts.noLink and l or nil })
    end
  end
  -- Classic Era's tooltips run their own script as well.
  if not TooltipDataProcessor or bothHooks then tip:RunHooks("OnTooltipSetItem") end
  tip:Show()
end
-- The game's own way of writing money, as Blizzard's FormattingUtil.lua has
-- it in both games: a number, then the coin's picture.
COIN = { g = "|TInterface\\MoneyFrame\\UI-GoldIcon:0:0:2:0|t", s = "|TInterface\\MoneyFrame\\UI-SilverIcon:0:0:2:0|t",
         c = "|TInterface\\MoneyFrame\\UI-CopperIcon:0:0:2:0|t" }
colourblind = false
moneyAsked = {}
function GetMoneyString(money, separateThousands)
  must(type(money) == "number" and money == math.floor(money) and money >= 0,
       "GetMoneyString wants a whole number of copper, got " .. tostring(money))
  table.insert(moneyAsked, money)
  local gold, silver, copper = math.floor(money / 10000), math.floor(money / 100) % 100, money % 100
  local g = tostring(gold)
  if separateThousands then g = g:reverse():gsub("(%d%d%d)", "%1,"):reverse():gsub("^,", "") end
  local sign = colourblind and { g = "g", s = "s", c = "c" } or COIN
  local parts = {}
  if gold > 0 then parts[#parts + 1] = g .. sign.g end
  if silver > 0 then parts[#parts + 1] = silver .. sign.s end
  if copper > 0 or #parts == 0 then parts[#parts + 1] = copper .. sign.c end
  return table.concat(parts, " ")
end
-- Text without colour codes, and with each coin's picture written as its letter.
function plain(s)
  s = tostring(s):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")
  for letter, picture in pairs(COIN) do
    local from = 1
    while true do
      local a, b = s:find(picture, from, true)
      if not a then break end
      s = s:sub(1, a - 1) .. letter .. s:sub(b + 1)
      from = a + 1
    end
  end
  return s
end
-- Sorting is the dearest thing the window does with a long list, so the
-- mock counts it: every sort, and the sorts of the window's items.
sorts, itemSorts = 0, 0
do
  local real = table.sort
  table.sort = function(list, less)
    sorts = sorts + 1
    if type(list[1]) == "table" and list[1].tie then itemSorts = itemSorts + 1 end
    return real(list, less)
  end
end
-- Saved prices for a long list: n items at the Horde house, every third at
-- the Alliance one too.
function many(n)
  local H, A = { ago = 3600 }, { ago = 7200 }
  for i = 1, n do
    local id = 50000 + i
    item(id, string.format("Thing %03d", i), 1, true, 7, 5)
    H[id] = 100 * i
    if i % 3 == 0 then A[id] = 100 * i + 50 end
  end
  return seed({ H = H, A = A })
end
-- What comes before the houses' lines on an item's tooltip.
HEAD = " \nTuppence  lowest buyout each\n"
-- A tooltip's lines after the first, without colour codes.
function tipOf(t) local l = {} for i = 2, #t.lines do l[#l+1] = plain(t.lines[i]) end return table.concat(l, "\n") end
-- What the tooltip says when the mouse is over a frame, its lines joined with " | ".
function tip(frame)
  frame:Hover()
  local l = {}
  for _, line in ipairs(GameTooltip.lines) do l[#l + 1] = plain(line) end
  return table.concat(l, " | ")
end
function hoverItem(id, suffix, opts) showItem(GameTooltip, link(id, suffix), opts); return tipOf(GameTooltip) end
-- A macro on a bar that shows an item (kind 0) or a spell (kind 1). Its
-- tooltip is a kind of its own: the call for items doesn't run, and what it
-- shows is in the first line of its data. opts.link is what GetItem gives
-- (nothing unless set), opts.data stands in for the data, and opts.script
-- runs Classic Era's item script as well.
function hoverMacro(id, kind, opts)
  opts = opts or {}
  local tip = GameTooltip
  tip:ClearLines()
  tip:AddLine(ITEMS[id] and itemName(id) or "?")
  tip.link = opts.link
  local data = opts.data
  if data == nil then
    data = { type = Enum.TooltipDataType.Macro, lines = { { tooltipType = kind or 0, tooltipID = id } } }
  end
  for _, fn in ipairs(postCalls[25] or {}) do fn(tip, data) end
  if opts.script then tip:RunHooks("OnTooltipSetItem") end
  tip:Show()
  return tipOf(tip)
end

---------------------------------------------------------------------------
-- Helpers for the scenarios
---------------------------------------------------------------------------
function fire(e, ...) local f = events[e]; if f then f.scripts.OnEvent(f, e, ...) end end
function login(saved)
  TuppenceDB = saved
  events, timers, categories, postCalls, opened = {}, {}, {}, {}, nil
  GameTooltip.hooks, ItemRefTooltip.hooks = {}, {}
  assert(loadstring(ADDON_SRC, "Tuppence.lua"))("Tuppence")
  fire("ADDON_LOADED", "Tuppence")
  fire("PLAYER_LOGIN")
end
function cmd(s) out = {}; SlashCmdList.TUPPENCE(s); return plain(table.concat(out, "\n")) end
function printed() return plain(table.concat(out, "\n")) end
function ok(c, m) if not c then error("FAIL: " .. tostring(m), 2) end end
function realm(key) return TuppenceDB.realms[key or (modern and "forever|" or "era|Whitemane")] end
function price(market, key, realmKey)
  local r = realm(realmKey)
  return r and r[market] and r[market].p[key]
end
function count(t) local n = 0 for _ in pairs(t) do n = n + 1 end return n end
-- Our tab follows the game's last one exactly as that follows the one before it.
function spacedAlike(ours, last)
  local a, b = ours.points[1], last.points[1]
  ok(#ours.points == 1 and a[2] == last, "after the game's last tab")
  ok(a[1] == b[1] and a[3] == b[3] and a[4] == b[4] and a[5] == b[5],
     "spaced as the game's own are: " .. table.concat({ a[1], a[3], a[4], a[5] }, " "))
end
function scanningNow() return TuppenceScanButton:GetText():find("^Stop") ~= nil end
-- Press Scan and let it run.
function scan(seconds) local o = cmd("scan"); advance(seconds or 30); return o end
-- Saved data as a finished scan leaves it. markets = { H = { [item] = price, ago = seconds }, ... }
function seed(markets, key)
  local r = { names = {} }
  for m, t in pairs(markets) do
    local p, n = {}, 0
    for k, v in pairs(t) do
      if k ~= "ago" and k ~= "qty" then
        p[k] = v
        n = n + 1
        local id, suffix = tonumber(k), 0
        if not id then id, suffix = tonumber(k:match("^(%d+)")), tonumber(k:match(":(%d+)$")) end
        if ITEMS[id] then r.names[k] = ITEMS[id].quality .. itemName(id, suffix) end
      end
    end
    r[m] = { at = time() - (t.ago or 3600), n = n, p = p, q = t.qty }
  end
  return { v = 1, realms = { [key or "era|Whitemane"] = r } }
end
-- The filters in use, as the window's chips read: "Qty < 500 | not Herb".
function chips()
  local t = {}
  for _, c in ipairs(TuppenceWindow.chips) do if c:IsShown() then t[#t + 1] = plain(c.label:GetText()) end end
  return table.concat(t, " | ")
end
function chip(text)
  for _, c in ipairs(TuppenceWindow.chips) do
    if c:IsShown() and plain(c.label:GetText()) == text then return c end
  end
  error("no chip \"" .. text .. "\" among: " .. chips(), 2)
end
-- The list at the window's left, a line each. A picked entry ends in " <".
function side()
  local t = {}
  for _, r in ipairs(TuppenceWindow.side.rows) do
    if r:IsShown() then t[#t + 1] = plain(r.label:GetText()) .. (r.state == "on" and " <" or "") end
  end
  return table.concat(t, "\n")
end
function sideRow(text)
  for _, r in ipairs(TuppenceWindow.side.rows) do
    if r:IsShown() and strtrim(plain(r.label:GetText())):gsub(" %(not%)$", "") == text then return r end
  end
  error("no \"" .. text .. "\" in the side list:\n" .. side(), 2)
end
-- The menu that is open, a line each, and a click on one of its lines.
function menu()
  local t = {}
  if not TuppenceMenu or not TuppenceMenu:IsShown() then return "" end
  for _, r in ipairs(TuppenceMenu.rows) do if r:IsShown() then t[#t + 1] = plain(r.label:GetText()) end end
  return table.concat(t, "\n")
end
function pick(text)
  for _, r in ipairs(TuppenceMenu and TuppenceMenu:IsShown() and TuppenceMenu.rows or {}) do
    if r:IsShown() and plain(r.label:GetText()) == text then r:Click() return end
  end
  error("no \"" .. text .. "\" in the menu:\n" .. menu(), 2)
end
-- The names of the rows the window shows, in order.
function names()
  local t = {}
  for _, row in ipairs(TuppenceWindow.table.rows) do
    if row:IsShown() then t[#t + 1] = plain(row.name:GetText()) end
  end
  return table.concat(t, ", ")
end
function rowOf(name)
  for _, row in ipairs(TuppenceWindow.table.rows) do
    if row:IsShown() and plain(row.name:GetText()) == name then return row end
  end
  error("no row for " .. name .. " among: " .. names(), 2)
end
function everything() TuppenceWindow.clear:Click() end
-- The shopping page: the rows it shows, a line each with its cells joined by
-- " | " (empty ones left out), a row by how it starts, the list at its left,
-- and its two lines of words.
function shopRows()
  local l = {}
  for _, row in ipairs(TuppenceShopping.rows) do
    if row.shown then
      local c = {}
      for i = 1, 5 do
        local text = plain(row.cells[i]:GetText())
        if text ~= "" then c[#c + 1] = text end
      end
      l[#l + 1] = table.concat(c, " | ")
    end
  end
  return table.concat(l, "\n")
end
function shopRow(text)
  for _, row in ipairs(TuppenceShopping.rows) do
    if row.shown and plain(row.cells[1]:GetText()):sub(1, #text) == text then return row end
  end
  error("no row of the shopping page starts with " .. text .. ":\n" .. shopRows(), 2)
end
function shopSide()
  local l = {}
  for _, row in ipairs(TuppenceShopping.side.rows) do
    if row.shown then l[#l + 1] = plain(row.label:GetText()) .. (row.on == true and " <" or "") end
  end
  return table.concat(l, "\n")
end
function shopSideRow(text)
  for _, row in ipairs(TuppenceShopping.side.rows) do
    if row.shown and plain(row.label:GetText()) == text then return row end
  end
  error("no \"" .. text .. "\" at the left of the shopping page:\n" .. shopSide(), 2)
end
function shopStatus() return plain(TuppenceShopping.status:GetText()) end
function shopNote() return plain(TuppenceShopping.note:GetText()) end
function buyText() return plain(TuppenceShopping.buy:GetText()) end
function asking() return TuppenceBuy ~= nil and TuppenceBuy:IsShown() and plain(TuppenceBuy.text:GetText()) or nil end
-- Open the page, search for words, and let the house answer.
function shopFor(words)
  if not (TuppenceShopping and TuppenceShopping:IsShown()) then TuppenceShoppingTab:Click() end
  TuppenceShopping.search:Enter(words)
  advance(30)
end
-- Click a result and let its lots be read.
function lotsOf(name)
  shopRow(name):Click()
  advance(30)
end
-- The profession windows. Classic Era's are loaded the first time one is
-- opened and hold the recipe picked in them; enchanting has a window and
-- calls of its own. Forever's is one window that knows its recipe.
bags, bank = {}, {}                    -- how many of an item the player has in each
function GetItemCount(id, withBank)
  must(type(id) == "number", "counted something that isn't an item")
  return (bags[id] or 0) + (withBank and bank[id] or 0)
end
local craft = { name = "", recipes = {}, at = 0, loaded = true }
local function reagentsOf(i) return craft.recipes[i].mats or {} end
local function oldCalls(prefix, line, info)
  setGlobal("Get" .. prefix .. "SelectionIndex", function() return craft.at end)
  setGlobal(line, function() return craft.name, 300, 300 end)
  setGlobal("Get" .. prefix .. "Info", info)
  setGlobal("Get" .. prefix .. "NumReagents", function(i) return #reagentsOf(i) end)
  setGlobal("Get" .. prefix .. "ReagentInfo", function(i, n)
    local m = reagentsOf(i)[n]
    return craft.loaded and ITEMS[m[1]].name or nil, 134400, m[2], 0
  end)
  setGlobal("Get" .. prefix .. "ReagentItemLink", function(i, n) return craft.loaded and link(reagentsOf(i)[n][1]) or nil end)
end
-- recipes: { name = "Linen Bag", mats = { { item, how many }, ... } }, or
-- { name =, header = true }. On Forever a material can have optional = true.
function openProfession(name, recipes, window)
  craft.name, craft.recipes, craft.at, craft.loaded = name, recipes, 0, true
  if modern then
    Enum.CraftingReagentType = { Modifying = 0, Basic = 1, Finishing = 2, Automatic = 3 }
    if not ProfessionsFrame then
      local frame = CreateFrame("Frame", "ProfessionsFrame", UIParent)
      frame.CraftingPage = CreateFrame("Frame", nil, frame)
      frame.CraftingPage.SchematicForm = CreateFrame("Frame", nil, frame.CraftingPage)
      frame.CraftingPage.SchematicForm.GetRecipeInfo = function()
        return craft.at > 0 and { recipeID = 1000 + craft.at, name = craft.recipes[craft.at].name } or nil
      end
    end
    C_TradeSkillUI = {
      GetBaseProfessionInfo = function() return { professionName = craft.name, professionID = 197 } end,
      GetRecipeSchematic = function(id, isRecraft)
        must(type(id) == "number" and type(isRecraft) == "boolean", "GetRecipeSchematic takes a recipe's number and whether it is a recraft")
        local slots = {}
        for i, m in ipairs(reagentsOf(id - 1000)) do
          slots[i] = { reagents = { { itemID = m[1] } }, quantityRequired = m[2], required = not m.optional,
                       reagentType = m.optional and 0 or 1, slotIndex = i, dataSlotIndex = i }
        end
        return { recipeID = id, name = craft.recipes[id - 1000].name, reagentSlotSchematics = slots }
      end,
    }
    fire("TRADE_SKILL_SHOW")
  elseif window == "craft" then
    oldCalls("Craft", "GetCraftDisplaySkillLine", function(i)
      local r = craft.recipes[i]
      return r.name, "", r.header and "header" or "optimal", 0
    end)
    if not CraftFrame then CreateFrame("Frame", "CraftFrame", UIParent) end
    fire("CRAFT_SHOW")
  else
    oldCalls("TradeSkill", "GetTradeSkillLine", function(i)
      local r = craft.recipes[i]
      return r.name, r.header and "header" or "optimal", 0
    end)
    if not TradeSkillFrame then CreateFrame("Frame", "TradeSkillFrame", UIParent) end
    fire("TRADE_SKILL_SHOW")
  end
end
function unloaded(yes) craft.loaded = not yes end
-- Picks a recipe in the window, and presses Tuppence's button on it.
function pickRecipe(name)
  craft.at = 0
  for i, r in ipairs(craft.recipes) do if r.name == name then craft.at = i end end
end
function recipeButton(window) return _G[window or (modern and "TuppenceRecipeForever" or "TuppenceRecipeTrade")] end
function addRecipe(name, list, window)
  pickRecipe(name)
  recipeButton(window):Click()
  out = {}
  if list then pick(list) end
  return printed()
end
item(2320, "Coarse Thread", 1, true, 7, 5); item(2604, "Red Dye", 1, true, 7, 5); item(10940, "Strange Dust", 1, true, 7, 5)
TAILOR = { { name = "Cloth", header = true },
           { name = "Red Linen Robe", mats = { { 2589, 8 }, { 2320, 1 }, { 2604, 1 } } },
           { name = "Linen Bag", mats = { { 2589, 6 }, { 2320, 1 } } } }
-- A recipe list as it is saved.
function robes(n, bagsToo)
  local list = { name = "Tailoring", lines = {}, recipes = {
    { name = "Red Linen Robe", n = n or 2, mats = { { i = 2589, n = 8 }, { i = 2320, n = 1 }, { i = 2604, n = 1 } } } } }
  if bagsToo then list.recipes[2] = { name = "Linen Bag", n = bagsToo, mats = { { i = 2589, n = 6 }, { i = 2320, n = 1 } } } end
  return list
end
-- The "To buy" column, top to bottom.
function toBuy()
  local l = {}
  for _, row in ipairs(TuppenceShopping.rows) do
    if row.shown then l[#l + 1] = plain(row.cells[1]:GetText()) .. " " .. plain(row.need:GetText()) end
  end
  return table.concat(l, ", ")
end

-- The rows the window shows, a line each: name | Horde | Alliance | Shared | spread | percent.
function rows()
  local t = {}
  for _, row in ipairs(TuppenceWindow.table.rows) do
    if row:IsShown() then
      local c = {}
      for _, k in ipairs({ "name", "H", "A", "S", "spread", "pct" }) do c[#c + 1] = plain(row[k]:GetText()) end
      t[#t + 1] = table.concat(c, " | ")
    end
  end
  return table.concat(t, "\n")
end
function colorOf(cell) local c = cell.color; return c and (c[1] .. "," .. c[2] .. "," .. c[3]) or "none" end
-- Six items at the Horde house, three of them at the Alliance one and one at the goblin one, all counted.
MARKET = { H = { [14047] = 420, [12359] = 6100, [2589] = 20, [13463] = 3000, ["9778:845"] = 5000, [13478] = 173999,
                 qty = { [14047] = 800, [12359] = 120, [2589] = 5000, [13463] = 300, ["9778:845"] = 1, [13478] = 2 },
                 ago = 2 * 3600 },
           A = { [14047] = 375, [12359] = 6450, [13463] = 4500, qty = { [14047] = 200, [12359] = 90, [13463] = 40 },
                 ago = 30 * 3600 },
           S = { [14047] = 900, qty = { [14047] = 10 }, ago = 6 * 86400 } }
-- Dreamfoil, Runecloth and Thorium Bar have a spread; the rest have none and go by item number.
ALL = "Dreamfoil, Runecloth, Thorium Bar, Linen Cloth, Bandit Buckler of the Bear, Recipe: Elixir of the Sages"
THREE = { H = { [14047] = 420, [12359] = 6100, [2589] = 20, ago = 2 * 3600 },
          A = { [14047] = 375, [12359] = 6450, ago = 30 * 3600 },
          S = { [14047] = 900, ago = 6 * 86400 } }
'''

SCENARIOS = {
# ---- loading ----
"first login makes the saved settings": r'''
  login(nil)
  local d = TuppenceDB
  ok(d.v == 2 and d.debug == false and d.tip == true and d.oldDays == 3, "defaults")
  ok(type(d.realms) == "table" and type(d.places) == "table" and type(d.window) == "table", "tables")
  ok(#d.window.filters == 1 and d.window.filters[1].f == "houses", "the two-houses filter is on to start with")
  ok(next(d.fav) == nil and next(d.watch) == nil and #d.groups == 0 and #d.sets == 0, "empty lists")
''',
"saved data of an odd shape is repaired, and prices are kept": r'''
  local saved = seed(THREE)
  saved.oldDays, saved.tip, saved.window, saved.places = "soon", nil, 7, "x"
  saved.realms["era|Whitemane"].A = "gone"
  saved.realms["era|Whitemane"].S.p = nil
  saved.realms.junk = 5
  login(saved)
  ok(TuppenceDB.oldDays == 3 and TuppenceDB.tip == true and type(TuppenceDB.window.sort) == "table", "settings mended")
  ok(price("H", 14047) == 420, "Horde prices kept")
  ok(realm().A == nil and realm().S == nil and TuppenceDB.realms.junk == nil, "broken parts dropped")
  ok(hoverItem(14047) == HEAD .. "Horde  4s 20c  (2 hours ago)", tipOf(GameTooltip))
''',
"the addon loads in a game that doesn't know some of its events": r'''
  login(nil)
  ok(events.AUCTION_HOUSE_SHOW and events.AUCTION_ITEM_LIST_UPDATE and not events.AUCTION_HOUSE_BROWSE_RESULTS_UPDATED, "Classic Era's events")
  forever()
  login(nil)
  ok(events.AUCTION_HOUSE_SHOW and events.AUCTION_HOUSE_BROWSE_RESULTS_UPDATED and not events.AUCTION_ITEM_LIST_UPDATE, "Forever's events")
''',
"/tuppence says so if loading failed": r'''
  login(nil)
  events = {}
  assert(loadstring(ADDON_SRC, "Tuppence.lua"))("Tuppence")
  ok(cmd("scan"):find("didn't finish loading"), cmd("scan"))
''',

# ---- which auction house ----
"a scan in a Horde city is filed under Horde": r'''
  login(nil)
  openAH("org", { lot(2589, 20, 400), lot(14047, 1, 420) })
  local o = scan()
  ok(o:find("Horde"), "says which house it scans: " .. o)
  ok(price("H", 2589) == 20 and price("H", 14047) == 420, "prices")
  ok(realm().A == nil and realm().S == nil, "only Horde was filled")
  ok(time() - realm().H.at < 40 and realm().H.n == 2, "when, and how many lots")
  ok(printed():find("Horde scan done: 2 items"), printed())
''',
"a scan in an Alliance city is filed under Alliance": r'''
  player.faction = "Alliance"
  login(nil)
  openAH("sw", { lot(2589, 1, 30) })
  scan()
  ok(price("A", 2589) == 30 and realm().H == nil and realm().S == nil, "Alliance")
''',
"a goblin auctioneer's house is filed under Shared": r'''
  login(nil)
  openAH("bb", { lot(2589, 1, 55) })
  local o = scan()
  ok(o:find("Shared"), o)
  ok(price("S", 2589) == 55 and realm().H == nil, "Shared")
''',
"the auctioneer's faction is enough in a place nothing else knows": r'''
  PLACES.camp = { npc = "Auctioneer Somebody", npcID = 2, faction = "Alliance", map = 7777, zone = "Nowhere", sub = "" }
  login(nil)
  openAH("camp", { lot(2589, 1, 30) })
  scan()
  ok(price("A", 2589) == 30, "Alliance by the auctioneer")
''',
"when the auctioneer's faction isn't reported, the city's map decides": r'''
  PLACES.org.faction, PLACES.org.zone, PLACES.org.sub = nil, "Die Stadt", "Das Tal"
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  scan()
  ok(price("H", 2589) == 30, "Horde by the map")
''',
"a place the map doesn't know is told by its name": r'''
  PLACES.org.faction, PLACES.org.map = nil, 4242
  PLACES.bb.map = 4243
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  scan()
  closeAH()
  openAH("bb", { lot(2589, 1, 55) })
  scan()
  ok(price("H", 2589) == 30, "Orgrimmar by name")
  ok(price("S", 2589) == 55, "Booty Bay by name")
''',
"a hidden (secret) faction counts as not reported": r'''
  issecretvalue = function(v) return rawequal(v, SECRET) end
  PLACES.org.faction = SECRET
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  scan()
  ok(price("H", 2589) == 30, "fell back to the map")
''',
"a house Tuppence can't place isn't scanned until you say which it is": r'''
  login(nil)
  openAH("odd", { lot(2589, 1, 30) })
  local o = scan()
  ok(o:find("can't tell") and o:find("/tuppence market"), o)
  ok(#queries == 0 and realm() == nil or (realm().H == nil and realm().S == nil), "nothing scanned")
  ok(TuppenceScanButton:GetText() == "Scan (?)", TuppenceScanButton:GetText())
  o = cmd("market banana")
  ok(o:find("horde") and o:find("alliance") and o:find("shared"), o)
  o = cmd("market shared")
  ok(o:find("Shared"), o)
  ok(TuppenceScanButton:GetText() == "Scan (Shared)", TuppenceScanButton:GetText())
  scan()
  ok(price("S", 2589) == 30, "scanned as Shared")
  closeAH()
  -- next session, same place: remembered
  login(TuppenceDB)
  openAH("odd", { lot(2589, 1, 31) })
  scan()
  ok(price("S", 2589) == 31, "remembered")
  o = cmd("market auto")
  ok(o:find("automatic"), o)
  ok(scan():find("can't tell"), "forgotten again")
''',
"what you say about a place beats what Tuppence works out": r'''
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  cmd("market shared")
  scan()
  ok(price("S", 2589) == 30 and realm().H == nil, "filed as told")
''',
"/tuppence market needs an auction house open": r'''
  login(nil)
  ok(cmd("market horde"):find("open an auction house"), cmd("market horde"))
''',
"once an auctioneer's faction has been seen, one without a faction is Shared": r'''
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  closeAH()
  openAH("odd", { lot(2589, 1, 55) })
  ok(TuppenceScanButton:GetText() == "Scan (Shared)", TuppenceScanButton:GetText())
  scan()
  ok(price("S", 2589) == 55, "Shared")
''',
"debug says what Tuppence saw at the auction house": r'''
  login({ debug = true })
  out = {}
  openAH("bb", {})
  local o = printed()
  ok(o:find("Auctioneer O'reely", 1, true) and o:find("9856") and o:find("1434") and o:find("Booty Bay") and o:find("Shared"), o)
  ok(o:find("no faction"), o)
  closeAH()
  out = {}
  openAH("org", {})
  o = printed()
  ok(o:find("Horde") and o:find("1454") and o:find("Orgrimmar"), o)
''',

# ---- scanning, Classic Era ----
"the whole house is read in one go when the game allows it": r'''
  login(nil)
  openAH("org", { lot(2589, 20, 400), lot(14047, 1, 420) })
  scan()
  ok(#queries == 1 and queries[1].getAll == true and queries[1].sent, "one whole-house search")
  ok(queries[1].text == "" and queries[1].page == 0 and queries[1].rarity == -1 and queries[1].filter == nil, "everything, no filters")
''',
"the price kept is the lowest buyout for one": r'''
  login(nil)
  openAH("org", { lot(2589, 20, 400), lot(2589, 10, 150), lot(2589, 1, 40), lot(2589, 3, 100) })
  scan()
  ok(price("H", 2589) == 15, "15c each from the stack of 10: " .. tostring(price("H", 2589)))
  ok(realm().H.n == 4 and count(realm().H.p) == 1, "four lots, one item")
  closeAH()
  openAH("org", { lot(14047, 20, 10) })
  scan()
  ok(price("H", 14047) == 1, "twenty for ten copper is one copper each, not none")
''',
"lots with no buyout are left out": r'''
  login(nil)
  openAH("org", { lot(2589, 1, 0), lot(14047, 1, 420), lot(14047, 1, 0) })
  scan()
  ok(price("H", 2589) == nil and price("H", 14047) == 420, "no buyout, no price")
''',
"an item with a suffix has its own price": r'''
  login(nil)
  openAH("org", { lot(9778, 1, 5000, 845), lot(9778, 1, 9000, 589), lot(9778, 1, 7000, 845) })
  scan()
  ok(price("H", "9778:845") == 5000 and price("H", "9778:589") == 9000 and price("H", 9778) == nil, "per suffix")
  ok(realm().names["9778:845"] == "2Bandit Buckler of the Bear", tostring(realm().names["9778:845"]))
''',
"names and qualities are kept with the prices": r'''
  login(nil)
  openAH("org", { lot(2589, 1, 30), lot(12360, 1, 600000) })
  scan()
  ok(realm().names[2589] == "1Linen Cloth" and realm().names[12360] == "2Arcanite Bar", "names")
''',
"it goes page by page when the whole house isn't allowed": r'''
  login(nil)
  local lots = {}
  for i = 1, 120 do lots[i] = lot(5000 + i, 1, 100 + i) end
  openAH("org", lots)
  allAt = now + 600
  local o = scan(60)
  ok(#queries == 3, "three pages: " .. #queries)
  for i, q in ipairs(queries) do
    ok(q.getAll == false and q.page == i - 1 and q.sent, "page " .. i .. " asked in turn, when the game was ready")
  end
  ok(count(realm().H.p) == 120 and price("H", 5001) == 101 and price("H", 5120) == 220, "every lot read")
  ok(realm().H.n == 120, "lots counted")
''',
"a late answer about the page before doesn't make it skip a page": r'''
  login(nil)
  local lots = {}
  for i = 1, 120 do lots[i] = lot(5000 + i, 1, 100 + i) end
  openAH("org", lots)
  allAt = now + 600
  cmd("scan")
  advance(1.05)                       -- page 1 is in, page 2 has been asked for
  ok(#queries == 2, "second page asked: " .. #queries)
  fire("AUCTION_ITEM_LIST_UPDATE")    -- page 1's item names arrive late
  advance(60)
  ok(#queries == 3 and count(realm().H.p) == 120, "all 120: " .. count(realm().H.p) .. " in " .. #queries .. " searches")
''',
"the Scan button shows how far it is, and stops the scan": r'''
  login(nil)
  local lots = {}
  for i = 1, 120 do lots[i] = lot(5000 + i, 1, 100 + i) end
  openAH("org", lots)
  allAt = now + 600
  local b = TuppenceScanButton
  ok(b and b:GetParent() == AuctionFrame and b:GetText() == "Scan (Horde)", "on the auction window")
  out = {}
  b:Click()
  ok(printed():find("Horde"), printed())
  advance(1.05)
  ok(b:GetText() == "Stop (33%)", b:GetText())
  out = {}
  b:Click()
  ok(printed():find("stopped") and printed():find("Nothing was saved"), printed())
  ok(b:GetText() == "Scan (Horde)", b:GetText())
  advance(60)
  ok(realm() == nil or realm().H == nil, "nothing saved")
  ok(#queries == 2, "no more searches after stopping")
''',
"closing the auction window stops the scan and keeps the old prices": r'''
  login(seed({ H = { [2589] = 77 } }))
  local lots = {}
  for i = 1, 120 do lots[i] = lot(5000 + i, 1, 100 + i) end
  openAH("org", lots)
  allAt = now + 600
  cmd("scan")
  advance(1.05)
  out = {}
  closeAH()
  ok(printed():find("closed") and printed():find("Nothing was saved"), printed())
  advance(60)
  ok(price("H", 2589) == 77 and count(realm().H.p) == 1, "old prices kept")
  openAH("org", { lot(2589, 1, 30) })
  ok(not scan():find("already"), "and a new scan can start")
  ok(price("H", 2589) == 30, "which works")
''',
"a new scan replaces that house's prices and leaves the others": r'''
  login(seed({ H = { [2589] = 77, [4338] = 500 }, A = { [2589] = 60 } }))
  openAH("org", { lot(2589, 1, 30), lot(14047, 1, 420) })
  scan()
  ok(price("H", 2589) == 30 and price("H", 14047) == 420, "new prices")
  ok(price("H", 4338) == nil, "what is no longer for sale drops out")
  ok(price("A", 2589) == 60, "Alliance untouched")
''',
"an empty auction house is a finished scan with nothing in it": r'''
  login(seed({ H = { [2589] = 77 } }))
  openAH("org", {})
  scan()
  ok(count(realm().H.p) == 0 and realm().H.n == 0, "emptied")
  ok(printed():find("0 items"), printed())
''',
"/tuppence scan away from an auction house says to open one": r'''
  login(nil)
  ok(cmd("scan"):find("open an auction house"), cmd("scan"))
  ok(#queries == 0, "no search sent")
''',
"a second scan can't start while one runs, and /tuppence stop ends it": r'''
  login(nil)
  local lots = {}
  for i = 1, 120 do lots[i] = lot(5000 + i, 1, 100 + i) end
  openAH("org", lots)
  allAt = now + 600
  cmd("scan")
  ok(cmd("scan"):find("already scanning"), "already")
  local o = cmd("stop")
  ok(o:find("stopped") and o:find("Nothing was saved"), o)
  ok(cmd("stop"):find("no scan"), cmd("stop"))
''',
"a house that stops answering ends the scan": r'''
  login(seed({ H = { [2589] = 77 } }))
  openAH("org", { lot(2589, 1, 30) })
  answering = false
  cmd("scan")
  out = {}
  advance(120)
  ok(printed():find("stopped answering") and printed():find("Nothing was saved"), printed())
  ok(price("H", 2589) == 77, "old prices kept")
  ok(TuppenceScanButton:GetText() == "Scan (Horde)", "button back")
''',
"it waits for the game to be ready before the first search": r'''
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  busyUntil = now + 3
  cmd("scan")
  advance(1)
  ok(#queries == 0, "nothing sent while the game isn't ready")
  advance(30)
  ok(#queries == 1 and queries[1].sent and price("H", 2589) == 30, "sent when ready")
''',
"items the game hasn't loaded yet are still priced, and named later": r'''
  item(7777, "Mystery Meat", 1, false)
  login(nil)
  openAH("org", { lot(7777, 5, 500), lot(2589, 1, 30) })
  scan()
  ok(price("H", 7777) == 100, "priced by its number")
  ok(realm().names[7777] == nil, "no name yet")
  TuppenceDB.window.filters = {}
  cmd("")
  ok(rows():find("Item 7777", 1, true), rows())
  advance(3)
  ok(realm().names[7777] == "1Mystery Meat", "named once the game knows it")
  ok(rows():find("Mystery Meat", 1, true) and not rows():find("Item 7777", 1, true), rows())
''',
"a big house is read over several frames": r'''
  login(nil)
  local lots = {}
  for i = 1, 20001 do lots[i] = lot(10000 + i, 1, 100 + i) end     -- one more than a whole number of frames' worth
  openAH("org", lots)
  cmd("scan")
  advance(1.25)      -- the answer is in and the reading has been going for a few frames
  ok(realm() == nil or realm().H == nil, "not finished in one go")
  ok(TuppenceScanButton:GetText():find("^Stop %(%d+%%%)$"), TuppenceScanButton:GetText())
  advance(10)
  ok(count(realm().H.p) == 20001 and realm().H.n == 20001, "all read, the last one too: " .. count(realm().H.p))
''',
"the auction window isn't there until an auctioneer is spoken to": r'''
  login(nil)
  ok(AuctionFrame == nil and TuppenceScanButton == nil, "no window, no button, no error")
  openAH("org", { lot(2589, 1, 30) })
  ok(TuppenceScanButton and TuppenceScanButton:GetParent() == AuctionFrame, "button made at the first visit")
  local first = TuppenceScanButton
  closeAH()
  openAH("org")
  ok(TuppenceScanButton == first, "and made once")
''',

# ---- scanning, Forever ----
"on Forever the browse list is asked for everything": r'''
  forever()
  login(nil)
  openAH("org", { lot(2589, 1, 30), lot(2589, 1, 25), lot(14047, 1, 420) })
  local o = scan()
  ok(o:find("Horde"), o)
  ok(#browse.sent == 1 and browse.dropped == 0, "one browse search")
  local q = browse.sent[1]
  ok(q.searchString == "" and #q.sorts >= 1 and q.sorts[1].sortOrder == 0 and q.sorts[1].reverseSort == false, "everything, by price")
  local got = {}
  for _, f in ipairs(q.filters) do got[f] = true end
  for f = 6, 12 do ok(got[f], "quality filter " .. f) end
  ok(count(got) == 7, "and no other filter")
  ok(price("H", 2589) == 25 and price("H", 14047) == 420, "lowest price per item")
  ok(realm().H.n == 3 and realm().names[2589] == "1Linen Cloth", "count and names")
  ok(TuppenceDB.realms["era|Whitemane"] == nil, "kept apart from Classic Era")
  ok(printed():find("Horde scan done: 2 items"), printed())
''',
"on Forever more results are asked for only when the game is ready": r'''
  forever()
  login(nil)
  browse.batch, lag = 2, 1.5         -- the house answers slower than the throttle lets go
  local lots = {}
  for i = 1, 5 do lots[i] = lot(5000 + i, 1, 100 + i) end
  openAH("org", lots)
  cmd("scan")
  advance(1.6)
  fire("AUCTION_HOUSE_BROWSE_RESULTS_UPDATED")   -- the game sends the list so far once more
  advance(60)
  ok(browse.more == 2 and browse.dropped == 0, browse.more .. " asks, " .. browse.dropped .. " dropped")
  ok(count(realm().H.p) == 5 and price("H", 5005) == 105, "all five")
  ok(realm().H.n == 5, "counted once each: " .. realm().H.n)
''',
"on Forever a quick house doesn't make it ask faster than the game allows": r'''
  forever()
  login(nil)
  browse.batch = 2
  local lots = {}
  for i = 1, 7 do lots[i] = lot(5000 + i, 1, 100 + i) end
  openAH("org", lots)
  scan(60)
  ok(browse.more == 3 and browse.dropped == 0, browse.more .. " asks, " .. browse.dropped .. " dropped")
  ok(count(realm().H.p) == 7, "all seven")
''',
"on Forever the same item at several item levels keeps its lowest price, and a suffix its own": r'''
  forever()
  login(nil)
  local a, b, c = lot(9778, 1, 5000), lot(9778, 1, 4000), lot(9778, 1, 7000, 845)
  a.level, b.level = 20, 25
  openAH("org", { a, b, c })
  scan()
  ok(price("H", 9778) == 4000 and price("H", "9778:845") == 7000, "prices")
''',
"on Forever a refused search ends the scan": r'''
  forever()
  login(seed({ H = { [2589] = 77 } }, "forever|"))
  browse.fail = true
  openAH("org", { lot(2589, 1, 30) })
  cmd("scan")
  out = {}
  advance(30)
  ok(printed():find("refused") and printed():find("Nothing was saved"), printed())
  ok(price("H", 2589) == 77, "old prices kept")
''',
"on Forever a silent house and a closed window end the scan too": r'''
  forever()
  login(nil)
  answering = false
  openAH("org", { lot(2589, 1, 30) })
  cmd("scan")
  out = {}
  advance(120)
  ok(printed():find("stopped answering"), printed())
  answering = true
  browse.batch = 1
  auctions = { lot(2589, 1, 30), lot(14047, 1, 420), lot(4338, 1, 9) }
  cmd("scan")
  advance(1)
  out = {}
  closeAH()
  ok(printed():find("closed"), printed())
  advance(60)
  ok(realm() == nil or realm().H == nil, "nothing saved")
''',
"on Forever hidden (secret) prices are skipped": r'''
  forever()
  login(nil)
  local hidden = lot(14047, 1, 420)
  hidden.secret = true
  openAH("org", { lot(2589, 1, 30), hidden })
  scan()
  ok(price("H", 2589) == 30 and price("H", 14047) == nil, "the readable one is kept")
''',
"on Forever Classic Era's map numbers aren't trusted": r'''
  forever()
  PLACES.org.faction, PLACES.org.zone, PLACES.org.sub = nil, "Die Stadt", "Das Tal"
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  ok(scan():find("can't tell"), "not placed by a Classic Era map number")
''',
"on Forever the first search waits for the game to be ready": r'''
  forever()
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  browse.readyAt = now + 3
  cmd("scan")
  advance(1)
  ok(#browse.sent == 0, "nothing sent while the game isn't ready")
  advance(30)
  ok(#browse.sent == 1 and browse.dropped == 0 and price("H", 2589) == 30, "sent when ready")
''',
"on Forever the button sits on the new auction window": r'''
  forever()
  login(nil)
  openAH("bb", { lot(2589, 1, 30) })
  local b = TuppenceScanButton
  ok(b and b:GetParent() == AuctionHouseFrame and b:GetText() == "Scan (Shared)", "button")
  b:Click()
  advance(30)
  ok(price("S", 2589) == 30, "scanned")
''',
"a game with no auction house an addon can read says so": r'''
  QueryAuctionItems = nil
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  ok(cmd("scan"):find("can't read"), cmd("scan"))
''',

# ---- one account, several characters ----
"characters of both factions fill the same realm's prices": r'''
  login(nil)
  openAH("org", { lot(2589, 1, 30) })
  scan()
  closeAH()
  player.name, player.faction = "Other", "Alliance"
  login(TuppenceDB)
  openAH("sw", { lot(2589, 1, 45) })
  scan()
  closeAH()
  ok(price("H", 2589) == 30 and price("A", 2589) == 45, "both markets")
  ok(hoverItem(2589):find("Horde") and hoverItem(2589):find("Alliance"), hoverItem(2589))
  player.realm = "Elsewhere"
  login(TuppenceDB)
  ok(hoverItem(2589) == "", "another realm has its own prices")
  openAH("sw", { lot(2589, 1, 99) })
  scan()
  ok(price("A", 2589, "era|Elsewhere") == 99 and price("A", 2589, "era|Whitemane") == 45, "kept apart")
''',

# ---- tooltips ----
"an item's tooltip shows the three houses on three lines": r'''
  login(seed(THREE))
  local t = hoverItem(14047)
  ok(t == HEAD .. "Horde  4s 20c  (2 hours ago)\nAlliance  3s 75c  (yesterday)\nShared  9s  (6 days ago)", t)
  t = hoverItem(12359)
  ok(t == HEAD .. "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", "a house without the item has no line: " .. t)
  ok(hoverItem(4338) == "", "an item never seen gets nothing")
''',
"a price older than three days is grey": r'''
  login(seed(THREE))
  hoverItem(14047)
  local l = GameTooltip.lines
  ok(l[6]:find("^|cff808080Shared") and l[6]:find("  |cff8080809" .. COIN.s, 1, true), "Shared is grey, and its coin is a picture: " .. l[6])
  ok(not l[4]:find("^|cff808080") and not l[5]:find("^|cff808080"), "the fresh ones aren't")
''',
"the number of days before a price is grey can be changed": r'''
  login(seed(THREE))
  local o = cmd("old 1")
  ok(o:find("1 day"), o)
  hoverItem(14047)
  ok(GameTooltip.lines[5]:find("^|cff808080Alliance"), "a day and a quarter old is grey now")
  ok(TuppenceDB.oldDays == 1, "saved")
  ok(cmd("old 0"):find("1 to 60") and cmd("old lots"):find("1 to 60") and TuppenceDB.oldDays == 1, "only sensible numbers")
  cmd("old 10")
  hoverItem(14047)
  ok(not GameTooltip.lines[6]:find("^|cff808080"), "six days isn't old at ten")
''',
"coins and ages are worded plainly": r'''
  login(seed({ H = { [2589] = 1234567, ago = 30 }, A = { [2589] = 10000, ago = 5 * 60 }, S = { [2589] = 5, ago = 3600 } }))
  ok(hoverItem(2589) == HEAD .. "Horde  123g 45s 67c  (just now)\nAlliance  1g  (5 min ago)\nShared  5c  (1 hour ago)", tipOf(GameTooltip))
''',
"a suffixed item's tooltip shows that suffix's price": r'''
  login(seed({ H = { ["9778:845"] = 5000, ["9778:589"] = 9000 } }))
  ok(hoverItem(9778, 845) == HEAD .. "Horde  50s  (1 hour ago)", tipOf(GameTooltip))
  ok(hoverItem(9778, 589) == HEAD .. "Horde  90s  (1 hour ago)", tipOf(GameTooltip))
  ok(hoverItem(9778) == "", "the plain item has none")
  GameTooltip.GetItem = nil          -- a tooltip that only hands over its data
  ok(hoverItem(9778, 845) == HEAD .. "Horde  50s  (1 hour ago)", "the suffix is read from the data's link: " .. tipOf(GameTooltip))
''',
"the lines are added once, and links in chat get them too": r'''
  login(seed(THREE))
  hoverItem(12359)
  for _, fn in ipairs(postCalls[Enum.TooltipDataType.Item]) do fn(GameTooltip, { id = 12359, hyperlink = link(12359) }) end
  ok(#GameTooltip.lines == 5, "once: " .. #GameTooltip.lines)
  showItem(ItemRefTooltip, link(12359))
  ok(tipOf(ItemRefTooltip) == HEAD .. "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(ItemRefTooltip))
''',
"a game that tells the addon about an item twice gets the lines once": r'''
  bothHooks = true
  login(seed(THREE))
  ok(hoverItem(12359) == HEAD .. "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(GameTooltip))
  ok(hoverItem(14047):find("Shared") and #GameTooltip.lines == 6, "and again on the next item")
''',
"a tooltip that only gives the item's number still gets its lines": r'''
  login(seed(THREE))
  GameTooltip.GetItem = nil
  ok(hoverItem(12359, nil, { noLink = true }) == HEAD .. "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(GameTooltip))
''',
"a game without the tooltip data hook still gets the lines": r'''
  TooltipDataProcessor = nil
  login(seed(THREE))
  ok(hoverItem(12359) == HEAD .. "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(GameTooltip))
''',
"a macro that shows an item gets the item's lines": r'''
  issecretvalue = function(v) return rawequal(v, SECRET) end
  login(seed(THREE))
  local lines = HEAD .. "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)"
  ok(hoverMacro(12359) == lines, "the macro: " .. tipOf(GameTooltip))
  ok(hoverMacro(12359, 1) == "", "a spell with that number is no item: " .. tipOf(GameTooltip))
  ok(hoverMacro(12359, nil, { script = true }) == lines and #GameTooltip.lines == 5, "told twice, the lines come once")
  ok(hoverMacro(12359, nil, { link = link(12359), script = true }) == lines and #GameTooltip.lines == 5, "also with a link")
  ok(hoverMacro(1) == "", "an item with no price")
  -- What a macro's tooltip can hold instead: nothing an addon may read.
  for i, data in ipairs({ SECRET, false, 7, {}, { lines = SECRET }, { lines = 7 }, { lines = {} }, { lines = { SECRET } },
                          { lines = { 7 } }, { lines = { { tooltipType = SECRET, tooltipID = 12359 } } },
                          { lines = { { tooltipType = 0, tooltipID = SECRET } } }, { lines = { { tooltipID = 12359 } } },
                          { lines = { { tooltipType = 0, tooltipID = "12359" } } },
                          { lines = { { tooltipType = 1, tooltipID = 5 }, { tooltipType = 0, tooltipID = 12359 } } } }) do
    ok(hoverMacro(12359, nil, { data = data }) == "", "data " .. i .. ": " .. tipOf(GameTooltip))
  end
  ok(hoverItem(12359) == lines, "and the item itself still has them")
  local real = GameTooltip.AddDoubleLine
  GameTooltip.AddDoubleLine = false
  ok(hoverMacro(12359) == "", "a tooltip that can't take the lines: " .. tipOf(GameTooltip))
  GameTooltip.AddDoubleLine = real
  -- With debug on, the tooltip says what Tuppence made of it.
  cmd("debug")
  ok(hoverMacro(12359):find("Tuppence looked up 12359", 1, true), tipOf(GameTooltip))
  ok(hoverMacro(12359, 1) == "Tuppence: a macro's tooltip with no item (kind 1, number 12359)", tipOf(GameTooltip))
  ok(hoverMacro(1, nil, { data = { lines = { { tooltipType = SECRET } } } })
     == "Tuppence: a macro's tooltip with no item (kind hidden, number none)", tipOf(GameTooltip))
  ok(hoverMacro(1, nil, { data = SECRET }) == "Tuppence: a macro's tooltip with no item (kind none, number none)", tipOf(GameTooltip))
  ok(hoverMacro(1, nil, { data = { lines = { SECRET } } }) == "Tuppence: a macro's tooltip with no item (kind none, number none)",
     tipOf(GameTooltip))
  ok(hoverMacro(1, nil, { data = { lines = { { tooltipType = 0, tooltipID = "12359" } } } })
     == "Tuppence: a macro's tooltip with no item (kind 0, number 12359)", "a number as text is no number: " .. tipOf(GameTooltip))
  ok(hoverMacro(12359, 1, { link = link(12359), script = true }):find("Horde  61s", 1, true) and #GameTooltip.lines == 7,
     "the note doesn't keep the item script's lines out: " .. #GameTooltip.lines)
  ok(hoverMacro(12359, nil, { script = true }):find("no item", 1, true) == nil and #GameTooltip.lines == 6, "no note with the lines")
''',
"a macro's item with a suffix is read from the tooltip's link": r'''
  login(seed({ H = { ["9778:845"] = 5000, [9778] = 100 } }))
  ok(hoverMacro(9778, nil, { link = link(9778, 845) }) == HEAD .. "Horde  50s  (1 hour ago)", tipOf(GameTooltip))
  ok(hoverMacro(9778) == HEAD .. "Horde  1s  (1 hour ago)", "no link: the plain item: " .. tipOf(GameTooltip))
  ok(hoverMacro(9778, nil, { link = link(2589) }) == HEAD .. "Horde  1s  (1 hour ago)", "a link for another item is left: " .. tipOf(GameTooltip))
  GameTooltip.GetItem = false
  ok(hoverMacro(9778) == HEAD .. "Horde  1s  (1 hour ago)", "a tooltip with no GetItem: " .. tipOf(GameTooltip))
  GameTooltip.GetItem = function() error("not for macros") end
  ok(hoverMacro(9778) == "", "a tooltip that fails stops nothing")
''',
"a game with no macro tooltips of their own still loads": r'''
  Enum.TooltipDataType.Macro = nil
  login(seed(THREE))
  ok(postCalls[25] == nil and hoverMacro(12359) == "", "nothing to hook")
  ok(noKind == nil, "and the game isn't asked for a kind it doesn't have")
  ok(hoverItem(12359) == HEAD .. "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(GameTooltip))
''',
"the tooltip lines can be switched off": r'''
  login(seed(THREE))
  panel():Show()
  ok(panel().tip.checked == true, "ticked to start")
  panel().tip:Click()
  ok(TuppenceDB.tip == false and hoverItem(14047) == "", "off")
  login(TuppenceDB)
  panel():Show()
  ok(TuppenceDB.tip == false and panel().tip.checked == false and hoverItem(14047) == "", "still off after a reload")
  panel().tip:Click()
  ok(TuppenceDB.tip == true and hoverItem(14047) ~= "", "on again")
''',
"with debug on, the tooltip says which entry it looked up": r'''
  login(seed(THREE))
  cmd("debug")
  ok(hoverItem(9778, 845):find("9778:845", 1, true), tipOf(GameTooltip))
''',
"a recipe's tooltip shows the recipe's price, not the price of what it makes": r'''
  item(13478, "Recipe: Elixir of the Sages", 2); item(13447, "Elixir of the Sages")
  item(13479, "Recipe: Elixir of Nothing", 2)
  login(seed({ H = { [13478] = 173999, [13447] = 5989 }, S = { [13447] = 59999 } }))
  local t = hoverItem(13478, nil, { makes = 13447 })
  ok(t == HEAD .. "Horde  17g 39s 99c  (1 hour ago)", "the recipe's own price, and no Shared line: " .. t)
  t = hoverItem(13447)
  ok(t == HEAD .. "Horde  59s 89c  (1 hour ago)\nShared  5g 99s 99c  (1 hour ago)", "the elixir keeps its own: " .. t)
  t = hoverItem(13479, nil, { makes = 13447 })
  ok(t == "", "a recipe nobody is selling has no line, whatever it makes: " .. t)
''',
"with debug on, a recipe's tooltip says what the link was for": r'''
  item(13478, "Recipe: Elixir of the Sages", 2); item(13447, "Elixir of the Sages")
  login(seed({ H = { [13478] = 173999, [13447] = 5989 } }))
  cmd("debug")
  local t = hoverItem(13478, nil, { makes = 13447 })
  ok(t:find("looked up 13478", 1, true) and t:find("13447", 1, true), "both numbers: " .. t)
  t = hoverItem(13447)
  ok(t:find("looked up 13447", 1, true) and not t:find("link", 1, true), "an ordinary item has nothing extra: " .. t)
''',

# ---- the window ----
"/tuppence opens a window listing items with each house's price and the spread": r'''
  login(seed(THREE))
  ok(not TuppenceWindow or not TuppenceWindow:IsShown(), "closed to start")
  ok(cmd("") == "", "no chat")
  ok(TuppenceWindow:IsShown(), "open")
  ok(rows() == "Runecloth | 4s 20c | 3s 75c | 9s | 5s 25c | +140%\nThorium Bar | 61s | 64s 50c | - | 3s 50c | +6%", rows())
  ok(plain(TuppenceWindow.status:GetText()) == "Scanned: Horde 2 hours ago, Alliance yesterday, Shared 6 days ago", TuppenceWindow.status:GetText())
  ok(TuppenceWindow.count:GetText() == "2 of 3 items", TuppenceWindow.count:GetText())
  cmd("")
  ok(not TuppenceWindow:IsShown(), "/tuppence again closes it")
  local found = false
  for _, n in ipairs(UISpecialFrames) do found = found or n == "TuppenceWindow" end
  ok(found, "Escape closes it")
''',
"the window starts with the two-houses filter, and its x lists everything": r'''
  login(seed(THREE))
  cmd("")
  local w = TuppenceWindow
  ok(chips() == "Two houses or more", chips())
  chip("Two houses or more").x:Click()
  ok(chips() == "", "gone: " .. chips())
  ok(rows() == "Runecloth | 4s 20c | 3s 75c | 9s | 5s 25c | +140%\nThorium Bar | 61s | 64s 50c | - | 3s 50c | +6%\nLinen Cloth | 20c | - | - |  | ", rows())
  ok(w.count:GetText() == "3 items" and #TuppenceDB.window.filters == 0, "counted and saved")
  login(TuppenceDB)
  cmd("")
  ok(chips() == "" and rows():find("Linen Cloth"), "still off next time")
''',
"typing in the search box finds items by name": r'''
  login(seed(THREE))
  cmd("")
  local w = TuppenceWindow
  everything()
  w.search:Type("  CLOTH ")
  ok(rows() == "Runecloth | 4s 20c | 3s 75c | 9s | 5s 25c | +140%\nLinen Cloth | 20c | - | - |  | ", rows())
  ok(w.count:GetText() == "2 of 3 items", w.count:GetText())
  ok(w.search.templateSaw == "  CLOTH ", "the search box's own script still ran")
  w.search:Type("%a+")
  ok(rows() == "" and plain(w.table.empty:GetText()):find("Nothing matches") and w.table.empty:IsShown(), "letters are plain letters")
  w.search:Type("")
  ok(rows():find("Thorium Bar") and not w.table.empty:IsShown(), "cleared")
''',
"clicking a heading sorts by it, and again turns it round": r'''
  login(seed(THREE))
  cmd("")
  local w = TuppenceWindow
  everything()
  ok(names() == "Runecloth, Thorium Bar, Linen Cloth", "by spread, widest first, no spread last: " .. names())
  w.table.headers.name:Click()
  ok(names() == "Linen Cloth, Runecloth, Thorium Bar", names())
  w.table.headers.name:Click()
  ok(names() == "Thorium Bar, Runecloth, Linen Cloth", names())
  w.table.headers.H:Click()
  ok(names() == "Linen Cloth, Runecloth, Thorium Bar", "cheapest first: " .. names())
  w.table.headers.pct:Click()
  ok(names() == "Runecloth, Thorium Bar, Linen Cloth", names())
  w.table.headers.A:Click()
  ok(names() == "Runecloth, Thorium Bar, Linen Cloth", "an item the house doesn't have comes last: " .. names())
  ok(TuppenceDB.window.sort.key == "A", "saved")
  login(TuppenceDB)
  cmd("")
  ok(rows():match("^(.-) |") == "Runecloth" and TuppenceDB.window.sort.key == "A", "kept for next time")
''',
"the cheapest house is green, the dearest red, and old prices grey": r'''
  local data = { H = { [14047] = 420, [12359] = 6100, ago = 3600 }, A = { [14047] = 375, [12359] = 6450, ago = 3600 },
                 S = { [14047] = 900, ago = 3600 } }
  login(seed(data))
  cmd("")
  local row = TuppenceWindow.table.rows[1]
  ok(colorOf(row.A) == "0.1,1,0.1" and colorOf(row.S) == "1,0.3,0.3" and colorOf(row.H) == "1,1,1", "Runecloth: " .. colorOf(row.H) .. " / " .. colorOf(row.A) .. " / " .. colorOf(row.S))
  row = TuppenceWindow.table.rows[2]
  ok(colorOf(row.H) == "0.1,1,0.1" and colorOf(row.A) == "1,0.3,0.3", "Thorium Bar")
  ok(colorOf(TuppenceWindow.table.rows[2].name) == "1,1,1", "name in its quality's colour")
  data.S.ago = 6 * 86400
  login(seed(data))
  cmd("")
  ok(colorOf(TuppenceWindow.table.rows[1].S) == "0.5,0.5,0.5", "an old price is grey")
''',
"the window says what to do when there is nothing to list": r'''
  login(nil)
  cmd("")
  local w = TuppenceWindow
  ok(rows() == "" and w.table.empty:IsShown() and plain(w.table.empty:GetText()):find("Nothing scanned yet"), w.table.empty:GetText())
  ok(plain(w.status:GetText()) == "Scanned: Horde never, Alliance never, Shared never", w.status:GetText())
  login(seed({ H = { [2589] = 20 } }))
  cmd("")
  w = TuppenceWindow
  ok(rows() == "" and plain(w.table.empty:GetText()):find("two auction houses") and plain(w.table.empty:GetText()):find("filter off"), w.table.empty:GetText())
  chip("Two houses or more").x:Click()
  ok(rows() == "Linen Cloth | 20c | - | - |  | " and not w.table.empty:IsShown(), rows())
''',
"a long list is moved through with the mouse wheel or its bar": r'''
  local h, a = {}, {}
  for i = 1, 30 do
    item(6000 + i, format("Thing %02d", i))
    h[6000 + i], a[6000 + i] = 100, 100 + i     -- Thing 30 has the widest spread
  end
  login(seed({ H = h, A = a }))
  cmd("")
  local t = TuppenceWindow.table
  local shown = 0
  for line in (rows() .. "\n"):gmatch("(.-)\n") do shown = shown + 1 end
  ok(shown == #t.rows and #t.rows >= 12, "a windowful: " .. shown)
  ok(rows():match("^(.-) |") == "Thing 30", rows():match("^(.-) |"))
  t.frame:Wheel(-1)
  ok(rows():match("^(.-) |") == "Thing 27" and t.bar:GetValue() == 3, "three rows down: " .. rows():match("^(.-) |"))
  t.bar:SetValue(30 - #t.rows)
  ok(rows():find("Thing 01", 1, true) and not rows():find("Thing 30", 1, true), "the end")
  t.frame:Wheel(-1)
  ok(rows():find("Thing 01", 1, true), "no further than the end")
  t.frame:Wheel(1); t.frame:Wheel(1); t.frame:Wheel(1); t.frame:Wheel(1); t.frame:Wheel(1)
  ok(rows():match("^(.-) |") == "Thing 30", "nor before the start")
  ok(TuppenceWindow.count:GetText() == "30 items", TuppenceWindow.count:GetText())
''',
"the window fills in when a scan finishes while it is open": r'''
  login(seed({ A = { [2589] = 45 } }))
  cmd("")
  ok(rows() == "", "nothing at two houses yet")
  openAH("org", { lot(2589, 1, 30) })
  scan()
  ok(rows() == "Linen Cloth | 30c | 45c | - | 15c | +50%", rows())
  ok(plain(TuppenceWindow.status:GetText()):find("Horde just now"), TuppenceWindow.status:GetText())
''',
"pointing at a row shows the item's own tooltip": r'''
  login(seed({ H = { ["9778:845"] = 5000 }, A = { ["9778:845"] = 6000 } }))
  cmd("")
  TuppenceWindow.table.rows[1]:Hover()
  ok(GameTooltip.lines[1] == "Bandit Buckler of the Bear", tostring(GameTooltip.lines[1]))
  ok(tipOf(GameTooltip) == HEAD .. "Horde  50s  (1 hour ago)\nAlliance  60s  (1 hour ago)", tipOf(GameTooltip))
''',
"names are asked for a few at a time, not all at once": r'''
  local h, a = {}, {}
  for i = 1, 300 do
    item(8000 + i, "Late " .. i, 1, false)
    h[8000 + i], a[8000 + i] = 100, 200
  end
  local saved = seed({ H = h, A = a })
  saved.realms["era|Whitemane"].names = {}
  login(saved)
  infoAsks = 0
  cmd("")
  ok(infoAsks <= 60, "a first handful: " .. infoAsks)
  advance(60)
  ok(count(realm().names) == 300, "all named in the end: " .. count(realm().names))
''',

# ---- 0.2.0: quantities ----
"a Classic Era scan saves how many of each item are on sale": r'''
  login(nil)
  openAH("org", { lot(2589, 20, 400), lot(2589, 5, 0), lot(14047, 10, 1000), lot(4338, 3, 0) })
  scan()
  local q = realm().H.q
  ok(q[2589] == 25 and q[14047] == 10, "lots with and without a buyout are counted: " .. tostring(q[2589]) .. ", " .. tostring(q[14047]))
  ok(q[4338] == nil and price("H", 4338) == nil, "an item nobody set a buyout on has neither")
  ok(price("H", 2589) == 20, "the price is still the lowest buyout for one")
''',
"a Classic Era scan read page by page counts every page": r'''
  login(nil)
  local lots = {}
  for i = 1, 120 do lots[i] = lot(2589, 2, 100) end
  allAt = math.huge
  openAH("org", lots)
  scan(120)
  ok(realm().H.q[2589] == 240, tostring(realm().H and realm().H.q[2589]))
''',
"a Forever scan saves how many of each item are on sale": r'''
  forever()
  login(nil)
  browse.batch = 1
  local other = lot(9778, 3, 2700, 845)
  other.level = 30          -- the same item at another level is a line of its own
  openAH("org", { lot(2589, 20, 400), lot(2589, 5, 100), lot(14047, 10, 1000), lot(9778, 1, 500, 845), other })
  scan()
  local q = realm().H.q
  ok(q[2589] == 25 and q[14047] == 10 and q["9778:845"] == 4, tostring(q[2589]) .. ", " .. tostring(q[14047]) .. ", " .. tostring(q["9778:845"]))
''',
"on Forever a list sent again doesn't count anything twice": r'''
  forever()
  login(nil)
  browse.batch = 1
  openAH("org", { lot(2589, 20, 400), lot(14047, 10, 1000) })
  cmd("scan")
  advance(0.7)
  fire("AUCTION_HOUSE_BROWSE_RESULTS_UPDATED")
  advance(30)
  ok(realm().H.q[2589] == 20 and realm().H.q[14047] == 10, tostring(realm().H.q[2589]))
''',
"the tooltip has the price alone, not how many are on sale": r'''
  login(seed({ H = { [2589] = 20, qty = { [2589] = 5000 }, ago = 3600 }, A = { [2589] = 30, ago = 3600 },
               S = { [2589] = 40, qty = { [2589] = 7 }, ago = 6 * 86400 } }))
  ok(hoverItem(2589) == HEAD .. "Horde  20c  (1 hour ago)\nAlliance  30c  (1 hour ago)\nShared  40c  (6 days ago)", tipOf(GameTooltip))
  cmd("")
  cmd("filter qty@horde>=5000")
  ok(names() == "Linen Cloth", "the count is still there to filter on: " .. names())
''',
"prices saved before quantities were counted still load": r'''
  local saved = seed({ H = { [2589] = 20 } })
  saved.realms["era|Whitemane"].H.q = "lots"
  saved.window = { both = false, sort = {} }
  login(saved)
  ok(realm().H.q == nil and price("H", 2589) == 20, "a quantity table that isn't one is dropped")
  ok(TuppenceDB.v == 2 and TuppenceDB.window.both == nil and #TuppenceDB.window.filters == 0, "an unticked box becomes no filter")
  login({ v = 1, window = { both = true } })
  ok(#TuppenceDB.window.filters == 1 and TuppenceDB.window.both == nil, "and a ticked one the two-houses filter")
''',

# ---- 0.2.0: categories and the list on the left ----
"the list on the left has your lists and the categories of what was scanned": r'''
  login(seed(MARKET))
  cmd("")
  ok(side() == "Everything <\nFavourites\nWatch list\nMy groups\n   + New group\nCategories\nArmor\nRecipe\nTrade Goods", side())
  ok(names() == "Dreamfoil, Runecloth, Thorium Bar", names())
''',
"clicking a category shows only it, and its sub-categories open": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  ok(names() == ALL, names())
  sideRow("Trade Goods"):Click()
  ok(chips() == "Trade Goods", chips())
  ok(names() == "Dreamfoil, Runecloth, Thorium Bar, Linen Cloth", names())
  ok(side():find("Trade Goods <\n   Cloth\n   Herb\n   Metal & Stone", 1, true) and not side():find("Everything <", 1, true), side())
  ok(sideRow("Trade Goods").expand == "open" and sideRow("Armor").expand == false, "Armor has one kind here, so nothing to open")
  sideRow("Herb"):Click()
  ok(chips() == "Herb" and names() == "Dreamfoil", "a click takes the place of the pick before: " .. chips() .. " / " .. names())
  sideRow("Herb"):Click()
  ok(chips() == "" and names() == ALL, "and a click on the pick takes it off: " .. chips())
  ok(TuppenceWindow.count:GetText() == "6 items", TuppenceWindow.count:GetText())
''',
"Shift-click hides a category, Ctrl-click adds one, and Everything clears them": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  sideRow("Trade Goods"):Click()
  sideRow("Herb"):Click(nil, "shift")
  ok(chips() == "Trade Goods | not Herb", chips())
  ok(names() == "Runecloth, Thorium Bar, Linen Cloth", names())
  ok(plain(sideRow("Herb").label:GetText()) == "   Herb (not)" and sideRow("Herb").state == "not", plain(sideRow("Herb").label:GetText()))
  sideRow("Herb"):Click(nil, "shift")
  ok(chips() == "Trade Goods", "Shift-click again takes the not off: " .. chips())
  sideRow("Recipe"):Click(nil, "ctrl")
  ok(chips() == "Trade Goods | Recipe", chips())
  ok(names() == "Dreamfoil, Runecloth, Thorium Bar, Linen Cloth, Recipe: Elixir of the Sages", "either of two categories: " .. names())
  sideRow("Recipe"):Click(nil, "ctrl")
  ok(chips() == "Trade Goods", "Ctrl-click again takes it off: " .. chips())
  sideRow("Recipe"):Click(nil, "ctrl")
  sideRow("Herb"):Click(nil, "shift")
  sideRow("Recipe"):Click()
  ok(chips() == "not Herb | Recipe", "a plain click on one of two picks leaves it alone, and a not stays: " .. chips())
  sideRow("Armor"):Click(nil, "shift")
  sideRow("Favourites"):Click()
  cmd("filter rare")
  sideRow("Everything"):Click()
  ok(chips() == "Rare" and side():find("Everything <", 1, true), "categories and lists go, other filters stay: " .. chips())
''',
"a right-click opens and shuts a category without picking it": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  sideRow("Trade Goods"):Click("RightButton")
  ok(chips() == "" and side():find("   Herb", 1, true), "open, nothing picked: " .. side())
  sideRow("Herb"):Click(nil, "shift")
  ok(chips() == "not Herb" and names() == "Runecloth, Thorium Bar, Linen Cloth, Bandit Buckler of the Bear, Recipe: Elixir of the Sages", names())
  sideRow("Trade Goods"):Click("RightButton")
  ok(side():find("   Herb (not)", 1, true), "it stays open while one of its kinds is in use")
  chip("not Herb").x:Click()
  ok(not side():find("   Herb", 1, true), "and shuts once none is: " .. side())
''',
"a chip flips to not with a click, and its x takes it off": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  sideRow("Trade Goods"):Click()
  chip("Trade Goods"):Click()
  ok(chips() == "not Trade Goods", chips())
  ok(names() == "Bandit Buckler of the Bear, Recipe: Elixir of the Sages", names())
  ok(TuppenceDB.window.filters[1].no == true, "saved")
  chip("not Trade Goods"):Click()
  ok(chips() == "Trade Goods", "and back: " .. chips())
  chip("Trade Goods").x:Click()
  ok(chips() == "" and names() == ALL, chips())
  cmd("filter rare horde qty<500")
  chip("At Horde").x:Click()
  ok(chips() == "Rare | Qty < 500", "the x takes off its own chip: " .. chips())
''',
"the filters are kept for next time": r'''
  login(seed(MARKET))
  cmd("")
  sideRow("Trade Goods"):Click()
  sideRow("Herb"):Click(nil, "shift")
  login(TuppenceDB)
  cmd("")
  ok(chips() == "Two houses or more | Trade Goods | not Herb", chips())
  ok(names() == "Runecloth, Thorium Bar", names())
''',
"on Forever the categories come from its own item call": r'''
  forever()
  login(seed(MARKET, "forever|"))
  cmd("")
  everything()
  ok(side():find("Categories\nArmor\nRecipe\nTrade Goods", 1, true), side())
  cmd("filter -herb")
  ok(chips() == "not Herb" and not names():find("Dreamfoil"), chips() .. " / " .. names())
''',
"a game that can't say an item's category lists none, and the rest works": r'''
  GetItemInfoInstant = nil
  login(seed(MARKET))
  cmd("")
  ok(side() == "Everything <\nFavourites\nWatch list\nMy groups\n   + New group\nCategories", side())
  ok(names() == "Dreamfoil, Runecloth, Thorium Bar", names())
''',
"an item's category is asked of the game once": r'''
  login(seed(MARKET))
  cmd("")
  local asked = instantAsks
  ok(asked == 6, "once for each item: " .. asked)
  everything()
  TuppenceWindow.search:Type("cloth")
  sideRow("Trade Goods"):Click()
  cmd("")
  cmd("")
  ok(instantAsks == asked, "and not again, even when the window is opened anew: " .. instantAsks)
  -- The list of items is made again after a scan, and after the window has been shut a minute.
  openAH("org", { lot(14047, 1, 390), lot(2589, 1, 20) })
  scan()
  cmd("")
  advance(61)
  cmd("")
  ok(names() ~= "" and instantAsks == asked, "nor when the list is made again: " .. instantAsks)
''',

# ---- 0.2.0: filters ----
"less than 500 on sale, a spread over a quarter, but not herbs": r'''
  login(seed(MARKET))
  cmd("")
  local o = cmd("filter qty<500 spread>.25 -herb")
  ok(chips() == "Two houses or more | Qty < 500 | Spread > 25% | not Herb", chips())
  ok(names() == "Runecloth", names())
  ok(o:find("Qty < 500, Spread > 25%, not Herb", 1, true), o)
  chip("not Herb").x:Click()
  ok(names() == "Dreamfoil, Runecloth", names())
  chip("Spread > 25%"):Click()
  ok(chips():find("not Spread > 25%", 1, true) and names() == "Thorium Bar", chips() .. " / " .. names())
''',
"a quantity filter can name the house, or add the houses up": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  cmd("filter qty@horde<500")
  ok(chips() == "Qty at Horde < 500", chips())
  ok(names() == "Dreamfoil, Thorium Bar, Bandit Buckler of the Bear, Recipe: Elixir of the Sages", names())
  everything()
  cmd("filter qty@all>=1010")
  ok(chips() == "Qty in all >= 1,010" and names() == "Runecloth, Linen Cloth", chips() .. " / " .. names())
  everything()
  cmd("filter qty@shared=10")
  ok(chips() == "Qty at Shared = 10" and names() == "Runecloth", chips() .. " / " .. names())
  everything()
  cmd("filter qty>4000")
  ok(chips() == "Qty > 4,000" and names() == "Linen Cloth", "at any house: " .. names())
''',
"a house that was scanned before quantities were counted has none to test": r'''
  local data = { H = { [14047] = 420, [12359] = 6100, qty = { [14047] = 800 } }, A = { [14047] = 375, [12359] = 6450 } }
  login(seed(data))
  cmd("")
  cmd("filter qty<5000")
  ok(names() == "Runecloth", "Thorium Bar was never counted: " .. names())
  chip("Qty < 5,000"):Click()
  ok(names() == "Thorium Bar", "and not turns it round: " .. names())
''',
"price filters take coins, a house and a range": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  cmd("filter price<1s")
  ok(chips() == "Price < 1s" and names() == "Linen Cloth", chips() .. " / " .. names())
  everything()
  cmd("filter price:30s-1g")
  ok(chips() == "Price 30s to 1g", chips())
  ok(names() == "Dreamfoil, Thorium Bar, Bandit Buckler of the Bear", names())
  everything()
  cmd("filter price@alliance>=45s")
  ok(chips() == "Price at Alliance >= 45s" and names() == "Dreamfoil, Thorium Bar", chips() .. " / " .. names())
  everything()
  cmd("filter price>17g39s98c")
  ok(chips() == "Price > 17g 39s 98c" and names() == "Recipe: Elixir of the Sages", chips() .. " / " .. names())
  everything()
  cmd("filter price@shared<=9s")
  ok(names() == "Runecloth", names())
''',
"a range holds at one house, not one end at each": r'''
  login(seed({ H = { [2589] = 100 }, A = { [2589] = 900 } }))
  cmd("")
  everything()
  cmd("filter price:2s-8s")
  ok(names() == "", "1s at one house and 9s at the other isn't 2s to 8s: " .. names())
  everything()
  cmd("filter price:2s-9s")
  ok(names() == "Linen Cloth", names())
''',
"spread filters take coins or a percentage": r'''
  login(seed(MARKET))
  cmd("")
  cmd("filter spread>=5s25c")
  ok(chips() == "Two houses or more | Spread >= 5s 25c" and names() == "Dreamfoil, Runecloth", chips() .. " / " .. names())
  everything()
  cmd("filter delta<50%")
  ok(chips() == "Spread < 50%" and names() == "Thorium Bar", "an item at one house has no spread: " .. chips() .. " / " .. names())
  everything()
  cmd("filter spread>100")
  ok(chips() == "Spread > 100%" and names() == "Runecloth", chips() .. " / " .. names())
  everything()
  cmd("filter spread:3s-6s")
  ok(chips() == "Spread 3s to 6s" and names() == "Runecloth, Thorium Bar", chips() .. " / " .. names())
''',
"quality filters, and two of them mean either": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  cmd("filter uncommon")
  ok(chips() == "Uncommon" and names() == "Bandit Buckler of the Bear, Recipe: Elixir of the Sages", chips() .. " / " .. names())
  cmd("filter -green")
  ok(chips() == "not Uncommon" and names() == "Dreamfoil, Runecloth, Thorium Bar, Linen Cloth", "the same filter, turned round: " .. chips())
  everything()
  cmd("filter quality>=uncommon")
  ok(chips() == "Quality >= Uncommon" and names() == "Bandit Buckler of the Bear, Recipe: Elixir of the Sages", chips())
  everything()
  cmd("filter q:common")
  ok(chips() == "Common", chips())
  cmd("filter uncommon")
  ok(chips() == "Common | Uncommon" and names() == ALL, "either quality: " .. names())
  sideRow("Armor"):Click()
  ok(names() == "Bandit Buckler of the Bear", "and a category as well as a quality means both: " .. names())
''',
"filters on which houses have a price": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  cmd("filter alliance")
  ok(chips() == "At Alliance" and names() == "Dreamfoil, Runecloth, Thorium Bar", chips() .. " / " .. names())
  cmd("filter -goblin")
  ok(chips() == "At Alliance | not At Shared" and names() == "Dreamfoil, Thorium Bar", chips() .. " / " .. names())
  everything()
  cmd("filter houses=1")
  ok(chips() == "Houses = 1" and names() == "Linen Cloth, Bandit Buckler of the Bear, Recipe: Elixir of the Sages", chips() .. " / " .. names())
  everything()
  cmd("filter houses>=2")
  ok(chips() == "Two houses or more", chips())
  cmd("filter horde shared")
  ok(names() == "Runecloth", "at both: " .. names())
''',
"not works on any filter": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  cmd("filter not qty<500")
  ok(chips() == "not Qty < 500" and names() == "Linen Cloth", chips() .. " / " .. names())
  everything()
  cmd("filter !tradegoods")
  ok(chips() == "not Trade Goods" and names() == "Bandit Buckler of the Bear, Recipe: Elixir of the Sages", chips() .. " / " .. names())
  everything()
  cmd("filter -price:30s-1g")
  ok(chips() == "not Price 30s to 1g" and names() == "Runecloth, Linen Cloth, Recipe: Elixir of the Sages", chips() .. " / " .. names())
  everything()
  cmd("filter -cloth")
  ok(names() == "Dreamfoil, Thorium Bar, Bandit Buckler of the Bear, Recipe: Elixir of the Sages", "a sub-category by name: " .. chips() .. " / " .. names())
  everything()
  cmd("filter herbs -recipes")
  ok(chips() == "Herb | not Recipe", "one or many, the same word: " .. chips())
''',
"a category word can be pinned to its category": r'''
  item(10002, "Shadoweave Pants", 2, true, 4, 1)
  local data = { H = { [14047] = 420, [10002] = 90000, [9778] = 5000 }, A = { [14047] = 500, [10002] = 99000, [9778] = 5500 } }
  login(seed(data))
  cmd("")
  cmd("filter cloth")
  ok(chips() == "Two houses or more | Cloth | Cloth" and names() == "Shadoweave Pants, Runecloth", "both kinds of cloth: " .. chips() .. " / " .. names())
  everything()
  cmd("filter armor/cloth")
  ok(chips() == "Cloth" and names() == "Shadoweave Pants", chips() .. " / " .. names())
  everything()
  cmd("filter cat:shields")
  ok(chips() == "Shields" and names() == "Bandit Buckler", chips() .. " / " .. names())
  everything()
  cmd("filter weapons")
  ok(chips() == "", "a category nothing scanned is in isn't known")
''',
"filters typed in the search box become chips on Enter": r'''
  login(seed(MARKET))
  cmd("")
  local w = TuppenceWindow
  everything()
  w.search:Enter("qty<500 not herb cloth")
  ok(chips() == "Qty < 500 | not Herb | Cloth", chips())
  ok(w.search:GetText() == "" and names() == "Runecloth", "nothing left in the box: [" .. w.search:GetText() .. "] " .. names())
  ok(w.search.templateEntered == true, "the box's own Enter script still ran")
  everything()
  w.search:Enter("rune -herb")
  ok(chips() == "not Herb" and w.search:GetText() == "rune" and names() == "Runecloth", "other words stay and search names: " .. chips() .. " [" .. w.search:GetText() .. "]")
  everything()
  w.search:Enter('"cloth"')
  ok(chips() == "" and w.search:GetText() == '"cloth"', "in quotes a word is a name: " .. chips())
  ok(names() == "Runecloth, Linen Cloth", names())
  w.search:Enter('-"cloth"')
  ok(chips() == 'not "cloth"' and names() == ALL:gsub("Runecloth, ", ""):gsub("Linen Cloth, ", ""), chips() .. " / " .. names())
  everything()
  w.search:Enter("name:bar")
  ok(chips() == '"bar"' and names() == "Thorium Bar", chips() .. " / " .. names())
''',
"while typing, the box still just searches names": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  TuppenceWindow.search:Type("cloth")
  ok(chips() == "" and names() == "Runecloth, Linen Cloth", chips() .. " / " .. names())
''',
"a filter Tuppence can't read is said, and stays in the box": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  local w = TuppenceWindow
  out = {}
  w.search:Enter("price<50 qty<500")
  ok(chips() == "Qty < 500" and w.search:GetText() == "price<50", chips() .. " [" .. w.search:GetText() .. "]")
  ok(printed():find("price<50", 1, true) and printed():find("coins", 1, true), printed())
  ok(cmd("filter qty<lots"):find("whole number"), "a quantity")
  ok(cmd("filter spread>cheap"):find("percentage"), "a spread")
  ok(cmd("filter houses>7"):find("1, 2 or 3"), "houses")
  ok(cmd("filter quality>=shiny"):find("poor, common"), "a quality")
  ok(cmd("filter bananas<3"):find("bananas", 1, true), "a word that isn't a number filter")
  ok(cmd("filter spread@horde>5s"):find("no house", 1, true), "a spread is between houses")
  ok(cmd("filter price@all<5s"):find("added up", 1, true), "prices aren't added up")
  ok(cmd("filter qty@moon<5"):find("moon", 1, true), "a house that isn't one")
  ok(cmd("filter price:1g-5s"):find("larger", 1, true), "a range the wrong way round")
  local before = chips()
  ok(cmd("filter spread:5s-25%"):find("both", 1, true) and chips() == before, "a range from coins to a percentage: " .. chips())
  ok(cmd("filter group:nobody"):find("no group", 1, true), "a group that isn't there")
  ok(cmd("filter cat:nothing"):find("no category", 1, true), "a category that isn't there")
  ok(chips() == "Qty < 500", "and none of them added a filter: " .. chips())
''',
"/tuppence filter lists the filters, adds to them and clears them": r'''
  login(seed(MARKET))
  local where = "\nTuppence: the words to use: /tuppence help filters, or with examples at https://tuppence.wispy-nook.casa/docs/filters/"
  ok(cmd("filter") == "Tuppence: filters: Two houses or more." .. where, cmd("filter"))
  ok(cmd("filter rare zzz"):find("Two houses or more, Rare", 1, true), cmd("filter"))
  ok(cmd("filter zzz"):find("zzz", 1, true) and cmd("filter zzz"):find("search box", 1, true), "a word that is no filter is said: " .. cmd("filter zzz"))
  ok(cmd("filter clear"):find("no filters") and #TuppenceDB.window.filters == 0, "cleared")
  ok(cmd("filter") == "Tuppence: no filters." .. where, cmd("filter"))
  ok(not cmd("filter rare"):find("docs/filters", 1, true), "only when nothing was typed after it: " .. cmd("filter rare"))
  ok(not cmd("filter clear"):find("docs/filters", 1, true), "nor after clear")
  cmd("filter rare")
  cmd("filter rare")
  ok(#TuppenceDB.window.filters == 1, "the same filter twice is one filter")
''',
"Clear all takes every filter off": r'''
  login(seed(MARKET))
  cmd("")
  cmd("filter qty<500 rare")
  ok(TuppenceWindow.clear:IsShown(), "there to press")
  everything()
  ok(chips() == "" and names() == ALL and not TuppenceWindow.clear:IsShown(), chips())
''',
"filters that don't fit on two lines are counted": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  for i = 1, 30 do cmd("filter price@alliance>" .. i .. "g") end
  local shown = 0
  for _, c in ipairs(TuppenceWindow.chips) do if c:IsShown() then shown = shown + 1 end end
  ok(shown > 4 and shown < 30, "some shown: " .. shown)
  ok(TuppenceWindow.more:GetText() == "+" .. (30 - shown) .. " more", TuppenceWindow.more:GetText())
  ok(names() == "", "and the hidden ones still count")
  everything()
  ok(TuppenceWindow.more:GetText() == "", "gone with them")
''',
"saved filters that make no sense are dropped at login": r'''
  local saved = seed(MARKET)
  saved.window = { filters = { { k = "num", f = "qty", op = "<", v = 500, at = "moon" }, { k = "num", f = "qty", op = "~", v = 1 },
                               "rare", { k = "cat" }, { k = "list", list = "x" }, { k = "house", m = "Q" },
                               { k = "num", f = "price", op = "<", v = 5, at = "sum" }, { k = "cat", class = 7, sub = 9, no = "yes" } } }
  saved.fav = { [14047] = true, [2589] = "yes" }
  saved.watch = "everything"
  saved.groups = { "herbs", { name = "Kept", items = { [13463] = true } }, { name = "", items = {} }, { name = "No items" } }
  saved.sets = { 5, { name = "Mine", filters = "junk" }, { filters = {} }, { name = "Flips", filters = { { k = "house", m = "H" }, "x" } } }
  login(saved)
  cmd("")
  ok(chips() == "Qty < 500 | Price < 5c | Herb", chips())
  local d = TuppenceDB
  ok(d.fav[14047] == true and d.fav[2589] == nil and next(d.watch) == nil, "lists")
  ok(#d.groups == 1 and d.groups[1].name == "Kept", "groups: " .. #d.groups)
  ok(#d.sets == 2 and #d.sets[1].filters == 0 and #d.sets[2].filters == 1, "saved sets: " .. #d.sets)
''',

# ---- 0.2.0: the menus ----
"the Filter menu adds a quality or a house": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  local w = TuppenceWindow
  w.add:Click()
  ok(menu() == "Quality\nPoor\nCommon\nUncommon\nRare\nEpic\nPriced at\nHorde\nAlliance\nShared\nTwo houses or more\nNumbers\nPrice...\nSpread in coin...\nSpread in percent...\nQuantity on sale...", menu())
  pick("Uncommon")
  ok(menu() == "" and chips() == "Uncommon", "the menu shuts: " .. chips())
  w.add:Click()
  pick("Quality")
  ok(TuppenceMenu:IsShown() and chips() == "Uncommon", "a heading does nothing")
  pick("Alliance")
  w.add:Click()
  pick("Two houses or more")
  ok(chips() == "Uncommon | At Alliance | Two houses or more", chips())
''',
"the Filter menu's Quantity form takes a house and a from and a to": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  local w = TuppenceWindow
  w.add:Click()
  pick("Quantity on sale...")
  local e = TuppenceEditor
  ok(e:IsShown() and e.house:IsShown() and e.house:GetText() == "At any house", e.house:GetText())
  e.ok:Click()
  ok(e:IsShown() and e.error:GetText():find("at least one"), "both boxes empty: " .. e.error:GetText())
  e.house:Click()
  ok(e.house:GetText() == "At Horde", e.house:GetText())
  e.to:SetText("500")
  e.ok:Click()
  ok(not e:IsShown() and chips() == "Qty at Horde <= 500", chips())
  w.add:Click()
  pick("Quantity on sale...")
  ok(e.to:GetText() == "" and e.error:GetText() == "" and e.house:GetText() == "At any house", "a fresh form")
  for _ = 1, 4 do e.house:Click() end
  ok(e.house:GetText() == "All houses added up", e.house:GetText())
  e.house:Click()
  ok(e.house:GetText() == "At any house", "and round again")
  e.from:SetText("lots")
  e.ok:Click()
  ok(e:IsShown() and e.error:GetText():find("whole number"), e.error:GetText())
  e.from:SetText("900"); e.to:SetText("100")
  e.ok:Click()
  ok(e.error:GetText():find("larger"), e.error:GetText())
  e.from:SetText("100"); e.to:SetText("900")
  e.to:Enter("900")
  ok(not e:IsShown() and chips() == "Qty at Horde <= 500 | Qty 100 to 900", "Enter adds it too: " .. chips())
''',
"the Filter menu's Price and Spread forms": r'''
  login(seed(MARKET))
  cmd("")
  everything()
  local w, e = TuppenceWindow
  w.add:Click()
  pick("Price...")
  e = TuppenceEditor
  e.from:SetText("1g 50s")
  e.to:SetText("3g")
  e.ok:Click()
  ok(chips() == "Price 1g 50s to 3g", chips())
  w.add:Click()
  pick("Price...")
  e.from:SetText("50")
  e.ok:Click()
  ok(e:IsShown() and e.error:GetText():find("coins"), e.error:GetText())
  e.from:SetText("30s")
  for _ = 1, 3 do e.house:Click() end
  ok(e.house:GetText() == "At Shared", e.house:GetText())
  e.house:Click()
  ok(e.house:GetText() == "At any house", "prices aren't added up, so that isn't offered")
  e.ok:Click()
  everything()
  w.add:Click()
  pick("Spread in coin...")
  ok(not e.house:IsShown(), "a spread is between houses, so no house to pick")
  e.from:SetText("5s")
  e.ok:Click()
  w.add:Click()
  pick("Spread in percent...")
  e.to:SetText("60%")
  e.ok:Click()
  ok(chips() == "Spread >= 5s | Spread <= 60%", chips())
  w.add:Click()
  pick("Spread in percent...")
  e.from:SetText("half")
  e.ok:Click()
  ok(e.error:GetText():find("number"), e.error:GetText())
''',
"a set of filters can be saved under a name and brought back": r'''
  login(seed(MARKET))
  cmd("")
  local w = TuppenceWindow
  cmd("filter qty<500 -herb")
  w.saved:Click()
  ok(menu() == "Saved filters\nSave these as...", menu())
  pick("Save these as...")
  ok(TuppencePrompt:IsShown(), "asks for a name")
  TuppencePrompt.ok:Click()
  ok(TuppencePrompt:IsShown() and TuppencePrompt.error:GetText():find("name"), "it needs one: " .. TuppencePrompt.error:GetText())
  TuppencePrompt.box:Enter("Flip candidates")
  ok(not TuppencePrompt:IsShown() and #TuppenceDB.sets == 1, "saved")
  chip("Qty < 500"):Click()
  ok(chips():find("not Qty < 500", 1, true), chips())
  everything()
  cmd("filter rare")
  w.saved:Click()
  ok(menu() == "Saved filters\nFlip candidates\nSave these as...\nDelete Flip candidates", menu())
  pick("Flip candidates")
  ok(chips() == "Two houses or more | Qty < 500 | not Herb", "brought back in place of what was there: " .. chips())
  chip("not Herb").x:Click()
  ok(#TuppenceDB.sets[1].filters == 3, "changing the filters in use leaves the saved ones alone")
  w.saved:Click()
  pick("Save these as...")
  TuppencePrompt.box:Enter("flip candidates")
  ok(#TuppenceDB.sets == 1 and #TuppenceDB.sets[1].filters == 2, "the same name again takes its place")
  login(TuppenceDB)
  cmd("")
  everything()
  TuppenceWindow.saved:Click()
  pick("flip candidates")
  ok(chips() == "Two houses or more | Qty < 500", "kept over a reload: " .. chips())
  TuppenceWindow.saved:Click()
  pick("Delete flip candidates")
  ok(#TuppenceDB.sets == 0, "deleted")
  TuppenceWindow.saved:Click()
  ok(menu() == "Saved filters\nSave these as...", menu())
''',
"closing the window shuts its menus and forms": r'''
  login(seed(MARKET))
  cmd("")
  TuppenceWindow.add:Click()
  pick("Price...")
  TuppenceWindow.saved:Click()
  ok(TuppenceMenu:IsShown() and TuppenceEditor:IsShown(), "both up")
  cmd("")
  ok(not TuppenceMenu:IsShown() and not TuppenceEditor:IsShown(), "both gone with the window")
''',

# ---- 0.2.0: favourites, the watch list and groups ----
"a row's star makes the item a favourite": r'''
  login(seed(MARKET))
  cmd("")
  local row = rowOf("Runecloth")
  ok(row.star.on == false and row.eye.on == false, "off to start")
  row.star:Click()
  ok(rowOf("Runecloth").star.on == true and TuppenceDB.fav[14047] == true, "on, and saved")
  ok(rowOf("Dreamfoil").star.on == false, "only that one")
  sideRow("Favourites"):Click()
  ok(chips() == "Two houses or more | Favourites" and names() == "Runecloth", chips() .. " / " .. names())
  chip("Favourites"):Click()
  ok(names() == "Dreamfoil, Thorium Bar", "everything but the favourites: " .. names())
  chip("not Favourites"):Click()
  rowOf("Runecloth").star:Click()
  ok(names() == "" and TuppenceDB.fav[14047] == nil, "taken off, it leaves the list")
''',
"a row's circle puts the item on the watch list": r'''
  login(seed(MARKET))
  cmd("")
  rowOf("Thorium Bar").eye:Click()
  ok(rowOf("Thorium Bar").eye.on == true and TuppenceDB.watch[12359] == true and next(TuppenceDB.fav) == nil, "watched, not a favourite")
  sideRow("Watch list"):Click()
  ok(names() == "Thorium Bar", names())
  sideRow("Favourites"):Click()
  ok(chips() == "Two houses or more | Favourites" and names() == "", "a click on another list takes its place: " .. chips())
  sideRow("Watch list"):Click(nil, "ctrl")
  ok(names() == "Thorium Bar", "with Ctrl, either list: " .. names())
''',
"/tuppence fav and watch take a linked item": r'''
  login(seed(MARKET))
  local o = cmd("fav " .. link(14047))
  ok(o:find("Runecloth") and o:find("favourite") and TuppenceDB.fav[14047] == true, o)
  o = cmd("fav " .. link(14047))
  ok(o:find("no longer") and TuppenceDB.fav[14047] == nil, o)
  o = cmd("watch " .. link(9778, 845))
  ok(o:find("Bandit Buckler of the Bear") and TuppenceDB.watch["9778:845"] == true, "a suffixed item is its own: " .. o)
  ok(cmd("watch 12359"):find("Thorium Bar") and TuppenceDB.watch[12359] == true, "a number will do")
  ok(cmd("fav"):find("shift%-click") and cmd("watch banana"):find("shift%-click"), "says what it needs")
  cmd("")
  cmd("filter fav")
  ok(chips() == "Two houses or more | Favourites", chips())
  cmd("filter -watched")
  ok(chips() == "Two houses or more | Favourites | not Watch list", chips())
''',
"groups are made, filled and deleted with /tuppence group": r'''
  login(seed(MARKET))
  local o = cmd("group Alchemy mats")
  ok(o:find("Alchemy mats") and #TuppenceDB.groups == 1, o)
  o = cmd("group alchemy MATS " .. link(13463))
  ok(o:find("Dreamfoil") and o:find("Alchemy mats") and TuppenceDB.groups[1].items[13463] == true, "any case finds it: " .. o)
  o = cmd("group Bars " .. link(12359))
  ok(#TuppenceDB.groups == 2 and TuppenceDB.groups[2].items[12359] == true, "a new group is made for the item: " .. o)
  o = cmd("groups")
  ok(o:find("Alchemy mats: 1 item") and o:find("Bars: 1 item"), o)
  o = cmd("group Alchemy mats " .. link(13463))
  ok(o:find("no longer") and TuppenceDB.groups[1].items[13463] == nil, "again takes it off: " .. o)
  ok(cmd("group"):find("name") and cmd("ungroup Nobody"):find("no group"), "says what it needs")
  ok(cmd("group " .. string.rep("x", 31)):find("30") and #TuppenceDB.groups == 2, "a name can't be too long")
  ok(cmd("group Odd|name"):find("quotes") and cmd('group "Quoted"'):find("quotes") and #TuppenceDB.groups == 2, "nor have a | or quotes in it")
  cmd("")
  ok(side():find("My groups\n   Alchemy mats\n   Bars\n   + New group", 1, true), side())
  sideRow("Bars"):Click()
  ok(chips() == "Two houses or more | Bars" and names() == "Thorium Bar", chips() .. " / " .. names())
  o = cmd("ungroup bars")
  ok(o:find("Bars") and #TuppenceDB.groups == 1 and chips() == "Two houses or more", "its filter goes with it: " .. chips())
  ok(cmd("groups"):find("Alchemy mats: no items"), cmd("groups"))
  login({})
  ok(cmd("groups"):find("no groups"), cmd("groups"))
''',
"a group is a filter by its name": r'''
  login(seed(MARKET))
  cmd("group Alchemy mats " .. link(13463))
  cmd("group Rare " .. link(14047))
  cmd("")
  cmd("filter alchemymats")
  ok(chips() == "Two houses or more | Alchemy mats" and names() == "Dreamfoil", chips() .. " / " .. names())
  everything()
  cmd('filter -group:"alchemy mats"')
  ok(chips() == "not Alchemy mats" and not names():find("Dreamfoil"), chips())
  everything()
  cmd("filter rare")
  ok(chips() == "Rare", "a quality word stays a quality")
  everything()
  cmd("filter group:rare")
  ok(names() == "Runecloth", "and group: reaches the group of that name: " .. names())
''',
"+ New group asks for a name": r'''
  login(seed(MARKET))
  cmd("")
  sideRow("+ New group"):Click()
  local p = TuppencePrompt
  ok(p:IsShown(), "asks")
  p.box:Enter("  ")
  ok(p:IsShown() and p.error:GetText():find("name"), p.error:GetText())
  p.box:Enter("Herbs")
  ok(not p:IsShown() and TuppenceDB.groups[1].name == "Herbs" and side():find("   Herbs\n", 1, true), side())
  sideRow("+ New group"):Click()
  ok(p.box:GetText() == "" and p.error:GetText() == "", "a fresh form")
  p.box:Enter("herbs")
  ok(p:IsShown() and p.error:GetText():find("already"), p.error:GetText())
''',
"a right-click on a row has its lists and groups": r'''
  login(seed(MARKET))
  cmd("group Herbs")
  cmd("")
  rowOf("Dreamfoil"):Click("RightButton")
  ok(menu() == "Dreamfoil\nFavourite\nWatch\nGroups\nAdd to Herbs\nNew group with this...", menu())
  pick("Add to Herbs")
  ok(TuppenceDB.groups[1].items[13463] == true, "added")
  rowOf("Dreamfoil"):Click("RightButton")
  pick("Favourite")
  rowOf("Dreamfoil"):Click("RightButton")
  pick("Watch")
  ok(rowOf("Dreamfoil").star.on and rowOf("Dreamfoil").eye.on, "both marks")
  rowOf("Dreamfoil"):Click("RightButton")
  ok(menu() == "Dreamfoil\nNo longer a favourite\nStop watching\nGroups\nTake off Herbs\nNew group with this...", menu())
  pick("Take off Herbs")
  ok(TuppenceDB.groups[1].items[13463] == nil, "taken off")
  rowOf("Runecloth"):Click("RightButton")
  pick("New group with this...")
  TuppencePrompt.box:Enter("Cloth to flip")
  ok(TuppenceDB.groups[2].name == "Cloth to flip" and TuppenceDB.groups[2].items[14047] == true, "made with the item in it")
  rowOf("Runecloth"):Click()
  ok(menu() == "", "a left click opens nothing")
''',
"a right-click on a group deletes it": r'''
  login(seed(MARKET))
  cmd("group Herbs " .. link(13463))
  cmd("")
  sideRow("Herbs"):Click("RightButton")
  ok(menu() == "Herbs\nDelete this group", menu())
  pick("Delete this group")
  ok(#TuppenceDB.groups == 0 and not side():find("Herbs", 1, true), side())
''',
"after a scan, chat says which watched prices changed at that house": r'''
  login(seed({ H = { [14047] = 420, [12359] = 6100, [2589] = 20, ago = 3600 }, A = { [13463] = 4500, ago = 3600 } }))
  for _, id in ipairs({ 14047, 12359, 2589, 13463, 4338 }) do cmd("watch " .. id) end
  openAH("org", { lot(14047, 1, 390), lot(2589, 1, 20), lot(13463, 1, 3000) })
  local o = scan()
  o = printed()
  ok(o:find("watch list, Horde: 3 prices changed", 1, true), o)
  ok(o:find("Runecloth: 4s 20c to 3s 90c (-7%)", 1, true), o)
  ok(o:find("Thorium Bar: no longer on sale (it was 61s)", 1, true), o)
  ok(o:find("Dreamfoil: on sale now, at 30s", 1, true), "its Alliance price is another house's business: " .. o)
  ok(not o:find("Linen Cloth", 1, true) and not o:find("Mageweave", 1, true), "an unchanged price and an item never there aren't said: " .. o)
  out = {}
  scan()
  ok(printed():find("watch list: nothing changed at the Horde house", 1, true), printed())
''',
"the watch report says nothing for a house's first scan, or an empty list": r'''
  login(seed({ A = { [14047] = 375 } }))
  cmd("watch 14047")
  openAH("org", { lot(14047, 1, 390) })
  scan()
  ok(not printed():find("watch list", 1, true), "nothing to compare with: " .. printed())
  ok(printed():find("scan done", 1, true) and not printed():find("went wrong", 1, true), printed())
  cmd("watch 14047")
  auctions = { lot(14047, 1, 100) }
  allAt = 0
  out = {}
  scan()
  ok(not printed():find("watch list", 1, true), "and nothing is watched now: " .. printed())
''',
"a long watch report stops at ten lines": r'''
  local h, lots = {}, {}
  for i = 1, 14 do
    item(7000 + i, format("Watched %02d", i))
    h[7000 + i] = 100
    lots[i] = lot(7000 + i, 1, 200)
  end
  login(seed({ H = h }))
  for i = 1, 14 do cmd("watch " .. (7000 + i)) end
  openAH("org", lots)
  scan()
  local o = printed()
  ok(o:find("14 prices changed", 1, true) and o:find("Watched 01: 1s to 2s (+100%)", 1, true), o)
  ok(o:find("Watched 10", 1, true) and not o:find("Watched 11", 1, true) and o:find("and 4 more", 1, true), o)
''',
"the list on the left scrolls when it is long": r'''
  CLASSES[20] = { "Zoo", {} }
  local h, a = {}, {}
  for i = 1, 30 do
    CLASSES[20][2][i] = format("Beast %02d", i)
    item(5000 + i, "Animal " .. i, 1, true, 20, i)
    h[5000 + i], a[5000 + i] = 100, 200
  end
  login(seed({ H = h, A = a }))
  cmd("")
  sideRow("Zoo"):Click()
  local s = TuppenceWindow.side
  ok(side():find("Beast 01", 1, true) and not side():find("Beast 30", 1, true), "a windowful")
  s.frame:Wheel(-1)
  ok(not side():find("Everything", 1, true), "moved down")
  for _ = 1, 20 do s.frame:Wheel(-1) end
  ok(side():find("Beast 30", 1, true), "to the end, and no further: " .. side())
  s.bar:SetValue(0)
  ok(side():find("Everything", 1, true), "and its bar moves it too")
''',

# ---- 0.2.0: help ----
"/tuppence help filters lists the filter words": r'''
  login(nil)
  local o = cmd("help filters")
  ok(o:find("https://tuppence.wispy-nook.casa/docs/filters/ ", 1, true), "where the examples are: " .. o)
  ok(o:find("net, age and fresh work on the website only", 1, true), "the website's own words are marked: " .. o)
  for _, l in ipairs(out) do ok(#l <= 255, "fits a chat line: " .. l) end
  for _, w in ipairs({ "qty<500", "price<", "spread>", "25%", "@horde", "@all", "rare", "houses>=2", "fav", "watch", "herb", "armor/cloth", "-herb", "not " }) do
    ok(o:find(w, 1, true), "help filters has " .. w .. ": " .. o)
  end
  for line in (o .. "\n"):gmatch("(.-)\n") do ok(#line <= 255, "a chat line fits: " .. #line) end
  o = cmd("help")
  for _, w in ipairs({ "filter", "fav", "watch", "group", "ungroup", "groups", "help filters" }) do
    ok(o:find("/tuppence " .. w, 1, true), "help lists " .. w .. ": " .. o)
  end
  for line in (o .. "\n"):gmatch("(.-)\n") do ok(#line <= 255, "a chat line fits: " .. #line) end
''',

# ---- commands and settings ----
"/tuppence help lists every command, and an unknown word says so": r'''
  login(nil)
  local o = cmd("help")
  for _, w in ipairs({ "scan", "stop", "market", "status", "old", "forget", "minimap", "settings", "debug" }) do
    ok(o:find("/tuppence " .. w, 1, true), "help lists " .. w .. ": " .. o)
  end
  ok(o:find("Options > AddOns > Tuppence", 1, true), o)
  o = cmd("banana")
  ok(o:find("banana") and o:find("/tuppence help"), o)
  ok(SLASH_TUPPENCE1 == "/tuppence" and SLASH_TUPPENCE2 == "/tup", "both commands")
''',
"/tuppence status says what has been scanned": r'''
  login(seed(THREE))
  local o = cmd("status")
  ok(o:find("Horde: 3 items, scanned 2 hours ago") and o:find("Alliance: 2 items, scanned yesterday") and o:find("Shared: 1 item, scanned 6 days ago"), o)
  login(nil)
  o = cmd("status")
  ok(o:find("Horde: not scanned") and o:find("Shared: not scanned"), o)
''',
"/tuppence forget drops one house's prices, or all of them": r'''
  login(seed(THREE))
  local o = cmd("forget alliance")
  ok(o:find("Alliance"), o)
  ok(realm().A == nil and price("H", 14047) == 420 and price("S", 14047) == 900, "only Alliance")
  ok(cmd("forget"):find("horde") and cmd("forget banana"):find("all"), "says the choices")
  cmd("forget all")
  ok(realm().H == nil and realm().S == nil, "all gone")
  ok(hoverItem(14047) == "", "and off the tooltip")
''',
"there is a settings page, and /tuppence settings opens it": r'''
  login(nil)
  ok(#categories == 1 and categories[1].name == "Tuppence", "one settings page")
  cmd("settings")
  ok(opened == 77, "opened")
  opened, fighting = nil, true
  local o = cmd("settings")
  ok(opened == nil and o:find("fight"), "not in a fight: " .. o)
''',
"the settings page has the number of days": r'''
  login(seed(THREE))
  panel():Show()
  ok(panel().days:GetText() == "3", panel().days:GetText())
  panel().days:Enter("1")
  ok(TuppenceDB.oldDays == 1, "set")
  hoverItem(14047)
  ok(GameTooltip.lines[5]:find("^|cff808080Alliance"), "and used")
  panel().days:Enter("banana")
  ok(TuppenceDB.oldDays == 1 and panel().days:GetText() == "1", "nonsense is put back")
  cmd("old 7")
  panel():Show()
  ok(panel().days:GetText() == "7", "the command and the box agree")
''',
"the Debug messages box does what /tuppence debug does": r'''
  login(nil)
  panel():Show()
  ok(panel().debug.checked == false and TuppenceDB.debug == false, "off to start")
  out = {}
  openAH("org", {})
  ok(printed() == "", "nothing is printed with debug off: " .. printed())
  closeAH()
  out = {}
  panel().debug:Click()
  ok(printed():find("debug on") and TuppenceDB.debug == true, printed())
  out = {}
  openAH("org", {})
  ok(printed():find("Orgrimmar"), "debug lines are printed")
  ok(cmd("debug"):find("debug off") and panel().debug.checked == false and TuppenceDB.debug == false, "the command switches it off and unticks the box")
  ok(cmd("debug"):find("debug on") and panel().debug.checked == true, "and on again")
''',
"debug stays on after a reload, and login says so in one line": r'''
  out = {}
  login(nil)
  ok(#out == 0, "nothing is said at login with debug off")
  cmd("debug")
  out = {}
  login(TuppenceDB)
  ok(#out == 1 and out[1]:find("debug is on", 1, true) and out[1]:find("/tuppence debug", 1, true), table.concat(out, "\n"))
  cmd("debug")
  out = {}
  login(TuppenceDB)
  ok(#out == 0 and TuppenceDB.debug == false, "and it stays off")
  login({ debug = "yes" })
  ok(TuppenceDB.debug == false, "a value that isn't on or off counts as off")
''',
"a game that refuses the settings page still gets the addon": r'''
  local real = Settings
  Settings = { RegisterCanvasLayoutCategory = function() error("no pages today") end }
  login(seed(THREE))
  ok(hoverItem(14047) ~= "", "tooltips work")
  local o = cmd("debug")
  ok(o:find("debug on") and o:find("settings page") and o:find("no pages today"), o)
  ok(cmd("settings"):find("no settings page"), cmd("settings"))
  Settings = nil
  login(seed(THREE))
  ok(cmd("") == "" and TuppenceWindow:IsShown(), "and the window opens without a settings window at all")
  Settings = real
''',

# ---- 0.3.0: the minimap button ----
"the minimap button opens and closes the price window, and a right-click opens the settings": r'''
  login(seed(THREE))
  local b = TuppenceMinimapButton
  ok(b and b:IsShown() and b.parent == Minimap, "no button on the minimap")
  local at = b.points[1]
  ok(#b.points == 1 and at[2] == Minimap and math.abs(math.sqrt(at[4] * at[4] + at[5] * at[5]) - 75) < 1, "on the minimap's edge")
  b:Click()
  ok(TuppenceWindow:IsShown(), "a left-click opens the window")
  b:Click()
  ok(not TuppenceWindow:IsShown(), "and another closes it")
  b:Click("RightButton")
  ok(opened == 77 and not TuppenceWindow:IsShown(), "a right-click opens the settings")
  opened, fighting = nil, true
  out = {}
  b:Click("RightButton")
  ok(opened == nil and printed():find("fight"), "but not in a fight: " .. printed())
''',
"the minimap button's tooltip says when each house was scanned": r'''
  login(seed({ H = { [14047] = 420, ago = 7200 }, S = { [14047] = 900, ago = 86400 * 5 } }))
  local words = tip(TuppenceMinimapButton)
  ok(words:find("Tuppence | Horde: scanned 2 hours ago | Alliance: not scanned yet | Shared: scanned 5 days ago | Left-click", 1, true) == 1, words)
  ok(words:find("Left-click", 1, true) and words:find("Right-click", 1, true) and words:find("Drag", 1, true), words)
  ok(GameTooltip.shown, "the tooltip is up")
  TuppenceMinimapButton.scripts.OnLeave(TuppenceMinimapButton)
  ok(not GameTooltip.shown, "and gone when the mouse leaves")
''',
"the minimap button can be hidden, from the settings page or with /tuppence minimap": r'''
  login(nil)
  panel():Show()
  ok(panel().minimap:GetChecked() == true, "the box is ticked to start")
  panel().minimap:Click()
  ok(not TuppenceMinimapButton:IsShown() and TuppenceDB.minimap.hide == true, "hidden and saved")
  login(TuppenceDB)
  ok(not TuppenceMinimapButton:IsShown(), "still hidden after a reload")
  panel():Show()
  ok(panel().minimap:GetChecked() == false, "and the box says so")
  panel().minimap:Click()
  ok(TuppenceMinimapButton:IsShown() and TuppenceDB.minimap.hide == false, "the box brings it back")
  ok(cmd("minimap") == "Tuppence: the minimap button is hidden. /tuppence minimap brings it back." and not TuppenceMinimapButton:IsShown(), "the command hides it")
  ok(panel().minimap:GetChecked() == false, "and the box follows the command")
  ok(cmd("minimap") == "Tuppence: the minimap button is showing." and TuppenceMinimapButton:IsShown() and panel().minimap:GetChecked() == true, "and shows it again")
''',
"the minimap button is dragged round the minimap and stays there": r'''
  login(nil)
  local b = TuppenceMinimapButton
  b.scripts.OnDragStart(b)
  cursorX, cursorY = 100, 300       -- straight above the minimap's middle
  b.scripts.OnUpdate(b)
  b.scripts.OnDragStop(b)
  local at = b.points[1]
  ok(#b.points == 1 and math.abs(at[4]) < 1 and math.abs(at[5] - 75) < 1, "at the top: " .. at[4] .. ", " .. at[5])
  ok(b.scripts.OnUpdate == nil, "it stops following the mouse")
  ok(math.abs(TuppenceDB.minimap.angle - 90) < 1, "saved: " .. TuppenceDB.minimap.angle)
  login(TuppenceDB)
  ok(math.abs(TuppenceMinimapButton.points[1][5] - 75) < 1, "and it comes back there")
''',
"the minimap button's saved place is put right": r'''
  login(nil)
  ok(TuppenceDB.minimap.hide == false and TuppenceDB.minimap.angle == 150 and TuppenceMinimapButton:IsShown(), "fresh: showing, at the upper left")
  login({ minimap = 5 })
  ok(TuppenceDB.minimap.hide == false and TuppenceDB.minimap.angle == 150, "nonsense is put right")
  login({ minimap = { hide = "yes", angle = "up" } })
  ok(TuppenceDB.minimap.hide == false and TuppenceDB.minimap.angle == 150, "and so are its parts")
  login({ minimap = { hide = true, angle = 10 } })
  ok(TuppenceDB.minimap.hide == true and TuppenceDB.minimap.angle == 10 and not TuppenceMinimapButton:IsShown(), "what was saved is kept")
''',
"without a minimap everything else still works": r'''
  getmetatable(_G).__index.Minimap = nil   -- the game's own global: taken away behind the guard
  login(seed(THREE))
  ok(TuppenceMinimapButton == nil, "no button")
  panel():Show()
  ok(panel().minimap:GetChecked() == true, "the box still shows what is saved")
  ok(cmd("minimap") == "Tuppence: there is no minimap here to put a button on.", "what the command says")
  ok(hoverItem(14047) ~= "", "tooltips work")
  ok(cmd("") == "" and TuppenceWindow:IsShown(), "and the window opens")
''',
"a minimap that won't take the button doesn't stop the addon, and debug says why": r'''
  function Minimap:GetWidth() error("no room") end
  out = {}
  login(seed(THREE))
  ok(hoverItem(14047) ~= "", "tooltips work")
  ok(cmd("") == "" and TuppenceWindow:IsShown(), "the window opens")
  local saved = TuppenceDB
  saved.debug = true
  out = {}
  login(saved)
  ok(printed():find("no minimap button", 1, true) and printed():find("no room", 1, true), printed())
''',
# ---- 0.3.1: coin pictures, and a heading on the tooltip ----
"the tooltip's lines come under a blank line and Tuppence's name": r'''
  login(seed(THREE))
  hoverItem(14047)
  local l = GameTooltip.lines
  ok(#l == 6 and l[2] == " ", "a blank line first, to stand apart from what is above: " .. tostring(l[2]))
  ok(l[3] == "|cffe6b422Tuppence|r  |cff808080lowest buyout each|r", l[3])
  ok(plain(l[4]):find("^Horde") and plain(l[5]):find("^Alliance") and plain(l[6]):find("^Shared"), tipOf(GameTooltip))
  hoverItem(4338)
  ok(#GameTooltip.lines == 1, "an item without a price gets no heading either: " .. tipOf(GameTooltip))
  hoverItem(12359)
  ok(#GameTooltip.lines == 5 and GameTooltip.lines[3]:find("Tuppence", 1, true) and not GameTooltip.lines[5]:find("Tuppence", 1, true),
     "one heading, however many houses: " .. tipOf(GameTooltip))
  showItem(ItemRefTooltip, link(12359))
  ok(tipOf(ItemRefTooltip):find(HEAD, 1, true) == 1, "a link in chat has it too: " .. tipOf(ItemRefTooltip))
  panel():Show()
  panel().tip:Click()
  ok(hoverItem(14047) == "", "and none with the lines switched off")
''',
"a tooltip's prices are written with the game's coin pictures": r'''
  login(seed({ H = { [2589] = 12345678, ago = 30 }, A = { [2589] = 10000, ago = 5 * 60 }, S = { [2589] = 5, ago = 3600 } }))
  hoverItem(2589)
  local l = GameTooltip.lines
  ok(l[4] == "|cffff5040Horde|r  1,234" .. COIN.g .. " 56" .. COIN.s .. " 78" .. COIN.c .. "  |cff808080(just now)|r", l[4])
  ok(l[5]:find("  1" .. COIN.g .. "  |cff808080", 1, true), "no silver or copper to show: " .. l[5])
  ok(l[6]:find("  5" .. COIN.c .. "  |cff808080", 1, true), l[6])
  for i = 4, 6 do
    ok(not l[i]:find("%d[gsc]|r") and not l[i]:find("%d[gsc] "), "no coin letters: " .. l[i])
  end
''',
"the price window's prices and spread have coin pictures": r'''
  login(seed(THREE))
  cmd("")
  local row = TuppenceWindow.table.rows[1]
  ok(plain(row.name:GetText()) == "Runecloth", plain(row.name:GetText()))
  ok(row.H:GetText() == "4" .. COIN.s .. " 20" .. COIN.c, row.H:GetText())
  ok(row.S:GetText() == "9" .. COIN.s, row.S:GetText())
  ok(row.spread:GetText() == "5" .. COIN.s .. " 25" .. COIN.c, row.spread:GetText())
''',
"a filter's chip and the watch report have coin pictures": r'''
  login(seed({ H = { [14047] = 420, ago = 3600 } }))
  cmd("")
  cmd("filter price>1g50s")
  local label
  for _, c in ipairs(TuppenceWindow.chips) do if c:IsShown() then label = c.label:GetText() end end
  ok(label == "Price > 1" .. COIN.g .. " 50" .. COIN.s, tostring(label))
  cmd("filter clear")
  cmd("watch 14047")
  openAH("org", { lot(14047, 1, 390) })
  scan()
  local raw = table.concat(out, "\n")
  ok(raw:find("4" .. COIN.s .. " 20" .. COIN.c .. " to 3" .. COIN.s .. " 90" .. COIN.c, 1, true), raw)
''',
"a price is asked of the game as a whole number of copper": r'''
  -- GetMoneyString in the mock refuses anything that isn't a whole number.
  login(seed({ H = { [2589] = 20.4, ago = 3600 }, A = { [2589] = 35, ago = 3600 } }))
  moneyAsked = {}
  cmd("")
  ok(#moneyAsked > 0, "the window asked")
  ok(plain(TuppenceWindow.table.rows[1].H:GetText()) == "20c", plain(TuppenceWindow.table.rows[1].H:GetText()))
''',
"with the game's colourblind setting, the coins are letters as the game writes them": r'''
  colourblind = true
  login(seed(THREE))
  ok(hoverItem(14047) == HEAD .. "Horde  4s 20c  (2 hours ago)\nAlliance  3s 75c  (yesterday)\nShared  9s  (6 days ago)", tipOf(GameTooltip))
  ok(not GameTooltip.lines[4]:find("|T", 1, true), GameTooltip.lines[4])
''',
"a game without its money text, or one that fails, gets coin letters": r'''
  GetMoneyString = nil
  login(seed({ H = { [2589] = 12345678, ago = 30 }, S = { [2589] = 905, ago = 6 * 86400 } }))
  hoverItem(2589)
  local l = GameTooltip.lines
  ok(l[4] == "|cffff5040Horde|r  1,234|cffffd700g|r 56|cffc7c7cfs|r 78|cffeda55fc|r  |cff808080(just now)|r", l[4])
  ok(l[5] == "|cff808080Shared|r  |cff8080809s 5c  (6 days ago)|r", "grey all through: " .. l[5])
  cmd("")
  ok(TuppenceWindow.table.rows[1].H:GetText() == "1,234g 56s 78c", TuppenceWindow.table.rows[1].H:GetText())
  ok(TuppenceWindow.table.rows[1].spread:GetText() == "1,234g 47s 73c", TuppenceWindow.table.rows[1].spread:GetText())
  function GetMoneyString() error("not today") end
  ok(hoverItem(2589):find("Horde  1,234g 56s 78c", 1, true), tipOf(GameTooltip))
  function GetMoneyString() return 42 end
  ok(hoverItem(2589):find("Horde  1,234g 56s 78c", 1, true), "an answer that isn't text: " .. tipOf(GameTooltip))
''',
# ---- 0.3.3: the window keeps its list instead of making it again ----
"scrolling, starring, filters and the search box don't sort the items again": r'''
  login(many(60))
  TuppenceDB.window.filters = {}
  cmd("")
  local w = TuppenceWindow
  ok(itemSorts > 0, "sorted when first shown")
  local first = plain(w.table.rows[1].name:GetText())
  itemSorts = 0
  w.table.frame:Wheel(-1)
  ok(plain(w.table.rows[1].name:GetText()) ~= first, "scrolled: " .. plain(w.table.rows[1].name:GetText()))
  w.table.frame:Wheel(1)
  w.table.rows[1].star:Click()
  w.table.rows[2].eye:Click()
  cmd("filter houses>=2")
  ok(names():find("^Thing 003, Thing 006, Thing 009"), "filtered, in the same order: " .. names())
  cmd("filter clear")
  w.search:SetText("thing 01"); w.search:RunHooks("OnTextChanged")
  ok(names() == "Thing 012, Thing 015, Thing 018, Thing 010, Thing 011, Thing 013, Thing 014, Thing 016, Thing 017, Thing 019", names())
  w.search:SetText(""); w.search:RunHooks("OnTextChanged")
  cmd("fav 50001")
  cmd("old 5")
  ok(itemSorts == 0, "none of that sorted the items again: " .. itemSorts)
  ok(plain(w.table.rows[1].name:GetText()) == first and w.table.rows[1].star.on == true, "and the list is as it was, with its star")
''',
"a heading sorts the items once, and an order already made is kept": r'''
  login(many(60))
  TuppenceDB.window.filters = {}
  cmd("")
  local w = TuppenceWindow
  itemSorts = 0
  w.table.headers.H:Click()
  local once = itemSorts
  ok(once >= 1 and plain(w.table.rows[1].name:GetText()) == "Thing 001", once .. " " .. plain(w.table.rows[1].name:GetText()))
  w.table.headers.H:Click()
  local twice = itemSorts
  ok(twice > once and plain(w.table.rows[1].name:GetText()) == "Thing 060", "the other way round is its own order")
  w.table.headers.H:Click()
  w.table.headers.H:Click()
  w.table.headers.name:Click()
  local third = itemSorts
  w.table.headers.H:Click()
  ok(itemSorts == third and plain(w.table.rows[1].name:GetText()) == "Thing 001", "an order made before isn't made again: " .. itemSorts .. " " .. third)
  cmd(""); cmd("")
  ok(itemSorts == third and plain(w.table.rows[1].name:GetText()) == "Thing 001", "nor by shutting and opening the window")
''',
"the list is made again only when the prices change": r'''
  login(many(60))
  TuppenceDB.window.filters = {}
  cmd("")
  local w = TuppenceWindow
  local rec = w.table.rows[1].item
  cmd(""); cmd("")
  cmd("filter houses>=2"); cmd("filter clear")
  w.table.headers.H:Click(); w.table.headers.spread:Click()
  ok(w.table.rows[1].item == rec, "the same list after opening, filtering and sorting")
  openAH("org", { lot(50060, 1, 77) })
  scan()
  ok(names():find("^Thing 060, Thing 003, Thing 006") and rows():find("Thing 060 | 77c | 60s 50c", 1, true), "a scan's prices show at once: " .. rows())
  ok(w.table.rows[1].item ~= rec, "from a list made anew")
  cmd("forget horde")
  ok(names():find("^Thing 003, Thing 006, Thing 009") and rows():find("Thing 060 | - | 60s 50c", 1, true) == nil and #w.table.items == 20,
     "forgetting a house shows at once: " .. names())
  ok(not rows():find("77c", 1, true), rows())
''',
"a name that arrives late goes onto its row, and the list isn't made again": r'''
  item(7777, "Mystery Meat", 3, false)
  local saved = many(60)
  saved.realms["era|Whitemane"].H.p[7777] = 5
  login(saved)
  TuppenceDB.window.filters = {}
  cmd("")
  local w = TuppenceWindow
  w.table.headers.H:Click()
  local row = w.table.rows[1]
  local rec = row.item
  ok(plain(row.name:GetText()) == "Item 7777", plain(row.name:GetText()))
  itemSorts = 0
  advance(1.5)
  ok(plain(row.name:GetText()) == "Mystery Meat", "named on its row: " .. plain(row.name:GetText()))
  ok(row.item == rec and itemSorts == 0, "the same list, and nothing sorted: " .. itemSorts)
  ok(row.name.color[1] == ITEM_QUALITY_COLORS[3].r and row.name.color[3] == ITEM_QUALITY_COLORS[3].b, "in its quality's colour")
  w.search:SetText("mystery"); w.search:RunHooks("OnTextChanged")
  ok(names() == "Mystery Meat", "and it is found by its name: " .. names())
''',
"sorted by name, late names fall into place once they have stopped arriving": r'''
  item(7777, "Aardvark Steak", 1, false)
  item(7778, "Zebra Chop", 1, false)
  local saved = many(20)
  saved.realms["era|Whitemane"].H.p[7777] = 5
  saved.realms["era|Whitemane"].H.p[7778] = 6
  login(saved)
  TuppenceDB.window.filters = {}
  cmd("")
  local w = TuppenceWindow
  w.table.headers.name:Click()
  ok(names():find("^Item 7777, Item 7778, Thing 001"), names())
  itemSorts = 0
  advance(1.5)
  ok(names():find("^Aardvark Steak, Zebra Chop, Thing 001") and itemSorts == 0, "named where they stand at first: " .. names())
  advance(5)
  ok(names():find("^Aardvark Steak, Thing 001") and not names():find("Zebra", 1, true), "then put in order: " .. names())
  ok(itemSorts >= 1 and itemSorts <= 2, "by sorting once: " .. itemSorts)
  w.search:SetText("zebra"); w.search:RunHooks("OnTextChanged")
  ok(names() == "Zebra Chop", names())
''',
"a row's coins are asked of the game once, not on every scroll": r'''
  login(many(60))
  TuppenceDB.window.filters = {}
  cmd("")
  local w = TuppenceWindow
  w.table.headers.H:Click()
  ok(#moneyAsked > 0, "asked when first drawn")
  moneyAsked = {}
  w.table.frame:Wheel(-1)
  local down = #moneyAsked
  -- Three rows came into view. Thing 018 was drawn when the window opened (sorted by spread), so it isn't asked about.
  ok(down == 2, "only the rows not drawn before: " .. down)
  w.table.frame:Wheel(1)
  w.table.frame:Wheel(-1)
  w.table.rows[1].star:Click()
  cmd("filter houses>=1")
  ok(#moneyAsked == down, "rows drawn before aren't asked about again: " .. #moneyAsked)
  ok(rows():find("Thing 004 | 4s | - | - |  | ", 1, true), rows())
  -- The game's colourblind setting changes how money is written: opening the window asks afresh.
  colourblind = true
  cmd(""); cmd("")
  ok(#moneyAsked > down and not w.table.rows[1].H:GetText():find("|T", 1, true), w.table.rows[1].H:GetText())
''',
"the list on the left is put together when something changes, not when it scrolls": r'''
  login(seed(THREE))
  cmd("")
  local w = TuppenceWindow
  local before = side()
  sorts = 0
  w.side.frame:Wheel(-1)
  w.side.frame:Wheel(1)
  ok(sorts == 0 and side() == before, "scrolling sorts nothing: " .. sorts)
  cmd("group Herbs")
  ok(side():find("Herbs", 1, true), "a new group shows: " .. side())
  sideRow("Trade Goods"):Click()
  ok(side():find("Trade Goods <", 1, true), "and a pick is marked: " .. side())
  sideRow("Favourites"):Click()
  ok(side():find("Favourites <", 1, true) and not side():find("Watch list <", 1, true), "a list too: " .. side())
  openAH("org", { lot(13447, 1, 900) })
  scan()
  ok(side():find("Consumable", 1, true) and side():find("Trade Goods", 1, true), "a scan's new category shows: " .. side():gsub("\n", " / "))
''',
"a minute after the window is shut, the kept list is let go": r'''
  login(many(60))
  TuppenceDB.window.filters = {}
  cmd("")
  local w = TuppenceWindow
  local rec = w.table.rows[1].item
  cmd("")
  advance(40)
  cmd("")
  ok(w.table.rows[1].item == rec, "opened again within the minute: the same list")
  cmd("")
  advance(40)
  cmd("")
  ok(w.table.rows[1].item == rec, "the minute starts over each time it is shut")
  advance(120)
  ok(w.table.rows[1].item == rec, "and nothing is let go while the window is open")
  cmd("")
  advance(61)
  itemSorts = 0
  cmd("")
  ok(w.table.rows[1].item ~= rec and itemSorts > 0, "shut for a minute: made again when next opened")
  ok(names():find("^Thing 003, Thing 006, Thing 009"), "and the same to look at: " .. names())
''',
"items with the same value go by their item number": r'''
  login(seed({ H = { [14047] = 500, [2589] = 500, [12359] = 500, ["9778:845"] = 500, ["9778:589"] = 500, ago = 3600 } }))
  TuppenceDB.window.filters = {}
  cmd("")
  TuppenceWindow.table.headers.H:Click()
  ok(names() == "Linen Cloth, Bandit Buckler of the Monkey, Bandit Buckler of the Bear, Thorium Bar, Runecloth", names())
  TuppenceWindow.table.headers.H:Click()
  ok(names() == "Linen Cloth, Bandit Buckler of the Monkey, Bandit Buckler of the Bear, Thorium Bar, Runecloth", "either way round: " .. names())
  TuppenceWindow.table.headers.spread:Click()
  ok(names() == "Linen Cloth, Bandit Buckler of the Monkey, Bandit Buckler of the Bear, Thorium Bar, Runecloth", "and with nothing to sort by: " .. names())
''',
"a stream of late names is sorted once at its end, not every half second": r'''
  local saved = many(20)
  for i = 1, 1200 do
    item(70000 + i, string.format("Late %04d", 1201 - i), 1, false)
    saved.realms["era|Whitemane"].H.p[70000 + i] = 5
  end
  login(saved)
  TuppenceDB.window.filters = {}
  cmd("")
  TuppenceWindow.table.headers.name:Click()
  ok(names():find("^Item 70001, Item 70002"), names())
  itemSorts = 0
  advance(2)
  ok(names():find("Late 1", 1, true) and names():find("^Item 70001") and itemSorts == 0, "names show as they come, unsorted: " .. itemSorts .. " " .. names())
  advance(30)
  ok(names():find("^Late 0001, Late 0002, Late 0003"), "in order at the end: " .. names())
  ok(itemSorts == 1, "sorted once for the lot, though they took seconds to come: " .. itemSorts)
  -- Names that come later still are put in order too.
  item(7777, "Zebra Chop", 1, false)
  openAH("org", { lot(7777, 1, 500), lot(2589, 1, 30) })
  scan()         -- which takes long enough for the name to come and settle
  ok(names() == "Linen Cloth, Thing 003, Thing 006, Thing 009, Thing 012, Thing 015, Thing 018, Zebra Chop",
     "the next lot of names as well: " .. names())
''',
"the categories on the left are in the order of their names": r'''
  -- Numbered so that the order of the numbers is the reverse of the order of the names.
  local H = { ago = 3600 }
  for i = 1, 8 do
    CLASSES[20 + i] = { "Class " .. string.char(73 - i), { [0] = "Only" } }
    item(60000 + i, "Odd " .. i, 1, true, 20 + i, 0)
    H[60000 + i] = 100
  end
  CLASSES[40] = { "Zoo", {} }
  for i = 1, 8 do
    CLASSES[40][2][i] = "Kind " .. string.char(73 - i)
    item(61000 + i, "Beast " .. i, 1, true, 40, i)
    H[61000 + i] = 100
  end
  login(seed({ H = H }))
  cmd("")
  sideRow("Zoo"):Click("RightButton")
  local got = side():gsub(" <", "")
  local want = { "Everything", "Favourites", "Watch list", "My groups", "   + New group", "Categories" }
  for _, letter in ipairs({ "A", "B", "C", "D", "E", "F", "G", "H" }) do want[#want + 1] = "Class " .. letter end
  want[#want + 1] = "Zoo"
  for _, letter in ipairs({ "A", "B", "C", "D", "E", "F", "G", "H" }) do want[#want + 1] = "   Kind " .. letter end
  ok(got == table.concat(want, "\n"):sub(1, #got) and got:find("Kind A", 1, true), got)
''',
# ---- 0.4.0: the quick scan ----
"a quick scan of the watch list reads those items and leaves the rest": r"""
  login(seed(MARKET))
  cmd("watch 2589"); cmd("watch 13463")
  openAH("org", { lot(2589, 20, 500), lot(2589, 10, 240), lot(14047, 1, 999), lot(12359, 1, 1) })
  local o = cmd("scan watch")
  ok(o == "Tuppence: quick scan of the Horde auction house: Watch list. Keep its window open.", o)
  advance(30)
  ok(#queries == 2, #queries .. " searches")
  ok(queries[1].text == "Dreamfoil" and queries[2].text == "Linen Cloth", "one for each name, in the names' order")
  for _, q in ipairs(queries) do
    ok(q.sent and q.getAll == false and q.exact == true and q.filter == nil and q.page == 0, "the exact name, not the whole house")
  end
  ok(printed():find("Horde quick scan done, Watch list: 1 item on sale, 1 not.", 1, true), printed())
  ok(price("H", 2589) == 24, "Linen Cloth's new price: " .. tostring(price("H", 2589)))
  ok(realm().H.q[2589] == 30, "and how many: " .. tostring(realm().H.q[2589]))
  ok(price("H", 13463) == nil and realm().H.q[13463] == nil, "Dreamfoil isn't on sale now")
  ok(type(realm().H.t[2589]) == "number" and realm().H.t[2589] <= time() and realm().H.t[2589] > time() - 31, "Linen Cloth has its own time")
  cmd("watch 13463")
  auctions = { lot(13463, 1, 100) }
  cmd("scan watch")
  advance(30)
  ok(price("H", 2589) == nil and realm().H.t[2589] == nil and realm().H.q[2589] == nil, "sold out since: no price, number or time is left")
  out = {}
  ok(price("H", 14047) == 420 and price("H", 12359) == 6100, "the rest keep the prices they had")
  ok(realm().H.q[14047] == 800, "and their numbers")
  ok(price("A", 13463) == 4500, "another house is left alone")
  ok(not printed():find("went wrong", 1, true), printed())
""",
"a price a quick scan read has its own age on the tooltip": r"""
  login(seed({ H = { [14047] = 420, [2589] = 20, ago = 6 * 86400 } }))
  cmd("watch 2589")
  openAH("org", { lot(2589, 1, 30) })
  cmd("scan watch")
  advance(30)
  ok(hoverItem(2589) == HEAD .. "Horde  30c  (just now)", tipOf(GameTooltip))
  ok(GameTooltip.lines[4]:find("|cffff5040Horde", 1, true), "in the house's colour, not grey: " .. GameTooltip.lines[4])
  ok(hoverItem(14047) == HEAD .. "Horde  4s 20c  (6 days ago)", tipOf(GameTooltip))
  ok(GameTooltip.lines[4]:find("|cff808080Horde", 1, true), "the rest of the house is as old as it was")
  advance(4 * 86400)
  ok(hoverItem(2589) == HEAD .. "Horde  30c  (4 days ago)", tipOf(GameTooltip))
  ok(GameTooltip.lines[4]:find("|cff808080Horde", 1, true), "and it turns grey in its own time")
""",
"a quick scan reads every page of a name": r"""
  login(seed(MARKET))
  cmd("watch 2589")
  local lots = {}
  for i = 1, 120 do lots[i] = lot(2589, 2, 1000 - i) end
  lots[#lots + 1] = lot(14047, 1, 5)
  openAH("org", lots)
  cmd("scan watch")
  advance(60)
  ok(#queries == 3, #queries .. " searches")
  for i, q in ipairs(queries) do ok(q.text == "Linen Cloth" and q.page == i - 1 and q.sent, "page " .. i) end
  ok(price("H", 2589) == 440 and realm().H.q[2589] == 240, tostring(price("H", 2589)) .. " x" .. tostring(realm().H.q[2589]))
  ok(price("H", 14047) == 420, "Runecloth wasn't asked about")
""",
"a quick scan of a category asks the game for that category alone": r"""
  item(8846, "Gromsblood", 1, true, 7, 9); item(8836, "Arthas' Tears", 1, true, 7, 9)
  login(seed({ H = { [13463] = 3000, [8836] = 700, [2589] = 20, ago = 7200 } }))
  openAH("org", { lot(13463, 1, 2500), lot(8846, 5, 5000), lot(2589, 1, 5), lot(14047, 1, 7) })
  local o = cmd("scan herb")
  ok(o == "Tuppence: quick scan of the Horde auction house: Herb. Keep its window open.", o)
  advance(30)
  ok(#queries == 1 and queries[1].text == "" and queries[1].exact == false and queries[1].getAll == false, "one search with no name")
  local f = queries[1].filter
  ok(type(f) == "table" and #f == 1 and f[1].classID == 7 and f[1].subClassID == 9, "for the game's Herb category")
  ok(price("H", 13463) == 2500, "a known herb's new price")
  ok(price("H", 8846) == 1000 and realm().names[8846] == "1Gromsblood", "a herb not seen before is added")
  ok(price("H", 8836) == nil, "a herb that sold out is dropped")
  ok(price("H", 2589) == 20 and price("H", 14047) == nil, "cloth is none of its business")
  ok(printed():find("Horde quick scan done, Herb: 2 items on sale, 1 not.", 1, true), printed())
  ok(hoverItem(8846) == HEAD .. "Horde  10s  (just now)", tipOf(GameTooltip))
""",
"a whole category, one kind of it, and a word that names two": r"""
  login(seed({ H = { [14047] = 420, [10002] = 90000, [9778] = 5000, ago = 3600 } }))
  openAH("org", { lot(14047, 1, 400), lot(10002, 1, 80000) })
  local o = cmd("scan cloth")
  ok(o:find("auction house: Cloth, Cloth.", 1, true), o)
  advance(30)
  ok(#queries == 2, #queries .. " searches")
  ok(queries[1].filter[1].classID == 4 and queries[1].filter[1].subClassID == 1, "cloth armour")
  ok(queries[2].filter[1].classID == 7 and queries[2].filter[1].subClassID == 5, "and cloth, the trade good")
  ok(price("H", 14047) == 400 and price("H", 10002) == 80000 and price("H", 9778) == 5000, "both read, the shield left alone")
  ok(printed():find("Cloth, Cloth: 2 items on sale.", 1, true), printed())
  cmd("scan armor/cloth")
  advance(30)
  ok(#queries == 3 and queries[3].filter[1].classID == 4 and queries[3].filter[1].subClassID == 1, "pinned to one category")
  cmd("scan Armor")
  advance(30)
  ok(#queries == 4 and #queries[4].filter == 1 and queries[4].filter[1].classID == 4 and queries[4].filter[1].subClassID == nil, "all of a category")
  ok(price("H", 9778) == nil, "the shield is armour, and none is on sale")
  ok(printed():find("Armor: 1 item on sale, 1 not.", 1, true), printed())
""",
"a quick scan of a group goes by the group's name": r"""
  login(seed(MARKET))
  cmd("group Alchemy mats " .. link(13463)); cmd("group Alchemy mats " .. link(12359))
  openAH("org", { lot(13463, 1, 2000), lot(12359, 1, 5000), lot(2589, 1, 1) })
  local o = cmd("scan alchemy mats")
  ok(o:find("auction house: Alchemy mats.", 1, true), o)
  advance(30)
  ok(#queries == 2 and queries[1].text == "Dreamfoil" and queries[2].text == "Thorium Bar", "its two items")
  ok(price("H", 13463) == 2000 and price("H", 12359) == 5000 and price("H", 2589) == 20, "read, and nothing else")
  ok(printed():find("Alchemy mats: 2 items on sale.", 1, true), printed())
""",
"an item with a suffix is searched for by the item's own name": r"""
  login(seed(MARKET))
  cmd("fav " .. link(9778, 845))
  openAH("org", { lot(9778, 1, 4000, 845), lot(9778, 1, 7000, 589), lot(2589, 1, 5) })
  cmd("scan fav")
  advance(30)
  ok(#queries == 1 and queries[1].text == "Bandit Buckler" and queries[1].exact == false, "not \"of the Bear\": " .. queries[1].text)
  ok(price("H", "9778:845") == 4000, "that suffix's price")
  ok(price("H", "9778:589") == 7000 and realm().names["9778:589"] == "2Bandit Buckler of the Monkey", "another suffix the search found is kept too")
  ok(printed():find("Favourites: 1 item on sale.", 1, true), printed())
  cmd("fav " .. link(9778, 589))
  cmd("scan fav")
  advance(30)
  ok(#queries == 2 and queries[2].text == "Bandit Buckler", "two suffixes of one item are one search: " .. #queries)
  ok(printed():find("Favourites: 2 items on sale.", 1, true), printed())
""",
"an item whose name the game hasn't given is skipped, and keeps its price": r"""
  item(777, "Mystery Dust", 1, false)
  item(778, string.rep("Long ", 13), 1)          -- 65 letters: more than a search takes
  item(779, "Odd Dust", 1, false)                -- not loaded either, but an earlier scan saved its name
  local saved = seed({ H = { [777] = 50, [778] = 60, [779] = 70, [2589] = 20, ago = 3600 } })
  saved.realms["era|Whitemane"].names[777] = nil
  saved.watch = { [777] = true, [779] = true, [2589] = true }
  login(saved)
  openAH("org", { lot(2589, 1, 30), lot(777, 1, 80) })
  local o = cmd("scan watch")
  ok(o:find("1 item skipped: it has no name to search the house for.", 1, true), o)
  advance(30)
  ok(#queries == 2 and queries[1].text == "Linen Cloth" and queries[2].text == "Odd Dust", "the ones with a name, saved or the game's")
  ok(price("H", 777) == 50 and price("H", 2589) == 30 and price("H", 779) == nil, "the skipped item keeps its price")
  ok(printed():find("Watch list: 1 item on sale, 1 not.", 1, true), printed())
  o = cmd("scan watch")
  advance(30)
  ok(not o:find("skipped", 1, true) and price("H", 777) == 80, "by the next try the game has its name: " .. o)
  TuppenceDB.watch[778], TuppenceDB.watch[9999999] = true, true
  o = cmd("scan watch")
  ok(o:find("2 items skipped: they have no names to search the house for.", 1, true), "a name too long, and an item the game doesn't know: " .. o)
  advance(30)
  ok(price("H", 778) == 60 and not printed():find("went wrong", 1, true), printed())
""",
"a list with nothing to search for starts no scan": r"""
  item(777, "Mystery Dust", 1, false)
  login(seed(MARKET))
  openAH("org", { lot(2589, 1, 30) })
  local o = cmd("scan watch")
  ok(o == "Tuppence: Watch list has nothing in it to scan.", o)
  TuppenceDB.fav[777] = true
  o = cmd("scan fav")
  ok(o:find("none of the items in Favourites has a name to search the house for", 1, true), o)
  o = cmd("scan bananas")
  ok(o:find("no list, group or category called bananas", 1, true), o)
  ok(#queries == 0 and cmd("stop"):find("no scan is running", 1, true), "nothing started")
  ok(TuppenceScanButton:GetText() == "Scan (Horde)", TuppenceScanButton:GetText())
  closeAH()
  ok(cmd("scan bananas"):find("no list, group or category called bananas", 1, true), "a wrong word is said anywhere")
  ok(cmd("scan fav"):find("open an auction house first", 1, true), "and a right one needs the auction house")
""",
"a house's first scan can be a quick one, and a whole scan starts it afresh": r"""
  login(nil)
  cmd("watch 2589")
  openAH("org", { lot(2589, 1, 30), lot(14047, 1, 400) })
  cmd("scan watch")
  advance(30)
  ok(price("H", 2589) == 30 and count(realm().H.p) == 1, "only what was asked for")
  ok(realm().H.at == 0, "the house has not been read in full")
  ok(not printed():find("watch list", 1, true), "nothing to compare with: " .. printed())
  ok(cmd("status"):find("Horde: 1 item, scanned in part just now", 1, true), cmd("status"))
  ok(hoverItem(2589) == HEAD .. "Horde  30c  (just now)", tipOf(GameTooltip))
  ok(tip(TuppenceMinimapButton):find("Horde: scanned in part just now | Alliance", 1, true), tip(TuppenceMinimapButton))
  cmd("")
  ok(plain(TuppenceWindow.status:GetText()):find("Horde in part, Alliance never", 1, true), plain(TuppenceWindow.status:GetText()))
  scan()
  ok(count(realm().H.p) == 2 and realm().H.at > 0 and realm().H.t == nil and realm().H.qat == nil, "a whole scan is the house anew")
  ok(cmd("status"):find("Horde: 2 items, scanned just now", 1, true) and not cmd("status"):find("in part", 1, true), cmd("status"))
""",
"status and the minimap button say when a house was last read in part": r"""
  login(seed(MARKET))
  cmd("watch 2589")
  openAH("org", { lot(2589, 1, 30) })
  cmd("scan watch")
  advance(600)
  ok(cmd("status"):find("Horde: 6 items, scanned 2 hours ago, in part 10 min ago", 1, true), cmd("status"))
  ok(cmd("status"):find("Alliance: 3 items, scanned yesterday\n", 1, true), cmd("status"))
  ok(tip(TuppenceMinimapButton):find("Horde: scanned 2 hours ago, in part 10 min ago | Alliance: scanned yesterday |", 1, true), tip(TuppenceMinimapButton))
""",
"the window greys an old house's prices, but not the ones a quick scan has read since": r"""
  login(seed({ H = { [14047] = 420, [12359] = 6100, ago = 6 * 86400 }, A = { [14047] = 375, [12359] = 6450, ago = 3600 } }))
  cmd("watch 14047")
  cmd("")
  ok(colorOf(rowOf("Runecloth").H) == "0.5,0.5,0.5", "old to start with")
  openAH("org", { lot(14047, 1, 300) })
  cmd("scan watch")
  advance(30)
  local r = rowOf("Runecloth")
  ok(plain(r.H:GetText()) == "3s", "the open window has the new price: " .. plain(r.H:GetText()))
  ok(colorOf(r.H) == "0.1,1,0.1" and colorOf(r.A) == "1,0.3,0.3", "read just now, and the cheaper: " .. colorOf(r.H))
  ok(colorOf(rowOf("Thorium Bar").H) == "0.5,0.5,0.5", "the rest of that house is still old")
  ok(plain(TuppenceWindow.status:GetText()):find("Horde 6 days ago", 1, true), plain(TuppenceWindow.status:GetText()))
  advance(4 * 86400)
  cmd(""); cmd("")
  everything()
  ok(colorOf(rowOf("Runecloth").H) == "0.5,0.5,0.5", "four days on, that price is old too: " .. colorOf(rowOf("Runecloth").H))
""",
"the Quick scan button opens a menu of your lists and the categories": r"""
  login(seed(MARKET))
  cmd("watch 2589"); cmd("watch 13463"); cmd("group Alchemy mats " .. link(13463))
  openAH("org", { lot(2589, 1, 30), lot(13463, 1, 2000) })
  local q = TuppenceQuickButton
  ok(q and q:GetParent() == AuctionFrame and q:GetText() == "Quick scan" and q:IsEnabled(), "beside the Scan button")
  ok(tip(q):find("watch list", 1, true) and tip(q):find("category", 1, true), tip(q))
  q:Click()
  ok(menu() == "Quick scan (Horde)\nWatch list (2)\nFavourites (0)\nAlchemy mats (1)\nCategories\nArmor\nRecipe\nTrade Goods...", menu())
  pick("Trade Goods...")
  ok(menu() == "Trade Goods\nAll Trade Goods\nCloth\nHerb\nMetal & Stone", menu())
  out = {}
  pick("Herb")
  ok(printed():find("quick scan of the Horde auction house: Herb.", 1, true), printed())
  advance(30)
  ok(#queries == 1 and queries[1].filter[1].classID == 7 and queries[1].filter[1].subClassID == 9, "the Herb category")
  ok(price("H", 13463) == 2000 and price("H", 2589) == 20, "herbs read")
  q:Click()
  out = {}
  pick("Watch list (2)")
  advance(30)
  ok(printed():find("Watch list: 2 items on sale.", 1, true) and price("H", 2589) == 30, printed())
  q:Click()
  out = {}
  pick("Alchemy mats (1)")
  advance(30)
  ok(queries[#queries].text == "Dreamfoil" and printed():find("Alchemy mats: 1 item on sale.", 1, true), printed())
  q:Click()
  pick("Trade Goods...")
  pick("All Trade Goods")
  advance(30)
  local last = queries[#queries]
  ok(last.text == "" and last.filter[1].classID == 7 and last.filter[1].subClassID == nil, "the whole category")
  q:Click()
  pick("Armor")
  advance(30)
  last = queries[#queries]
  ok(last.filter[1].classID == 4 and last.filter[1].subClassID == nil and price("H", "9778:845") == nil, "a category of one kind is scanned whole")
""",
"the Quick scan menu still has the lists when nothing was scanned or the house isn't known": r"""
  login(nil)
  openAH("odd", {})
  TuppenceQuickButton:Click()
  ok(menu() == "Quick scan\nWatch list (0)\nFavourites (0)", menu())
  out = {}
  pick("Watch list (0)")
  ok(printed():find("can't tell which auction house this is", 1, true), printed())
""",
"the button counts the searches of a quick scan, and Quick scan waits its turn": r"""
  login(seed(MARKET))
  for _, id in ipairs({ 2589, 13463, 14047 }) do cmd("watch " .. id) end
  openAH("org", { lot(2589, 1, 30) })
  local b, q = TuppenceScanButton, TuppenceQuickButton
  cmd("scan watch")
  ok(b:GetText() == "Stop (0 of 3)", b:GetText())
  advance(1.05)
  ok(b:GetText() == "Stop (1 of 3)", b:GetText())
  ok(not q:IsEnabled(), "no second scan from the menu")
  ok(cmd("scan fav"):find("already scanning", 1, true) and cmd("scan"):find("already scanning", 1, true), "nor from the commands")
  out = {}
  b:Click()
  ok(printed():find("scan stopped. Nothing was saved.", 1, true), printed())
  ok(b:GetText() == "Scan (Horde)" and q:IsEnabled(), "both buttons back")
  advance(30)
  ok(price("H", 2589) == 20 and price("H", 13463) == 3000 and realm().H.qat == nil, "a stopped quick scan changes nothing")
""",
"closing the window or a silent house ends a quick scan with nothing changed": r"""
  login(seed(MARKET))
  cmd("watch 2589"); cmd("watch 13463")
  openAH("org", { lot(2589, 1, 30) })
  cmd("scan watch")
  advance(1.05)
  closeAH()
  ok(printed():find("the auction window closed", 1, true), printed())
  advance(30)
  ok(price("H", 2589) == 20 and price("H", 13463) == 3000, "as it was")
  openAH("org")
  answering = false
  cmd("scan watch")
  advance(40)
  ok(printed():find("stopped answering", 1, true), printed())
  ok(price("H", 2589) == 20 and price("H", 13463) == 3000 and not scanningNow(), "still as it was")
""",
"after a quick scan the watch report tells only of what was read": r"""
  login(seed({ H = { [13463] = 3000, [2589] = 20, [14047] = 420, ago = 3600 } }))
  cmd("watch 13463"); cmd("watch 2589")
  openAH("org", { lot(13463, 1, 2500) })
  cmd("scan herb")
  advance(30)
  local o = printed()
  ok(o:find("watch list, Horde: 1 price changed", 1, true) and o:find("Dreamfoil: 30s to 25s (-17%)", 1, true), o)
  ok(not o:find("Linen Cloth", 1, true), "Linen Cloth wasn't looked at, so nothing is said of it: " .. o)
  cmd("scan herb")
  advance(30)
  ok(printed():find("watch list: nothing changed at the Horde house", 1, true), printed())
  cmd("watch 13463")
  cmd("scan herb")
  advance(30)
  ok(not printed():find("watch list", 1, true), "nothing watched was read: " .. printed())
""",
"with debug on, a quick scan says what each search found": r"""
  login(seed(MARKET))
  cmd("watch 2589"); cmd("watch 13463"); cmd("watch 14047")
  openAH("org", { lot(2589, 1, 30), lot(2589, 1, 40), lot(13463, 1, 9) })
  cmd("debug")
  cmd("scan watch")
  advance(30)
  local o = printed()
  ok(o:find('search 1 of 3 ("Dreamfoil"): 1 item.', 1, true), o)
  ok(o:find('search 2 of 3 ("Linen Cloth"): 1 item.', 1, true), "its own finds, not the search before's as well: " .. o)
  ok(o:find('search 3 of 3 ("Runecloth"): nothing on sale.', 1, true), o)
  ok(o:find("that took", 1, true) and o:find("3 searches", 1, true), o)
  cmd("scan trade goods")
  advance(30)
  ok(printed():find("search 1 of 1 (a category): 2 items.", 1, true), printed())
  cmd("scan watch")
  advance(1.05)
  closeAH()
  ok(printed():find("it was on search 2 of 3.", 1, true), printed())
  openAH("org")
  out = {}
  scan()
  ok(not printed():find("search 1 of", 1, true), "a whole scan has no searches to tell of: " .. printed())
""",
"saved times that make no sense are dropped at login": r"""
  local saved = seed(THREE)
  local r = saved.realms["era|Whitemane"]
  r.H.t, r.H.qat = "soon", "x"
  r.A.t, r.A.qat = { [14047] = "x", [12359] = time() - 60 }, time() - 60
  login(saved)
  ok(realm().H.t == nil and realm().H.qat == nil, "a house's odd times are gone")
  ok(hoverItem(14047):find("Alliance  3s 75c  (yesterday)", 1, true), "a time that is no number is passed over: " .. tipOf(GameTooltip))
  ok(hoverItem(12359):find("Alliance  64s 50c  (just now)", 1, true), "and a sound one is kept: " .. tipOf(GameTooltip))
  ok(cmd("status"):find("Alliance: 2 items, scanned yesterday, in part just now", 1, true), cmd("status"))
""",
"/tuppence help has the quick scan, in lines that fit": r"""
  login(nil)
  local o = cmd("help")
  ok(o:find("/tuppence scan watch", 1, true) and o:find("quick scan", 1, true), o)
  for line in (o .. "\n"):gmatch("(.-)\n") do ok(#line <= 255, "a chat line fits: " .. #line) end
""",
"on Forever a quick scan searches for each name on the list": r"""
  forever()
  item(2996, "Bolt of Linen Cloth", 1, true, 7, 5)
  login(seed({ H = { [2589] = 20, [13463] = 3000, [14047] = 420, ago = 7200 } }, "forever|"))
  cmd("watch 2589"); cmd("watch 13463")
  openAH("org", { lot(2589, 20, 500), lot(2996, 2, 300), lot(14047, 1, 999) })
  ok(TuppenceQuickButton and TuppenceQuickButton:GetParent() == AuctionHouseFrame, "the button is on the new auction window")
  local o = cmd("scan watch")
  ok(o == "Tuppence: quick scan of the Horde auction house: Watch list. Keep its window open.", o)
  advance(30)
  ok(#browse.sent == 2 and browse.dropped == 0, #browse.sent .. " searches, " .. browse.dropped .. " sent before the game was ready")
  ok(browse.sent[1].searchString == "Dreamfoil" and browse.sent[2].searchString == "Linen Cloth", "one for each name")
  local q = browse.sent[2]
  ok(q.itemClassFilters == nil and #q.filters == 7 and #q.sorts >= 1, "every quality, no category")
  ok(price("H", 2589) == 25 and realm().H.q[2589] == 20, "Linen Cloth's new price")
  ok(price("H", 13463) == nil, "a name the house has none of is off the list")
  ok(price("H", 2996) == 150 and realm().names[2996] == "1Bolt of Linen Cloth", "what else the search turned up is kept")
  ok(price("H", 14047) == 420, "the rest is as it was")
  ok(printed():find("Horde quick scan done, Watch list: 1 item on sale, 1 not.", 1, true), printed())
  ok(hoverItem(2589) == HEAD .. "Horde  25c  (just now)", tipOf(GameTooltip))
""",
"on Forever a category goes as the game's own category filter": r"""
  forever()
  item(8846, "Gromsblood", 1, true, 7, 9)
  login(seed({ H = { [13463] = 3000, [2589] = 20, ago = 7200 } }, "forever|"))
  browse.batch = 1
  openAH("org", { lot(13463, 1, 2500), lot(8846, 5, 5000), lot(2589, 1, 5) })
  cmd("scan herb")
  advance(1.6)
  ok(TuppenceScanButton:GetText() == "Stop (1)", TuppenceScanButton:GetText())
  advance(30)
  ok(#browse.sent == 1 and browse.sent[1].searchString == "", "one search with no name")
  local f = browse.sent[1].itemClassFilters
  ok(type(f) == "table" and #f == 1 and f[1].classID == 7 and f[1].subClassID == 9, "for the Herb category")
  ok(#browse.sent[1].filters == 7, "and every quality")
  ok(browse.more == 1 and browse.dropped == 0, "the rest of the list is asked for: " .. browse.more)
  ok(price("H", 13463) == 2500 and price("H", 8846) == 1000 and price("H", 2589) == 20, "herbs read, cloth left")
  ok(printed():find("Herb: 2 items on sale.", 1, true), printed())
""",
"on Forever an item two searches find isn't counted twice": r"""
  forever()
  item(2996, "Bolt of Linen Cloth", 1, true, 7, 5)
  login(nil)
  cmd("watch 2589"); cmd("watch 2996")
  openAH("org", { lot(2589, 20, 500), lot(2996, 2, 300) })
  cmd("scan watch")
  advance(0.7)
  auctions = { lot(2589, 20, 500), lot(2996, 2, 280) }     -- the bolt gets cheaper between the two searches
  advance(30)
  ok(#browse.sent == 2 and browse.sent[1].searchString == "Bolt of Linen Cloth", "the bolt is asked for, then found again under Linen Cloth")
  ok(realm().H.q[2996] == 2 and realm().H.q[2589] == 20, "counted once: " .. tostring(realm().H.q[2996]))
  ok(price("H", 2996) == 140, "and the later search's price is the one kept: " .. tostring(price("H", 2996)))
  ok(printed():find("Watch list: 2 items on sale.", 1, true), printed())
""",
"on Forever a list sent again in a quick scan doesn't count twice, and a refused search saves nothing": r"""
  forever()
  login(seed({ H = { [2589] = 20, [14047] = 420, ago = 7200 } }, "forever|"))
  cmd("watch 2589"); cmd("watch 14047")
  openAH("org", { lot(2589, 20, 500), lot(14047, 3, 900) })
  cmd("scan watch")
  advance(0.7)
  fire("AUCTION_HOUSE_BROWSE_RESULTS_UPDATED")
  advance(30)
  ok(#browse.sent == 2 and browse.sent[1].searchString == "Linen Cloth" and browse.sent[2].searchString == "Runecloth", "a search for each name")
  ok(realm().H.q[2589] == 20 and realm().H.q[14047] == 3, tostring(realm().H.q[2589]))
  browse.fail = true
  auctions = { lot(2589, 1, 1) }
  cmd("scan watch")
  advance(30)
  ok(printed():find("refused the search", 1, true) and printed():find("Nothing was saved", 1, true), printed())
  ok(price("H", 2589) == 25 and price("H", 14047) == 300, "the prices from before")
""",
"a category is known to the quick scan once something in it has been scanned": r"""
  login(seed({ H = { [2589] = 20, ago = 3600 } }))
  openAH("org", { lot(2589, 1, 30), lot(13463, 1, 2000) })
  ok(cmd("scan herb"):find("no list, group or category called herb", 1, true), "no herb has been scanned yet")
  scan()
  out = {}
  ok(cmd("scan herb"):find("quick scan of the Horde auction house: Herb.", 1, true), "now one has: " .. printed())
  TuppenceScanButton:Click()
  TuppenceQuickButton:Click()
  ok(menu():find("Trade Goods...", 1, true), "and the menu has both kinds: " .. menu())
""",
"on Forever a long quick scan isn't taken for a silent house": r"""
  forever()
  local saved = many(45)
  saved.realms["forever|"], saved.realms["era|Whitemane"] = saved.realms["era|Whitemane"], nil
  saved.watch = {}
  for i = 1, 45 do saved.watch[50000 + i] = true end
  login(saved)
  local lots = {}
  for i = 1, 45 do lots[i] = lot(50000 + i, 1, 7 * i) end
  openAH("org", lots)
  cmd("scan watch")
  advance(20)
  ok(TuppenceScanButton:GetText():find("^Stop %(%d+ of 45%)$"), TuppenceScanButton:GetText())
  advance(100)
  ok(#browse.sent == 45 and browse.dropped == 0, #browse.sent .. " searches")
  ok(printed():find("Watch list: 45 items on sale.", 1, true), printed())
  ok(price("H", 50045) == 315, "the last of them")
""",

# ---- 0.4.1: what the export needs saved ----
"a scan saves the category of each item it priced, by item number": r"""
  login(nil)
  ok(type(TuppenceDB.kinds) == "table" and TuppenceDB.kinds.era == nil, "nothing to save at login")
  openAH("org", { lot(2589, 20, 500), lot(13463, 1, 2000), lot(9778, 1, 5000, 845), lot(19019, 1, 90000) })
  scan()
  local k = TuppenceDB.kinds.era
  ok(type(k) == "table", "saved under the game")
  ok(k.i[2589] == 7005 and k.i[13463] == 7009 and k.i[9778] == 4006 and k.i[19019] == 15000, "class * 1000 + sub-class: " .. tostring(k.i[2589]))
  ok(k.i["9778:845"] == nil and count(k.i) == 4, "an item with a suffix is under its own number, once")
  ok(k.c[7] == "Trade Goods" and k.c[4] == "Armor" and k.c[15] == "Miscellaneous" and count(k.c) == 3, "the categories' names")
  ok(k.s[7005] == "Cloth" and k.s[7009] == "Herb" and k.s[4006] == "Shields" and k.s[15000] == "Junk" and count(k.s) == 4, "and their kinds'")
  ok(TuppenceDB.kinds.forever == nil, "nothing for the other game")
  local asks = instantAsks
  cmd("")
  ok(TuppenceWindow:IsShown() and instantAsks == asks, "the window asks the game nothing more")
""",
"on Forever the categories are saved for Forever": r"""
  forever()
  login(nil)
  openAH("org", { lot(2589, 1, 30), lot(13447, 1, 420) })
  scan()
  local k = TuppenceDB.kinds.forever
  ok(type(k) == "table" and k.i[2589] == 7005 and k.i[13447] == 2 and count(k.i) == 2, "by item number")
  ok(k.c[0] == "Consumable" and k.s[2] == "Elixir" and k.s[7005] == "Cloth", "class 0 keeps its names")
  ok(TuppenceDB.kinds.era == nil, "nothing for Classic Era")
""",
"a quick scan saves categories too, and so does opening the window on old prices": r"""
  local saved = seed({ H = { [2589] = 20, [12359] = 100, ago = 3600 } })
  saved.watch = { [13463] = true }
  login(saved)
  ok(TuppenceDB.kinds.era == nil, "not asked at login: " .. tostring(instantAsks))
  cmd("")
  local k = TuppenceDB.kinds.era
  ok(k and k.i[2589] == 7005 and k.i[12359] == 7007 and count(k.i) == 2, "the window asked for what has a price")
  cmd("")
  openAH("org", { lot(13463, 1, 2000), lot(2589, 1, 30) })
  cmd("scan watch")
  advance(30)
  ok(price("H", 13463) == 2000, "the quick scan read it: " .. printed())
  ok(k.i[13463] == 7009 and k.s[7009] == "Herb", "and its category is saved")
""",
"a category the game doesn't give keeps what was saved, and odd saved categories are put right": r"""
  local saved = seed({ H = { [2589] = 20, [424242] = 5, ago = 3600 } })
  saved.kinds = { era = { i = { [424242] = 9006, [2589] = 1, [5] = "x" }, c = { [9] = "Recipe", [3] = 4, [7] = "Old name" }, s = { [9006] = "Alchemy", [7005] = "Old kind" } },
                  forever = "junk", moon = { i = {}, c = {}, s = {} } }
  login(saved)
  local k = TuppenceDB.kinds
  ok(k.forever == nil and k.moon == nil, "only the two games are kept")
  ok(k.era.i[5] == nil and k.era.c[3] == nil, "and only numbers and names")
  cmd("")
  ok(k.era.i[2589] == 7005, "what the game says now replaces what was saved")
  ok(k.era.c[7] == "Trade Goods" and k.era.s[7005] == "Cloth", "and so do the names it gives: " .. tostring(k.era.c[7]) .. ", " .. tostring(k.era.s[7005]))
  ok(k.era.i[424242] == 9006 and k.era.c[9] == "Recipe" and k.era.s[9006] == "Alchemy", "an item the game is silent on keeps its saved category")
  for _, odd in ipairs({ 7, { era = 3 }, { era = { i = 1, c = {}, s = {} } }, { era = { i = {}, c = "x", s = {} } },
                         { era = { i = {}, c = {}, s = 2 } } }) do
    TuppenceDB = seed({ H = { [2589] = 20 } })
    TuppenceDB.kinds = odd
    login(TuppenceDB)
    cmd("")
    ok(TuppenceDB.kinds.era.i[2589] == 7005 and TuppenceDB.kinds.era.c[7] == "Trade Goods", "odd saved categories start again")
    cmd("")
  end
""",
"a category with no name from the game is saved without one": r"""
  local real = GetItemInfoInstant
  GetItemInfoInstant = function(what)
    local id, _, _, a, b, class, sub = real(what)
    return id, nil, nil, a, b, class, sub
  end
  login(nil)
  openAH("org", { lot(2589, 20, 500) })
  scan()
  local k = TuppenceDB.kinds.era
  ok(k.i[2589] == 7005, "the numbers are saved")
  ok(k.c[7] == nil and k.s[7005] == nil, "but no made-up name: " .. tostring(k.c[7]))
  cmd("")
  ok(side():find("Category 7", 1, true), "the window still calls it something: " .. side())
  local saved = seed({ H = { [2589] = 20 } })
  saved.kinds = { era = { i = {}, c = { [7] = "Handelswaren" }, s = { [7005] = "Stoff" } } }
  login(saved)
  cmd("")
  k = TuppenceDB.kinds.era
  ok(k.i[2589] == 7005 and k.c[7] == "Handelswaren" and k.s[7005] == "Stoff", "a name saved before stays when the game gives none")
""",
"the addon's version is saved for the export": r"""
  login({ addon = "0.1.0" })
  ok(TuppenceDB.addon == "9.8.7", "from the .toc: " .. tostring(TuppenceDB.addon))
  C_AddOns.GetAddOnMetadata = function() error("no such addon") end
  login({ addon = "0.1.0" })
  ok(TuppenceDB.addon == nil, "an unknown version isn't the last one's")
  C_AddOns = nil
  GetAddOnMetadata = function(name, field) return name == "Tuppence" and field == "Version" and "1.2.3" or nil end
  login(nil)
  ok(TuppenceDB.addon == "1.2.3", "the old call, where that is all there is")
  GetAddOnMetadata = nil
  login({ addon = 5 })
  ok(TuppenceDB.addon == nil, "neither call: no version")
""",
"a quick scan notes when an item it looked for wasn't on sale": r"""
  local saved = seed({ H = { [2589] = 20, [14047] = 300, [12359] = 100, ago = 7200 } })
  saved.watch = { [2589] = true, [14047] = true, [13463] = true }
  login(saved)
  openAH("org", { lot(2589, 1, 30), lot(12359, 1, 90) })
  local at = time()
  cmd("scan watch")
  advance(30)
  local H = realm().H
  ok(price("H", 2589) == 30 and price("H", 14047) == nil, "found, and not found: " .. printed())
  ok(type(H.g) == "table" and H.g[14047] and H.g[14047] >= at and H.g[14047] <= time(), "when it was looked for and not found")
  ok(H.g[13463] and H.g[13463] == H.g[14047], "and one that never had a price here")
  ok(H.g[2589] == nil and H.g[12359] == nil and count(H.g) == 2, "nothing for what was found or not looked for")
  ok(H.g[14047] == H.qat, "it is the quick scan's time")
  auctions = { lot(2589, 1, 31), lot(14047, 2, 280) }
  advance(60)
  cmd("scan watch")
  advance(30)
  ok(price("H", 14047) == 140 and H.g[14047] == nil, "back on sale (two for 280): no longer gone: " .. tostring(price("H", 14047)))
  ok(H.g[13463] == H.qat and H.g[13463] > at, "still gone, as of the later scan")
  auctions = { lot(2589, 1, 31) }
  advance(60)
  scan()
  ok(realm().H.g == nil and price("H", 2589) == 31, "a whole scan starts again: what it didn't see wasn't on sale then")
""",
"an item with bids but no buyout counts as gone, and odd gone times are dropped": r"""
  local saved = seed({ H = { [2589] = 20, ago = 7200 } })
  saved.realms["era|Whitemane"].H.g = "soon"
  saved.realms["era|Whitemane"].A = { at = 5, n = 0, p = {}, g = { [2589] = 7 } }
  saved.watch = { [2589] = true }
  login(saved)
  ok(realm().H.g == nil and realm().A.g[2589] == 7, "a table of times is kept, anything else dropped")
  openAH("org", { lot(2589, 1, 0) })
  cmd("scan watch")
  advance(30)
  ok(price("H", 2589) == nil and realm().H.g[2589] == realm().H.qat, "no buyout: no price, so gone: " .. printed())
""",

# ---- 0.5.0: the player's own sales and purchases, from the mail ----
"a sale in the mail is noted once, with what the auction house kept": r"""
  login(seed({ H = { [2589] = 20, ago = 3600 } }))
  ok(#ledger() == 0, "nothing to start with")
  local at = time()
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(#ledger() == 1, "one sale: " .. #ledger())
  local r = ledger()[1]
  ok(r.k == "sold" and r.name == "Linen Cloth" and r.i == 2589, "what was sold, and which item that is: " .. tostring(r.i))
  ok(r.c == 20 and r.p == 500 and r.b == 500 and r.d == 30 and r.f == 25, "how many, the price, the deposit back and the cut")
  ok(r.m == "H" and r.who == "Horde Auction House", "which house sent it")
  ok(r.at == at and r.left == 29.5 and r.n == 1, "when it was read, the days the letter has left, and its number")
  ok(r.player == nil and r.buyer == nil, "no buyer's name")
  for _, v in pairs(r) do ok(v ~= "Buyer", "the buyer's name is nowhere in the row") end
  fire("MAIL_INBOX_UPDATE")
  fire("MAIL_INBOX_UPDATE")
  ok(#ledger() == 1, "the same letter again is not another sale")
  advance(600)
  login(TuppenceDB)
  mail(inbox)
  ok(#ledger() == 1, "nor after a /reload")
""",
"a sale of something never scanned has its name and no item number": r"""
  login(nil)
  mail({ soldMail("Thorium Bar", 5, 45000, 100, 2250) })
  local r = ledger()[1]
  ok(r.name == "Thorium Bar" and r.i == nil and r.p == 45000, "the name is all the letter gives")
""",
"sales alike are a row each, and one more later is one more": r"""
  login(nil)
  local five = {}
  for i = 1, 5 do five[i] = soldMail("Linen Cloth", 20, 500, 30, 25) end
  mail(five)
  ok(#ledger() == 5, "five letters alike: " .. #ledger())
  five[6] = soldMail("Linen Cloth", 20, 500, 30, 25)
  mail(five)
  ok(#ledger() == 6 and ledger()[6].n == 6, "one more")
  table.remove(five, 1); table.remove(five, 1)
  mail(five)
  ok(#ledger() == 6, "two taken: nothing new")
  five[#five + 1] = soldMail("Linen Cloth", 20, 500, 30, 25)
  mail(five)
  ok(#ledger() == 7, "and one more after that is new")
""",
"a letter taken and another just like it later are two sales": r"""
  login(nil)
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25), { sender = "Tester", subject = "hello", canReply = true } })
  mail({ inbox[2] })
  ok(#ledger() == 1, "taken")
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25), inbox[1] })
  ok(#ledger() == 2, "the same again is another sale")
  mail({ soldMail("Linen Cloth", 20, 700, 30, 35), inbox[2] })
  ok(#ledger() == 3 and ledger()[3].p == 700, "one sale gone and one at another price come is a new sale")
""",
"an empty inbox may not be filled yet: a letter that ends when an old one did is that one": r"""
  login(nil)
  local letter = soldMail("Linen Cloth", 20, 500, 30, 25)
  mail({ letter })
  mail({})
  ok(#ledger() == 1 and TuppenceCharDB.emptied == true, "empty: what was there is still remembered")
  advance(600)
  letter.daysLeft = 29.5 - 600 / 86400
  mail({ letter })
  ok(#ledger() == 1 and TuppenceCharDB.emptied == nil, "the same letter, ten minutes on, is not another sale")
  mail({})
  advance(7200)
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(#ledger() == 2, "one that ends two hours later is")
  mail({})
  advance(3599)
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25), soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(#ledger() == 3, "two where one was: one is new: " .. #ledger())
  mail({})
  advance(3600)
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(#ledger() == 4, "an hour on is another")
  mail({})
  local bare = soldMail("Linen Cloth", 20, 500, 30, 25)
  bare.daysLeft = SECRET
  mail({ bare })
  ok(#ledger() == 4, "a letter whose days the game hides is taken for the old one")
  TuppenceCharDB = nil
  login(nil)
  mail({})
  ok(TuppenceCharDB.emptied == nil, "an empty inbox with nothing remembered is nothing")
""",
"taking the money from a letter doesn't make it a new one": r"""
  login(nil)
  local letter = soldMail("Linen Cloth", 20, 500, 30, 25)
  mail({ letter })
  letter.money = 0
  mail({ letter })
  ok(#ledger() == 1, "the same letter with its money gone")
  local won = wonMail(9778, 1, 5000, 845)
  mail({ letter, won })
  ok(#ledger() == 2, "a purchase beside it")
  won.item = nil
  mail({ letter, won })
  ok(#ledger() == 2, "the item taken out of the letter")
""",
"a purchase is noted with the item in the letter": r"""
  login(nil)
  mail({ wonMail(9778, 1, 5000, 845, "Alliance Auction House"), wonMail(2589, 20, 400) })
  ok(#ledger() == 2, #ledger())
  local r = ledger()[1]
  ok(r.k == "bought" and r.i == "9778:845" and r.name == "Bandit Buckler of the Bear", "the item with its suffix: " .. tostring(r.i))
  ok(r.c == 1 and r.p == 5000 and r.b == 5000 and r.d == nil and r.f == nil, "what was paid; a buyer pays no cut")
  ok(r.m == "A", "the Alliance house")
  ok(ledger()[2].i == 2589 and ledger()[2].c == 20 and ledger()[2].p == 400 and ledger()[2].m == "H", "and the other")
  local late = wonMail(13463, 3, 9000)
  late.invoice.buyout = 12000
  mail({ inbox[1], inbox[2], late })
  ok(ledger()[3].p == 9000 and ledger()[3].b == 12000, "won on a bid under the buyout")
""",
"an auction that ran out or was cancelled is noted, and other mail is not": r"""
  issecretvalue = function(v) return rawequal(v, SECRET) end
  login(nil)
  mail({ backMail(2589, 20), backMail(13463, 3, true),
         { sender = "Tester", subject = "Auction expired: Linen Cloth", canReply = true, item = { id = 2589, count = 1 } },
         { sender = "Tester", subject = "hello", canReply = true, money = 500 },
         { sender = "Tester", subject = "Auction expired: Linen Cloth", canReply = SECRET },
         { sender = "Horde Auction House", subject = "Sale Pending: Linen Cloth",
           invoice = { type = "seller_temp_invoice", item = "Linen Cloth", bid = 500, buyout = 500, deposit = 30, cut = 25 } },
         { sender = "Horde Auction House", subject = "Outbid on Linen Cloth", money = 300 } })
  ok(#ledger() == 2, "two of the seven: " .. #ledger())
  local e, c = ledger()[1], ledger()[2]
  ok(e.k == "expired" and e.i == 2589 and e.name == "Linen Cloth" and e.c == 20 and e.p == nil, "it ran out, and came back")
  ok(c.k == "cancelled" and c.i == 13463 and c.c == 3, "it was cancelled")
  inbox[1].item = nil
  fire("MAIL_INBOX_UPDATE")
  ok(#ledger() == 2, "the cloth taken out of its letter: still the same letter")
  mail({ inbox[2], backMail(4338, 20), { sender = "Horde Auction House", subject = "FW: Auction expired: Linen Cloth" } })
  ok(#ledger() == 3 and ledger()[3].i == 4338, "one gone and another item's come is one more: " .. #ledger())
""",
"the game's own words for those letters are read as plain text": r"""
  AUCTION_EXPIRED_MAIL_SUBJECT, AUCTION_REMOVED_MAIL_SUBJECT = "Auction expired (unsold): %s", "%s - auction cancelled."
  login(nil)
  local a, b = backMail(2589, 20), backMail(13463, 3, true)
  a.subject, b.subject = "Auction expired (unsold): Linen Cloth", "Dreamfoil - auction cancelled."
  a.item, b.item = nil, nil
  mail({ a, b, { sender = "Horde Auction House", subject = "Dreamfoil x auction cancelled." } })
  ok(#ledger() == 2, #ledger())
  ok(ledger()[1].k == "expired" and ledger()[1].name == "Linen Cloth", "brackets: " .. tostring(ledger()[1].name))
  ok(ledger()[2].k == "cancelled" and ledger()[2].name == "Dreamfoil", "the name first: " .. tostring(ledger()[2].name))
""",
"a name two scanned items share gives no item number, and the letter's own count comes first": r"""
  local saved = seed({ H = { [2589] = 20 } })
  saved.realms["era|Whitemane"].names[99999] = "1Linen Cloth"
  login(saved)
  local won = wonMail(13463, 1, 9000)
  won.invoice.count = 40
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25), won })
  ok(ledger()[1].name == "Linen Cloth" and ledger()[1].i == nil, "which Linen Cloth isn't known")
  ok(ledger()[2].c == 40, "40 bought, though one is in the letter: " .. tostring(ledger()[2].c))
""",
"mail that can't be read stops nothing, and odd saved letters are dropped": r"""
  login(nil)
  cmd("debug")
  local real = GetInboxHeaderInfo
  GetInboxHeaderInfo = function() error("no mail today") end
  out = {}
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(#ledger() == 0 and printed():find("the mail couldn't be read", 1, true) and printed():find("no mail today", 1, true), printed())
  GetInboxHeaderInfo = real
  TuppenceCharDB = { emptied = true, mail = { ["sold|Linen Cloth|20|500|500|30|25"] = { "x", {}, time() + 29.5 * 86400 },
                                               ["sold|Runecloth|20|6000|6000|300|300"] = 4, [7] = { 5 },
                                               ["sold|Dreamfoil|3|9000|9000|30|450"] = { "x" } } }
  login(TuppenceDB)
  ok(TuppenceCharDB.mail[7] == nil and TuppenceCharDB.mail["sold|Runecloth|20|6000|6000|300|300"] == nil, "odd ones go")
  ok(TuppenceCharDB.mail["sold|Dreamfoil|3|9000|9000|30|450"] == nil, "and one with nothing left in it")
  ok(#TuppenceCharDB.mail["sold|Linen Cloth|20|500|500|30|25"] == 1, "the one real time is kept")
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25), soldMail("Runecloth", 20, 6000, 300, 300) })
  ok(#ledger() == 1 and ledger()[1].name == "Runecloth", "the cloth was known, the runecloth is new: " .. #ledger())
""",
"a game without the words for those letters notes sales and purchases only": r"""
  AUCTION_EXPIRED_MAIL_SUBJECT, AUCTION_REMOVED_MAIL_SUBJECT = nil
  login(nil)
  mail({ backMail(2589, 20), soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(#ledger() == 1 and ledger()[1].k == "sold", "the sale")
""",
"nothing is read from the mail unless the mailbox is open": r"""
  login(nil)
  inbox = { soldMail("Linen Cloth", 20, 500, 30, 25) }
  fire("MAIL_INBOX_UPDATE")
  ok(#ledger() == 0, "the game says no mailbox is open")
  mail(inbox)
  ok(#ledger() == 1, "open: read")
  local kept = inbox
  inbox, mailOpen = {}, false
  fire("MAIL_INBOX_UPDATE")
  mail(kept)
  ok(#ledger() == 1, "an empty inbox seen with the mailbox shut isn't the letters going")
  C_PlayerInteractionManager = nil
  MailFrame = { IsShown = function() return false end }
  mail({ kept[1], soldMail("Runecloth", 20, 6000, 300, 300) })
  ok(#ledger() == 1, "a game that can't say: its mail window is asked, and it is shut")
  MailFrame = { IsShown = function() return true end }
  fire("MAIL_INBOX_UPDATE")
  ok(#ledger() == 2, "and now it is up")
  MailFrame = nil
  mail({ kept[1], inbox[2], soldMail("Dreamfoil", 3, 9000, 30, 450) })
  ok(#ledger() == 3, "neither to ask: the event is believed")
  C_PlayerInteractionManager = { IsInteractingWithNpcOfType = function() return false end }
  MailFrame = { IsShown = function() return true end }
  mail({ kept[1], inbox[2], inbox[3], soldMail("Thorium Bar", 1, 9000, 30, 450) })
  ok(#ledger() == 4, "the game says no, but its mail window is up: read")
""",
"each character's letters are its own": r"""
  login(nil)
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(type(TuppenceCharDB) == "table" and #ledger() == 1, "one character's sale")
  TuppenceCharDB = nil
  login(TuppenceDB)
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(#ledger() == 2 and ledger()[2].n == 2, "another character's letter just like it is another sale")
""",
"a letter from a house Tuppence can't place keeps its sender": r"""
  login(nil)
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25, "Blackwater Auction House"), soldMail("Runecloth", 1, 300, 3, 15, SECRET) })
  ok(#ledger() == 2, #ledger())
  ok(ledger()[1].m == nil and ledger()[1].who == "Blackwater Auction House", "no house guessed, the sender kept")
  ok(ledger()[2].m == nil and ledger()[2].who == nil, "a sender the game hides is nothing")
  mail({ inbox[1], inbox[2], { sender = "Horde Auction House", subject = SECRET }, soldMail("Dreamfoil", 3, 9000, 30, 450) })
  ok(#ledger() == 3 and ledger()[3].name == "Dreamfoil", "a letter whose subject is hidden is passed over: " .. #ledger())
""",
"on Forever the mail is read the same way": r"""
  forever()
  login(nil)
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25), wonMail(13463, 3, 9000) })
  ok(#realm().ledger == 2 and realm().ledger[2].i == 13463, "under Forever's realm")
""",
"the ledger keeps its newest rows, and odd saved ones are dropped": r"""
  local saved = seed({ H = { [2589] = 20 } })
  local rows = {}
  for i = 1, 5000 do rows[i] = { n = i, at = 1000 + i, k = "sold", name = "Linen Cloth", p = 500 } end
  rows[40] = 7
  rows[41] = { n = "x" }
  saved.realms["era|Whitemane"].ledger, saved.realms["era|Whitemane"].seq = rows, 5000
  TuppenceCharDB = { mail = "junk" }
  login(saved)
  ok(#ledger() == 4998 and ledger()[40].n == 42, "two that were no rows are gone: " .. #ledger())
  mail({ soldMail("Runecloth", 20, 6000, 300, 300), soldMail("Dreamfoil", 3, 9000, 30, 450), soldMail("Thorium Bar", 1, 9000, 30, 450) })
  ok(#ledger() == 5000, "three more is one too many: " .. #ledger())
  ok(ledger()[1].n == 2 and ledger()[5000].n == 5003 and realm().seq == 5003, "the oldest went, and the numbers go on")
  for _, odd in ipairs({ 7, {}, false }) do
    local again = seed({ H = { [2589] = 20 } })
    again.realms["era|Whitemane"].ledger, again.realms["era|Whitemane"].seq = odd, "x"
    TuppenceCharDB = 5
    login(again)
    mail({ soldMail("Runecloth", 20, 6000, 300, 300) })
    ok(#ledger() == 1 and ledger()[1].n == 1, "an odd ledger starts again")
  end
  -- The next number is one past the highest ever given, whatever was saved.
  for _, case in ipairs({ { nil, 10 }, { 3, 10 }, { 50, 51 }, { "x", 10 } }) do
    local again = seed({ H = { [2589] = 20 } })
    again.realms["era|Whitemane"].ledger = { { n = 9, k = "sold" }, { n = 4, k = "sold" } }
    again.realms["era|Whitemane"].seq = case[1]
    TuppenceCharDB = nil
    login(again)
    mail({ soldMail("Runecloth", 20, 6000, 300, 300) })
    ok(ledger()[3].n == case[2], "after " .. tostring(case[1]) .. ": " .. tostring(ledger()[3].n))
  end
""",
"status counts the ledger, and debug tells of each letter": r"""
  login(nil)
  ok(not cmd("status"):find("sales and purchases", 1, true), "nothing to say yet")
  out = {}
  mail({ soldMail("Linen Cloth", 20, 500, 30, 25) })
  ok(printed() == "", "nothing in chat without debug: " .. printed())
  ok(cmd("status"):find("1 of your own sales and purchases noted from the mail", 1, true), cmd("status"))
  cmd("debug")
  out = {}
  mail({ inbox[1], wonMail(13463, 3, 9000) })
  ok(printed():find("mail: 2 auction letters, 1 new.", 1, true), printed())
  mail({})
  ok(printed():find("mail: the inbox is empty.", 1, true), printed())
  mail({ wonMail(13463, 3, 9000) })
  ok(printed():find("mail: 1 auction letter, 0 new, after an empty inbox.", 1, true), printed())
  ok(printed():find("bought Dreamfoil x3 for 90s", 1, true) and printed():find("Horde Auction House", 1, true), printed())
  ok(cmd("help"):find("ledger", 1, true) == nil, "no command for it")
""",

# ---- 0.5.0: the whole scan's price a quick scan replaced ----
"a quick scan keeps the whole scan's price of what it replaced": r"""
  local saved = seed({ H = { [2589] = 20, [14047] = 300, [12359] = 100, ago = 7200, qty = { [2589] = 900, [14047] = 40 } } })
  saved.watch = { [2589] = true, [14047] = true, [13463] = true }
  login(saved)
  openAH("org", { lot(2589, 1, 30), lot(13463, 1, 2000) })
  cmd("scan watch")
  advance(30)
  local H = realm().H
  ok(price("H", 2589) == 30 and price("H", 14047) == nil and price("H", 13463) == 2000, "the quick scan's prices: " .. printed())
  ok(type(H.w) == "table" and H.w[2589] == 20 and H.wq[2589] == 900, "the whole scan's price and count of what was read again")
  ok(H.w[14047] == 300 and H.wq[14047] == 40, "and of what was no longer on sale")
  ok(H.w[13463] == nil and H.w[12359] == nil and count(H.w) == 2, "nothing for an item the whole scan didn't price, or one not read")
  auctions = { lot(2589, 1, 31), lot(14047, 1, 280) }
  advance(60)
  cmd("scan watch")
  advance(30)
  ok(price("H", 2589) == 31 and H.w[2589] == 20, "a second quick scan leaves the whole scan's price alone")
  ok(price("H", 14047) == 280 and H.w[14047] == 300, "also for one that came back")
  ok(price("H", 13463) == nil and H.w[13463] == nil and count(H.w) == 2, "a quick scan's own price is no whole scan's")
  advance(60)
  scan()
  ok(realm().H.w == nil and realm().H.wq == nil, "a whole scan starts again")
""",
"a house that was never read whole has no earlier prices, and odd ones are dropped": r"""
  local saved = seed({ A = { [2589] = 20, ago = 7200 } })
  saved.realms["era|Whitemane"].A.w, saved.realms["era|Whitemane"].A.wq = "x", 5
  saved.watch = { [2589] = true }
  login(saved)
  ok(realm().A.w == nil and realm().A.wq == nil, "odd saved ones")
  openAH("org", { lot(2589, 1, 30) })
  cmd("scan watch")
  advance(30)
  ok(price("H", 2589) == 30 and realm().H.at == 0, "a first scan that is a quick one")
  advance(60)
  auctions = { lot(2589, 1, 35) }
  cmd("scan watch")
  advance(30)
  ok(price("H", 2589) == 35 and (realm().H.w == nil or count(realm().H.w) == 0), "nothing whole to keep")
""",
# ---- 0.6.0: the shopping page ----
"the auction window gets a Shopping tab after the game's own": r"""
  login(nil)
  openAH("org", {})
  local tab = TuppenceShoppingTab
  ok(tab and tab:GetText() == "Shopping" and tab.isTab == true, "a tab of the game's kind")
  spacedAlike(tab, AuctionFrameTab3)
  ok(TuppenceShopping == nil, "the page isn't made until it is wanted")
  ok(tab.selected == false and tab:IsEnabled(), "not picked to start with")
  tab:Click()
  ok(TuppenceShopping:IsShown() and tab.selected == true and AuctionFrameTab1.selected == false, "the page is up and its tab is the picked one")
  ok(TuppenceShopping.parent == AuctionFrame, "inside the auction window")
  AuctionFrameTab2:Click()
  ok(not TuppenceShopping:IsShown() and tab.selected == false and AuctionFrameTab2.selected == true, "a tab of the game's shuts it")
  tab:Click()
  ok(AuctionFrameTab2.selected == false and AuctionFrameTab1.selected == false, "the game's tab stops looking picked")
  AuctionFrameTab2:Click()     -- the one the game still has as its page
  ok(not TuppenceShopping:IsShown() and AuctionFrameTab2.selected == true and tab.selected == false, "and so does the tab of the page underneath")
  ok(AuctionFrame.selectedTab == 2 and AuctionFrame.numTabs == 3, "the game's own count of tabs is left alone")
  closeAH()
  openAH("org", {})
  ok(TuppenceShoppingTab == tab, "made once")
""",
"on Forever the tab of the page underneath shuts the shopping page and looks picked again": r"""
  forever()
  login(nil)
  openAH("org", {})
  local tab, tabs = TuppenceShoppingTab, AuctionHouseFrame.Tabs
  ok(tab and tab.isTab == true, "a tab of the game's kind")
  spacedAlike(tab, tabs[3])
  tab:Click()
  ok(TuppenceShopping:IsShown() and TuppenceShopping.parent == AuctionHouseFrame, "the page is up")
  ok(tab.selected == true and tabs[1].selected == false, "its tab is the picked one")
  ok(#TuppenceShopping.rows == 17 and #TuppenceShopping.side.rows == 19, "Forever's taller window has more rows")
  tabs[1]:Click()     -- the window is on that page already, so the game does nothing
  ok(not TuppenceShopping:IsShown() and tabs[1].selected == true and tab.selected == false, "shut, and the game's tab is picked again")
  ok(AuctionHouseFrame.selectedTab == 1, "the window is on the page it was on")
  closeAH()
  openAH("org", {})
  ok(#tabs == 4 and tabs[4] == tab, "the game's three and ours, once")
  spacedAlike(tab, tabs[3])
""",
"without the game's tab template the Shopping button is a plain one beside Quick scan": r"""
  badTemplates = { CharacterFrameTabButtonTemplate = true }
  login(nil)
  cmd("debug")
  openAH("org", {})
  local b = TuppenceShoppingTab
  ok(b and b.isTab == false and b:GetText() == "Shopping" and b.points[1][2] == TuppenceQuickButton, "beside Quick scan")
  ok(printed():find("no tab from CharacterFrameTabButtonTemplate", 1, true), printed())
  ok(not printed():find("the tab is made from", 1, true), "and doesn't say it made one")
  b:Click()
  ok(TuppenceShopping:IsShown(), "it opens the page")
  ok(AuctionFrameTab1.selected == true, "the game's tabs are left as they are")
  b:Click()
  ok(not TuppenceShopping:IsShown() and AuctionFrameTab1.selected == true, "and shuts it")
""",
"/tuppence shop opens the page at an auction house, and help lists it": r"""
  login(nil)
  local o = cmd("shop")
  ok(o == "Tuppence: open an auction house first.", o)
  openAH("org", {})
  cmd("shop")
  ok(TuppenceShopping:IsShown() and TuppenceShoppingTab.selected == true, "open")
  ok(shopStatus() == "Pick a list at the left, or type what you are after.", shopStatus())
  cmd("shop")
  ok(not TuppenceShopping:IsShown(), "and shut")
  o = cmd("help")
  ok(o:find("/tuppence shop  -  ", 1, true) and o:find("/tuppence shop Name [item]", 1, true), o)
  for line in (o .. "\n"):gmatch("(.-)\n") do ok(#line <= 255, "a chat line fits: " .. #line) end
""",
"a shopping list is made, filled and emptied": r"""
  login(seed(THREE))
  local o = cmd("shop Tailoring mats")
  ok(o == "Tuppence: made the shopping list Tailoring mats.", o)
  o = cmd("shop tailoring MATS " .. link(2589))
  ok(o == "Tuppence: Linen Cloth is on Tailoring mats now.", o)
  o = cmd("shop Tailoring mats")
  ok(o == "Tuppence: Tailoring mats has 1 line.", o)
  o = cmd("shop New one " .. link(12359))
  ok(o == "Tuppence: Thorium Bar is on New one now.", o)
  o = cmd("shop New one " .. link(12359))
  ok(o == "Tuppence: Thorium Bar is no longer on New one.", o)
  o = cmd("shop New one item:x")
  ok(o == "Tuppence: that isn't an item: shift-click one after the list's name.", o)
  o = cmd('shop Bad"name')
  ok(o == "Tuppence: a shopping list's name can't have quotes or | in it.", o)
  openAH("org", {})
  TuppenceShoppingTab:Click()
  ok(shopSide() == "Shopping lists\nTailoring mats\nNew one\n+ New list...\nRecipe lists\n+ New recipe list...\nYour item lists\nFavourites\nWatch list", shopSide())
  local page = TuppenceShopping
  page.add:Enter("fine thread")
  ok(shopStatus() == "Pick one of your shopping lists first, or make one.", shopStatus())
  shopSideRow("Tailoring mats"):Click()
  ok(shopSide() == "Shopping lists\nTailoring mats <\nNew one\n+ New list...\nRecipe lists\n+ New recipe list...\nYour item lists\nFavourites\nWatch list\nIn Tailoring mats\nLinen Cloth", shopSide())
  page.add:Enter("  fine thread ")
  ok(shopStatus() == "fine thread is on Tailoring mats now.", shopStatus())
  ok(page.add:GetText() == "", "the box is emptied")
  page.add:Enter("Fine Thread")
  ok(shopStatus() == "Fine Thread is already on Tailoring mats.", shopStatus())
  page.add:Enter(link(2589))
  ok(shopStatus() == "Linen Cloth is already on Tailoring mats.", shopStatus())
  page.add:Enter(string.rep("x", 64))
  ok(shopStatus() == "A search takes 63 letters at most.", shopStatus())
  page.add:Enter("pipe|d")
  ok(shopStatus() == "A search can't have | in it.", shopStatus())
  page.add:Enter("")
  ok(shopStatus() == "Type some words to add, or use /tuppence shop with a shift-clicked item.", shopStatus())
  page.add:Enter(link(12359))
  local list = TuppenceDB.shop[1]
  ok(#list.lines == 3 and list.lines[1].i == 2589 and list.lines[2].w == "fine thread" and list.lines[3].i == 12359, "saved")
  ok(not shopSide():find("Thorium Bar", 1, true) and page.more:IsShown(), "the thirteenth line is below the twelve rows")
  page.side.frame:Wheel(-1)
  ok(shopSide():find("In Tailoring mats\nLinen Cloth\nfine thread\nThorium Bar", 1, true), shopSide())
  shopSideRow("fine thread"):Click("RightButton")
  ok(menu() == "fine thread\nTake off the list", menu())
  pick("Take off the list")
  ok(#list.lines == 2 and list.lines[2].i == 12359, "a line taken off")
  shopSideRow("Tailoring mats"):Click("RightButton")
  ok(menu() == "Tailoring mats\nDelete this list", menu())
  pick("Delete this list")
  ok(#TuppenceDB.shop == 1 and TuppenceDB.shop[1].name == "New one", "deleted")
  ok(shopSide() == "Shopping lists\nNew one\n+ New list...\nRecipe lists\n+ New recipe list...\nYour item lists\nFavourites\nWatch list", shopSide())
  shopSideRow("+ New list..."):Click()
  ok(TuppencePrompt:IsShown(), "asks for a name")
  TuppencePrompt.box:Enter("new ONE")
  ok(TuppencePrompt:IsShown() and TuppencePrompt.error:GetText() == "there is already a shopping list called New one.", TuppencePrompt.error:GetText())
  TuppencePrompt.box:Enter("Raid night")
  ok(not TuppencePrompt:IsShown() and #TuppenceDB.shop == 2, "made")
  ok(shopSide():find("Raid night <", 1, true), "and picked: " .. shopSide())
""",
"a shopping list holds 60 lines, and saved lists of an odd shape are mended": r"""
  local lines = {}
  for i = 1, 59 do lines[i] = { w = "word " .. i } end
  local saved = seed(THREE)
  saved.shop = { { name = "Full", lines = lines },
                 { name = "Good", lines = { { w = "linen" }, { i = 2589 }, { i = "9778:845" }, { w = 5 }, "x", { i = {} }, { w = "" },
                                            { w = string.rep("y", 64) }, { i = "junk" } } },
                 { name = "", lines = {} }, "junk", { name = "No lines" }, { name = 7, lines = {} } }
  login(saved)
  local shop = TuppenceDB.shop
  ok(#shop == 3 and shop[2].name == "Good" and #shop[2].lines == 3 and shop[3].name == "No lines" and #shop[3].lines == 0, "kept what is sound")
  ok(shop[2].lines[3].i == "9778:845", "an item with a suffix is kept")
  openAH("org", {})
  TuppenceShoppingTab:Click()
  shopSideRow("Full"):Click()
  TuppenceShopping.add:Enter("one more")
  ok(#shop[1].lines == 60, "the sixtieth goes on")
  TuppenceShopping.add:Enter("and another")
  ok(#shop[1].lines == 60 and shopStatus() == "A shopping list holds 60 lines at most.", shopStatus())
  local o = cmd("shop Full " .. link(2589))
  ok(o == "Tuppence: a shopping list holds 60 lines at most.", o)
  login(nil)
  ok(type(TuppenceDB.shop) == "table" and #TuppenceDB.shop == 0, "none to start with")
""",
"searching a shopping list shows what is on sale beside the other houses' prices": r"""
  local saved = seed(MARKET)
  saved.shop = { { name = "Mats", lines = { { i = 2589 }, { w = "bar" }, { i = 13463 }, { w = "zzz" } } } }
  login(saved)
  openAH("org", { lot(2589, 20, 500), lot(2589, 10, 300), lot(12359, 1, 6000), lot(12360, 2, 90000), lot(14047, 20, 9000) })
  TuppenceShoppingTab:Click()
  TuppenceShopping.goList:Click()
  ok(shopStatus() == "Pick a list at the left first.", shopStatus())
  shopSideRow("Mats"):Click()
  out = {}
  TuppenceShopping.goList:Click()
  ok(shopStatus() == "Searching the Horde house: 0 of 4...", shopStatus())
  advance(30)
  ok(shopStatus() == "Mats at the Horde house: 3 items on sale, 2 not.", shopStatus())
  ok(shopRows() == table.concat({
    "Arcanite Bar | 2 | 4g 50s | - | -",
    "Dreamfoil | none | - | 45s | -",
    "Linen Cloth | 30 | 25c | - | -",
    "Thorium Bar | 1 | 60s | 64s 50c | -",
    "zzz | none",
  }, "\n"), shopRows())
  ok(printed() == "", "the page says it, not chat: " .. printed())
  ok(#queries == 4 and queries[1].text == "Dreamfoil" and queries[1].exact == true and queries[3].text == "bar" and queries[3].exact == false,
     "an item by its whole name, words as part of one")
  ok(price("H", 2589) == 25 and price("H", 12360) == 45000 and price("H", 13463) == nil and price("H", 14047) == 420,
     "saved as a quick scan saves")
  ok(realm().H.g[13463] ~= nil and realm().H.t[2589] ~= nil, "with what is gone and when each was read")
  local row = shopRow("Thorium Bar")
  ok(colorOf(row.cells[3]) == "1,1,1" and colorOf(row.cells[4]) == "1,1,1", "prices read lately are white")
  ok(colorOf(shopRow("Dreamfoil").cells[1]) == "1,1,1" and colorOf(shopRow("Arcanite Bar").cells[1]) == "0.12,1,0", "names in their quality's colour")
  ok(colorOf(shopRow("zzz").cells[1]) == "0.5,0.5,0.5", "words that found nothing are grey")
  ok(tip(shopRow("Thorium Bar")):find("Thorium Bar", 1, true), "a row has its item's tooltip")
""",
"an old price of another house is grey on the shopping page": r"""
  login(seed(MARKET))
  openAH("org", { lot(14047, 20, 9000) })
  shopFor("rune")
  ok(shopRows() == "Runecloth | 20 | 4s 50c | 3s 75c | 9s", shopRows())
  local row = shopRow("Runecloth")
  ok(colorOf(row.cells[3]) == "1,1,1" and colorOf(row.cells[4]) == "1,1,1" and colorOf(row.cells[5]) == "0.5,0.5,0.5",
     "six days old is grey: " .. colorOf(row.cells[5]))
  cmd("forget horde")
  TuppenceShopping.table:Wheel(1)
  ok(shopRows() == "Runecloth | 20 | 4s 50c | 3s 75c | 9s", "this house's column is what the search read: " .. shopRows())
""",
"the search box looks for words once, with Enter or the button": r"""
  login(seed(MARKET))
  openAH("org", { lot(2589, 20, 500), lot(14047, 20, 9000), lot(4338, 5, 1000) })
  TuppenceShoppingTab:Click()
  local page = TuppenceShopping
  page.search:Enter("cloth")
  ok(shopStatus() == "Searching the Horde house...", shopStatus())
  advance(30)
  ok(shopStatus() == '"cloth" at the Horde house: 3 items on sale.', shopStatus())
  ok(shopRows() == "Linen Cloth | 20 | 25c | - | -\nMageweave Cloth | 5 | 2s | - | -\nRunecloth | 20 | 4s 50c | 3s 75c | 9s", shopRows())
  page.search:SetText(" rune ")
  page.go:Click()
  advance(30)
  ok(shopRows() == "Runecloth | 20 | 4s 50c | 3s 75c | 9s", shopRows())
  ok(queries[#queries].text == "rune" and queries[#queries].exact == false, "the words, trimmed")
  local n = #queries
  page.search:SetText("   ")
  page.go:Click()
  ok(shopStatus() == "Type what to search for first.", shopStatus())
  page.search:SetText(string.rep("x", 64))
  page.go:Click()
  ok(shopStatus() == "A search takes 63 letters at most.", shopStatus())
  ok(#queries == n, "nothing sent for either")
  page.search:Enter("nothing like it")
  advance(30)
  ok(shopStatus() == '"nothing like it" at the Horde house: nothing on sale.', shopStatus())
  ok(shopRows() == "nothing like it | none", shopRows())
""",
"your favourites, watch list and groups can be searched as they are": r"""
  local saved = seed(MARKET)
  saved.fav = { [2589] = true, [13463] = true }
  saved.groups = { { name = "Bars", items = { [12359] = true } } }
  login(saved)
  openAH("org", { lot(2589, 20, 500), lot(12359, 1, 6000) })
  TuppenceShoppingTab:Click()
  ok(shopSide() == "Shopping lists\n+ New list...\nRecipe lists\n+ New recipe list...\nYour item lists\nFavourites\nWatch list\nBars", shopSide())
  shopSideRow("Favourites"):Click()
  out = {}
  TuppenceShopping.goList:Click()
  advance(30)
  ok(shopStatus() == "Favourites at the Horde house: 1 item on sale, 1 not.", shopStatus())
  ok(shopRows() == "Dreamfoil | none | - | 45s | -\nLinen Cloth | 20 | 25c | - | -", shopRows())
  ok(printed() == "", printed())
  shopSideRow("Bars"):Click()
  ok(shopSide():find("Bars <", 1, true) and not shopSide():find("Favourites <", 1, true), shopSide())
  TuppenceShopping.goList:Click()
  advance(30)
  ok(shopRows() == "Thorium Bar | 1 | 60s | 64s 50c | -", shopRows())
  shopSideRow("Watch list"):Click()
  out = {}
  TuppenceShopping.goList:Click()
  ok(shopStatus() == "Watch list has nothing in it to search for.", shopStatus())
  ok(printed() == "", printed())
""",
"a line of a shopping list can be searched by itself": r"""
  local saved = seed(MARKET)
  saved.shop = { { name = "Mats", lines = { { i = 2589 }, { w = "bar" } } } }
  login(saved)
  openAH("org", { lot(2589, 20, 500), lot(12359, 1, 6000) })
  TuppenceShoppingTab:Click()
  shopSideRow("Mats"):Click()
  shopSideRow("bar"):Click()
  advance(30)
  ok(shopStatus() == '"bar" at the Horde house: 1 item on sale.', shopStatus())
  ok(shopRows() == "Thorium Bar | 1 | 60s | 64s 50c | -", shopRows())
  shopSideRow("Linen Cloth"):Click()
  advance(30)
  ok(shopStatus() == "Linen Cloth at the Horde house: 1 item on sale.", shopStatus())
  ok(shopRows() == "Linen Cloth | 20 | 25c | - | -", shopRows())
""",
"a long list of results moves with the mouse wheel": r"""
  local lots = {}
  for i = 1, 30 do
    item(50000 + i, format("Widget %02d", i), 1, true, 15, 0)
    lots[i] = lot(50000 + i, 1, 100 * i)
  end
  login(nil)
  openAH("org", lots)
  shopFor("widget")
  local page = TuppenceShopping
  ok(#page.rows == 12 and #page.side.rows == 12, "twelve rows: " .. #page.rows)
  ok(shopRows():match("^(.-)\n") == "Widget 01 | 1 | 1s | - | -" and shopNote() == "1 to 12 of 30. Click an item for its lots.", shopNote())
  page.table:Wheel(-1)
  ok(shopRows():match("^(.-)\n") == "Widget 04 | 1 | 4s | - | -", shopRows())
  for _ = 1, 20 do page.table:Wheel(-1) end
  ok(shopRows():match("^(.-)\n") == "Widget 19 | 1 | 19s | - | -" and shopNote() == "19 to 30 of 30. Click an item for its lots.", shopNote())
  page.table:Wheel(1)
  ok(shopRows():match("^(.-)\n") == "Widget 16 | 1 | 16s | - | -", shopRows())
  shopFor("widget 07")
  ok(shopRows() == "Widget 07 | 1 | 7s | - | -" and shopNote() == "Click an item for its lots.", shopNote())
""",
"clicking a result lists its lots, cheapest first, with the same lots on one line": r"""
  login(seed(MARKET))
  openAH("org", { lot(2589, 20, 500), lot(2589, 20, 400), lot(2589, 20, 400), lot(2589, 7, 210), lot(2589, 20, 0),
                  { id = 2589, count = 20, buyout = 100, mine = true }, lot(14047, 20, 9000) })
  shopFor("linen")
  local page = TuppenceShopping
  ok(page.back:IsShown() == false and page.buy:IsShown() == false, "no buying among the results")
  shopRow("Linen Cloth"):Click()
  ok(shopStatus() == "Reading the lots of Linen Cloth...", shopStatus())
  ok(shopRows() == "", "nothing to show yet: " .. shopRows())
  out = {}
  advance(30)
  ok(shopStatus() == "Linen Cloth at the Horde house: 4 lots to buy.", shopStatus())
  ok(shopRows() == "2 lots of 20 | 20c | 4s\n1 lot of 20 | 25c | 5s\n1 lot of 7 | 30c | 2s 10c", shopRows())
  ok(shopNote() == "1 lot has no buyout and 1 is your own: not listed.", shopNote())
  ok(queries[#queries].text == "Linen Cloth" and queries[#queries].exact == true, "searched by its whole name")
  ok(printed() == "", printed())
  ok(page.back:IsShown() and page.buy:IsShown() and page.buy:IsEnabled() == false and buyText() == "Buy", "nothing picked yet")
  ok(plain(page.headers[1]:GetText()) == "Lots" and plain(page.headers[3]:GetText()) == "Each"
     and plain(page.headers[4]:GetText()) == "For the lot", "the lots' headings")
  page.back:Click()
  ok(shopRows() == "Linen Cloth | 107 | 5c | - | -", shopRows())
  ok(plain(page.headers[1]:GetText()) == "Item" and plain(page.headers[2]:GetText()) == "On sale"
     and plain(page.headers[3]:GetText()) == "Horde" and plain(page.headers[5]:GetText()) == "Shared", "the results' headings")
  ok(shopStatus() == '"linen" at the Horde house: 1 item on sale.', shopStatus())
""",
"an item with only lots of your own, or none with a buyout, says so": r"""
  login(nil)
  openAH("org", { { id = 2589, count = 20, buyout = 100, mine = true }, { id = 2589, count = 5, buyout = 50, mine = true }, lot(13463, 1, 0), lot(13463, 1, 0) })
  shopFor("linen")
  lotsOf("Linen Cloth")
  ok(shopStatus() == "Linen Cloth at the Horde house: no lots to buy." and shopRows() == "", shopStatus())
  ok(shopNote() == "2 lots are your own: not listed.", shopNote())
  shopFor("dream")
  ok(shopRows() == "Dreamfoil | 2 | - | - | -", shopRows())
  lotsOf("Dreamfoil")
  ok(shopNote() == "2 lots have no buyout: not listed.", shopNote())
  TuppenceShopping.back:Click()
  ok(shopRows() == "Dreamfoil | 2 | - | - | -", shopRows())
""",
"words that found nothing have no lots to click for": r"""
  login(seed(MARKET))
  openAH("org", {})
  shopFor("zzz")
  local n = #queries
  shopRow("zzz"):Click()
  ok(#queries == n and TuppenceShopping.back:IsShown() == false, "nothing happens")
  ok(tip(shopRow("zzz")) == "", "and it has no tooltip: " .. tip(shopRow("zzz")))
""",
"buying a lot asks once, then pays its buyout": r"""
  login(seed(MARKET))
  money = 10000
  openAH("org", { lot(2589, 20, 500), lot(2589, 20, 400), lot(2589, 7, 210), lot(14047, 20, 9000) })
  shopFor("linen")
  lotsOf("Linen Cloth")
  local page = TuppenceShopping
  shopRow("1 lot of 20"):Click()
  ok(page.buy:IsEnabled() and buyText() == "Buy 20 for 4s", buyText())
  ok(shopRow("1 lot of 20").on == true and shopRow("1 lot of 7").on == false, "the picked line is marked")
  ok(asking() == nil, "nothing asked yet")
  page.buy:Click()
  ok(asking() == "Buy 20 Linen Cloth for 4s?", tostring(asking()))
  ok(#bought == 0 and money == 10000, "nothing bought before the answer")
  out = {}
  TuppenceBuy.ok:Click()
  ok(#bought == 1 and bought[1].buyout == 400 and money == 9600, "the 4s lot is bought")
  ok(asking() == nil, "the question goes")
  ok(printed() == "Tuppence: buyout sent for 20 Linen Cloth: 4s.", printed())
  ok(page.buy:IsEnabled() == false, "no second purchase until the lots are read again")
  advance(30)
  ok(shopRows() == "1 lot of 20 | 25c | 5s\n1 lot of 7 | 30c | 2s 10c", shopRows())
  ok(shopStatus() == "Linen Cloth at the Horde house: 2 lots to buy.", shopStatus())
  ok(buyText() == "Buy" and page.buy:IsEnabled() == false, "nothing is picked after that")
  ok(price("H", 2589) == 25, "and the saved price follows")
  page.back:Click()
  ok(shopRows() == "Linen Cloth | 27 | 25c | - | -", "and so does its line among the results: " .. shopRows())
""",
"Cancel, Escape, another line and leaving the lots all buy nothing": r"""
  login(seed(MARKET))
  openAH("org", { lot(2589, 20, 500), lot(2589, 20, 400), lot(2589, 7, 210) })
  shopFor("linen")
  lotsOf("Linen Cloth")
  local page = TuppenceShopping
  shopRow("1 lot of 20"):Click()
  page.buy:Click()
  TuppenceBuy.cancel:Click()
  ok(asking() == nil and #bought == 0, "Cancel")
  page.buy:Click()
  TuppenceBuy:Hide()            -- Escape
  ok(#bought == 0, "Escape")
  page.buy:Click()
  shopRow("1 lot of 7"):Click()
  ok(asking() == nil and buyText() == "Buy 7 for 2s 10c", "another line takes the question away: " .. buyText())
  page.buy:Click()
  ok(asking() == "Buy 7 Linen Cloth for 2s 10c?", tostring(asking()))
  page.back:Click()
  ok(asking() == nil and #bought == 0, "Back")
  lotsOf("Linen Cloth")
  shopRow("1 lot of 7"):Click()
  page.buy:Click()
  AuctionFrameTab1:Click()
  ok(asking() == nil and #bought == 0 and money == 1000000, "leaving the page")
""",
"a lot on another page of the house is fetched before the question": r"""
  local lots = {}
  for i = 1, 120 do lots[i] = lot(2589, 20, 1000) end
  lots[65] = lot(2589, 20, 400)
  login(seed(MARKET))
  openAH("org", lots)
  shopFor("linen")
  lotsOf("Linen Cloth")
  ok(shopRows() == "1 lot of 20 | 20c | 4s\n119 lots of 20 | 50c | 10s", shopRows())
  local page, n, qat = TuppenceShopping, #queries, realm().H.qat
  shopRow("1 lot of 20"):Click()
  out = {}
  page.buy:Click()       -- the game holds the last page read: lots 101 to 120
  ok(asking() == nil and shopStatus() == "Checking that lot is still there...", shopStatus())
  ok(page.buy:IsEnabled() == false, "one thing at a time")
  advance(30)
  ok(#queries == n + 1 and queries[#queries].page == 1 and queries[#queries].text == "Linen Cloth", "its page is asked for again")
  ok(asking() == "Buy 20 Linen Cloth for 4s?", tostring(asking()))
  ok(realm().H.qat == qat and printed() == "", "one page isn't saved as a scan: " .. printed())
  TuppenceBuy.ok:Click()
  ok(#bought == 1 and bought[1].buyout == 400, "and that lot is the one bought")
""",
"a lot that has gone says so, buys nothing and reads the lots again": r"""
  login(seed(MARKET))
  openAH("org", { lot(2589, 20, 500), lot(2589, 20, 400), lot(2589, 7, 210) })
  shopFor("linen")
  lotsOf("Linen Cloth")
  local page = TuppenceShopping
  shopRow("1 lot of 20"):Click()
  -- Someone else buys the 4s lot, and the game's own page searches for something else.
  table.remove(auctions, 2)
  listed, listTotal = {}, 0
  page.buy:Click()
  advance(30)
  ok(asking() == nil and #bought == 0, "nothing asked, nothing bought")
  ok(shopStatus() == "That lot has gone. Linen Cloth at the Horde house: 2 lots to buy.", shopStatus())
  ok(shopRows() == "1 lot of 20 | 25c | 5s\n1 lot of 7 | 30c | 2s 10c", shopRows())
  -- And one that goes while the question is up.
  shopRow("1 lot of 20"):Click()
  page.buy:Click()
  ok(asking() == "Buy 20 Linen Cloth for 5s?", tostring(asking()))
  table.remove(auctions, 1)
  listed, listTotal = {}, 0
  TuppenceBuy.ok:Click()
  ok(#bought == 0 and asking() == nil, "nothing bought")
  advance(30)
  ok(shopStatus() == "That lot has gone. Linen Cloth at the Horde house: 1 lot to buy.", shopStatus())
""",
"a lot you can't pay for is said before anything is asked": r"""
  login(seed(MARKET))
  money = 399
  openAH("org", { lot(2589, 20, 400) })
  shopFor("linen")
  lotsOf("Linen Cloth")
  shopRow("1 lot of 20"):Click()
  local n = #queries
  TuppenceShopping.buy:Click()
  ok(asking() == nil and shopStatus() == "You don't have 4s.", shopStatus())
  ok(#queries == n and #bought == 0, "nothing sent")
  money = 400
  TuppenceShopping.buy:Click()
  ok(asking() == "Buy 20 Linen Cloth for 4s?", "enough is enough")
""",
"the shopping page shuts with the auction window, and its search stops": r"""
  local saved = seed(MARKET)
  saved.shop = { { name = "Mats", lines = { { i = 2589 }, { w = "bar" } } } }
  login(saved)
  openAH("org", { lot(2589, 20, 500), lot(12359, 1, 6000) })
  TuppenceShoppingTab:Click()
  shopSideRow("Mats"):Click()
  TuppenceShopping.goList:Click()
  out = {}
  closeAH()
  ok(not TuppenceShopping:IsShown() and TuppenceShoppingTab.selected == false, "shut")
  ok(printed() == "", "the page's own search stops without a word in chat: " .. printed())
  advance(30)
  openAH("org")
  ok(not TuppenceShopping:IsShown(), "and not up again by itself")
  TuppenceShoppingTab:Click()
  ok(shopRows() == "" and shopStatus() == "Pick a list at the left, or type what you are after.", shopStatus())
  -- With lots on show and a question up.
  shopFor("linen")
  lotsOf("Linen Cloth")
  shopRow("1 lot of 20"):Click()
  TuppenceShopping.buy:Click()
  closeAH()
  ok(asking() == nil, "the question goes with the window")
  openAH("org")
  TuppenceShoppingTab:Click()
  ok(shopRows() == "" and TuppenceShopping.back:IsShown() == false, "and the lots are forgotten: " .. shopRows())
  ok(shopStatus() == "Pick a list at the left, or type what you are after.", shopStatus())
""",
"a scan and a shopping search take turns": r"""
  local lots = {}
  for i = 1, 120 do lots[i] = lot(2589, 20, 1000) end
  login(seed(MARKET))
  allAt = math.huge                      -- the whole house isn't allowed, so the scan goes by pages
  openAH("org", lots)
  TuppenceShoppingTab:Click()
  cmd("scan")
  ok(scanningNow(), "a scan is under way")
  local n = #queries
  TuppenceShopping.search:Enter("linen")
  ok(shopStatus() == "A scan is running: wait for it, or stop it with its button.", shopStatus())
  ok(#queries == n, "nothing sent")
  advance(60)
  ok(not scanningNow(), "the scan ends")
  TuppenceShopping.search:Enter("linen")
  ok(scanningNow() and TuppenceQuickButton:IsEnabled() == false, "a shopping search holds the scan buttons")
  TuppenceShopping.go:Click()
  ok(shopStatus() == "A scan is running: wait for it, or stop it with its button.", "its own search too: " .. shopStatus())
  TuppenceScanButton:Click()             -- Stop
  ok(shopStatus() == "The search stopped.", shopStatus())
""",
"a silent house ends a shopping search and the reading of lots": r"""
  login(seed(MARKET))
  openAH("org", { lot(2589, 20, 400) })
  TuppenceShoppingTab:Click()
  answering = false
  TuppenceShopping.search:Enter("linen")
  advance(60)
  ok(shopStatus() == "The search stopped: the auction house stopped answering.", shopStatus())
  answering, busyUntil = true, 0
  shopFor("linen")
  answering = false
  shopRow("Linen Cloth"):Click()
  advance(60)
  ok(shopStatus() == "The lots couldn't be read: the auction house stopped answering.", shopStatus())
  ok(TuppenceShopping.back:IsShown(), "Back still leads to the results")
  TuppenceShopping.back:Click()
  ok(shopRows() == "Linen Cloth | 20 | 20c | - | -", shopRows())
""",
"the price window's row menu puts an item on a shopping list": r"""
  local saved = seed(MARKET)
  saved.shop = { { name = "Mats", lines = { { w = "bar" } } } }
  login(saved)
  cmd("")
  everything()
  rowOf("Dreamfoil"):Click("RightButton")
  ok(menu() == "Dreamfoil\nFavourite\nWatch\nGroups\nNew group with this...\nShopping lists\nAdd to Mats", menu())
  pick("Add to Mats")
  ok(#TuppenceDB.shop[1].lines == 2 and TuppenceDB.shop[1].lines[2].i == 13463, "added")
  rowOf("Dreamfoil"):Click("RightButton")
  ok(menu():find("Take off Mats", 1, true), menu())
  pick("Take off Mats")
  ok(#TuppenceDB.shop[1].lines == 1, "and taken off")
""",
"with debug on, the shopping page says what it sends": r"""
  login(seed(MARKET))
  cmd("debug")
  openAH("org", { lot(2589, 20, 500), lot(2589, 20, 400) })
  shopFor("linen")
  lotsOf("Linen Cloth")
  ok(printed():find("shopping: the tab is made from CharacterFrameTabButtonTemplate and put after the game's 3.", 1, true), printed())
  ok(printed():find("shopping: the page is on a window ? wide and ? high, 18 and 72 in from its top left.", 1, true), printed())
  ok(printed():find("shopping: 2 lots of Linen Cloth read", 1, true), printed())
  shopRow("1 lot of 20"):Click()
  TuppenceShopping.buy:Click()
  out = {}
  TuppenceBuy.ok:Click()
  ok(printed():find("shopping: PlaceAuctionBid(list, 2, 400).", 1, true), printed())
""",
"on Forever a result's lots come from a search for that item, and one is bought by its number": r"""
  forever()
  login(nil)
  money = 100000
  openAH("org", { lot(9778, 1, 7000, 845), lot(9778, 1, 5000, 845), lot(9778, 1, 5000, 845), lot(9778, 1, 0, 845), lot(9778, 1, 4000, 589),
                  { id = 9778, count = 1, buyout = 100, suffix = 845, mine = true } })
  shopFor("bandit")
  ok(shopRows() == "Bandit Buckler of the Bear | 4 | 1s | - | -\nBandit Buckler of the Monkey | 1 | 40s | - | -", shopRows())
  shopRow("Bandit Buckler of the Bear"):Click()
  ok(shopStatus() == "Reading the lots of Bandit Buckler of the Bear...", shopStatus())
  advance(5)
  ok(#searches == 1 and searches[1].itemID == 9778 and searches[1].itemSuffix == 845, "one search, for that item")
  ok(shopStatus() == "Bandit Buckler of the Bear at the Horde house: 3 lots to buy.", shopStatus())
  ok(shopRows() == "2 lots of 1 | 50s | 50s\n1 lot of 1 | 70s | 70s", shopRows())
  ok(shopNote() == "1 lot has no buyout and 1 is your own: not listed.", shopNote())
  local page = TuppenceShopping
  shopRow("2 lots of 1"):Click()
  ok(buyText() == "Buy 1 for 50s", buyText())
  page.buy:Click()
  ok(asking() == "Buy 1 Bandit Buckler of the Bear for 50s?", tostring(asking()))
  ok(#placed == 0, "nothing sent before the answer")
  out = {}
  TuppenceBuy.ok:Click()
  ok(#placed == 1 and placed[1].amount == 5000 and placed[1].aid == auctions[2].aid, "that auction, at its buyout")
  ok(shopStatus() == "Buying 1 Bandit Buckler of the Bear...", shopStatus())
  ok(page.buy:IsEnabled() == false, "one at a time")
  advance(2)
  ok(printed() == "Tuppence: bought 1 Bandit Buckler of the Bear for 50s.", printed())
  ok(money == 95000 and #bought == 1, "paid")
  ok(shopRows() == "1 lot of 1 | 50s | 50s\n1 lot of 1 | 70s | 70s", shopRows())
  ok(shopStatus() == "Bandit Buckler of the Bear at the Horde house: 2 lots to buy.", shopStatus())
  -- The other lot at that price is the next one bought.
  shopRow("1 lot of 1"):Click()
  page.buy:Click()
  TuppenceBuy.ok:Click()
  ok(#placed == 2 and placed[2].aid ~= placed[1].aid and placed[2].amount == 5000, "the other one")
""",
"on Forever a house that refuses a purchase is said, and the lots are read again": r"""
  forever()
  login(nil)
  openAH("org", { lot(9778, 1, 5000, 845), lot(9778, 1, 7000, 845) })
  shopFor("bandit")
  lotsOf("Bandit Buckler of the Bear")
  shopRow("1 lot of 1"):Click()
  TuppenceShopping.buy:Click()
  refuse = true
  out = {}
  TuppenceBuy.ok:Click()
  advance(10)
  ok(#bought == 0 and money == 1000000, "nothing bought")
  ok(shopStatus() == "The auction house refused that. Bandit Buckler of the Bear at the Horde house: 2 lots to buy.", shopStatus())
  ok(#searches == 2, "read again")
  -- No answer at all.
  refuse = false
  shopRow("1 lot of 1"):Click()
  TuppenceShopping.buy:Click()
  C_AuctionHouse.PlaceBid = function() end
  TuppenceBuy.ok:Click()
  advance(60)
  ok(shopStatus() == "The auction house didn't answer. Bandit Buckler of the Bear at the Horde house: 2 lots to buy.", shopStatus())
""",
"on Forever goods sold by the piece are bought by how many you want": r"""
  forever()
  login(nil)
  money = 100000
  openAH("org", { lot(2589, 20, 400), lot(2589, 200, 5000), lot(2589, 10, 300), lot(2589, 50, 1000),
                  { id = 2589, count = 5, buyout = 50, mine = true } })
  shopFor("linen")
  ok(shopRows() == "Linen Cloth | 285 | 10c | - | -", shopRows())
  lotsOf("Linen Cloth")
  local page = TuppenceShopping
  ok(shopStatus() == "Linen Cloth at the Horde house: 280 to buy.", shopStatus())
  ok(shopRows() == "70 | 20c | 14s\n200 | 25c | 64s\n10 | 30c | 67s", shopRows())
  ok(shopNote() == "5 are your own: not counted.", shopNote())
  ok(plain(page.headers[1]:GetText()) == "On sale" and plain(page.headers[4]:GetText()) == "To buy this far", "the goods' headings")
  ok(page.many:IsShown() and page.many:GetText() == "" and buyText() == "Buy", "how many is asked")
  shopRow("200"):Click()
  ok(page.many:GetText() == "270" and buyText() == "Buy 270 for about 64s", buyText())
  page.many:Type("100")
  ok(buyText() == "Buy 100 for about 21s 50c" and page.buy:IsEnabled(), buyText())
  page.buy:Click()
  ok(quoteAsks == 1 and shopStatus() == "Asking the house what 100 cost...", shopStatus())
  ok(asking() == nil and page.buy:IsEnabled() == false, "not asked before the house has said")
  advance(1)
  ok(asking() == "Buy 100 Linen Cloth for 21s 50c?", tostring(asking()))
  out = {}
  TuppenceBuy.ok:Click()
  ok(shopStatus() == "Buying 100 Linen Cloth...", shopStatus())
  advance(1)
  ok(printed() == "Tuppence: bought 100 Linen Cloth for 21s 50c.", printed())
  ok(money == 100000 - 2150 and bought[1].count == 100, "paid what the house said")
  advance(10)
  ok(shopRows() == "170 | 25c | 42s 50c\n10 | 30c | 45s 50c", shopRows())
  ok(shopStatus() == "Linen Cloth at the Horde house: 180 to buy.", shopStatus())
  ok(cancels == 0, "nothing to call off")
  page.back:Click()
  ok(shopRows() == "Linen Cloth | 185 | 10c | - | -", "its line among the results is brought up to date: " .. shopRows())
""",
"on Forever goods are not bought when the answer is no": r"""
  forever()
  login(nil)
  money = 100000
  openAH("org", { lot(2589, 20, 400), lot(2589, 200, 5000) })
  shopFor("linen")
  lotsOf("Linen Cloth")
  local page = TuppenceShopping
  page.buy:Click()
  ok(quoteAsks == 0, "no number, no purchase")
  page.many:Type("0")
  page.buy:Click()
  ok(shopStatus() == "Say how many to buy." and quoteAsks == 0, shopStatus())
  page.many:Type("lots")
  page.buy:Click()
  ok(quoteAsks == 0, "nor is a word")
  page.many:Type("221")
  page.buy:Click()
  ok(shopStatus() == "Only 220 are on sale." and quoteAsks == 0, shopStatus())
  page.many:Type("30")
  page.buy:Click()
  advance(1)
  ok(asking() == "Buy 30 Linen Cloth for 6s 50c?", tostring(asking()))
  TuppenceBuy.cancel:Click()
  ok(cancels == 1 and asking() == nil and #bought == 0, "Cancel calls the purchase off")
  ok(page.buy:IsEnabled(), "and another can be asked for")
  page.buy:Click()
  advance(1)
  TuppenceBuy:Hide()             -- Escape
  ok(cancels == 2 and #bought == 0, "so does Escape")
  -- The house can't quote.
  noQuote = true
  page.buy:Click()
  advance(1)
  ok(asking() == nil and shopStatus() == "The house can't sell that many right now.", shopStatus())
  noQuote = false
  -- The house refuses at the end.
  page.buy:Click()
  advance(1)
  refuse = true
  TuppenceBuy.ok:Click()
  advance(10)
  ok(#bought == 0 and money == 100000, "nothing bought")
  ok(shopStatus() == "The auction house refused that. Linen Cloth at the Horde house: 220 to buy.", shopStatus())
  -- Not enough gold, going by the lots listed.
  refuse, money = false, 100
  page.many:Type("30")
  local n = quoteAsks
  page.buy:Click()
  ok(shopStatus() == "You don't have 6s 50c." and quoteAsks == n, shopStatus())
""",
"on Forever lots that come a few at a time are all read": r"""
  forever()
  login(nil)
  searchBatch = 2
  openAH("org", { lot(9778, 1, 5000, 845), lot(9778, 1, 6000, 845), lot(9778, 1, 7000, 845), lot(9778, 1, 8000, 845), lot(9778, 1, 9000, 845) })
  shopFor("bandit")
  lotsOf("Bandit Buckler of the Bear")
  ok(shopStatus() == "Bandit Buckler of the Bear at the Horde house: 5 lots to buy.", shopStatus())
  ok(shopRows():find("1 lot of 1 | 90s | 90s", 1, true), shopRows())
""",
"on Forever a hidden price among the lots is passed over": r"""
  forever()
  login(nil)
  openAH("org", { lot(9778, 1, 5000, 845), { id = 9778, count = 1, buyout = 6000, suffix = 845, secret = true },
                  lot(2589, 20, 400), { id = 2589, count = 10, buyout = 300, secret = true } })
  shopFor("bandit")
  lotsOf("Bandit Buckler of the Bear")
  ok(shopRows() == "1 lot of 1 | 50s | 50s", shopRows())
  ok(shopNote() == "1 lot has no buyout: not listed.", shopNote())
  shopFor("linen")
  lotsOf("Linen Cloth")
  ok(shopRows() == "20 | 20c | 4s", shopRows())
""",
"on Forever a silent house ends the reading of lots": r"""
  forever()
  login(nil)
  openAH("org", { lot(9778, 1, 5000, 845) })
  shopFor("bandit")
  answering = false
  shopRow("Bandit Buckler of the Bear"):Click()
  advance(60)
  ok(shopStatus() == "The lots couldn't be read: the auction house stopped answering.", shopStatus())
  answering = true
  TuppenceShopping.back:Click()
  lotsOf("Bandit Buckler of the Bear")
  ok(shopRows() == "1 lot of 1 | 50s | 50s", shopRows())
""",
"with debug on, Forever's shopping page says what it sends and hears": r"""
  forever()
  login(nil)
  cmd("debug")
  openAH("org", { lot(9778, 1, 5000, 845), lot(2589, 20, 400) })
  shopFor("bandit")
  out = {}
  lotsOf("Bandit Buckler of the Bear")
  ok(printed():find("shopping: SendSearchQuery for item 9778, suffix 845, level 0.", 1, true), printed())
  ok(printed():find("shopping: ITEM_SEARCH_RESULTS_UPDATED: 1 auction of Bandit Buckler of the Bear.", 1, true), printed())
  shopRow("1 lot of 1"):Click()
  TuppenceShopping.buy:Click()
  out = {}
  TuppenceBuy.ok:Click()
  ok(printed():find("shopping: PlaceBid(" .. auctions[1].aid .. ", 5000).", 1, true), printed())
  advance(2)
  ok(printed():find("shopping: AUCTION_HOUSE_PURCHASE_COMPLETED", 1, true), printed())
  shopFor("linen")
  out = {}
  lotsOf("Linen Cloth")
  ok(printed():find("shopping: COMMODITY_SEARCH_RESULTS_UPDATED: 1 price of Linen Cloth.", 1, true), printed())
  TuppenceShopping.many:Type("5")
  TuppenceShopping.buy:Click()
  ok(printed():find("shopping: StartCommoditiesPurchase(2589, 5).", 1, true), printed())
  advance(1)
  ok(printed():find("shopping: COMMODITY_PRICE_UPDATED", 1, true), printed())
  TuppenceBuy.ok:Click()
  ok(printed():find("shopping: ConfirmCommoditiesPurchase(2589, 5).", 1, true), printed())
""",
"the page has two tabs at its left, Lists and Recent, and keeps the one used last": r"""
  login(seed(MARKET))
  openAH("org", {})
  TuppenceShoppingTab:Click()
  local page = TuppenceShopping
  ok(page.tabLists:GetText() == "Lists" and page.tabRecent:GetText() == "Recent", "two tabs")
  ok(page.tabLists.on == true and page.tabRecent.on == false, "Lists to start with")
  ok(shopSide():find("^Shopping lists"), shopSide())
  ok(page.add:IsShown() and page.addLabel:IsShown(), "the box for adding to a list is there")
  shopSideRow("Favourites"):Click()
  page.tabRecent:Click()
  ok(page.tabLists.on == false and page.tabRecent.on == true, "Recent is picked")
  ok(shopSide() == "Nothing searched for yet.", shopSide())
  ok(colorOf(shopSideRow("Nothing searched for yet.").label) == "0.5,0.5,0.5", "in grey")
  shopSideRow("Nothing searched for yet."):Click()
  shopSideRow("Nothing searched for yet."):Click("RightButton")
  ok(menu() == "" and #queries == 0, "and it does nothing")
  page.tabLists:Click()
  ok(shopSide():find("Favourites <", 1, true), "the list picked before is still picked: " .. shopSide())
  page.tabRecent:Click()
  ok(not page.add:IsShown() and not page.addLabel:IsShown(), "no box for adding to a list on Recent")
  ok(TuppenceDB.shopTab == "recent", "remembered")
  AuctionFrameTab1:Click()
  TuppenceShoppingTab:Click()
  ok(page.tabRecent.on == true and shopSide() == "Nothing searched for yet.", "still on Recent: " .. shopSide())
  local saved = TuppenceDB
  login(saved)
  openAH("org", {})
  TuppenceShoppingTab:Click()
  ok(TuppenceShopping.tabRecent.on == true and shopSide() == "Nothing searched for yet.", "and after a reload")
  TuppenceShopping.tabLists:Click()
  ok(TuppenceDB.shopTab == "lists" and shopSide():find("^Shopping lists"), shopSide())
  ok(TuppenceShopping.add:IsShown(), "the box is back")
  local odd = seed(MARKET)
  odd.shopTab = "junk"
  login(odd)
  ok(TuppenceDB.shopTab == "lists", "an odd tab is Lists")
""",
"a search typed into the box is remembered, newest first, once each, and twenty at most": r"""
  local saved = seed(MARKET)
  saved.shop = { { name = "Mats", lines = { { i = 2589 }, { w = "bar" } } } }
  login(saved)
  openAH("org", { lot(2589, 20, 500), lot(14047, 20, 9000) })
  shopFor("rune")
  shopFor("linen")
  local page = TuppenceShopping
  page.tabRecent:Click()
  ok(shopSide() == "linen\nrune\nClear recent", shopSide())
  shopFor("  RUNE ")
  ok(shopSide() == "RUNE\nlinen\nClear recent", "once each, as last typed: " .. shopSide())
  ok(#TuppenceDB.recent == 2 and TuppenceDB.recent[1] == "RUNE" and TuppenceDB.recent[2] == "linen", "saved")
  page.search:SetText("")
  page.go:Click()
  page.search:SetText(string.rep("x", 64))
  page.go:Click()
  ok(shopSide() == "RUNE\nlinen\nClear recent", "nothing that wasn't searched for: " .. shopSide())
  page.search:Enter("cloth")
  page.search:Enter("thorium")
  ok(shopStatus() == "A scan is running: wait for it, or stop it with its button.", shopStatus())
  advance(30)
  ok(shopSide() == "cloth\nRUNE\nlinen\nClear recent", "a search the house was too busy for isn't kept: " .. shopSide())
  page.tabLists:Click()
  shopSideRow("Mats"):Click()
  page.goList:Click()
  advance(30)
  shopSideRow("bar"):Click()
  advance(30)
  ok(#TuppenceDB.recent == 3, "searching a list or a line of one isn't kept: " .. #TuppenceDB.recent)
  shiftClick(link(12359))
  page.go:Click()
  advance(30)
  ok(TuppenceDB.recent[1] == "Thorium Bar", "a shift-clicked item's name is: " .. tostring(TuppenceDB.recent[1]))
  for i = 1, 22 do
    page.search:Enter("word " .. i)
    advance(30)
  end
  ok(#TuppenceDB.recent == 20 and TuppenceDB.recent[1] == "word 22" and TuppenceDB.recent[20] == "word 3", "twenty, newest first")
  page.tabRecent:Click()
  ok(shopSide():find("^word 22\nword 21\n"), shopSide())
  ok(#TuppenceShopping.side.rows == 12, "twelve rows on Classic Era: " .. #TuppenceShopping.side.rows)
  page.side.frame:Wheel(-1)
  ok(shopSide():find("^word 19\n"), "it scrolls: " .. shopSide())
  page.side.frame:Wheel(-10)
  ok(shopSide():find("word 3\nClear recent$"), "to Clear recent at the end: " .. shopSide())
""",
"a recent search runs again with a click, and the right button adds it to a list or forgets it": r"""
  local saved = seed(MARKET)
  saved.shop = { { name = "Mats", lines = { { w = "bar" } } }, { name = "Bags", lines = {}, recipes = {} } }
  saved.recent = { "rune", "linen" }
  login(saved)
  openAH("org", { lot(2589, 20, 500), lot(14047, 20, 9000) })
  TuppenceShoppingTab:Click()
  local page = TuppenceShopping
  page.tabRecent:Click()
  ok(shopSide() == "rune\nlinen\nClear recent", shopSide())
  shopSideRow("linen"):Click()
  ok(page.search:GetText() == "linen" and shopStatus() == "Searching the Horde house...", shopStatus())
  ok(shopSide() == "linen\nrune\nClear recent", "to the top at once: " .. shopSide())
  advance(30)
  ok(shopRows() == "Linen Cloth | 20 | 25c | - | -", shopRows())
  ok(shopSide() == "linen\nrune\nClear recent", "to the top: " .. shopSide())
  shopSideRow("rune"):Click("RightButton")
  ok(menu() == "rune\nAdd to Mats\nAdd to a new list...\nForget this one", "shopping lists, not recipe lists: " .. menu())
  pick("Add to Mats")
  ok(shopStatus() == "rune is on Mats now.", shopStatus())
  ok(#TuppenceDB.shop[1].lines == 2 and TuppenceDB.shop[1].lines[2].w == "rune", "added")
  shopSideRow("rune"):Click("RightButton")
  pick("Add to Mats")
  ok(shopStatus() == "rune is already on Mats." and #TuppenceDB.shop[1].lines == 2, shopStatus())
  shopSideRow("rune"):Click("RightButton")
  pick("Add to a new list...")
  ok(TuppencePrompt:IsShown(), "asks for a name")
  TuppencePrompt.box:Enter("mats")
  ok(TuppencePrompt.error:GetText() == "there is already a shopping list called Mats.", TuppencePrompt.error:GetText())
  TuppencePrompt.box:Enter("Cloth")
  ok(not TuppencePrompt:IsShown() and #TuppenceDB.shop == 3, "made")
  local cloth = TuppenceDB.shop[3]
  ok(cloth.name == "Cloth" and #cloth.lines == 1 and cloth.lines[1].w == "rune", "with the search on it")
  ok(shopStatus() == "rune is on Cloth now.", shopStatus())
  ok(page.tabRecent.on == true and shopSide() == "linen\nrune\nClear recent", "still on Recent: " .. shopSide())
  page.tabLists:Click()
  ok(shopSide():find("Cloth <", 1, true), "and the new list is picked: " .. shopSide())
  page.tabRecent:Click()
  local lines = {}
  for i = 1, 59 do lines[i] = { w = "w" .. i } end
  lines[60] = { w = "w60" }
  TuppenceDB.shop[1].lines = lines
  shopSideRow("linen"):Click("RightButton")
  pick("Add to Mats")
  ok(shopStatus() == "A shopping list holds 60 lines at most.", shopStatus())
  shopSideRow("linen"):Click("RightButton")
  pick("Forget this one")
  ok(shopSide() == "rune\nClear recent" and #TuppenceDB.recent == 1, shopSide())
  shopSideRow("Clear recent"):Click()
  ok(shopSide() == "Nothing searched for yet." and #TuppenceDB.recent == 0, shopSide())
  ok(shopStatus() == "Recent searches cleared.", shopStatus())
""",
"a search the game won't start isn't kept as a recent one": r"""
  login(nil)
  openAH("odd", {})
  shopFor("linen")
  ok(shopStatus():find("can't tell which auction house", 1, true), shopStatus())
  ok(#TuppenceDB.recent == 0, "not kept")
""",
"saved recent searches of an odd shape are mended": r"""
  local saved = seed(MARKET)
  saved.recent = { "Ok", 5, "", string.rep("x", 64), "OK", "a|b", {}, "  padded  " }
  for i = 1, 25 do saved.recent[#saved.recent + 1] = "more " .. i end
  login(saved)
  local r = TuppenceDB.recent
  ok(#r == 20 and r[1] == "Ok" and r[2] == "padded" and r[3] == "more 1" and r[20] == "more 18", table.concat(r, ","))
  saved = seed(MARKET)
  saved.recent = "junk"
  login(saved)
  ok(type(TuppenceDB.recent) == "table" and #TuppenceDB.recent == 0, "a list to start with")
  login(nil)
  ok(type(TuppenceDB.recent) == "table" and #TuppenceDB.recent == 0, "and for a new player")
""",
"Forever's page has the tabs too": r"""
  forever()
  login(seed(MARKET))
  openAH("org", {})
  TuppenceShoppingTab:Click()
  local page = TuppenceShopping
  ok(#page.side.rows == 19, "nineteen rows on Forever: " .. #page.side.rows)
  page.tabRecent:Click()
  ok(shopSide() == "Nothing searched for yet.", shopSide())
""",
"a shift-clicked item goes onto the picked list while the box under it has the cursor": r"""
  login(seed(THREE))
  cmd("shop Mats")
  openAH("org", {})
  TuppenceShoppingTab:Click()
  shopSideRow("Mats"):Click()
  local page = TuppenceShopping
  page.add:SetFocus()
  shiftClick(link(2589))
  ok(#TuppenceDB.shop[1].lines == 1 and TuppenceDB.shop[1].lines[1].i == 2589, "added")
  ok(shopStatus() == "Linen Cloth is on Mats now." and shopSide():find("In Mats\nLinen Cloth", 1, true), shopStatus())
  ok(page.search:GetText() == "", "and nowhere else")
  shiftClick("|cff71d5ff|Hspell:133|h[Fireball]|h|r")
  ok(#TuppenceDB.shop[1].lines == 1 and shopStatus() == "Linen Cloth is on Mats now.", "a spell's link is left alone: " .. shopStatus())
  page.add:SetFocus()
  AuctionFrameTab1:Click()
  shiftClick(link(12359))
  ok(#TuppenceDB.shop[1].lines == 1 and page.search:GetText() == "", "nor anything once the page is shut")
""",
"a shift-clicked item's name goes into the page's search box, unless chat is being typed in": r"""
  for _, f in ipairs({ false, true }) do
    if f then forever() end
    ok(type(ChatEdit_InsertLink) == "function", "the old name is there too, and nothing in the game calls it")
  end
  login(nil)
  openAH("org", {})
  TuppenceShoppingTab:Click()
  local page = TuppenceShopping
  shiftClick(link(2589))
  ok(page.search:GetText() == "Linen Cloth", "as the game does with its own search box: " .. page.search:GetText())
  page.search:SetFocus()
  shiftClick(link(12359))
  ok(page.search:GetText() == "Thorium Bar", "over what was there: " .. page.search:GetText())
  page.search:ClearFocus()
  typing = true
  shiftClick(link(2589))
  ok(page.search:GetText() == "Thorium Bar" and chatText == link(2589), "it went to chat, and only there: " .. page.search:GetText())
""",
"without ChatFrameUtil's link call the page still opens, and with the old one alone it listens to that": r"""
  ChatFrameUtil.InsertLink, ChatFrameUtil.GetActiveWindow = nil
  login(nil)
  openAH("org", {})
  TuppenceShoppingTab:Click()
  ChatEdit_InsertLink(link(2589))
  ok(TuppenceShopping.search:GetText() == "Linen Cloth", TuppenceShopping.search:GetText())
""",
"with no link call at all the page still opens": r"""
  ChatFrameUtil.InsertLink, ChatEdit_InsertLink = nil
  login(seed(MARKET))
  cmd("debug")
  openAH("org", { lot(2589, 20, 400) })
  out = {}
  TuppenceShoppingTab:Click()
  ok(TuppenceShopping:IsShown(), "open")
  ok(printed():find("shift-clicked items can't be caught here", 1, true), printed())
  cmd("debug")
  TuppenceShopping.search:Enter("linen")
  advance(30)
  out = {}
  shopRow("Linen Cloth"):Click(nil, "shift")
  ok(printed() == "" and TuppenceShopping.back:IsShown() == false, "a shift-click does nothing: " .. printed())
""",
"a shift-click on a row of the price window links its item in chat": r"""
  login(seed(MARKET))
  cmd("")
  everything()
  typing = true
  rowOf("Linen Cloth"):Click(nil, "shift")
  ok(chatText == link(2589), "the item's own link: " .. chatText)
  chatText = ""
  rowOf("Linen Cloth"):Click()
  ok(chatText == "", "a plain click links nothing")
  rowOf("Linen Cloth"):Click("RightButton", "shift")
  ok(chatText == "" and TuppenceMenu:IsShown(), "and a right-click is still the menu")
""",
"a shift-click on the shopping page links a result, its lots and an item on a list": r"""
  login(seed(MARKET))
  cmd("shop Mats " .. link(12359))
  openAH("org", { lot(2589, 20, 400) })
  shopFor("linen")
  typing = true
  shopRow("Linen Cloth"):Click(nil, "shift")
  ok(chatText == link(2589) and TuppenceShopping.back:IsShown() == false, "a result, without opening its lots: " .. chatText)
  typing = false
  lotsOf("Linen Cloth")
  typing, chatText = true, ""
  shopRow("1 lot of 20"):Click(nil, "shift")
  ok(chatText == link(2589) and TuppenceShopping.buy:IsEnabled() == false, "a lot, without picking it: " .. chatText)
  shopSideRow("Mats"):Click()
  chatText = ""
  shopSideRow("Thorium Bar"):Click(nil, "shift")
  ok(chatText == link(12359) and not scanningNow(), "an item on a list, without a search: " .. chatText)
""",
"a shift-click on an item the game hasn't loaded says so": r"""
  ITEMS[2589].cached = false
  login(seed(MARKET))
  cmd("")
  everything()
  typing = true
  out = {}
  rowOf("Linen Cloth"):Click(nil, "shift")
  ok(chatText == "" and printed() == "Tuppence: the game hasn't loaded Linen Cloth yet. Try again in a moment.", printed())
  advance(2)
  rowOf("Linen Cloth"):Click(nil, "shift")
  ok(chatText == link(2589), "then it links: " .. chatText)
""",
"the player's own lot of the same size and price is never the one bought": r"""
  login(seed(MARKET))
  openAH("org", { { id = 2589, count = 20, buyout = 400, mine = true }, lot(2589, 20, 400) })
  shopFor("linen")
  lotsOf("Linen Cloth")
  ok(shopRows() == "1 lot of 20 | 20c | 4s" and shopNote() == "1 lot is your own: not listed.", shopRows() .. " / " .. shopNote())
  shopRow("1 lot of 20"):Click()
  TuppenceShopping.buy:Click()
  TuppenceBuy.ok:Click()
  ok(#bought == 1 and bought[1].mine ~= true, "the other seller's lot")
""",
"shutting the shopping page stops its search": r"""
  login(seed(MARKET))
  openAH("org", { lot(2589, 20, 400) })
  TuppenceShoppingTab:Click()
  TuppenceShopping.search:Enter("linen")
  ok(scanningNow(), "searching")
  out = {}
  AuctionFrameTab1:Click()
  ok(not scanningNow() and printed() == "", "stopped, without a word in chat: " .. printed())
  advance(30)
  ok(realm().H.qat == nil, "and nothing saved")
  TuppenceShoppingTab:Click()
  ok(shopStatus() == "The search stopped." and shopRows() == "", shopStatus())
""",
"a shopping search tells of a watched price only when it changed": r"""
  local saved = seed(MARKET)
  saved.watch = { [2589] = true }
  login(saved)
  openAH("org", { lot(2589, 20, 400) })
  TuppenceShoppingTab:Click()
  out = {}
  TuppenceShopping.search:Enter("linen")
  advance(30)
  ok(printed() == "", "the same price as before: " .. printed())
  auctions = { lot(2589, 20, 500) }
  out = {}
  TuppenceShopping.search:Enter("linen")
  advance(30)
  ok(printed():find("watch list, Horde: 1 price changed.", 1, true) and printed():find("Linen Cloth: 20c to 25c", 1, true), printed())
""",
"on Forever a search for lots waits until the house will take it": r"""
  forever()
  login(nil)
  openAH("org", { lot(9778, 1, 5000, 845) })
  shopFor("bandit")
  browse.readyAt = now + 5
  shopRow("Bandit Buckler of the Bear"):Click()
  advance(2)
  ok(#searches == 0, "not sent while the house isn't ready")
  advance(10)
  ok(#searches == 1 and browse.dropped == 0 and shopRows() == "1 lot of 1 | 50s | 50s", shopRows())
""",
"on Forever a new search takes over from lots being read, but not from a purchase under way": r"""
  forever()
  login(nil)
  openAH("org", { lot(9778, 1, 5000, 845), lot(2589, 20, 400) })
  shopFor("bandit")
  shopRow("Bandit Buckler of the Bear"):Click()
  TuppenceShopping.search:Enter("linen")       -- before the lots have come
  advance(30)
  ok(shopRows() == "Linen Cloth | 20 | 20c | - | -" and TuppenceShopping.back:IsShown() == false, shopRows())
  ok(shopStatus() == '"linen" at the Horde house: 1 item on sale.', shopStatus())
  -- A purchase the house hasn't answered yet holds everything else.
  shopFor("bandit")
  lotsOf("Bandit Buckler of the Bear")
  shopRow("1 lot of 1"):Click()
  TuppenceShopping.buy:Click()
  C_AuctionHouse.PlaceBid = function() end
  TuppenceBuy.ok:Click()
  local n = #browse.sent
  TuppenceShopping.search:Enter("linen")
  ok(shopStatus() == "Wait for the auction house to answer first." and #browse.sent == n, shopStatus())
  -- Someone else's purchase isn't taken for it.
  out = {}
  fire("AUCTION_HOUSE_PURCHASE_COMPLETED", 999)
  ok(printed() == "" and TuppenceShopping.buy:IsEnabled() == false, "still waiting: " .. printed())
  fire("AUCTION_HOUSE_PURCHASE_COMPLETED", auctions[1].aid)
  ok(printed() == "Tuppence: bought 1 Bandit Buckler of the Bear for 50s.", printed())
""",
"on Classic Era a new search takes over from lots being read": r"""
  login(seed(MARKET))
  openAH("org", { lot(2589, 20, 400), lot(14047, 20, 9000) })
  shopFor("linen")
  shopRow("Linen Cloth"):Click()
  out = {}
  TuppenceShopping.search:Enter("rune")
  advance(30)
  ok(shopRows() == "Runecloth | 20 | 4s 50c | 3s 75c | 9s" and TuppenceShopping.back:IsShown() == false, shopRows())
  ok(printed() == "", printed())
""",
"a purchase the game blocks is said, and the page goes on": r"""
  login(seed(MARKET))
  openAH("org", { lot(2589, 20, 400) })
  local real = PlaceAuctionBid
  PlaceAuctionBid = function() fire("ADDON_ACTION_BLOCKED", "Tuppence", "UNKNOWN()") end
  shopFor("linen")
  lotsOf("Linen Cloth")
  shopRow("1 lot of 20"):Click()
  TuppenceShopping.buy:Click()
  out = {}
  TuppenceBuy.ok:Click()
  ok(printed() == "" and not TuppenceBuy:IsShown(), "no word of a buyout that wasn't sent: " .. printed())
  advance(30)
  ok(shopStatus():find("The game blocked that purchase: buy it on the game's own tab. Linen Cloth at the Horde house", 1, true), shopStatus())
  -- Another addon's blocked call is none of ours.
  PlaceAuctionBid = function(...) fire("ADDON_ACTION_BLOCKED", "Other", "UNKNOWN()"); real(...) end
  shopRow("1 lot of 20"):Click()
  TuppenceShopping.buy:Click()
  TuppenceBuy.ok:Click()
  ok(#bought == 1 and printed():find("buyout sent", 1, true), printed())
""",
"on Forever a purchase the game blocks is said, and the page goes on": r"""
  forever()
  login(nil)
  openAH("org", { lot(2589, 200, 2000), lot(9778, 1, 5000, 845) })
  local function block() fire("ADDON_ACTION_BLOCKED", "Tuppence", "UNKNOWN()") end
  local start, bid = C_AuctionHouse.StartCommoditiesPurchase, C_AuctionHouse.PlaceBid
  C_AuctionHouse.StartCommoditiesPurchase, C_AuctionHouse.PlaceBid = block, block
  shopFor("linen")
  lotsOf("Linen Cloth")
  TuppenceShopping.many:SetText("5")
  TuppenceShopping.buy:Click()
  ok(shopStatus():find("The game blocked that purchase", 1, true) and TuppenceShopping.buy:IsEnabled(), shopStatus())
  C_AuctionHouse.StartCommoditiesPurchase = start
  TuppenceShopping.buy:Click()
  advance(5)
  ok(TuppenceBuy:IsShown(), "a second try gets its price")
  TuppenceBuy.cancel:Click()
  shopFor("bandit")
  lotsOf("Bandit Buckler of the Bear")
  shopRow("1 lot of 1"):Click()
  TuppenceShopping.buy:Click()
  out = {}
  TuppenceBuy.ok:Click()
  advance(30)
  ok(shopStatus():find("The game blocked that purchase", 1, true) and printed() == "", shopStatus() .. printed())
""",
"on Forever a lot put up by another of the account's characters is not for buying": r"""
  forever()
  login(nil)
  openAH("org", { lot(9778, 1, 5000, 845), { id = 9778, count = 1, buyout = 4000, suffix = 845, account = true } })
  shopFor("bandit")
  lotsOf("Bandit Buckler of the Bear")
  ok(shopRows() == "1 lot of 1 | 50s | 50s" and shopNote() == "1 lot is your own: not listed.", shopRows() .. " / " .. shopNote())
""",
# ---- 0.7.0: sending the prices to the website ----
"on Forever the file to upload is said to be in Forever's folder": r'''
  forever()
  login(nil)
  panel():Show()
  for _, o in ipairs({ panel().steps:GetText(), cmd("export") }) do
    ok(o:find("_forever_/WTF/Account/<your account>/SavedVariables/Tuppence.lua", 1, true), o)
    ok(not o:find("_classic_era_", 1, true), o)
  end
''',
"the settings page has the website's address to copy, the steps and Save now": r'''
  login(seed(THREE))
  panel():Show()
  local p = panel()
  ok(p.about:GetText() == "https://tuppence.wispy-nook.casa/docs/", "a page anyone can open: " .. p.about:GetText())
  ok(p.site:GetText() == "https://tuppence.wispy-nook.casa", "where to upload: " .. p.site:GetText())
  ok(p.filters:GetText() == "https://tuppence.wispy-nook.casa/docs/filters/", p.filters:GetText())
  ok(p.guide:GetText() == "https://tuppence.wispy-nook.casa/docs/importing/", p.guide:GetText())
  local steps = p.steps:GetText()
  for _, w in ipairs({ "Scan", "Save now", "/reload", "upload Tuppence.lua", "Imports page",
                       "_classic_era_/WTF/Account/<your account>/SavedVariables/Tuppence.lua", "no prices" }) do
    ok(steps:find(w, 1, true), w .. " is in the steps: " .. steps)
  end
  ok(not steps:find("script"), "no script to run: " .. steps)
  ok(p.save:GetText() == "Save now", p.save:GetText())
  out = {}
  p.save:Click()
  ok(reloads == 1, "it reloads, which writes the file")
''',
"a click in an address box picks all of it, and typing doesn't change it": r'''
  login(nil)
  panel():Show()
  for _, b in ipairs({ panel().about, panel().guide, panel().filters, panel().site }) do
    local was = b:GetText()
    b.lit = false
    b.scripts.OnEditFocusGained(b)
    ok(b.lit == true, "all of it is picked, ready for Ctrl+C")
    b.lit = false
    b:Type("x")
    ok(b:GetText() == was and b.lit == true, "typing over it puts the address back: " .. b:GetText())
    b:SetFocus()
    b.scripts.OnEscapePressed(b)
    ok(b:HasFocus() == false, "Escape leaves the box")
    b.scripts.OnEditFocusLost(b)
    ok(b.lit == false, "and nothing stays picked")
  end
''',
"Save now doesn't cut off a scan": r'''
  login(nil)
  openAH("org", { lot(2589, 20, 400) })
  cmd("scan")
  ok(scanningNow(), "scanning")
  panel():Show()
  out = {}
  panel().save:Click()
  ok(reloads == 0 and scanningNow(), "the scan goes on")
  ok(printed() == "Tuppence: a scan is running, and its prices are only kept once it ends. Press Save now after it, or stop it first.", printed())
  advance(30)
  panel().save:Click()
  ok(reloads == 1, "after it, it saves")
''',
"Save now falls back on the older reload call, and says so when there is none": r'''
  login(nil)
  panel():Show()
  C_UI = nil
  local old = 0
  ReloadUI = function() old = old + 1 end
  panel().save:Click()
  ok(old == 1, "ReloadUI")
  ReloadUI = nil
  out = {}
  panel().save:Click()
  ok(printed() == "Tuppence: type /reload to save: the button can't do it here.", printed())
''',
"/tuppence export says how to send the prices to the website": r'''
  login(nil)
  local o = cmd("export")
  for _, w in ipairs({ "https://tuppence.wispy-nook.casa/docs/\n", "https://tuppence.wispy-nook.casa/docs/importing/", "/reload",
                       "sign in at https://tuppence.wispy-nook.casa and",
                       "upload Tuppence.lua", "Imports page", "/tuppence settings", "no prices",
                       "_classic_era_/WTF/Account/<your account>/SavedVariables/Tuppence.lua" }) do
    ok(o:find(w, 1, true), w .. " is said: " .. o)
  end
  ok(not o:find("script"), "no script to run: " .. o)
  for _, l in ipairs(out) do ok(#l <= 255, "fits a chat line") end
  ok(reloads == 0, "it only tells")
  ok(cmd("help"):find("/tuppence export  -  ", 1, true), "help lists it")
''',
"a recipe picked in the profession window goes onto a recipe list": r"""
  login(nil)
  ok(recipeButton() == nil, "no window, no button")
  openProfession("Tailoring", TAILOR)
  local b = recipeButton()
  ok(b and b:GetParent() == TradeSkillFrame and b:GetText() == "Add to Tuppence", "a button on the window")
  openProfession("Tailoring", TAILOR)
  ok(recipeButton() == b, "one button, however often the window opens")
  out = {}
  b:Click()
  ok(printed() == "Tuppence: pick a recipe in the window first." and menu() == "", printed())
  pickRecipe("Cloth")
  out = {}
  b:Click()
  ok(printed() == "Tuppence: pick a recipe in the window first.", "a heading isn't a recipe: " .. printed())
  pickRecipe("Red Linen Robe")
  b:Click()
  ok(menu() == "Red Linen Robe\nNew list: Tailoring\nNew recipe list...", menu())
  out = {}
  pick("New list: Tailoring")
  ok(printed() == "Tuppence: Red Linen Robe is on Tailoring now.", printed())
  local list = TuppenceDB.shop[1]
  ok(list.name == "Tailoring" and #list.lines == 0 and #list.recipes == 1, "a list of its own kind")
  local r = list.recipes[1]
  ok(r.name == "Red Linen Robe" and r.n == 1 and #r.mats == 3 and r.mats[1].i == 2589 and r.mats[1].n == 8 and r.mats[3].i == 2604, "with its materials")
  -- Again is one more of it. Another goes beside it.
  b:Click()
  ok(menu() == "Red Linen Robe\nAdd to Tailoring\nNew recipe list...", menu())
  out = {}
  pick("Add to Tailoring")
  ok(printed() == "Tuppence: Tailoring has Red Linen Robe 2 times now.", printed())
  ok(#list.recipes == 1 and list.recipes[1].n == 2, "counted, not listed twice")
  local o = addRecipe("Linen Bag", "Add to Tailoring")
  ok(o == "Tuppence: Linen Bag is on Tailoring now." and #list.recipes == 2, o)
  -- A list by a name of the player's own.
  addRecipe("Linen Bag", "New recipe list...")
  TuppencePrompt.box:SetText("tailoring")
  TuppencePrompt.ok:Click()
  ok(TuppencePrompt.error:GetText() == "there is already a recipe list called Tailoring.", TuppencePrompt.error:GetText())
  TuppencePrompt.box:SetText("Bags")
  TuppencePrompt.ok:Click()
  ok(TuppenceDB.shop[2].name == "Bags" and TuppenceDB.shop[2].recipes[1].name == "Linen Bag", "made and given the recipe")
""",
"a recipe's materials are added up, and what the game can't tell yet is said": r"""
  login(nil)
  openProfession("Tailoring", { { name = "Odd", mats = { { 2589, 2 }, { 2320, 1 }, { 2589, 3 } } }, { name = "Nothing", mats = {} } })
  addRecipe("Odd", "New list: Tailoring")
  local mats = TuppenceDB.shop[1].recipes[1].mats
  ok(#mats == 2 and mats[1].n == 5 and mats[2].n == 1, "one line for each material")
  local o = addRecipe("Nothing")
  ok(menu() == "", "no menu for a recipe that takes nothing")
  pickRecipe("Nothing")
  out = {}
  recipeButton():Click()
  ok(printed() == "Tuppence: Nothing takes no materials.", printed())
  unloaded(true)
  pickRecipe("Odd")
  out = {}
  recipeButton():Click()
  ok(printed() == "Tuppence: the game hasn't loaded what Odd takes yet. Try again in a moment." and menu() == "", printed())
""",
"enchanting's own window has the button too": r"""
  login(nil)
  openProfession("Enchanting", { { name = "Enchant Bracer", mats = { { 10940, 2 } } } }, "craft")
  ok(recipeButton() == nil and recipeButton("TuppenceRecipeCraft"):GetParent() == CraftFrame, "on that window only")
  local o = addRecipe("Enchant Bracer", "New list: Enchanting", "TuppenceRecipeCraft")
  ok(o == "Tuppence: Enchant Bracer is on Enchanting now.", o)
  local m = TuppenceDB.shop[1].recipes[1].mats
  ok(#m == 1 and m[1].i == 10940 and m[1].n == 2, "with its dust")
""",
"on Forever the recipe comes from its one window, without the optional materials": r"""
  forever()
  login(nil)
  openProfession("Tailoring", { { name = "Red Linen Robe", mats = { { 2589, 8 }, { 14047, 1, optional = true }, { 2604, 1 } } } })
  local b = recipeButton()
  ok(b and b:GetParent() == ProfessionsFrame.CraftingPage, "shown with the page of recipes only")
  b:Click()
  ok(menu() == "", "nothing is picked")
  local o = addRecipe("Red Linen Robe", "New list: Tailoring")
  ok(o == "Tuppence: Red Linen Robe is on Tailoring now.", o)
  local m = TuppenceDB.shop[1].recipes[1].mats
  ok(#m == 2 and m[1].i == 2589 and m[1].n == 8 and m[2].i == 2604, "what it must have")
""",
"a window the game doesn't have as expected gets no button and no error": r"""
  forever()
  login(nil)
  fire("TRADE_SKILL_SHOW")
  advance(1)
  ok(recipeButton() == nil, "nothing to put it on")
  ProfessionsFrame = CreateFrame("Frame", "ProfessionsFrame", UIParent)
  ProfessionsFrame.CraftingPage = false
  fire("TRADE_SKILL_SHOW")
  ok(recipeButton() == nil, "nor here")
""",
"searching a recipe list says how many of each material to buy": r"""
  local saved = seed(MARKET)
  saved.shop = { robes(2, 4) }
  login(saved)
  bags, bank = { [2589] = 10, [2320] = 6 }, { [2589] = 5, [2320] = 3 }
  openAH("org", { lot(2589, 20, 500), lot(2589, 10, 300), lot(2320, 5, 50) })
  TuppenceShoppingTab:Click()
  ok(shopSide() == "Shopping lists\n+ New list...\nRecipe lists\nTailoring\n+ New recipe list...\nYour item lists\nFavourites\nWatch list", shopSide())
  shopSideRow("Tailoring"):Click()
  ok(shopSide():find("\nTailoring <\n", 1, true) and shopSide():find("In Tailoring\n2x Red Linen Robe\n4x Linen Bag", 1, true), shopSide())
  TuppenceShopping.goList:Click()
  advance(30)
  -- 40 cloth less 15; 6 thread, and 9 are there; 2 dye, none on sale.
  ok(shopStatus() == "Tailoring at the Horde house: 1 item on sale, 1 not.", shopStatus())
  ok(toBuy() == "Coarse Thread 0, Linen Cloth 25, Red Dye 2", toBuy())
  ok(TuppenceShopping.needHead:GetText() == "To buy", "the column has a heading")
  ok(shopRows() == "Coarse Thread | - | - | - | -\nLinen Cloth | 30 | 25c | - | -\nRed Dye | none | - | - | -", shopRows())
  ok(#queries == 2, "what the player has enough of isn't looked for: " .. #queries)
  ok(shopNote() == "About 6s 25c for what is on sale, at its lowest prices.", shopNote())
  shopRow("Coarse Thread"):Click()
  ok(shopStatus() == "You have all the Coarse Thread you need: it wasn't looked for.", shopStatus())
  TuppenceDB.shop[1].recipes[2].n = 20
  shopSideRow("4x Linen Bag").plus:Click()
  shopRow("Coarse Thread"):Click()
  ok(shopStatus() == "Coarse Thread wasn't looked for yet: press Search the list again.", shopStatus())
  TuppenceDB.shop[1].recipes[2].n = 5
  shopSideRow("21x Linen Bag").less:Click()
  -- The tooltip says where the number comes from.
  shopRow("Linen Cloth").scripts.OnEnter(shopRow("Linen Cloth"))
  ok(tipOf(GameTooltip):find("The recipes take 40. You have 15.", 1, true), tipOf(GameTooltip))
  -- A search of another kind has no such column.
  shopFor("linen")
  ok(toBuy() == "Linen Cloth " and TuppenceShopping.needHead:GetText() == "" and shopNote() == "Click an item for its lots.", toBuy() .. shopNote())
""",
"with everything on sale the note has the price of it all": r"""
  local saved = seed({})
  saved.shop = { robes(1) }
  login(saved)
  openAH("org", { lot(2589, 20, 500), lot(2320, 5, 50), lot(2604, 1, 200) })
  TuppenceShoppingTab:Click()
  shopSideRow("Tailoring"):Click()
  TuppenceShopping.goList:Click()
  advance(30)
  ok(shopNote() == "About 4s 10c for all of it, at the lowest prices.", shopNote())
""",
"how often each recipe is made is changed on the page, and the numbers follow": r"""
  local saved = seed({})
  saved.shop = { robes(2, 4) }
  login(saved)
  openAH("org", { lot(2589, 20, 500), lot(2320, 5, 50), lot(2604, 1, 200) })
  TuppenceShoppingTab:Click()
  shopSideRow("Tailoring"):Click()
  TuppenceShopping.goList:Click()
  advance(30)
  ok(toBuy() == "Coarse Thread 6, Linen Cloth 40, Red Dye 2", toBuy())
  local row = shopSideRow("2x Red Linen Robe")
  ok(row.less:IsShown() and row.plus:IsShown() and not shopSideRow("Tailoring").less:IsShown(), "only a recipe has the two buttons")
  row.plus:Click()
  ok(TuppenceDB.shop[1].recipes[1].n == 3 and toBuy() == "Coarse Thread 7, Linen Cloth 48, Red Dye 3", toBuy())
  row = shopSideRow("3x Red Linen Robe")
  row.less:Click() row.less:Click() row.less:Click()
  ok(TuppenceDB.shop[1].recipes[1].n == 1 and toBuy() == "Coarse Thread 5, Linen Cloth 32, Red Dye 1", "one at the least: " .. toBuy())
  shopSideRow("4x Linen Bag"):Click("RightButton")
  ok(menu() == "4x Linen Bag\nTake off the list", menu())
  pick("Take off the list")
  ok(#TuppenceDB.shop[1].recipes == 1 and toBuy() == "Coarse Thread 1, Linen Cloth 8, Red Dye 1", toBuy())
  -- One recipe by itself.
  TuppenceDB.shop[1].recipes[2] = { name = "Linen Bag", n = 2, mats = { { i = 2589, n = 6 } } }
  shopSideRow("Tailoring"):Click()
  shopSideRow("2x Linen Bag"):Click()
  advance(30)
  ok(toBuy() == "Linen Cloth 12" and shopStatus() == "Linen Bag at the Horde house: 1 item on sale.", toBuy() .. shopStatus())
  -- Added in the profession window while the page is open.
  openProfession("Tailoring", TAILOR)
  addRecipe("Linen Bag", "Add to Tailoring")
  ok(shopSideRow("3x Linen Bag") and toBuy() == "Linen Cloth 18", toBuy())
""",
"on Forever Buy starts at how many are needed, and what was bought counts until a mailbox is opened": r"""
  forever()
  login({ shop = { robes(2) } })
  money = 1000000
  bags = { [2589] = 4 }
  openAH("org", { lot(2589, 5, 100), lot(2589, 200, 5000), lot(2320, 1, 10), lot(2604, 1, 200) })
  TuppenceShoppingTab:Click()
  shopSideRow("Tailoring"):Click()
  TuppenceShopping.goList:Click()
  advance(30)
  ok(toBuy() == "Coarse Thread 2, Linen Cloth 12, Red Dye 2", toBuy())
  lotsOf("Linen Cloth")
  local page = TuppenceShopping
  ok(page.many:GetText() == "12" and shopStatus() == "Linen Cloth at the Horde house: 205 to buy. You need 12.", page.many:GetText() .. shopStatus())
  page.many:SetText("10")
  refuse = true
  page.buy:Click()
  advance(1)
  TuppenceBuy.ok:Click()
  advance(30)
  ok(#bought == 0 and page.many:GetText() == "10" and shopStatus():find("You need 12.", 1, true),
     "refused: what was typed stays, and nothing is in the mail: " .. page.many:GetText() .. shopStatus())
  refuse = false
  page.buy:Click()
  advance(1)
  TuppenceBuy.ok:Click()
  advance(30)
  ok(#bought > 0, "bought")
  ok(page.many:GetText() == "2" and shopStatus():find("You need 2.", 1, true), page.many:GetText() .. shopStatus())
  page.buy:Click()
  advance(1)
  TuppenceBuy.ok:Click()
  advance(30)
  ok(page.many:GetText() == "" and shopStatus():find("You have all you need.", 1, true), shopStatus())
  page.back:Click()
  ok(toBuy() == "Coarse Thread 2, Linen Cloth 0, Red Dye 2", toBuy())
  shopRow("Linen Cloth").scripts.OnEnter(shopRow("Linen Cloth"))
  ok(tipOf(GameTooltip):find("The recipes take 16. You have 4, and 12 you bought are in the mail.", 1, true), tipOf(GameTooltip))
  -- Only so many on sale as there are.
  lotsOf("Red Dye")
  ok(page.many:GetText() == "1" and shopStatus():find("You need 2.", 1, true), page.many:GetText() .. shopStatus())
  closeAH()
  bags[2589] = 16
  mail({})
  openAH("org", { lot(2589, 200, 5000) })
  TuppenceShoppingTab:Click()
  shopSideRow("Tailoring"):Click()
  page.goList:Click()
  advance(30)
  ok(toBuy():find("Linen Cloth 0", 1, true), toBuy())
  bags[2589] = 0
  page.goList:Click()
  advance(30)
  ok(toBuy():find("Linen Cloth 16", 1, true), "what the mail held is in the bags' count now: " .. toBuy())
""",
"on Classic Era a lot bought counts towards what is needed": r"""
  login({ shop = { robes(1) } })
  openAH("org", { lot(2589, 5, 100), lot(2589, 20, 800) })
  TuppenceShoppingTab:Click()
  shopSideRow("Tailoring"):Click()
  TuppenceShopping.goList:Click()
  advance(30)
  lotsOf("Linen Cloth")
  ok(shopStatus() == "Linen Cloth at the Horde house: 2 lots to buy. You need 8.", shopStatus())
  shopRow("1 lot of 5"):Click()
  TuppenceShopping.buy:Click()
  TuppenceBuy.ok:Click()
  advance(30)
  ok(#bought == 1 and shopStatus():find("You need 3.", 1, true), shopStatus())
  -- One the game blocks isn't in the mail.
  PlaceAuctionBid = function() fire("ADDON_ACTION_BLOCKED", "Tuppence", "UNKNOWN()") end
  shopRow("1 lot of 20"):Click()
  TuppenceShopping.buy:Click()
  TuppenceBuy.ok:Click()
  advance(30)
  ok(shopStatus():find("You need 3.", 1, true), shopStatus())
""",
"a recipe list says when there is nothing to look for, and takes recipes only": r"""
  login({ shop = { robes(1), { name = "Empty", lines = {}, recipes = {} } } })
  bags = { [2589] = 8, [2320] = 1, [2604] = 1 }
  openAH("org", { lot(2589, 20, 500) })
  TuppenceShoppingTab:Click()
  shopSideRow("Tailoring"):Click()
  TuppenceShopping.goList:Click()
  ok(shopStatus() == "You have everything Tailoring takes, in your bags and bank." and #queries == 0, shopStatus())
  TuppenceShopping.add:Enter("linen")
  ok(shopStatus() == "Tailoring holds recipes: add them with the button on your profession window.", shopStatus())
  ok(#TuppenceDB.shop[1].lines == 0, "no words on it")
  shopSideRow("Empty"):Click()
  TuppenceShopping.goList:Click()
  ok(shopStatus() == "Empty holds no recipes yet: add them with the button on your profession window.", shopStatus())
  local o = cmd("shop Tailoring")
  ok(o == "Tuppence: Tailoring has 1 recipe.", o)
  o = cmd("shop Empty")
  ok(o == "Tuppence: Empty has no recipes.", o)
  o = cmd("shop Tailoring " .. link(2589))
  ok(o == "Tuppence: Tailoring holds recipes: add them with the button on your profession window.", o)
  shopSideRow("+ New recipe list..."):Click()
  TuppencePrompt.box:SetText("More")
  TuppencePrompt.ok:Click()
  ok(TuppenceDB.shop[3].name == "More" and #TuppenceDB.shop[3].recipes == 0, "made from the page")
  ok(shopStatus() == "More holds no recipes yet: add them with the button on your profession window.", shopStatus())
  shopSideRow("More"):Click("RightButton")
  pick("Delete this list")
  ok(#TuppenceDB.shop == 2, "and taken away")
""",
"the price window's row menu leaves recipe lists out": r"""
  local saved = seed(MARKET)
  saved.shop = { robes(1) }
  login(saved)
  cmd("")
  rowOf("Runecloth"):Click("RightButton")
  ok(menu() ~= "" and not menu():find("Tailoring", 1, true) and not menu():find("Shopping lists", 1, true), menu())
""",
"saved recipe lists of an odd shape are mended": r"""
  local many = {}
  for i = 1, 45 do many[i] = { name = "R" .. i, n = 1, mats = { { i = 2589, n = 1 } } } end
  login({ shop = { { name = "A", lines = { { w = "x" } }, recipes = {
      { name = "Good", n = 2, mats = { { i = 2589, n = 8 }, { i = "x", n = 1 }, { i = 2320, n = 0 }, 7 } },
      { name = "No count", mats = { { i = 2589, n = 1 } } }, { name = "", n = 1, mats = { { i = 2589, n = 1 } } },
      { name = "No mats", n = 1, mats = {} }, { name = "Huge", n = 1e9, mats = { { i = 2589, n = 1 } } }, "x" } },
    { name = "B", lines = {}, recipes = many }, { name = "C", lines = { { w = "cloth" } }, recipes = 5 } } })
  local shop = TuppenceDB.shop
  ok(#shop[1].recipes == 3 and #shop[1].recipes[1].mats == 1 and shop[1].recipes[2].n == 1 and shop[1].recipes[3].n == 1, "only what is sound")
  ok(#shop[1].lines == 0, "a recipe list has no lines")
  ok(#shop[2].recipes == 40, "40 at most")
  ok(shop[3].recipes == nil and #shop[3].lines == 1, "a shopping list as before")
  openProfession("Tailoring", TAILOR)
  local o = addRecipe("Linen Bag", "Add to B")
  ok(o == "Tuppence: a recipe list holds 40 recipes at most." and #shop[2].recipes == 40, o)
""",
"other addons can ask for a price": r"""
  local saved = seed({ H = { ago = 7200, [2589] = 25, [14047] = 400, ["14170:845"] = 900, ["14170:589"] = 700 },
                       A = { ago = 3600, [2589] = 30 }, S = { [2589] = 90, [2320] = 5 } })
  ITEMS[14170] = ITEMS[14170] or ITEMS[2589]
  login(saved)
  ok(TuppenceAPI.VERSION == 1, "it says which version it is")
  local p, at, house = TuppenceAPI.GetPrice(2589)
  ok(p == 25 and at == time() - 7200 and house == "horde", "the player's own side: " .. tostring(p))
  p, at, house = TuppenceAPI.GetPrice(2589, "Alliance")
  ok(p == 30 and at == time() - 3600 and house == "alliance", "a house by name")
  ok(TuppenceAPI.GetPrice(2320) == nil, "the goblin houses' price isn't given as your side's")
  p, at, house = TuppenceAPI.GetPrice(2320, "shared")
  ok(p == 5 and house == "shared", "only when asked for")
  ok(TuppenceAPI.GetPrice(link(2589)) == 25 and TuppenceAPI.GetPrice("item:2589") == 25, "by link")
  ok(TuppenceAPI.GetPrice("item:14170::::::845") == 900, "a link with a suffix is that one")
  ok(TuppenceAPI.GetPrice("item:14170::::::7") == nil, "and no other")
  ok(TuppenceAPI.GetPrice(14170) == 700, "a number is the cheapest of them")
  realm().H.p[14170] = 650
  ok(TuppenceAPI.GetPrice(14170) == 650, "with the plain one among them")
  player.faction = "Alliance"
  ok(TuppenceAPI.GetPrice(2589) == 30, "an Alliance player gets theirs")
  player.faction = "Neutral"
  ok(TuppenceAPI.GetPrice(2589) == nil, "no side, no house")
  player.faction = "Horde"
  for _, bad in ipairs({ "x", "", {}, true, 0, -1, 999999 }) do ok(TuppenceAPI.GetPrice(bad) == nil, "nonsense gives nothing") end
  ok(TuppenceAPI.GetPrice() == nil and TuppenceAPI.GetPrice(2589, "moon") == nil and TuppenceAPI.GetPrice(2589, 7) == nil, "nor does a house there isn't")
""",
"a price a quick scan read has its own time": r"""
  local saved = seed({ H = { ago = 90000, [2589] = 25, [14047] = 400 } })
  saved.realms["era|Whitemane"].H.t = { [2589] = time() - 60 }
  login(saved)
  local _, at = TuppenceAPI.GetPrice(2589)
  ok(at == time() - 60, "the quick scan's")
  _, at = TuppenceAPI.GetPrice(14047)
  ok(at == time() - 90000, "the whole scan's")
""",
"asking for a price before the saved prices are there gives nothing": r"""
  assert(loadstring(ADDON_SRC, "Tuppence.lua"))("Tuppence")
  ok(TuppenceAPI.GetPrice(2589) == nil, "no error either")
""",
"asking for a price with a secret value gives nothing on Forever": r"""
  forever()
  login(seed({ H = { [2589] = 25 } }, "forever|"))
  ok(TuppenceAPI.GetPrice(2589) == 25 and TuppenceAPI.GetPrice(SECRET) == nil and TuppenceAPI.GetPrice(2589, SECRET) == nil, "hidden")
""",
"the cheapest suffix follows a scan and a forgotten house": r"""
  login(seed({ H = { ["2589:845"] = 900 } }))
  ok(TuppenceAPI.GetPrice(2589) == 900, "as saved")
  openAH("org", { lot(2589, 1, 500, 845), lot(2589, 1, 300, 589) })
  scan()
  ok(TuppenceAPI.GetPrice(2589) == 300, tostring(TuppenceAPI.GetPrice(2589)))
  cmd("forget horde")
  ok(TuppenceAPI.GetPrice(2589) == nil, "gone")
""",
"other addons hear when a scan is done": r"""
  login(nil)
  local heard, errors = {}, {}
  geterrorhandler = function() return function(e) errors[#errors + 1] = e end end
  TuppenceAPI.OnScan(function() error("theirs") end)
  TuppenceAPI.OnScan(function(house, whole) heard[#heard + 1] = house .. " " .. tostring(whole) .. " " .. tostring(TuppenceAPI.GetPrice(2589)) end)
  ok(not pcall(TuppenceAPI.OnScan, "x"), "only a function will do")
  openAH("org", { lot(2589, 20, 500) })
  cmd("scan")
  ok(#heard == 0, "not before it is done")
  advance(30)
  ok(heard[1] == "horde true 25", tostring(heard[1]))
  ok(#errors == 1 and errors[1]:find("theirs"), "another addon's error is reported and stops nothing")
  cmd("watch " .. link(2589))
  cmd("scan watch")
  advance(30)
  ok(heard[2] == "horde false 25", tostring(heard[2]))
  cmd("scan")
  cmd("stop")
  ok(#heard == 2, "a stopped scan is no scan")
""",
"nothing answers for Auctionator until it is asked to": r"""
  login(seed({ H = { [2589] = 25 } }))
  ok(Auctionator == nil and TuppenceDB.standIn == false, "off to start")
  panel():Show()
  ok(panel().standIn.checked == false, "and the box says so")
  ok(not cmd("status"):find("Auctionator"), "nor is it spoken of")
""",
"the box lets addons that ask Auctionator have these prices": r"""
  login(seed({ H = { ago = 2.5 * 86400, [2589] = 25 }, S = { [2320] = 5 } }))
  panel():Show()
  out = {}
  panel().standIn:Click()
  ok(TuppenceDB.standIn == true and printed() == "Tuppence: addons that ask Auctionator for prices now get Tuppence's. Type /reload so they all notice.", printed())
  local api = Auctionator.API.v1
  ok(api.GetAuctionPriceByItemID("Mastercraft", 2589) == 25, "by number")
  ok(api.GetAuctionPriceByItemLink("KillDex", link(2589)) == 25, "by link")
  ok(api.GetAuctionAgeByItemID("Mastercraft", 2589) == 2 and api.GetAuctionAgeByItemLink("Mastercraft", link(2589)) == 2, "whole days")
  ok(api.GetAuctionPriceByItemID("Mastercraft", 2320) == nil and api.GetAuctionAgeByItemID("Mastercraft", 2320) == nil, "not the goblins'")
  ok(select("#", api.GetAuctionPriceByItemID("Mastercraft", 2589)) == 1, "one value")
  ok(Auctionator.isTuppence == true, "it says what it is to whoever looks")
  ok(cmd("status"):find("Tuppence: answering for Auctionator: addons that ask it for prices get these.", 1, true), cmd("status"))
  out = {}
  panel().standIn:Click()
  ok(TuppenceDB.standIn == false and Auctionator == nil, "and off again")
  ok(printed() == "Tuppence: no longer answering for Auctionator. Type /reload so other addons notice.", printed())
""",
"the stand-in is there after a reload, before other addons look for it": r"""
  local saved = seed({ H = { [2589] = 25 } })
  saved.standIn = true
  TuppenceDB, events = saved, {}
  assert(loadstring(ADDON_SRC, "Tuppence.lua"))("Tuppence")
  ok(Auctionator == nil, "not before the setting is known")
  fire("ADDON_LOADED", "Tuppence")
  ok(type(Auctionator.API.v1.GetAuctionPriceByItemID) == "function", "as soon as it is, which is before PLAYER_LOGIN")
  ok(Auctionator.API.v1.GetAuctionPriceByItemID("Mastercraft", 2589) == nil, "no prices yet, and no error")
  out = {}
  fire("PLAYER_LOGIN")
  ok(Auctionator.API.v1.GetAuctionPriceByItemID("Mastercraft", 2589) == 25 and #out == 0, "then the prices, without a word")
  panel():Show()
  ok(panel().standIn.checked == true, "the box is ticked")
  saved.standIn = "yes"
  Auctionator = nil
  login(saved)
  ok(Auctionator == nil and TuppenceDB.standIn == false, "on only when it is exactly true")
""",
"Auctionator itself is never touched": r"""
  local theirs = { API = { v1 = {} } }
  Auctionator = theirs
  local saved = seed({ H = { [2589] = 25 } })
  saved.standIn = true
  login(saved)
  ok(Auctionator == theirs and next(theirs.API.v1) == nil, "left alone")
  ok(cmd("status"):find("Tuppence: Auctionator is installed, so addons ask it and not Tuppence.", 1, true), cmd("status"))
  panel():Show()
  out = {}
  panel().standIn:Click()
  ok(Auctionator == theirs and TuppenceDB.standIn == false, "nor when it is switched off")
  out = {}
  panel().standIn:Click()
  ok(Auctionator == theirs and TuppenceDB.standIn == true, "nor on")
  ok(printed() == "Tuppence: Auctionator is installed, so addons ask it and not Tuppence.", printed())
""",
"who asks Auctionator for a price hears of a whole scan of their own house": r"""
  local saved = seed({})
  saved.standIn = true
  login(saved)
  local heard, errors = 0, 0
  geterrorhandler = function() return function() errors = errors + 1 end end
  Auctionator.API.v1.RegisterForDBUpdate("Mastercraft", function() heard = heard + 1 end)
  Auctionator.API.v1.RegisterForDBUpdate("Broken")
  openAH("org", { lot(2589, 20, 500) })
  scan()
  ok(heard == 1 and errors == 0, "a whole scan")
  cmd("watch " .. link(2589))
  scan()
  ok(heard == 2, "another")
  cmd("scan watch")
  advance(30)
  ok(heard == 2, "a quick scan would pass for a whole one")
  closeAH()
  openAH("bb", { lot(2589, 20, 900) })
  scan()
  ok(price("S", 2589) == 45 and heard == 2, "nor the goblins' house")
  panel():Show()
  panel().standIn:Click()
  closeAH()
  openAH("org", { lot(2589, 20, 500) })
  scan()
  ok(heard == 2, "and nothing once it is off")
""",
"debug says once who asks": r"""
  local saved = seed({ H = { [2589] = 25 } })
  saved.standIn = true
  login(saved)
  out = {}
  local api = Auctionator.API.v1
  api.GetAuctionPriceByItemID("Mastercraft", 2589)
  ok(#out == 0, "nothing with debug off")
  cmd("debug")
  out = {}
  api.GetAuctionPriceByItemID("Mastercraft", 2589)
  api.GetAuctionPriceByItemID("Mastercraft", 2589)
  api.GetAuctionPriceByItemID(nil, 2589)
  ok(printed() == "Tuppence: Mastercraft asked Auctionator for a price, and Tuppence answers.\nTuppence: an addon with no name asked Auctionator for a price, and Tuppence answers.", printed())
""",
"another addon's shopping list lands on the shopping page": r"""
  local saved = seed({ H = { [2589] = 25, [2604] = 200 } })
  saved.standIn = true
  login(saved)
  -- Ten in the bags; the other addon says 25 more are missing.
  bags = { [2589] = 10 }
  local api = Auctionator.API.v1
  local function term(name, n) return api.ConvertToSearchString("Mastercraft", { searchString = name, isExact = true, quantity = n }) end
  out = {}
  api.CreateShoppingList("Mastercraft", "Mastercraft", { term("Linen Cloth", 25), term("Red Dye", 2) })
  ok(printed() == "Tuppence: Mastercraft filled the recipe list Mastercraft with 2 materials. It is on the Shopping tab at the auction house.", printed())
  openAH("org", { lot(2589, 20, 500), lot(2604, 1, 200) })
  TuppenceShoppingTab:Click()
  shopSideRow("Mastercraft"):Click()
  TuppenceShopping.goList:Click()
  advance(30)
  ok(toBuy() == "Linen Cloth 25, Red Dye 2", toBuy())
  bags[2589] = 30
  -- Sent again: the old amounts go.
  api.CreateShoppingList("Mastercraft", "Mastercraft", { term("Linen Cloth", 5) })
  ok(#TuppenceDB.shop == 1 and #TuppenceDB.shop[1].recipes == 1, "one list, one entry")
  ok(toBuy():find("Linen Cloth 5", 1, true), toBuy())
""",
"a shopping list from another addon takes plain names, and leaves a list of the player's alone": r"""
  local saved = seed({ H = { [2589] = 25, ["2589:845"] = 99 } })
  saved.standIn, saved.shop = true, { { name = "Mastercraft", lines = { { w = "cloth" } } } }
  login(saved)
  -- The red dye isn't in the prices: the game knows it by name.
  local real = GetItemInfoInstant
  GetItemInfoInstant = function(what) if what == "Red Dye" then return real(2604) end return real(what) end
  local api = Auctionator.API.v1
  out = {}
  api.CreateShoppingList("Mastercraft", "Mastercraft", { '"Linen Cloth"', '"Red Dye";x;7', "Linen Cloth", "Unheard Of", 7 })
  ok(printed() == "Tuppence: Mastercraft filled the recipe list Mastercraft materials with 2 materials. It is on the Shopping tab at the auction house.\nTuppence: 1 more has a name Tuppence doesn't know yet: Unheard Of.", printed())
  local shop = TuppenceDB.shop
  ok(#shop[1].lines == 1 and shop[1].recipes == nil, "the player's list is as it was")
  local mats = shop[2].recipes[1].mats
  ok(shop[2].name == "Mastercraft materials" and #mats == 2 and mats[1].i == 2589 and mats[1].n == 2 and mats[2].i == 2604 and mats[2].n == 1, "one of each, twice named is two")
""",
"a shopping list from another addon allows for what was bought and is in the mail": r"""
  login({ standIn = true })
  money = 1000000
  openAH("org", { lot(2589, 5, 100), lot(2589, 20, 800) })
  scan()
  shopFor("linen")
  lotsOf("Linen Cloth")
  shopRow("1 lot of 5"):Click()
  TuppenceShopping.buy:Click()
  TuppenceBuy.ok:Click()
  advance(30)
  ok(#bought == 1, "five are in the mail")
  Auctionator.API.v1.CreateShoppingList("Mastercraft", "Mastercraft", { '"Linen Cloth" x7' })
  shopSideRow("Mastercraft"):Click()
  TuppenceShopping.goList:Click()
  advance(30)
  ok(toBuy() == "Linen Cloth 7", "seven more: " .. toBuy())
""",
"names two items share, and names with a suffix, on another addon's list": r"""
  ITEMS[2997] = ITEMS[2589]
  local saved = seed({ H = { [2589] = 25, [2997] = 30, ["9778:845"] = 5000 } })
  saved.standIn = true
  login(saved)
  local known
  local real = GetItemInfoInstant
  GetItemInfoInstant = function(what) if what == "Linen Cloth" then return known end return real(what) end
  local api = Auctionator.API.v1
  out = {}
  api.CreateShoppingList("Mastercraft", "Mastercraft", { '"Linen Cloth" x2', '"Bandit Buckler of the Bear" x1' })
  local mats = TuppenceDB.shop[1].recipes[1].mats
  ok(#mats == 1 and mats[1].i == "9778:845", "no guess between the two")
  known = 2997
  api.CreateShoppingList("Mastercraft", "Mastercraft", { '"Linen Cloth" x2' })
  ok(TuppenceDB.shop[1].recipes[1].mats[1].i == 2997, "the game knows which")
""",
"another addon's shopping list that has no room is refused": r"""
  local many = {}
  for i = 1, 40 do many[i] = { name = "R" .. i, n = 1, mats = { { i = 2589, n = 1 } } } end
  local saved = seed({ H = { [2589] = 25 } })
  saved.standIn = true
  saved.shop = { { name = "Full", lines = {}, recipes = many }, { name = "Mine", lines = {} }, { name = "Mine materials", lines = {} } }
  login(saved)
  local api = Auctionator.API.v1
  local made, why = pcall(api.CreateShoppingList, "Mastercraft", "Full", { "Linen Cloth" })
  ok(not made and why == "Tuppence made no list: a recipe list holds 40 recipes at most.", tostring(why))
  made, why = pcall(api.CreateShoppingList, "Mastercraft", "Mine", { "Linen Cloth" })
  ok(not made and why == "Tuppence made no list: Mine materials is a shopping list of your own.", tostring(why))
  made, why = pcall(api.CreateShoppingList, "Mastercraft", "", { "Linen Cloth" })
  ok(not made and why == "Tuppence made no list: a recipe list needs a name.", tostring(why))
  ok(#TuppenceDB.shop == 3, "nothing made")
""",
"a shopping list with nothing in it that is known makes none, and the asker is told": r"""
  local saved = seed({ H = { [2589] = 25 } })
  saved.standIn = true
  login(saved)
  local api = Auctionator.API.v1
  for _, args in ipairs({ { "Mine", { '"Unheard Of"' } }, { "Mine", {} }, { "", { "Linen Cloth" } }, { ("x"):rep(31), { "Linen Cloth" } }, { "Mine", 7 }, { nil, { "Linen Cloth" } } }) do
    ok(not pcall(api.CreateShoppingList, "Mastercraft", args[1], args[2]), "an error, so it doesn't say it worked")
  end
  ok(#TuppenceDB.shop == 0, "no list")
""",
}

def run_all():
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
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run_all())
